"""Tính accuracy, latency, lỗi, phân bố đáp án.

Quy tắc (LABEL-ADJUDICATION-04): nhãn DISPUTED bị loại khỏi accuracy; câu lỗi/timeout tính là SAI
(giống BTC chấm: không có đáp án = không có điểm). accuracy=None (N/A) khi không có nhãn.
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict

from .io import CHOICES, canonical_answer_str, label_answers, prediction_choices


def percentile(values: list[float], p: float) -> float | None:
    """Percentile kiểu nearest-rank (p trong 0..100)."""
    if not values:
        return None
    s = sorted(values)
    k = max(0, math.ceil(p / 100 * len(s)) - 1)
    return s[k]


def latency_stats(latencies: list[float], total_runtime_s: float | None = None) -> dict:
    if not latencies:
        return {"n": 0, "mean_s": None, "p50_s": None, "p95_s": None, "max_s": None,
                "total_runtime_s": total_runtime_s, "throughput_qps": None}
    total = total_runtime_s if total_runtime_s is not None else sum(latencies)
    return {
        "n": len(latencies),
        "mean_s": round(sum(latencies) / len(latencies), 4),
        "p50_s": round(percentile(latencies, 50), 4),
        "p95_s": round(percentile(latencies, 95), 4),
        "max_s": round(max(latencies), 4),
        "total_runtime_s": round(total, 4),
        "throughput_qps": round(len(latencies) / total, 4) if total > 0 else None,
    }


def is_correct(pred: dict, label: dict) -> bool:
    """Exact-match: hỗ trợ cả v1 (`choice`) và v2 (`choices`, kể cả `multiple_choice`)."""
    if pred.get("status") != "OK":
        return False
    p_choices = prediction_choices(pred)
    g_answers = label_answers(label)
    if not p_choices or not g_answers:
        return False
    if len(p_choices) != len(set(p_choices)):
        return False
    return set(p_choices) == set(g_answers)


def compute_metrics(questions: list[dict], predictions: list[dict], labels: dict[str, dict],
                    total_runtime_s: float | None = None) -> dict:
    pred_by_id = {p["id"]: p for p in predictions}
    status_counts = Counter(p.get("status") for p in predictions)
    error_codes = Counter(p.get("error_code") for p in predictions if p.get("status") != "OK")

    scored = [q for q in questions
              if q["id"] in labels and labels[q["id"]]["status"] != "DISPUTED"]
    correct_ids = {q["id"] for q in scored
                   if q["id"] in pred_by_id and is_correct(pred_by_id[q["id"]], labels[q["id"]])}

    def acc(qs):
        return round(sum(q["id"] in correct_ids for q in qs) / len(qs), 4) if qs else None

    verified = [q for q in scored if labels[q["id"]]["status"] == "VERIFIED"]

    def breakdown(field, default="unknown"):
        groups = defaultdict(list)
        for q in scored:
            groups[q.get(field) or default].append(q)
        lat = {p["id"]: p.get("latency_s") for p in predictions}
        out = {}
        for g, qs in sorted(groups.items()):
            ls = [lat[q["id"]] for q in qs if isinstance(lat.get(q["id"]), (int, float))]
            out[g] = {"n": len(qs), "accuracy": acc(qs),
                      "mean_latency_s": round(sum(ls) / len(ls), 4) if ls else None}
        return out

    confusion = defaultdict(Counter)  # gold -> pred
    pred_dist = Counter()
    gold_dist = Counter()
    for p in predictions:
        for c in prediction_choices(p):
            pred_dist[c] += 1
    for q in scored:
        p = pred_by_id.get(q["id"], {})
        g_list = label_answers(labels[q["id"]])
        for c in g_list:
            gold_dist[c] += 1
        p_str = canonical_answer_str(prediction_choices(p)) or "NONE"
        g_str = canonical_answer_str(g_list) or "NONE"
        confusion[g_str][p_str] += 1

    dist_keys = list(CHOICES) + sorted(k for k in (set(pred_dist) | set(gold_dist)) if k not in CHOICES)

    lat = [p["latency_s"] for p in predictions if isinstance(p.get("latency_s"), (int, float))]
    return {
        "n_questions": len(questions),
        "n_predictions": len(predictions),
        "status_counts": dict(status_counts),
        "error_codes": dict(error_codes),
        "accuracy": acc(scored),  # None = N/A (không có nhãn)
        "accuracy_verified_only": acc(verified),
        "n_scored": len(scored),
        "n_correct": len(correct_ids),
        "label_status_counts": dict(Counter(l["status"] for qid, l in labels.items())),
        "accuracy_by_question_type": breakdown("question_type", default="single_choice"),
        "accuracy_by_topic": breakdown("topic"),   # lĩnh vực: network/plc/...
        "accuracy_by_qtype": breakdown("qtype"),   # dạng câu: concept/troubleshooting/calculation/log_analysis/command
        "pred_choice_distribution": {c: pred_dist[c] for c in dist_keys},
        "gold_choice_distribution": {c: gold_dist[c] for c in dist_keys},
        "confusion_gold_to_pred": {g: dict(c) for g, c in sorted(confusion.items())},
        "latency": latency_stats(lat, total_runtime_s),
    }


def mcnemar_exact_p(b: int, c: int) -> float:
    """McNemar exact (binomial) hai phía: b = chỉ A đúng, c = chỉ B đúng."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def summary_lines(m: dict) -> list[str]:
    lat = m["latency"]
    acc = "N/A (không có nhãn)" if m["accuracy"] is None else f"{m['accuracy']:.2%} ({m['n_correct']}/{m['n_scored']})"
    lines = [
        f"Số câu: {m['n_questions']} | prediction: {m['n_predictions']} | status: {m['status_counts']}",
        f"Accuracy: {acc}",
    ]
    if m["accuracy_verified_only"] is not None and m["accuracy_verified_only"] != m["accuracy"]:
        lines.append(f"Accuracy (chỉ nhãn VERIFIED): {m['accuracy_verified_only']:.2%}")
    if m["label_status_counts"].get("DRAFT"):
        lines.append(f"CẢNH BÁO: {m['label_status_counts']['DRAFT']} nhãn DRAFT chưa review — số accuracy chỉ để tham khảo")
    if lat["n"]:
        lines.append(f"Latency/câu: mean {lat['mean_s']}s | p50 {lat['p50_s']}s | p95 {lat['p95_s']}s | max {lat['max_s']}s")
        lines.append(f"Tổng thời gian: {lat['total_runtime_s']}s | throughput {lat['throughput_qps']} câu/s")
    if m["error_codes"]:
        lines.append(f"Mã lỗi: {m['error_codes']}")
    lines.append(f"Phân bố đáp án dự đoán: {m['pred_choice_distribution']} | gold: {m['gold_choice_distribution']}")
    return lines
