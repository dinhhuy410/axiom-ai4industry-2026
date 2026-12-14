"""Kiểm tra format: bộ câu hỏi, prediction nội bộ (Contract v1 & v2), và file nộp bài.

Mỗi lỗi là dict {"level": ERROR|WARN, "code", "id", "msg"}. ERROR = sai hợp đồng.
"""
from __future__ import annotations

from collections import Counter

from .io import CHOICES, QUESTION_TYPES, label_answers, parse_choices

STATUSES = {"OK", "ERROR", "TIMEOUT"}


def _issue(level, code, qid, msg):
    return {"level": level, "code": code, "id": qid, "msg": msg}


def validate_questions(questions: list[dict]) -> list[dict]:
    issues = []
    counts = Counter(q["id"] for q in questions)
    for q in questions:
        qid = q["id"]
        if not qid:
            issues.append(_issue("ERROR", "MISSING_ID", qid, "Câu hỏi thiếu id"))
        if counts[qid] > 1:
            issues.append(_issue("ERROR", "DUPLICATE_ID", qid, f"id lặp {counts[qid]} lần"))
        if not str(q.get("stem", "")).strip():
            issues.append(_issue("ERROR", "EMPTY_STEM", qid, "Thiếu nội dung câu hỏi"))

        opts = q.get("options") or {}
        has_v2_type = "question_type" in q and q.get("question_type") is not None
        if has_v2_type:
            qtype = q["question_type"]
            if qtype not in QUESTION_TYPES:
                issues.append(_issue("ERROR", "BAD_QUESTION_TYPE", qid, f"question_type không hợp lệ: {qtype!r}"))
            if not isinstance(opts, dict) or len(opts) < 2:
                issues.append(_issue("ERROR", "BAD_OPTIONS", qid, f"options phải là dict >= 2 phương án, có: {sorted(opts) if isinstance(opts, dict) else opts!r}"))
            elif qtype == "true_false" and len(opts) != 2:
                issues.append(_issue("ERROR", "BAD_OPTIONS", qid, f"true_false phải có đúng 2 phương án, có: {sorted(opts)}"))
            elif any(not isinstance(k, str) or not k.strip() or not isinstance(v, str) or not v.strip() for k, v in opts.items()):
                issues.append(_issue("ERROR", "EMPTY_OPTION", qid, "Có key hoặc nội dung phương án rỗng"))
            elif len({str(v).strip().lower() for v in opts.values()}) < len(opts):
                issues.append(_issue("WARN", "DUPLICATE_OPTION", qid, "Hai phương án trùng nội dung"))
        else:
            if sorted(opts) != list(CHOICES):
                issues.append(_issue("ERROR", "BAD_OPTIONS", qid, f"Phương án phải đúng A-D, có: {sorted(opts)}"))
            elif any(not str(v).strip() for v in opts.values()):
                issues.append(_issue("ERROR", "EMPTY_OPTION", qid, "Có phương án rỗng"))
            elif len({str(v).strip().lower() for v in opts.values()}) < 4:
                issues.append(_issue("WARN", "DUPLICATE_OPTION", qid, "Hai phương án trùng nội dung"))

        if q.get("attachments"):
            issues.append(_issue("WARN", "HAS_ATTACHMENT", qid, "Có attachments — runtime phải xử lý hoặc báo UNSUPPORTED_ATTACHMENT"))
    return _dedupe(issues)


def validate_labels(labels: dict[str, dict], questions: list[dict]) -> list[dict]:
    issues = []
    q_by_id = {q["id"]: q for q in questions}
    for qid, lab in labels.items():
        ans_list = label_answers(lab)
        q = q_by_id.get(qid)
        if q and q.get("question_type"):
            qtype = q["question_type"]
            valid_opts = set((q.get("options") or {}).keys())
            if (
                not ans_list
                or len(ans_list) != len(set(ans_list))
                or any(a not in valid_opts for a in ans_list)
                or (qtype in ("single_choice", "true_false") and len(ans_list) != 1)
            ):
                issues.append(_issue("ERROR", "BAD_LABEL", qid, f"Nhãn không hợp lệ cho {qtype}: {ans_list!r}"))
        else:
            if len(ans_list) != 1 or ans_list[0] not in CHOICES:
                issues.append(_issue("ERROR", "BAD_LABEL", qid, f"Nhãn không hợp lệ: {lab.get('answer')!r}"))
        if lab["status"] not in {"VERIFIED", "DRAFT", "DISPUTED"}:
            issues.append(_issue("WARN", "BAD_LABEL_STATUS", qid, f"status lạ: {lab['status']}"))
        if qid not in q_by_id:
            issues.append(_issue("WARN", "LABEL_UNKNOWN_ID", qid, "Nhãn cho id không có trong bộ câu hỏi"))
    return issues


