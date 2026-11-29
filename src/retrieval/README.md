# Retrieval & BM25 — Đăng

**Người phụ trách:** Đăng  
**Task:** AX-P0-03, AX-P1-03  
**Trạng thái:** BACKLOG_PENDING_CAPACITY — ownership theo Q3; chưa xác nhận capacity, tiến độ hoặc nghiệm thu.  
**Branch đề xuất:** `feat/bm25-retrieval`

## Mục tiêu P0 — skeleton kiểm chứng được

- [ ] Viết skeleton BM25 local trên fixture; trả top-k với source/chunk/rank.
- [ ] Kiểm tokenizer tiếng Việt/Anh, IP, hex và mã lỗi.
- [ ] Thống nhất Evidence Contract với Bình và Huy.

## Mục tiêu P1 — module thật trong RAG offline

- [ ] Hoàn thiện BM25 baseline, query stem-only và stem+options có cấu hình tái lập.
- [ ] Trả source/chunk/vị trí/query variant/rank/raw score; không so raw score giữa retriever khác nhau.
- [ ] Phối hợp Hùng context packing; đo Recall@k/MRR khi có nhãn relevance. Dense/hybrid/rerank chỉ thử sau baseline nếu đủ capacity.

## Interface và phụ thuộc

Input: Question + local index; output: retrieve(question, top_k) -> danh sách Evidence. Có thể code bằng fixture, không chờ full KB.

## Definition of Done

- [ ] BM25 chạy local, token test và evidence traceability; query variants tái lập; chỉ báo retrieval metrics có nhãn; PR + log.
- [ ] Hai reviewer độc lập tự chạy kiểm thử, ghi expected/actual và phản hồi; owner sửa blocker rồi retest.
- [ ] Ghi effort thực tế, lệnh chạy, link PR/commit, giới hạn còn lại và hướng dẫn bàn giao.
- [ ] Cuối phase góp ý kỹ thuật cho cả 4 phần việc khác.

## Review và effort

| Phase | Reviewer chính/phụ | Effort minh họa |
|---|---|---|
| P0 | Hùng, Tùng | 4h kỹ thuật + 1h review |
| P1 | Tùng, Huy | 12h kỹ thuật + 3h review |

Deadline P0 23/11 và P1 28/11 trong kế hoạch cũ đã qua. Cần cập nhật tiến độ và chốt deadline mới theo capacity; mục tiêu baseline 03/12 là đề xuất, không phải cam kết. Checkpoint BTC theo thể lệ hiện có: 07–10/12/2026.

Nguồn: [Taskboard P0/P1](../../docs/AXIOM_P0_P1_TASKBOARD_2026-11-23.md), [Blueprint v0.7](../../docs/AXIOM_PROJECT_BLUEPRINT_v0.7.md), [Decision Log v0.8](../../docs/AXIOM_DECISIONS_v0.8.md).
