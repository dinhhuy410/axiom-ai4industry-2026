# Retrieval & BM25 — Đăng

**Người phụ trách:** Đăng  
**Task:** AX-P0-03, AX-P1-03  
**Trạng thái:** IN_REVIEW — PR #23 (T03), #24 (T08), #25 (T12) đang mở, xếp chồng; chưa ACCEPTED, chưa qua gate hai reviewer.  
**Branch:** `feat/bm25-retrieval` → `feat/t08-kb-retrieval` → `feat/t12-evidence-context`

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

Lịch hiện hành theo slide BTC tháng 12 (xem `docs/AXIOM_UPDATE_2026-12-10.md`): checkpoint 16/12/2026, thi đối kháng 18/12/2026, tối đa 90 giây/câu. Lịch P0/P1 tháng 11 chỉ còn là lịch sử.

Nguồn: [Taskboard P0/P1](../../docs/AXIOM_P0_P1_TASKBOARD_2026-11-23.md), [Blueprint v0.7](../../docs/AXIOM_PROJECT_BLUEPRINT_v0.7.md), [Decision Log v0.8](../../docs/AXIOM_DECISIONS_v0.8.md).

## T08 — Evidence adapter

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

### Backend và dependency hiện tại

- Backend thật: `Candidate` của Data/KB (Bình, PR #19, `src/data/kb_candidate`), KB dựng sẵn từ `Data-AI4I-Hackathon.pdf` của BTC (SHA-256 `2444f815…`). Dùng `BM25EvidenceRetriever(candidate=Candidate(...))`; adapter không reindex, không OCR.
- `from_json` chỉ còn là đường fixture cho unit test T03, không tự dò thư mục hay ingest dữ liệu.
- T09/T13 (Hùng, PR #21/#22) có trên nhánh riêng; `GroundedMCQAnswerer.answer(question, evidence)` nhận trực tiếp `selected_evidence` của T12.
- Không có relevance labels đã review; Recall@k, MRR và accuracy: **N/A**.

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

`retrieve(question, top_k, *, variants=None)` chọn variant theo lần gọi; `BM25EvidenceRetriever(..., variants=["stem_only"])` chọn theo instance. Mặc định cả hai variant (hành vi cũ). Thứ tự xen kẽ luôn là `stem_only` trước, bất kể thứ tự truyền vào.

Context result gồm `context`, `selected_evidence`, `omitted_evidence` và `metadata`. Header của mỗi block trong `context` chỉ gồm `source_id`, `chunk_id`, `pages` và `query_variants`, ví dụ `[Evidence {"chunk_id":"…","pages":[106],"query_variants":["stem_only"],"source_id":"…"}]`. Trang lấy từ `pdf_page`/`page`/`pdf_pages`/`pages` trong `source_span`/`source_references`, không suy đoán. Provenance đầy đủ (span từng từ, bbox, source references, lineage) **không đưa vào prompt** mà nằm trong `selected_evidence`/`omitted_evidence`. Trên KB thật, header cũ chứa toàn bộ span làm context dài gấp khoảng 40 lần text. Các chunk trùng theo `(source_id, chunk_id, text)` được gộp; trường `provenance` giữ nguyên toàn bộ các Evidence record đầu vào, bao gồm source spans dạng list/Mapping/null, source references và lineage fields. `query_variant_lineage` do adapter tạo được validate và bung thành các provenance records phẳng để cả hai variant có thể được đọc trực tiếp. Evidence bị bỏ do budget vẫn được trả trọn vẹn trong `omitted_evidence`.

Thứ tự Evidence/context là: `stem_only`, `stem_options`, variant khác theo tên; trong mỗi variant rank tăng dần, sau đó `source_id`, `chunk_id`, `text` để phá hòa. Với chunk được dedupe qua nhiều variants, vị trí của nhóm được xác định theo provenance đứng trước nhất trong thứ tự này. Provenance trong nhóm cũng được sắp ổn định theo variant/rank/identity, sau đó theo các trường lineage đã chuẩn hóa; raw score chỉ dùng phá hòa trong cùng variant, rank, identity và retriever, không so giữa variants hoặc retrievers.

Đầu vào phải là các Evidence phẳng. Nếu Evidence đã có key `provenance` (cấu trúc lồng hoặc kết quả context đã aggregate), builder từ chối bằng `ValueError`; không ghi đè hay tự đoán cách merge provenance lồng. Các trường lineage bổ sung phải có giá trị JSON-compatible để thứ tự provenance tái lập được. Chunk được thêm nguyên vẹn hoặc bị đưa vào `omitted_evidence` với `omission_reason=token_budget_exceeded`; nội dung không bị cắt âm thầm.

`metadata.evidence_status` là `unknown_quality` khi có Evidence được chọn và `no_evidence` khi không có; `metadata.no_evidence_reason` là `no_retrieval_results` (retrieve trả `[]`) hoặc `token_budget_exceeded` (budget loại hết), để downstream abstain. Không tự gán `weak_evidence` khi chưa có relevance labels đã review. Token count là số do injected counter trả về trên toàn bộ context đã render, kể cả header.

`token_budget` chỉ giới hạn khối evidence. Prompt cuối (system, câu hỏi, options, dự phòng generation/retry) do T13 dựng và tự fit vào `n_ctx` bằng tokenizer của model. Vì vậy truyền `selected_evidence` (không phải chuỗi `context`) cho `GroundedMCQAnswerer.answer(question, selected_evidence)`.

Unit tests dùng `test_whitespace_token_counter`, một stub đếm từ theo khoảng trắng để kiểm tra logic ngân sách; đây **không phải model tokenizer và không phải ước lượng token của model**. Khi tích hợp T09, caller phải inject tokenizer đúng model/cấu hình sử dụng.

### Kiểm thử

Unit tests (không cần KB):

```powershell
python -B -m unittest discover -s tests -v
```

Tích hợp KB thật: `tests/test_retrieval_kb_integration.py` chạy Candidate thật → `retrieve(Question v2)` → context → `GroundedMCQAnswerer` (LLM stub). Test tự tìm KB ở `AXIOM_KB_ROOT`, repo root hoặc `received_data/`; code Candidate ở `src/data` hoặc `AXIOM_KB_CODE`; T13 ở `src.inference` và manifest ở `AXIOM_MODEL_MANIFEST` hoặc `models/manifest.json`. Thiếu thành phần nào thì test skip kèm lý do; **skip không phải PASS**. Câu hỏi ở `tests/fixtures/kb_retrieval_questions.jsonl` (RS-485, Modbus, PROFIBUS; single/multi/true_false). Test chỉ kiểm provenance/hành vi, không kiểm đáp án.

```powershell
$env:AXIOM_KB_ROOT = 'received_data'
python -B -m unittest tests.test_retrieval_kb_integration -v
```

Benchmark chẩn đoán stem-only vs stem+options (overlap, trang, latency, kích thước context theo proxy ký tự; không có accuracy):

```powershell
python -B -m src.retrieval.variant_benchmark --kb-root received_data `
    --questions tests/fixtures/kb_retrieval_questions.jsonl --output benchmark_variants.json
```

### Giới hạn tích hợp T12

- Chuỗi T13 trong test dùng LLM stub, chưa chạy model GGUF thật; số token trong benchmark là proxy ký tự, không phải tokenizer Qwen.
- Runtime v2 (Huy, PR #26) chưa gọi trực tiếp retrieval trong test này; cần kiểm khi ghép runtime.
- Question validation bám theo Contract v2 handoff hiện có; attachments không rỗng hiện bị từ chối vì retrieval attachment chưa được hỗ trợ.
- Không có relevance labels; status chất lượng vẫn `unknown_quality`, và không báo Recall@k/MRR. Câu hỏi benchmark là câu tự viết hoặc DRAFT, không đại diện private set.
