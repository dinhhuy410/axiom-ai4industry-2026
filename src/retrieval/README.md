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

`source_id`, `chunk_id`, `text` phải là chuỗi không rỗng; `source_span` là metadata tùy chọn dạng Mapping, list hoặc null, được chuyển nguyên trạng; thiếu thì trả `null`. Metadata bắt buộc thiếu/sai sẽ bị từ chối bằng `ValueError`; adapter không tự tạo nguồn hoặc vị trí. Cặp `(source_id, chunk_id)` phải duy nhất để truy ngược không mơ hồ.

Public interface là `retrieve(question, top_k)`, nhận nguyên Question mapping theo Contract v2. Kết quả gồm các trường T03 cùng `query_variant` chính thức (`stem_only` hoặc `stem_options`) và `search_query`. `top_k` là giới hạn tổng số Evidence duy nhất sau khi truy vấn cả hai variants; kết quả được lấy luân phiên theo rank (rank 1 của `stem_only`, rank 1 của `stem_options`, rank 2 của `stem_only`, ...). Identity dedup là `(source_id, chunk_id, text)`. Khi chunk xuất hiện trong cả hai variants, record đầu tiên làm đại diện và `query_variant_lineage` giữ đầy đủ các record truy xuất; không so raw score giữa variants. Tên trường này do adapter quản lý; Candidate trả sẵn trường trùng tên sẽ bị từ chối rõ ràng để tránh ghi đè dữ liệu.

Ví dụ dùng fixture tổng hợp (không phải KB thật, không có tài liệu tải về):

```python
from src.retrieval.evidence import BM25EvidenceRetriever

retriever = BM25EvidenceRetriever.from_json("tests/fixtures/retrieval_evidence_chunks.json")
question = {
    "id": "q1", "question_type": "single_choice",
    "stem": "gateway ERR-1042", "options": {"A": "...", "B": "..."},
    "attachments": [],
}
evidence = retriever.retrieve(question, top_k=3)
```

Kiểm thử: `python -m unittest discover -s tests -v`.

### Dependency và giới hạn hiện tại

- T03 có BM25 local và fixture schema ba trường; T08 adapter có thể kiểm thử độc lập với fixture trên.
- T07 chưa có trong repository: `src/data` chỉ có README, không có chunk builder, manifest hay corpus. GitHub Issue #8 đang ở trạng thái `BACKLOG`, chờ T02. Issue #9 T08 ghi T07 là dependency chưa nghiệm thu.
- Vì thiếu T07, `from_json` chỉ đọc danh sách chunk fixture do caller chỉ định. Không có tự dò thư mục/index, ingest dữ liệu, hoặc xác nhận license. **Chưa tích hợp và chưa nghiệm thu trên Knowledge Base thật.**
- Không có relevance labels đã review; Recall@k, MRR và accuracy: **N/A**.
- T09 và Question/Evidence runtime contracts chưa được triển khai trong repo. Adapter dùng schema minh họa trong Blueprint, nên compatibility runtime vẫn cần kiểm tra khi các interface đó có thật.

## T12 — Query variants và Evidence Context

T12 bổ sung hai thành phần độc lập trong `src/retrieval/`:

- `build_query_variants(question)` trong `query_variants.py` nhận Question mapping theo Contract v2: `id`, `question_type`, `stem`, `options`, `attachments`. Chỉ chấp nhận `single_choice`, `multiple_choice`, `true_false`; không suy luận loại câu hỏi. Options phải là mapping không rỗng với string labels/string values. Nội dung option được xếp theo label ổn định, nhưng label và tiêu đề cấu trúc không đưa vào query vì chúng có thể tạo token phổ biến không liên quan (ví dụ label `A`). Nội dung stem/options được giữ nguyên; hai kết quả là `stem_only` và `stem_options`.
- `build_evidence_context(evidence, *, token_budget, token_counter)` trong `context.py` nhận Evidence records dạng mapping. `token_counter` là dependency bắt buộc do caller inject. T12 không tự chọn hoặc giả định tokenizer của model.

Ví dụ nối với T08:

```python
from src.retrieval.context import build_evidence_context
from src.retrieval.evidence import BM25EvidenceRetriever

question = {
    "id": "q1", "question_type": "single_choice",
    "stem": "Question text", "options": {"A": "...", "B": "..."},
    "attachments": [],
}
retriever = BM25EvidenceRetriever.from_json("local_chunks.json")
records = retriever.retrieve(question, top_k=5)
context_result = build_evidence_context(
    records,
    token_budget=2048,
    token_counter=model_token_counter,  # callback str -> int do caller cung cấp
)
```

Context result gồm `context`, `selected_evidence`, `omitted_evidence` và `metadata`. Các chunk trùng theo `(source_id, chunk_id, text)` được gộp; trường `provenance` giữ nguyên toàn bộ các Evidence record đầu vào, bao gồm source spans dạng list/Mapping/null, source references và lineage fields. `query_variant_lineage` do adapter tạo được validate và bung thành các provenance records phẳng để cả hai variant có thể được đọc trực tiếp. Evidence bị bỏ do budget vẫn được trả trọn vẹn trong `omitted_evidence`.

Thứ tự Evidence/context là: `stem_only`, `stem_options`, variant khác theo tên; trong mỗi variant rank tăng dần, sau đó `source_id`, `chunk_id`, `text` để phá hòa. Với chunk được dedupe qua nhiều variants, vị trí của nhóm được xác định theo provenance đứng trước nhất trong thứ tự này. Provenance trong nhóm cũng được sắp ổn định theo variant/rank/identity, sau đó theo các trường lineage đã chuẩn hóa; raw score chỉ dùng phá hòa trong cùng variant, rank, identity và retriever, không so giữa variants hoặc retrievers.

Đầu vào phải là các Evidence phẳng. Nếu Evidence đã có key `provenance` (cấu trúc lồng hoặc kết quả context đã aggregate), builder từ chối bằng `ValueError`; không ghi đè hay tự đoán cách merge provenance lồng. Các trường lineage bổ sung phải có giá trị JSON-compatible để thứ tự provenance tái lập được. Chunk được thêm nguyên vẹn hoặc bị đưa vào `omitted_evidence` với `omission_reason=token_budget_exceeded`; nội dung không bị cắt âm thầm.

`metadata.evidence_status` là `no_evidence` khi input rỗng và `unknown_quality` khi có Evidence. Không tự gán `weak_evidence` khi chưa có relevance labels đã review. Token count là số do injected counter trả về trên toàn bộ context đã render, kể cả metadata header.

Unit tests dùng `test_whitespace_token_counter`, một stub đếm từ theo khoảng trắng để kiểm tra logic ngân sách; đây **không phải model tokenizer và không phải ước lượng token của model**. Khi tích hợp T09, caller phải inject tokenizer đúng model/cấu hình sử dụng.

Chạy tests trên Windows:

```powershell
python -m unittest discover -s tests -v
```

### Giới hạn tích hợp T12

- Candidate injection cho phép kiểm tra adapter độc lập bằng stub, còn fixture path dùng BM25 T03. Các test này chưa chứng minh tích hợp với Knowledge Base thật.
- T08/T09 và Runtime v2 chưa được xác nhận nghiệm thu; cần kiểm tra API/error handling khi các module đó được ghép thực tế.
- Question validation bám theo Contract v2 handoff hiện có; attachments không rỗng hiện bị từ chối vì retrieval attachment chưa được hỗ trợ.
- Không có relevance labels; status chất lượng vẫn `unknown_quality`, và không báo Recall@k/MRR.
