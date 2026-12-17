"""Candidate local entry point. Load optional dependencies in the child only."""

import sys
import threading
import time
from functools import partial

from .deadline import Supervisor, V2Service
from .delivery import deliver


def block_network(event, args):
    if event in {
        "socket.connect",
        "socket.getaddrinfo",
        "socket.sendto",
        "socket.sendmsg",
        "socket.gethostbyname",
        "socket.gethostbyaddr",
    }:
        raise PermissionError("Offline RAG worker")


class CheckedChat:
    """Bound the actual templated request, including retries and completion."""
    def __init__(self, model, formatter, limit):
        self.model = model
        self.formatter = formatter
        self.limit = limit

    def create_chat_completion(self, **kwargs):
        prompt = self.formatter(messages=kwargs["messages"]).prompt
        count = len(self.model.tokenize(prompt.encode("utf8"), add_bos=True, special=True))
        if count + kwargs["max_tokens"] > self.limit:
            raise RuntimeError("Context budget exceeded")
        return self.model.create_chat_completion(**kwargs)


def build_service(kb, manifest):
    sys.addaudithook(block_network)
    from llama_cpp.llama_chat_format import Jinja2ChatFormatter
    from src.data.kb_candidate.package import Candidate
    from src.inference.grounded_mcq import GroundedMCQAnswerer, validate_evidence_chunks
    from src.inference.local_llm import LocalLLMAnswerer
    from src.retrieval.context import build_evidence_context
    from src.retrieval.evidence import BM25EvidenceRetriever

    adapter = BM25EvidenceRetriever(candidate=Candidate(kb))
    settings = {"manifest_path": manifest, "n_ctx": 4096, "n_gpu_layers": 0}
    model = LocalLLMAnswerer(verify_checksum=True, **settings).load()
    template = model.metadata["tokenizer.chat_template"]
    if (
        model.metadata["general.architecture"] != "qwen3"
        or "enable_thinking" not in template
    ):
        raise RuntimeError("Expected Qwen3 with a non-thinking template")
    fmt = Jinja2ChatFormatter(
        template="{% set enable_thinking = false %}" + template,
        eos_token="<|im_end|>",
        bos_token="",
        stop_token_ids=[model.token_eos()],
    )
    model.chat_handler = fmt.to_chat_handler()

    def retrieve(question, top_k):
        rows = adapter.retrieve(question, top_k)
        # Cap serialized provenance separately from the text sent to the model.
        records = build_evidence_context(
            rows,
            token_budget=1048576,
            token_counter=lambda text: len(text.encode("utf8")),
        )["selected_evidence"]
        selected = []
        for row in records:
            pairs = validate_evidence_chunks(selected + [row])[0]
            text = "\n".join(f"[{key}] {value}" for key, value in pairs)
            if len(model.tokenize(text.encode(), add_bos=False, special=True)) <= 1600:
                selected.append(row)
        return selected

    def answer_for(client):
        return GroundedMCQAnswerer(
            llm_client=client, max_retries=1, allow_llm_prior_fallback=False, **settings
        ).answer

    return V2Service(retrieve, answer_for, CheckedChat(model, fmt, settings["n_ctx"]), top_k=7)


def run_batch(questions, factory, seconds=60, publish=None):
    if not 1.25 < seconds <= 60:
        raise ValueError("Turn budget must be greater than 1.25 and at most 60 seconds")
    for q in questions:
        if (
            not isinstance(q, dict)
            or not isinstance(q.get("id"), str)
            or not q["id"].strip()
        ):
            raise ValueError("Question id must be a non-empty string")
    if not questions:
        return []
    slots = threading.BoundedSemaphore(2)
    results = []
    with Supervisor(factory) as worker:
        for q in questions:
            start = time.monotonic()
            # Reserve 1s for bounded join waits and 250ms for handoff.
            cutoff = start + seconds - 1.25
            try:
                remaining = cutoff - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError
                prediction = worker.run(q, seconds=remaining)
                if time.monotonic() >= cutoff:
                    raise TimeoutError
            except TimeoutError:
                prediction = {
                    "id": q["id"],
                    "status": "ERROR",
                    "choices": [],
                    "error_code": "INFERENCE_ERROR",
                    "diagnostics": {"reason": "deadline_exceeded"},
                }
            diag = prediction["diagnostics"]
            diag["worker_pid"] = worker.pid
            diag["worker_ms"] = worker.worker_ms
            diag["cleanup_ms"] = worker.cleanup_ms
            diag["decision_ms"] = round((time.monotonic() - start) * 1000, 3)
            diag["cleanup_overrun"] = (
                worker.cleanup_ms > 0 and time.monotonic() >= start + seconds
            )
            results.append(deliver(prediction, start, start + seconds, publish, slots))
    return results


def run_rag(questions, kb, manifest, seconds, publish=None):
    return run_batch(questions, partial(build_service, kb, manifest), seconds, publish)
