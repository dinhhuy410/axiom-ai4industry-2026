import argparse
import json
import sys
from pathlib import Path

from .mock_adapters import mock_answer, mock_retrieve
from .runner import run_inference


def reject_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key!r}")
        result[key] = value
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["mock", "rag"], required=True)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="RAG: use - for local deadline frames (decode with src.core.delivery.receive), or a path for an archival array",
    )
    parser.add_argument("--kb", type=Path)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--seconds", type=float, default=60)
    args = parser.parse_args()

    try:
        questions = json.loads(
            args.input.read_text(encoding="utf-8"),
            object_pairs_hook=reject_duplicate_keys,
        )
    except (OSError, ValueError) as exc:
        parser.error(f"Cannot read input: {exc}")
    if not isinstance(questions, list):
        parser.error("Input must be a JSON array")

    if args.mode == "rag":
        from .delivery import PipeWriter
        from .rag import run_rag

        if not args.kb or not args.manifest:
            parser.error("rag requires --kb and --manifest")

        stream = str(args.output) == "-"
        try:
            rows = run_rag(
                questions,
                args.kb,
                args.manifest,
                args.seconds,
                PipeWriter(sys.stdout.fileno()) if stream else None,
            )
        except (ValueError, RuntimeError, OSError) as exc:
            parser.error(str(exc))
        if not stream:
            args.output.write_text(
                json.dumps(rows, ensure_ascii=False, allow_nan=False), encoding="utf-8"
            )
        return int(any(row["status"] == "ERROR" for row in rows))

    for index, question in enumerate(questions):
        if not isinstance(question, dict):
            parser.error(f"Question {index}: must be an object")
        if not isinstance(question.get("id"), str):
            parser.error(f"Question {index}: id must be a string")
        if not isinstance(question.get("stem"), str):
            parser.error(f"Question {index}: stem must be a string")
        if not isinstance(question.get("attachments"), list):
            parser.error(f"Question {index}: attachments must be a list")

        options = question.get("options")
        if isinstance(options, dict) and any(
            not isinstance(value, str) for value in options.values()
        ):
            parser.error(f"Question {index}: option values must be strings")

    predictions = run_inference(
        questions,
        retrieve=mock_retrieve,
        answer=mock_answer,
        top_k=1,
    )
    args.output.write_text(
        json.dumps(predictions, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return int(any(prediction["status"] == "ERROR" for prediction in predictions))


if __name__ == "__main__":
    raise SystemExit(main())
