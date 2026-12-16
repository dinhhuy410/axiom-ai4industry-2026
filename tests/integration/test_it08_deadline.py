"""Windows CPU smoke. Set IT08_ROOT to an assembled workspace with candidate
KB and manifest, then run unittest discovery from the deadline branch.
The compact projection is test-only until CTX-01 is fixed upstream.
"""

import ctypes
import os
import sys
import tempfile
import time
import unittest
from functools import partial
from pathlib import Path

from src.core.deadline import Supervisor, V2Service

ROOT = Path(os.environ.get("IT08_ROOT", ".")).resolve()


def block_network(event, args):
    if event.startswith("socket.") and event.split(".")[-1] in {
        "connect",
        "getaddrinfo",
        "gethostbyname",
        "gethostbyaddr",
        "sendto",
        "sendmsg",
    }:
        raise PermissionError("IT-08 requires local resources")


class Service:
    def __init__(self, entered):
        sys.path.append(str(ROOT))
        sys.addaudithook(block_network)
        from src.data.kb_candidate.package import Candidate
        from src.inference.grounded_mcq import GroundedMCQAnswerer
        from src.retrieval.evidence import BM25EvidenceRetriever

        self.kb = Candidate(ROOT / "data/knowledge_base_candidates/selected_candidate")
        self.adapter = BM25EvidenceRetriever(candidate=self.kb)
        self.settings = {
            "manifest_path": ROOT / "models/manifest.candidate.json",
            "base_dir": ROOT,
            "n_ctx": 4096,
            "n_gpu_layers": 0,
            "max_retries": 1,
            "allow_llm_prior_fallback": False,
        }
        self.model = GroundedMCQAnswerer(
            verify_checksum=True, **self.settings
        )._local_llm.load()
        self.entered = entered

    def __call__(self, q, budget):
        from unittest.mock import patch

        from src.inference.grounded_mcq import (
            GroundedMCQAnswerer,
            validate_evidence_chunks,
        )

        from src.retrieval import context

        def render(rows):
            pairs = validate_evidence_chunks(rows)[0]
            return "\n".join(f"[{cid}] {txt}" for cid, txt in pairs)

        def retrieve(question, top_k):
            rows = self.adapter.retrieve(question, top_k)
            with patch.object(context, "_render", render):
                return context.build_evidence_context(
                    rows,
                    token_budget=1600,
                    token_counter=lambda text: len(
                        self.model.tokenize(text.encode(), add_bos=False, special=True)
                    ),
                )["selected_evidence"]

        def answer_for(client):
            return GroundedMCQAnswerer(llm_client=client, **self.settings).answer

        service = V2Service(retrieve, answer_for, self.model, top_k=7)
        original = self.model.eval

        def observe(tokens):
            self.entered.touch()
            return original(tokens)

        self.model.eval = observe
        try:
            return service(q, budget)
        finally:
            self.model.eval = original


@unittest.skipUnless(
    sys.platform == "win32" and os.environ.get("IT08_ROOT"),
    "Requires Windows, IT08_ROOT, real candidate KB and GGUF",
)
class RealDeadline(unittest.TestCase):
    def test_actual_worker_exit_and_next_question(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        event = Path(directory.name) / "model-entered"
        q = {
            "id": "timeout",
            "question_type": "single_choice",
            "stem": "RS-485 sử dụng dạng tín hiệu nào?",
            "options": {"A": "Vi sai", "B": "Đơn cực"},
            "attachments": [],
        }
        with Supervisor(partial(Service, event)) as worker:
            pid = worker.pid
            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel.OpenProcess.restype = ctypes.c_void_p
            handle = kernel.OpenProcess(0x100000, False, pid)
            self.assertTrue(handle)
            try:
                t = time.monotonic()
                with self.assertRaises(TimeoutError):
                    worker.run(q, seconds=2)
                stopped = kernel.WaitForSingleObject(ctypes.c_void_p(handle), 0)
                print(
                    "timeout pid",
                    pid,
                    "elapsed",
                    time.monotonic() - t,
                    "eval entered",
                    event.exists(),
                    "Windows wait status",
                    stopped,
                    flush=True,
                )
                self.assertEqual(stopped, 0)
                self.assertTrue(event.exists())
                self.assertIsNone(worker.pid)
            finally:
                kernel.CloseHandle(ctypes.c_void_p(handle))
            event.unlink()
            t = time.monotonic()
            q2 = dict(q, id="recovered", stem="RS-485 dùng tín hiệu gì?")
            p = worker.run(q2, seconds=60)
            print(
                "recovered pid",
                worker.pid,
                "elapsed including startup",
                time.monotonic() - t,
                "status",
                p["status"],
                "attempts",
                p["diagnostics"].get("attempts"),
                flush=True,
            )
            self.assertNotEqual(pid, worker.pid)
            self.assertEqual(p["id"], q2["id"])
            self.assertEqual(p["status"], "OK")
            self.assertIn(p["choices"], (["A"], ["B"]))
            self.assertTrue(event.exists())
            self.assertGreater(p["diagnostics"]["attempts"], 0)
            self.assertFalse(p["diagnostics"]["llm_prior_fallback"])


if __name__ == "__main__":
    unittest.main()
