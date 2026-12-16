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
            address = _ip_with_trailing_punctuation(token)
            if address is None:
                # Invalid IP-shaped text is tokenized as ordinary components.
                tokens.extend(re.findall(r"[\w]+(?:[-'][\w]+)*", token))
                continue
            token = address
        tokens.append(token)
    return tokens


def _ip_with_trailing_punctuation(token: str) -> str | None:
    """Return the IP in ``token``, tolerating sentence punctuation after it.

    The IPv6 pattern also consumes a trailing ``.``/``:`` (``"2001:db8::1."``
    at the end of a sentence). Try the token as-is first so addresses that
    legitimately end in ``::`` are kept, then without the trailing punctuation.
    """
    for candidate in dict.fromkeys((token, token.rstrip("."), token.rstrip(".:"))):
        try:
            ipaddress.ip_address(candidate)
        except ValueError:
            continue
        return candidate
    return None
