import re
from unicodedata import normalize

HEAD = {"Câu hỏi:":"single_choice", "Câu hỏi (có nhiều đáp án đúng):":"multiple_choice",
        "Câu hỏi (đúng hay sai?):":"true_false"}

def parse(text, key):
    lines = [line.strip() for line in normalize("NFC",text).strip("\ufeff \r\n\t").splitlines()]
    for prefix, kind in HEAD.items():
        if lines and lines[0].startswith(prefix):
            break
    else:
        raise ValueError("Thiếu tiền tố câu hỏi BTC")
    lines[0] = lines[0][len(prefix):].strip()
    if any(line.startswith(tuple(HEAD)) for line in lines):
        raise ValueError("Chỉ dán một câu mỗi lượt")
    options = {}
    if kind == "true_false":
        options = {"A":"Đúng","B":"Sai"}
    else:
        if lines.count("Đáp án:") != 1:
            raise ValueError("Thiếu hoặc trùng dòng Đáp án")
        i = lines.index("Đáp án:")
        lines, rows = lines[:i], lines[i+1:]
        for row in filter(None, rows):
            match = re.fullmatch(r"([A-D])\.\s*(.*)",row)
            if match:
                label,value = match.groups()
                if label in options:
                    raise ValueError("Trùng nhãn")
                options[label] = value
            elif options and not re.match(r"^\w+[.)]\s",row):
                options[label] = (options[label]+"\n"+row).strip()
            else:
                raise ValueError("Sai định dạng phương án")
        if list(options)!=list("ABCD") or not all(options.values()):
            raise ValueError("Cần đủ A–D theo thứ tự")
    stem = "\n".join(lines).strip()
    if not stem or any(x=="Đáp án:" or re.match(r"^[A-D]\.\s",x) for x in lines):
        raise ValueError("Kiểm tra nội dung câu hỏi")
    return dict(id=key,question_type=kind,stem=stem,options=options,attachments=[])
