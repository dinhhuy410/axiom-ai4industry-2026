# Team AXIOM — AI4Industry 2026

Hệ thống RAG offline cho câu hỏi tình huống công nghiệp, LLM ≤7B, đầu ra A/B/C/D. Đây là **scaffold tài liệu và thư mục**, chưa có code chạy hay kết quả benchmark được chứng minh.

## Bắt đầu từ module của mình

| Thành viên | Module | Task |
|---|---|---|
| Huy | [Core Runtime](src/core/README.md) | AX-P0-01 / AX-P1-01 |
| Bình | [Data & KB](src/data/README.md) | AX-P0-02 / AX-P1-02 |
| Đăng | [Retrieval](src/retrieval/README.md) | AX-P0-03 / AX-P1-03 |
| Hùng | [Inference](src/inference/README.md) | AX-P0-04 / AX-P1-04 |
| Tùng | [Evaluation](src/evaluation/README.md) | AX-P0-05 / AX-P1-05 |

Các thư mục dùng chung chưa gán owner chỉ có `.gitkeep` để Git lưu được thư mục rỗng. `data/`, `models/`, `benchmarks/` có README hỗ trợ owner tương ứng. Cấu hình package Python, CI, GitHub Issues và Matt Pocock chưa được thiết lập; các thư mục giữ chỗ không phải tính năng đã triển khai.

## Cách làm việc

1. Xác nhận capacity, kỹ năng, tiến độ và deadline mới với Huy. Kịch bản cũ 20h/người P0+P1 chỉ để hoạch định, không phải giờ đã cam kết. Huy vẫn trực tiếp code/test (12/20h minh họa).
2. Code theo branch của task, dùng fixture/stub để phát triển song song, mở PR; không push trực tiếp main theo quy ước đề xuất.
3. Hai reviewer độc lập kiểm từng deliverable; owner sửa blocker. Cuối phase có 20 góp ý kỹ thuật giữa 5 người; cập nhật effort. Huy gửi packet thầy Kiên sau mỗi phase lớn; hiện PENDING theo tài liệu gần nhất, chưa xác minh phản hồi mới.
4. Không commit secrets, model weights, private set, hay tài liệu chưa được phép phân phối. Chỉ dùng dữ liệu có nguồn và giấy phép hợp lệ.

## Tài liệu nền

- [AGENTS.md](AGENTS.md) và [Handbook V2](TEAM_AXIOM_AI_HUY_LEAD_V2.md)
- [Glossary](GLOSSARY.md) · [Blueprint v0.7](docs/AXIOM_PROJECT_BLUEPRINT_v0.7.md) · [Decision log v0.8](docs/AXIOM_DECISIONS_v0.8.md)
- [Taskboard P0/P1](docs/AXIOM_P0_P1_TASKBOARD_2026-11-23.md) · [Kickoff](docs/AXIOM_P0_KICKOFF_2026-11-23.md) · [Mentor packet nháp](docs/AXIOM_P0_MENTOR_PACKET_DRAFT_2026-11-23.md)

Các tài liệu nguồn được giữ nguyên, bao gồm lịch 23–28/11 đã qua. Ngày 29/11 chưa có evidence tiến độ/capacity mới; mốc 03/12 cho baseline là đề xuất cần Huy chốt. Đăng ký theo thể lệ đến 01/12, checkpoint 07–10/12, thi 12–13/12; đối chiếu cập nhật BTC.
