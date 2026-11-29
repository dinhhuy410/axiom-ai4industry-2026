# Core Runtime & Integration — Huy

**Người phụ trách:** Huy  
**Task:** AX-P0-01, AX-P1-01  
**Trạng thái:** BACKLOG_PENDING_CAPACITY — ownership theo Q3; chưa xác nhận capacity, tiến độ hoặc nghiệm thu.  
**Branch đề xuất:** `feat/core-runtime`

## Mục tiêu P0 — skeleton kiểm chứng được

- [ ] Chuẩn hóa hợp đồng nội bộ Question, Evidence, Prediction và fixtures để các owner code song song.
- [ ] Viết CLI runner điều phối các stub; bảo toàn ID và thứ tự; xử lý lỗi nội bộ rõ ràng.
- [ ] Viết integration test trên ít nhất 4 câu mock, kiểm đáp án hợp lệ và lỗi.

## Mục tiêu P1 — module thật trong RAG offline

- [ ] Ghép ingestion/index, BM25, model local và evaluation thành pipeline đầu-cuối.
- [ ] Tách adapter xuất kết quả khỏi schema nội bộ; xử lý timeout, retry có giới hạn, thiếu index/model và batch dở.
- [ ] Không gán A/B/C/D giả khi lỗi; lưu diagnostics. Chốt schema xuất thi sau khi có đặc tả BTC.

## Interface và phụ thuộc

Input: Question + config; gọi retrieve(question, top_k) và answer(question, evidence); output: Prediction theo ID/thứ tự. Huy chịu trách nhiệm contract, không sửa thay mọi module.

## Definition of Done

- [ ] CLI chạy mock ở P0; P1 chạy module thật, có test invalid choice, timeout, thiếu model/index, partial batch; cung cấp lệnh chạy, PR và log.
- [ ] Hai reviewer độc lập tự chạy kiểm thử, ghi expected/actual và phản hồi; owner sửa blocker rồi retest.
- [ ] Ghi effort thực tế, lệnh chạy, link PR/commit, giới hạn còn lại và hướng dẫn bàn giao.
- [ ] Cuối phase góp ý kỹ thuật cho cả 4 phần việc khác.

## Review và effort

| Phase | Reviewer chính/phụ | Effort minh họa |
|---|---|---|
| P0 | Bình, Đăng | 3h code/test + 1h review + 1h lead |
| P1 | Đăng, Hùng | 9h code/test + 3h review + 3h lead |

Deadline P0 23/11 và P1 28/11 trong kế hoạch cũ đã qua. Cần cập nhật tiến độ và chốt deadline mới theo capacity; mục tiêu baseline 03/12 là đề xuất, không phải cam kết. Checkpoint BTC theo thể lệ hiện có: 07–10/12/2026.

Nguồn: [Taskboard P0/P1](../../docs/AXIOM_P0_P1_TASKBOARD_2026-11-23.md), [Blueprint v0.7](../../docs/AXIOM_PROJECT_BLUEPRINT_v0.7.md), [Decision Log v0.8](../../docs/AXIOM_DECISIONS_v0.8.md).
