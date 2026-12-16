"""Runner giả để kiểm thử harness khi chưa có/không muốn phụ thuộc runtime thật.

KHÔNG đọc nhãn, KHÔNG phải baseline accuracy. Dùng runtime mock của Huy (PR #17) khi đã merge:
  python -m src.evaluation run --runner <module_của_PR17>:<hàm> ...

  - answer        : chọn phương án có nhiều từ trùng với câu hỏi nhất (heuristic rẻ, tất định)
  - answer_flaky  : như trên nhưng cố tình sinh lỗi (exception, output sai, câu chậm) để test harness
  - run_inference : bản batch của answer
"""
from __future__ import annotations

import re
import time

CHOICES = ("A", "B", "C", "D")


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"\w+", str(text).lower()) if len(t) > 2}


def answer(question: dict) -> dict:
    stem = _tokens(question["stem"])
    scores = {c: len(stem & _tokens(question["options"][c])) for c in CHOICES}
    choice = max(CHOICES, key=lambda c: (scores[c], -CHOICES.index(c)))
    return {"id": question["id"], "choice": choice, "status": "OK",
            "diagnostics": {"overlap_scores": scores}}


def answer_flaky(question: dict) -> dict:
    n = sum(map(ord, question["id"])) % 7
    if n == 0:
        raise RuntimeError("mock model crash")
    if n == 1:
        return {"id": question["id"], "choice": "E", "status": "OK"}  # output sai format
    if n == 2:
        return {"id": question["id"], "choice": None, "status": "ERROR", "error_code": "MODEL_LOAD"}
    if n == 3:
        time.sleep(0.3)  # câu chậm, dùng với --timeout 0.1 để test TIMEOUT
    return answer(question)


def run_inference(questions: list[dict]) -> list[dict]:
    return [answer(q) for q in questions]


def answer_v2(question: dict) -> dict:
    """Mock runner theo Contract v2: hỗ trợ single_choice, multiple_choice, true_false."""
    options = question.get("options") or {}
    keys = list(options.keys())
    if not keys:
        return {"id": question["id"], "choices": [], "status": "ERROR", "error_code": "INVALID_QUESTION"}
    stem = _tokens(question["stem"])
    scores = {k: len(stem & _tokens(options[k])) for k in keys}
    qtype = question.get("question_type", "single_choice")
    ranked = sorted(keys, key=lambda k: (-scores[k], keys.index(k)))
    if qtype == "multiple_choice":
        positive = [k for k in ranked if scores[k] > 0]
        picked = positive[:2] if len(positive) >= 2 else ranked[:1]
        choices = [k for k in keys if k in set(picked)]
    else:
        choices = [ranked[0]]
    return {"id": question["id"], "choices": choices, "status": "OK",
            "diagnostics": {"overlap_scores": scores}}


def run_inference_v2_mock(questions: list[dict]) -> list[dict]:
    return [answer_v2(q) for q in questions]
