import unittest
import json
import math
import tempfile
from pathlib import Path

from src.retrieval.bm25 import BM25Retriever


FIXTURE = Path(__file__).parent / "fixtures" / "retrieval_chunks.json"


class BM25Tests(unittest.TestCase):
    def setUp(self):
        self.retriever = BM25Retriever.from_json(FIXTURE)

    def test_ranks_relevant_chunk_with_traceability(self):
        result = self.retriever.retrieve("gateway ERR-1042", top_k=2)
        self.assertEqual(result[0]["source_id"], "fixture-network")
        self.assertEqual(result[0]["chunk_id"], "net-001")
        self.assertEqual([item["rank"] for item in result], [1, 2])
        self.assertGreater(result[0]["score"], 0)

    def test_top_k_and_no_match(self):
        self.assertEqual(len(self.retriever.retrieve("network", top_k=1)), 1)
        self.assertEqual(self.retriever.retrieve("zzznomatch"), [])

    def test_empty_query_and_corpus(self):
        self.assertEqual(self.retriever.retrieve("   "), [])
        self.assertEqual(BM25Retriever([]).retrieve("query"), [])

    def test_empty_text_rejected(self):
        with self.assertRaisesRegex(ValueError, "text"):
            BM25Retriever([{"source_id": "s", "chunk_id": "c", "text": " "}])

    def test_top_k_validation(self):
        self.assertEqual(self.retriever.retrieve("network", top_k=0), [])
        for value in (-1, 1.5, True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.retriever.retrieve("network", top_k=value)

    def test_bm25_parameter_validation(self):
        invalid_k1 = (0, -1, math.nan, math.inf, -math.inf)
        for k1 in invalid_k1:
            with self.subTest(k1=k1), self.assertRaises(ValueError):
                BM25Retriever([], k1=k1)
        for kwargs in ({"b": -0.1}, {"b": 1.1}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                BM25Retriever([], **kwargs)

    def test_hand_calculated_bm25_score(self):
        retriever = BM25Retriever([
            {"source_id": "s1", "chunk_id": "one", "text": "alpha alpha beta"},
            {"source_id": "s2", "chunk_id": "two", "text": "beta gamma"},
        ])

        # For query alpha: N=2, df=1, tf=2, dl=3, avgdl=2.5.
        # IDF = ln(1 + (2 - 1 + 0.5) / (1 + 0.5)) = ln(2).
        # Length normalization = 1 - 0.75 + 0.75 * 3 / 2.5 = 1.15.
        # TF component = 2 * (1.5 + 1) / (2 + 1.5 * 1.15).
        expected = math.log(2) * (2 * 2.5 / (2 + 1.5 * 1.15))
        result = retriever.retrieve("alpha")

        self.assertEqual(result[0]["chunk_id"], "one")
        self.assertAlmostEqual(result[0]["score"], expected, places=12)

    def test_repeated_query_terms_and_stable_ties(self):
        chunks = [
            {"source_id": "s", "chunk_id": "first", "text": "alpha beta"},
            {"source_id": "s", "chunk_id": "second", "text": "alpha beta"},
        ]
        retriever = BM25Retriever(chunks)
        once = retriever.retrieve("alpha")
        repeated = retriever.retrieve("alpha alpha alpha")
        self.assertEqual([x["chunk_id"] for x in once], ["first", "second"])
        self.assertEqual([x["score"] for x in once], [x["score"] for x in repeated])

    def test_invalid_fixture_root_and_item(self):
        with tempfile.TemporaryDirectory() as directory:
            fixture_path = Path(directory) / "invalid_fixture.json"
            for payload, message in (({"chunks": []}, "root"), (["bad"], "dictionary")):
                fixture_path.write_text(json.dumps(payload), encoding="utf-8")
                with self.subTest(payload=payload), self.assertRaisesRegex(ValueError, message):
                    BM25Retriever.from_json(fixture_path)


if __name__ == "__main__":
    unittest.main()
