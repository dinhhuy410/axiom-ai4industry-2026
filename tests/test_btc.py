import unittest
from btc import parse

class BTC(unittest.TestCase):
    def test_paste(self):
        opts = "\r\nĐáp án:\r\nA. Một\r\nB. Hai\r\nC. Ba\r\nD. Bốn"
        for prefix,kind in [("","single_choice"),(" (có nhiều đáp án đúng)","multiple_choice"),(" (đúng hay sai?)","true_false")]:
            with self.subTest(kind=kind):
                tf = kind == "true_false"
                q=parse("Câu hỏi"+prefix+": Dòng 1\nDòng 2"+("" if tf else opts),"case")
                self.assertEqual(q,dict(id="case",stem="Dòng 1\nDòng 2",question_type=kind,
                    attachments=[],options={"A":"Đúng","B":"Sai"} if tf else {"A":"Một","B":"Hai","C":"Ba","D":"Bốn"}))
