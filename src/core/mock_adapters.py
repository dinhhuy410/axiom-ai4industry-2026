"""Synthetic facts and adapters for the offline mock CLI."""

import re


MOCK_FACTS = {
    "ethernet": "Switch chuyển tiếp khung Ethernet.",
    "ipv4": "192.168.1.5 là địa chỉ IPv4 hợp lệ.",
    "dây chuyền": "PLC điều khiển dây chuyền công nghiệp theo chương trình.",
    "truyền thông công nghiệp": "Modbus được sử dụng trong truyền thông công nghiệp.",
}


def mock_retrieve(question, top_k):
    stem = question["stem"].casefold()
    evidence = []
    for keyword, text in MOCK_FACTS.items():
        if len(evidence) >= top_k:
            break
        if keyword in stem:
            evidence.append({
                "chunk_id": f"mock-facts:{keyword}",
                "source_id": "mock-facts",
                "source_span": {"section": keyword, "offset": None},
                "text": text,
                "query_variant": "stem_only",
                "retriever": "mock",
                "rank": len(evidence) + 1,
                "raw_score": 1.0,
                "selected_reason": "keyword_match",
            })
    return evidence


def mock_answer(question, evidence):
    texts = [chunk["text"].casefold() for chunk in evidence]
    matches = []
    for label, option in question["options"].items():
        term = option.strip().casefold()
        pattern = rf"(?<!\w){re.escape(term)}(?!\w)"
        if term and any(re.search(pattern, text) for text in texts):
            matches.append(label)

    if len(matches) != 1:
        raise RuntimeError("Mock evidence must match exactly one option")
    return matches[0], {"evidence_ids": [chunk["chunk_id"] for chunk in evidence]}
