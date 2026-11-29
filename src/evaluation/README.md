# Evaluation & Benchmark — Tùng

**Người phụ trách:** Tùng  
**Task:** AX-P0-05, AX-P1-05  
**Trạng thái:** BACKLOG_PENDING_CAPACITY — ownership theo Q3; chưa xác nhận capacity, tiến độ hoặc nghiệm thu.  
**Branch đề xuất:** `feat/evaluation-harness`

## Mục tiêu P0 — skeleton kiểm chứng được

- [ ] Viết mock harness, kiểm format/ID, ghi latency và lỗi.
- [ ] Labels tùy chọn; accuracy=N/A nếu thiếu ground truth được kiểm chứng.
- [ ] Test đếm lỗi/timeout và dữ liệu mock.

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
