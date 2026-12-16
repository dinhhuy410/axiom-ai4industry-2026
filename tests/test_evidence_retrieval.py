import json
import tempfile
import unittest
from collections import UserDict
from pathlib import Path

from src.retrieval.evidence import BM25EvidenceRetriever


FIXTURE = Path(__file__).parent / "fixtures" / "retrieval_evidence_chunks.json"


def question(stem="gateway ERR-1042", *, options=None, question_type="single_choice"):
    return {
        "id": "q1",
        "question_type": question_type,
        "stem": stem,
        "options": options or {"B": "second", "A": "first"},
        "attachments": [],
    }


def candidate_record(chunk_id, *, source_id="s", text="alpha evidence", rank=1, score=1.0, **extra):
    return {
        "source_id": source_id,
        "chunk_id": chunk_id,
        "source_span": [{"page": 4, "ranges": [1, 2]}],
        "text": text,
        "retriever": "bm25",
        "rank": rank,
        "raw_score": score,
        "selected_reason": "ranked_top_k",
        "query_variant": "backend raw query",
        **extra,
    }


class StubCandidate:
    def __init__(self, results=None, error=None):
        self.results = results or {}
        self.error = error
        self.calls = []

    def search(self, query, k):
        self.calls.append((query, k))
        if self.error:
            raise self.error
        return self.results.get(query, [])


