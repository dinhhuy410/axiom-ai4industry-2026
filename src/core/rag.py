"""Real BM25 + local GGUF service. No mock fallback or network retrieval."""
import os
import sys
import threading
import time
from functools import partial

from .deadline import Supervisor, V2Service
from .model_policy import verify_candidate_manifest

N_CTX = 4096
EVIDENCE_BUDGET = 1600
OUTPUT_TOKENS = 24


def block_network(event, args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto", "socket.sendmsg",
                 "socket.gethostbyname", "socket.gethostbyaddr"}:
        raise PermissionError("Offline RAG worker")


class PromptBoundedModel:
    def __init__(self, model, formatter, profile=None):
        self.model = model
        self.formatter = formatter
        self.profile = profile

    def create_chat_completion(self, **kwargs):
        prompt = self.formatter(messages=kwargs["messages"]).prompt
        tokens = self.model.tokenize(prompt.encode("utf-8"), add_bos=True, special=True)
        if len(tokens) + kwargs.get("max_tokens", OUTPUT_TOKENS) > N_CTX:
            raise RuntimeError("Full chat prompt exceeds context window")
        if self.profile is None:
            return self.model.create_chat_completion(**kwargs)
        p = self.profile
        p["prompt_tokens"] = p.get("prompt_tokens", 0) + len(tokens)
        started = time.perf_counter()
        try:
            response = self.model.create_chat_completion(**kwargs)
        finally:
            p["llm_call_ms"] = round(p.get("llm_call_ms", 0) + (time.perf_counter()-started)*1000, 3)
        usage = response.get("usage", {})
        completion = usage.get("completion_tokens")
        if type(completion) is int and completion >= 0:
            p["completion_tokens"] = p.get("completion_tokens", 0) + completion
        return response


def build_service(kb, manifest):
    sys.addaudithook(block_network)
    from llama_cpp.llama_chat_format import Jinja2ChatFormatter
    from src.data.kb_candidate.package import Candidate
    from src.inference.grounded_mcq import (
        GroundedMCQAnswerer, validate_evidence_chunks, render_prompt_evidence,
    )
    from src.inference.local_llm import LocalLLMAnswerer
    from src.retrieval.context import build_evidence_context
    from src.retrieval.evidence import BM25EvidenceRetriever

    verify_candidate_manifest(manifest)
    adapter = BM25EvidenceRetriever(candidate=Candidate(kb))
    settings = {"manifest_path": manifest, "n_ctx": N_CTX,
                "n_gpu_layers": int(os.environ.get("AXIOM_GPU_LAYERS", "0"))}
    model = LocalLLMAnswerer(verify_checksum=True, **settings).load()
    template = model.metadata["tokenizer.chat_template"]
    if model.metadata["general.architecture"] != "qwen3" or "enable_thinking" not in template:
        raise RuntimeError("Expected Qwen3 with non-thinking template")
    fmt = Jinja2ChatFormatter(
        template="{% set enable_thinking = false %}" + template,
        eos_token="<|im_end|>", bos_token="", stop_token_ids=[model.token_eos()],
    )
    model.chat_handler = fmt.to_chat_handler()
    profile = {} if os.environ.get("AXIOM_PROFILE") == "1" else None
    bounded = PromptBoundedModel(model, fmt, profile)

    def retrieve(question, top_k):
        started = time.perf_counter()
        rows = adapter.retrieve(question, top_k)
        if profile is not None:
            profile["retrieval_ms"] = round((time.perf_counter()-started)*1000, 3)
        started = time.perf_counter()

        def projection(records):
            return render_prompt_evidence(validate_evidence_chunks(records)[0])

        packed = build_evidence_context(
            rows, token_budget=EVIDENCE_BUDGET,
            token_counter=lambda text: len(model.tokenize(text.encode("utf-8"), add_bos=False, special=True)),
            render=projection,
        )
        if profile is not None:
            profile["context_ms"] = round((time.perf_counter()-started)*1000, 3)
            profile["selected_chunks"] = len(packed["selected_evidence"])
        return packed["selected_evidence"]

    def answer_for(client):
        return GroundedMCQAnswerer(
            llm_client=client, max_retries=1, allow_llm_prior_fallback=False, **settings
        ).answer

    return V2Service(retrieve, answer_for, bounded, top_k=7, profile=profile)


def failure(key, reason):
    return {"id": key, "status": "ERROR", "choices": [], "error_code": "INFERENCE_ERROR",
            "diagnostics": {"reason": reason}}


class BusyError(RuntimeError):
    pass


class TurnController:
    """One request at a time, no publish callback and no unbounded batch receiver."""
    def __init__(self, supervisor, seconds=60):
        if not 1.25 < seconds <= 60:
            raise ValueError("Invalid turn budget")
        self.worker = supervisor
        self.seconds = seconds
        self.lock = threading.Lock()
        self.broken = False

    def answer(self, q, started=None):
        started = time.monotonic() if started is None else started
        if not self.lock.acquire(blocking=False):
            raise BusyError("A turn is already active")
        try:
            cutoff = started + self.seconds - 1.25
            try:
                remaining = cutoff - time.monotonic()
                if self.broken:
                    raise RuntimeError("Worker unavailable; restart service")
                if remaining <= 0:
                    raise TimeoutError
                row = self.worker.run(q, seconds=remaining)
                if time.monotonic() >= cutoff:
                    raise TimeoutError
                if (not isinstance(row, dict) or row.get("id") != q["id"]
                        or row.get("status") not in ("OK", "ERROR")
                        or not isinstance(row.get("diagnostics"), dict)
                        or not isinstance(row.get("choices"), list)):
                    raise RuntimeError("Unexpected worker result")
            except TimeoutError:
                row = failure(q["id"], "deadline_exceeded")
            except (RuntimeError, OSError, ValueError, EOFError, KeyError, TypeError) as exc:
                row = failure(q["id"], "worker_error:" + type(exc).__name__)
                # Supervisor normally closes a failed worker; never reuse a
                # process whose termination could not be confirmed.
                try:
                    self.worker.close()
                except (RuntimeError, OSError, ValueError):
                    self.broken = True
            diag = row["diagnostics"]
            diag["worker_ms"] = self.worker.worker_ms
            diag["cleanup_ms"] = self.worker.cleanup_ms
            diag["decision_ms"] = round((time.monotonic() - started) * 1000, 3)
            diag["cleanup_overrun"] = time.monotonic() >= started + self.seconds
            if row["status"] == "OK" and diag["cleanup_overrun"]:
                return failure(q["id"], "late_decision")
            return row
        finally:
            self.lock.release()


def run_rag(questions, kb, manifest, seconds=60):
    for q in questions:
        if not isinstance(q, dict) or not isinstance(q.get("id"), str) or not q["id"].strip():
            raise ValueError("Question id must be a non-empty string")
    if not questions:
        return []
    with Supervisor(partial(build_service, kb, manifest)) as worker:
        controller = TurnController(worker, seconds)
        return [controller.answer(q) for q in questions]
