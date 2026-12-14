"""Unit tests cho src/evaluation. Chạy: python -m unittest discover -s tests -t ."""
import json
import socket
import tempfile
import time
import unittest
from pathlib import Path

from src.evaluation import analyze as A
from src.evaluation import dataset as D
from src.evaluation import harness as H
from src.evaluation import metrics as M
from src.evaluation.io import load_labels, load_predictions, load_questions
from src.evaluation.validate import (has_errors, validate_predictions, validate_questions,
                                     validate_submission)

ROOT = Path(__file__).resolve().parents[1]
Q_PATH = ROOT / "data/fixtures/eval/sample_questions.jsonl"
L_PATH = ROOT / "data/fixtures/eval/sample_labels.jsonl"


def q(qid, a="x a", b="x b", c="x c", d="x d", **kw):
    return {"id": qid, "stem": f"stem {qid}", "options": {"A": a, "B": b, "C": c, "D": d}, **kw}


def ok(qid, choice):
    return {"id": qid, "choice": choice, "status": "OK"}


def codes(issues):
    return {i["code"] for i in issues}


QS = [q("1"), q("2"), q("3")]


class TestValidate(unittest.TestCase):
    def test_valid_predictions_pass(self):
        self.assertEqual(validate_predictions([ok("1", "A"), ok("2", "B"), ok("3", "C")], QS), [])

    def test_contract_violations(self):
        preds = [ok("2", "B"), ok("1", "a"), ok("1", "A"), ok("9", "A"),
                 {"id": "3", "choice": "C", "status": "ERROR", "error_code": "X"}]
        c = codes(validate_predictions(preds, QS))
        self.assertTrue({"ORDER_CHANGED", "INVALID_CHOICE", "DUPLICATE_PREDICTION", "UNKNOWN_ID",
                         "FAKE_CHOICE_ON_ERROR"} <= c)

    def test_missing_prediction(self):
        self.assertIn("MISSING_PREDICTION", codes(validate_predictions([ok("1", "A")], QS)))

    def test_bad_questions(self):
        bad = [q("1"), q("1"), {"id": "2", "stem": "", "options": {"A": "1", "B": "2", "C": "3"}}]
        c = codes(validate_questions(bad))
        self.assertTrue({"DUPLICATE_ID", "EMPTY_STEM", "BAD_OPTIONS"} <= c)

    def test_submission(self):
        rows = [{"id": "1", "answer": "A"}, {"id": "2", "answer": ""}]
        c = codes(validate_submission(rows, QS))
        self.assertEqual(c, {"MISSING_ANSWER", "MISSING_PREDICTION"})
        self.assertFalse(has_errors(validate_submission(
            [{"id": i, "answer": "D"} for i in ("1", "2", "3")], QS)))


class TestMetrics(unittest.TestCase):
    def test_accuracy_na_without_labels(self):
        m = M.compute_metrics(QS, [ok("1", "A")], {})
        self.assertIsNone(m["accuracy"])

    def test_errors_count_wrong_and_disputed_excluded(self):
        labels = {"1": {"answer": "A", "status": "VERIFIED"}, "2": {"answer": "B", "status": "DRAFT"},
                  "3": {"answer": "C", "status": "DISPUTED"}}
        preds = [ok("1", "A"), {"id": "2", "choice": None, "status": "ERROR"}, ok("3", "C")]
        m = M.compute_metrics(QS, preds, labels)
        self.assertEqual((m["n_scored"], m["n_correct"], m["accuracy"]), (2, 1, 0.5))
        self.assertEqual(m["accuracy_verified_only"], 1.0)

    def test_accuracy_by_qtype_and_topic(self):
        qs = [q("1", qtype="log_analysis", topic="network"), q("2", qtype="log_analysis", topic="plc"),
              q("3", qtype="concept", topic="plc")]
        labels = {i: {"answer": "A", "status": "VERIFIED"} for i in ("1", "2", "3")}
        preds = [{**ok("1", "A"), "latency_s": 1.0}, {**ok("2", "B"), "latency_s": 3.0}, ok("3", "A")]
        m = M.compute_metrics(qs, preds, labels)
        self.assertEqual(m["accuracy_by_qtype"]["log_analysis"],
                         {"n": 2, "accuracy": 0.5, "mean_latency_s": 2.0})
        self.assertEqual(m["accuracy_by_qtype"]["concept"]["accuracy"], 1.0)
        self.assertEqual(m["accuracy_by_topic"]["plc"]["n"], 2)

    def test_percentile_and_latency(self):
        self.assertEqual(M.percentile(list(range(1, 101)), 95), 95)
        s = M.latency_stats([1.0, 2.0, 3.0], total_runtime_s=6.0)
        self.assertEqual((s["mean_s"], s["throughput_qps"]), (2.0, 0.5))

    def test_mcnemar(self):
        self.assertEqual(M.mcnemar_exact_p(0, 0), 1.0)
        self.assertLess(M.mcnemar_exact_p(0, 10), 0.01)


def _slow(question):
    time.sleep(1)
    return "A"


def _boom(question):
    raise ValueError("boom")


def _short_batch(questions):
    return ["A"] * (len(questions) - 1)


