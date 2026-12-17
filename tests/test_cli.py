import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


class TestMockCLI(unittest.TestCase):
    def test_mock_cli_preserves_unicode_ids_order_and_choices(self):
        repo_root = Path(__file__).resolve().parents[1]
        fixture_path = repo_root / "tests" / "fixtures" / "mock_questions.json"

        with TemporaryDirectory() as directory:
            output_path = Path(directory) / "predictions.json"
            result = subprocess.run(
                [
                    sys.executable, "-m", "src.core.cli",
                    "--mode", "mock",
                    "--input", str(fixture_path),
                    "--output", str(output_path),
                ],
                cwd=repo_root,
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(output_path.is_file())
            predictions = json.loads(output_path.read_text(encoding="utf-8"))

        self.assertIsInstance(predictions, list)
        self.assertEqual(len(predictions), 4)
        self.assertEqual(
            [(p["id"], p["choice"], p["status"]) for p in predictions],
            [
                ("q003", "A", "OK"),
                ("q001", "B", "OK"),
                ("q-điện-004", "C", "OK"),
                ("q002", "D", "OK"),
            ],
        )
        for prediction in predictions:
            self.assertIsInstance(prediction["diagnostics"], dict)
            self.assertNotIn("error_code", prediction)

    def test_mock_cli_is_independent_of_ids_and_option_positions(self):
        repo_root = Path(__file__).resolve().parents[1]
        questions = [
            {
                "id": "đổi-PLC",
                "stem": "Thiết bị nào điều khiển dây chuyền công nghiệp?",
                "options": {"A": "PLC", "B": "Monitor", "C": "Switch", "D": "Printer"},
                "attachments": [],
            },
            {
                "id": "đổi-Ethernet",
                "stem": "Thiết bị nào chuyển tiếp khung Ethernet?",
                "options": {"A": "Printer", "B": "Monitor", "C": "Switch", "D": "Keyboard"},
                "attachments": [],
            },
            {
                "id": "đổi-Modbus",
                "stem": "Giao thức truyền thông công nghiệp?",
                "options": {"A": "SMTP", "B": "Modbus", "C": "POP3", "D": "IMAP"},
                "attachments": [],
            },
            {
                "id": "đổi-IPv4",
                "stem": "Địa chỉ IPv4 nào hợp lệ?",
                "options": {"A": "::1", "B": "300.1.2.3", "C": "10.0.0.256", "D": "192.168.1.5"},
                "attachments": [],
            },
        ]

        with TemporaryDirectory() as directory:
            input_path = Path(directory) / "questions.json"
            output_path = Path(directory) / "predictions.json"
            input_path.write_text(json.dumps(questions, ensure_ascii=False), encoding="utf-8")
            result = subprocess.run(
                [
                    sys.executable, "-m", "src.core.cli",
                    "--mode", "mock",
                    "--input", str(input_path),
                    "--output", str(output_path),
                ],
                cwd=repo_root,
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(output_path.is_file())
            predictions = json.loads(output_path.read_text(encoding="utf-8"))

        self.assertIsInstance(predictions, list)
        self.assertEqual(
            [(p["id"], p["choice"], p["status"]) for p in predictions],
            [
                ("đổi-PLC", "A", "OK"),
                ("đổi-Ethernet", "C", "OK"),
                ("đổi-Modbus", "B", "OK"),
                ("đổi-IPv4", "D", "OK"),
            ],
        )
        for prediction in predictions:
            self.assertIsInstance(prediction["diagnostics"], dict)
            self.assertNotIn("error_code", prediction)

    def test_mock_cli_returns_exit_two_for_unreadable_or_invalid_json_input(self):
        repo_root = Path(__file__).resolve().parents[1]
        cases = [
            ("malformed_json", b"["),
            ("missing_file", None),
            ("invalid_utf8", b"\xff"),
        ]
        for case, payload in cases:
            with self.subTest(case=case), TemporaryDirectory() as directory:
                input_path = Path(directory) / "questions.json"
                output_path = Path(directory) / "predictions.json"
                if payload is not None:
                    input_path.write_bytes(payload)

                result = subprocess.run(
                    [
                        sys.executable, "-m", "src.core.cli",
                        "--mode", "mock",
                        "--input", str(input_path),
                        "--output", str(output_path),
                    ],
                    cwd=repo_root,
                    capture_output=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=30,
                    check=False,
                )
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertTrue(result.stderr.strip())
                self.assertNotIn("Traceback (most recent call last)", result.stderr)
                self.assertFalse(output_path.exists())

    def test_mock_cli_returns_exit_one_and_preserves_partial_batch_predictions(self):
        repo_root = Path(__file__).resolve().parents[1]
        questions = [
            {
                "id": "q-before",
                "stem": "Thiết bị nào chuyển tiếp khung Ethernet?",
                "options": {"A": "Switch", "B": "Monitor", "C": "Keyboard", "D": "Printer"},
                "attachments": [],
            },
            {
                "id": "q-no-evidence",
                "stem": "Thiết bị nào dùng để đo độ ẩm không khí?",
                "options": {"A": "Nhiệt kế", "B": "Ẩm kế", "C": "Áp kế", "D": "Vôn kế"},
                "attachments": [],
            },
            {
                "id": "q-after",
                "stem": "Thiết bị nào điều khiển dây chuyền công nghiệp?",
                "options": {"A": "Switch", "B": "Monitor", "C": "PLC", "D": "Printer"},
                "attachments": [],
            },
        ]

        with TemporaryDirectory() as directory:
            input_path = Path(directory) / "questions.json"
            output_path = Path(directory) / "predictions.json"
            input_path.write_text(json.dumps(questions, ensure_ascii=False), encoding="utf-8")
            result = subprocess.run(
                [
                    sys.executable, "-m", "src.core.cli",
                    "--mode", "mock",
                    "--input", str(input_path),
                    "--output", str(output_path),
                ],
                cwd=repo_root,
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
                check=False,
            )
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertTrue(output_path.is_file())
            self.assertNotIn("Traceback (most recent call last)", result.stderr)
            predictions = json.loads(output_path.read_text(encoding="utf-8"))

        self.assertIsInstance(predictions, list)
        self.assertEqual(
            [(p["id"], p["choice"], p["status"]) for p in predictions],
            [
                ("q-before", "A", "OK"),
                ("q-no-evidence", None, "ERROR"),
                ("q-after", "C", "OK"),
            ],
        )
        self.assertEqual(
            predictions[1],
            {
                "id": "q-no-evidence",
                "choice": None,
                "status": "ERROR",
                "error_code": "NO_EVIDENCE",
                "diagnostics": {},
            },
        )
        for prediction in (predictions[0], predictions[2]):
            self.assertIsInstance(prediction["diagnostics"], dict)
            self.assertNotIn("error_code", prediction)

    def test_mock_cli_rejects_structurally_invalid_questions(self):
        repo_root = Path(__file__).resolve().parents[1]
        valid_question = {
            "id": "q-schema",
            "stem": "Thiết bị nào chuyển tiếp khung Ethernet?",
            "options": {"A": "Switch", "B": "Monitor", "C": "Keyboard", "D": "Printer"},
            "attachments": [],
        }
        cases = [
            ("null_question", None),
            ("missing_id", {k: v for k, v in valid_question.items() if k != "id"}),
            ("missing_attachments", {k: v for k, v in valid_question.items() if k != "attachments"}),
            ("null_stem", dict(valid_question, stem=None)),
            ("null_attachments", dict(valid_question, attachments=None)),
            ("null_option_value", dict(valid_question, options=dict(valid_question["options"], A=None))),
        ]
        for case, invalid_question in cases:
            with self.subTest(case=case), TemporaryDirectory() as directory:
                input_path = Path(directory) / "questions.json"
                output_path = Path(directory) / "predictions.json"
                questions = [dict(valid_question, id="q-valid-before"), invalid_question]
                input_path.write_text(json.dumps(questions, ensure_ascii=False), encoding="utf-8")
                result = subprocess.run(
                    [
                        sys.executable, "-m", "src.core.cli",
                        "--mode", "mock",
                        "--input", str(input_path),
                        "--output", str(output_path),
                    ],
                    cwd=repo_root,
                    capture_output=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=30,
                    check=False,
                )
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertTrue(result.stderr.strip())
                self.assertNotIn("Traceback (most recent call last)", result.stderr)
                self.assertFalse(output_path.exists())
