"""Evaluation-only runner against the already warm local BTC web service."""
import http.client
import json
import os
import time

HEADERS = {"single_choice": "Câu hỏi:", "multiple_choice": "Câu hỏi (có nhiều đáp án đúng):",
           "true_false": "Câu hỏi (đúng hay sai?):"}


def clipboard(q):
    kind = q["question_type"]
    text = HEADERS[kind] + " " + q["stem"]
    if kind == "true_false":
        if len(q["options"]) != 2 or {v.strip().casefold() for v in q["options"].values()} != {"đúng", "sai"}:
            raise ValueError("BTC true/false needs semantic Đúng/Sai options")
        return text
    return text + "\nĐáp án:\n" + "\n".join(f"{k}. {v}" for k,v in q["options"].items())


def failure(q, reason):
    return {"id": q["id"], "status": "ERROR", "choices": [],
            "error_code": "INFERENCE_ERROR", "diagnostics": {"reason": reason}}


def map_result(q, data):
    if data.get("id") != q["id"] or data.get("status") != "OK":
        return failure(q, "invalid_or_failed_response")
    labels = data.get("choices")
    if q["question_type"] == "true_false":
        texts = data.get("answer_texts")
        if not isinstance(texts, list) or len(texts) != 1 or not isinstance(texts[0], str):
            return failure(q, "invalid_true_false_response")
        labels = [k for k,v in q["options"].items() if v.strip().casefold() == texts[0].strip().casefold()]
    if (not isinstance(labels, list) or not labels or any(not isinstance(k,str) or k not in q["options"] for k in labels)
            or len(set(labels)) != len(labels)
            or (q["question_type"] != "multiple_choice" and len(labels) != 1)):
        return failure(q, "invalid_labels")
    return {"id": q["id"], "status": "OK", "choices": labels, "diagnostics": {
        "evidence_ids": data.get("evidence_ids", []),
        "server_elapsed_ms": data.get("elapsed_ms")}}


def answer_v2(question):
    # Loopback only. No label file is read by this adapter.
    started = time.monotonic()
    conn = http.client.HTTPConnection("127.0.0.1", int(os.environ.get("AXIOM_EVAL_PORT", "8000")), timeout=60)
    try:
        conn.request("POST", "/answer", body=json.dumps({"id": question["id"], "text": clipboard(question)}, ensure_ascii=False).encode("utf-8"),
                     headers={"Content-Type": "application/json"})
        response = conn.getresponse()
        raw = response.read(65537)
        if time.monotonic() >= started + 60:
            row = failure(question, "receiver_deadline")
        elif response.status != 200 or len(raw) > 65536:
            row = failure(question, "http_error")
        else:
            row = map_result(question, json.loads(raw))
    except (OSError, ValueError, TypeError, KeyError, http.client.HTTPException):
        row = failure(question, "receiver_error")
    finally:
        conn.close()
    row["diagnostics"]["latency_ms"] = round((time.monotonic()-started)*1000, 3)
    return row
