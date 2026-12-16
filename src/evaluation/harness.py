"""Evaluation harness: chạy runner trên bộ câu hỏi, đo latency, bắt lỗi/timeout, lưu run có thể tái lập.

Runner được chỉ định dạng "module.path:function" (vd. runtime mock của Huy ở PR #17):
  - mode "single": fn(question: dict) -> "A" | {"choice": ..., "status": ..., ...}
  - mode "batch":  fn(questions: list[dict]) -> list[cùng kiểu trên], đúng thứ tự
Harness KHÔNG sửa đáp án của runner: output sai format được giữ nguyên để validator bắt.
"""
from __future__ import annotations

import csv
import importlib
import ipaddress
import json
import os
import platform
import socket
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from . import metrics as M
from .io import (canonical_answer_str, file_sha256, label_answers, load_labels,
                 load_questions, prediction_choices, write_json, write_jsonl)
from .validate import format_issues, validate_labels, validate_predictions, validate_questions

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RUNS_DIR = REPO_ROOT / "benchmarks" / "local" / "runs"


def load_runner(spec: str):
    if ":" not in spec:
        raise ValueError("Runner phải có dạng 'module.path:function'")
    mod_name, fn_name = spec.split(":", 1)
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    return getattr(importlib.import_module(mod_name), fn_name)


def normalize_output(raw, qid: str, is_v2: bool = False) -> dict:
    if isinstance(raw, dict):
        p = dict(raw)
        p.setdefault("id", qid)
        p["id"] = str(p["id"])
        if "choices" in p:
            p.setdefault("status", "OK" if p.get("choices") else "ERROR")
        else:
            p.setdefault("status", "OK" if p.get("choice") is not None else "ERROR")
        return p
    if isinstance(raw, (list, tuple)):
        choices = [str(x).strip() for x in raw if str(x).strip()]
        return {"id": qid, "choices": choices, "status": "OK" if choices else "ERROR"}
    if raw is None:
        if is_v2:
            return {"id": qid, "choices": [], "status": "ERROR", "error_code": "NONE_OUTPUT"}
        return {"id": qid, "choice": None, "status": "ERROR", "error_code": "NONE_OUTPUT"}
    if is_v2:
        return {"id": qid, "choices": [str(raw).strip()], "status": "OK"}
    return {"id": qid, "choice": str(raw).strip(), "status": "OK"}


def _call_with_timeout(fn, arg, timeout_s: float | None):
    """Thread daemon để câu bị treo không chặn cả phiên (thread treo bị bỏ lại)."""
    box = {}

    def target():
        try:
            box["value"] = fn(arg)
        except BaseException as e:  # noqa: BLE001 — harness phải sống sót mọi lỗi runner
            box["error"] = e

    t = threading.Thread(target=target, daemon=True)
    t.start()
    t.join(timeout_s)
    if t.is_alive():
        raise TimeoutError
    if "error" in box:
        raise box["error"]
    return box.get("value")


class OfflineGuard:
    """Chặn kết nối mạng ra ngoài trong tiến trình (cho phép loopback, vd. server LLM local).

    Chỉ bảo vệ code Python cùng tiến trình; muốn chắc chắn tuyệt đối thì rút mạng thật.
    """

    def __init__(self):
        self.violations: list[str] = []

    def _check(self, address):
        host = address[0] if isinstance(address, tuple) else address
        try:
            ok = ipaddress.ip_address(host).is_loopback
        except ValueError:
            ok = host in ("localhost",)
        if isinstance(address, (str, bytes)):  # AF_UNIX
            ok = True
        if not ok:
            self.violations.append(str(host))
            raise ConnectionRefusedError(f"OFFLINE_GUARD: chặn kết nối ra ngoài tới {host}")

    def __enter__(self):
        self._orig = (socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo)
        guard, orig_connect, orig_connect_ex, orig_gai = self, *self._orig

        def connect(sock, address):
            guard._check(address)
            return orig_connect(sock, address)

        def connect_ex(sock, address):
            guard._check(address)
            return orig_connect_ex(sock, address)

        def getaddrinfo(host, *a, **kw):
            if host not in (None, "localhost", "127.0.0.1", "::1"):
                try:
                    ipaddress.ip_address(host)
                except ValueError:
                    guard.violations.append(f"dns:{host}")
                    raise socket.gaierror(f"OFFLINE_GUARD: chặn DNS {host}")
            return orig_gai(host, *a, **kw)

        socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo = connect, connect_ex, getaddrinfo
        return self

    def __exit__(self, *exc):
        socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo = self._orig
        return False


