import json
import unittest
from pathlib import Path

from src.core.mock_adapters import mock_retrieve
from src.core.runner import run_inference
from src.inference import MockModelAdapter, answer, create_answerer, parse_choice


def _sample_question(q_id="q-test-1", options=None):
    return {
        "id": q_id,
        "stem": "Thiết bị nào chuyển tiếp khung Ethernet?",
        "options": options
        or {"A": "Switch", "B": "Monitor", "C": "Keyboard", "D": "Printer"},
        "attachments": [],
    }


def _sample_evidence():
    return [
        {
            "chunk_id": "mock-facts:ethernet",
            "source_id": "mock-facts",
            "source_span": {"section": "ethernet", "offset": None},
            "text": "Switch chuyển tiếp khung Ethernet.",
            "query_variant": "stem_only",
            "retriever": "mock",
            "rank": 1,
            "raw_score": 1.0,
            "selected_reason": "keyword_match",
        }
    ]


class TestInferenceAdapter(unittest.TestCase):
    def test_valid_choices_a_b_c_d(self):
        for label in ("A", "B", "C", "D"):
            with self.subTest(label=label):
                custom_answer = create_answerer(MockModelAdapter(fixed_output=label))
                choice, diagnostics = custom_answer(_sample_question(), _sample_evidence())
                self.assertEqual(choice, label)
                self.assertEqual(diagnostics["evidence_ids"], ["mock-facts:ethernet"])

    def test_option_permutation_independence(self):
        permuted = _sample_question(
            options={"A": "Monitor", "B": "Keyboard", "C": "Printer", "D": "Switch"}
        )
        choice, diagnostics = answer(permuted, _sample_evidence())
        self.assertEqual(choice, "D")
        self.assertEqual(diagnostics["evidence_ids"], ["mock-facts:ethernet"])

    def test_parse_choice_accepts_formatted_and_rejects_invalid_outputs(self):
        self.assertEqual(parse_choice("Đáp án: C"), "C")
        self.assertEqual(parse_choice("(b)."), "B")
        self.assertEqual(parse_choice("Answer: d)"), "D")
        for bad_output in ("", "   ", "E", "A hoặc B", "Không có đáp án"):
            with self.subTest(raw=bad_output):
                self.assertIsNone(parse_choice(bad_output))

    def test_invalid_output_triggers_invalid_choice_in_runner(self):
        custom_answer = create_answerer(MockModelAdapter(fixed_output="E"))
        preds = run_inference(
            [_sample_question()],
            retrieve=lambda q, k: _sample_evidence(),
            answer=custom_answer,
            top_k=1,
        )
        self.assertEqual(len(preds), 1)
        self.assertEqual(preds[0]["status"], "ERROR")
        self.assertEqual(preds[0]["error_code"], "INVALID_CHOICE")
        self.assertIsNone(preds[0]["choice"])
        self.assertEqual(preds[0]["diagnostics"]["raw_output"], "E")
        self.assertEqual(preds[0]["diagnostics"]["evidence_ids"], ["mock-facts:ethernet"])

    def test_non_json_serializable_adapter_output_keeps_diagnostics_json_safe(self):
        class _ObjectOutputAdapter:
            model_id = "external-object-adapter"

            def generate(self, prompt, *, question=None, evidence=None):
                return object()

        custom_answer = create_answerer(_ObjectOutputAdapter())
        preds = run_inference(
            [_sample_question()],
            retrieve=lambda q, k: _sample_evidence(),
            answer=custom_answer,
            top_k=1,
        )
        self.assertEqual(len(preds), 1)
        self.assertEqual(preds[0]["status"], "ERROR")
        self.assertEqual(preds[0]["error_code"], "INVALID_CHOICE")
        self.assertIsNone(preds[0]["choice"])
        self.assertIsInstance(preds[0]["diagnostics"]["raw_output"], str)
        json.dumps(preds)

    def test_model_unavailable_raises_runtime_error_and_runner_records_inference_error(self):
        unavailable_answer = create_answerer(MockModelAdapter(available=False))
        with self.assertRaises(RuntimeError):
            unavailable_answer(_sample_question(), _sample_evidence())

        preds = run_inference(
            [_sample_question()],
            retrieve=lambda q, k: _sample_evidence(),
            answer=unavailable_answer,
            top_k=1,
        )
        self.assertEqual(preds[0]["status"], "ERROR")
        self.assertEqual(preds[0]["error_code"], "INFERENCE_ERROR")
        self.assertIsNone(preds[0]["choice"])
        self.assertEqual(preds[0]["diagnostics"], {})

    def test_integration_with_mock_retrieve_and_fixture(self):
        questions = json.loads(
            Path("tests/fixtures/mock_questions.json").read_text(encoding="utf-8")
        )
        preds = run_inference(questions, retrieve=mock_retrieve, answer=answer, top_k=1)
        self.assertEqual(
            [(p["id"], p["choice"], p["status"]) for p in preds],
            [
                ("q003", "A", "OK"),
                ("q001", "B", "OK"),
                ("q-điện-004", "C", "OK"),
                ("q002", "D", "OK"),
            ],
        )


if __name__ == "__main__":
    unittest.main()