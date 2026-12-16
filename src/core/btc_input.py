"""Parse the three BTC clipboard formats confirmed on 16 December.

The label mapping for true/false is internal; display option text to the operator.
No answer labels, external calls, or guessing of question type.
"""
import re

HEADERS = {
    "Câu hỏi:": "single_choice",
    "Câu hỏi (có nhiều đáp án đúng):": "multiple_choice",
    "Câu hỏi (đúng hay sai?):": "true_false",
}
OPTION = re.compile(r"^([A-Z])\.\s*(.*)$")


def parse_btc_text(text, question_id):
    if not isinstance(question_id, str) or not question_id.strip():
        raise ValueError("Question ID must be non-empty")
    if not isinstance(text, str) or not text.strip() or len(text) > 32000:
        raise ValueError("Invalid clipboard text")
    lines = text.lstrip("\ufeff").strip().splitlines()
    if not lines:
        raise ValueError("Empty clipboard text")
    header = next((h for h in HEADERS if lines[0].startswith(h)), None)
    if header is None:
        raise ValueError("Unsupported BTC question prefix")
    qtype = HEADERS[header]
    lines[0] = lines[0][len(header):].strip()
    separators = [i for i, line in enumerate(lines) if line.strip() == "Đáp án:"]
    if qtype == "true_false":
        if separators:
            raise ValueError("Unexpected options for BTC true/false")
        stem = "\n".join(lines).strip()
        options = {"A": "Đúng", "B": "Sai"}
    else:
        if len(separators) != 1:
            raise ValueError("Expected exactly one Đáp án: separator")
        sep = separators[0]
        stem = "\n".join(lines[:sep]).strip()
        options = {}
        label = None
        for line in lines[sep + 1:]:
            line = line.strip()
            if not line:
                continue
            match = OPTION.fullmatch(line)
            if match:
                label, value = match.groups()
                if label in options:
                    raise ValueError("Duplicate option label: " + label)
                options[label] = value
            elif label is not None:
                options[label] += "\n" + line
            else:
                raise ValueError("Option continuation before label")
        options = {k: v.strip() for k, v in options.items()}
        if len(options) < 2 or any(not v for v in options.values()):
            raise ValueError("Missing or empty options")
    if not stem:
        raise ValueError("Empty question")
    return {"id": question_id, "question_type": qtype, "stem": stem,
            "options": options, "attachments": []}
