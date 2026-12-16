"""Diagnostic benchmark: stem_only vs stem_options vs both on the real KB.

Reports retrieval behaviour only (overlap, unique chunks/pages, latency and
context size). It does NOT report Recall@k, MRR or accuracy: there are no
reviewed relevance labels, so those are N/A. Context size uses the same
character proxy as T13 without a tokenizer; it is not a model token count.

Usage (repository root, offline, no index rebuild)::

    python -B -m src.retrieval.variant_benchmark \
        --kb-root received_data --questions tests/fixtures/kb_retrieval_questions.jsonl \
        --output benchmark_variants.json
"""

import argparse
import hashlib
import json
import platform
import statistics
import subprocess
import sys
import time
from pathlib import Path

from .context import build_evidence_context, evidence_pages
from .evidence import QUERY_VARIANTS, BM25EvidenceRetriever
from .query_variants import build_query_variants

CANDIDATE_RELATIVE = Path("data/knowledge_base_candidates/selected_candidate")
MODES = {"stem_only": ("stem_only",), "stem_options": ("stem_options",), "both": QUERY_VARIANTS}
TOKEN_PROXY = "char_estimate=(len+2)//3 (T13 fallback); NOT a model tokenizer"


def char_estimate(text: str) -> int:
    return max(1, (len(text) + 2) // 3)


def load_questions(paths):
    """Load Contract v2 questions; invalid ones are reported, never repaired."""
    questions, rejected = [], []
    for path in paths:
        for number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            item = json.loads(line)
            try:
                build_query_variants(item)
            except ValueError as exc:
                rejected.append({"file": str(path), "line": number, "id": item.get("id"), "reason": str(exc)})
                continue
            questions.append(item)
    return questions, rejected


def _load_candidate(kb_root: Path, kb_code: Path | None):
    repo = Path(__file__).resolve().parents[2]
    for location in (repo / "src" / "data", kb_code):
        if location and (Path(location) / "kb_candidate" / "package.py").is_file():
            sys.path.insert(0, str(location))
            from kb_candidate.package import Candidate
            return Candidate(kb_root / CANDIDATE_RELATIVE)
    raise RuntimeError("Candidate code not found: merge Data PR #19 (src/data) or pass --kb-code")


def _git_commit() -> str | None:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def _summary(values):
    ordered = sorted(values)
    p95 = ordered[min(len(ordered) - 1, round(0.95 * (len(ordered) - 1)))] if ordered else None
    return {
        "mean": round(statistics.fmean(ordered), 3) if ordered else None,
        "median": round(statistics.median(ordered), 3) if ordered else None,
        "p95": round(p95, 3) if ordered else None,
        "max": round(ordered[-1], 3) if ordered else None,
    }


def run(kb, questions, *, top_k: int, token_budget: int, repeats: int):
    retriever = BM25EvidenceRetriever(candidate=kb)
    rows = []
    for question in questions:
        row = {"id": question["id"], "question_type": question["question_type"], "modes": {}}
        for mode, variants in MODES.items():
            timings = []
            for _ in range(repeats):
                start = time.perf_counter()
                records = retriever.retrieve(question, top_k=top_k, variants=variants)
                timings.append((time.perf_counter() - start) * 1000.0)
            context = build_evidence_context(records, token_budget=token_budget, token_counter=char_estimate)
            pages = sorted({page for record in records for page in evidence_pages(record)})
            row["modes"][mode] = {
                "chunk_ids": [record["chunk_id"] for record in records],
                "pages": pages,
                "latency_ms_median": round(statistics.median(timings), 3),
                "selected_count": context["metadata"]["selected_count"],
                "omitted_count": context["metadata"]["omitted_count"],
                "evidence_status": context["metadata"]["evidence_status"],
                "context_chars": len(context["context"]),
                "context_tokens_proxy": context["metadata"]["token_count"],
            }
        stem_ids = set(row["modes"]["stem_only"]["chunk_ids"])
        option_ids = set(row["modes"]["stem_options"]["chunk_ids"])
        union = stem_ids | option_ids
        row["stem_vs_options"] = {
            "overlap": len(stem_ids & option_ids),
            "jaccard": round(len(stem_ids & option_ids) / len(union), 3) if union else None,
        }
        rows.append(row)

    aggregate = {}
    for mode in MODES:
        per_mode = [row["modes"][mode] for row in rows]
        aggregate[mode] = {
            "latency_ms": _summary([item["latency_ms_median"] for item in per_mode]),
            "unique_chunks_mean": round(statistics.fmean(len(item["chunk_ids"]) for item in per_mode), 3) if per_mode else None,
            "pages_mean": round(statistics.fmean(len(item["pages"]) for item in per_mode), 3) if per_mode else None,
            "context_tokens_proxy": _summary([item["context_tokens_proxy"] for item in per_mode]),
            "no_evidence_questions": sum(item["evidence_status"] == "no_evidence" for item in per_mode),
        }
    jaccards = [row["stem_vs_options"]["jaccard"] for row in rows if row["stem_vs_options"]["jaccard"] is not None]
    aggregate["stem_vs_options_jaccard"] = _summary(jaccards)
    return rows, aggregate


def to_markdown(report) -> str:
    lines = [
        "| Mode | Latency median ms | p95 ms | Unique chunks | Pages | Context tokens (proxy) median | No evidence |",
        "|---|---|---|---|---|---|---|",
    ]
    for mode in MODES:
        item = report["aggregate"][mode]
        lines.append(
            f"| {mode} | {item['latency_ms']['median']} | {item['latency_ms']['p95']} | {item['unique_chunks_mean']} "
            f"| {item['pages_mean']} | {item['context_tokens_proxy']['median']} | {item['no_evidence_questions']} |"
        )
    jaccard = report["aggregate"]["stem_vs_options_jaccard"]
    lines += [
        "",
        f"stem_only vs stem_options top-{report['config']['top_k']} Jaccard: median {jaccard['median']}, mean {jaccard['mean']}",
        f"Questions: {report['questions']} (rejected: {len(report['rejected_questions'])}). "
        "Recall@k / MRR / accuracy: N/A (no reviewed relevance labels).",
    ]
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--kb-root", type=Path, required=True,
                        help="directory containing data/knowledge_base_candidates/selected_candidate")
    parser.add_argument("--kb-code", type=Path, help="directory containing kb_candidate if src/data is absent")
    parser.add_argument("--questions", type=Path, nargs="+", required=True, help="Contract v2 question JSONL files")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--token-budget", type=int, default=1500)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--output", type=Path, help="write the full JSON report here")
    args = parser.parse_args(argv)
    if args.top_k < 1 or args.token_budget < 0 or args.repeats < 1:
        parser.error("top-k and repeats must be >= 1; token-budget must be >= 0")

    start = time.perf_counter()
    kb = _load_candidate(args.kb_root, args.kb_code)
    load_seconds = time.perf_counter() - start
    questions, rejected = load_questions(args.questions)
    if not questions:
        parser.error("no valid Contract v2 questions")
    rows, aggregate = run(kb, questions, top_k=args.top_k, token_budget=args.token_budget, repeats=args.repeats)
    manifest = args.kb_root / CANDIDATE_RELATIVE / "manifest.json"
    report = {
        "benchmark": "query_variant_diagnostics_v1",
        "metrics_not_reported": "Recall@k, MRR, accuracy: N/A without reviewed relevance labels",
        "config": {"top_k": args.top_k, "token_budget": args.token_budget, "repeats": args.repeats,
                   "token_counter": TOKEN_PROXY, "merge": "rank interleave, stem_only first"},
        "provenance": {
            "git_commit": _git_commit(),
            "candidate_id": kb.manifest.get("candidate_id"),
            "candidate_manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest(),
            "question_files": {str(path): hashlib.sha256(Path(path).read_bytes()).hexdigest() for path in args.questions},
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "processor": platform.processor(),
        },
        "kb_load_seconds": round(load_seconds, 3),
        "questions": len(questions),
        "rejected_questions": rejected,
        "aggregate": aggregate,
        "per_question": rows,
    }
    if args.output:
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(to_markdown(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
