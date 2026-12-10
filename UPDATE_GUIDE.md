# Áp dụng bản cập nhật 11/12/2026

Gói patch tài liệu, không phải clone repo hay release. Giải nén vào thư mục tạm, so diff từng file, sau đó chép 5 file cùng tên và thêm V3 + 3 file docs. Giữ các file khác, code/test hiện có, lịch sử Git. Không chép đè STATUS/TASKS, không chép PDF/model/index lên remote. V2 được giữ nguyên nội dung sau banner archival. Decision v0.9 lấy từ execution draft đã có Q1–Q60; chưa xác minh live repo. V3.1 là đề xuất đồng bộ theo nguồn đó và BTC tháng 12; không phải thay quyết định Huy đã chốt.

Script setup đổi hành vi có chủ đích: bỏ bootstrap tự tạo board và mốc lịch sử; mặc định không kết nối, `--audit` chỉ đọc gh CLI. Chưa chạy với GitHub thật, không cập nhật board. Giữ script cũ trong lịch sử Git hoặc bản backup local nếu cần. Không dùng output audit như capacity đã chốt.

## Nguồn và ưu tiên

- PhoBien_TheLe_AI4Industry_2026.pdf (tr.5–8,10–15): lịch, corpus, dạng câu, đối kháng, hạ tầng, license.
- The_le_cuoc_thi_AI_for_Industry_HaUI.pdf (Điều 3–6): quy định chưa bị cập nhật, điểm Điều 6 Huy xác nhận.
- Data-AI4I-Hackathon.pdf: kiểm 271 trang, 0 text extract, SHA-256; kiểm hình trang 1,7–11,16,271. Chưa OCR toàn bộ.
- Playbook V3 10/12, execution draft 10/12 (Decision Log v0.9), báo cáo Huy TC-V2-18B. Không dùng tài liệu cũ thay BTC mới.

## Kiểm tra sau khi chép

```powershell
git status --short
git diff -- AGENTS.md GLOSSARY.md README.md TEAM_AXIOM_AI_HUY_LEAD_V2.md setup_axiom_project.py
python setup_axiom_project.py
python -m unittest discover -s tests -p "test_*.py" -v
$LASTEXITCODE
```

Mục tiêu regression giữ 35/35 trước khi thêm TC-V2-18C. `git diff` không hiện file untracked: xem nội dung V3 và docs mới riêng. Không `git add .`, không reset/clean, không merge tự động. Huy quyết định branch/commit tài liệu sau review; không mất thay đổi local. Nếu chạy audit, dùng `python setup_axiom_project.py --audit` và lưu output riêng tư; dữ liệu GitHub thực có thể khác kế hoạch. Không cần audit để chạy TC-V2-18C.
