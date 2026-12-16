import time
import unittest

from src.core.deadline import Supervisor


class SlowPayload:
    def __reduce__(self):
        time.sleep(1.5)
        return str, ("late",)


class Service:
    def __call__(self, q, budget):
        if q == "denied":
            raise TimeoutError("retry budget exhausted")
        if q == "invalid":
            raise ValueError("invalid request")
        if q == "crash":
            import os

            os._exit(12)
        if q == "hang":
            while True:
                time.sleep(1)
        if q == "slow":
            time.sleep(2)
        return q


class SlowFactory:
    def __reduce__(self):
        time.sleep(1.5)
        return type, (Service(),)


def make_service():
    from src.core.deadline import V2Service

    def retrieve(question, top_k):
        if question["id"] == "slow":
            time.sleep(3)
        return [{"text": "fixture"}]

    def answer_for(client):
        def answer(question, evidence):
            return ["B", "A"], {}

        return answer

    return V2Service(retrieve, answer_for, object(), top_k=3)


class DeadlineTest(unittest.TestCase):
    def test_v2_retrieval_deadline_and_recovery_preserve_contract(self):
        q = {
            "id": "slow",
            "question_type": "multiple_choice",
            "stem": "Fixture",
            "options": {"A": "First", "B": "Second"},
            "attachments": [],
        }
        with Supervisor(make_service) as worker:
            with self.assertRaises(TimeoutError):
                worker.run(q, seconds=0.25)
            self.assertEqual(
                worker.run(dict(q, id="next")),
                {
                    "id": "next",
                    "status": "OK",
                    "choices": ["A", "B"],
                    "diagnostics": {},
                },
            )
            self.assertEqual(
                worker.run(dict(q, stem=""))["error_code"], "INVALID_QUESTION"
            )

    def test_spawn_serialization_is_bounded(self):
        worker = Supervisor(SlowFactory())
        start = time.monotonic()
        with self.assertRaises(TimeoutError):
            worker.run("first", seconds=0.1)
        self.assertLess(time.monotonic() - start, 1.2)
        self.assertIsNone(worker.pid)

    def test_worker_errors_and_recovery(self):
        with Supervisor(Service) as worker:
            with self.assertRaisesRegex(TimeoutError, "retry budget"):
                worker.run("denied")
            with self.assertRaisesRegex(ValueError, "invalid request"):
                worker.run("invalid")
            with self.assertRaises(RuntimeError):
                worker.run("crash")
            self.assertEqual(worker.run({"id": "next"}), {"id": "next"})

    def test_slow_send_is_bounded_and_cannot_pollute_next_request(self):
        with Supervisor(Service) as worker:
            start = time.monotonic()
            with self.assertRaises(TimeoutError):
                worker.run(SlowPayload(), seconds=0.1)
            self.assertLess(time.monotonic() - start, 1.2)
            self.assertEqual(worker.run("new"), "new")

    def test_timeout_and_recovery(self):
        with Supervisor(Service) as worker:
            self.assertEqual(worker.run("first"), "first")
            pid = worker.pid
            self.assertEqual(worker.run("warm"), "warm")
            self.assertEqual(pid, worker.pid)
            start = time.monotonic()
            with self.assertRaises(TimeoutError):
                worker.run("slow", seconds=0.2)
            self.assertLess(time.monotonic() - start, 1.8)
            self.assertIsNone(worker.pid)
            self.assertEqual(worker.run("next", seconds=10), "next")
            self.assertNotEqual(pid, worker.pid)

    def test_hung_worker(self):
        with Supervisor(Service) as worker:
            with self.assertRaises(TimeoutError):
                worker.run("hang", seconds=0.25)
            self.assertIsNone(worker.pid)

    def test_retry_near_cutoff(self):
        from src.core.deadline import Budget, LimitedClient

        calls = []

        class Client:
            def create_chat_completion(self, **kwargs):
                calls.append(True)
                return "first"

        client = LimitedClient(Client(), Budget(time.monotonic() + 1), reserve=2)
        self.assertEqual(client.create_chat_completion(), "first")
        with self.assertRaises(TimeoutError):
            client.create_chat_completion()
        self.assertEqual(len(calls), 1)
