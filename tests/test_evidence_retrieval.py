import json
import tempfile
import unittest
from collections import UserDict
from pathlib import Path

from src.retrieval.evidence import BM25EvidenceRetriever


FIXTURE = Path(__file__).parent / "fixtures" / "retrieval_evidence_chunks.json"


class BM25EvidenceRetrieverTests(unittest.TestCase):
    def setUp(self):
        self.retriever = BM25EvidenceRetriever.from_json(FIXTURE)

    def test_returns_traceable_evidence_and_optional_span(self):
        evidence = self.retriever.retrieve("gateway ERR-1042", top_k=1)

        self.assertEqual(evidence[0]["chunk_id"], "network-001")
        self.assertEqual(evidence[0]["source_id"], "synthetic-network-manual")
        self.assertEqual(evidence[0]["source_span"]["section"], "Synthetic fixture / Gateway troubleshooting")
        self.assertIn("ERR-1042", evidence[0]["text"])
        self.assertEqual(evidence[0]["retriever"], "bm25")
        self.assertEqual([item["rank"] for item in evidence], [1])
        self.assertGreater(evidence[0]["raw_score"], 0)
        self.assertEqual(evidence[0]["selected_reason"], "ranked_top_k")
        self.assertNotIn("query_variant", evidence[0])

        without_span = self.retriever.retrieve("serial", top_k=1)
        self.assertIsNone(without_span[0]["source_span"])

    def test_empty_query_empty_corpus_and_no_match(self):
        self.assertEqual(self.retriever.retrieve("   "), [])
        self.assertEqual(self.retriever.retrieve("not-in-fixture"), [])
        self.assertEqual(BM25EvidenceRetriever([]).retrieve("anything"), [])

    def test_source_span_mutation_does_not_change_later_results(self):
        retriever = BM25EvidenceRetriever([{
            "source_id": "s",
            "chunk_id": "c",
            "text": "alpha technical evidence",
            "source_span": {"section": "manual", "location": {"page": 7}},
        }])

        first = retriever.retrieve("alpha")[0]
        first["source_span"]["location"]["page"] = 999
        second = retriever.retrieve("alpha")[0]

        self.assertEqual(second["source_span"]["location"]["page"], 7)

    def test_tied_scores_keep_input_order_across_independent_retrievers(self):
        chunks = [
            {"source_id": "s", "chunk_id": "chunk-z", "text": "alpha beta"},
            {"source_id": "s", "chunk_id": "chunk-a", "text": "alpha beta"},
        ]
        first = BM25EvidenceRetriever(chunks)
        second = BM25EvidenceRetriever(chunks)

        expected_order = ["chunk-z", "chunk-a"]
        self.assertEqual([item["chunk_id"] for item in first.retrieve("alpha")], expected_order)
        self.assertEqual([item["chunk_id"] for item in second.retrieve("alpha")], expected_order)

    def test_accepts_valid_mapping_implementation(self):
        retriever = BM25EvidenceRetriever([UserDict({
            "source_id": "s", "chunk_id": "c", "text": "alpha evidence"
        })])

        self.assertEqual(retriever.retrieve("alpha")[0]["chunk_id"], "c")

    def test_missing_or_malformed_required_metadata_is_rejected(self):
        invalid = [
            {"chunk_id": "c", "text": "some text"},
            {"source_id": "s", "chunk_id": "c", "text": " "},
            {"source_id": "s", "chunk_id": "c", "text": "content", "source_span": "invented"},
            "not a chunk object",
        ]
        for chunk in invalid:
            with self.subTest(chunk=chunk), self.assertRaises(ValueError):
                BM25EvidenceRetriever([chunk])

    def test_duplicate_source_chunk_identity_is_rejected(self):
        repeated = {"source_id": "s", "chunk_id": "c", "text": "alpha"}
        with self.assertRaisesRegex(ValueError, "duplicate"):
            BM25EvidenceRetriever([repeated, dict(repeated)])

    def test_invalid_fixture_root_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.json"
            path.write_text(json.dumps({"chunks": []}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "root"):
                BM25EvidenceRetriever.from_json(path)


if __name__ == "__main__":
    unittest.main()
