import unittest

from src.core.runner import run_inference


class TestRunnerStub(unittest.TestCase):
    def test_single_question_returns_valid_prediction(self):
        question = {
            "id": "q001",
            "stem": "Thiết bị nào kết nối các máy trong mạng LAN?",
            "options": {
                "A": "Switch",
                "B": "Monitor",
                "C": "Keyboard",
                "D": "Printer",
            },
            "attachments": [],
        }
        evidence = {
            "chunk_id": "mock-doc:ch001",
            "source_id": "mock-doc",
            "source_span": {
                "section": "Network devices",
                "offset": None,
            },
            "text": "Switch kết nối các thiết bị trong mạng LAN.",
            "query_variant": "stem_only",
            "retriever": "mock",
            "rank": 1,
            "raw_score": 0.0,
            "selected_reason": "ranked_top_k",
        }

        def stub_retrieve(question, top_k):
            return [evidence]

        def stub_answer(question, evidence):
            return "A", {}

        predictions = run_inference(
            [question],
            retrieve=stub_retrieve,
            answer=stub_answer,
            top_k=1,
        )

        self.assertEqual(
            predictions,
            [{"id": "q001", "choice": "A", "status": "OK", "diagnostics": {}}],
        )

    def test_batch_preserves_question_order_and_predictions(self):
        questions = [
            {
                "id": "q003",
                "stem": "Thiết bị nào chuyển tiếp khung Ethernet trong mạng LAN?",
                "options": {"A": "Switch", "B": "Máy in", "C": "Màn hình", "D": "Bàn phím"},
                "attachments": [],
            },
            {
                "id": "q001",
                "stem": "Đâu là địa chỉ IPv4 hợp lệ?",
                "options": {"A": "300.1.2.3", "B": "192.168.1.5", "C": "::1", "D": "10.0.0.256"},
                "attachments": [],
            },
            {
                "id": "q004",
                "stem": "Chức năng chính của PLC là gì?",
                "options": {
                    "A": "In bản vẽ",
                    "B": "Phân giải tên miền",
                    "C": "Điều khiển thiết bị theo chương trình",
                    "D": "Cấp phát địa chỉ IP",
                },
                "attachments": [],
            },
            {
                "id": "q002",
                "stem": "Giao thức nào định nghĩa thao tác đọc holding register?",
                "options": {"A": "SMTP", "B": "DNS", "C": "FTP", "D": "Modbus"},
                "attachments": [],
            },
        ]
        evidence = {
            "chunk_id": "mock-doc:ch001",
            "source_id": "mock-doc",
            "source_span": {"section": "Network devices", "offset": None},
            "text": "Switch chuyển tiếp khung Ethernet trong mạng LAN.",
            "query_variant": "stem_only",
            "retriever": "mock",
            "rank": 1,
            "raw_score": 0.0,
            "selected_reason": "ranked_top_k",
        }
        answers = {
            "q003": ("A", {"mock_result": 1}),
            "q001": ("B", {"mock_result": 2}),
            "q004": ("C", {"mock_result": 3}),
            "q002": ("D", {"mock_result": 4}),
        }

        def stub_retrieve(question, top_k):
            return [evidence]

        def stub_answer(question, evidence):
            return answers[question["id"]]

        predictions = run_inference(
            questions,
            retrieve=stub_retrieve,
            answer=stub_answer,
            top_k=1,
        )

        self.assertEqual(
            predictions,
            [
                {"id": "q003", "choice": "A", "status": "OK", "diagnostics": {"mock_result": 1}},
                {"id": "q001", "choice": "B", "status": "OK", "diagnostics": {"mock_result": 2}},
                {"id": "q004", "choice": "C", "status": "OK", "diagnostics": {"mock_result": 3}},
                {"id": "q002", "choice": "D", "status": "OK", "diagnostics": {"mock_result": 4}},
            ],
        )

    def test_predictions_reflect_retrieved_evidence(self):
        questions = [
            {
                "id": "q-lan",
                "stem": "Thiết bị nào chuyển tiếp khung Ethernet trong mạng LAN?",
                "options": {"A": "Switch", "B": "Monitor", "C": "PLC", "D": "Printer"},
                "attachments": [],
            },
            {
                "id": "q-plc",
                "stem": "Thiết bị nào điều khiển dây chuyền công nghiệp theo chương trình?",
                "options": {"A": "Monitor", "B": "Switch", "C": "Printer", "D": "PLC"},
                "attachments": [],
            },
        ]

        def mock_evidence(source_id, chunk_id, rank, text):
            return {
                "source_id": source_id,
                "chunk_id": chunk_id,
                "source_span": {"section": source_id, "offset": None},
                "text": text,
                "query_variant": "stem_only",
                "retriever": "mock",
                "rank": rank,
                "raw_score": 0.0,
                "selected_reason": "ranked_top_k",
            }

        retrieval_results = {
            ("q-lan", 2): [
                mock_evidence("lan", "lan:01", 1, "Mạng LAN sử dụng khung Ethernet."),
                mock_evidence("lan", "lan:02", 2, "Switch"),
            ],
            ("q-plc", 2): [
                mock_evidence("plc", "plc:01", 1, "Dây chuyền công nghiệp cần thiết bị điều khiển."),
                mock_evidence("plc", "plc:02", 2, "PLC"),
            ],
        }

        def stub_retrieve(question, top_k):
            return retrieval_results[(question["id"], top_k)]

        def stub_answer(question, evidence):
            answer_text = evidence[1]["text"]
            choice = next(
                label for label, text in question["options"].items() if text == answer_text
            )
            return choice, {"evidence_ids": [chunk["chunk_id"] for chunk in evidence]}

        predictions = run_inference(
            questions,
            retrieve=stub_retrieve,
            answer=stub_answer,
            top_k=2,
        )

        self.assertEqual(
            predictions,
            [
                {
                    "id": "q-lan",
                    "choice": "A",
                    "status": "OK",
                    "diagnostics": {"evidence_ids": ["lan:01", "lan:02"]},
                },
                {
                    "id": "q-plc",
                    "choice": "D",
                    "status": "OK",
                    "diagnostics": {"evidence_ids": ["plc:01", "plc:02"]},
                },
            ],
        )

    def test_invalid_choice_returns_error_prediction(self):
        question = {
            "id": "q-invalid",
            "stem": "Thiết bị nào chuyển tiếp khung Ethernet?",
            "options": {
                "A": "Switch",
                "B": "Monitor",
                "C": "Keyboard",
                "D": "Printer",
            },
            "attachments": [],
        }
        evidence = {
            "chunk_id": "mock-doc:ch001",
            "source_id": "mock-doc",
            "source_span": {
                "section": "Network devices",
                "offset": None,
            },
            "text": "Switch chuyển tiếp khung Ethernet.",
            "query_variant": "stem_only",
            "retriever": "mock",
            "rank": 1,
            "raw_score": 0.0,
            "selected_reason": "ranked_top_k",
        }

        def stub_retrieve(question, top_k):
            return [evidence]

        def stub_answer(question, evidence):
            return "E", {}

        predictions = run_inference(
            [question],
            retrieve=stub_retrieve,
            answer=stub_answer,
            top_k=1,
        )

        self.assertEqual(
            predictions,
            [
                {
                    "id": "q-invalid",
                    "choice": None,
                    "status": "ERROR",
                    "error_code": "INVALID_CHOICE",
                    "diagnostics": {},
                }
            ],
        )

    def test_batch_continues_after_inference_failure(self):
        questions = [
            {
                "id": "q003",
                "stem": "Thiết bị nào chuyển tiếp khung Ethernet?",
                "options": {"A": "Switch", "B": "Máy in", "C": "Màn hình", "D": "Bàn phím"},
                "attachments": [],
            },
            {
                "id": "q001",
                "stem": "Địa chỉ IPv4 nào hợp lệ?",
                "options": {"A": "::1", "B": "192.168.1.5", "C": "10.0.0.256", "D": "300.1.2.3"},
                "attachments": [],
            },
            {
                "id": "q002",
                "stem": "Thiết bị nào điều khiển dây chuyền công nghiệp theo chương trình?",
                "options": {"A": "Switch", "B": "Màn hình", "C": "PLC", "D": "Máy in"},
                "attachments": [],
            },
        ]
        evidence = {
            "chunk_id": "mock-doc:ch001",
            "source_id": "mock-doc",
            "source_span": {"section": "Network devices", "offset": None},
            "text": "Switch chuyển tiếp khung Ethernet.",
            "query_variant": "stem_only",
            "retriever": "mock",
            "rank": 1,
            "raw_score": 0.0,
            "selected_reason": "ranked_top_k",
        }

        def stub_retrieve(question, top_k):
            return [evidence]

        def stub_answer(question, evidence):
            if question["id"] == "q001":
                raise RuntimeError("Mock inference failure")

            return {
                "q003": ("A", {"mock_result": 1}),
                "q002": ("C", {"mock_result": 3}),
            }[question["id"]]

        predictions = run_inference(
            questions,
            retrieve=stub_retrieve,
            answer=stub_answer,
            top_k=1,
        )

        self.assertEqual(
            predictions,
            [
                {"id": "q003", "choice": "A", "status": "OK", "diagnostics": {"mock_result": 1}},
                {
                    "id": "q001",
                    "choice": None,
                    "status": "ERROR",
                    "error_code": "INFERENCE_ERROR",
                    "diagnostics": {},
                },
                {"id": "q002", "choice": "C", "status": "OK", "diagnostics": {"mock_result": 3}},
            ],
        )

    def test_unsupported_attachment_returns_error_prediction(self):
        question = {
            "id": "q-image",
            "stem": "Dựa vào sơ đồ đính kèm, thiết bị nào kết nối các máy trong mạng LAN?",
            "options": {
                "A": "Switch",
                "B": "Monitor",
                "C": "Keyboard",
                "D": "Printer",
            },
            "attachments": [{"type": "image", "path": "mock-diagram.png"}],
        }

        def stub_retrieve(question, top_k):
            raise AssertionError("Retrieval must not run for unsupported attachments")

        def stub_answer(question, evidence):
            raise AssertionError("Inference must not run for unsupported attachments")

        predictions = run_inference(
            [question],
            retrieve=stub_retrieve,
            answer=stub_answer,
            top_k=1,
        )

        self.assertEqual(
            predictions,
            [
                {
                    "id": "q-image",
                    "choice": None,
                    "status": "ERROR",
                    "error_code": "UNSUPPORTED_ATTACHMENT",
                    "diagnostics": {},
                }
            ],
        )

    def test_missing_option_returns_invalid_question_error(self):
        question = {
            "id": "q-invalid-options",
            "stem": "Thiết bị nào kết nối các máy trong mạng LAN?",
            "options": {
                "A": "Switch",
                "B": "Monitor",
                "C": "Keyboard",
            },
            "attachments": [],
        }

        def stub_retrieve(question, top_k):
            raise AssertionError("Retrieval must not run for invalid question options")

        def stub_answer(question, evidence):
            raise AssertionError("Inference must not run for invalid question options")

        predictions = run_inference(
            [question],
            retrieve=stub_retrieve,
            answer=stub_answer,
            top_k=1,
        )

        self.assertEqual(
            predictions,
            [
                {
                    "id": "q-invalid-options",
                    "choice": None,
                    "status": "ERROR",
                    "error_code": "INVALID_QUESTION",
                    "diagnostics": {},
                }
            ],
        )

    def test_empty_evidence_returns_no_evidence_error(self):
        question = {
            "id": "q-no-evidence",
            "stem": "Thiết bị nào điều khiển dây chuyền công nghiệp theo chương trình?",
            "options": {
                "A": "Switch",
                "B": "Monitor",
                "C": "PLC",
                "D": "Printer",
            },
            "attachments": [],
        }

        def stub_retrieve(question, top_k):
            return []

        def stub_answer(question, evidence):
            raise AssertionError("Inference must not run when evidence is empty")

        predictions = run_inference(
            [question],
            retrieve=stub_retrieve,
            answer=stub_answer,
            top_k=1,
        )

        self.assertEqual(
            predictions,
            [
                {
                    "id": "q-no-evidence",
                    "choice": None,
                    "status": "ERROR",
                    "error_code": "NO_EVIDENCE",
                    "diagnostics": {},
                }
            ],
        )
