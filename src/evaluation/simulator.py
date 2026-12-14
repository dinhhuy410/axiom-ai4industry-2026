"""Timed Match Simulator (R1-05 / BTC-DEC-03): mô phỏng phiên thi đối kháng ≤90s/câu.

Ghi chú tuân thủ:
  - Quy tắc đối kháng theo slide BTC tháng 12: tối đa 90s/câu, đúng ghi điểm, sai chuyển lượt.
  - Mục tiêu nội bộ nháp (CHANGE-03): p95 ≤ 30s, max ≤ 60s, hard cap ≤ 90s/câu.
  - Luật tính điểm trận/hòa chính thức chờ BTC xác nhận; đây là mô phỏng kỹ thuật nội bộ.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from . import harness as H
from . import metrics as M
from .io import (canonical_answer_str, file_sha256, label_answers, load_labels,
                 load_questions, prediction_choices, write_json)

DEFAULT_HARD_CAP_S = 90.0
DEFAULT_SOFT_MAX_S = 60.0
DEFAULT_SOFT_P95_S = 30.0


def simulate_match(
    fn,
    questions: list[dict],
    labels: dict[str, dict] | None = None,
    *,
    hard_cap_s: float = DEFAULT_HARD_CAP_S,
    soft_max_s: float = DEFAULT_SOFT_MAX_S,
    soft_p95_s: float = DEFAULT_SOFT_P95_S,
    offline: bool = True,
    progress: bool = False,
) -> dict:
    """Chạy từng câu với hard_cap_s (timeout) và đánh giá tuân thủ ngân sách thời gian + chuỗi lượt."""
    labels = labels or {}
    clean = [{k: v for k, v in q.items() if k not in ("answer", "answers", "label", "explanation", "source_id")}
             for q in questions]

    net_at_start = H.internet_reachable()
    with H.OfflineGuard() if offline else H._NullCtx() as guard:
        preds, total_runtime_s = H.run_questions(fn, clean, mode="single", timeout_s=hard_cap_s, progress=progress)

    metrics, issues = H.evaluate_run(questions, preds, labels, total_runtime_s)
    pred_by_id = {p["id"]: p for p in preds}

    turns = []
    score = 0
    turns_passed = 0
    streak = 0
    max_streak = 0
    n_over_soft_max = 0
    n_over_hard_cap = 0

    for idx, q in enumerate(questions, 1):
        qid = q["id"]
        p = pred_by_id.get(qid, {"id": qid, "status": "MISSING", "choices": []})
        lat = float(p.get("latency_s") or 0.0)
        within_hard = p.get("status") != "TIMEOUT" and lat <= hard_cap_s
        within_soft = within_hard and lat <= soft_max_s
        if not within_hard:
            n_over_hard_cap += 1
        if not within_soft:
            n_over_soft_max += 1

        lab = labels.get(qid)
        scored = bool(lab and lab.get("status") != "DISPUTED")
        if scored:
            correct = within_hard and M.is_correct(p, lab)
            if correct:
                outcome = "SCORE"
                score += 1
                streak += 1
                max_streak = max(max_streak, streak)
            else:
                outcome = "PASS_TURN"
                turns_passed += 1
                streak = 0
        else:
            correct = None
            outcome = "PASS_TURN" if not within_hard or p.get("status") != "OK" else "UNSCORED"
            if outcome == "PASS_TURN":
                turns_passed += 1
                streak = 0

        turns.append({
            "turn": idx,
            "id": qid,
            "question_type": q.get("question_type", "single_choice"),
            "status": p.get("status"),
            "error_code": p.get("error_code"),
            "pred": canonical_answer_str(prediction_choices(p)),
            "gold": canonical_answer_str(label_answers(lab)) if lab else "",
            "correct": correct,
            "latency_s": round(lat, 4),
            "within_soft_max": within_soft,
            "within_hard_cap": within_hard,
            "turn_outcome": outcome,
        })

    lat_stats = metrics["latency"]
    p95 = lat_stats.get("p95_s")
    max_lat = lat_stats.get("max_s")
    p95_ok = (p95 is None) or (p95 <= soft_p95_s)
    max_ok = (max_lat is None) or (max_lat <= soft_max_s)
    hard_ok = n_over_hard_cap == 0

    return {
        "note": (
            "Mô phỏng nội bộ theo slide BTC tháng 12 (<=90s/câu, đúng ghi điểm, sai chuyển lượt); "
            "mục tiêu p95<=30s, max<=60s là ngưỡng nháp nội bộ, chưa phải quy định chính thức BTC."
        ),
        "budgets": {
            "hard_cap_s": hard_cap_s,
            "soft_max_s": soft_max_s,
            "soft_p95_s": soft_p95_s,
        },
        "offline": {
            "guard_enabled": offline,
            "internet_reachable_at_start": net_at_start,
            "violations": sorted(set(guard.violations)) if offline else None,
        },
        "match_summary": {
            "n_questions": len(questions),
            "n_scored": metrics["n_scored"],
            "score": score,
            "turns_passed": turns_passed,
            "max_streak": max_streak,
            "accuracy": metrics["accuracy"],
            "accuracy_by_question_type": metrics["accuracy_by_question_type"],
            "n_over_soft_max": n_over_soft_max,
            "n_over_hard_cap": n_over_hard_cap,
            "p95_within_soft_target": p95_ok,
            "max_within_soft_target": max_ok,
            "all_within_hard_cap": hard_ok,
            "format_errors": metrics["format_issue_count"]["ERROR"],
        },
        "latency": lat_stats,
        "turns": turns,
        "format_issues": issues,
    }


def run_simulation(
    questions_path,
    runner_spec: str,
    labels_path=None,
    *,
    hard_cap_s: float = DEFAULT_HARD_CAP_S,
    soft_max_s: float = DEFAULT_SOFT_MAX_S,
    soft_p95_s: float = DEFAULT_SOFT_P95_S,
    limit: int | None = None,
    name: str | None = None,
    out_root=None,
    offline: bool = True,
) -> tuple[Path, dict]:
    questions = load_questions(questions_path)[:limit] if limit else load_questions(questions_path)
    labels = load_labels(labels_path, questions)
    fn = H.load_runner(runner_spec)
    result = simulate_match(
        fn, questions, labels,
        hard_cap_s=hard_cap_s, soft_max_s=soft_max_s, soft_p95_s=soft_p95_s, offline=offline,
    )
    result["meta"] = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "runner": runner_spec,
        "questions_path": str(questions_path),
        "questions_sha256": file_sha256(questions_path),
        "labels_path": str(labels_path) if labels_path else None,
        "env": H.environment_info(),
    }
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir = Path(out_root or H.DEFAULT_RUNS_DIR) / f"{stamp}_sim_{name or runner_spec.split(':')[0].split('.')[-1]}"
    out_dir.mkdir(parents=True, exist_ok=True)
    write_json(out_dir / "simulation.json", result)

    ms = result["match_summary"]
    lat = result["latency"]
    md = [
        f"# Timed Match Simulation — `{out_dir.name}`",
        "",
        f"> {result['note']}",
        "",
        f"- Runner: `{runner_spec}` | Hard cap: `{hard_cap_s}s` | Soft max: `{soft_max_s}s` | Soft p95: `{soft_p95_s}s`",
        f"- Score (mô phỏng): **{ms['score']}/{ms['n_scored']}** | Chuyển lượt: **{ms['turns_passed']}** | Chuỗi đúng dài nhất: **{ms['max_streak']}**",
        f"- Latency: mean `{lat['mean_s']}s` | p95 `{lat['p95_s']}s` (≤{soft_p95_s}s: `{ms['p95_within_soft_target']}`) | max `{lat['max_s']}s` (≤{soft_max_s}s: `{ms['max_within_soft_target']}`)",
        f"- Vượt hard cap ({hard_cap_s}s): **{ms['n_over_hard_cap']}** | Vượt soft max ({soft_max_s}s): **{ms['n_over_soft_max']}** | Lỗi format: **{ms['format_errors']}**",
        "",
        "## Chi tiết từng lượt",
        "",
        "| # | id | type | gold | pred | status | latency (s) | outcome |",
        "|---|---|---|---|---|---|---|---|",
        *[
            f"| {t['turn']} | {t['id']} | {t['question_type']} | {t['gold']} | {t['pred']} | {t['status']} | {t['latency_s']} | {t['turn_outcome']} |"
            for t in result["turns"]
        ],
        "",
    ]
    (out_dir / "simulation.md").write_text("\n".join(md), encoding="utf-8")
    return out_dir, result
