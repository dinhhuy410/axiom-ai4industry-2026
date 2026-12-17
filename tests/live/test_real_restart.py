"""Windows real Qwen3 recovery with the candidate factory. No context patches."""

import ctypes
import os
import sys
import time
import unittest
from functools import partial
from pathlib import Path

from src.core.deadline import Supervisor
from src.core.rag import build_service


@unittest.skipUnless(
    sys.platform == "win32" and os.getenv("RAG_MANIFEST"), "needs Windows, KB and GGUF"
)
class TestRecovery(unittest.TestCase):
    def test_real_restart(self):
        factory = partial(
            build_service, Path(os.environ["RAG_KB"]), Path(os.environ["RAG_MANIFEST"])
        )
        q = {
            "id": "interrupt",
            "question_type": "single_choice",
            "stem": "RS-485 sử dụng dạng tín hiệu nào?",
            "options": {"A": "Vi sai", "B": "Đơn cực"},
            "attachments": [],
        }
        win = ctypes.WinDLL("kernel32", use_last_error=True)
        win.OpenProcess.restype = ctypes.c_void_p
        with Supervisor(factory) as w:
            old = w.pid
            h = win.OpenProcess(0x100000, False, old)
            self.assertTrue(h)
            try:
                start = time.monotonic()
                with self.assertRaises(TimeoutError):
                    w.run(q, seconds=2)
                stopped = win.WaitForSingleObject(ctypes.c_void_p(h), 0)
                print(
                    "first",
                    old,
                    "elapsed",
                    round(time.monotonic() - start, 3),
                    "cleanup_ms",
                    w.cleanup_ms,
                    "wait",
                    stopped,
                    flush=True,
                )
                self.assertEqual(stopped, 0)
                self.assertIsNone(w.pid)
            finally:
                win.CloseHandle(ctypes.c_void_p(h))
            start = time.monotonic()
            answer = w.run(
                dict(q, id="recovered", stem="RS-485 dùng tín hiệu gì?"), seconds=58.75
            )
            print(
                "next",
                w.pid,
                "elapsed",
                round(time.monotonic() - start, 3),
                "worker_ms",
                w.worker_ms,
                "status",
                answer["status"],
                flush=True,
            )
            self.assertNotEqual(old, w.pid)
            self.assertEqual((answer["id"], answer["status"]), ("recovered", "OK"))
            self.assertTrue(answer["diagnostics"]["evidence_ids"])
            self.assertFalse(answer["diagnostics"]["llm_prior_fallback"])
