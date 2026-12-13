"""Evidence adapter around the local BM25 chunk retriever.

This accepts the current T03 chunk fields. It is an adapter seam for T07; it
does not load or claim to integrate a production Knowledge Base.
"""

import json
from copy import deepcopy
from collections.abc import Iterable, Mapping
from pathlib import Path

from .bm25 import BM25Retriever


class BM25EvidenceRetriever:
    """Return BM25 results using the provisional internal Evidence shape."""

    def __init__(self, chunks: Iterable[Mapping], k1: float = 1.5, b: float = 0.75):
        self._chunks = []
        for index, chunk in enumerate(chunks):
            if not isinstance(chunk, Mapping):
                raise ValueError(f"chunk at index {index} must be a mapping")
            self._chunks.append(dict(chunk))
        self._bm25 = BM25Retriever(self._chunks, k1=k1, b=b)
        self._by_ids = {}
        for index, chunk in enumerate(self._bm25.chunks):
            source_span = chunk.get("source_span")
            if source_span is not None and not isinstance(source_span, dict):
                raise ValueError(f"chunk at index {index} field source_span must be a dictionary or null")
            key = (chunk["source_id"], chunk["chunk_id"])
            if key in self._by_ids:
                raise ValueError(f"duplicate source_id/chunk_id pair at chunk index {index}: {key}")
            self._by_ids[key] = chunk

    @classmethod
    def from_json(cls, path: str | Path, k1: float = 1.5, b: float = 0.75):
        """Load an explicit local list of T03-shaped chunks from JSON."""
        with Path(path).open(encoding="utf-8") as file:
            chunks = json.load(file)
        if not isinstance(chunks, list):
            raise ValueError("chunk fixture root must be a list")
        return cls(chunks, k1=k1, b=b)

    def retrieve(self, query: str, top_k: int = 5) -> list[dict]:
        """Retrieve ranked evidence; missing source spans remain null."""
        results = self._bm25.retrieve(query, top_k=top_k)
        evidence = []
        for result in results:
            source_chunk = self._by_ids[(result["source_id"], result["chunk_id"])]
            evidence.append({
                "chunk_id": result["chunk_id"],
                "source_id": result["source_id"],
                "source_span": deepcopy(source_chunk.get("source_span")),
                "text": result["text"],
                "retriever": "bm25",
                "rank": result["rank"],
                "raw_score": result["score"],
                "selected_reason": "ranked_top_k",
            })
        return evidence
