import hashlib
import json
import time
import unittest
from pathlib import Path

from src.core.deadline import Supervisor
from src.core.rag import TurnController
from src.core.web import create_app
from deployment.render_compose import compose_text
from fastapi.testclient import TestClient


def synthetic_factory():
    def service(q, budget):
        if q["id"] == "crash":
            raise RuntimeError("synthetic error")
        if q["id"] == "slow":
            time.sleep(5)
        return {"id": q["id"], "status": "OK", "choices": ["A"], "diagnostics": {"evidence_ids": ["synthetic"]}}
    return service


class TestEmergencyRuntime(unittest.TestCase):
    def test_failure_then_recovery(self):
        with Supervisor(synthetic_factory) as worker:
            controller = TurnController(worker, seconds=5)
            first = controller.answer({"id": "crash"})
            self.assertEqual((first["status"], first["choices"]), ("ERROR", []))
            second = controller.answer({"id": "next"})
            self.assertEqual((second["id"], second["status"]), ("next", "OK"))

    def test_timeout_then_recovery(self):
        with Supervisor(synthetic_factory) as worker:
            old = worker.pid
            controller = TurnController(worker, seconds=2)
            row = controller.answer({"id": "slow"})
            self.assertEqual((row["status"], row["choices"]), ("ERROR", []))
            self.assertIsNone(worker.pid)
            controller.seconds = 5
            self.assertEqual(controller.answer({"id": "next"})["status"], "OK")
            self.assertNotEqual(worker.pid, old)

    def test_http_paste(self):
        with TestClient(create_app(synthetic_factory)) as client:
            self.assertEqual(client.get("/ready").status_code, 200)
            response = client.post("/answer", json={"id": "q", "text": "Câu hỏi (đúng hay sai?): Mệnh đề thử."})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["answer_texts"], ["Đúng"])
            malformed = client.post("/answer", content='{"id":"x","id":"y","text":"x"}')
            self.assertEqual(malformed.status_code, 400)

    def test_compose_pull_only(self):
        image = "example.test/private/axiom@sha256:" + "a"*64
        result = compose_text(image, 9006, "example-alias")
        self.assertIn(image, result)
        self.assertIn('9006:8000', result)
        self.assertNotIn("build:", result)
        self.assertIn("external: true", result)
        with self.assertRaises(ValueError):
            compose_text("mutable:latest", 9006, "x")

    def test_frozen_ocr_bytes(self):
        root = Path(__file__).resolve().parents[1]
        hashes = json.loads((root / "src/data/config/ocr.json").read_text(encoding="utf-8"))["algorithm_sources"]
        self.assertEqual(len(hashes), 21)
        for name, expected in hashes.items():
            with self.subTest(name=name):
                self.assertEqual(hashlib.sha256((root / "src/data/ocr_pipeline" / name).read_bytes()).hexdigest(), expected)
