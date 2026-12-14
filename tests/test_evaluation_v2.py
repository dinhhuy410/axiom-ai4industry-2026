"""Unit tests cho Contract v2 (single_choice, multiple_choice, true_false) và Timed Match Simulator."""
from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path

from src.evaluation import analyze as A
from src.evaluation import harness as H
from src.evaluation import metrics as M
from src.evaluation import mock_runner as MR
from src.evaluation import simulator as S
from src.evaluation.io import load_labels, load_questions
from src.evaluation.validate import (has_errors, validate_labels, validate_predictions,
                                     validate_questions, validate_submission)

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "data" / "fixtures" / "eval"


def _sample_v2():
    qs = [
        {
            "id": "q1",
            "question_type": "single_choice",
            "topic": "fieldbus",
            "qtype": "concept",
            "stem": "RS-485 truyền tín hiệu theo kiểu nào?",
            "options": {"A": "Đơn cực", "B": "Vi sai", "C": "Quang", "D": "Vô tuyến"},
            "attachments": [],
        },
        {
            "id": "q2",
            "question_type": "multiple_choice",
            "topic": "fieldbus",
            "qtype": "concept",
            "stem": "Chọn các giao thức fieldbus công nghiệp:",
            "options": {"A": "PROFIBUS", "B": "Modbus", "C": "SMTP", "D": "CANopen"},
            "attachments": [],
        },
        {
            "id": "q3",
            "question_type": "true_false",
            "topic": "network",
            "qtype": "concept",
            "stem": "Modbus TCP dùng cổng mặc định 502?",
            "options": {"T": "Đúng", "F": "Sai"},
            "attachments": [],
        },
    ]
    labels = {
        "q1": {"answer": "B", "answers": ["B"], "status": "VERIFIED", "source_id": "doc1"},
        "q2": {"answer": "A,B,D", "answers": ["A", "B", "D"], "status": "VERIFIED", "source_id": "doc2"},
        "q3": {"answer": "T", "answers": ["T"], "status": "VERIFIED", "source_id": "doc3"},
    }
    return qs, labels


class TestContractV2Validation(unittest.TestCase):
    def test_valid_v2_questions_labels_predictions(self):
        qs, labels = _sample_v2()
        self.assertFalse(has_errors(validate_questions(qs)))
        self.assertFalse(has_errors(validate_labels(labels, qs)))
        preds = [
            {"id": "q1", "choices": ["B"], "status": "OK", "diagnostics": {}},
            {"id": "q2", "choices": ["D", "A", "B"], "status": "OK", "diagnostics": {}},
            {"id": "q3", "choices": ["T"], "status": "OK", "diagnostics": {}},
        ]
        self.assertFalse(has_errors(validate_predictions(preds, qs)))

    def test_v2_prediction_violations(self):
        qs, _ = _sample_v2()
        preds = [
            {"id": "q1", "choices": ["A", "B"], "status": "OK"},        # single_choice > 1
            {"id": "q2", "choices": ["A", "A"], "status": "OK"},        # duplicate choice
            {"id": "q3", "choices": ["T"], "status": "ERROR", "error_code": "INFERENCE_ERROR"},  # fake choice on error
        ]
        codes = {i["code"] for i in validate_predictions(preds, qs)}
        self.assertIn("INVALID_CHOICE", codes)
        self.assertIn("FAKE_CHOICE_ON_ERROR", codes)

    def test_v2_submission_validation(self):
        qs, _ = _sample_v2()
        good_rows = [
            {"id": "q1", "answer": "B"},
            {"id": "q2", "answer": "A,B,D"},
            {"id": "q3", "answer": "T"},
        ]
        self.assertFalse(has_errors(validate_submission(good_rows, qs)))

        bad_rows = [
            {"id": "q1", "answer": "A,B"},  # single_choice with 2 answers
            {"id": "q2", "answer": "A,Z"},  # unknown option Z
            {"id": "q3", "answer": ""},     # missing
        ]
        codes = {i["code"] for i in validate_submission(bad_rows, qs)}
        self.assertIn("INVALID_ANSWER", codes)
        self.assertIn("MISSING_ANSWER", codes)

    def test_v2_fixture_files_valid(self):
        qs = load_questions(FIXTURES_DIR / "sample_questions_v2.jsonl")
        labels = load_labels(FIXTURES_DIR / "sample_labels_v2.jsonl", qs)
        self.assertEqual(len(qs), 6)
        self.assertEqual(len(labels), 6)
        self.assertFalse(has_errors(validate_questions(qs)))
        self.assertFalse(has_errors(validate_labels(labels, qs)))


