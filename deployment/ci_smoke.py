"""Actual HTTP smoke inside an isolated Docker container, no answer key."""
import json
import socket
import time
import urllib.request

URL = "http://127.0.0.1:8000"


def fetch(path, payload=None, timeout=5):
    body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(URL + path, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read())


def main():
    try:
        with socket.create_connection(("1.1.1.1", 443), timeout=0.5):
            raise RuntimeError("External network reachable in isolated test")
    except OSError:
        print("OS network isolation probe: PASS", flush=True)
    deadline = time.monotonic() + 150
    while time.monotonic() < deadline:
        try:
            if fetch("/ready")["ready"]:
                break
        except (OSError, ValueError):
            time.sleep(2)
    else:
        raise RuntimeError("Container did not become ready")
    inputs = [
        "Câu hỏi: RS-485 sử dụng dạng tín hiệu nào?\nĐáp án:\nA. Vi sai\nB. Đơn cực",
        "Câu hỏi (có nhiều đáp án đúng): Những giao thức nào thuộc lớp ứng dụng của TCP/IP?\nĐáp án:\nA. SMTP\nB. TCP\nC. FTP",
        "Câu hỏi (đúng hay sai?): RS-485 sử dụng tín hiệu điện áp chênh lệch giữa hai dây dẫn.",
    ]
    valid = 0
    for i, text in enumerate(inputs):
        started = time.monotonic()
        row = fetch("/answer", {"id": f"smoke-{i}", "text": text}, timeout=65)
        elapsed = time.monotonic() - started
        print(json.dumps({"id": row.get("id"), "status": row.get("status"),
                          "choices": row.get("choices"), "elapsed_s": round(elapsed, 3),
                          "evidence_count": len(row.get("evidence_ids", []))}), flush=True)
        valid += int(row.get("id") == f"smoke-{i}" and row.get("status") == "OK"
                     and bool(row.get("choices")) and bool(row.get("evidence_ids")) and elapsed < 60)
    print(f"Real GGUF HTTP smoke: {valid}/{len(inputs)} valid; accuracy not scored", flush=True)
    if valid != len(inputs):
        raise RuntimeError("Smoke not fully valid")


if __name__ == "__main__":
    main()
