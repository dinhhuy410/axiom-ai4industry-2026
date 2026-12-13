# LLM Inference & MCQ — Hùng

**Người phụ trách:** Hùng  
**Task:** AX-P0-04, AX-P1-04  
**Trạng thái:** BACKLOG_PENDING_CAPACITY — ownership theo Q3; chưa xác nhận capacity, tiến độ hoặc nghiệm thu.  
**Branch đề xuất:** `feat/llm-inference`

## Mục tiêu P0 — skeleton kiểm chứng được

- [ ] Viết adapter answer(question, evidence) dùng mock, parser/validator A–D.
- [ ] Test đủ 4 lựa chọn, invalid output và model unavailable.
- [ ] Sàng lọc ứng viên model local theo tham số ≤7B, giấy phép và tài nguyên; chưa khóa model ID.

## Mục tiêu P1 — module thật trong RAG offline

- [ ] Chạy local LLM hợp lệ, lưu bằng chứng số tham số/giấy phép và artifact.
- [ ] Thiết kế prompt có evidence, chống chỉ dẫn giả trong tài liệu; phối hợp Đăng lắp context theo token budget.
- [ ] Giữ LLM-prior fallback OFF mặc định; retry có giới hạn, không hard-code đáp án; phối hợp Tùng test hoán vị A–D và benchmark ứng viên khi đủ dữ liệu.

## Interface và phụ thuộc

Input: Question + Evidence; output: lựa chọn A/B/C/D hợp lệ khi thành công, lỗi/diagnostics khi thất bại. Không gọi cloud trong chấm chính thức.

## Definition of Done

- [ ] Local inference ≤7B có bằng chứng, kiểm parser và injection, không dùng cloud; bàn giao model manifest + PR + test logs.
- [ ] Hai reviewer độc lập tự chạy kiểm thử, ghi expected/actual và phản hồi; owner sửa blocker rồi retest.
- [ ] Ghi effort thực tế, lệnh chạy, link PR/commit, giới hạn còn lại và hướng dẫn bàn giao.
- [ ] Cuối phase góp ý kỹ thuật cho cả 4 phần việc khác.

## Review và effort

| Phase | Reviewer chính/phụ | Effort minh họa |
|---|---|---|
| P0 | Tùng, Huy | 4h kỹ thuật + 1h review |
| P1 | Huy, Bình | 12h kỹ thuật + 3h review |

Deadline P0 23/11 và P1 28/11 trong kế hoạch cũ đã qua. Cần cập nhật tiến độ và chốt deadline mới theo capacity; mục tiêu baseline 03/12 là đề xuất, không phải cam kết. Checkpoint BTC theo thể lệ hiện có: 07–10/12/2026.

Nguồn: [Taskboard P0/P1](../../docs/AXIOM_P0_P1_TASKBOARD_2026-11-23.md), [Blueprint v0.7](../../docs/AXIOM_PROJECT_BLUEPRINT_v0.7.md), [Decision Log v0.8](../../docs/AXIOM_DECISIONS_v0.8.md).
## Triển khai P0 (T04 — AX-P0-04)

- **Module:** `src/inference/answerer.py` (`answer`, `create_answerer`, `MockModelAdapter`, `build_prompt`, `parse_choice`).
- **Contract tích hợp:** Nhận `question` và `evidence` từ `src.core.runner.run_inference`; trả tuple `(choice, diagnostics)` gồm `evidence_ids`, `model_id`, `raw_output`.
- **Xử lý lỗi:** Model không khả dụng ném `RuntimeError` (`INFERENCE_ERROR`); output không parse được A/B/C/D trả `(None, diagnostics)` (`INVALID_CHOICE`, giữ nguyên `diagnostics`).

## Shortlist model local ứng viên (P0 — chưa khóa model ID)

| Model ứng viên | Số tham số gốc | Giấy phép | Tài nguyên dự kiến (GGUF Q4_K_M) | Ghi chú đánh giá |
|---|---|---|---|---|
| `Qwen/Qwen2.5-3B-Instruct` | 3B | Apache-2.0 | ~2.0–2.5 GB RAM/VRAM | Nhẹ, hỗ trợ tiếng Việt tốt, phù hợp baseline tốc độ và máy hạn chế VRAM |
| `Qwen/Qwen2.5-7B-Instruct` | 7B | Apache-2.0 | ~4.7–5.5 GB RAM/VRAM | Đọc hiểu và suy luận tiếng Việt mạnh trong ngưỡng ≤7B |
| `google/gemma-2-2b-it` | 2.6B | Gemma Terms of Use | ~1.8–2.2 GB RAM/VRAM | Nhẹ, cần kiểm tra điều khoản sử dụng trước khi chốt |

- **Trạng thái:** Chưa khóa model ID ở P0. Sang P1 sẽ benchmark trên dữ liệu dev và kiểm tra đủ điều kiện offline/license/≤7B trước khi chốt.

## Cách chạy kiểm thử P0

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
py -3 -m unittest tests/test_inference.py -v
py -3 -m unittest discover -s tests -p "test_*.py" -v