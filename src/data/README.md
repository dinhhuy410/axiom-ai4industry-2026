# Data & Knowledge Base — Bình

**Người phụ trách:** Bình  
**Task:** AX-P0-02, AX-P1-02  
**Trạng thái:** BACKLOG_PENDING_CAPACITY — ownership theo Q3; chưa xác nhận capacity, tiến độ hoặc nghiệm thu.  
**Branch đề xuất:** `feat/data-ingestion`

## Mục tiêu P0 — skeleton kiểm chứng được

- [ ] Tạo seed fixture hợp lệ và manifest origin/license/version/checksum.
- [ ] Viết parser/cleaning skeleton; xuất chunk ID, nguồn và vị trí.
- [ ] Unit test khả năng dựng lại fixture và truy nguồn.

## Mục tiêu P1 — module thật trong RAG offline

- [ ] Hoàn thiện ingestion và chunk theo cấu trúc; bảo toàn bảng, log, mã lỗi.
- [ ] Xây dữ liệu/index đầu vào local có thể tái lập; phối hợp Đăng về tokenizer/index BM25.
- [ ] Chỉ đưa tài liệu có quyền sử dụng rõ vào KB; tách corpus tri thức khỏi dữ liệu eval.

## Interface và phụ thuộc

Input: tài liệu hợp lệ; output: Knowledge Chunk + provenance manifest và dữ liệu/index local cho Đăng. Dùng fixtures trước khi có public set.

## Definition of Done

- [ ] Build lại index/fixture từ cùng dữ liệu; có manifest đầy đủ, test lineage và bảng/log; review quyền sử dụng; PR + log.
- [ ] Hai reviewer độc lập tự chạy kiểm thử, ghi expected/actual và phản hồi; owner sửa blocker rồi retest.
- [ ] Ghi effort thực tế, lệnh chạy, link PR/commit, giới hạn còn lại và hướng dẫn bàn giao.
- [ ] Cuối phase góp ý kỹ thuật cho cả 4 phần việc khác.

## Review và effort

| Phase | Reviewer chính/phụ | Effort minh họa |
|---|---|---|
| P0 | Đăng, Hùng | 4h kỹ thuật + 1h review |
| P1 | Hùng, Tùng | 12h kỹ thuật + 3h review |

Deadline P0 23/11 và P1 28/11 trong kế hoạch cũ đã qua. Cần cập nhật tiến độ và chốt deadline mới theo capacity; mục tiêu baseline 03/12 là đề xuất, không phải cam kết. Checkpoint BTC theo thể lệ hiện có: 07–10/12/2026.

Nguồn: [Taskboard P0/P1](../../docs/AXIOM_P0_P1_TASKBOARD_2026-11-23.md), [Blueprint v0.7](../../docs/AXIOM_PROJECT_BLUEPRINT_v0.7.md), [Decision Log v0.8](../../docs/AXIOM_DECISIONS_v0.8.md).