def internet_reachable(timeout_s: float = 2.0) -> bool:
    """Thử TCP tới vài DNS công cộng. False = máy thực sự offline (bằng chứng cho cold-start offline)."""
    for host in ("1.1.1.1", "8.8.8.8"):
        try:
            with socket.create_connection((host, 53), timeout=timeout_s):
                return True
        except OSError:
            continue
    return False


def environment_info() -> dict:
    info = {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "processor": platform.processor(),
        "cpu_count": os.cpu_count(),
        "git_commit": None,
        "gpu": None,
    }
    for key, cmd in (("git_commit", ["git", "-C", str(REPO_ROOT), "rev-parse", "--short", "HEAD"]),
                     ("gpu", ["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader"])):
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
            if out.returncode == 0:
                info[key] = out.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
    return info


def _err_pred(q: dict, status: str, error_code: str, diagnostics: dict | None = None) -> dict:
    is_v2 = bool(q.get("question_type"))
    p = {"id": q["id"], "status": status, "error_code": error_code}
    if is_v2:
        p["choices"] = []
    else:
        p["choice"] = None
    if diagnostics is not None:
        p["diagnostics"] = diagnostics
    return p


def run_questions(fn, questions: list[dict], mode: str = "single", timeout_s: float | None = 60.0,
                  progress: bool = False) -> tuple[list[dict], float]:
    """Trả về (predictions có latency_s, tổng thời gian)."""
    preds = []
    t_all = time.perf_counter()
    if mode == "batch":
        try:
            outs = _call_with_timeout(fn, questions, timeout_s * len(questions) if timeout_s else None)
            total = time.perf_counter() - t_all
            outs = list(outs or [])
            for i, q in enumerate(questions):
                is_v2 = bool(q.get("question_type"))
                p = normalize_output(outs[i], q["id"], is_v2=is_v2) if i < len(outs) else \
                    _err_pred(q, "ERROR", "PARTIAL_BATCH")
                p.setdefault("latency_s", round(total / len(questions), 6))
                preds.append(p)
            for extra in outs[len(questions):]:
                preds.append(normalize_output(extra, "?"))
        except TimeoutError:
            total = time.perf_counter() - t_all
            preds = [_err_pred(q, "TIMEOUT", "TIMEOUT") for q in questions]
        except Exception as e:  # noqa: BLE001
            total = time.perf_counter() - t_all
            preds = [_err_pred(q, "ERROR", f"EXCEPTION:{type(e).__name__}", {"message": str(e)[:500]})
                     for q in questions]
        return preds, total

    for i, q in enumerate(questions, 1):
        is_v2 = bool(q.get("question_type"))
        t0 = time.perf_counter()
        try:
            p = normalize_output(_call_with_timeout(fn, q, timeout_s), q["id"], is_v2=is_v2)
        except TimeoutError:
            p = _err_pred(q, "TIMEOUT", "TIMEOUT")
        except Exception as e:  # noqa: BLE001
            p = _err_pred(q, "ERROR", f"EXCEPTION:{type(e).__name__}", {"message": str(e)[:500]})
        p["latency_s"] = round(time.perf_counter() - t0, 6)
        preds.append(p)
        if progress:
            print(f"\r  {i}/{len(questions)} câu", end="", file=sys.stderr, flush=True)
    if progress:
        print(file=sys.stderr)
    return preds, time.perf_counter() - t_all


def evaluate_run(questions, predictions, labels, total_runtime_s=None) -> tuple[dict, list[dict]]:
    issues = validate_questions(questions) + validate_labels(labels, questions) + \
        validate_predictions(predictions, questions)
    m = M.compute_metrics(questions, predictions, labels, total_runtime_s)
    m["format_issue_count"] = {"ERROR": sum(i["level"] == "ERROR" for i in issues),
                               "WARN": sum(i["level"] == "WARN" for i in issues)}
    return m, issues


