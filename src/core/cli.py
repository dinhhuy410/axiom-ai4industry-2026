import argparse
import json
from pathlib import Path

from .mock_adapters import mock_answer, mock_retrieve
from .runner import run_inference


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["mock"], required=True)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    try:
        questions = json.loads(args.input.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        parser.error(f"Cannot read input: {exc}")
    if not isinstance(questions, list):
        parser.error("Input must be a JSON array")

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
    args.output.write_text(json.dumps(predictions, ensure_ascii=False, indent=2), encoding="utf-8")
    return int(any(prediction["status"] == "ERROR" for prediction in predictions))


if __name__ == "__main__":
    raise SystemExit(main())
