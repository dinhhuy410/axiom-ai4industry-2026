import unittest

from src.core import runner


class TestRunnerV2(unittest.TestCase):

    def test_multiple_choice_returns_valid_prediction(self):
        # Arrange
        question = {
            "id": "q-multi-001",
            "question_type": "multiple_choice",
            "stem": (
                "Những chuẩn nào sử dụng "
                "truyền tín hiệu vi sai?"
            ),
            "options": {
                "A": "RS-422",
                "B": "RS-232",
                "C": "RS-485",
                "D": "RS-232C",
            },
            "attachments": [],
        }

        evidence = {
            "chunk_id": "mock-doc:ch001",
            "source_id": "mock-doc",
            "source_span": {
                "section": "Serial communication",
                "offset": None,
            },
            "text": (
                "RS-422 và RS-485 sử dụng "
                "truyền tín hiệu vi sai."
            ),
            "query_variant": "stem_only",
            "retriever": "mock",
            "rank": 1,
            "raw_score": 0.0,
            "selected_reason": "ranked_top_k",
        }

        def stub_retrieve(question, top_k):
            return [evidence]

        def stub_answer(question, evidence):
            return ["A", "C"], {}

        # Act
        predictions = runner.run_inference_v2(
            [question],
            retrieve=stub_retrieve,
            answer=stub_answer,
            top_k=1,
        )

        # Assert
        self.assertEqual(
            predictions,
            [
                {
                    "id": "q-multi-001",
                    "choices": ["A", "C"],
                    "status": "OK",
                    "diagnostics": {},
                }
            ],
        )

    def test_single_choice_rejects_multiple_choices(self):
        # Arrange
        question = {
            "id": "q-single-001",
            "question_type": "single_choice",
            "stem": "Chuẩn nào sử dụng tín hiệu vi sai?",
            "options": {
                "A": "RS-485",
                "B": "RS-232",
                "C": "RS-232C",
                "D": "RS-423",
            },
            "attachments": [],
        }

        evidence = {
            "chunk_id": "mock-doc:ch002",
            "source_id": "mock-doc",
            "source_span": {
                "section": "Serial communication",
                "offset": None,
            },
            "text": "RS-485 sử dụng tín hiệu vi sai.",
            "query_variant": "stem_only",
            "retriever": "mock",
            "rank": 1,
            "raw_score": 0.0,
            "selected_reason": "ranked_top_k",
        }

        def stub_retrieve(question, top_k):
            return [evidence]

        def stub_answer(question, evidence):
            return ["A", "C"], {}

        # Act
        predictions = runner.run_inference_v2(
            [question],
            retrieve=stub_retrieve,
            answer=stub_answer,
            top_k=1,
        )

        # Assert
        self.assertEqual(
            predictions,
            [
                {
                    "id": "q-single-001",
                    "choices": [],
                    "status": "ERROR",
                    "error_code": "INVALID_CHOICE",
                    "diagnostics": {},
                }
            ],
        )

    def test_single_choice_returns_valid_prediction(self):
        # Arrange
        question = {
            "id": "q-single-002",
            "question_type": "single_choice",
            "stem": "Chuẩn nào sử dụng tín hiệu vi sai?",
            "options": {
                "A": "RS-232",
                "B": "RS-485",
                "C": "RS-232C",
                "D": "RS-423",
            },
            "attachments": [],
        }

        evidence = {
            "chunk_id": "mock-doc:ch003",
            "source_id": "mock-doc",
            "source_span": {
                "section": "Serial communication",
                "offset": None,
            },
            "text": "RS-485 sử dụng tín hiệu vi sai.",
            "query_variant": "stem_only",
            "retriever": "mock",
            "rank": 1,
            "raw_score": 0.0,
            "selected_reason": "ranked_top_k",
        }

        def stub_retrieve(question, top_k):
            return [evidence]

        def stub_answer(question, evidence):
            return ["B"], {}

        # Act
        predictions = runner.run_inference_v2(
            [question],
            retrieve=stub_retrieve,
            answer=stub_answer,
            top_k=1,
        )

        # Assert
        self.assertEqual(
            predictions,
            [
                {
                    "id": "q-single-002",
                    "choices": ["B"],
                    "status": "OK",
                    "diagnostics": {},
                }
            ],
        )

    def test_rejects_choices_not_in_options(self):
        # Arrange
        question = {
            "id": "q-multi-002",
            "question_type": "multiple_choice",
            "stem": "Những chuẩn nào sử dụng tín hiệu vi sai?",
            "options": {
                "A": "RS-422",
                "B": "RS-232",
                "C": "RS-485",
                "D": "RS-232C",
            },
            "attachments": [],
        }

        evidence = {
            "chunk_id": "mock-doc:ch004",
            "source_id": "mock-doc",
            "source_span": {
                "section": "Serial communication",
                "offset": None,
            },
            "text": (
                "RS-422 và RS-485 sử dụng "
                "truyền tín hiệu vi sai."
            ),
            "query_variant": "stem_only",
            "retriever": "mock",
            "rank": 1,
            "raw_score": 0.0,
            "selected_reason": "ranked_top_k",
        }

        def stub_retrieve(question, top_k):
            return [evidence]

        def stub_answer(question, evidence):
            return ["A", "X"], {}

        # Act
        predictions = runner.run_inference_v2(
            [question],
            retrieve=stub_retrieve,
            answer=stub_answer,
            top_k=1,
        )

        # Assert
        self.assertEqual(
            predictions,
            [
                {
                    "id": "q-multi-002",
                    "choices": [],
                    "status": "ERROR",
                    "error_code": "INVALID_CHOICE",
                    "diagnostics": {},
                }
            ],
        )

    def test_rejects_duplicate_choices(self):
        # Arrange
        question = {
            "id": "q-multi-003",
            "question_type": "multiple_choice",
            "stem": "Những chuẩn nào sử dụng tín hiệu vi sai?",
            "options": {
                "A": "RS-422",
                "B": "RS-232",
                "C": "RS-485",
                "D": "RS-232C",
            },
            "attachments": [],
        }

        evidence = {
            "chunk_id": "mock-doc:ch005",
            "source_id": "mock-doc",
            "source_span": {
                "section": "Serial communication",
                "offset": None,
            },
            "text": (
                "RS-422 và RS-485 sử dụng "
                "truyền tín hiệu vi sai."
            ),
            "query_variant": "stem_only",
            "retriever": "mock",
            "rank": 1,
            "raw_score": 0.0,
            "selected_reason": "ranked_top_k",
        }

        def stub_retrieve(question, top_k):
            return [evidence]

        def stub_answer(question, evidence):
            return ["A", "A"], {}

        # Act
        predictions = runner.run_inference_v2(
            [question],
            retrieve=stub_retrieve,
            answer=stub_answer,
            top_k=1,
        )

        # Assert
        self.assertEqual(
            predictions,
            [
                {
                    "id": "q-multi-003",
                    "choices": [],
                    "status": "ERROR",
                    "error_code": "INVALID_CHOICE",
                    "diagnostics": {},
                }
            ],
        )

    def test_true_false_rejects_multiple_choices(self):
        # Arrange
        question = {
            "id": "q-tf-001",
            "question_type": "true_false",
            "stem": "RS-485 sử dụng truyền tín hiệu vi sai.",
            "options": {
                "TRUE": "Đúng",
                "FALSE": "Sai",
            },
            "attachments": [],
        }

        evidence = {
            "chunk_id": "mock-doc:ch006",
            "source_id": "mock-doc",
            "source_span": {
                "section": "Serial communication",
                "offset": None,
            },
            "text": "RS-485 sử dụng truyền tín hiệu vi sai.",
            "query_variant": "stem_only",
            "retriever": "mock",
            "rank": 1,
            "raw_score": 0.0,
            "selected_reason": "ranked_top_k",
        }

        def stub_retrieve(question, top_k):
            return [evidence]

        def stub_answer(question, evidence):
            return ["TRUE", "FALSE"], {}

        # Act
        predictions = runner.run_inference_v2(
            [question],
            retrieve=stub_retrieve,
            answer=stub_answer,
            top_k=1,
        )

        # Assert
        self.assertEqual(
            predictions,
            [
                {
                    "id": "q-tf-001",
                    "choices": [],
                    "status": "ERROR",
                    "error_code": "INVALID_CHOICE",
                    "diagnostics": {},
                }
            ],
        )

    def test_rejects_empty_choices(self):
        # Arrange
        question = {
            "id": "q-multi-004",
            "question_type": "multiple_choice",
            "stem": "Những chuẩn nào sử dụng tín hiệu vi sai?",
            "options": {
                "A": "RS-422",
                "B": "RS-232",
                "C": "RS-485",
                "D": "RS-232C",
            },
            "attachments": [],
        }

        evidence = {
            "chunk_id": "mock-doc:ch007",
            "source_id": "mock-doc",
            "source_span": {
                "section": "Serial communication",
                "offset": None,
            },
            "text": (
                "RS-422 và RS-485 sử dụng "
                "truyền tín hiệu vi sai."
            ),
            "query_variant": "stem_only",
            "retriever": "mock",
            "rank": 1,
            "raw_score": 0.0,
            "selected_reason": "ranked_top_k",
        }

        def stub_retrieve(question, top_k):
            return [evidence]

        def stub_answer(question, evidence):
            return [], {}

        # Act
        predictions = runner.run_inference_v2(
            [question],
            retrieve=stub_retrieve,
            answer=stub_answer,
            top_k=1,
        )

        # Assert
        self.assertEqual(
            predictions,
            [
                {
                    "id": "q-multi-004",
                    "choices": [],
                    "status": "ERROR",
                    "error_code": "INVALID_CHOICE",
                    "diagnostics": {},
                }
            ],
        )

    def test_rejects_unsupported_question_type(self):
        # Arrange
        question = {
            "id": "q-invalid-type-001",
            "question_type": "unknown_type",
            "stem": "Chuẩn nào sử dụng tín hiệu vi sai?",
            "options": {
                "A": "RS-485",
                "B": "RS-232",
                "C": "RS-232C",
                "D": "RS-423",
            },
            "attachments": [],
        }

        evidence = {
            "chunk_id": "mock-doc:ch008",
            "source_id": "mock-doc",
            "source_span": {
                "section": "Serial communication",
                "offset": None,
            },
            "text": "RS-485 sử dụng tín hiệu vi sai.",
            "query_variant": "stem_only",
            "retriever": "mock",
            "rank": 1,
            "raw_score": 0.0,
            "selected_reason": "ranked_top_k",
        }

        def stub_retrieve(question, top_k):
            return [evidence]

        def stub_answer(question, evidence):
            return ["A"], {}

        # Act
        predictions = runner.run_inference_v2(
            [question],
            retrieve=stub_retrieve,
            answer=stub_answer,
            top_k=1,
        )

        # Assert
        self.assertEqual(
            predictions,
            [
                {
                    "id": "q-invalid-type-001",
                    "choices": [],
                    "status": "ERROR",
                    "error_code": "INVALID_QUESTION",
                    "diagnostics": {},
                }
            ],
        )

    def test_v1_and_v2_single_choice_are_equivalent(self):
        # Arrange
        question_v1 = {
            "id": "q-compat-001",
            "stem": "Chuẩn nào sử dụng tín hiệu vi sai?",
            "options": {
                "A": "RS-232",
                "B": "RS-485",
                "C": "RS-232C",
                "D": "RS-423",
            },
            "attachments": [],
        }

        question_v2 = {
            **question_v1,
            "question_type": "single_choice",
        }

        evidence = {
            "chunk_id": "mock-doc:ch009",
            "source_id": "mock-doc",
            "source_span": {
                "section": "Serial communication",
                "offset": None,
            },
            "text": "RS-485 sử dụng tín hiệu vi sai.",
            "query_variant": "stem_only",
            "retriever": "mock",
            "rank": 1,
            "raw_score": 0.0,
            "selected_reason": "ranked_top_k",
        }

        def stub_retrieve(question, top_k):
            return [evidence]

        def stub_answer_v1(question, evidence):
            return "B", {}

        def stub_answer_v2(question, evidence):
            choice, diagnostics = stub_answer_v1(question, evidence)
            return [choice], diagnostics

        # Act
        prediction_v1 = runner.run_inference(
            [question_v1],
            retrieve=stub_retrieve,
            answer=stub_answer_v1,
            top_k=1,
        )[0]

        prediction_v2 = runner.run_inference_v2(
            [question_v2],
            retrieve=stub_retrieve,
            answer=stub_answer_v2,
            top_k=1,
        )[0]

        # Assert
        self.assertEqual(prediction_v1["status"], "OK")
        self.assertEqual(prediction_v2["status"], "OK")

        self.assertEqual(prediction_v1["choice"], "B")
        self.assertEqual(
            prediction_v2["choices"],
            [prediction_v1["choice"]],
        )

        self.assertEqual(
            prediction_v1["id"],
            prediction_v2["id"],
        )

        self.assertEqual(
            prediction_v1["diagnostics"],
            prediction_v2["diagnostics"],
        )

        self.assertNotIn("choices", prediction_v1)
        self.assertNotIn("choice", prediction_v2)

    def test_batch_continues_after_inference_failure(self):
        # Arrange
        base_question = {
            "question_type": "single_choice",
            "stem": "Chuẩn nào sử dụng tín hiệu vi sai?",
            "options": {
                "A": "RS-232",
                "B": "RS-485",
                "C": "RS-232C",
                "D": "RS-423",
            },
            "attachments": [],
        }

        questions = [
            {**base_question, "id": "q-batch-001"},
            {**base_question, "id": "q-batch-002"},
            {**base_question, "id": "q-batch-003"},
        ]

        evidence = {
            "chunk_id": "mock-doc:ch010",
            "source_id": "mock-doc",
            "source_span": {
                "section": "Serial communication",
                "offset": None,
            },
            "text": "RS-485 sử dụng tín hiệu vi sai.",
            "query_variant": "stem_only",
            "retriever": "mock",
            "rank": 1,
            "raw_score": 0.0,
            "selected_reason": "ranked_top_k",
        }

        def stub_retrieve(question, top_k):
            return [evidence]

        def stub_answer(question, evidence):
            if question["id"] == "q-batch-002":
                raise RuntimeError("Simulated inference failure")

            return ["B"], {}

        # Act
        predictions = runner.run_inference_v2(
            questions,
            retrieve=stub_retrieve,
            answer=stub_answer,
            top_k=1,
        )

        # Assert
        self.assertEqual(
            predictions,
            [
                {
                    "id": "q-batch-001",
                    "choices": ["B"],
                    "status": "OK",
                    "diagnostics": {},
                },
                {
                    "id": "q-batch-002",
                    "choices": [],
                    "status": "ERROR",
                    "error_code": "INFERENCE_ERROR",
                    "diagnostics": {},
                },
                {
                    "id": "q-batch-003",
                    "choices": ["B"],
                    "status": "OK",
                    "diagnostics": {},
                },
            ],
        )

    def test_rejects_choices_as_string(self):
        # Arrange
        question = {
            "id": "q-invalid-choices-001",
            "question_type": "single_choice",
            "stem": "Chuẩn nào sử dụng tín hiệu vi sai?",
            "options": {
                "A": "RS-485",
                "B": "RS-232",
                "C": "RS-232C",
                "D": "RS-423",
            },
            "attachments": [],
        }

        evidence = {
            "chunk_id": "mock-doc:ch011",
            "source_id": "mock-doc",
            "source_span": {
                "section": "Serial communication",
                "offset": None,
            },
            "text": "RS-485 sử dụng tín hiệu vi sai.",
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

        # Act
        predictions = runner.run_inference_v2(
            [question],
            retrieve=stub_retrieve,
            answer=stub_answer,
            top_k=1,
        )

        # Assert
        self.assertEqual(
            predictions,
            [
                {
                    "id": "q-invalid-choices-001",
                    "choices": [],
                    "status": "ERROR",
                    "error_code": "INVALID_CHOICE",
                    "diagnostics": {},
                }
            ],
        )


    def test_rejects_nested_choices(self):
        # Arrange
        question = {
            "id": "q-invalid-choices-002",
            "question_type": "single_choice",
            "stem": "Chuẩn nào sử dụng tín hiệu vi sai?",
            "options": {
                "A": "RS-485",
                "B": "RS-232",
                "C": "RS-232C",
                "D": "RS-423",
            },
            "attachments": [],
        }

        evidence = {
            "chunk_id": "mock-doc:ch012",
            "source_id": "mock-doc",
            "source_span": {
                "section": "Serial communication",
                "offset": None,
            },
            "text": "RS-485 sử dụng tín hiệu vi sai.",
            "query_variant": "stem_only",
            "retriever": "mock",
            "rank": 1,
            "raw_score": 0.0,
            "selected_reason": "ranked_top_k",
        }

        def stub_retrieve(question, top_k):
            return [evidence]

        def stub_answer(question, evidence):
            return [["A"]], {}

        # Act
        predictions = runner.run_inference_v2(
            [question],
            retrieve=stub_retrieve,
            answer=stub_answer,
            top_k=1,
        )

        # Assert
        self.assertEqual(
            predictions,
            [
                {
                    "id": "q-invalid-choices-002",
                    "choices": [],
                    "status": "ERROR",
                    "error_code": "INVALID_CHOICE",
                    "diagnostics": {},
                }
            ],
        )

    def test_rejects_question_without_options(self):
        # Arrange
        question = {
            "id": "q-invalid-question-001",
            "question_type": "single_choice",
            "stem": "Chuẩn nào sử dụng tín hiệu vi sai?",
            "attachments": [],
        }
        evidence = {
            "chunk_id": "mock-doc:ch013",
            "source_id": "mock-doc",
            "source_span": {
                "section": "Serial communication",
                "offset": None,
            },
            "text": "RS-485 sử dụng tín hiệu vi sai.",
            "query_variant": "stem_only",
            "retriever": "mock",
            "rank": 1,
            "raw_score": 0.0,
            "selected_reason": "ranked_top_k",
        }
        calls = []

        def stub_retrieve(question, top_k):
            calls.append("retrieve")
            return [evidence]

        def stub_answer(question, evidence):
            calls.append("answer")
            return ["A"], {}

        # Act
        predictions = runner.run_inference_v2(
            [question],
            retrieve=stub_retrieve,
            answer=stub_answer,
            top_k=1,
        )

        # Assert
        self.assertEqual(
            predictions,
            [
                {
                    "id": "q-invalid-question-001",
                    "choices": [],
                    "status": "ERROR",
                    "error_code": "INVALID_QUESTION",
                    "diagnostics": {},
                }
            ],
        )
        self.assertEqual(calls, [])

    def test_rejects_question_with_invalid_options_type(self):
        # Arrange
        question = {
            "id": "q-invalid-question-002",
            "question_type": "single_choice",
            "stem": "Chuẩn nào sử dụng tín hiệu vi sai?",
            "options": None,
            "attachments": [],
        }
        evidence = {
            "chunk_id": "mock-doc:ch014",
            "source_id": "mock-doc",
            "source_span": {
                "section": "Serial communication",
                "offset": None,
            },
            "text": "RS-485 sử dụng tín hiệu vi sai.",
            "query_variant": "stem_only",
            "retriever": "mock",
            "rank": 1,
            "raw_score": 0.0,
            "selected_reason": "ranked_top_k",
        }
        calls = []

        def stub_retrieve(question, top_k):
            calls.append("retrieve")
            return [evidence]

        def stub_answer(question, evidence):
            calls.append("answer")
            return ["A"], {}

        # Act
        predictions = runner.run_inference_v2(
            [question],
            retrieve=stub_retrieve,
            answer=stub_answer,
            top_k=1,
        )

        # Assert
        self.assertEqual(
            predictions,
            [
                {
                    "id": "q-invalid-question-002",
                    "choices": [],
                    "status": "ERROR",
                    "error_code": "INVALID_QUESTION",
                    "diagnostics": {},
                }
            ],
        )
        self.assertEqual(calls, [])

    def test_rejects_invalid_options_content(self):
        invalid_options = [
            {},
            {"A": "RS-485", 2: "RS-232"},
            {"A": None},
            {"A": ["RS-485"]},
        ]
        evidence = {
            "chunk_id": "mock-doc:ch015",
            "source_id": "mock-doc",
            "source_span": {"section": "Serial communication", "offset": None},
            "text": "RS-485 sử dụng tín hiệu vi sai.",
            "query_variant": "stem_only",
            "retriever": "mock",
            "rank": 1,
            "raw_score": 0.0,
            "selected_reason": "ranked_top_k",
        }

        for options in invalid_options:
            with self.subTest(options=options):
                question = {
                    "id": "q-invalid-question-003",
                    "question_type": "single_choice",
                    "stem": "Chuẩn nào sử dụng tín hiệu vi sai?",
                    "options": options,
                    "attachments": [],
                }
                calls = []

                def stub_retrieve(question, top_k):
                    calls.append("retrieve")
                    return [evidence]

                def stub_answer(question, evidence):
                    calls.append("answer")
                    return ["A"], {}

                predictions = runner.run_inference_v2(
                    [question],
                    retrieve=stub_retrieve,
                    answer=stub_answer,
                    top_k=1,
                )

                self.assertEqual(
                    predictions,
                    [
                        {
                            "id": "q-invalid-question-003",
                            "choices": [],
                            "status": "ERROR",
                            "error_code": "INVALID_QUESTION",
                            "diagnostics": {},
                        }
                    ],
                )
                self.assertEqual(calls, [])

    def test_rejects_unsupported_attachment(self):
        question = {
            "id": "q-attachment-001",
            "question_type": "single_choice",
            "stem": "Sơ đồ đính kèm sử dụng chuẩn truyền thông nào?",
            "options": {"A": "RS-485", "B": "RS-232"},
            "attachments": [{"type": "image", "path": "network_diagram.png"}],
        }
        evidence = {
            "chunk_id": "mock-doc:ch016",
            "source_id": "mock-doc",
            "source_span": {"section": "Serial communication", "offset": None},
            "text": "RS-485 sử dụng tín hiệu vi sai.",
            "query_variant": "stem_only",
            "retriever": "mock",
            "rank": 1,
            "raw_score": 0.0,
            "selected_reason": "ranked_top_k",
        }
        calls = []

        def stub_retrieve(question, top_k):
            calls.append("retrieve")
            return [evidence]

        def stub_answer(question, evidence):
            calls.append("answer")
            return ["A"], {}

        predictions = runner.run_inference_v2(
            [question],
            retrieve=stub_retrieve,
            answer=stub_answer,
            top_k=1,
        )

        self.assertEqual(
            predictions,
            [
                {
                    "id": "q-attachment-001",
                    "choices": [],
                    "status": "ERROR",
                    "error_code": "UNSUPPORTED_ATTACHMENT",
                    "diagnostics": {},
                }
            ],
        )
        self.assertEqual(calls, [])

    def test_empty_evidence_returns_no_evidence_error(self):
        question = {
            "id": "q-no-evidence-001",
            "question_type": "single_choice",
            "stem": "Chuẩn nào sử dụng tín hiệu vi sai?",
            "options": {
                "A": "RS-485",
                "B": "RS-232",
                "C": "RS-232C",
                "D": "RS-423",
            },
            "attachments": [],
        }
        calls = []

        def stub_retrieve(question, top_k):
            calls.append("retrieve")
            return []

        def stub_answer(question, evidence):
            calls.append("answer")
            return ["A"], {}

        predictions = runner.run_inference_v2(
            [question],
            retrieve=stub_retrieve,
            answer=stub_answer,
            top_k=1,
        )

        self.assertEqual(
            predictions,
            [
                {
                    "id": "q-no-evidence-001",
                    "choices": [],
                    "status": "ERROR",
                    "error_code": "NO_EVIDENCE",
                    "diagnostics": {},
                }
            ],
        )
        self.assertEqual(calls, ["retrieve"])

    def test_batch_continues_after_retrieval_failure(self):
        # Arrange
        base_question = {
            "question_type": "single_choice",
            "stem": "Chuẩn nào sử dụng tín hiệu vi sai?",
            "options": {
                "A": "RS-232",
                "B": "RS-485",
                "C": "RS-232C",
                "D": "RS-423",
            },
            "attachments": [],
        }

        questions = [
            {**base_question, "id": "q-ret-001"},
            {**base_question, "id": "q-ret-002"},
            {**base_question, "id": "q-ret-003"},
        ]

        evidence = {
            "chunk_id": "mock-doc:ch017",
            "source_id": "mock-doc",
            "source_span": {
                "section": "Serial communication",
                "offset": None,
            },
            "text": "RS-485 sử dụng tín hiệu vi sai.",
            "query_variant": "stem_only",
            "retriever": "mock",
            "rank": 1,
            "raw_score": 0.0,
            "selected_reason": "ranked_top_k",
        }

        calls = []

        def stub_retrieve(question, top_k):
            calls.append(("retrieve", question["id"]))
            if question["id"] == "q-ret-002":
                raise RuntimeError("Simulated retrieval failure")
            return [evidence]

        def stub_answer(question, evidence):
            calls.append(("answer", question["id"]))
            return ["B"], {}

        # Act
        predictions = runner.run_inference_v2(
            questions,
            retrieve=stub_retrieve,
            answer=stub_answer,
            top_k=1,
        )

        # Assert
        self.assertEqual(
            predictions,
            [
                {
                    "id": "q-ret-001",
                    "choices": ["B"],
                    "status": "OK",
                    "diagnostics": {},
                },
                {
                    "id": "q-ret-002",
                    "choices": [],
                    "status": "ERROR",
                    "error_code": "RETRIEVAL_ERROR",
                    "diagnostics": {},
                },
                {
                    "id": "q-ret-003",
                    "choices": ["B"],
                    "status": "OK",
                    "diagnostics": {},
                },
            ],
        )
        self.assertEqual(
            calls,
            [
                ("retrieve", "q-ret-001"),
                ("answer", "q-ret-001"),
                ("retrieve", "q-ret-002"),
                ("retrieve", "q-ret-003"),
                ("answer", "q-ret-003"),
            ],
        )

    def test_normalizes_choices_to_option_order(self):
        # Arrange
        question = {
            "id": "q-order-001",
            "question_type": "multiple_choice",
            "stem": (
                "Những chuẩn nào sử dụng "
                "truyền tín hiệu vi sai?"
            ),
            "options": {
                "A": "RS-422",
                "B": "RS-232",
                "D": "RS-485",
                "C": "CAN",
            },
            "attachments": [],
        }

        evidence = {
            "chunk_id": "mock-doc:ch018",
            "source_id": "mock-doc",
            "source_span": {
                "section": "Industrial communication",
                "offset": None,
            },
            "text": (
                "RS-422, RS-485 và CAN tốc độ cao "
                "sử dụng tín hiệu vi sai."
            ),
            "query_variant": "stem_only",
            "retriever": "mock",
            "rank": 1,
            "raw_score": 0.0,
            "selected_reason": "ranked_top_k",
        }

        def stub_retrieve(question, top_k):
            return [evidence]

        def stub_answer(question, evidence):
            return ["C", "A", "D"], {}

        # Act
        predictions = runner.run_inference_v2(
            [question],
            retrieve=stub_retrieve,
            answer=stub_answer,
            top_k=1,
        )

        # Assert
        self.assertEqual(
            predictions,
            [
                {
                    "id": "q-order-001",
                    "choices": ["A", "D", "C"],
                    "status": "OK",
                    "diagnostics": {},
                }
            ],
        )

    def test_true_false_returns_valid_prediction(self):
        test_cases = [
            (
                "q-tf-valid-001",
                "RS-485 sử dụng truyền tín hiệu vi sai.",
                ["TRUE"],
            ),
            (
                "q-tf-valid-002",
                "RS-232 sử dụng truyền tín hiệu vi sai.",
                ["FALSE"],
            ),
        ]

        evidence = {
            "chunk_id": "mock-doc:ch019",
            "source_id": "mock-doc",
            "source_span": {
                "section": "Serial communication",
                "offset": None,
            },
            "text": (
                "RS-485 sử dụng truyền tín hiệu vi sai. "
                "RS-232 sử dụng tín hiệu đơn đầu."
            ),
            "query_variant": "stem_only",
            "retriever": "mock",
            "rank": 1,
            "raw_score": 0.0,
            "selected_reason": "ranked_top_k",
        }

        for question_id, stem, expected_choices in test_cases:
            with self.subTest(question_id=question_id):
                # Arrange
                question = {
                    "id": question_id,
                    "question_type": "true_false",
                    "stem": stem,
                    "options": {
                        "TRUE": "Đúng",
                        "FALSE": "Sai",
                    },
                    "attachments": [],
                }

                calls = []

                def stub_retrieve(question, top_k):
                    calls.append("retrieve")
                    return [evidence]

                def stub_answer(question, evidence):
                    calls.append("answer")
                    return expected_choices.copy(), {}

                # Act
                predictions = runner.run_inference_v2(
                    [question],
                    retrieve=stub_retrieve,
                    answer=stub_answer,
                    top_k=1,
                )

                # Assert
                self.assertEqual(
                    predictions,
                    [
                        {
                            "id": question_id,
                            "choices": expected_choices,
                            "status": "OK",
                            "diagnostics": {},
                        }
                    ],
                )

                self.assertEqual(
                    calls,
                    ["retrieve", "answer"],
                )

    def test_v1_answer_adapter_can_be_used_in_v2(self):
        # Arrange
        question = {
            "id": "q-compat-002",
            "question_type": "single_choice",
            "stem": "Chuẩn nào sử dụng tín hiệu vi sai?",
            "options": {
                "A": "RS-232",
                "B": "RS-485",
                "C": "RS-232C",
                "D": "RS-423",
            },
            "attachments": [],
        }
        evidence = {
            "chunk_id": "mock-doc:ch020",
            "source_id": "mock-doc",
            "source_span": {
                "section": "Serial communication",
                "offset": None,
            },
            "text": "RS-485 sử dụng tín hiệu vi sai.",
            "query_variant": "stem_only",
            "retriever": "mock",
            "rank": 1,
            "raw_score": 0.0,
            "selected_reason": "ranked_top_k",
        }
        calls = []

        def stub_retrieve(question, top_k):
            calls.append("retrieve")
            return [evidence]

        def stub_answer_v1(question, evidence):
            calls.append("answer_v1")
            return "B", {"adapter": "legacy"}

        # Act
        answer_v2 = runner.adapt_answer_v1_to_v2(stub_answer_v1)
        predictions = runner.run_inference_v2(
            [question],
            retrieve=stub_retrieve,
            answer=answer_v2,
            top_k=1,
        )

        # Assert
        self.assertEqual(
            predictions,
            [
                {
                    "id": "q-compat-002",
                    "choices": ["B"],
                    "status": "OK",
                    "diagnostics": {"adapter": "legacy"},
                }
            ],
        )
        self.assertEqual(calls, ["retrieve", "answer_v1"])

    def test_legacy_adapter_rejects_multiple_choice(self):
        # Arrange
        question = {
            "id": "q-compat-multi-001",
            "question_type": "multiple_choice",
            "stem": "Những chuẩn nào sử dụng truyền tín hiệu vi sai?",
            "options": {
                "A": "RS-422",
                "B": "RS-232",
                "C": "RS-485",
                "D": "RS-232C",
            },
            "attachments": [],
        }
        evidence = {
            "chunk_id": "mock-doc:ch021",
            "source_id": "mock-doc",
            "source_span": {"section": "Serial communication", "offset": None},
            "text": "RS-422 và RS-485 sử dụng tín hiệu vi sai.",
            "query_variant": "stem_only",
            "retriever": "mock",
            "rank": 1,
            "raw_score": 0.0,
            "selected_reason": "ranked_top_k",
        }
        calls = []

        def stub_retrieve(question, top_k):
            calls.append("retrieve")
            return [evidence]

        def stub_answer_v1(question, evidence):
            calls.append("answer_v1")
            return "A", {}

        # Act
        predictions = runner.run_inference_v2(
            [question],
            retrieve=stub_retrieve,
            answer=runner.adapt_answer_v1_to_v2(stub_answer_v1),
            top_k=1,
        )

        # Assert
        self.assertEqual(
            predictions,
            [
                {
                    "id": "q-compat-multi-001",
                    "choices": [],
                    "status": "ERROR",
                    "error_code": "INFERENCE_ERROR",
                    "diagnostics": {},
                }
            ],
        )
        self.assertEqual(calls, ["retrieve"])

    def test_legacy_adapter_rejects_true_false(self):
        question = {
            "id": "q-compat-tf-001",
            "question_type": "true_false",
            "stem": "RS-485 sử dụng tín hiệu vi sai.",
            "options": {"TRUE": "Đúng", "FALSE": "Sai"},
            "attachments": [],
        }
        evidence = {
            "chunk_id": "mock-doc:ch022",
            "source_id": "mock-doc",
            "source_span": {"section": "Serial communication", "offset": None},
            "text": "RS-485 sử dụng tín hiệu vi sai.",
            "query_variant": "stem_only",
            "retriever": "mock",
            "rank": 1,
            "raw_score": 0.0,
            "selected_reason": "ranked_top_k",
        }
        calls = []

        def stub_retrieve(question, top_k):
            calls.append("retrieve")
            return [evidence]

        def stub_answer_v1(question, evidence):
            calls.append("answer_v1")
            return "TRUE", {}

        answer_v2 = runner.adapt_answer_v1_to_v2(stub_answer_v1)
        predictions = runner.run_inference_v2(
            [question],
            retrieve=stub_retrieve,
            answer=answer_v2,
            top_k=1,
        )

        self.assertEqual(
            predictions,
            [
                {
                    "id": "q-compat-tf-001",
                    "choices": [],
                    "status": "ERROR",
                    "error_code": "INFERENCE_ERROR",
                    "diagnostics": {},
                }
            ],
        )
        self.assertEqual(calls, ["retrieve"])

    def test_rejects_invalid_stem_before_retrieval(self):
        base_question = {
            "id": "q-invalid-stem-001",
            "question_type": "single_choice",
            "stem": "Chuẩn nào sử dụng tín hiệu vi sai?",
            "options": {
                "A": "RS-485",
                "B": "RS-232",
                "C": "RS-232C",
                "D": "RS-423",
            },
            "attachments": [],
        }

        evidence = {
            "chunk_id": "mock-doc:ch023",
            "source_id": "mock-doc",
            "source_span": {
                "section": "Serial communication",
                "offset": None,
            },
            "text": "RS-485 sử dụng tín hiệu vi sai.",
            "query_variant": "stem_only",
            "retriever": "mock",
            "rank": 1,
            "raw_score": 0.0,
            "selected_reason": "ranked_top_k",
        }

        test_cases = [
            ("missing_stem", {}),
            ("none_stem", {"stem": None}),
            ("empty_stem", {"stem": ""}),
            ("blank_stem", {"stem": " \t\n "}),
            ("numeric_stem", {"stem": 123}),
            ("list_stem", {"stem": ["RS-485"]}),
        ]

        for case_name, changes in test_cases:
            with self.subTest(case=case_name):
                question = base_question.copy()
                question.pop("stem")
                question.update(changes)

                calls = []

                def stub_retrieve(question, top_k):
                    calls.append("retrieve")
                    return [evidence]

                def stub_answer(question, evidence):
                    calls.append("answer")
                    return ["A"], {}

                predictions = runner.run_inference_v2(
                    [question],
                    retrieve=stub_retrieve,
                    answer=stub_answer,
                    top_k=1,
                )

                self.assertEqual(
                    predictions,
                    [
                        {
                            "id": "q-invalid-stem-001",
                            "choices": [],
                            "status": "ERROR",
                            "error_code": "INVALID_QUESTION",
                            "diagnostics": {},
                        }
                    ],
                )

                self.assertEqual(calls, [])

    def test_rejects_invalid_question_id(self):
        base_question = {
            "id": "q-valid-001",
            "question_type": "single_choice",
            "stem": "Chuẩn nào sử dụng tín hiệu vi sai?",
            "options": {
                "A": "RS-485",
                "B": "RS-232",
                "C": "RS-232C",
                "D": "RS-423",
            },
            "attachments": [],
        }
        test_cases = [
            ("missing_id", {}),
            ("none_id", {"id": None}),
            ("empty_id", {"id": ""}),
            ("blank_id", {"id": " \t\n "}),
            ("numeric_id", {"id": 123}),
            ("list_id", {"id": ["q-001"]}),
        ]
        for case_name, changes in test_cases:
            with self.subTest(case=case_name):
                question = base_question.copy()
                question.pop("id")
                question.update(changes)
                calls = []

                def stub_retrieve(question, top_k):
                    calls.append("retrieve")
                    return [{"text": "RS-485 sử dụng tín hiệu vi sai."}]

                def stub_answer(question, evidence):
                    calls.append("answer")
                    return ["A"], {}

                with self.assertRaises(ValueError):
                    runner.run_inference_v2(
                        [question],
                        retrieve=stub_retrieve,
                        answer=stub_answer,
                        top_k=1,
                    )
                self.assertEqual(calls, [])

    def test_preflight_rejects_invalid_batch(self):
        valid_question = {
            "id": "q-valid-001",
            "question_type": "single_choice",
            "stem": "Chuẩn nào dùng tín hiệu vi sai?",
            "options": {"A": "RS-485", "B": "RS-232"},
            "attachments": [],
        }

        missing_id = valid_question.copy()
        missing_id.pop("id")

        invalid_cases = [
            ("missing_id", missing_id),
            ("invalid_id", dict(valid_question, id=123)),
            ("none_question", None),
            ("string_question", "invalid"),
            ("list_question", []),
        ]

        for name, invalid in invalid_cases:
            with self.subTest(case=name):
                calls = []

                def stub_retrieve(question, top_k):
                    calls.append("retrieve")
                    return []

                def stub_answer(question, evidence):
                    calls.append("answer")
                    return ["A"], {}

                with self.assertRaises(ValueError):
                    runner.run_inference_v2(
                        [valid_question.copy(), invalid],
                        retrieve=stub_retrieve,
                        answer=stub_answer,
                        top_k=1,
                    )

                self.assertEqual(calls, [])

    def test_rejects_invalid_attachments(self):
        base = {
            "id": "q-invalid-attachment-001",
            "question_type": "single_choice",
            "stem": "RS-485 dùng tín hiệu gì?",
            "options": {
                "A": "Vi sai",
                "B": "Đơn cực",
            },
            "attachments": [],
        }

        cases = [
            ("missing", {}),
            ("none", {"attachments": None}),
            ("empty_string", {"attachments": ""}),
            ("string", {"attachments": "diagram.png"}),
            ("empty_dict", {"attachments": {}}),
            ("dict", {"attachments": {"type": "image"}}),
            ("number", {"attachments": 123}),
        ]

        for name, changes in cases:
            with self.subTest(case=name):
                question = base.copy()
                question.pop("attachments")
                question.update(changes)
                calls = []

                def retrieve(question, top_k):
                    calls.append("retrieve")
                    return []

                def answer(question, evidence):
                    calls.append("answer")
                    return ["A"], {}

                predictions = runner.run_inference_v2(
                    [question],
                    retrieve=retrieve,
                    answer=answer,
                    top_k=1,
                )

                self.assertEqual(predictions, [{
                    "id": base["id"],
                    "choices": [],
                    "status": "ERROR",
                    "error_code": "INVALID_QUESTION",
                    "diagnostics": {},
                }])
                self.assertEqual(calls, [])

    def test_rejects_invalid_evidence(self):
        question = {
            "id": "q-invalid-evidence-001",
            "question_type": "single_choice",
            "stem": "RS-485 dùng tín hiệu gì?",
            "options": {
                "A": "Vi sai",
                "B": "Đơn cực",
            },
            "attachments": [],
        }

        cases = [
            ("none", None),
            ("dict", {"text": "Evidence"}),
            ("string", "Evidence"),
            ("tuple", ({"text": "Evidence"},)),
            ("number", 123),
            ("null_item", [None]),
            ("string_item", ["Evidence"]),
            ("number_item", [123]),
        ]

        for name, invalid in cases:
            with self.subTest(case=name):
                calls = []

                def retrieve(question, top_k):
                    calls.append("retrieve")
                    return invalid

                def answer(question, evidence):
                    calls.append("answer")
                    return ["A"], {}

                predictions = runner.run_inference_v2(
                    [question.copy()],
                    retrieve=retrieve,
                    answer=answer,
                    top_k=1,
                )

                self.assertEqual(predictions, [{
                    "id": question["id"],
                    "choices": [],
                    "status": "ERROR",
                    "error_code": "RETRIEVAL_ERROR",
                    "diagnostics": {},
                }])

                self.assertEqual(calls, ["retrieve"])

    def test_rejects_invalid_answer_output(self):
        question = {
            "id": "q-invalid-answer-001",
            "question_type": "single_choice",
            "stem": "RS-485 dùng tín hiệu gì?",
            "options": {"A": "Vi sai", "B": "Đơn cực"},
            "attachments": [],
        }

        cases = [
            ("none", None),
            ("short_tuple", (["A"],)),
            ("long_tuple", (["A"], {}, "extra")),
            ("dict", {"choices": ["A"]}),
            ("null_diagnostics", (["A"], None)),
            ("string_diagnostics", (["A"], "invalid")),
            ("list_diagnostics", (["A"], [])),
        ]

        for name, invalid in cases:
            with self.subTest(case=name):
                calls = []

                def retrieve(question, top_k):
                    calls.append("retrieve")
                    return [{"text": "Tín hiệu vi sai"}]

                def answer(question, evidence):
                    calls.append("answer")
                    return invalid

                predictions = runner.run_inference_v2(
                    [question.copy()],
                    retrieve=retrieve,
                    answer=answer,
                    top_k=1,
                )

                self.assertEqual(predictions, [{
                    "id": question["id"],
                    "choices": [],
                    "status": "ERROR",
                    "error_code": "INFERENCE_ERROR",
                    "diagnostics": {},
                }])

                self.assertEqual(
                    calls, ["retrieve", "answer"]
                )

    def test_true_false_supports_ab_labels(self):
        question = {
            "id": "q-tf-ab-001",
            "question_type": "true_false",
            "stem": "RS-485 sử dụng tín hiệu vi sai.",
            "options": {"A": "Đúng", "B": "Sai"},
            "attachments": [],
        }

        for label in ("A", "B"):
            with self.subTest(label=label):
                calls = []

                def retrieve(question, top_k):
                    calls.append("retrieve")
                    return [{"text": "Synthetic evidence"}]

                def answer(question, evidence):
                    calls.append("answer")
                    return [label], {}

                predictions = runner.run_inference_v2(
                    [question.copy()],
                    retrieve=retrieve,
                    answer=answer,
                    top_k=1,
                )

                self.assertEqual(predictions, [{
                    "id": question["id"],
                    "choices": [label],
                    "status": "OK",
                    "diagnostics": {},
                }])
                self.assertEqual(
                    calls, ["retrieve", "answer"]
                )


if __name__ == "__main__":
    unittest.main()
