"""Local handoff. Only receive() can turn a transport frame into a Prediction."""

import json
import os
import queue
import threading
import time


def failure(key, reason):
    return {
        "id": key,
        "status": "ERROR",
        "choices": [],
        "error_code": "INFERENCE_ERROR",
        "diagnostics": {"reason": reason},
    }


def _reject(row, reason, started):
    rejected = failure(row["id"], reason)
    for key in (
        "worker_pid",
        "worker_ms",
        "decision_ms",
        "cleanup_ms",
        "cleanup_overrun",
    ):
        rejected["diagnostics"][key] = row["diagnostics"].get(key)
    rejected["diagnostics"]["turn_ms"] = round((time.monotonic() - started) * 1000, 3)
    return rejected


def receive(frame):
    """Call at admission, on the same host/boot as the producer."""
    row = json.loads(frame["payload"])
    if row["id"] != frame["id"]:
        raise ValueError("mismatched delivery ID")
    now = time.monotonic()
    if now >= frame["expires"] and row["status"] == "OK":
        return _reject(row, "delivery_timeout", frame["started"])
    row["diagnostics"]["turn_ms"] = round((now - frame["started"]) * 1000, 3)
    return row


class PipeWriter:
    """One local JSONL channel. Never interleave records or lock Python stdout."""

    def __init__(self, fd):
        self.fd = fd
        self.lock = threading.Lock()

    def __call__(self, frame):
        data = memoryview((json.dumps(frame, allow_nan=False) + "\n").encode("ascii"))
        if not self.lock.acquire(timeout=max(0, frame["expires"] - time.monotonic())):
            raise TimeoutError("previous frame blocked")
        try:
            while data:
                written = os.write(self.fd, data)
                if not written:
                    raise OSError("closed output")
                data = data[written:]
        finally:
            self.lock.release()


def deliver(row, started, end, publish, slots):
    frame = {
        "id": row["id"],
        "started": started,
        "expires": end,
        "payload": json.dumps(row, allow_nan=False),
    }
    if publish:
        if not slots.acquire(blocking=False):
            return _reject(row, "delivery_busy", started)
        done = queue.Queue()

        def send():
            try:
                publish(frame.copy())
            except (OSError, RuntimeError, TypeError, ValueError) as exc:
                done.put(exc)
            else:
                done.put(None)
            finally:
                slots.release()

        threading.Thread(target=send, daemon=True).start()
        try:
            error = done.get(timeout=max(0, end - time.monotonic()))
        except queue.Empty:
            return (
                _reject(row, "delivery_timeout", started)
                if row["status"] == "OK"
                else receive(frame)
            )
        if isinstance(error, TimeoutError):
            return _reject(row, "delivery_timeout", started)
        if error:
            raise RuntimeError("transport failed") from error
    return receive(frame)
