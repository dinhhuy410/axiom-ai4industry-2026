import unittest
from src.evaluation.live_runner import clipboard, map_result


class TestEmergencyLiveEval(unittest.TestCase):
    def test_true_false_semantic_mapping(self):
        q = {"id": "q", "question_type": "true_false", "stem": "Một mệnh đề.", "options": {"B": "Đúng", "A": "Sai"}}
        self.assertEqual(clipboard(q), "Câu hỏi (đúng hay sai?): Một mệnh đề.")
        self.assertEqual(map_result(q, {"id":"q", "status":"OK", "choices":["A"], "answer_texts":["Đúng"]})["choices"], ["B"])
        self.assertEqual(map_result(q, {"id":"other", "status":"OK", "choices":["A"], "answer_texts":["Đúng"]})["choices"], [])

    def test_preserve_multiple_order(self):
        q = {"id":"q", "question_type":"multiple_choice", "stem":"Một câu.", "options":{"C":"Một","B":"Hai"}}
        self.assertEqual(clipboard(q), "Câu hỏi (có nhiều đáp án đúng): Một câu.\nĐáp án:\nC. Một\nB. Hai")
        self.assertEqual(map_result(q, {"id":"q","status":"OK","choices":["C","C"]})["status"], "ERROR")
