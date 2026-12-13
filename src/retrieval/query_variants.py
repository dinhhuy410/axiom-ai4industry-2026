"""Deterministic query construction for the provisional Question mapping."""

from collections.abc import Mapping


OPTION_ORDER = ("A", "B", "C", "D")


def build_query_variants(question: Mapping) -> dict[str, str]:
    """Build ``stem_only`` and ``stem_options`` queries from a Question mapping.

    The accepted fields follow the provisional example in the project blueprint;
    this function does not establish or replace a shared runtime contract.
    """
    if not isinstance(question, Mapping):
        raise ValueError("question must be a mapping")

    stem = question.get("stem")
    if not isinstance(stem, str) or not stem.strip():
        raise ValueError("question.stem must be a non-empty string")

    options = question.get("options")
    if not isinstance(options, Mapping):
        raise ValueError("question.options must be a mapping with keys A, B, C, and D")
    missing = [key for key in OPTION_ORDER if key not in options]
    extra = [key for key in options if key not in OPTION_ORDER]
    if missing or extra:
        raise ValueError(f"question.options must contain exactly A, B, C, and D (missing={missing}, extra={extra})")
    for key in OPTION_ORDER:
        value = options[key]
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"question.options[{key!r}] must be a non-empty string")

    stem_text = stem.strip()
    options_text = "\n".join(f"{key}: {options[key].strip()}" for key in OPTION_ORDER)
    return {
        "stem_only": stem_text,
        "stem_options": f"{stem_text}\nOptions:\n{options_text}",
    }
