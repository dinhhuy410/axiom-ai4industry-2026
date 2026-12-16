"""Small dependency-free tokenizer for retrieval fixtures."""

import re
import unicodedata
import ipaddress

# Match technical identifiers before ordinary words so punctuation inside them
# (dots, colons, hyphens) is preserved.
_TOKEN_RE = re.compile(
    r"(?i)(?:\b(?:\d{1,3}\.){3}\d{1,3}\b|"
    r"(?<![\w:])(?:[0-9a-f]*:){2,}[0-9a-f:.%]*|"
    r"\b0x[0-9a-f]+\b|\b[0-9a-f]{8,}\b|"
    r"\b(?:err|error|plc|e)[-_]?[0-9]{3,5}\b|"
    r"\b0x[-_]?[0-9]{3,5}\b|"
    r"[\w]+(?:[-'][\w]+)*)",
    re.UNICODE,
)


def tokenize(text: str) -> list[str]:
    """Return lowercase Unicode tokens, preserving technical identifiers."""
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    normalized = unicodedata.normalize("NFKC", text).casefold()
    tokens = []
    for match in _TOKEN_RE.finditer(normalized):
        token = match.group(0)
        if "." in token or ":" in token:
            try:
                ipaddress.ip_address(token)
            except ValueError:
                # Invalid IP-shaped text is tokenized as ordinary components.
                tokens.extend(re.findall(r"[\w]+(?:[-'][\w]+)*", token))
                continue
        tokens.append(token)
    return tokens
