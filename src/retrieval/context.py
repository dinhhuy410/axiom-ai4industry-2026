"""Deterministic Evidence deduplication and token-budgeted context assembly."""

import json
import math
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from copy import deepcopy
from typing import Any


TokenCounter = Callable[[str], int]
_VARIANT_ORDER = {"stem_only": 0, "stem_options": 1}


def _normalize_json_value(value: Any) -> Any:
    """Copy Mapping/list metadata into JSON-native containers without loss."""
    if isinstance(value, Mapping):
        if any(not isinstance(key, str) for key in value):
            raise ValueError("Evidence mapping keys must be strings")
        return {key: _normalize_json_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_normalize_json_value(item) for item in value]
    if value is None or isinstance(value, (str, bool, int, float)):
        return deepcopy(value)
    raise ValueError("Evidence fields must contain JSON-compatible provenance values")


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
    if source_span is not None and not isinstance(source_span, (Mapping, list)):
        raise ValueError(f"evidence at index {index} field source_span must be a mapping, list, or null")
    if isinstance(record["rank"], bool) or not isinstance(record["rank"], int) or record["rank"] < 1:
        raise ValueError(f"evidence at index {index} field rank must be a positive integer")
    score = record["raw_score"]
    if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score):
        raise ValueError(f"evidence at index {index} field raw_score must be a finite number")
    if "query_variant" in record and (
        not isinstance(record["query_variant"], str) or not record["query_variant"].strip()
    ):
        raise ValueError(f"evidence at index {index} field query_variant must be a non-empty string when provided")
    return _normalize_json_value(record)


def _variant_key(record: Mapping) -> tuple[int, str]:
    variant = record.get("query_variant")
    return (_VARIANT_ORDER.get(variant, 2), variant or "")


def _canonical_record(record: Mapping, *, include_score: bool) -> str:
    value = _normalize_json_value(record)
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


def _expand_query_variant_lineage(record: Any, index: int) -> list[dict]:
    """Expand the retrieval adapter's flat variant occurrences for context.

    The adapter returns one unique chunk and stores duplicate variant hits in
    ``query_variant_lineage``. Context provenance is a flat list, so validate
    and promote those complete occurrences before the normal deduplication.
    """
    if not isinstance(record, Mapping) or "query_variant_lineage" not in record:
        return [_validate_evidence(record, index)]

    lineage = record["query_variant_lineage"]
    if not isinstance(lineage, list) or not lineage:
        raise ValueError(f"evidence at index {index} query_variant_lineage must be a non-empty list")

    envelope = dict(record)
    del envelope["query_variant_lineage"]
    validated_envelope = _validate_evidence(envelope, index)
    occurrences = []
    for lineage_index, item in enumerate(lineage):
        if isinstance(item, Mapping) and "query_variant_lineage" in item:
            raise ValueError(
                f"evidence at index {index} query_variant_lineage[{lineage_index}] must be flat"
            )
        occurrence = _validate_evidence(item, index)
        identity = (occurrence["source_id"], occurrence["chunk_id"], occurrence["text"])
        envelope_identity = (
            validated_envelope["source_id"],
            validated_envelope["chunk_id"],
            validated_envelope["text"],
        )
        if identity != envelope_identity:
            raise ValueError(
                f"evidence at index {index} query_variant_lineage[{lineage_index}] has a different chunk identity"
            )
        occurrences.append(occurrence)

    # The adapter's envelope normally mirrors the first occurrence. If callers
    # added other envelope metadata, retain it as an additional provenance row.
    if validated_envelope != occurrences[0]:
        occurrences.insert(0, validated_envelope)
    return occurrences


_PAGE_KEYS = ("pdf_page", "page")
_PAGE_LIST_KEYS = ("pdf_pages", "pages")


def _is_page(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _collect_pages(value: Any, pages: set[int]) -> None:
    """Collect integer page numbers from span/reference metadata of any nesting."""
    if isinstance(value, Mapping):
        for key in _PAGE_KEYS:
            if _is_page(value.get(key)):
                pages.add(value[key])
        for key in _PAGE_LIST_KEYS:
            if isinstance(value.get(key), list):
                pages.update(page for page in value[key] if _is_page(page))
        for item in value.values():
            if isinstance(item, (Mapping, list)):
                _collect_pages(item, pages)
    elif isinstance(value, list):
        for item in value:
            _collect_pages(item, pages)


def evidence_pages(record: Mapping) -> list[int]:
    """Return sorted source pages found in a record and its provenance.

    Pages come only from ``source_span``/``source_references``/``pdf_pages``
    metadata supplied by the backend; nothing is inferred.
    """
    pages: set[int] = set()
    items = record.get("provenance") or [record]
    for item in items:
        for field in ("source_span", "source_references"):
            _collect_pages(item.get(field), pages)
        _collect_pages({"pdf_pages": item.get("pdf_pages")}, pages)
    return sorted(pages)


def _header(record: Mapping) -> dict:
    """Compact prompt header.

    Full provenance (word-level spans, source references, lineage) stays in
    ``selected_evidence``/``omitted_evidence`` diagnostics. Rendering it into the
    prompt costs roughly 40x the chunk text on the real KB, so the header keeps
    only what is needed to cite and trace a chunk back to its source.
    """
    variants = []
    for item in record["provenance"]:
        variant = item.get("query_variant")
        if isinstance(variant, str) and variant not in variants:
            variants.append(variant)
    return {
        "source_id": record["source_id"],
        "chunk_id": record["chunk_id"],
        "pages": evidence_pages(record),
        "query_variants": variants,
    }


def _render(records: list[dict]) -> str:
    blocks = []
    for record in records:
        header = json.dumps(_header(record), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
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

    ``token_budget`` bounds this evidence block only. The final prompt (system,
    question, options, generation and retry reserve) is assembled and fitted
    to ``n_ctx`` by the answerer (T13), which receives ``selected_evidence``.
    """
    if isinstance(token_budget, bool) or not isinstance(token_budget, int) or token_budget < 0:
        raise ValueError("token_budget must be a non-negative integer")
    if not callable(token_counter):
        raise ValueError("token_counter must be callable")

    records = [
        occurrence
        for index, record in enumerate(evidence)
        for occurrence in _expand_query_variant_lineage(record, index)
    ]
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
    if not records:
        status, reason = "no_evidence", "no_retrieval_results"
    elif not selected:
        # Every chunk was omitted by the budget: downstream must abstain rather
        # than answer from an empty context.
        status, reason = "no_evidence", "token_budget_exceeded"
    else:
        status, reason = "unknown_quality", None
    return {
        "context": context_text,
        "selected_evidence": selected,
        "omitted_evidence": omitted,
        "metadata": {
            "evidence_status": status,
            "no_evidence_reason": reason,
            "token_budget": token_budget,
            "token_count": count_tokens(context_text),
            "selected_count": len(selected),
            "omitted_count": len(omitted),
        },
    }