def save_run(out_dir: Path, meta: dict, questions, predictions, labels, metrics: dict, issues: list[dict]) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    write_json(out_dir / "meta.json", meta)
    write_jsonl(out_dir / "predictions.jsonl", predictions)
    write_json(out_dir / "metrics.json", metrics)
    write_json(out_dir / "format_issues.json", issues)
    pred_by_id = {p["id"]: p for p in predictions}
    with (out_dir / "per_question.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "question_type", "topic", "qtype", "gold", "label_status", "pred", "status", "error_code", "correct", "latency_s"])
        for q in questions:
            p, lab = pred_by_id.get(q["id"], {}), labels.get(q["id"])
            gold_str = canonical_answer_str(label_answers(lab)) if lab else ""
            pred_str = canonical_answer_str(prediction_choices(p)) if p else ""
            w.writerow([q["id"], q.get("question_type", "single_choice"), q.get("topic", ""), q.get("qtype", ""),
                        gold_str, lab["status"] if lab else "",
                        pred_str, p.get("status", "MISSING"), p.get("error_code") or "",
                        "" if not lab else int(M.is_correct(p, lab)) if p else 0, p.get("latency_s", "")])
    report = [f"# Eval run `{out_dir.name}`", "",
              f"- Runner: `{meta.get('runner')}` (mode={meta.get('mode')}, timeout={meta.get('timeout_s')}s)",
              f"- Questions: `{meta.get('questions_path')}` sha256={str(meta.get('questions_sha256'))[:12]}",
              f"- Labels: `{meta.get('labels_path')}`",
              f"- Commit: {meta['env'].get('git_commit')} | Python {meta['env'].get('python')} | GPU: {meta['env'].get('gpu')}",
              f"- Load/cold-start runner: {meta.get('runner_load_s')}s | offline_guard: {meta.get('offline_guard')}"
              f" | vi phạm mạng: {meta.get('offline_violations')}"
              f" | Internet lúc chạy: {'CÓ' if meta.get('internet_reachable_at_start') else 'KHÔNG (offline thật)'}",
              "", "## Kết quả", "", *[f"- {line}" for line in M.summary_lines(metrics)],
              "", "## Accuracy theo loại câu (Contract v2)", "", "| question_type | n | accuracy | mean latency (s) |", "|---|---|---|---|",
              *[f"| {t} | {v['n']} | {v['accuracy']} | {v['mean_latency_s']} |"
                for t, v in metrics.get("accuracy_by_question_type", {}).items()],
              "", "## Accuracy theo chủ đề", "", "| topic | n | accuracy | mean latency (s) |", "|---|---|---|---|",
              *[f"| {t} | {v['n']} | {v['accuracy']} | {v['mean_latency_s']} |"
                for t, v in metrics["accuracy_by_topic"].items()],
              "", "## Accuracy theo dạng câu", "", "| qtype | n | accuracy | mean latency (s) |", "|---|---|---|---|",
              *[f"| {t} | {v['n']} | {v['accuracy']} | {v['mean_latency_s']} |"
                for t, v in metrics["accuracy_by_qtype"].items()],
              "", "## Format", "", "```", format_issues(issues), "```", ""]
    (out_dir / "report.md").write_text("\n".join(report), encoding="utf-8")
    return out_dir


def run_benchmark(questions_path, runner_spec, labels_path=None, mode="single", timeout_s=60.0, limit=None,
                  name=None, out_root=None, offline=True, config_path=None, progress=None) -> tuple[Path, dict]:
    if progress is None:
        progress = sys.stderr.isatty()
    questions = load_questions(questions_path)[:limit] if limit else load_questions(questions_path)
    labels = load_labels(labels_path, questions)
    # Runner chỉ thấy câu hỏi — bỏ mọi trường đáp án để tránh rò nhãn.
    clean = [{k: v for k, v in q.items() if k not in ("answer", "answers", "label", "explanation", "source_id")}
             for q in questions]

    net_at_start = internet_reachable()  # đo TRƯỚC khi bật guard
    with OfflineGuard() if offline else _NullCtx() as guard:
        t0 = time.perf_counter()
        fn = load_runner(runner_spec)
        load_s = round(time.perf_counter() - t0, 4)
        predictions, total = run_questions(fn, clean, mode, timeout_s, progress)

    metrics, issues = evaluate_run(questions, predictions, labels, total)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir = Path(out_root or DEFAULT_RUNS_DIR) / f"{stamp}_{name or runner_spec.split(':')[0].split('.')[-1]}"
    meta = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "runner": runner_spec, "mode": mode, "timeout_s": timeout_s, "limit": limit,
        "questions_path": str(questions_path), "questions_sha256": file_sha256(questions_path),
        "labels_path": str(labels_path) if labels_path else None,
        "labels_sha256": file_sha256(labels_path) if labels_path else None,
        "config_path": str(config_path) if config_path else None,
        "config": json.loads(Path(config_path).read_text(encoding="utf-8")) if config_path else None,
        "runner_load_s": load_s,
        "first_question_latency_s": predictions[0].get("latency_s") if predictions else None,
        "internet_reachable_at_start": net_at_start,  # False = chạy trên máy đã cắt mạng thật
        "offline_guard": offline,
        "offline_violations": sorted(set(guard.violations)) if offline else None,
        "env": environment_info(),
    }
    save_run(out_dir, meta, questions, predictions, labels, metrics, issues)
    return out_dir, metrics


class _NullCtx:
    violations: list = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False
