import json
import unittest
from collections import UserDict
from pathlib import Path

from src.retrieval.context import build_evidence_context
from src.retrieval.evidence import BM25EvidenceRetriever
from src.retrieval.query_variants import build_query_variants


FIXTURE = Path(__file__).parent / "fixtures" / "retrieval_evidence_chunks.json"


def test_whitespace_token_counter(text: str) -> int:
    """Deterministic test stub; not a model tokenizer or token estimate."""
    return len(text.split())


def evidence(chunk_id, *, source="source-a", text="alpha evidence", variant="stem_only", rank=1,
             score=0.7, span=None):
    return {
        "source_id": source,
        "chunk_id": chunk_id,
        "source_span": span,
        "text": text,
        "retriever": "bm25",
        "rank": rank,
        "raw_score": score,
        "selected_reason": "ranked_top_k",
        "query_variant": variant,
    }


class EvidenceContextTests(unittest.TestCase):
    def build(self, records, budget=10000):
        return build_evidence_context(records, token_budget=budget, token_counter=test_whitespace_token_counter)

    def test_deduplicates_and_preserves_provenance_for_multiple_variants(self):
        first_span = {"section": "section-1", "offset": 10}
        second_span = {"section": "section-1", "offset": 10}
        result = self.build([
            evidence("chunk-1", variant="stem_options", rank=2, score=0.31, span=second_span),
            evidence("chunk-1", variant="stem_only", rank=1, score=0.75, span=first_span),
        ])

        self.assertEqual(result["metadata"]["selected_count"], 1)
        selected = result["selected_evidence"][0]
        self.assertEqual(selected["source_span"], first_span)
        self.assertEqual(
            [(item["query_variant"], item["rank"], item["raw_score"], item["source_span"])
             for item in selected["provenance"]],
            [("stem_only", 1, 0.75, first_span), ("stem_options", 2, 0.31, second_span)],
        )
        self.assertIn("stem_options", result["context"])
        self.assertIn("stem_only", result["context"])
        self.assertEqual(result["metadata"]["evidence_status"], "unknown_quality")

    def test_adapter_variant_lineage_becomes_flat_context_provenance(self):
        first = evidence("shared", variant="stem_only", span=[{"page": 1}])
        second = evidence("shared", variant="stem_options", rank=1, score=0.2, span=[{"page": 3}])
        adapter_record = {**first, "query_variant_lineage": [first, second]}

        result = self.build([adapter_record])

        self.assertEqual(len(result["selected_evidence"]), 1)
        provenance = result["selected_evidence"][0]["provenance"]
        self.assertEqual([item["query_variant"] for item in provenance], ["stem_only", "stem_options"])
        self.assertEqual([item["source_span"] for item in provenance], [[{"page": 1}], [{"page": 3}]])

    def test_malformed_adapter_variant_lineage_is_rejected(self):
        base = evidence("shared")
        malformed = [
            {**base, "query_variant_lineage": "not a list"},
            {**base, "query_variant_lineage": [{**base, "chunk_id": "other"}]},
            {**base, "query_variant_lineage": [{**base, "query_variant_lineage": [base]}]},
        ]
        for record in malformed:
            with self.subTest(record=record), self.assertRaises(ValueError):
                self.build([record])

    def test_list_source_spans_and_nested_lineage_survive_selection_and_omission(self):
        record = evidence("list-span", span=[{"page": 2, "offsets": [10, 17]}])
        record["source_references"] = [{"document": "manual-7", "pages": [2, 3]}]
        record["lineage"] = UserDict({"candidate": UserDict({"id": "cand-1", "signals": ["bm25", {"field": "text"}]})})

        result = self.build([record], budget=0)

        omitted = result["omitted_evidence"][0]
        self.assertEqual(omitted["source_span"], record["source_span"])
        self.assertEqual(omitted["source_references"], record["source_references"])
        self.assertEqual(omitted["lineage"], record["lineage"])
        selected = self.build([record])
        kept = selected["selected_evidence"][0]
        self.assertEqual(kept["source_references"], record["source_references"])
        self.assertEqual(kept["provenance"][0]["lineage"], {"candidate": {"id": "cand-1", "signals": ["bm25", {"field": "text"}]}})
        # Full provenance is diagnostics, not prompt text: the header carries
        # only identity, pages and variants.
        for value in ("manual-7", "cand-1", "offsets"):
            self.assertNotIn(value, selected["context"])
        header = json.loads(selected["context"].splitlines()[0][len("[Evidence "):-1])
        self.assertEqual(header, {"source_id": "source-a", "chunk_id": "list-span",
                                  "pages": [2, 3], "query_variants": ["stem_only"]})

    def test_evidence_order_uses_variant_then_rank_then_identity(self):
        records = [
            evidence("stem-late", variant="stem_only", rank=2),
            evidence("options-first", variant="stem_options", rank=1),
            evidence("stem-first-z", variant="stem_only", rank=1),
            evidence("stem-first-a", variant="stem_only", rank=1),
            evidence("custom-z", variant="custom_z", rank=1),
            evidence("custom-a", variant="custom_a", rank=1),
        ]
        result = self.build(records)
        self.assertEqual(
            [item["chunk_id"] for item in result["selected_evidence"]],
            ["stem-first-a", "stem-first-z", "stem-late", "options-first", "custom-a", "custom-z"],
        )

    def test_provenance_order_is_stable_when_equal_rank_records_are_reversed(self):
        base = evidence("same", variant="stem_only", rank=1)
        from_z = {**base, "lineage": {"ingest_id": "z"}}
        from_a = {**base, "lineage": {"ingest_id": "a"}}

        forward = self.build([from_z, from_a])["selected_evidence"][0]["provenance"]
        reversed_records = self.build([from_a, from_z])["selected_evidence"][0]["provenance"]
        expected = ["a", "z"]
        self.assertEqual([item["lineage"]["ingest_id"] for item in forward], expected)
        self.assertEqual([item["lineage"]["ingest_id"] for item in reversed_records], expected)

    def test_nested_provenance_is_rejected_instead_of_overwritten(self):
        record = evidence("nested")
        record["provenance"] = [evidence("nested")]
        with self.assertRaisesRegex(ValueError, "nested provenance"):
            self.build([record])

    def test_non_json_lineage_metadata_is_rejected_clearly(self):
        record = evidence("bad-lineage")
        record["lineage"] = object()
        with self.assertRaisesRegex(ValueError, "JSON-compatible"):
            self.build([record])

    def test_empty_retrieval_is_no_evidence(self):
        result = self.build([])
        self.assertEqual(result["context"], "")
        self.assertEqual(result["selected_evidence"], [])
        self.assertEqual(result["omitted_evidence"], [])
        self.assertEqual(result["metadata"]["evidence_status"], "no_evidence")

    def test_nonempty_unlabelled_evidence_is_unknown_quality(self):
        result = self.build([evidence("chunk-1")])
        self.assertEqual(result["metadata"]["evidence_status"], "unknown_quality")
        self.assertNotIn("evidence_status", result["selected_evidence"][0])

    def test_exact_budget_includes_evidence_and_excess_budget_reports_without_truncation(self):
        records = [evidence("first", rank=1, text="alpha"), evidence("second", rank=2, text="beta")]
        unbounded = self.build(records)
        exact_budget = unbounded["metadata"]["token_count"]
        exact = self.build(records, budget=exact_budget)
        self.assertEqual(exact["metadata"]["token_count"], exact_budget)
        self.assertEqual(len(exact["selected_evidence"]), 2)

        first_only_budget = test_whitespace_token_counter(self.build(records[:1])["context"])
        limited = self.build(records, budget=first_only_budget)
        self.assertEqual([item["chunk_id"] for item in limited["selected_evidence"]], ["first"])
        self.assertEqual([item["chunk_id"] for item in limited["omitted_evidence"]], ["second"])
        self.assertEqual(limited["omitted_evidence"][0]["omission_reason"], "token_budget_exceeded")
        self.assertIn("beta", limited["omitted_evidence"][0]["text"])

    def test_duplicate_variants_share_one_budgeted_block_but_keep_both_provenance_records(self):
        records = [
            evidence("shared", variant="stem_options", rank=1, score=0.2),
            evidence("shared", variant="stem_only", rank=2, score=0.8),
        ]
        full = self.build(records)
        exact_budget = full["metadata"]["token_count"]
        exact = self.build(records, budget=exact_budget)
        self.assertEqual(len(exact["selected_evidence"]), 1)
        self.assertEqual(len(exact["selected_evidence"][0]["provenance"]), 2)
        self.assertEqual(exact["metadata"]["token_count"], exact_budget)

        too_small = self.build(records, budget=exact_budget - 1)
        self.assertEqual(too_small["selected_evidence"], [])
        self.assertEqual(len(too_small["omitted_evidence"]), 1)
        self.assertEqual(len(too_small["omitted_evidence"][0]["provenance"]), 2)

    def test_all_evidence_omitted_by_budget_is_no_evidence(self):
        result = self.build([evidence("a"), evidence("b", rank=2)], budget=1)
        self.assertEqual(result["selected_evidence"], [])
        self.assertEqual(result["context"], "")
        self.assertEqual(result["metadata"]["evidence_status"], "no_evidence")
        self.assertEqual(result["metadata"]["no_evidence_reason"], "token_budget_exceeded")
        self.assertEqual(result["metadata"]["omitted_count"], 2)
        self.assertEqual(self.build([])["metadata"]["no_evidence_reason"], "no_retrieval_results")
        self.assertIsNone(self.build([evidence("a")])["metadata"]["no_evidence_reason"])

    def test_header_size_does_not_grow_with_word_level_spans(self):
        # Real KB records carry one span per OCR word plus source references.
        spans = [{"bbox": [i, i, i + 5, i + 5], "native_index": i, "pdf_page": 7, "word_id": f"w{i}"}
                 for i in range(500)]
        record = evidence("big-span", span=spans)
        record["source_references"] = [{"pdf_page": 8, "resource_id": "img", "sha256": "f" * 64}]
        result = self.build([record])
        header = result["context"].splitlines()[0]
        self.assertLess(len(header), 200)
        self.assertNotIn("bbox", result["context"])
        self.assertIn('"pages":[7,8]', header)
        self.assertEqual(result["selected_evidence"][0]["source_span"], spans)

    def test_single_evidence_over_budget_is_omitted_whole(self):
        record = evidence("large", text="unaltered content")
        result = self.build([record], budget=0)
        self.assertEqual(result["selected_evidence"], [])
        self.assertEqual(result["omitted_evidence"][0]["text"], "unaltered content")
        self.assertEqual(result["context"], "")

    def test_order_is_stable_and_does_not_use_score_to_break_rank_ties(self):
        records = [
            evidence("chunk-z", rank=1, score=0.99),
            evidence("chunk-b", source="source-b", rank=1, score=0.01),
            evidence("chunk-a", rank=1, score=0.5),
        ]
        expected = [("source-a", "chunk-a"), ("source-a", "chunk-z"), ("source-b", "chunk-b")]
        first = self.build(records)
        second = self.build(list(reversed(records)))
        actual = [(item["source_id"], item["chunk_id"]) for item in first["selected_evidence"]]
        reversed_actual = [(item["source_id"], item["chunk_id"]) for item in second["selected_evidence"]]
        self.assertEqual(actual, expected)
        self.assertEqual(reversed_actual, expected)

    def test_malformed_evidence_and_invalid_budget_are_rejected(self):
        malformed = [
            {"source_id": "s"},
            {**evidence("c"), "rank": 0},
            {**evidence("c"), "raw_score": float("nan")},
            {**evidence("c"), "source_span": "bad"},
            {**evidence("c"), "query_variant": ""},
        ]
        for record in malformed:
            with self.subTest(record=record), self.assertRaises(ValueError):
                self.build([record])
        for budget in (-1, 1.5, True):
            with self.subTest(budget=budget), self.assertRaises(ValueError):
                self.build([], budget=budget)
        with self.assertRaises(ValueError):
            build_evidence_context([], token_budget=0, token_counter=None)

    def test_counter_must_return_nonnegative_integer(self):
        with self.assertRaises(ValueError):
            build_evidence_context([], token_budget=0, token_counter=lambda _: -1)

    def test_query_variants_flow_through_t08_and_context(self):
        question = {
            "id": "q-flow",
            "question_type": "single_choice",
            "stem": "How should the gateway fault be investigated?",
            "options": {"D": "replace it", "B": "check route", "A": "ignore it", "C": "restart PLC"},
            "attachments": [],
        }
        variants = build_query_variants(question)
        retriever = BM25EvidenceRetriever.from_json(FIXTURE)
        self.assertEqual(list(variants), ["stem_only", "stem_options"])
        retrieved = retriever.retrieve(question, top_k=2)

        result = self.build(retrieved)
        self.assertTrue(result["selected_evidence"])
        self.assertTrue(any(
            item.get("query_variant") == "stem_options"
            for selected in result["selected_evidence"]
            for item in selected["provenance"]
        ))
        self.assertEqual(result["metadata"]["evidence_status"], "unknown_quality")


if __name__ == "__main__":
    unittest.main()
