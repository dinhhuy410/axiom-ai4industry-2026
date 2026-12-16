"""Question-to-Evidence adapter for Candidate.search and local T03 fixtures."""

import json
import math
from copy import deepcopy
from collections.abc import Iterable, Mapping
from pathlib import Path

from .bm25 import BM25Retriever
from .query_variants import build_query_variants

QUERY_VARIANTS = ("stem_only", "stem_options")


def _normalize_variants(variants) -> tuple[str, ...]:
    """Validate a variant selection, keeping the canonical order."""
    if isinstance(variants, str) or not isinstance(variants, Iterable):
        raise ValueError("variants must be a collection of variant names")
    requested = list(variants)
    unknown = [name for name in requested if name not in QUERY_VARIANTS]
    if unknown or not requested or len(set(requested)) != len(requested):
        raise ValueError(f"variants must be a non-empty, duplicate-free subset of {QUERY_VARIANTS}")
    return tuple(name for name in QUERY_VARIANTS if name in requested)


class BM25EvidenceRetriever:
    """Call an injected Candidate backend or T03 fixture backend.

    The injected Candidate object must expose ``search(query, k)``. Supplying
    ``chunks`` retains the dependency-free T03 fixture path for unit tests.
    ``variants`` selects which query variants are searched (default: both), so
    stem-only and stem+options can be benchmarked separately.
    """

    def __init__(
        self,
        chunks: Iterable[Mapping] | None = None,
        k1: float = 1.5,
        b: float = 0.75,
        *,
        candidate=None,
        variants=QUERY_VARIANTS,
    ):
        if (chunks is None) == (candidate is None):
            raise ValueError("provide exactly one of chunks or candidate")
        self.variants = _normalize_variants(variants)
        self._candidate = candidate
        self._bm25 = None
        self._by_ids = {}
        if candidate is not None:
            if not callable(getattr(candidate, "search", None)):
                raise ValueError("candidate must provide search(query, k)")
            return

        self._chunks = []
        for index, chunk in enumerate(chunks):
            if not isinstance(chunk, Mapping):
                raise ValueError(f"chunk at index {index} must be a mapping")
            normalized = dict(chunk)
            self._validate_source_span(normalized.get("source_span"), index)
            self._chunks.append(normalized)
        self._bm25 = BM25Retriever(self._chunks, k1=k1, b=b)
        for index, chunk in enumerate(self._bm25.chunks):
            key = (chunk["source_id"], chunk["chunk_id"])
            if key in self._by_ids:
                raise ValueError(f"duplicate source_id/chunk_id pair at chunk index {index}: {key}")
            self._by_ids[key] = chunk

    @staticmethod
    def _validate_source_span(source_span, index):
        if source_span is not None and not isinstance(source_span, (Mapping, list)):
            raise ValueError(f"chunk at index {index} source_span must be a mapping, list, or null")

    @classmethod
    def from_json(cls, path: str | Path, k1: float = 1.5, b: float = 0.75, *, variants=QUERY_VARIANTS):
        """Load an explicit local list of T03-shaped chunks from JSON."""
        with Path(path).open(encoding="utf-8") as file:
            chunks = json.load(file)
        if not isinstance(chunks, list):
            raise ValueError("chunk fixture root must be a list")
        return cls(chunks=chunks, k1=k1, b=b, variants=variants)

    @staticmethod
    def _identity(evidence: Mapping) -> tuple[str, str, str]:
        return evidence["source_id"], evidence["chunk_id"], evidence["text"]

    @staticmethod
    def _validate_candidate_record(record, variant: str, query: str, index: int) -> dict:
        if not isinstance(record, Mapping):
            raise RuntimeError(f"Candidate.search result at index {index} must be a mapping")
        normalized = deepcopy(dict(record))
        if "query_variant_lineage" in normalized:
            raise RuntimeError(
                f"Candidate.search result at index {index} uses adapter-reserved query_variant_lineage"
            )
        for field in ("source_id", "chunk_id", "text", "retriever", "selected_reason"):
            if not isinstance(normalized.get(field), str) or not normalized[field].strip():
                raise RuntimeError(f"Candidate.search result at index {index} has invalid {field}")
        if isinstance(normalized.get("rank"), bool) or not isinstance(normalized.get("rank"), int) or normalized["rank"] < 1:
            raise RuntimeError(f"Candidate.search result at index {index} has invalid rank")
        score = normalized.get("raw_score")
        try:
            finite_score = math.isfinite(score) if not isinstance(score, bool) else False
        except (OverflowError, TypeError):
            finite_score = False
        if not isinstance(score, (int, float)) or not finite_score:
            raise RuntimeError(f"Candidate.search result at index {index} has invalid raw_score")
        source_span = normalized.get("source_span")
        if source_span is not None and not isinstance(source_span, (Mapping, list)):
            raise RuntimeError(f"Candidate.search result at index {index} has invalid source_span")
        # Candidate currently places the query string in query_variant. Keep it
        # traceable separately and publish the canonical variant ID instead.
        normalized["search_query"] = query
        normalized["query_variant"] = variant
        return normalized

    def _search(self, query: str, top_k: int, variant: str) -> list[dict]:
        if self._candidate is not None:
            try:
                raw_results = self._candidate.search(query, top_k)
            except RuntimeError:
                raise
            except (ValueError, OSError) as exc:
                raise RuntimeError(f"Candidate search failed for {variant}") from exc
            if not isinstance(raw_results, list):
                raise RuntimeError("Candidate.search must return a list")
            return [
                self._validate_candidate_record(item, variant, query, i)
                for i, item in enumerate(raw_results)
            ]

        try:
            raw_results = self._bm25.retrieve(query, top_k=top_k)
        except (ValueError, OSError) as exc:
            raise RuntimeError(f"T03 fixture search failed for {variant}") from exc
        evidence = []
        for result in raw_results:
            source_chunk = self._by_ids[(result["source_id"], result["chunk_id"])]
            record = deepcopy(source_chunk)
            record.update({
                "source_id": result["source_id"],
                "chunk_id": result["chunk_id"],
                "source_span": deepcopy(source_chunk.get("source_span")),
                "text": result["text"],
                "retriever": "bm25",
                "rank": result["rank"],
                "raw_score": result["score"],
                "selected_reason": "ranked_top_k",
                "query_variant": variant,
                "search_query": query,
            })
            evidence.append(record)
        return evidence

    def retrieve(self, question: Mapping, top_k: int = 5, *, variants=None) -> list[dict]:
        """Retrieve the selected variants and merge to at most ``top_k`` unique records.

        Results are interleaved by rank (stem_only then stem_options). Identity
        is ``(source_id, chunk_id, text)``. Duplicate retrievals are retained in
        ``query_variant_lineage``; raw scores are never compared across variants.
        ``variants`` overrides the instance selection for this call. No match
        returns ``[]``.
        """
        if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k < 0:
            raise ValueError("top_k must be a non-negative integer")
        selected_variants = self.variants if variants is None else _normalize_variants(variants)
        all_queries = build_query_variants(question)
        variants = {name: all_queries[name] for name in selected_variants}
        if top_k == 0:
            return []

        by_variant = {
            variant: sorted(
                self._search(query, top_k, variant),
                key=lambda item: (item["rank"], item["source_id"], item["chunk_id"], item["text"]),
            )
            for variant, query in variants.items()
        }
        evidence = []
        by_identity = {}
        max_rank = max((len(records) for records in by_variant.values()), default=0)
        for rank_index in range(max_rank):
            for variant in variants:
                records = by_variant[variant]
                if rank_index >= len(records):
                    continue
                record = records[rank_index]
                identity = self._identity(record)
                existing = by_identity.get(identity)
                if existing is not None:
                    # Keep each variant's complete original record. This field
                    # is adapter-owned; backend lineage fields remain untouched.
                    existing.setdefault("query_variant_lineage", [deepcopy(existing)])
                    existing["query_variant_lineage"].append(deepcopy(record))
                    continue
                if len(evidence) >= top_k:
                    continue
                selected = deepcopy(record)
                by_identity[identity] = selected
                evidence.append(selected)
        return evidence
