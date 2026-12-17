import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from web import create_app

HEAD = {"X-Axiom": "1"}
TF = "Câu hỏi (đúng hay sai?): Mệnh đề thử."
MC = "Câu hỏi: Câu thử.\nĐáp án:\nA. a\nB. b\nC. c\nD. d"
MULTI = MC.replace("Câu hỏi:", "Câu hỏi (có nhiều đáp án đúng):", 1)


class Engine:
    def __init__(self, code="NO_EVIDENCE", diagnostics=None, choices=None):
        self.code = code
        self.diagnostics = diagnostics or {}
        self.choices = choices or []

    def run(self, q, seconds):
        return dict(id=q["id"], status="ERROR" if self.code else "OK",
                    error_code=self.code, choices=self.choices, diagnostics=self.diagnostics)


class RandomFallback(unittest.TestCase):
    def ask(self, engine, body=TF, url="/answer?think=1", enabled=True, headers=HEAD):
        with TestClient(create_app(engine, random_fallback=enabled)) as client:
            return client.post(url, content=body, headers=headers).json()

    def test_single_and_true_false(self):
        for i in range(4):
            with patch("web.secrets.randbelow", return_value=i):
                result = self.ask(Engine(), MC)
                self.assertEqual((result["status"], result["answer_origin"], result["answer"], result["sources"]),
                                 ("OK", "random_fallback", "ABCD"[i], []))
        for i, expected in enumerate(("Đúng", "Sai")):
            with patch("web.secrets.randbelow", return_value=i):
                self.assertEqual(self.ask(Engine())["answer"], expected)

    def test_multi_all_nonempty_subsets(self):
        for n in range(15):
            with patch("web.secrets.randbelow", return_value=n):
                result = self.ask(Engine(), MULTI)
                expected = ", ".join(c for i, c in enumerate("ABCD") if (n + 1) & (1 << i))
                self.assertEqual((result["answer"], result["sources"], result["answer_origin"]), (expected, [], "random_fallback"))

    def test_explicit_abstention(self):
        for diagnostics in ({"abstained_reason": "insufficient_evidence", "evidence_ids": ["kb:1"]},
                            {"abstained_reason": "no_valid_evidence", "invalid_evidence_count": 0}):
            result = self.ask(Engine("INVALID_CHOICE", diagnostics))
            self.assertEqual((result["status"], result["answer_origin"], result["sources"]), ("OK", "random_fallback", []))

    def test_no_random_on_errors(self):
        cases = [Engine(code) for code in ("INFERENCE_ERROR", "RETRIEVAL_ERROR", "TIMEOUT", "INVALID_QUESTION", "UNSUPPORTED_ATTACHMENT", "INVALID_CHOICE")]
        cases += [Engine("INVALID_CHOICE", {"abstained_reason": "invalid_output_after_retries"}),
                  Engine("INVALID_CHOICE", {"abstained_reason": "no_valid_evidence", "invalid_evidence_count": 1}),
                  Engine("NO_EVIDENCE", {"thinking": {"guess": True}}), Engine("", {}, ["A"])]
        with patch("web.secrets.randbelow", side_effect=AssertionError("unexpected random")):
            for engine in cases:
                result = self.ask(engine)
                self.assertEqual((result["status"], result["answer"], result["sources"]), ("ERROR", "", []))
            self.assertEqual(self.ask(Engine(), enabled=False)["error"], "NO_EVIDENCE")
            self.assertEqual(self.ask(Engine(), url="/answer?think=0")["error"], "NO_EVIDENCE")
            self.assertEqual(self.ask(Engine(), body="bad")["error"], "INVALID_QUESTION")
            self.assertEqual(self.ask(Engine(), headers={**HEAD, "X-Axiom-Remaining-Ms": "0"})["error"], "TIMEOUT")

    def test_grounded_answer_unchanged(self):
        with patch("web.secrets.randbelow", side_effect=AssertionError("unexpected random")):
            result = self.ask(Engine("", {"evidence_ids": ["kb:1"]}, ["B"]))
        self.assertEqual((result["answer"], result["sources"], result["answer_origin"]), ("Sai", ["kb:1"], "rag"))
