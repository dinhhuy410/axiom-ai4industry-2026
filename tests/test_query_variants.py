import unittest
from collections import UserDict

from src.retrieval.query_variants import build_query_variants


class QueryVariantTests(unittest.TestCase):
    def valid_question(self, **updates):
        question = {
            "id": "q1",
            "question_type": "single_choice",
            "stem": "  Which option describes the fault?  ",
            "options": {"A": "first", "B": "second"},
            "attachments": [],
        }
        question.update(updates)
        return question

    def test_builds_both_variants_without_answer_logic(self):
        question = self.valid_question(options={"A": "first", "B": "second", "C": "third", "D": "fourth"})
        self.assertEqual(build_query_variants(question), {
            "stem_only": "  Which option describes the fault?  ",
            "stem_options": "  Which option describes the fault?  \nfirst\nsecond\nthird\nfourth",
        })

    def test_option_order_is_independent_of_mapping_insertion_order(self):
        base = self.valid_question(stem="Question?", options={"A": "one", "B": "two", "C": "three"})
        reversed_options = {**base, "options": dict(reversed(list(base["options"].items())))}
        self.assertEqual(build_query_variants(base), build_query_variants(reversed_options))
        self.assertEqual(build_query_variants(UserDict(base)), build_query_variants(base))

    def test_repeated_build_is_reproducible(self):
        question = self.valid_question(stem="Q", options=dict.fromkeys(("Z", "B", "A"), "same"))
        self.assertEqual(build_query_variants(question), build_query_variants(question))

    def test_supports_question_types_and_dynamic_option_labels(self):
        cases = [
            ("single_choice", {"A": "yes", "B": "no"}),
            ("multiple_choice", {"C1": "one", "C2": "two", "C3": "three"}),
            ("true_false", {"TRUE": "true statement", "FALSE": "false statement"}),
        ]
        for question_type, options in cases:
            with self.subTest(question_type=question_type):
                variants = build_query_variants(self.valid_question(question_type=question_type, options=options))
                self.assertEqual(list(variants), ["stem_only", "stem_options"])
                self.assertEqual(
                    variants["stem_options"].splitlines()[1:],
                    [options[label] for label in sorted(options)],
                )

    def test_stem_options_excludes_structural_option_labels(self):
        variants = build_query_variants(self.valid_question(
            stem="not-in-fixture", options={"B": "second", "A": "first"}
        ))
        self.assertEqual(variants["stem_options"], "not-in-fixture\nfirst\nsecond")

    def test_invalid_or_missing_question_fields_are_rejected(self):
        invalid_questions = [
            None,
            {},
            {**self.valid_question(), "id": " "},
            {**self.valid_question(), "stem": " "},
            {**self.valid_question(), "question_type": "unknown"},
            {**self.valid_question(), "question_type": []},
            {**self.valid_question(), "options": {}},
            {**self.valid_question(), "options": []},
            {**self.valid_question(), "options": {"A": 1}},
            {**self.valid_question(), "attachments": ["image.png"]},
            {key: value for key, value in self.valid_question().items() if key != "attachments"},
        ]
        for question in invalid_questions:
            with self.subTest(question=question), self.assertRaises(ValueError):
                build_query_variants(question)


if __name__ == "__main__":
    unittest.main()