def _leak_check(question):
    assert "answer" not in question and "explanation" not in question, "nhãn bị rò cho runner"
    return "B"


class TestHarness(unittest.TestCase):
    def test_timeout_exception_and_string_output(self):
        preds, _ = H.run_questions(_slow, [q("1")], timeout_s=0.05)
        self.assertEqual(preds[0]["status"], "TIMEOUT")
        preds, _ = H.run_questions(_boom, [q("1")])
        self.assertEqual((preds[0]["status"], preds[0]["error_code"]), ("ERROR", "EXCEPTION:ValueError"))
        preds, _ = H.run_questions(lambda x: " C ", [q("1")])
        self.assertEqual((preds[0]["choice"], preds[0]["status"]), ("C", "OK"))
        self.assertIn("latency_s", preds[0])

    def test_partial_batch(self):
        preds, _ = H.run_questions(_short_batch, QS, mode="batch")
        self.assertEqual([p["status"] for p in preds], ["OK", "OK", "ERROR"])
        self.assertEqual(preds[2]["error_code"], "PARTIAL_BATCH")

    def test_offline_guard(self):
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        try:
            with H.OfflineGuard() as g:
                c = socket.socket()
                c.connect(srv.getsockname())  # loopback được phép
                c.close()
                with socket.socket() as s, self.assertRaises(ConnectionRefusedError):
                    s.connect(("10.255.255.1", 80))
                with self.assertRaises(socket.gaierror):
                    socket.getaddrinfo("example.com", 443)
            self.assertEqual(g.violations, ["10.255.255.1", "dns:example.com"])
        finally:
            srv.close()

    def test_end_to_end_no_label_leak(self):
        with tempfile.TemporaryDirectory() as tmp:
            qfile = Path(tmp) / "q.jsonl"
            qfile.write_text("\n".join(json.dumps({**q(str(i)), "answer": "B", "explanation": "x"})
                                       for i in range(4)), encoding="utf-8")
            out, m = H.run_benchmark(qfile, "tests.test_evaluation:_leak_check", out_root=tmp, progress=False)
            self.assertEqual(m["accuracy"], 1.0)  # nhãn lấy từ trường answer trong file câu hỏi
            for f in ("meta.json", "predictions.jsonl", "metrics.json", "per_question.csv", "report.md"):
                self.assertTrue((out / f).exists(), f)
            self.assertEqual(len(load_predictions(out / "predictions.jsonl")), 4)


class TestAnalyze(unittest.TestCase):
    def test_classify(self):
        lab = {"answer": "A", "source_id": "doc1"}
        self.assertEqual(A.classify({"status": "TIMEOUT"}, lab), "timeout")
        self.assertEqual(A.classify({"status": "OK", "choice": "X"}, lab), "format_invalid")
        self.assertEqual(A.classify({"status": "OK", "choice": "B", "diagnostics": {"evidence": []}}, lab), "no_evidence")
        ev = {"evidence": [{"chunk_id": "doc2:ch1"}]}
        self.assertEqual(A.classify({"status": "OK", "choice": "B", "diagnostics": ev}, lab), "retrieval_miss")
        ev = {"evidence": [{"source_id": "doc1"}]}
        self.assertEqual(A.classify({"status": "OK", "choice": "B", "diagnostics": ev}, lab), "reasoning_error")

    def test_permutation_roundtrip(self):
        base = q("1", "a", "b", "c", "d")
        for shift in range(4):
            new_q, mp = A.permute_question(base, shift)
            for new_letter, orig in mp.items():
                self.assertEqual(new_q["options"][new_letter], base["options"][orig])

    def test_permutation_test_detects_letter_bias(self):
        r = A.permutation_test(lambda x: "A", [q("1"), q("2")], {})
        self.assertEqual(r["consistency_rate"], 0.0)  # luôn chọn A -> không nhất quán


class TestDataset(unittest.TestCase):
    def test_near_duplicate_with_reordered_options(self):
        a = q("1", "Modbus 502", "HTTP 80", "SSH 22", "DNS 53")
        b = q("2", "DNS 53", "SSH 22", "HTTP 80", "Modbus 502")
        b["stem"] = a["stem"]
        self.assertEqual(len(D.find_near_duplicates([a, b])), 1)

    def test_split_keeps_groups_together(self):
        qs = [q(str(i), group=f"g{i % 5}") for i in range(50)]
        dev, hold = D.split_dev_holdout(qs, 0.4)
        self.assertEqual(len(dev) + len(hold), 50)
        self.assertFalse({x["group"] for x in dev} & {x["group"] for x in hold})


class TestSampleSet(unittest.TestCase):
    def test_sample_fixture_is_valid_and_balanced(self):
        qs = load_questions(Q_PATH)
        labels = load_labels(L_PATH)
        self.assertEqual(validate_questions(qs), [])
        self.assertEqual(set(labels), {x["id"] for x in qs})
        self.assertTrue(all(x.get("qtype") and x.get("topic") for x in qs))
        counts = [sum(l["answer"] == c for l in labels.values()) for c in "ABCD"]
        self.assertLessEqual(max(counts) - min(counts), 2)


if __name__ == "__main__":
    unittest.main()
