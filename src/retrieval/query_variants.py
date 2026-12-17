"""Deterministic query construction for Contract v2 Question mappings."""

from collections.abc import Mapping


QUESTION_TYPES = {"single_choice", "multiple_choice", "true_false"}


def build_query_variants(question: Mapping) -> dict[str, str]:
    """Build ``stem_only`` and ``stem_options`` without changing question text."""
    if not isinstance(question, Mapping):
        raise ValueError("question must be a mapping")

    question_id = question.get("id")
    if not isinstance(question_id, str) or not question_id.strip():
        raise ValueError("question.id must be a non-empty string")

    question_type = question.get("question_type")
    if not isinstance(question_type, str) or question_type not in QUESTION_TYPES:
        raise ValueError("question.question_type must be single_choice, multiple_choice, or true_false")

    stem = question.get("stem")
    if not isinstance(stem, str) or not stem.strip():
        raise ValueError("question.stem must be a non-empty string")

    options = question.get("options")
    if not isinstance(options, Mapping) or not options:
        raise ValueError("question.options must be a non-empty mapping")
    for label, text in options.items():
        if not isinstance(label, str) or not isinstance(text, str):
            raise ValueError("question.options keys and values must be strings")

    attachments = question.get("attachments")
    if not isinstance(attachments, list):
        raise ValueError("question.attachments must be a list")
    if attachments:
        raise ValueError("non-empty question.attachments are unsupported")

    # Labels and this structural marker are metadata, not search terms. For
    # example, tokenizing an "A:" label creates the common token "a", which
    # can produce BM25 hits unrelated to the option text.
    options_text = "\n".join(options[label] for label in sorted(options))
    return {
        "stem_only": stem,
        "stem_options": f"{stem}\n{options_text}",
    }
