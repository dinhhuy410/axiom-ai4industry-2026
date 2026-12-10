# Team AXIOM — AI4Industry 2026

Hệ thống RAG offline trên giáo trình Mạng truyền thông công nghiệp (Hoàng Minh Sơn, 2006), LLM sinh đáp án ≤7B. Contract nội bộ hỗ trợ single_choice, multiple_choice, true_false đơn; format BTC chưa xác minh. Câu tính toán là loại suy luận, không phải format đáp án. Đây là tài liệu định hướng và handoff, không phải chứng nhận RAG thực tế đã chạy.

## Mốc BTC (slide tháng 12)

- Phát tài liệu từ 01/12/2026; checkpoint **16/12**; đối kháng **18/12**; trao giải **19/12**.
- Đúng ghi điểm, sai chuyển lượt, tối đa 90s/câu; Swiss/knockout dự kiến. Giữ mục tiêu 70/15/10/5 theo Điều 6; chưa rõ cách tính từng trận.
- Offline, RAG thật, LLM ≤7B kể cả quantization, license hợp lệ. Không hard-code hay gọi cloud để giải đề ngày thi. Hạ tầng, I/O, giờ/kênh nộp, quyền phân phối và operator cần BTC xác nhận.

## Kiến trúc

`PDF scan → OCR + QA → KB/index → BM25 retrieval → context → local LLM → validator → runtime v2 → adapter BTC`

Corpus `Data-AI4I-Hackathon.pdf`: 271 trang vật lý, 5 chương, 0 trang có text layer trích xuất được; SHA-256 `2444f815d5a2eb1c6835d25d1c4a2a804261f146bb38c9b7ff45f3d7a3dae627`. Không commit PDF/OCR/index/model weights/secrets nếu chưa có quyền. Tài liệu gốc lưu local theo hướng dẫn BTC. Manifest và QA phải đối chiếu được page/chapter/chunk; tập câu hỏi tự xây có nhãn tách khỏi KB.

## Ownership (giữ nguyên, chưa giao scope mới)

| Owner | Module | Trọng tâm cập nhật |
|---|---|---|
| Huy | `src/core/` | Runtime, schema, adapter, deadline, integration, thin API |
| Bình | `src/data/` | OCR/QA/manifest/KB |
| Đăng | `src/retrieval/` | BM25/context/evidence |
| Hùng | `src/inference/` | Local LLM/prompt/guard |
| Tùng | `src/evaluation/` | Eval, timed simulator, offline/benchmark |

Giữ issue cũ và lịch sử, audit trạng thái/capacity trước replan. Mỗi người code/test, hai reviewer/deliverable, 20 góp ý/phase, packet thầy Kiên sau phase lớn. Huy 50–65% code/test; không dồn QA/deploy sang một người. Không push main hay merge trước review.

## Trạng thái kiểm thử

Huy báo trên `feat/contract-v2`: 35/35 unittest PASS (v1 13, v2 22), 2.464s, exit 0, TC-V2-18B GREEN. Chưa chạy độc lập; chưa phải benchmark RAG. Tiếp tục TC-V2-18C, regression cuối, review và tích hợp. Runtime IN_PROGRESS; peer/mentor PENDING. Module khác, STATUS/TASKS, capacity và accuracy RAG chưa có dữ liệu xác minh.

Từ root repo trên máy Huy:

```powershell
python -m unittest discover -s tests -p "test_*.py" -v
$LASTEXITCODE
```

Không có lệnh chạy RAG thật đã xác minh trong 5 file gửi; không bịa model/index/dependency/CLI. Docker Hub/Compose, FastAPI theo lựa chọn nội bộ Q43/Q58; chưa xác nhận deployment BTC.

## Tài liệu điều hành

- [AGENTS](AGENTS.md) · [Playbook V3.1](TEAM_AXIOM_AI_HUY_LEAD_V3.md) · [Glossary](GLOSSARY.md)
- [Decision Log v0.9](docs/AXIOM_DECISIONS_v0.9.md) · [Change register](docs/AXIOM_UPDATE_2026-12-10.md) · [Handoff 11/12](docs/AXIOM_RUNTIME_HANDOFF_2026-12-11.md)
- [V2 lịch sử](TEAM_AXIOM_AI_HUY_LEAD_V2.md): không dùng lịch/schema cũ. Giữ nguyên blueprint, taskboard, kickoff, mentor packet cũ trong repo nếu có.

`setup_axiom_project.py` đã đổi thành công cụ audit **chỉ đọc**: mặc định in hướng dẫn; `--audit` đọc issue #2–16 và Project có tên cũ bằng gh CLI. Không tạo board, thay status, deadline hoặc effort. Không chạy lại bootstrap cũ.
