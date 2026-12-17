import asyncio
import os
import secrets
import threading
import time
import uuid
from contextlib import asynccontextmanager
from functools import partial
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse

from btc import parse
from src.core.deadline import Supervisor
from src.core.delivery import deliver
from src.core.rag import build_service


def random_choice_value(question):
    """Choose only from parsed options; no invented evidence or model guess."""
    labels = list(question["options"])
    if question["question_type"] == "multiple_choice":
        mask = 1 + secrets.randbelow((1 << len(labels)) - 1)
        return ", ".join(label for i, label in enumerate(labels) if mask & (1 << i))
    label = labels[secrets.randbelow(len(labels))]
    return question["options"][label] if question["question_type"] == "true_false" else label


def is_evidence_abstention(row):
    diagnostics = row["diagnostics"]
    if row["status"] != "ERROR" or row.get("choices") != [] or (diagnostics.get("thinking") or {}).get("guess"):
        return False
    if row.get("error_code") == "NO_EVIDENCE":
        return True
    return row.get("error_code") == "INVALID_CHOICE" and (
        diagnostics.get("abstained_reason") == "insufficient_evidence"
        or (diagnostics.get("abstained_reason") == "no_valid_evidence" and diagnostics.get("invalid_evidence_count") == 0)
    )


def create_app(engine=None, budget=60, random_fallback=None):
    if random_fallback is None:
        random_fallback = os.getenv("AXIOM_RANDOM_FALLBACK", "0") == "1"
    busy = threading.Lock()

    @asynccontextmanager
    async def lifespan(app):
        if engine is not None:
            app.state.worker = engine
            yield
        else:
            factory = partial(
                build_service,
                Path(os.environ["RAG_KB"]),
                Path(os.environ["RAG_MANIFEST"]),
            )
            with Supervisor(factory) as worker:
                app.state.worker = worker
                yield

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/")
    def index():
        return HTMLResponse(
            Path(__file__).with_name("index.html").read_text(encoding="utf8"),
            headers={"Cache-Control": "no-store", "X-Frame-Options": "DENY"},
        )

    @app.get("/health")
    async def health():
        return {"ready": True, "busy": busy.locked()}

    @app.post("/answer")
    async def answer(request: Request):
        start = time.monotonic()
        key = uuid.uuid4().hex

        def reply(status=200, error="", answer="", sources=None, thinking=None, answer_origin=None):
            ms = round((time.monotonic() - start) * 1000)
            return JSONResponse(
                {
                    "id": key,
                    "status": "ERROR" if error else "OK",
                    "answer": answer,
                    "error": error,
                    "sources": sources or [],
                    "elapsed_ms": ms,
                    "thinking": thinking,
                    "answer_origin": answer_origin,
                },
                status_code=status,
                headers={"Cache-Control": "no-store"},
            )

        if request.headers.get("x-axiom") != "1":
            return reply(403, "FORBIDDEN")
        limit = min(budget, 60)
        remaining_ms = request.headers.get("x-axiom-remaining-ms")
        if remaining_ms is not None:
            if not remaining_ms.isdecimal() or len(remaining_ms) > 9:
                return reply(400, "INVALID_BUDGET")
            limit = min(limit, int(remaining_ms) / 1000)
        end = start + limit
        if limit <= 0:
            return reply(error="TIMEOUT")
        try:
            body = bytearray()
            async with asyncio.timeout(min(4, limit)):
                async for chunk in request.stream():
                    if len(body) + len(chunk) > 32768:
                        return reply(413, "TOO_LONG")
                    body.extend(chunk)
            q = parse(body.decode(), key)
        except TimeoutError:
            return reply(error="TIMEOUT")
        except ValueError:
            return reply(400, "INVALID_QUESTION")
        think = request.query_params.get("think")
        if think in ("0", "1"):
            q["think"] = think == "1"
        if not busy.acquire(False):
            return reply(409, "BUSY")

        def predict():
            try:
                remaining = end - time.monotonic() - min(1.25, limit / 4)
                if remaining <= 0:
                    raise TimeoutError
                row = app.state.worker.run(q, seconds=remaining)
                if row["id"] != key:
                    raise ValueError
                return deliver(row, start, end, None, None)
            finally:
                busy.release()

        try:
            future = asyncio.get_running_loop().run_in_executor(None, predict)
            row = await asyncio.wait_for(
                asyncio.shield(future), max(0, end - time.monotonic())
            )
            thinking = row["diagnostics"].get("thinking")
            if row["status"] != "OK":
                if time.monotonic() >= end:
                    raise TimeoutError
                if random_fallback and think != "0" and is_evidence_abstention(row):
                    value = random_choice_value(q)
                    if time.monotonic() >= end:
                        raise TimeoutError
                    return reply(answer=value, answer_origin="random_fallback")
                return reply(error=row["error_code"], thinking=thinking)
            sources = row["diagnostics"].get("evidence_ids", [])
            if (thinking or {}).get("guess"):
                return reply(error="INFERENCE_ERROR")
            if (
                not isinstance(sources, list)
                or not sources
                or not all(isinstance(x, str) and x.strip() for x in sources)
            ):
                return reply(error="NO_EVIDENCE")
            value = (
                q["options"][row["choices"][0]]
                if q["question_type"] == "true_false"
                else ", ".join(row["choices"])
            )
            if time.monotonic() >= end:
                raise TimeoutError
            return reply(answer=value, sources=sources, thinking=thinking, answer_origin="rag")
        except TimeoutError:
            return reply(error="TIMEOUT")
        except (ValueError, RuntimeError, OSError, KeyError, IndexError, TypeError):
            return reply(error="INFERENCE_ERROR")

    return app


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        create_app(),
        host=os.getenv("AXIOM_HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "8000")),
        access_log=False,
    )
