"""Đọc/ghi Question, Label, Prediction (JSONL / JSON / CSV), luôn UTF-8.

Hỗ trợ cả Contract v1 (single-choice A/B/C/D) và Contract v2 (single_choice, multiple_choice, true_false):
  Question v1   = {"id", "stem", "options": {"A","B","C","D"}, "topic"?, "attachments"?}
  Question v2   = {"id", "question_type": single_choice|multiple_choice|true_false, "stem",
                   "options": {key: text, ...}, "attachments": [...], "topic"?, "qtype"?}
  Label         = {"id", "answer": "A"|"A,C"|["A","C"], "answers"?: [...],
                   "status": VERIFIED|DRAFT|DISPUTED, "source_id"?}
  Prediction v1 = {"id", "choice": "A|B|C|D"|None, "status": OK|ERROR|TIMEOUT, "error_code"?, "diagnostics"?}
  Prediction v2 = {"id", "choices": list[str], "status": OK|ERROR|TIMEOUT, "error_code"?, "diagnostics"?}
"""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

CHOICES = ("A", "B", "C", "D")
QUESTION_TYPES = ("single_choice", "multiple_choice", "true_false")


def parse_choices(raw) -> list[str]:
    """Chuẩn hóa đáp án dạng list/tuple/str (vd. 'A', 'A,C', ['A','C']) về list[str] giữ thứ tự."""
    if raw is None:
        return []
    if isinstance(raw, (list, tuple)):
        return [str(x).strip() for x in raw if str(x).strip()]
    s = str(raw).strip()
    if not s:
        return []
    if "," in s or ";" in s:
        sep = "," if "," in s else ";"
        return [part.strip() for part in s.split(sep) if part.strip()]
    return [s]


def prediction_choices(pred: dict) -> list[str]:
    """Lấy danh sách lựa chọn từ Prediction (tương thích cả v2 `choices` và v1 `choice`)."""
    if "choices" in pred and isinstance(pred["choices"], list):
        return [str(x).strip() for x in pred["choices"] if str(x).strip()]
    choice = pred.get("choice")
    if choice in (None, ""):
        return []
    return parse_choices(choice)


def label_answers(label: dict) -> list[str]:
    """Lấy danh sách đáp án đúng từ Label (tương thích cả v1 `answer` và v2 `answers`)."""
    if "answers" in label and isinstance(label["answers"], list):
        return [str(x).strip() for x in label["answers"] if str(x).strip()]
    return parse_choices(label.get("answer"))


def canonical_answer_str(answers: list[str]) -> str:
    """Chuỗi chuẩn đại diện tập đáp án (vd. 'A' hoặc 'A,C')."""
    return ",".join(sorted(answers)) if len(answers) > 1 else (answers[0] if answers else "")


def read_records(path: str | Path) -> list[dict]:
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".jsonl":
        with path.open(encoding="utf-8-sig") as f:
            return [json.loads(line) for line in f if line.strip()]
    if suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if isinstance(data, dict):  # {"questions": [...]} hoặc {"data": [...]}
            data = next((v for v in data.values() if isinstance(v, list)), [])
        return list(data)
    if suffix == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as f:
            return [dict(r) for r in csv.DictReader(f)]
    raise ValueError(f"Định dạng không hỗ trợ: {path} (dùng .jsonl/.json/.csv)")


def write_jsonl(path: str | Path, records: list[dict]) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with Path(path).open("w", encoding="utf-8", newline="\n") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def write_json(path: str | Path, obj) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def file_sha256(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def normalize_question(r: dict) -> dict:
    """Chấp nhận vài biến thể tên trường phổ biến; giữ nguyên các trường lạ."""
    q = dict(r)
    q["id"] = str(r.get("id", r.get("qid", ""))).strip()
    q["stem"] = r.get("stem", r.get("question", ""))
    opts = r.get("options")
    if isinstance(opts, list) and len(opts) == 4:
        opts = dict(zip(CHOICES, opts))
    if not isinstance(opts, dict):
        opts = {c: r[c] for c in CHOICES if c in r}
        for c in CHOICES:
            q.pop(c, None)
    q["options"] = opts
    q.pop("question", None)
    return q


def load_questions(path: str | Path) -> list[dict]:
    return [normalize_question(r) for r in read_records(path)]


def load_labels(path: str | Path | None, questions: list[dict] | None = None) -> dict[str, dict]:
    """Nhãn từ file riêng; nếu không có file thì lấy trường answer/answers trong file câu hỏi.

    Nhãn thiếu `status` được coi là VERIFIED (ví dụ đáp án chính thức của BTC).
    """
    if path:
        records = read_records(path)
    else:
        records = [q for q in (questions or []) if q.get("answers") or q.get("answer")]
    labels = {}
    for r in records:
        raw = r.get("answers") if r.get("answers") is not None else r.get("answer", r.get("label", r.get("choice", "")))
        ans_list = parse_choices(raw)
        if not ans_list:
            continue
        labels[str(r["id"]).strip()] = {
            "answer": canonical_answer_str(ans_list),
            "answers": ans_list,
            "status": str(r.get("status") or "VERIFIED").upper(),
            "source_id": r.get("source_id"),
        }
    return labels


def load_predictions(path: str | Path) -> list[dict]:
    preds = []
    for r in read_records(path):
        p = dict(r)
        p["id"] = str(r.get("id", "")).strip()
        if "choices" in p and isinstance(p["choices"], list):
            p.setdefault("status", "OK" if p["choices"] else "ERROR")
        else:
            if "choice" not in p:  # file kiểu id,answer
                p["choice"] = r.get("answer")
            if p.get("choice") in ("", None):
                p["choice"] = None
            p.setdefault("status", "OK" if p["choice"] is not None else "ERROR")
        if "latency_s" in p and p["latency_s"] not in (None, ""):
            p["latency_s"] = float(p["latency_s"])
        preds.append(p)
    return preds
