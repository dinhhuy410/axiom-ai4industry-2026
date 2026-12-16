"""Integration: real Data/KB Candidate -> T08 adapter -> T12 context (-> T13 answerer).

Runs against the prebuilt KB built from the BTC source PDF. Nothing is rebuilt:
no OCR, chunking or index construction. Locations:

* KB: ``AXIOM_KB_ROOT`` (a directory containing
  ``data/knowledge_base_candidates/selected_candidate``), else the repository
  root, else ``received_data/`` (the unpack target in ``src/data/README.md``).
* Candidate code: ``src/data/kb_candidate`` (Data PR #19), else ``AXIOM_KB_CODE``
  (a directory containing ``kb_candidate``).
* T13 (optional): ``src.inference.grounded_mcq`` importable and a model
  manifest at ``AXIOM_MODEL_MANIFEST`` or ``models/manifest.json``.

Missing pieces skip with an explicit reason; a skip is not an integration PASS.
Questions below are written for retrieval checks only. Assertions cover
provenance and behaviour, never answer correctness: there are no reviewed
relevance labels.
"""

import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from src.retrieval.context import build_evidence_context, evidence_pages
from src.retrieval.evidence import BM25EvidenceRetriever

REPO = Path(__file__).resolve().parents[1]
CANDIDATE_RELATIVE = Path("data/knowledge_base_candidates/selected_candidate")

QUESTIONS_FILE = REPO / "tests" / "fixtures" / "kb_retrieval_questions.jsonl"
# RS-485 / Modbus / PROFIBUS, covering single, multiple and true/false types.
QUESTIONS = [json.loads(line) for line in QUESTIONS_FILE.read_text(encoding="utf-8").splitlines() if line.strip()]
NO_MATCH_QUESTION = {
    "id": "kb-no-match", "question_type": "single_choice",
    "stem": "qzxwvj kkqqzz", "options": {"A": "zzvvqq", "B": "jjxxqq"}, "attachments": [],
}


