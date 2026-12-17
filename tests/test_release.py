import unittest
from src.inference.grounded_mcq import parse_v2_choices


class Release(unittest.TestCase):
    def test_multiselect_does_not_silently_repair(self):
        def parse(s):
            return parse_v2_choices(s, question_type="multiple_choice", valid_labels=list("ABCD"))
        self.assertEqual(parse("C, A"),["C","A"])
        self.assertEqual(parse("A, B, A"),["A","B"])  # PR 22 adapter contract
        for invalid in ("A,,B", "A, ,B", "A or B", "A. Sai"):
            with self.subTest(raw=invalid):
                self.assertEqual(parse(invalid),[])

    def test_rendered_context_includes_template_and_generation(self):
        from src.core.rag import CheckedChat
        from types import SimpleNamespace
        calls=[]
        class Model:
            def tokenize(self,text,**kwargs):
                return list(text)
            def create_chat_completion(self,**kwargs):
                calls.append(kwargs["messages"])
                return "accepted"
        def render(messages):
            return SimpleNamespace(prompt="header"+messages[0]["content"])
        client=CheckedChat(Model(),render,12)
        self.assertEqual(client.create_chat_completion(messages=[{"content":"abc"}],max_tokens=2),"accepted")
        with self.assertRaises(RuntimeError):
            client.create_chat_completion(messages=[{"content":"abcde"}],max_tokens=2)
        self.assertEqual(len(calls),1)
