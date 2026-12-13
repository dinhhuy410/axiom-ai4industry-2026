import unittest

from src.retrieval.tokenizer import tokenize


class TokenizerTests(unittest.TestCase):
    def test_vietnamese_and_english(self):
        self.assertEqual(tokenize("Kiểm tra network gateway"), ["kiểm", "tra", "network", "gateway"])

    def test_preserves_ip_hex_and_error_code(self):
        tokens = tokenize("192.168.1.10 0xDEADBEEF ERR-1042")
        self.assertEqual(tokens, ["192.168.1.10", "0xdeadbeef", "err-1042"])

    def test_ipv6_and_industrial_error_identifier(self):
        self.assertEqual(tokenize("fe80::1 PLC-12345"), ["fe80::1", "plc-12345"])

    def test_invalid_ipv4_is_not_preserved_as_one_token(self):
        self.assertNotIn("999.999.999.999", tokenize("999.999.999.999"))


if __name__ == "__main__":
    unittest.main()