def validate_predictions(predictions: list[dict], questions: list[dict]) -> list[dict]:
    """Kiểm prediction nội bộ (Contract v1 `choice` và Contract v2 `choices`): đủ id, đúng thứ tự, không bịa đáp án khi lỗi."""
    issues = []
    q_by_id = {q["id"]: q for q in questions}
    qids = [q["id"] for q in questions]
    pids = [p["id"] for p in predictions]
    pcount = Counter(pids)
    for qid in qids:
        if pcount[qid] == 0:
            issues.append(_issue("ERROR", "MISSING_PREDICTION", qid, "Không có prediction"))
    for qid, n in pcount.items():
        if n > 1:
            issues.append(_issue("ERROR", "DUPLICATE_PREDICTION", qid, f"Có {n} prediction"))
        if qid not in set(qids):
            issues.append(_issue("ERROR", "UNKNOWN_ID", qid, "Prediction cho id không có trong đề"))
    common = [i for i in pids if i in set(qids)]
    expected = [i for i in qids if i in set(pids)]
    if common != expected:
        issues.append(_issue("ERROR", "ORDER_CHANGED", None, "Thứ tự prediction khác thứ tự câu hỏi"))

    for p in predictions:
        status = p.get("status")
        if status not in STATUSES:
            issues.append(_issue("ERROR", "BAD_STATUS", p["id"], f"status lạ: {status!r}"))
            continue

        if "choices" in p:  # Contract v2
            choices = p.get("choices")
            q = q_by_id.get(p["id"])
            valid_opts = set((q.get("options") or {}).keys()) if q and q.get("options") else set(CHOICES)
            qtype = (q.get("question_type") if q else None) or "single_choice"
            if not isinstance(choices, list):
                issues.append(_issue("ERROR", "INVALID_CHOICE", p["id"], f"choices phải là list, nhận {choices!r}"))
            elif status == "OK":
                if (
                    not choices
                    or any(not isinstance(c, str) for c in choices)
                    or len(choices) != len(set(choices))
                    or any(c not in valid_opts for c in choices)
                    or (qtype in ("single_choice", "true_false") and len(choices) != 1)
                ):
                    issues.append(_issue("ERROR", "INVALID_CHOICE", p["id"], f"status OK nhưng choices={choices!r} không hợp lệ cho {qtype}"))
            else:
                if choices:
                    issues.append(_issue("ERROR", "FAKE_CHOICE_ON_ERROR", p["id"], f"status {status} nhưng vẫn có choices={choices!r}"))
                elif not p.get("error_code"):
                    issues.append(_issue("WARN", "MISSING_ERROR_CODE", p["id"], "Lỗi không có error_code"))
        else:  # Contract v1
            choice = p.get("choice")
            if status == "OK" and choice not in CHOICES:
                issues.append(_issue("ERROR", "INVALID_CHOICE", p["id"], f"status OK nhưng choice={choice!r}"))
            elif status != "OK" and choice is not None:
                issues.append(_issue("ERROR", "FAKE_CHOICE_ON_ERROR", p["id"], f"status {status} nhưng vẫn có choice={choice!r}"))
            elif status != "OK" and not p.get("error_code"):
                issues.append(_issue("WARN", "MISSING_ERROR_CODE", p["id"], "Lỗi không có error_code"))
    return _dedupe(issues)


def validate_submission(rows: list[dict], questions: list[dict]) -> list[dict]:
    """File nộp cuối: mỗi câu đúng 1 dòng, đáp án hợp lệ theo loại câu, đúng thứ tự.

    Định dạng BTC chưa công bố; mặc định kiểm cột id + answer (hoặc choice/choices).
    """
    q_by_id = {q["id"]: q for q in questions}
    preds = []
    issues = []
    for r in rows:
        qid = str(r.get("id", "")).strip()
        raw = r.get("choices") if r.get("choices") is not None else r.get("answer", r.get("choice"))
        q = q_by_id.get(qid)
        if q and q.get("question_type"):
            ans_list = parse_choices(raw)
            qtype = q["question_type"]
            valid_opts = set((q.get("options") or {}).keys())
            if not ans_list:
                issues.append(_issue("ERROR", "MISSING_ANSWER", qid, "Câu bỏ trống — chắc chắn mất điểm"))
            elif (
                len(ans_list) != len(set(ans_list))
                or any(a not in valid_opts for a in ans_list)
                or (qtype in ("single_choice", "true_false") and len(ans_list) != 1)
            ):
                issues.append(_issue("ERROR", "INVALID_ANSWER", qid, f"Đáp án không hợp lệ cho {qtype}: {raw!r}"))
            preds.append({"id": qid, "choices": ans_list or [next(iter(valid_opts), "A")], "status": "OK"})
        else:
            if raw in (None, ""):
                issues.append(_issue("ERROR", "MISSING_ANSWER", qid, "Câu bỏ trống — chắc chắn mất điểm"))
            elif raw not in CHOICES:
                issues.append(_issue("ERROR", "INVALID_ANSWER", qid, f"Đáp án không phải A/B/C/D: {raw!r}"))
            preds.append({"id": qid, "choice": raw if raw in CHOICES else "A", "status": "OK"})

    structural = [i for i in validate_predictions(preds, questions)
                  if i["code"] in {"MISSING_PREDICTION", "DUPLICATE_PREDICTION", "UNKNOWN_ID", "ORDER_CHANGED"}]
    return issues + structural


def has_errors(issues: list[dict]) -> bool:
    return any(i["level"] == "ERROR" for i in issues)


def format_issues(issues: list[dict], limit: int = 50) -> str:
    if not issues:
        return "OK — không có lỗi format."
    lines = [f"{len(issues)} vấn đề ({sum(i['level'] == 'ERROR' for i in issues)} ERROR):"]
    for i in issues[:limit]:
        lines.append(f"  [{i['level']}] {i['code']:<22} id={i['id']}  {i['msg']}")
    if len(issues) > limit:
        lines.append(f"  ... và {len(issues) - limit} vấn đề khác")
    return "\n".join(lines)


def _dedupe(issues):
    seen, out = set(), []
    for i in issues:
        key = (i["code"], i["id"])
        if key not in seen:
            seen.add(key)
            out.append(i)
    return out
