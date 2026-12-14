"""Phân tích câu sai, so sánh 2 run (paired), và test hoán vị A/B/C/D (OPTION-ROBUSTNESS-06)."""
from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

from . import metrics as M
from .io import (CHOICES, canonical_answer_str, label_answers, load_labels,
                 load_predictions, load_questions, prediction_choices, write_json)

# Nhóm nguyên nhân sai, theo thứ tự ưu tiên khi chẩn đoán
CATEGORIES = {
    "timeout": "Runtime quá thời gian",
    "runtime_error": "Runtime lỗi/crash (không có đáp án)",
    "format_invalid": "Output không phải A/B/C/D",
    "no_evidence": "Retrieval không trả evidence nào",
    "retrieval_miss": "Evidence không chứa nguồn đúng (source_id nhãn)",
    "reasoning_error": "Evidence có nguồn đúng nhưng LLM chọn sai",
    "wrong_unknown_cause": "Sai, runner không ghi diagnostics evidence",
}


def evidence_sources(pred: dict) -> list[str] | None:
    """Lấy danh sách source_id evidence từ diagnostics; None nếu runner không ghi."""
    d = pred.get("diagnostics") or {}
    if "evidence" in d:
        return [str(e.get("source_id") or e.get("chunk_id", "")).split(":")[0] if isinstance(e, dict) else str(e)
                for e in d["evidence"] or []]
    if "evidence_sources" in d:
        return [str(s) for s in d["evidence_sources"] or []]
    return None


def classify(pred: dict, label: dict, question: dict | None = None) -> str:
    status = pred.get("status", "MISSING")
    if status == "TIMEOUT":
        return "timeout"
    if status != "OK":
        return "runtime_error"
    p_choices = prediction_choices(pred)
    valid_opts = set((question.get("options") or {}).keys()) if question and question.get("options") else set(CHOICES)
    qtype = (question.get("question_type") if question else None) or "single_choice"
    if (
        not p_choices
        or len(p_choices) != len(set(p_choices))
        or any(c not in valid_opts for c in p_choices)
        or (qtype in ("single_choice", "true_false") and len(p_choices) != 1)
    ):
        return "format_invalid"
    srcs = evidence_sources(pred)
    if srcs is None:
        return "wrong_unknown_cause"
    if not srcs:
        return "no_evidence"
    if label.get("source_id") and str(label["source_id"]) not in srcs:
        return "retrieval_miss"
    return "reasoning_error"


def _load_run(run_dir: Path, questions_path=None, labels_path=None):
    meta = json.loads((run_dir / "meta.json").read_text(encoding="utf-8")) if (run_dir / "meta.json").exists() else {}
    qpath = questions_path or meta.get("questions_path")
    if not qpath:
        raise ValueError(f"Không biết file câu hỏi của run {run_dir}; truyền --questions")
    questions = load_questions(qpath)
    labels = load_labels(labels_path or meta.get("labels_path"), questions)
    preds = load_predictions(run_dir / "predictions.jsonl")
    return meta, questions, labels, preds


