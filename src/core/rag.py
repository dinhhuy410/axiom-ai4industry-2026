"""Candidate local entry point. Load optional dependencies in the child only."""

import os
import re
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


# Wording Qwen documents for ending a thinking budget early.
_FORCE_ANSWER = (
    "\n\nConsidering the limited time by the user, I have to give the solution "
    "based on the thinking directly now.\n"
)
_CALC_HINT = re.compile(
    r"(?i)(tính|bằng bao nhiêu|xấp xỉ|tỷ số|tỉ số|"
    r"\d[\d.,]*\s*(?:k|m|g|µ|μ|u|n)?(?:bit|bps|baud|byte|b/s|hz|s|m|v|a|Ω|ohm|db|%)\b)"
)


def needs_calculation(question):
    text = question.get("stem", "") + "\n" + "\n".join(question.get("options", {}).values())
    return bool(_CALC_HINT.search(text))


class ThinkingChat:
    """Optional Qwen3 thinking pass with a token and time cap, then a short greedy answer.

    The answerer only reads choices[0].message.content, so the reply keeps that shape.
    Retries (more than one user turn) and questions without thinking use the plain path.
    """

    def __init__(self, model, plain, think_formatter, limit, mode, tokens, seconds, temperature=0.6):
        self.model = model
        self.plain = plain
        self.formatter = think_formatter
        self.limit = limit
        self.mode = mode
        self.tokens = tokens
        self.seconds = seconds
        self.temperature = temperature
        self.enabled = False
        self.last = None

    def select(self, question):
        flag = question.get("think")
        if flag is None:
            flag = self.mode == "all" or (self.mode == "calc" and needs_calculation(question))
        self.enabled = bool(flag) and self.tokens > 0
        self.last = {"used": False}

    def create_chat_completion(self, **kwargs):
        messages = kwargs["messages"]
        if not self.enabled or len(messages) != 2:
            return self.plain.create_chat_completion(**kwargs)
        from llama_cpp import StoppingCriteriaList

        answer_tokens = kwargs["max_tokens"]
        prompt = self.formatter(messages=messages).prompt
        used = len(self.model.tokenize(prompt.encode("utf8"), add_bos=True, special=True))
        room = self.limit - used - answer_tokens - 96
        budget = min(self.tokens, room)
        if budget < 128:
            return self.plain.create_chat_completion(**kwargs)

        started = time.monotonic()
        deadline = started + self.seconds
        state = {"timed_out": False}

        def out_of_time(input_ids, logits):
            if time.monotonic() >= deadline:
                state["timed_out"] = True
                return True
            return False

        first = self.model.create_completion(
            prompt,
            max_tokens=budget,
            temperature=self.temperature,
            top_p=0.95,
            top_k=20,
            min_p=0.0,
            repeat_penalty=1.0,
            seed=1234,
            stop=["</think>"],
            stopping_criteria=StoppingCriteriaList([out_of_time]),
        )
        thought = first["choices"][0]["text"]
        finished = first["choices"][0]["finish_reason"] == "stop" and not state["timed_out"]
        closing = "</think>\n\n" if finished else _FORCE_ANSWER + "</think>\n\n"
        second = self.model.create_completion(
            prompt + thought + closing,
            max_tokens=answer_tokens,
            temperature=0.0,
            stop=["<|im_end|>"],
        )
        content = second["choices"][0]["text"].strip()
        self.last = {
            "used": True,
            "think_tokens": first["usage"]["completion_tokens"],
            "think_ms": round((time.monotonic() - started) * 1000),
            "forced": not finished,
            "raw": content[:64],
        }
        return {"choices": [{"message": {"role": "assistant", "content": content}}]}


def build_service(kb, manifest):
    sys.addaudithook(block_network)
    from llama_cpp.llama_chat_format import Jinja2ChatFormatter
    from src.data.kb_candidate.package import Candidate
    from src.inference.grounded_mcq import (
        GroundedMCQAnswerer,
        validate_evidence_chunks,
    )
    from src.inference.local_llm import LocalLLMAnswerer
    from src.retrieval.context import build_evidence_context
    from src.retrieval.evidence import BM25EvidenceRetriever

    adapter = BM25EvidenceRetriever(candidate=Candidate(kb))
    # CUDA is mandatory for this image.
    gpu_layers = int(os.getenv("AXIOM_GPU_LAYERS", "-1"))
    n_ctx = int(os.getenv("AXIOM_N_CTX", "8192"))
    top_k = int(os.getenv("AXIOM_TOP_K", "7"))
    evidence_tokens = int(os.getenv("AXIOM_EVIDENCE_TOKENS", "1600"))
    # all: every question gets a capped reasoning pass.
    think_mode = os.getenv("AXIOM_THINK", "all")
    if think_mode not in {"off", "calc", "all"}:
        raise RuntimeError("AXIOM_THINK must be off, calc or all")
    think_tokens = int(os.getenv("AXIOM_THINK_TOKENS", "4096"))
    think_seconds = float(os.getenv("AXIOM_THINK_SECONDS", "30"))
    think_temperature = float(os.getenv("AXIOM_THINK_TEMP", "0.6"))
    settings = {"manifest_path": manifest, "n_ctx": n_ctx, "n_gpu_layers": gpu_layers}
    from src.inference.cuda_guard import load_cuda
    model = load_cuda(LocalLLMAnswerer(verify_checksum=True, **settings))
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
    think_fmt = Jinja2ChatFormatter(
        template=template,
        eos_token="<|im_end|>",
        bos_token="",
        stop_token_ids=[model.token_eos()],
    )
    chat = ThinkingChat(
        model,
        CheckedChat(model, fmt, n_ctx),
        think_fmt,
        n_ctx,
        think_mode,
        think_tokens,
        think_seconds,
        think_temperature,
    )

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
            if len(model.tokenize(text.encode(), add_bos=False, special=True)) <= evidence_tokens:
                selected.append(row)
        return selected

    def answer_for(client):
        answerer = GroundedMCQAnswerer(
            llm_client=client, max_retries=1, allow_llm_prior_fallback=False, **settings
        ).answer

        def answer(question, evidence):
            chat.select(question)
            choices, diagnostics = answerer(question, evidence)
            diagnostics["thinking"] = chat.last
            return choices, diagnostics

        return answer

    return V2Service(retrieve, answer_for, chat, top_k=top_k)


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
