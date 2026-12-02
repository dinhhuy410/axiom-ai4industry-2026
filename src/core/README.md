# Core Runtime & Integration — Huy

## Mục đích và trạng thái

Huy phụ trách T01 (AX-P0-01) trên nhánh `feat/t01-core-runtime`. Baseline P0 chạy MCQ đầu-cuối bằng mock để các thành viên có thể phát triển và kiểm thử adapter độc lập. Các gate kỹ thuật đến G09.2 đã PASS. Issue đang mở, chờ review độc lập của Bình và Đăng. [Issue #2 — T01](https://github.com/dinhhuy410/axiom-ai4industry-2026/issues/2)

## Kiến trúc

`Question JSON → CLI validation → run_inference → retrieve → Evidence → answer → Prediction JSON`

CLI đọc toàn bộ mảng UTF-8, kiểm tra cấu trúc từng phần tử rồi mới gọi runner. Runner duyệt theo thứ tự đầu vào và trả danh sách Prediction. CLI ghi danh sách này ra file UTF-8. Trong P0, CLI chọn hai adapter mock với `top_k=1`. Mục tiêu P1 (AX-P1-01) là ghép ingestion/index, BM25, LLM local và evaluation qua cùng interface.

## Question

| Trường bắt buộc | Kiểu và ý nghĩa |
|---|---|
| `id` | `str` — định danh, giữ nguyên cả Unicode khi xuất Prediction |
| `stem` | `str` — nội dung câu hỏi |
| `options` | `dict[str, str]` — đúng bốn nhãn A/B/C/D, thứ tự khai báo tùy ý |
| `attachments` | `list` — dùng `[]` cho câu hỏi văn bản |

Ví dụ file input gồm một Question:

```json
[{
  "id": "q003",
  "stem": "Thiết bị nào chuyển tiếp khung Ethernet?",
  "options": {"A": "Switch", "B": "Monitor", "C": "Keyboard", "D": "Printer"},
  "attachments": []
}]
```

CLI từ chối **cả batch** nếu root sai kiểu mảng, phần tử sai kiểu object, thiếu hoặc sai kiểu `id`, `stem`, `attachments`, hoặc có giá trị ngoài kiểu chuỗi trong một `options` dạng object. Lỗi của phần tử có chỉ số bắt đầu từ 0. CLI dừng trước runner và trước khi tạo hoặc ghi đè output.

Runner xử lý **theo từng Question** khi danh sách attachment có phần tử, hoặc khi `options` thiếu, sai kiểu dictionary hay sai tập nhãn. Khi gọi bằng Python trực tiếp, bên gọi chịu trách nhiệm kiểm tra cấu trúc mà CLI thường kiểm tra.

## Evidence

Mỗi phần tử của danh sách retrieval mô tả một chunk ứng viên. Ví dụ dưới đây là Evidence do mock trả cho Question Ethernet ở trên.

```json
{
  "chunk_id": "mock-facts:ethernet",
  "source_id": "mock-facts",
  "source_span": {"section": "ethernet", "offset": null},
  "text": "Switch chuyển tiếp khung Ethernet.",
  "query_variant": "stem_only",
  "retriever": "mock",
  "rank": 1,
  "raw_score": 1.0,
  "selected_reason": "keyword_match"
}
```

| Trường | Ý nghĩa khi tích hợp |
|---|---|
| `chunk_id` | Chuỗi định danh đoạn để truy vết Evidence đã dùng |
| `source_id` | Chuỗi định danh nguồn chứa đoạn, dùng để đối chiếu provenance |
| `source_span` | Vị trí trong nguồn, gồm `section` và `offset` khi có. Mock dùng `null` cho offset |
| `text` | Nội dung đoạn được chuyển cho answerer |
| `query_variant` | Tên biến thể truy vấn tạo kết quả, ví dụ `stem_only` |
| `retriever` | Tên cơ chế truy xuất |
| `rank` | Thứ hạng nguyên trong lần truy xuất, bắt đầu từ 1 |
| `raw_score` | Điểm số thô theo retriever và cấu hình. Chỉ so trong cùng cơ chế chấm và cấu hình. Điểm này không biểu thị xác suất đáp án đúng |
| `selected_reason` | Lý do chọn đoạn để đưa vào context |

## Interface và cách truyền adapter

```python
def retrieve(question, top_k): ...
def answer(question, evidence): ...
def run_inference(questions, *, retrieve, answer, top_k): ...
```

- `retrieve` nhận Question và giới hạn số đoạn, trả `list[Evidence]` theo thứ hạng hoặc `[]` khi không tìm thấy đoạn. Adapter chịu trách nhiệm về metadata và nội dung từng đoạn.
- `answer` nhận chính Question và danh sách Evidence do retriever trả, trả tuple `(choice, diagnostics)`. Choice hợp lệ là chuỗi A/B/C/D. Dùng dictionary có thể ghi JSON cho diagnostics. Mock tìm nội dung phương án trong Evidence, yêu cầu đúng một phương án khớp và trả `evidence_ids` khi thành công.
- `run_inference` nhận hai callable qua keyword và trả `list[Prediction]`. Có thể thay riêng một adapter để kiểm thử tích hợp. Ví dụ chạy từ thư mục gốc:

```python
import json
from pathlib import Path

from src.core.mock_adapters import mock_answer, mock_retrieve
from src.core.runner import run_inference

questions = json.loads(Path("tests/fixtures/mock_questions.json").read_text(encoding="utf-8"))
predictions = run_inference(questions, retrieve=mock_retrieve, answer=mock_answer, top_k=1)
```

## Prediction và thứ tự xử lý lỗi

Mỗi Question đã xử lý nhận một Prediction cùng ID và cùng vị trí trong batch. Khi thành công, runner giữ nguyên choice và diagnostics từ answerer. Khi lỗi, `choice` là `null` trong JSON (`None` trong Python). Ví dụ hai bản ghi:

```json
[
  {"id": "q001", "choice": "A", "status": "OK", "diagnostics": {}},
  {"id": "q002", "choice": null, "status": "ERROR", "error_code": "NO_EVIDENCE", "diagnostics": {}}
]
```

Runner xét các điều kiện theo thứ tự dưới đây. Điều kiện đầu tiên thỏa tạo Prediction `ERROR`, sau đó runner tiếp tục với Question kế tiếp.

| Thứ tự | Error code | Điều kiện |
|---|---|---|
| 1 | `UNSUPPORTED_ATTACHMENT` | Danh sách attachment có phần tử. Dừng trước retrieval |
| 2 | `INVALID_QUESTION` | `options` thiếu, sai kiểu dictionary hoặc tập khóa khác A/B/C/D. Dừng trước retrieval |
| 3 | `NO_EVIDENCE` | Retriever trả `[]`. Dừng trước inference |
| 4 | `INFERENCE_ERROR` | Lời gọi `answer(question, evidence)` phát sinh `RuntimeError` |
| 5 | `INVALID_CHOICE` | Choice do answerer trả về nằm ngoài bốn nhãn chính xác A/B/C/D |

Bốn lỗi đầu có `diagnostics={}`. Với `INVALID_CHOICE`, runner giữ diagnostics của answerer. Prediction `OK` không có trường `error_code`.

## CLI và cách tái lập

Chạy PowerShell từ thư mục gốc repository, dùng Python trong virtual environment của dự án:

```powershell
.\.venv\Scripts\python.exe -m src.core.cli --mode mock --input tests/fixtures/mock_questions.json --output "$env:TEMP\axiom-predictions.mock.json"
$LASTEXITCODE
Get-Content -Raw -Encoding utf8 "$env:TEMP\axiom-predictions.mock.json" | ConvertFrom-Json | Format-Table id, choice, status, error_code
```

| Exit | Ý nghĩa |
|---|---|
| 0 | Đã ghi danh sách Prediction, tất cả có status `OK` |
| 1 | Đã ghi đủ Prediction và có ít nhất một `ERROR` trong batch đã xử lý |
| 2 | Lỗi arguments, đọc input, giải mã UTF-8, parse JSON hoặc kiểm tra cấu trúc tối thiểu tại CLI. Xem stderr |

Với fixture trên, thứ tự mong đợi là `q003/A`, `q001/B`, `q-điện-004/C`, `q002/D`, cả bốn đều `OK`. Bảng exit mô tả các đường xử lý đã định nghĩa. Ngoại lệ chưa xử lý cũng có thể làm tiến trình kết thúc khác 0. Khi đó cần kiểm tra stderr và file output.

## Kiểm thử

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v
$LASTEXITCODE
```

Suite gồm **13 test method**. Tám method gọi public interface của runner. Năm method chạy CLI bằng subprocess thật.

| Test method | Hành vi được kiểm tra |
|---|---|
| `test_single_question_returns_valid_prediction` | Một Question tạo Prediction hợp lệ |
| `test_batch_preserves_question_order_and_predictions` | Bốn câu giữ số lượng, ID, thứ tự, choice và diagnostics |
| `test_predictions_reflect_retrieved_evidence` | Answerer nhận đúng cặp Question/Evidence, trả choice và ID đoạn tương ứng |
| `test_invalid_choice_returns_error_prediction` | Choice E cho `INVALID_CHOICE` |
| `test_batch_continues_after_inference_failure` | Câu giữa gặp `RuntimeError`, hai câu kề vẫn có kết quả |
| `test_unsupported_attachment_returns_error_prediction` | Attachment bị từ chối trước hai adapter |
| `test_missing_option_returns_invalid_question_error` | Thiếu D bị từ chối trước hai adapter |
| `test_empty_evidence_returns_no_evidence_error` | Evidence rỗng tạo lỗi trước inference |
| `test_mock_cli_preserves_unicode_ids_order_and_choices` | Fixture bốn câu giữ ID Unicode, thứ tự và choice trong JSON |
| `test_mock_cli_is_independent_of_ids_and_option_positions` | Đổi ID, thứ tự câu và vị trí phương án vẫn chọn đúng nội dung |
| `test_mock_cli_returns_exit_two_for_unreadable_or_invalid_json_input` | Ba subTest cho JSON sai, file thiếu và UTF-8 lỗi, đều exit 2 |
| `test_mock_cli_returns_exit_one_and_preserves_partial_batch_predictions` | Batch có `NO_EVIDENCE` ở giữa, exit 1 và ghi đủ ba Prediction |
| `test_mock_cli_rejects_structurally_invalid_questions` | Sáu subTest cho Question null, thiếu ID, thiếu attachments, stem null, attachments null và option value null |

Các subTest là các ca dữ liệu bên trong một method. Unittest đếm mỗi method một lần.

## Bàn giao tích hợp

| Owner | Điểm tích hợp và cách đối chiếu |
|---|---|
| **Huy — Core Runtime** | Điều phối runner/CLI, giữ ID và thứ tự. Chạy suite và fixture đầu-cuối khi ghép adapter |
| **Bình — ingestion** | Cung cấp metadata để từ `chunk_id`, `source_id`, `source_span` truy ngược về đoạn tài liệu và manifest nguồn |
| **Đăng — retrieval** | Cài `retrieve(question, top_k)` trả danh sách Evidence theo hạng, gồm provenance và score. Dùng `[]` khi rỗng |
| **Hùng — inference** | Cài `answer(question, evidence)` trả tuple choice và diagnostics. Đối chiếu choice với options của chính Question |
| **Tùng — evaluation** | Đọc danh sách theo thứ tự, đối chiếu ID, status và error_code. Với batch exit 1 vẫn thu đủ Prediction và thống kê lỗi |

## Giới hạn và phạm vi tuân thủ

Mock dùng bốn fact tổng hợp về Ethernet, IPv4, PLC và Modbus, chỉ phục vụ kiểm tra contract. Core Runtime P0 chưa tích hợp KB thật, BM25 hay LLM. Mock mode không dùng để nộp thi hoặc lấy mock facts làm đáp án thi. Accuracy trên dữ liệu thi chưa được xác minh. Schema hiện tại dùng nội bộ. Khi có schema chính thức của BTC, P1 cần adapter xuất riêng.

P0 chưa có timeout, retry, cô lập đầy đủ lỗi retrieval hoặc cơ chế xử lý đầy đủ lỗi ghi output. Runner chỉ bắt `RuntimeError` ngay tại lời gọi answer. ID trùng lặp, chi tiết payload attachment và tính hợp lý về ngữ nghĩa chưa được kiểm tra. G09-02 (code trùng lặp) đã hoãn, không chặn bàn giao. Mục tiêu P1 gồm chạy RAG offline với model ≤7B, kiểm thử thiếu index/model, timeout và batch dở.

## Review và effort

| Gate | Trạng thái |
|---|---|
| AI technical gates đến G09.2 | PASS. G09-01 đã đóng |
| Review tài liệu S10 của AI-Huy | PENDING |
| Bình / Đăng — hai reviewer độc lập P0 | PENDING / PENDING |
| Thầy Kiên — mentor gate P0 | PENDING |
| Actual human effort | CHƯA CÓ DỮ LIỆU. Ngân sách kỹ thuật T01 theo Issue #2 là 3 giờ |

Mỗi reviewer tự chạy suite và CLI, ghi expected/actual và blocker để Huy sửa rồi retest. Bàn giao nghiệm thu còn cần PR/commit, log, effort thực tế và góp ý cuối phase cho bốn đồng đội. Kế hoạch P1 nêu Đăng và Hùng làm reviewer. Issue #2 ghi 30/11/2026 là hạn T01 đề xuất. Mốc checkpoint trong kế hoạch là 07–10/12/2026.

Tham chiếu: [Taskboard P0/P1](../../docs/AXIOM_P0_P1_TASKBOARD_2026-11-23.md) · [Blueprint v0.7](../../docs/AXIOM_PROJECT_BLUEPRINT_v0.7.md) · [Decision Log v0.8](../../docs/AXIOM_DECISIONS_v0.8.md) · [Handbook V2](../../TEAM_AXIOM_AI_HUY_LEAD_V2.md).
