"""Minimal local FastAPI entrypoint. Browser admission is separately timed."""
import asyncio
import json
import os
import time
from contextlib import asynccontextmanager
from functools import partial
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from starlette.concurrency import run_in_threadpool

from .btc_input import parse_btc_text
from .cli import reject_duplicate_keys
from .deadline import Supervisor
from .rag import BusyError, TurnController, build_service, failure

MAX_BODY = 65536


def create_app(factory=None):
    if factory is None:
        factory = partial(build_service, Path(os.environ.get("AXIOM_KB", "runtime/kb")),
                          Path(os.environ.get("AXIOM_MANIFEST", "runtime/manifest.json")))

    @asynccontextmanager
    async def lifespan(app):
        supervisor = Supervisor(factory)
        await run_in_threadpool(supervisor.__enter__)
        app.state.controller = TurnController(supervisor)
        try:
            yield
        finally:
            await run_in_threadpool(supervisor.close)

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/", response_class=HTMLResponse)
    async def page():
        return Path(__file__).with_name("index.html").read_text(encoding="utf-8")

    @app.get("/health")
    async def health():
        return {"status": "alive"}

    @app.get("/ready")
    async def ready():
        c = app.state.controller
        ok = bool(c.worker.pid) and not c.broken
        return JSONResponse({"ready": ok, "busy": c.lock.locked()}, status_code=200 if ok else 503)

    async def read_body(request):
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > MAX_BODY:
                raise ValueError("Input too large")
        return json.loads(bytes(body), object_pairs_hook=reject_duplicate_keys)

    @app.post("/answer")
    async def answer(request: Request):
        started = time.monotonic()
        try:
            payload = await asyncio.wait_for(read_body(request), timeout=3)
            if not isinstance(payload, dict) or set(payload) != {"id", "text"}:
                raise ValueError("Expected id and text")
            q = parse_btc_text(payload["text"], payload["id"])
        except (ValueError, TypeError, asyncio.TimeoutError, UnicodeError):
            return JSONResponse({"status": "ERROR", "choices": [], "error_code": "INVALID_QUESTION"}, status_code=400)
        try:
            row = await run_in_threadpool(app.state.controller.answer, q, started)
        except BusyError:
            return JSONResponse(failure(q["id"], "busy"), status_code=409)
        if time.monotonic() >= started + 60:
            row = failure(q["id"], "late_response")
        diag = row["diagnostics"]
        # No full OCR corpus or raw model prompts are returned to the browser.
        result = {"id": row["id"], "status": row["status"], "choices": row["choices"],
                  "question_type": q["question_type"],
                  "answer_texts": [q["options"][k] for k in row["choices"]],
                  "evidence_ids": diag.get("evidence_ids", []),
                  "elapsed_ms": round((time.monotonic() - started) * 1000, 3)}
        if isinstance(diag.get("performance"), dict):
            fields = ("retrieval_ms", "context_ms", "retrieval_context_ms", "answer_ms",
                      "llm_call_ms", "prompt_tokens", "completion_tokens", "selected_chunks", "attempts")
            result["performance"] = {k: diag["performance"][k] for k in fields
                                     if type(diag["performance"].get(k)) in (int, float)}
            for k in ("worker_ms", "decision_ms", "cleanup_ms"):
                if type(diag.get(k)) in (int, float):
                    result["performance"][k] = diag[k]
        if row["status"] == "ERROR":
            result["error_code"] = row.get("error_code", "INFERENCE_ERROR")
            result["reason"] = diag.get("reason", "no_valid_answer")
        return JSONResponse(result)

    return app


app = create_app()
