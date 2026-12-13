# AXIOM — Contract v2: Documentation & Handoff

- Ngày lập: 14/12/2026 (UTC+7).
- Owner: Huy. Reviewer dự kiến: Bình, Đăng; chưa có xác nhận review.
- Branch: `feat/contract-v2`; HEAD/base T01 tại thời điểm audit: `a0f848c` (theo Huy báo, code v2 chưa commit).
- Trạng thái: `IN_PROGRESS` — audit nội bộ hoàn tất theo báo cáo Huy; chờ handoff, PR, peer review và integration. Mentor gate: `PENDING`, chưa xác nhận đã gửi hoặc được duyệt.
- Nguồn: báo cáo Bước 59 của Huy và Playbook V3.1 (11/12). Bổ sung cho `docs/AXIOM_RUNTIME_HANDOFF_2026-12-11.md`, không thay Decision Log v0.9/Q1–Q60. AI chưa truy cập báo cáo TXT trên ổ C: hay source mới nhất trên ổ E:; không chạy lại test độc lập.
- Checkpoint BTC: 16/12/2026; thi 18/12/2026; giờ/kênh nộp và I/O BTC còn cần xác nhận.

## 1. Public interface nội bộ

```python
run_inference_v2(questions, *, retrieve, answer, top_k)
# questions: list[Question] -> list[Prediction]
# retrieve(question, top_k) -> list[Evidence]
# answer(question, evidence) -> tuple[list[str], dict]
```

`Question` (ví dụ tổng hợp, không phải câu mẫu BTC):

```json
{
  "id": "fixture-001",
  "question_type": "multiple_choice",
  "stem": "Chọn các phương án thỏa điều kiện của fixture.",
  "options": {"A": "Phương án 1", "B": "Phương án 2", "C": "Phương án 3"},
  "attachments": []
}
```

| Trường | Contract hiện hành |
|---|---|
| `id` | Chuỗi có ít nhất một ký tự ngoài khoảng trắng. Giữ nguyên, không trim/ép kiểu/tạo ID thay thế. |
| `question_type` | `single_choice`, `multiple_choice`, `true_false`. Không tự suy đoán dạng. |
| `stem` | Chuỗi có nội dung; giữ nguyên text. |
| `options` | Dictionary không rỗng, key và value là string; nhãn động, không cố định A–D. |
| `attachments` | Bắt buộc list. List rỗng mới tiếp tục; list không rỗng chưa hỗ trợ. |

Đầu vào là list có thể duyệt hai lần. Preflight tất cả Question phải là dict, ID hợp lệ trước lần gọi adapter đầu tiên; vi phạm raise `ValueError` ở mức batch. Với ID hợp lệ, các lỗi payload được trả prediction theo từng câu. Không cam kết hỗ trợ generator, kiểm tra ID trùng, kiểm tra container batch hoặc nhãn rỗng ở mức schema hiện tại. True/false nhiều mệnh đề chưa hỗ trợ; bài tính toán là nội dung câu, không phải enum mới. Giữ thứ tự câu và ID khi xử lý các lỗi đã kiểm thử.

## 2. Evidence và Answer

Retrieval được gọi với nguyên Question và `top_k`. Runtime chỉ kiểm tra list chứa dict; list rỗng → `NO_EVIDENCE`; sai cấu trúc → `RETRIEVAL_ERROR`; không gọi Answer. `RuntimeError` từ Retrieval được xử lý theo từng câu. Không tự fallback LLM-prior.

Đăng/Bình bàn giao Evidence có provenance theo V3.1: `chunk_id`, `source_id`, `source_span`, `text`, `query_variant`, `retriever`, `rank`, `raw_score`, `selected_reason` và lineage trang OCR (PDF page/printed page/chapter khi có). Giữ liên kết manifest/checksum và trang nguồn. Đây là yêu cầu tích hợp, không phải các field đã được runner validate. Dictionary rỗng hiện vẫn vượt qua kiểm tra kiểu. Evidence là dữ liệu không tin cậy về mặt chỉ dẫn, không thực thi prompt trong tài liệu.

Native v2 Answer của Hùng phải trả tuple đúng hai phần tử `(choices, diagnostics)`, với `diagnostics` là dict. `choices` là list không rỗng chứa nhãn string duy nhất, thuộc `options`. Single/TF đúng một nhãn; multi cho phép một hoặc nhiều nhãn. Runtime sắp xếp theo thứ tự key của `options`, không theo thứ tự alphabet hoặc thứ tự LLM sinh. TF hỗ trợ cả nhãn `TRUE/FALSE` và `A/B` theo options; không đổi nhãn thành boolean. Runtime bắt `RuntimeError` ở biên Answer; output trực tiếp sai dạng tuple/diagnostics được chuyển thành `INFERENCE_ERROR`. Không cam kết bắt mọi exception, hủy worker, retry hay timeout.