def analyze_run(run_dir, questions_path=None, labels_path=None) -> dict:
    run_dir = Path(run_dir)
    _, questions, labels, preds = _load_run(run_dir, questions_path, labels_path)
    pred_by_id = {p["id"]: p for p in preds}
    wrong, cat_counts, topic_wrong, qtype_wrong = [], Counter(), Counter(), Counter()
    hit, hit_n = 0, 0
    for q in questions:
        lab = labels.get(q["id"])
        if not lab or lab["status"] == "DISPUTED":
            continue
        p = pred_by_id.get(q["id"], {"id": q["id"], "status": "MISSING", "choice": None})
        srcs = evidence_sources(p)
        if lab.get("source_id") and srcs is not None:
            hit_n += 1
            hit += str(lab["source_id"]) in srcs
        if M.is_correct(p, lab):
            continue
        cat = classify(p, lab, q)
        cat_counts[cat] += 1
        topic_wrong[q.get("topic") or "unknown"] += 1
        qtype_wrong[q.get("qtype") or "unknown"] += 1
        pred_str = canonical_answer_str(prediction_choices(p)) or None
        wrong.append({"id": q["id"], "question_type": q.get("question_type", "single_choice"),
                      "topic": q.get("topic", ""), "qtype": q.get("qtype", ""),
                      "category": cat, "gold": canonical_answer_str(label_answers(lab)),
                      "gold_list": label_answers(lab), "pred_list": prediction_choices(p),
                      "pred": pred_str, "status": p.get("status"), "error_code": p.get("error_code"),
                      "label_status": lab["status"], "gold_source": lab.get("source_id"), "evidence_sources": srcs,
                      "stem": q["stem"], "options": q["options"], "latency_s": p.get("latency_s")})

    summary = {"n_wrong": len(wrong), "by_category": dict(cat_counts.most_common()),
               "by_topic": dict(topic_wrong.most_common()), "by_qtype": dict(qtype_wrong.most_common()),
               "retrieval_source_hit_rate": round(hit / hit_n, 4) if hit_n else None, "retrieval_hit_n": hit_n}
    write_json(run_dir / "errors.json", {"summary": summary, "wrong": wrong})
    with (run_dir / "errors.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "topic", "category", "gold", "pred", "status", "error_code", "gold_source", "evidence_sources", "stem"])
        for e in wrong:
            w.writerow([e["id"], e["topic"], e["category"], e["gold"], e["pred"] or "", e["status"], e["error_code"] or "",
                        e["gold_source"] or "", ";".join(e["evidence_sources"] or []), e["stem"][:200]])
    (run_dir / "errors.md").write_text(_errors_markdown(run_dir.name, summary, wrong), encoding="utf-8")
    return summary


def _errors_markdown(name, summary, wrong) -> str:
    out = [f"# Phân tích câu sai — `{name}`", "", f"Tổng câu sai: **{summary['n_wrong']}**", "",
           "| Nhóm nguyên nhân | Số câu | Ý nghĩa |", "|---|---|---|"]
    out += [f"| {c} | {n} | {CATEGORIES[c]} |" for c, n in summary["by_category"].items()]
    out += ["", "Theo chủ đề: " + ", ".join(f"{t}={n}" for t, n in summary["by_topic"].items()),
            "", "Theo dạng câu: " + ", ".join(f"{t}={n}" for t, n in summary["by_qtype"].items())]
    if summary["retrieval_source_hit_rate"] is not None:
        out.append(f"Retrieval source hit rate: {summary['retrieval_source_hit_rate']:.2%} (n={summary['retrieval_hit_n']})")
    by_cat = defaultdict(list)
    for e in wrong:
        by_cat[e["category"]].append(e)
    for cat in summary["by_category"]:
        out += ["", f"## {cat} — {CATEGORIES[cat]}", ""]
        for e in by_cat[cat]:
            out.append(f"### {e['id']} ({e['topic']}) — gold {e['gold']}, pred {e['pred'] or e['status']}")
            out.append("")
            out.append(e["stem"])
            out.append("")
            gold_set = set(e.get("gold_list") or [e["gold"]])
            pred_set = set(e.get("pred_list") or ([e["pred"]] if e["pred"] else []))
            for c, text in e["options"].items():
                mark = " ✅ gold" if c in gold_set else ""
                mark += " ❌ pred" if c in pred_set else ""
                out.append(f"- **{c}.** {text}{mark}")
            if e["evidence_sources"] is not None:
                out.append(f"- Evidence: {e['evidence_sources']} | nguồn nhãn: {e['gold_source']}")
            out.append("")
    return "\n".join(out)


def compare_runs(run_a, run_b, questions_path=None, labels_path=None) -> dict:
    """So sánh cặp trên cùng bộ câu (A = baseline, B = candidate)."""
    run_a, run_b = Path(run_a), Path(run_b)
    meta_a, questions, labels, preds_a = _load_run(run_a, questions_path, labels_path)
    meta_b, _, _, preds_b = _load_run(run_b, questions_path, labels_path)
    if meta_a.get("questions_sha256") and meta_a.get("questions_sha256") != meta_b.get("questions_sha256"):
        print("CẢNH BÁO: hai run dùng file câu hỏi khác nhau — so sánh không hợp lệ")
    if meta_a.get("env", {}).get("gpu") != meta_b.get("env", {}).get("gpu"):
        print("CẢNH BÁO: khác phần cứng — không so latency trực tiếp (MODEL-FAIR-TEST-04)")
    pa, pb = {p["id"]: p for p in preds_a}, {p["id"]: p for p in preds_b}
    groups = defaultdict(list)
    for q in questions:
        lab = labels.get(q["id"])
        if not lab or lab["status"] == "DISPUTED":
            continue
        ca = M.is_correct(pa.get(q["id"], {}), lab)
        cb = M.is_correct(pb.get(q["id"], {}), lab)
        groups[{(1, 1): "both_correct", (0, 0): "both_wrong", (0, 1): "fixed", (1, 0): "regressed"}[(ca, cb)]].append(q["id"])
    ma = M.compute_metrics(questions, preds_a, labels)
    mb = M.compute_metrics(questions, preds_b, labels)
    return {
        "baseline": str(run_a), "candidate": str(run_b),
        "accuracy": [ma["accuracy"], mb["accuracy"]],
        "mean_latency_s": [ma["latency"]["mean_s"], mb["latency"]["mean_s"]],
        "p95_latency_s": [ma["latency"]["p95_s"], mb["latency"]["p95_s"]],
        "errors": [len(preds_a) - ma["status_counts"].get("OK", 0), len(preds_b) - mb["status_counts"].get("OK", 0)],
        "counts": {k: len(v) for k, v in groups.items()},
        "fixed": groups["fixed"], "regressed": groups["regressed"],
        "mcnemar_p": round(M.mcnemar_exact_p(len(groups["regressed"]), len(groups["fixed"])), 4),
    }


def permute_question(q: dict, shift: int) -> tuple[dict, dict]:
    """Dịch vòng phương án; trả về (câu mới, map key_mới -> key_gốc)."""
    keys = list(q["options"].keys())
    n = len(keys)
    mapping = {keys[i]: keys[(i + shift) % n] for i in range(n)}
    new_q = dict(q)
    new_q["id"] = f"{q['id']}~p{shift}" if shift else q["id"]
    new_q["options"] = {new: q["options"][old] for new, old in mapping.items()}
    return new_q, mapping


def permutation_test(fn, questions: list[dict], labels: dict, mode="single", timeout_s=60.0) -> dict:
    from .harness import run_questions  # tránh import vòng

    clean = [{k: v for k, v in q.items() if k not in ("answer", "answers", "label", "explanation", "source_id")}
             for q in questions]
    mapped = defaultdict(list)  # id -> tập đáp án quy về key gốc của từng hoán vị
    raw_letters = Counter()
    acc_by_shift = {}
    for shift in range(4):
        variants, maps = zip(*(permute_question(q, shift) for q in clean))
        preds, _ = run_questions(fn, list(variants), mode, timeout_s)
        correct = n = 0
        for q, mp, p in zip(clean, maps, preds):
            p_choices = prediction_choices(p) if p.get("status") == "OK" else []
            if p_choices:
                for ch in p_choices:
                    raw_letters[ch] += 1
                orig_list = [mp.get(ch) for ch in p_choices]
                orig = tuple(sorted(orig_list)) if all(orig_list) else None
            else:
                raw_letters["NONE"] += 1
                orig = None
            mapped[q["id"]].append(orig)
            lab = labels.get(q["id"])
            if lab and lab["status"] != "DISPUTED":
                n += 1
                gold_tuple = tuple(sorted(label_answers(lab)))
                correct += orig == gold_tuple
        acc_by_shift[shift] = round(correct / n, 4) if n else None
    consistent = [qid for qid, v in mapped.items() if None not in v and len(set(v)) == 1]
    dist_keys = list(CHOICES) + sorted(k for k in raw_letters if k not in CHOICES and k != "NONE") + ["NONE"]
    return {
        "n_questions": len(clean),
        "consistency_rate": round(len(consistent) / len(clean), 4) if clean else None,
        "accuracy_by_shift": acc_by_shift,
        "raw_letter_distribution": {c: raw_letters[c] for c in dist_keys},
        "inconsistent_ids": [qid for qid in mapped if qid not in set(consistent)],
    }
