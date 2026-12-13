"""Deterministic Evidence deduplication and token-budgeted context assembly."""

import json
import math
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from copy import deepcopy
from typing import Any


TokenCounter = Callable[[str], int]
_VARIANT_ORDER = {"stem_only": 0, "stem_options": 1}


def _validate_evidence(record: Any, index: int) -> dict:
    if not isinstance(record, Mapping):
        raise ValueError(f"evidence at index {index} must be a mapping")
    if "provenance" in record:
        raise ValueError(
            f"evidence at index {index} contains nested provenance; pass flat Evidence records to avoid data loss"
        )
    for field in ("source_id", "chunk_id", "text", "rank", "raw_score", "retriever", "selected_reason"):
        if field not in record:
            raise ValueError(f"evidence at index {index} is missing {field}")
    for field in ("source_id", "chunk_id", "text", "retriever", "selected_reason"):
        value = record[field]
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"evidence at index {index} field {field} must be a non-empty string")
    source_span = record.get("source_span")
    if source_span is not None and not isinstance(source_span, Mapping):
        raise ValueError(f"evidence at index {index} field source_span must be a mapping or null")
    if isinstance(record["rank"], bool) or not isinstance(record["rank"], int) or record["rank"] < 1:
        raise ValueError(f"evidence at index {index} field rank must be a positive integer")
    score = record["raw_score"]
    if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score):
        raise ValueError(f"evidence at index {index} field raw_score must be a finite number")
    if "query_variant" in record and (
        not isinstance(record["query_variant"], str) or not record["query_variant"].strip()
    ):
        raise ValueError(f"evidence at index {index} field query_variant must be a non-empty string when provided")
    normalized = dict(record)
    if isinstance(source_span, Mapping):
        normalized["source_span"] = dict(source_span)
    return deepcopy(normalized)


def _variant_key(record: Mapping) -> tuple[int, str]:
    variant = record.get("query_variant")
    return (_VARIANT_ORDER.get(variant, 2), variant or "")


def _canonical_record(record: Mapping, *, include_score: bool) -> str:
    value = dict(record)
    if not include_score:
        value.pop("raw_score", None)
    if isinstance(value.get("source_span"), Mapping):
        value["source_span"] = dict(value["source_span"])
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError("Evidence fields must contain JSON-compatible provenance values") from exc


def _record_order_key(record: Mapping) -> tuple:
    # Raw scores are only a final tie-break for the same variant, rank, chunk,
    # and retriever. They are never compared across variants or retrievers.
    return (
        *_variant_key(record),
        record["rank"],
        record["source_id"],
        record["chunk_id"],
        record["text"],
        record["retriever"],
        _canonical_record(record, include_score=False),
        record["raw_score"],
    )


def _deduplicate(records: list[dict]) -> list[dict]:
    """Group identical source/chunk/text and retain sorted flat provenance."""
    ordered = sorted(records, key=_record_order_key)
    groups: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    for record in ordered:
        identity = (record["source_id"], record["chunk_id"], record["text"])
        groups[identity].append(record)

    deduplicated = []
    for (source_id, chunk_id, text), provenance in groups.items():
        representative = deepcopy(provenance[0])
        representative["provenance"] = deepcopy(provenance)
        group_order = min(_record_order_key(item) for item in provenance)
        deduplicated.append((group_order, source_id, chunk_id, text, representative))
    deduplicated.sort(key=lambda item: (item[0], item[1], item[2], item[3]))
    return [item[4] for item in deduplicated]


def _render(records: list[dict]) -> str:
    blocks = []
    for record in records:
        provenance = [
            {key: item[key] for key in (
                "source_id", "chunk_id", "source_span", "query_variant", "retriever", "rank", "raw_score",
                "selected_reason",
            ) if key in item}
            for item in record["provenance"]
        ]
        header = json.dumps(
            {"source_id": record["source_id"], "chunk_id": record["chunk_id"], "provenance": provenance},
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        blocks.append(f"[Evidence {header}]\n{record['text']}")
    return "\n\n".join(blocks)


def build_evidence_context(
    evidence: Iterable[Mapping],
    *,
    token_budget: int,
    token_counter: TokenCounter,
) -> dict:
    """Build context without truncating evidence; oversized chunks are reported.

    ``token_counter`` must be supplied by the caller (for example, the actual
    model tokenizer). Tests may inject a deterministic stub but it is not a
    model-token estimate.
    """
    if isinstance(token_budget, bool) or not isinstance(token_budget, int) or token_budget < 0:
        raise ValueError("token_budget must be a non-negative integer")
    if not callable(token_counter):
        raise ValueError("token_counter must be callable")

    records = [_validate_evidence(record, index) for index, record in enumerate(evidence)]
    unique = _deduplicate(records)

    def count_tokens(text: str) -> int:
        count = token_counter(text)
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            raise ValueError("token_counter must return a non-negative integer")
        return count

    selected: list[dict] = []
    omitted: list[dict] = []
    for candidate in unique:
        proposed = selected + [candidate]
        if count_tokens(_render(proposed)) <= token_budget:
            selected.append(candidate)
        else:
            skipped = deepcopy(candidate)
            skipped["omission_reason"] = "token_budget_exceeded"
            omitted.append(skipped)

    context_text = _render(selected)
    return {
        "context": context_text,
        "selected_evidence": selected,
        "omitted_evidence": omitted,
        "metadata": {
            "evidence_status": "no_evidence" if not records else "unknown_quality",
            "token_budget": token_budget,
            "token_count": count_tokens(context_text),
            "selected_count": len(selected),
            "omitted_count": len(omitted),
        },
    }
