import unittest
from collections import UserDict

from src.retrieval.query_variants import build_query_variants


class QueryVariantTests(unittest.TestCase):
    def test_builds_both_variants_without_answer_logic(self):
        question = {
            "id": "q1",
            "stem": "  Which option describes the fault?  ",
            "options": {"A": "first", "B": "second", "C": "third", "D": "fourth"},
        }
        self.assertEqual(build_query_variants(question), {
            "stem_only": "Which option describes the fault?",
            "stem_options": "Which option describes the fault?\nOptions:\nA: first\nB: second\nC: third\nD: fourth",
        })

    def test_option_order_is_independent_of_mapping_insertion_order(self):
        base = {"stem": "Question?", "options": {"A": "one", "B": "two", "C": "three", "D": "four"}}
        reversed_options = {"stem": "Question?", "options": dict(reversed(list(base["options"].items())))}
        self.assertEqual(build_query_variants(base), build_query_variants(reversed_options))
        self.assertEqual(build_query_variants(UserDict(base)), build_query_variants(base))

    def test_repeated_build_is_reproducible(self):
        question = {"stem": "Q", "options": dict.fromkeys(("D", "B", "A", "C"), "same")}
        self.assertEqual(build_query_variants(question), build_query_variants(question))

    def test_invalid_or_missing_question_fields_are_rejected(self):
        invalid_questions = [
            None,
            {},
            {"stem": " ", "options": {"A": "a", "B": "b", "C": "c", "D": "d"}},
            {"stem": "Q"},
            {"stem": "Q", "options": []},
            {"stem": "Q", "options": {"A": "a", "B": "b", "C": "c"}},
            {"stem": "Q", "options": {"A": "a", "B": "b", "C": "c", "D": "d", "E": "e"}},
            {"stem": "Q", "options": {"A": "a", "B": "b", "C": "c", "D": " "}},
        ]
        for question in invalid_questions:
            with self.subTest(question=question), self.assertRaises(ValueError):
                build_query_variants(question)


if __name__ == "__main__":
    unittest.main()
