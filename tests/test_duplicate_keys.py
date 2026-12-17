import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.core import cli


class TestInput(unittest.TestCase):
    def test_duplicate_keys_before_worker(self):
        for key, raw in [
            ("A", r'[{"id":"q","options":{"A":"a","\u0041":"b"}}]'),
            ("id", '[{"id":"first","id":"last"}]'),
        ]:
            with self.subTest(key=key), tempfile.TemporaryDirectory() as tmp:
                src = Path(tmp) / "in.json"
                src.write_text(raw, encoding="utf8")
                err = io.StringIO()
                argv = [
                    "cli",
                    "--mode",
                    "rag",
                    "--input",
                    str(src),
                    "--output",
                    "-",
                    "--kb",
                    "unused",
                    "--manifest",
                    "unused",
                ]
                with (
                    patch.object(sys, "argv", argv),
                    patch("src.core.rag.run_rag", return_value=[]) as rag,
                ):
                    with (
                        contextlib.redirect_stderr(err),
                        self.assertRaises(SystemExit) as caught,
                    ):
                        cli.main()
                    self.assertEqual(caught.exception.code, 2)
                    self.assertIn(f"Duplicate JSON key: {key!r}", err.getvalue())
                    rag.assert_not_called()
