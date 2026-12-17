import time
import unittest

from src.core.rag import run_batch


class Worker:
    def __call__(self, question, budget):
        if question["id"] == "slow":
            time.sleep(4)
        return {
            "id": question["id"],
            "choices": ["A"],
            "status": "OK",
            "diagnostics": {},
        }


class TestTurns(unittest.TestCase):
    def test_timeout_recovery(self):
        first, second = run_batch([{"id": "slow"}, {"id": "next"}], Worker, 2.5)
        self.assertEqual(
            (first["id"], first["status"], first["choices"]), ("slow", "ERROR", [])
        )
        self.assertEqual(first["error_code"], "INFERENCE_ERROR")
        self.assertEqual(first["diagnostics"]["reason"], "deadline_exceeded")
        self.assertLess(first["diagnostics"]["turn_ms"], 2500)
        self.assertEqual((second["id"], second["status"]), ("next", "OK"))

    def test_publish_before_next_turn(self):
        published = []
        run_batch(
            [{"id": "first"}, {"id": "next"}],
            Worker,
            3,
            publish=lambda p: published.append(p["id"]),
        )
        self.assertEqual(published, ["first", "next"])
