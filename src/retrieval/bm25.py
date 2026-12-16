"""Minimal local BM25Okapi retriever for source-traceable chunks."""

import json
import math
from pathlib import Path
from typing import Iterable, Mapping

from .tokenizer import tokenize


class BM25Retriever:
    """Rank chunks with BM25 and retain their source and chunk identifiers."""

    def __init__(self, chunks: Iterable[Mapping[str, str]], k1: float = 1.5, b: float = 0.75):
        if (
            not isinstance(k1, (int, float))
            or isinstance(k1, bool)
            or not math.isfinite(k1)
            or k1 <= 0
        ):
            raise ValueError("k1 must be a number greater than 0")
        if not isinstance(b, (int, float)) or isinstance(b, bool) or not 0 <= b <= 1:
            raise ValueError("b must be a number between 0 and 1")
        self.chunks = []
        for index, chunk in enumerate(chunks):
            if not isinstance(chunk, dict):
                raise ValueError(f"chunk at index {index} must be a dictionary")
            for field in ("source_id", "chunk_id", "text"):
                if field not in chunk:
                    raise ValueError(f"chunk at index {index} is missing {field}")
            for field in ("source_id", "chunk_id", "text"):
                value = chunk[field]
                if not isinstance(value, str) or not value.strip():
                    raise ValueError(f"chunk at index {index} field {field} must be a non-empty string")
            self.chunks.append(dict(chunk))
        self.k1, self.b = k1, b
        self.tokens = [tokenize(chunk["text"]) for chunk in self.chunks]
        self.lengths = [len(tokens) for tokens in self.tokens]
        self.avgdl = sum(self.lengths) / len(self.lengths) if self.lengths else 0.0
        self.df: dict[str, int] = {}
        for doc in self.tokens:
            for term in set(doc):
                self.df[term] = self.df.get(term, 0) + 1

    @classmethod
    def from_json(cls, path: str | Path) -> "BM25Retriever":
        with Path(path).open(encoding="utf-8") as file:
            chunks = json.load(file)
        if not isinstance(chunks, list):
            raise ValueError("fixture root must be a list")
        return cls(chunks)

    def retrieve(self, query: str, top_k: int = 5) -> list[dict]:
        if not isinstance(top_k, int) or isinstance(top_k, bool) or top_k < 0:
            raise ValueError("top_k must be a non-negative integer")
        terms = tokenize(query)
        n = len(self.chunks)
        scored = []
        for idx, doc in enumerate(self.tokens):
            score = 0.0
            frequencies = {term: doc.count(term) for term in set(terms)}
            for term, tf in frequencies.items():
                if tf == 0:
                    continue
                idf = math.log(1 + (n - self.df.get(term, 0) + 0.5) / (self.df.get(term, 0) + 0.5))
                denom = tf + self.k1 * (1 - self.b + self.b * self.lengths[idx] / (self.avgdl or 1))
                score += idf * tf * (self.k1 + 1) / denom
            if score > 0:
                scored.append((score, idx))
        scored.sort(key=lambda item: (-item[0], item[1]))
        return [
            {"source_id": self.chunks[idx]["source_id"], "chunk_id": self.chunks[idx]["chunk_id"],
             "rank": rank, "score": score, "text": self.chunks[idx]["text"]}
            for rank, (score, idx) in enumerate(scored[:top_k], start=1)
        ]
