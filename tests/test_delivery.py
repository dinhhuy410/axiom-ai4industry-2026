import threading
import time
import unittest

from src.core.rag import run_batch


class Ready:
    def __call__(self, q, budget):
        return {"id": q["id"], "status": "OK", "choices": ["A"], "diagnostics": {}}


class TestDelivery(unittest.TestCase):
    def test_late_offer_cannot_be_accepted(self):
        frames = []

        def slow(frame):
            if frame["id"] == "first":
                time.sleep(1.8)
            frames.append(frame)

        result = run_batch([{"id": "first"}, {"id": "next"}], Ready, 1.6, publish=slow)
        self.assertEqual([r["status"] for r in result], ["ERROR", "OK"])
        self.assertEqual(result[0]["choices"], [])
        time.sleep(0.4)
        from src.core.delivery import receive

        self.assertEqual([r["id"] for r in frames], ["next", "first"])
        self.assertNotIn("status", frames[-1])
        self.assertEqual(receive(frames[-1])["status"], "ERROR")
        self.assertEqual(receive(frames[-1])["choices"], [])

    def test_blocked_publish_bounded_and_metrics(self):
        gate = threading.Event()

        def sink(frame):
            if frame["id"] == "first":
                gate.wait(10)

        start = time.monotonic()
        try:
            a, b = run_batch(
                [{"id": "first"}, {"id": "next"}], Ready, 1.7, publish=sink
            )
            self.assertLess(time.monotonic() - start, 5)
            self.assertEqual((a["status"], b["status"]), ("ERROR", "OK"))
            self.assertGreaterEqual(a["diagnostics"]["turn_ms"], 1690)
            for row in (a, b):
                d = row["diagnostics"]
                self.assertGreaterEqual(d["worker_ms"], 0)
                self.assertLessEqual(d["worker_ms"], d["decision_ms"])
                self.assertLessEqual(d["decision_ms"], d["turn_ms"])
        finally:
            gate.set()


class Stall:
    def __call__(self, q, budget):
        time.sleep(8)


class TestShutdown(unittest.TestCase):
    def test_cleanup_overrun_is_reported(self):
        from unittest.mock import patch

        from src.core import deadline

        stop = deadline._stop

        def delayed_reap(proc):
            stop(proc)
            time.sleep(1.4)

        with patch.object(deadline, "_stop", delayed_reap):
            (p,) = run_batch([{"id": "cleanup"}], Stall, 1.7)
        self.assertEqual((p["status"], p["choices"]), ("ERROR", []))
        self.assertIsNone(p["diagnostics"]["worker_ms"])
        self.assertGreaterEqual(p["diagnostics"]["cleanup_ms"], 1350)
        self.assertGreaterEqual(p["diagnostics"]["turn_ms"], 1700)
        self.assertTrue(p["diagnostics"]["cleanup_overrun"])


class TestPipe(unittest.TestCase):
    def test_full_pipe_returns_and_rejects_late_bytes(self):
        import json
        import os

        from src.core.delivery import PipeWriter, receive

        read, write = os.pipe()
        try:
            writer = PipeWriter(write)
            frames = []

            def congest(frame):
                frame["padding"] = "x" * 200000
                writer(frame)

            begin = time.monotonic()
            (result,) = run_batch([{"id": "pipe"}], Ready, 1.7, congest)
            self.assertLess(time.monotonic() - begin, 5)
            self.assertEqual(result["status"], "ERROR")
            with os.fdopen(read, "rb", closefd=False) as input_pipe:
                frames.append(json.loads(input_pipe.readline()))
            self.assertEqual(receive(frames[0])["status"], "ERROR")
        finally:
            os.close(read)
            os.close(write)

    def test_transport_refusal_never_returns_ok(self):
        def refuse(frame):
            raise TimeoutError("receiver unavailable")

        (result,) = run_batch([{"id": "refused"}], Ready, 2, refuse)
        self.assertEqual((result["status"], result["choices"]), ("ERROR", []))