class BM25EvidenceRetrieverTests(unittest.TestCase):
    def setUp(self):
        self.retriever = BM25EvidenceRetriever.from_json(FIXTURE)

    def test_returns_traceable_evidence_and_optional_span(self):
        evidence = self.retriever.retrieve(question(), top_k=1)

        self.assertEqual(evidence[0]["chunk_id"], "network-001")
        self.assertEqual(evidence[0]["source_id"], "synthetic-network-manual")
        self.assertEqual(evidence[0]["source_span"]["section"], "Synthetic fixture / Gateway troubleshooting")
        self.assertIn("ERR-1042", evidence[0]["text"])
        self.assertEqual(evidence[0]["retriever"], "bm25")
        self.assertEqual([item["rank"] for item in evidence], [1])
        self.assertGreater(evidence[0]["raw_score"], 0)
        self.assertEqual(evidence[0]["selected_reason"], "ranked_top_k")
        self.assertEqual(evidence[0]["query_variant"], "stem_only")
        self.assertEqual(evidence[0]["search_query"], "gateway ERR-1042")

        without_span = self.retriever.retrieve(question("serial"), top_k=1)
        self.assertIsNone(without_span[0]["source_span"])

    def test_empty_query_empty_corpus_and_no_match(self):
        self.assertEqual(self.retriever.retrieve(question("not-in-fixture")), [])
        self.assertEqual(BM25EvidenceRetriever([]).retrieve(question("anything")), [])

    def test_source_span_mutation_does_not_change_later_results(self):
        retriever = BM25EvidenceRetriever([{
            "source_id": "s",
            "chunk_id": "c",
            "text": "alpha technical evidence",
            "source_span": {"section": "manual", "location": {"page": 7}},
        }])

        first = retriever.retrieve(question("alpha"))[0]
        first["source_span"]["location"]["page"] = 999
        second = retriever.retrieve(question("alpha"))[0]

        self.assertEqual(second["source_span"]["location"]["page"], 7)

    def test_tied_scores_keep_input_order_across_independent_retrievers(self):
        chunks = [
            {"source_id": "s", "chunk_id": "chunk-z", "text": "alpha beta"},
            {"source_id": "s", "chunk_id": "chunk-a", "text": "alpha beta"},
        ]
        first = BM25EvidenceRetriever(chunks)
        second = BM25EvidenceRetriever(chunks)

        expected_order = ["chunk-z", "chunk-a"]
        self.assertEqual([item["chunk_id"] for item in first.retrieve(question("alpha"))], expected_order)
        self.assertEqual([item["chunk_id"] for item in second.retrieve(question("alpha"))], expected_order)

    def test_accepts_valid_mapping_implementation(self):
        retriever = BM25EvidenceRetriever([UserDict({
            "source_id": "s", "chunk_id": "c", "text": "alpha evidence"
        })])

        self.assertEqual(retriever.retrieve(question("alpha"))[0]["chunk_id"], "c")

    def test_candidate_adapter_uses_queries_and_total_top_k_round_robin(self):
        q = question("stem", options={"Z": "last", "B": "middle", "A": "first"})
        stem_query = "stem"
        options_query = "stem\nfirst\nmiddle\nlast"
        candidate = StubCandidate({
            stem_query: [candidate_record("s1", rank=1, score=0.01), candidate_record("s2", rank=2, score=100)],
            options_query: [candidate_record("o1", rank=1, score=999), candidate_record("o2", rank=2, score=0.0)],
        })

        result = BM25EvidenceRetriever(candidate=candidate).retrieve(q, top_k=3)

        self.assertEqual(candidate.calls, [(stem_query, 3), (options_query, 3)])
        self.assertEqual([item["chunk_id"] for item in result], ["s1", "o1", "s2"])
        self.assertEqual([item["query_variant"] for item in result], ["stem_only", "stem_options", "stem_only"])
        self.assertEqual([item["raw_score"] for item in result], [0.01, 999, 100])

    def test_duplicate_candidate_occurrences_keep_both_variants_and_lineage(self):
        q = question("stem")
        options_query = "stem\nfirst\nsecond"
        shared1 = candidate_record("shared", rank=1, score=0.2, source_references=[{"doc": "manual"}])
        shared2 = candidate_record(
            "shared", rank=1, score=80,
            source_span=[{"page": 9, "ranges": [20, 28]}],
            source_references=[{"doc": "supplement"}],
        )
        retriever = BM25EvidenceRetriever(candidate=StubCandidate({"stem": [shared1], options_query: [shared2]}))

        result = retriever.retrieve(q, top_k=5)

        self.assertEqual(len(result), 1)
        item = result[0]
        self.assertEqual(item["query_variant"], "stem_only")
        self.assertEqual(item["source_span"], [{"page": 4, "ranges": [1, 2]}])
        self.assertEqual(item["source_references"], [{"doc": "manual"}])
        self.assertEqual([x["query_variant"] for x in item["query_variant_lineage"]], ["stem_only", "stem_options"])
        self.assertEqual([x["raw_score"] for x in item["query_variant_lineage"]], [0.2, 80])
        self.assertEqual(item["query_variant_lineage"][1]["source_span"], [{"page": 9, "ranges": [20, 28]}])
        self.assertEqual(item["query_variant_lineage"][1]["source_references"], [{"doc": "supplement"}])

    def test_candidate_variant_exhaustion_empty_results_and_operational_error(self):
        candidate = StubCandidate({"stem": [candidate_record("only")]})
        result = BM25EvidenceRetriever(candidate=candidate).retrieve(question("stem"), top_k=4)
        self.assertEqual([item["chunk_id"] for item in result], ["only"])
        self.assertEqual(BM25EvidenceRetriever(candidate=StubCandidate()).retrieve(question("stem")), [])

        with self.assertRaisesRegex(RuntimeError, "Candidate search failed"):
            BM25EvidenceRetriever(candidate=StubCandidate(error=OSError("index unavailable"))).retrieve(question("stem"))

    def test_variant_selection_searches_only_requested_queries(self):
        q = question("stem", options={"B": "second", "A": "first"})
        options_query = "stem\nfirst\nsecond"
        results = {"stem": [candidate_record("s1")], options_query: [candidate_record("o1")]}

        stem_only = StubCandidate(results)
        retriever = BM25EvidenceRetriever(candidate=stem_only, variants=["stem_only"])
        self.assertEqual(retriever.variants, ("stem_only",))
        self.assertEqual([r["chunk_id"] for r in retriever.retrieve(q, top_k=5)], ["s1"])
        self.assertEqual(stem_only.calls, [("stem", 5)])

        options_only = StubCandidate(results)
        result = BM25EvidenceRetriever(candidate=options_only).retrieve(q, top_k=5, variants=("stem_options",))
        self.assertEqual([(r["chunk_id"], r["query_variant"]) for r in result], [("o1", "stem_options")])
        self.assertEqual(options_only.calls, [(options_query, 5)])

        # Selection order does not change the canonical interleaving order.
        both = BM25EvidenceRetriever(candidate=StubCandidate(results), variants=["stem_options", "stem_only"])
        self.assertEqual(both.variants, ("stem_only", "stem_options"))

    def test_invalid_variant_selection_is_rejected(self):
        for variants in ([], ["stem"], ["stem_only", "stem_only"], "stem_only", None):
            with self.subTest(variants=variants), self.assertRaises(ValueError):
                BM25EvidenceRetriever(candidate=StubCandidate(), variants=variants)
        retriever = BM25EvidenceRetriever(candidate=StubCandidate())
        with self.assertRaises(ValueError):
            retriever.retrieve(question(), variants=["unknown"])

    def test_top_k_zero_and_invalid_questions(self):
        candidate = StubCandidate()
        retriever = BM25EvidenceRetriever(candidate=candidate)
        self.assertEqual(retriever.retrieve(question(), top_k=0), [])
        self.assertEqual(candidate.calls, [])
        for invalid in (None, {}, {**question(), "question_type": []}, {**question(), "attachments": ["image"]}):
            with self.subTest(question=invalid), self.assertRaises(ValueError):
                retriever.retrieve(invalid)
        for invalid_top_k in (-1, 1.5, True):
            with self.subTest(top_k=invalid_top_k), self.assertRaises(ValueError):
                retriever.retrieve(question(), top_k=invalid_top_k)
        self.assertEqual(candidate.calls, [])

    def test_malformed_candidate_results_are_runtime_errors(self):
        for result in (
            ["not an Evidence mapping"],
            [{"chunk_id": "missing-fields"}],
            [candidate_record("reserved", query_variant_lineage=[])],
        ):
            candidate = StubCandidate({"stem": result})
            with self.subTest(result=result), self.assertRaises(RuntimeError):
                BM25EvidenceRetriever(candidate=candidate).retrieve(question("stem"))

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
