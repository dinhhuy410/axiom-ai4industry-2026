# Evaluation & Benchmark — Tùng

**Người phụ trách:** Tùng  
**Task:** AX-P0-05, AX-P1-05, R1-05  
**Trạng thái:** IN_REVIEW — P0 + nâng cấp Contract v2 & Timed Match Simulator (29 unit test PASS); chờ review Huy/Bình. Chưa chạy với model thật/offline rút mạng thật.  
**Branch:** `feat/evaluation-harness`

## Cách dùng (chạy từ thư mục gốc repo, chỉ cần Python ≥3.10, không thư viện ngoài)

```bash
Q=data/fixtures/eval/sample_questions.jsonl; L=data/fixtures/eval/sample_labels.jsonl
python -m src.evaluation validate -q $Q -l $L                           # kiểm bộ câu hỏi + nhãn
python -m src.evaluation run -q $Q -l $L -r src.evaluation.mock_runner:answer --name mock
python -m src.evaluation run -q $Q -l $L -r <module_runtime>:<hàm> [--mode batch] --timeout 30 --config cfg.json
python -m src.evaluation score -q $Q -l $L -p predictions.jsonl          # chấm output có sẵn
python -m src.evaluation check -q $Q -s submission.csv                   # kiểm file nộp (id,answer)
python -m src.evaluation analyze --run benchmarks/local/runs/<run>       # phân tích câu sai -> errors.md
python -m src.evaluation compare --baseline <run_A> --candidate <run_B>  # paired + McNemar
python -m src.evaluation permute -q $Q -l $L -r <module>:<hàm>           # hoán vị A/B/C/D
python -m src.evaluation dedup -q $Q --against public.jsonl              # câu gần trùng
python -m src.evaluation split -q $Q --out-dir benchmarks/local/split    # dev/holdout theo nhóm
python -m src.evaluation simulate -q data/fixtures/eval/sample_questions_v2.jsonl -l data/fixtures/eval/sample_labels_v2.jsonl -r src.evaluation.mock_runner:answer_v2 --hard-cap 90
python -m unittest discover -s tests -t .                                # 29 unit test (20 v1 + 9 v2/simulator)
```

Runner hỗ trợ cả **Contract v1** (`{"id","choice","status",...}`) và **Contract v2** (`{"id","choices":[...],"status",...}` cho `single_choice`, `multiple_choice`, `true_false`); `--mode batch` cho `fn(list) -> list`. Harness bỏ trường `answer/answers/explanation` trước khi đưa câu cho runner, bật **offline guard** (chặn kết nối ngoài loopback; tắt bằng `--allow-network`). Để phân tích phân biệt được retrieval miss và lỗi suy luận, runner nên ghi `diagnostics.evidence = [{"source_id"|"chunk_id": ...}]` và nhãn có `source_id`. Gate CI: `--min-accuracy 0.7 --max-p95 5`.

Mỗi run lưu ở `benchmarks/local/runs/<thời_điểm>_<tên>/` (gitignored): `meta.json` (commit, sha256 dữ liệu, config, phần cứng, cold-start, vi phạm offline), `predictions.jsonl`, `metrics.json`, `per_question.csv`, `report.md`, `errors.md/csv/json`.

## Mục tiêu P0 — skeleton kiểm chứng được

- [x] Viết mock harness, kiểm format/ID, ghi latency và lỗi.
- [x] Labels tùy chọn; accuracy=N/A nếu thiếu ground truth được kiểm chứng.
- [x] Test đếm lỗi/timeout và dữ liệu mock.

## Mục tiêu P1 — module thật trong RAG offline

- [ ] Xây mini-eval có nhãn/dẫn chứng được review, tách dev/holdout khi đủ mẫu; phối hợp cả đội xác minh nhãn.
- [ ] Ghi accuracy, avg/p95 latency, runtime, throughput, crash/timeout, config/commit/data/hardware; đo retrieval cùng Đăng.
- [ ] Kiểm hoán vị đáp án, phát hiện near-duplicate; chạy fresh-process offline cold-start và lưu log. Các owner tự chịu artifact của module mình.

## Interface và phụ thuộc

Input: Question, Prediction và optional labels; output: metrics, error report, log benchmark tái lập. Không phụ thuộc runner thật để viết harness ban đầu.

## Definition of Done

- [ ] Validator và benchmark chạy được, accuracy chỉ khi nhãn review, offline cold-start PASS có log cho P1; PR + test logs.
- [ ] Hai reviewer độc lập tự chạy kiểm thử, ghi expected/actual và phản hồi; owner sửa blocker rồi retest.
- [ ] Ghi effort thực tế, lệnh chạy, link PR/commit, giới hạn còn lại và hướng dẫn bàn giao.
- [ ] Cuối phase góp ý kỹ thuật cho cả 4 phần việc khác.

## Review và effort

| Phase | Reviewer chính/phụ | Effort minh họa |
|---|---|---|
| P0 | Huy, Bình | 4h kỹ thuật + 1h review |
| P1 | Bình, Đăng | 12h kỹ thuật + 3h review |

Deadline P0 23/11 và P1 28/11 trong kế hoạch cũ đã qua. Cần cập nhật tiến độ và chốt deadline mới theo capacity; mục tiêu baseline 03/12 là đề xuất, không phải cam kết. Checkpoint BTC theo thể lệ hiện có: 07–10/12/2026.

Nguồn: [Taskboard P0/P1](../../docs/AXIOM_P0_P1_TASKBOARD_2026-11-23.md), [Blueprint v0.7](../../docs/AXIOM_PROJECT_BLUEPRINT_v0.7.md), [Decision Log v0.8](../../docs/AXIOM_DECISIONS_v0.8.md).
