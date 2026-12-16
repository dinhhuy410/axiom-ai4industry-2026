"""Công cụ bộ câu hỏi: phát hiện near-duplicate và chia dev/holdout theo nhóm (SPLIT-LEAKAGE-05)."""
from __future__ import annotations

import hashlib
import re
import unicodedata

from .io import CHOICES


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFC", str(text)).lower()
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s./:-]", " ", text)).strip()


def _shingles(q: dict, n: int = 5) -> set[str]:
    text = _norm(q["stem"] + " " + " ".join(sorted(_norm(q["options"].get(c, "")) for c in CHOICES)))
    return {text[i:i + n] for i in range(max(1, len(text) - n + 1))}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


def find_near_duplicates(questions: list[dict], against: list[dict] | None = None,
                         threshold: float = 0.8) -> list[dict]:
    """So từng cặp (O(n*m), đủ cho vài nghìn câu). against=None: tìm trùng trong cùng bộ.

    Option được sắp xếp trước khi so nên câu chỉ bị đảo thứ tự A-D vẫn bị phát hiện.
    """
    sa = [(q["id"], _shingles(q)) for q in questions]
    sb = sa if against is None else [(q["id"], _shingles(q)) for q in against]
    pairs = []
    for i, (ida, sha) in enumerate(sa):
        for j, (idb, shb) in enumerate(sb):
            if against is None and j <= i:
                continue
            s = jaccard(sha, shb)
            if s >= threshold:
                pairs.append({"id_a": ida, "id_b": idb, "similarity": round(s, 3)})
    return sorted(pairs, key=lambda p: -p["similarity"])


def split_dev_holdout(questions: list[dict], holdout_ratio: float = 0.3, group_key: str = "group",
                      seed: str = "axiom") -> tuple[list[dict], list[dict]]:
    """Chia ổn định theo hash của nhóm (group -> source_id -> topic -> id): cả nhóm vào cùng một phía.

    Lưu ý: chia theo hash nên tỉ lệ thực tế chỉ xấp xỉ holdout_ratio, nhất là khi ít nhóm.
    """
    dev, hold = [], []
    for q in questions:
        g = str(q.get(group_key) or q.get("source_id") or q.get("topic") or q["id"])
        h = int(hashlib.sha256(f"{seed}:{g}".encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
        (hold if h < holdout_ratio else dev).append(q)
    return dev, hold