class TestContractV2MetricsAndHarness(unittest.TestCase):
    def test_exact_match_per_question_type(self):
        qs, labels = _sample_v2()
        preds = [
            {"id": "q1", "choices": ["B"], "status": "OK", "latency_s": 0.1},
            {"id": "q2", "choices": ["A", "B"], "status": "OK", "latency_s": 0.2},  # partial match -> wrong
            {"id": "q3", "choices": ["T"], "status": "OK", "latency_s": 0.3},
        ]
        m, issues = H.evaluate_run(qs, preds, labels)
        self.assertFalse(has_errors(issues))
        self.assertAlmostEqual(m["accuracy"], round(2 / 3, 4))
        self.assertEqual(m["accuracy_by_question_type"]["single_choice"]["accuracy"], 1.0)
        self.assertEqual(m["accuracy_by_question_type"]["multiple_choice"]["accuracy"], 0.0)
        self.assertEqual(m["accuracy_by_question_type"]["true_false"]["accuracy"], 1.0)

    def test_v2_order_independent_exact_match(self):
        qs, labels = _sample_v2()
        preds = [
            {"id": "q1", "choices": ["B"], "status": "OK", "latency_s": 0.1},
            {"id": "q2", "choices": ["D", "B", "A"], "status": "OK", "latency_s": 0.2},
            {"id": "q3", "choices": ["T"], "status": "OK", "latency_s": 0.3},
        ]
        m, issues = H.evaluate_run(qs, preds, labels)
        self.assertFalse(has_errors(issues))
        self.assertEqual(m["accuracy"], 1.0)

    def test_v2_harness_and_analyze_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_dir, m = H.run_benchmark(
                FIXTURES_DIR / "sample_questions_v2.jsonl",
                "src.evaluation.mock_runner:run_inference_v2_mock",
                labels_path=FIXTURES_DIR / "sample_labels_v2.jsonl",
                mode="batch",
                out_root=tmp,
                offline=True,
                progress=False,
            )
            self.assertEqual(m["format_issue_count"]["ERROR"], 0)
            self.assertEqual(m["n_predictions"], 6)
            self.assertIn("multiple_choice", m["accuracy_by_question_type"])
            self.assertIn("true_false", m["accuracy_by_question_type"])
            summary = A.analyze_run(out_dir)
            self.assertTrue((out_dir / "errors.md").exists())
            self.assertIn("n_wrong", summary)

    def test_v2_permutation_supports_multiple_choice_and_true_false(self):
        qs, labels = _sample_v2()
        res = A.permutation_test(MR.answer_v2, qs, labels, mode="single", timeout_s=5.0)
        self.assertEqual(res["n_questions"], 3)
        self.assertIsNotNone(res["consistency_rate"])


class TestTimedMatchSimulator(unittest.TestCase):
    def test_timed_simulator_scores_and_budgets(self):
        qs, labels = _sample_v2()

        def runner(q):
            if q["id"] == "q1":
                return {"id": "q1", "choices": ["B"], "status": "OK"}
            if q["id"] == "q2":
                time.sleep(0.15)  # vượt hard_cap 0.08s -> TIMEOUT -> PASS_TURN
                return {"id": "q2", "choices": ["A", "B", "D"], "status": "OK"}
            return {"id": "q3", "choices": ["F"], "status": "OK"}  # sai -> PASS_TURN

        res = S.simulate_match(
            runner, qs, labels,
            hard_cap_s=0.08, soft_max_s=0.05, soft_p95_s=0.05, offline=True,
        )
        ms = res["match_summary"]
        self.assertEqual(ms["n_questions"], 3)
        self.assertEqual(ms["score"], 1)
        self.assertEqual(ms["turns_passed"], 2)
        self.assertEqual(ms["max_streak"], 1)
        self.assertEqual(ms["n_over_hard_cap"], 1)
        self.assertFalse(ms["all_within_hard_cap"])
        self.assertEqual(res["turns"][0]["turn_outcome"], "SCORE")
        self.assertEqual(res["turns"][1]["turn_outcome"], "PASS_TURN")
        self.assertEqual(res["turns"][1]["status"], "TIMEOUT")
        self.assertEqual(res["turns"][2]["turn_outcome"], "PASS_TURN")


if __name__ == "__main__":
    unittest.main()