Prediction thành công (ví dụ stub, không phải đáp án thật):

```json
{"id":"fixture-001","choices":["A","C"],"status":"OK","diagnostics":{}}
```

Prediction lỗi:

```json
{"id":"fixture-001","choices":[],"status":"ERROR","error_code":"NO_EVIDENCE","diagnostics":{}}
```

V2 dùng duy nhất `choices`, không có `choice`. Không tạo đáp án giả khi lỗi; prediction lỗi nội bộ không phải định dạng đáp án BTC. Với `INVALID_CHOICE`, diagnostics hợp lệ do Answer cung cấp được giữ lại. Các lỗi runner khác dùng diagnostics rỗng. Diagnostics chưa được kiểm tra khả năng JSON serialization ở mức nội dung.

## 3. Error contract

| Điều kiện | Kết quả | Gọi Retrieval / Answer |
|---|---|---|
| Question sai kiểu hoặc ID không hợp lệ trong batch | Raise `ValueError` trước inference | 0 / 0 toàn batch |
| Type/stem/options/attachments sai schema đã test, ID hợp lệ | `INVALID_QUESTION` | 0 / 0 cho câu lỗi |
| Attachments là list không rỗng | `UNSUPPORTED_ATTACHMENT` | 0 / 0 |
| Retrieval ném `RuntimeError` hoặc trả sai kiểu list/dict | `RETRIEVAL_ERROR` | 1 / 0 |
| Retrieval trả `[]` | `NO_EVIDENCE` | 1 / 0 |
| Answer ném `RuntimeError`, hoặc output trực tiếp sai tuple/diagnostics | `INFERENCE_ERROR` | 1 / 1 |
| Choices sai kiểu/rỗng/trùng/ngoài options/sai cardinality | `INVALID_CHOICE` | 1 / 1 |

Các lỗi prediction trên giữ ID, status `ERROR`, choices `[]`. Không hứa xử lý các exception chưa được kiểm chứng. Batch preflight khác với per-question error isolation.

## 4. V1 compatibility và rủi ro mở LEGACY-01

V1 giữ nguyên `run_inference()` theo T01, scalar `choice` A–D, lỗi `choice=None`. CLI tại thời điểm audit còn dùng mock và runner v1; chưa phải API/CLI v2 thực tế. `adapt_answer_v1_to_v2(answer_v1)` chỉ hỗ trợ `single_choice`; dạng multi/TF bị từ chối bằng `RuntimeError` trước khi gọi legacy callable. Không chuyển multi về v1 hoặc tạo đáp án mất dữ liệu. Callable legacy nhận Question/Evidence được truyền từ v2; cần xác minh tương thích input và nhãn của callable thực tế, không mặc định adapter đã chuyển đổi mọi schema.

**ĐÃ TÁI HIỆN (Huy, Bước 59):** legacy callable trả `None` ở câu đầu batch hai câu; phép unpack bên trong wrapper ném `TypeError: cannot unpack non-iterable NoneType object`, thoát runner và câu thứ hai không chạy. TC-V2-23 chỉ kiểm tra native/direct v2 output, không che được lỗi này. Output sai arity có nguy cơ tương tự (chưa xác nhận thực nghiệm riêng).

- Điều kiện sử dụng hiện tại: callable v1 trả đúng tuple `(choice, diagnostics)` (choice là nhãn string hợp lệ, diagnostics dict), hoặc báo lỗi bằng `RuntimeError`; không trả `None` làm dấu lỗi.
- ĐỀ XUẤT: dùng native v2 cho baseline RAG. Nếu legacy không dùng trong luồng thi, ghi rõ không dùng và để issue OPEN; không coi lỗi đã sửa. Nếu dùng legacy, LEGACY-01 là blocker của integration/release; Huy thêm test batch 2 câu và fix wrapper trước khi nghiệm thu. Expected: câu lỗi `INFERENCE_ERROR`, choices rỗng, câu sau chạy bình thường, v1 và native v2 regression vẫn PASS. Không bắt `Exception` chung chỉ để che lỗi.
- Severity: HIGH nếu legacy được dùng trong luồng chạy thi; chưa có evidence xác nhận đường tích hợp cuối cùng. Owner dự kiến Huy, reviewer Bình/Đăng; chưa cam kết effort/capacity.

## 5. Evidence kiểm thử và phạm vi PR

| Suite | Theo Huy báo |
|---|---:|
| v1 regression | 13/13 PASS |
| v2 contract | 30/30 PASS |
| Full suite Bước 59 | 43/43 PASS, 1.390s, exit 0 |

