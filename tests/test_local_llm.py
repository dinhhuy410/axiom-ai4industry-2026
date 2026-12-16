"""Unit tests for offline local LLM module (T09)."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from src.inference.local_llm import (
    DEFAULT_MANIFEST_PATH,
    LocalLLMAnswerer,
    load_manifest,
    parse_mcq_choice,
    verify_local_artifact,
)


class _FakeLocalLLM:
    def __init__(self, reply: str | Exception) -> None:
        self.reply = reply
        self.calls: list[list[dict[str, str]]] = []

    def create_chat_completion(self, *, messages, temperature=0.0, max_tokens=8):
        self.calls.append(messages)
        if isinstance(self.reply, Exception):
            raise self.reply
        return {"choices": [{"message": {"content": self.reply}}]}


class TestLocalLLM(unittest.TestCase):
    def test_repo_manifest_is_valid_and_under_7b(self) -> None:
        entry = load_manifest(DEFAULT_MANIFEST_PATH)
        self.assertEqual(entry["id"], "qwen2.5-3b-instruct-q4_k_m")
        self.assertEqual(entry["license"], "qwen-research")
        self.assertTrue(entry["offline_only"])
        self.assertLessEqual(entry["original_parameters"], 7_000_000_000)
        self.assertEqual(
            entry["sha256"],
            "626b4a6678b86442240e33df819e00132d3ba7dddfe1cdc4fbb18e0a9615c62d",
        )

    def test_rejects_model_exceeding_7b_budget(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad_manifest = Path(tmp) / "manifest.json"
            bad_manifest.write_text(
                json.dumps(
                    {
                        "active_model": "too-big",
                        "models": [
                            {
                                "id": "too-big",
                                "local_path": "models/big.gguf",
                                "original_parameters": 7_610_000_000,
                                "offline_only": True,
                                "sha256": "a" * 64,
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaises(RuntimeError):
                load_manifest(bad_manifest)

    def test_verify_local_artifact_and_checksum(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            model_file = tmp_dir / "dummy.gguf"
            payload = b"offline-local-gguf-test"
            model_file.write_bytes(payload)
            good_hash = hashlib.sha256(payload).hexdigest()

            entry = {"local_path": "dummy.gguf", "sha256": good_hash}
            resolved = verify_local_artifact(entry, base_dir=tmp_dir, verify_checksum=True)
            self.assertEqual(resolved, model_file)

            bad_entry = {"local_path": "dummy.gguf", "sha256": "0" * 64}
            with self.assertRaises(RuntimeError):
                verify_local_artifact(bad_entry, base_dir=tmp_dir, verify_checksum=True)

            missing_entry = {"local_path": "missing.gguf", "sha256": good_hash}
            with self.assertRaises(RuntimeError):
                verify_local_artifact(missing_entry, base_dir=tmp_dir, verify_checksum=False)

    def test_answer_follows_v1_contract_and_is_json_serializable(self) -> None:
        fake_llm = _FakeLocalLLM("C")
        answerer = LocalLLMAnswerer(DEFAULT_MANIFEST_PATH, llm_client=fake_llm)

        question = {
            "id": "Q1-RS485",
            "text": "Chiều dài tối đa của một đoạn mạng RS-485 không dùng bộ lặp là bao nhiêu?",
            "options": {"A": "15 m", "B": "200 m", "C": "1200 m", "D": "4000 m"},
        }
        evidence = [
            {
                "id": "book:p92-94",
                "text": "Chuẩn RS-485 có chiều dài tối đa không dùng bộ lặp là 1200 m.",
            }
        ]

        choice, diagnostics = answerer(question, evidence)
        self.assertEqual(choice, "C")
        self.assertEqual(diagnostics["evidence_ids"], ["book:p92-94"])
        self.assertTrue(diagnostics["offline_only"])
        self.assertEqual(diagnostics["model_id"], "qwen2.5-3b-instruct-q4_k_m")
        json.dumps(diagnostics)  # Must be JSON-serializable

    def test_invalid_output_preserves_diagnostics(self) -> None:
        answerer = LocalLLMAnswerer(DEFAULT_MANIFEST_PATH, llm_client=_FakeLocalLLM("Không chắc chắn"))
        choice, diagnostics = answerer(
            {"text": "Test?", "options": {"A": "1", "B": "2", "C": "3", "D": "4"}},
            [{"id": "ev-1", "text": "fact"}],
        )
        self.assertEqual(choice, "INVALID")
        self.assertEqual(diagnostics["raw_output"], "Không chắc chắn")
        self.assertEqual(diagnostics["evidence_ids"], ["ev-1"])

    def test_backend_error_raises_runtime_error(self) -> None:
        answerer = LocalLLMAnswerer(DEFAULT_MANIFEST_PATH, llm_client=_FakeLocalLLM(ValueError("boom")))
        with self.assertRaises(RuntimeError):
            answerer({"stem": "Test?", "options": {"A": "1"}}, [{"chunk_id": "ev-1", "text": "fact"}])

    def test_parse_mcq_choice_variants(self) -> None:
        self.assertEqual(parse_mcq_choice("A"), "A")
        self.assertEqual(parse_mcq_choice("  b.  "), "B")
        self.assertEqual(parse_mcq_choice("Đáp án: D"), "D")
        self.assertEqual(parse_mcq_choice("unknown"), "INVALID")


if __name__ == "__main__":
    unittest.main()