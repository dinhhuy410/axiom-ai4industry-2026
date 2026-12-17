import unittest

from fastapi.testclient import TestClient

from web import create_app

BODY = "Câu hỏi (đúng hay sai?): Kiểm tra."
HEAD = {"X-Axiom": "1"}


class Engine:
    def __init__(self, sources, guess=False):
        self.sources, self.guess = sources, guess
        self.budgets = []

    def run(self, q, seconds):
        self.budgets.append(seconds)
        return {
            "id": q["id"],
            "status": "OK",
            "choices": ["A"],
            "diagnostics": {
                "thinking": {"guess": self.guess},
                "evidence_ids": self.sources,
            },
        }


class Hotfix(unittest.TestCase):
    def test_guess_never_published(self):
        for ids in ([], ["s1"]):
            with self.subTest(ids=ids), TestClient(create_app(Engine(ids, True))) as c:
                result = c.post("/answer", content=BODY, headers=HEAD).json()
                self.assertEqual(result["status"], "ERROR")
                self.assertEqual(result["answer"], "")
                self.assertEqual(result["sources"], [])

    def test_grounded_service_rejects_invalid_and_empty(self):
        import time
        from unittest.mock import MagicMock, patch

        from btc import parse
        from src.core.deadline import Budget
        from src.core.rag import build_service

        model = MagicMock()
        model.metadata = {
            "general.architecture": "qwen3",
            "tokenizer.chat_template": "enable_thinking",
        }
        model.create_chat_completion.return_value = {
            "choices": [{"message": {"content": "INVALID"}}]
        }
        formatter = MagicMock()
        formatter.return_value.return_value.prompt = "test"
        with (
            patch.dict(
                "sys.modules",
                {
                    "llama_cpp": MagicMock(),
                    "llama_cpp.llama_chat_format": MagicMock(
                        Jinja2ChatFormatter=formatter
                    ),
                },
            ),
            patch("sys.addaudithook"),
            patch("src.data.kb_candidate.package.Candidate"),
            patch("src.retrieval.evidence.BM25EvidenceRetriever"),
            patch("src.retrieval.context.build_evidence_context") as ctx,
            patch("src.inference.cuda_guard.load_cuda", return_value=model),
        ):
            svc = build_service("kb", "model.json")
            for rows in ([], [{"chunk_id": "a", "text": "grounded text"}]):
                ctx.return_value = {"selected_evidence": rows}
                with self.subTest(empty=not rows):
                    result = svc(
                        dict(parse(BODY, "case"), think=False),
                        Budget(time.monotonic() + 20),
                    )
                    self.assertEqual(result["status"], "ERROR")
                    self.assertEqual(result["choices"], [])
                    if not rows:
                        model.create_chat_completion.assert_not_called()

            model.create_chat_completion.reset_mock()
            model.create_chat_completion.return_value = {
                "choices": [{"message": {"content": "A"}}]
            }
            model.create_completion.side_effect = [
                {
                    "choices": [{"text": "...", "finish_reason": "stop"}],
                    "usage": {"completion_tokens": 1},
                },
                {"choices": [{"text": "INSUFFICIENT_EVIDENCE"}]},
            ]
            result = svc(
                dict(parse(BODY, "abstain"), think=True), Budget(time.monotonic() + 20)
            )
            self.assertEqual(result["status"], "ERROR")
            self.assertEqual(result["choices"], [])
            model.create_chat_completion.assert_not_called()

    def test_cuda_load_requires_real_device_and_layers(self):
        import os
        import sys
        from unittest.mock import MagicMock, patch

        from src.inference.cuda_guard import load_cuda

        for supported, devices, layers in [
            (False, 1, 30),
            (True, 0, 30),
            (True, 1, 0),
            (True, 1, 30),
        ]:
            with self.subTest(supported=supported, devices=devices, layers=layers):
                loader = MagicMock(n_gpu_layers=-1)

                def load(layers=layers):
                    os.write(
                        2,
                        f"CUDA0 model buffer size = 123.0 MiB\noffloaded {layers}/30 layers to GPU\n".encode(),
                    )
                    return MagicMock()

                loader.load.side_effect = load
                with (
                    patch.dict(
                        sys.modules,
                        {
                            "llama_cpp": MagicMock(
                                llama_supports_gpu_offload=lambda supported=supported: (
                                    supported
                                )
                            )
                        },
                    ),
                    patch("src.inference.cuda_guard.cuda_count", return_value=devices),
                ):
                    if supported and devices and layers:
                        self.assertIsNotNone(load_cuda(loader))
                    else:
                        with self.assertRaises(RuntimeError):
                            load_cuda(loader)

    def test_client_can_only_reduce_budget(self):
        worker = Engine(["s1"])
        with TestClient(create_app(worker)) as c:
            for ms in ("4000", "999999", "0", "-1", "nan"):
                res = c.post(
                    "/answer?think=1",
                    content=BODY,
                    headers={**HEAD, "X-Axiom-Remaining-Ms": ms},
                ).json()
                if ms in ("4000", "999999"):
                    self.assertEqual(res["status"], "OK")
                    self.assertLess(worker.budgets[-1], min(int(ms) / 1000, 60))
                else:
                    self.assertEqual(res["status"], "ERROR")
            self.assertEqual(len(worker.budgets), 2)

    def test_manifest_must_match_config(self):
        import hashlib
        import json

        from registry_check import verified_digest

        config = "sha256:" + "9" * 64
        raw = json.dumps(
            {
                "schemaVersion": 2,
                "config": {"digest": config},
                "layers": [{"digest": config}],
            }
        ).encode()
        digest = "sha256:" + hashlib.sha256(raw).hexdigest()
        self.assertEqual(verified_digest(raw, config, digest), digest)
        for blob, expected in [(raw, "sha256:" + "0" * 64), (raw + b" ", config)]:
            with self.assertRaises(ValueError):
                verified_digest(blob, expected, digest)

    def test_build_identity_ties_runtime_to_single_manifest(self):
        from registry_check import build_identity

        config = "sha256:" + "1" * 64
        manifest = "sha256:" + "2" * 64
        metadata = {
            "containerimage.config.digest": config,
            "containerimage.digest": manifest,
            "containerimage.descriptor": {
                "digest": manifest,
                "mediaType": "application/vnd.oci.image.manifest.v1+json",
            },
        }
        for digest in (config, manifest):
            self.assertEqual(build_identity(metadata, digest), config)
        with self.assertRaises(ValueError):
            build_identity(metadata, "sha256:" + "3" * 64)
        metadata["containerimage.descriptor"]["mediaType"] = (
            "application/vnd.oci.image.index.v1+json"
        )
        with self.assertRaises(ValueError):
            build_identity(metadata, manifest)
