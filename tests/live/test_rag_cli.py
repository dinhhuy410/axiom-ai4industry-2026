import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class TestRagCLI(unittest.TestCase):
    @unittest.skipUnless(os.getenv("RAG_MANIFEST"), "requires candidate KB and GGUF")
    def test_warm_real_rag(self):
        q = {
            "id": "one",
            "question_type": "single_choice",
            "stem": "RS-485 sử dụng dạng tín hiệu nào?",
            "options": {"A": "Vi sai", "B": "Đơn cực"},
            "attachments": [],
        }
        with tempfile.TemporaryDirectory() as temp:
            src, dst = Path(temp) / "in.json", Path(temp) / "out.json"
            src.write_text(json.dumps([q, dict(q, id="two")]), encoding="utf8")
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "src.core.cli",
                    "--mode",
                    "rag",
                    "--input",
                    str(src),
                    "--output",
                    str(dst),
                    "--manifest",
                    os.environ["RAG_MANIFEST"],
                    "--kb",
                    os.environ["RAG_KB"],
                ],
                capture_output=True,
                check=False,
                text=True,
                timeout=200,
            )
            print(result.stderr, flush=True)
            self.assertEqual(result.returncode, 0)
            rows = json.loads(dst.read_text(encoding="utf8"))
            self.assertEqual([row["id"] for row in rows], ["one", "two"])
            for row in rows:
                self.assertEqual(row["status"], "OK")
                self.assertTrue(row["diagnostics"]["evidence_ids"])
                self.assertFalse(row["diagnostics"]["llm_prior_fallback"])
                self.assertLess(row["diagnostics"]["turn_ms"], 60000)
            self.assertTrue(rows[0]["diagnostics"]["worker_pid"])
            self.assertEqual(
                rows[0]["diagnostics"]["worker_pid"],
                rows[1]["diagnostics"]["worker_pid"],
            )