def char_estimate(text: str) -> int:
    """Same proxy T13 uses without a tokenizer; not a model token count."""
    return max(1, (len(text) + 2) // 3)


def _kb_root():
    candidates = [os.environ.get("AXIOM_KB_ROOT"), REPO, REPO / "received_data"]
    for root in candidates:
        if root and (Path(root) / CANDIDATE_RELATIVE / "manifest.json").is_file():
            return Path(root)
    return None


def _import_candidate():
    for location in (REPO / "src" / "data", os.environ.get("AXIOM_KB_CODE")):
        if location and (Path(location) / "kb_candidate" / "package.py").is_file():
            sys.path.insert(0, str(location))
            from kb_candidate.package import Candidate
            return Candidate
    return None


class RealKnowledgeBaseIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kb_root = _kb_root()
        if cls.kb_root is None:
            raise unittest.SkipTest("Real KB not found: unpack data_kb_handoff.zip or set AXIOM_KB_ROOT")
        cls.Candidate = _import_candidate()
        if cls.Candidate is None:
            raise unittest.SkipTest("Candidate code not found: merge Data PR #19 (src/data) or set AXIOM_KB_CODE")
        cls.kb = cls.Candidate(cls.kb_root / CANDIDATE_RELATIVE)
        cls.retriever = BM25EvidenceRetriever(candidate=cls.kb)

    def context(self, records, budget=1500):
        return build_evidence_context(records, token_budget=budget, token_counter=char_estimate)

    def test_queries_return_evidence_traceable_to_source_pages(self):
        for question in QUESTIONS:
            with self.subTest(question=question["id"]):
                records = self.retriever.retrieve(question, top_k=5)
                self.assertTrue(records)
                self.assertLessEqual(len(records), 5)
                for record in records:
                    chunk = self.kb.bychunk[record["chunk_id"]]
                    self.assertEqual(record["text"], chunk["canonical_text"])
                    self.assertEqual(record["source_id"], chunk["source_id"])
                    self.assertIn(record["query_variant"], ("stem_only", "stem_options"))
                    self.assertIsInstance(record["source_span"], list)
                    self.assertTrue(record["source_references"])
                    pages = evidence_pages(record)
                    self.assertTrue(pages)
                    self.assertLessEqual(set(pages), set(chunk["pdf_pages"]))

    def test_context_is_compact_and_keeps_full_provenance(self):
        for question in QUESTIONS:
            with self.subTest(question=question["id"]):
                records = self.retriever.retrieve(question, top_k=5)
                result = self.context(records, budget=10**9)
                selected = result["selected_evidence"]
                self.assertEqual(len(selected), len(records))
                text_chars = sum(len(item["text"]) for item in selected)
                # Header is bounded per chunk instead of carrying word-level spans.
                self.assertLessEqual(len(result["context"]), text_chars + 250 * len(selected))
                self.assertNotIn("bbox", result["context"])
                for item in selected:
                    self.assertTrue(item["provenance"])
                    self.assertTrue(all(isinstance(p["source_span"], list) for p in item["provenance"]))
                    header = f'"chunk_id":"{item["chunk_id"]}"'
                    self.assertIn(header, result["context"])

    def test_budget_selection_and_all_omitted_status(self):
        records = self.retriever.retrieve(QUESTIONS[0], top_k=5)
        limited = self.context(records, budget=600)
        self.assertLessEqual(limited["metadata"]["token_count"], 600)
        self.assertEqual(limited["metadata"]["selected_count"] + limited["metadata"]["omitted_count"], len(records))
        nothing = self.context(records, budget=10)
        self.assertEqual(nothing["metadata"]["evidence_status"], "no_evidence")
        self.assertEqual(nothing["metadata"]["no_evidence_reason"], "token_budget_exceeded")

    def test_retrieval_is_deterministic_and_input_is_not_mutated(self):
        question = json.loads(json.dumps(QUESTIONS[3]))
        first = self.retriever.retrieve(question, top_k=5)
        second = self.retriever.retrieve(question, top_k=5)
        self.assertEqual(first, second)
        self.assertEqual(question, QUESTIONS[3])

    def test_variant_selection_on_real_kb(self):
        question = QUESTIONS[2]
        for variant in ("stem_only", "stem_options"):
            with self.subTest(variant=variant):
                records = self.retriever.retrieve(question, top_k=5, variants=[variant])
                self.assertTrue(records)
                self.assertEqual({r["query_variant"] for r in records}, {variant})

    def test_no_match_returns_empty_and_no_evidence(self):
        self.assertEqual(self.retriever.retrieve(NO_MATCH_QUESTION, top_k=5), [])
        result = self.context([])
        self.assertEqual(result["metadata"]["evidence_status"], "no_evidence")

    def test_missing_or_corrupt_index_fails_loudly(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(OSError):
                self.Candidate(Path(tmp) / "missing")
            copy = Path(tmp) / "candidate"
            shutil.copytree(self.kb_root / CANDIDATE_RELATIVE, copy)
            (copy / "index" / "inverted.json").write_text("{}\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                self.Candidate(copy)


class _StubLLM:
    """Test double for llama.cpp that echoes the first offered label.

    It checks wiring and output parsing only; it is not a model and says
    nothing about answer accuracy.
    """

    def __init__(self):
        self.prompts = []

    def create_chat_completion(self, messages, temperature, max_tokens):
        self.prompts.append(messages)
        offered = messages[-1]["content"].rsplit("ANSWER (", 1)[1]
        return {"choices": [{"message": {"content": offered.split(",")[0].split(" ")[0]}}]}


class AnswererChainTests(unittest.TestCase):
    """Real KB -> retrieval -> context -> GroundedMCQAnswerer with a stub LLM."""

    @classmethod
    def setUpClass(cls):
        kb_root = _kb_root()
        Candidate = _import_candidate()
        if kb_root is None or Candidate is None:
            raise unittest.SkipTest("Real KB or Candidate code unavailable")
        try:
            from src.inference.grounded_mcq import GroundedMCQAnswerer
        except ImportError as exc:
            raise unittest.SkipTest(f"T13 answerer not importable (merge PR #22): {exc}")
        manifest = Path(os.environ.get("AXIOM_MODEL_MANIFEST", REPO / "models" / "manifest.json"))
        if not manifest.is_file():
            raise unittest.SkipTest("Model manifest not found: merge PR #21 or set AXIOM_MODEL_MANIFEST")
        cls.retriever = BM25EvidenceRetriever(candidate=Candidate(kb_root / CANDIDATE_RELATIVE))
        cls.llm = _StubLLM()
        cls.answerer = GroundedMCQAnswerer(manifest, llm_client=cls.llm, verify_checksum=False, n_ctx=2048)

    def test_selected_evidence_reaches_answerer_with_traceable_ids(self):
        for question in QUESTIONS:
            with self.subTest(question=question["id"]):
                records = self.retriever.retrieve(question, top_k=5)
                context = build_evidence_context(records, token_budget=1500, token_counter=char_estimate)
                selected = context["selected_evidence"]
                choices, diagnostics = self.answerer.answer(question, selected)
                self.assertEqual(len(choices), 1)
                self.assertIn(choices[0], question["options"])
                self.assertIsNone(diagnostics["abstained_reason"])
                self.assertTrue(diagnostics["evidence_ids"])
                prompt = self.llm.prompts[-1][-1]["content"]
                self.assertNotIn("bbox", prompt)
                self.assertIn(selected[0]["text"][:40], prompt)
                self.assertLessEqual(set(diagnostics["evidence_ids"]), {item["chunk_id"] for item in selected})
                self.assertEqual(diagnostics["invalid_evidence_count"], 0)
                self.assertLessEqual(diagnostics["prompt_tokens"], 2048)

    def test_empty_retrieval_abstains(self):
        records = self.retriever.retrieve(NO_MATCH_QUESTION, top_k=5)
        selected = build_evidence_context(records, token_budget=1500, token_counter=char_estimate)["selected_evidence"]
        choices, diagnostics = self.answerer.answer(NO_MATCH_QUESTION, selected)
        self.assertEqual(choices, [])
        self.assertEqual(diagnostics["abstained_reason"], "no_valid_evidence")


if __name__ == "__main__":
    unittest.main()
