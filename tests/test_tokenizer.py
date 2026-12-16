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

    def test_ip_at_sentence_end_keeps_address(self):
        # Review #23 (Hùng): trailing sentence punctuation split IPv6 apart.
        self.assertEqual(tokenize("Ping 2001:db8::1."), ["ping", "2001:db8::1"])
        self.assertEqual(tokenize("Gateway fe80::1:"), ["gateway", "fe80::1"])
        self.assertEqual(tokenize("Prefix 2001:db8::"), ["prefix", "2001:db8::"])
        self.assertEqual(tokenize("Host 192.168.1.10."), ["host", "192.168.1.10"])

    def test_invalid_ipv4_is_not_preserved_as_one_token(self):
        self.assertNotIn("999.999.999.999", tokenize("999.999.999.999"))


if __name__ == "__main__":
    unittest.main()
