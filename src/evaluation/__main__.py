"""CLI: python -m src.evaluation <lệnh> ...  (chạy từ thư mục gốc repo)

Lệnh:
  run        chạy runner trên bộ câu hỏi -> benchmarks/local/runs/<stamp>_<name>/
  score      chấm một file prediction có sẵn (vd. output của runtime)
  validate   kiểm format bộ câu hỏi (+ nhãn)
  check      kiểm file nộp bài: đủ id, đúng thứ tự, chỉ A/B/C/D
  analyze    phân tích câu sai của một run
  compare    so sánh baseline vs candidate (paired + McNemar)
  permute    test hoán vị A/B/C/D
  dedup      tìm câu gần trùng (trong bộ / giữa 2 bộ)
  split      chia dev/holdout theo nhóm
Mã thoát: 0 = OK, 1 = có lỗi format/ngưỡng, 2 = sai tham số.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import analyze as A
from . import dataset as D
from . import harness as H
from . import metrics as M
from . import simulator as S
from .io import load_labels, load_predictions, load_questions, read_records, write_json, write_jsonl
from .validate import (format_issues, has_errors, validate_labels, validate_questions, validate_submission)


def _print_json(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def cmd_run(a):
    out_dir, m = H.run_benchmark(a.questions, a.runner, a.labels, a.mode, a.timeout, a.limit, a.name,
                                 a.out, not a.allow_network, a.config)
    print("\n".join(M.summary_lines(m)))
    meta = json.loads((out_dir / "meta.json").read_text(encoding="utf-8"))
    if meta.get("offline_violations"):
        print(f"VI PHẠM OFFLINE: runner cố kết nối ra ngoài {meta['offline_violations']}")
    print(f"Format: {m['format_issue_count']} | Kết quả: {out_dir}")
    if not a.no_analyze and m["accuracy"] is not None:
        print(f"Câu sai: {A.analyze_run(out_dir)['by_category']} -> {out_dir / 'errors.md'}")
    fail = m["format_issue_count"]["ERROR"] > 0 or bool(meta.get("offline_violations"))
    if a.min_accuracy is not None and (m["accuracy"] or 0) < a.min_accuracy:
        print(f"FAIL: accuracy < {a.min_accuracy}")
        fail = True
    if a.max_p95 is not None and (m["latency"]["p95_s"] or 0) > a.max_p95:
        print(f"FAIL: p95 latency > {a.max_p95}s")
        fail = True
    return 1 if fail else 0


def cmd_score(a):
    questions = load_questions(a.questions)
    labels = load_labels(a.labels, questions)
    preds = load_predictions(a.predictions)
    m, issues = H.evaluate_run(questions, preds, labels)
    print("\n".join(M.summary_lines(m)))
    print(format_issues(issues))
    if a.out:
        write_json(a.out, {"metrics": m, "format_issues": issues})
    return 1 if has_errors(issues) else 0


def cmd_validate(a):
    questions = load_questions(a.questions)
    issues = validate_questions(questions)
    if a.labels or any(q.get("answer") for q in questions):
        labels = load_labels(a.labels, questions)
        issues += validate_labels(labels, questions)
        missing = [q["id"] for q in questions if q["id"] not in labels]
        print(f"{len(questions)} câu, {len(labels)} nhãn, thiếu nhãn: {len(missing)}")
    print(format_issues(issues))
    return 1 if has_errors(issues) else 0


def cmd_check(a):
    issues = validate_submission(read_records(a.submission), load_questions(a.questions))
    print(format_issues(issues))
    return 1 if has_errors(issues) else 0


def cmd_analyze(a):
    s = A.analyze_run(a.run, a.questions, a.labels)
    _print_json(s)
    print(f"Chi tiết: {Path(a.run) / 'errors.md'}")
    return 0


def cmd_compare(a):
    r = A.compare_runs(a.baseline, a.candidate, a.questions, a.labels)
    _print_json(r)
    if a.out:
        write_json(a.out, r)
    return 0


def cmd_permute(a):
    questions = load_questions(a.questions)[:a.limit] if a.limit else load_questions(a.questions)
    labels = load_labels(a.labels, questions)
    with H.OfflineGuard():
        r = A.permutation_test(H.load_runner(a.runner), questions, labels, a.mode, a.timeout)
    _print_json(r)
    if a.out:
        write_json(a.out, r)
    return 0


def cmd_dedup(a):
    qs = load_questions(a.questions)
    pairs = D.find_near_duplicates(qs, load_questions(a.against) if a.against else None, a.threshold)
    for p in pairs:
        print(f"{p['similarity']:.3f}  {p['id_a']}  <->  {p['id_b']}")
    print(f"{len(pairs)} cặp >= {a.threshold}")
    return 1 if pairs and a.fail_on_dup else 0


def cmd_split(a):
    dev, hold = D.split_dev_holdout(load_questions(a.questions), a.ratio, a.group_key)
    out = Path(a.out_dir)
    write_jsonl(out / "dev.jsonl", dev)
    write_jsonl(out / "holdout.jsonl", hold)
    print(f"dev={len(dev)} holdout={len(hold)} -> {out}")
    return 0


def cmd_simulate(a):
    out_dir, r = S.run_simulation(
        a.questions, a.runner, a.labels,
        hard_cap_s=a.hard_cap, soft_max_s=a.soft_max, soft_p95_s=a.soft_p95,
        limit=a.limit, name=a.name, out_root=a.out, offline=not a.allow_network,
    )
    ms = r["match_summary"]
    lat = r["latency"]
    print(f"Timed Simulation -> {out_dir}")
    print(f"Score: {ms['score']}/{ms['n_scored']} | Pass turn: {ms['turns_passed']} | Max streak: {ms['max_streak']}")
    print(f"Latency: mean={lat['mean_s']}s p95={lat['p95_s']}s max={lat['max_s']}s | over_hard_cap={ms['n_over_hard_cap']} | format_errors={ms['format_errors']}")
    fail = (
        ms["n_over_hard_cap"] > 0
        or ms["format_errors"] > 0
        or bool(r["offline"].get("violations"))
        or (a.strict_soft and (not ms["p95_within_soft_target"] or not ms["max_within_soft_target"]))
    )
    return 1 if fail else 0


def build_parser():
    p = argparse.ArgumentParser(prog="python -m src.evaluation", description="AXIOM eval harness")
    sub = p.add_subparsers(dest="cmd", required=True)

    def runner_args(s):
        s.add_argument("--questions", "-q", required=True)
        s.add_argument("--labels", "-l")
        s.add_argument("--runner", "-r", required=True, help="module.path:function")
        s.add_argument("--mode", choices=["single", "batch"], default="single")
        s.add_argument("--timeout", type=float, default=60.0, help="giây/câu")
        s.add_argument("--limit", type=int)

    s = sub.add_parser("run", help="chạy runner và chấm")
    runner_args(s)
    s.add_argument("--name")
    s.add_argument("--out", help="thư mục gốc lưu run")
    s.add_argument("--config", help="file JSON config của pipeline để lưu kèm run")
    s.add_argument("--allow-network", action="store_true", help="tắt offline guard")
    s.add_argument("--no-analyze", action="store_true")
    s.add_argument("--min-accuracy", type=float, help="gate: exit 1 nếu thấp hơn")
    s.add_argument("--max-p95", type=float, help="gate: exit 1 nếu p95 latency (s) cao hơn")
    s.set_defaults(fn=cmd_run)

    s = sub.add_parser("score", help="chấm file prediction có sẵn")
    s.add_argument("--questions", "-q", required=True)
    s.add_argument("--predictions", "-p", required=True)
    s.add_argument("--labels", "-l")
    s.add_argument("--out")
    s.set_defaults(fn=cmd_score)

    s = sub.add_parser("validate", help="kiểm format bộ câu hỏi/nhãn")
    s.add_argument("--questions", "-q", required=True)
    s.add_argument("--labels", "-l")
    s.set_defaults(fn=cmd_validate)

    s = sub.add_parser("check", help="kiểm file nộp bài")
    s.add_argument("--questions", "-q", required=True)
    s.add_argument("--submission", "-s", required=True)
    s.set_defaults(fn=cmd_check)

    s = sub.add_parser("analyze", help="phân tích câu sai")
    s.add_argument("--run", required=True)
    s.add_argument("--questions", "-q")
    s.add_argument("--labels", "-l")
    s.set_defaults(fn=cmd_analyze)

    s = sub.add_parser("compare", help="so sánh 2 run")
    s.add_argument("--baseline", required=True)
    s.add_argument("--candidate", required=True)
    s.add_argument("--questions", "-q")
    s.add_argument("--labels", "-l")
    s.add_argument("--out")
    s.set_defaults(fn=cmd_compare)

    s = sub.add_parser("permute", help="test hoán vị A/B/C/D")
    runner_args(s)
    s.add_argument("--out")
    s.set_defaults(fn=cmd_permute)

    s = sub.add_parser("dedup", help="tìm câu gần trùng")
    s.add_argument("--questions", "-q", required=True)
    s.add_argument("--against")
    s.add_argument("--threshold", type=float, default=0.8)
    s.add_argument("--fail-on-dup", action="store_true")
    s.set_defaults(fn=cmd_dedup)

    s = sub.add_parser("split", help="chia dev/holdout")
    s.add_argument("--questions", "-q", required=True)
    s.add_argument("--out-dir", required=True)
    s.add_argument("--ratio", type=float, default=0.3)
    s.add_argument("--group-key", default="group")
    s.set_defaults(fn=cmd_split)

    s = sub.add_parser("simulate", help="mô phỏng đối kháng giới hạn thời gian (<=90s/câu)")
    s.add_argument("--questions", "-q", required=True)
    s.add_argument("--labels", "-l")
    s.add_argument("--runner", "-r", required=True, help="module.path:function")
    s.add_argument("--hard-cap", type=float, default=S.DEFAULT_HARD_CAP_S, help="giới hạn cứng giây/câu (mặc định 90s)")
    s.add_argument("--soft-max", type=float, default=S.DEFAULT_SOFT_MAX_S, help="mục tiêu max nội bộ (mặc định 60s)")
    s.add_argument("--soft-p95", type=float, default=S.DEFAULT_SOFT_P95_S, help="mục tiêu p95 nội bộ (mặc định 30s)")
    s.add_argument("--strict-soft", action="store_true", help="exit 1 nếu vượt ngưỡng mục tiêu nội bộ p95/max")
    s.add_argument("--limit", type=int)
    s.add_argument("--name")
    s.add_argument("--out")
    s.add_argument("--allow-network", action="store_true")
    s.set_defaults(fn=cmd_simulate)
    return p


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):  # Windows console mặc định không phải UTF-8
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    a = build_parser().parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
