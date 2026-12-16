import unittest
from fastapi.testclient import TestClient
from src.core.deadline import V2Service
from src.core.web import create_app

def profile_factory():
    return V2Service(lambda q,k:[{"chunk_id":"demo"}],
                     lambda client:lambda q,e:(["A"],{"evidence_ids":["demo"]}),
                     object(),top_k=7,profile={})

class TestPerformanceProfile(unittest.TestCase):
    def test_opt_in_profile_via_answer(self):
        with TestClient(create_app(profile_factory)) as client:
            for ident in ("one","two"):
                row=client.post("/answer",json={"id":ident,"text":"Câu hỏi (đúng hay sai?): Mệnh đề thử."}).json()
                self.assertEqual((row["id"],row["status"],row["choices"]),(ident,"OK",["A"]))
                self.assertEqual(row["evidence_ids"],["demo"])
                p=row["performance"]
                self.assertEqual(p["attempts"],0)
                for k in ("retrieval_context_ms","answer_ms","worker_ms","decision_ms"):
                    self.assertGreaterEqual(p[k],0)
