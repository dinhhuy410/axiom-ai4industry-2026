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

## T08 — Evidence adapter (chuẩn bị, chưa tích hợp KB thật)

`src/retrieval/evidence.py` cung cấp `BM25EvidenceRetriever` làm adapter giữa BM25 T03 và dạng Evidence nội bộ được minh họa trong Blueprint. Input hiện dùng đúng các trường T03 đã hỗ trợ:

```json
{"source_id": "...", "chunk_id": "...", "text": "...", "source_span": {"section": "..."}}
```

`source_id`, `chunk_id`, `text` phải là chuỗi không rỗng; `source_span` là metadata tùy chọn được chuyển nguyên trạng, thiếu thì trả `null`. Metadata bắt buộc thiếu/sai sẽ bị từ chối bằng `ValueError`; adapter không tự tạo nguồn hoặc vị trí. Cặp `(source_id, chunk_id)` phải duy nhất để truy ngược không mơ hồ.

Kết quả `retrieve(query, top_k)` gồm `source_id`, `chunk_id`, `source_span`, `text`, `retriever="bm25"`, `rank`, `raw_score` và `selected_reason="ranked_top_k"`. `query_variant` được lược bỏ vì chưa có query-variant interface và đây là T12. Schema Blueprint còn tạm thời; cần đối chiếu lại với contract runtime thực tế khi contract được triển khai.

Ví dụ dùng fixture tổng hợp (không phải KB thật, không có tài liệu tải về):

```python
from src.retrieval.evidence import BM25EvidenceRetriever

retriever = BM25EvidenceRetriever.from_json("tests/fixtures/retrieval_evidence_chunks.json")
evidence = retriever.retrieve("gateway ERR-1042", top_k=3)
```

Kiểm thử: `python -m unittest discover -s tests -v`.

### Dependency và giới hạn hiện tại

- T03 có BM25 local và fixture schema ba trường; T08 adapter có thể kiểm thử độc lập với fixture trên.
- T07 chưa có trong repository: `src/data` chỉ có README, không có chunk builder, manifest hay corpus. GitHub Issue #8 đang ở trạng thái `BACKLOG`, chờ T02. Issue #9 T08 ghi T07 là dependency chưa nghiệm thu.
- Vì thiếu T07, `from_json` chỉ đọc danh sách chunk fixture do caller chỉ định. Không có tự dò thư mục/index, ingest dữ liệu, hoặc xác nhận license. **Chưa tích hợp và chưa nghiệm thu trên Knowledge Base thật.**
- Không có relevance labels đã review; Recall@k, MRR và accuracy: **N/A**.
- T09 và Question/Evidence runtime contracts chưa được triển khai trong repo. Adapter dùng schema minh họa trong Blueprint, nên compatibility runtime vẫn cần kiểm tra khi các interface đó có thật.
