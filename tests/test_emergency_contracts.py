import unittest
from src.core.btc_input import parse_btc_text
from src.inference.grounded_mcq import parse_v2_choices
from src.retrieval.context import build_evidence_context


class TestEmergencyContracts(unittest.TestCase):
    def test_single_wrapped(self):
        q = parse_btc_text("Câu hỏi: Mạng nào?\r\nDòng 2\r\nĐáp án:\r\nA. Một\r\ndòng dài\r\nB. Hai", "q")
        self.assertEqual(q["question_type"], "single_choice")
        self.assertEqual(q["stem"], "Mạng nào?\nDòng 2")
        self.assertEqual(q["options"], {"A": "Một\ndòng dài", "B": "Hai"})

    def test_multiple(self):
        q = parse_btc_text("Câu hỏi (có nhiều đáp án đúng): Mạng nào?\nĐáp án:\nC. Một\nA. Hai", "q")
        self.assertEqual(q["question_type"], "multiple_choice")
        self.assertEqual(list(q["options"]), ["C", "A"])

    def test_true_false(self):
        q = parse_btc_text("Câu hỏi (đúng hay sai?): Tín hiệu số.", "q")
        self.assertEqual(q["options"], {"A": "Đúng", "B": "Sai"})
        self.assertEqual(q["question_type"], "true_false")

    def test_duplicate_and_unknown(self):
        for text in ["Câu hỏi: x\nĐáp án:\nA. Một\nA. Hai",
                     "Câu hỏi không rõ: x", "Câu hỏi:\nĐáp án:\nA. Một\nB. Hai"]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_btc_text(text, "q")

    def test_bom_only(self):
        with self.assertRaises(ValueError):
            parse_btc_text("\ufeff", "q")

    def test_decorated_strict(self):
        opts = {"A": "Sai", "B": "Đúng"}
        def parse(raw):
            return parse_v2_choices(raw, question_type="true_false",
                                    valid_labels=list(opts), option_texts=opts)
        self.assertEqual(parse("A. Sai"), ["A"])
        for raw in ["A. Đúng", "A or B", "A. Sai, B", "A. Sai vì ..."]:
            self.assertEqual(parse(raw), [])

    def test_multi_duplicate(self):
        self.assertEqual(parse_v2_choices('["A","A"]', question_type="multiple_choice",
                                          valid_labels=["A", "B"]), [])

    def test_context_projection_keeps_provenance(self):
        evidence = [{"chunk_id": "c1", "source_id": "s", "text": "abc",
                     "rank": 1, "raw_score": 1, "retriever": "bm25",
                     "selected_reason": "test", "source_span": [{"page": 1}],
                     "metadata": {"long": "x" * 2000}}]
        result = build_evidence_context(evidence, token_budget=20, token_counter=len,
                                        render=lambda rows: "\n".join(r["text"] for r in rows))
        self.assertEqual(result["context"], "abc")
        self.assertEqual(result["selected_evidence"][0]["provenance"][0], evidence[0])
        self.assertEqual(result["metadata"]["token_count"], 3)

    def test_context_oversize(self):
        evidence = [{"chunk_id":"c", "source_id":"s", "text":"too long", "rank":1,
                     "raw_score":1, "retriever":"bm25", "selected_reason":"test"}]
        result = build_evidence_context(evidence, token_budget=1, token_counter=len,
                                        render=lambda rows: "".join(r["text"] for r in rows))
        self.assertEqual(result["selected_evidence"], [])
        self.assertEqual(result["omitted_evidence"][0]["omission_reason"], "token_budget_exceeded")
