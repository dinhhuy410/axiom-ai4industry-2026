# Handoff Runtime — 11/12/2026 (UTC+7)

Nguồn: báo cáo Huy trong cuộc trò chuyện, không phải repo audit hay test độc lập. Không ghi đè STATUS.md/TASKS.md.

- Branch `feat/contract-v2`, stacked từ T01; PR #17 theo DoD v1 cũ, trạng thái remote mới chưa xác minh. Không tự commit/push/merge/rebase.
- TC-V2-18B GREEN: 35/35 tests, v1 13/13, v2 22/22; 2.464s, exit 0. Retrieval 1, legacy answer 0 với multiple_choice, ERROR/INFERENCE_ERROR. TC-V2-18 single_choice PASS.
- TC-V2-18C chưa chạy: true_false qua compatibility adapter → INFERENCE_ERROR, choices=[], diagnostics={}, ID giữ nguyên; Retrieval 1, legacy answer 0. Dự kiến 36/36, v1 13/13, v2 23/23; không sửa runner nếu PASS. Test code xem bước 45 trong cuộc trò chuyện.
- Runtime IN_PROGRESS; Bình/Đăng reviewer đề xuất, PENDING; mentor thầy Kiên PENDING, trạng thái gửi chưa xác minh. Accuracy RAG N/A, latency end-to-end chưa đo. Capacity/actual/remaining cả năm người, STATUS/TASKS, OCR/index/model/eval thực tế chưa xác minh.

## Sau TC-V2-18C (đề xuất, chưa giao mới)

1. Regression giới hạn: required ID/stem/attachments; evidence và answer output shape/diagnostics. Xác định boundary cho input thiếu ID, không tạo ID giả. Test RED trước mỗi thay đổi; không tạo RED giả.
2. Compatibility v1→v2 kiểm adapter thực khi có; không chuyển ngược lossy, không xây adapter ngược khi không cần. Không nhận native v2 hỗ trợ hình ảnh hay TF nhiều mệnh đề.
3. Refactor khi suite xanh; docs interface/error codes; diff theo đúng file, không git add .; review hai người. Không coi unit tests là RAG thực tế.
4. Ưu tiên true RAG local end-to-end, deadline/timeout, offline, report/checkpoint 16/12; cut optional nếu capacity thiếu.

## Blocker cần audit

BTC I/O và timing/scoring; GPU/OS/operator; quyền corpus/model/image, staging/giờ/kênh nộp; OCR QA, index, model, labelled eval và benchmark chưa có evidence; capacity và review chưa xác minh. Giữ Q1–Q60; chỉ mở lại do nguồn mới, blocker hoặc benchmark/rủi ro nghiêm trọng. Huy chốt GO, không tự ghi APPROVED.