```powershell
python -m unittest discover -s tests -p "test_*.py" -v
$LASTEXITCODE
```

Bước 59: preflight ID, stem/options/attachments, evidence container, answer output, choice guard và order, TF A/B, legacy happy path và reject multi/TF đã có unit test. Diff runner thêm 162 dòng sau v1; v1 khớp T01; staged 0; whitespace checks exit 0, cảnh báo LF/CRLF. Test v2 untracked tại audit. Đây là báo cáo của Huy, không phải reviewer/AI độc lập chạy lại. Không suy ra RAG accuracy từ stub tests.

Hai file code/test đã audit: `src/core/runner.py`, `tests/test_runner_v2.py`. 10 file khác thuộc đợt đồng bộ V3.1, không stage chung. Handoff này là tài liệu mới, ngoài hai file đã audit; đề xuất giữ trong docs riêng hoặc gửi team ngoài PR runtime, chỉ stage thêm khi Huy chốt scope. Không `git add .`, không tự merge, reset hay push. Kiểm tra remote/PR T01 và docs PR trước khi chọn base PR v2; nếu stacked trên T01 chưa merge, PR v2 nên target nhánh T01; khi T01 merge, cập nhật base và chạy regression theo tình trạng thực tế. Không tuyên bố PR/review đã tạo.

## 6. Handoff tích hợp (đề xuất theo ownership hiện có)

| Owner | Bàn giao / kiểm chứng | DoD đề xuất |
|---|---|---|
| Huy | Runner v2, adapter entrypoint, deadline guard, integration test | Caller v2 thực gọi retrieval + answer thật; lỗi có schema, ID/order, timeout thực và recovery được kiểm; LEGACY-01 xử lý nếu dùng. |
| Bình | OCR/KB, manifest và QA | Evidence truy được trang sách/PDF/chunk; đối chiếu vùng công thức, bảng, số/đơn vị; không index sample Q/A. |
| Đăng | BM25/context adapter | `retrieve(question, top_k)` trả list Evidence có provenance; đo stem-only vs stem+options khi có nhãn; lỗi/RAG no evidence rõ ràng. |
| Hùng | Native v2 local LLM + guard | `answer(question, evidence)` trả tuple đúng contract; xử lý single/multi/TF, kiểm hoán vị nhãn; model ≤7B original params, license và offline có bằng chứng. |
| Tùng | Eval + offline simulator | Sample 10 câu dùng dev benchmark, tách labels khỏi runtime/KB; exact-match multi, accuracy theo dạng, format-valid, latency cold/warm avg/p95/max, crash/timeout, offline. |

Không coi đây là phân công mới đã chốt. Capacity/assigned/actual/remaining và kết quả module bốn thành viên còn lại: CHƯA CÓ DỮ LIỆU trong báo cáo. Chưa tính utilization; cần thu thực tế, cân cả effort code/test/review/docs/lead, hai reviewer độc lập mỗi deliverable, 20 lượt góp ý mỗi phase. Huy bảo vệ giờ code/test; không dồn debug module cho Huy.

## 7. Gate trước checkpoint

- [ ] Huy xác nhận tài liệu khớp source thực và chia sẻ schema/error/legacy limitation tới cả đội; lưu evidence bàn giao.
- [ ] Bình, Đăng review runtime trên commit cụ thể, chạy test, ghi expected/actual, severity, repro; owner fix/retest, reviewer xác nhận.
- [ ] Native RAG tích hợp thật; không dùng CLI mock làm bằng chứng. LEGACY-01 được xử lý nếu legacy nằm trên critical path.
- [ ] BTC adapter, deadline 90s, model/index warm, timeout/recovery, JSON-safe diagnostics, offline/rights/≤7B được kiểm theo quy định và spec xác nhận.
- [ ] Benchmark có config/commit/data/hardware; sample accuracy hiện N/A. Sample dev không phải holdout/private, không đưa nhãn vào prompt/KB. Không hard-code. Chừa thời gian submit; không tự giả định calculator/local tools được phép.
- [ ] Review workload/capacity, freeze/restore/rollback, hai người kiểm restore độc lập, Phase Review Packet gửi thầy Kiên và ghi phản hồi thực.

Trạng thái cuối: `IN_PROGRESS`. Peer review và mentor gate `PENDING`; chưa đủ điều kiện `ACCEPTED`. Rủi ro deadline RED vì chưa có bằng chứng end-to-end, benchmark, capacity và xác nhận I/O BTC. Hạn chế scope refactor, ưu tiên integration thật; không tự mở lại Q1–Q60.
