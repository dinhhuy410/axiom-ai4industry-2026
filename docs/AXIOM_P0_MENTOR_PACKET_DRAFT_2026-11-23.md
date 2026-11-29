# Team AXIOM — Phase Review Packet P0 (BẢN NHÁP / CHƯA GỬI)

> Phase P0: Kickoff & Architecture Freeze · Mục tiêu nội bộ: 23/11/2026 · Thầy Kiên: **PENDING** · Huy: owner chuẩn bị/gửi **khi có evidence thực**.

## 1. Tóm tắt và quyết định

- Q40 được **Huy xác nhận**: dùng blueprint v0.7 làm kiến trúc baseline tạm, chuyển sang P0/P1. Không phải chấp thuận của thầy Kiên.
- Mục tiêu P0: CLI runner + 4 module skeletons + mock end-to-end test; hai reviewer độc lập cho từng deliverable; whole-team review.
- Kết quả thực tế: **CHƯA CÓ BẰNG CHỨNG** — cần điền kết quả sau khi team triển khai.

## 2. Deliverable và evidence

| Owner | Code/PR | Test logs | 2 reviewer evidence | Status |
|---|---|---|---|---|
| **Huy** | CHỜ LINK | CHƯA ĐO | Bình, Đăng — CHƯA REVIEW | NOT ACCEPTED |
| Bình | CHỜ LINK | CHƯA ĐO | Đăng, Hùng — CHƯA REVIEW | NOT ACCEPTED |
| Đăng | CHỜ LINK | CHƯA ĐO | Hùng, Tùng — CHƯA REVIEW | NOT ACCEPTED |
| Hùng | CHỜ LINK | CHƯA ĐO | Tùng, Huy — CHƯA REVIEW | NOT ACCEPTED |
| Tùng | CHỜ LINK | CHƯA ĐO | Huy, Bình — CHƯA REVIEW | NOT ACCEPTED |

## 3. Scorecard & review

- Accuracy dev/holdout: **N/A — chưa có tập nhãn đã review**.
- P0 integration (stub): **CHƯA CHẠY/CHƯA XÁC MINH**.
- Latency, p95, crash/timeout: **CHƯA ĐO**.
- Compliance (≤7B, local, license): **CHƯA XÁC MINH**; P0 mock không đủ chứng minh P1 compliance.
- Peer review: **CHƯA CÓ EVIDENCE**, whole-team comments **0/20 có bằng chứng**.
- Effort 5 người: **CHƯA CÓ CAPACITY/ACTUAL**. Kịch bản cân tải trong taskboard không phải effort thực tế.

## 4. Rủi ro và hành động

1. Đăng ký BTC chưa xác minh → **Huy** tìm biên nhận và đối chiếu trước 01/12.
2. Public set/I-O/GPU chưa xác minh → **Huy** hỏi đúng kênh BTC; tiếp tục seed/mock hợp lệ.
3. P1 offline ≤7B chưa chứng minh → **Hùng + Tùng**, các module owners phối hợp, giữ ranh giới rõ giữa mock và real inference.

## 5. Tối đa 3 câu hỏi xin thầy Kiên phản biện

1. BM25-first với seed KB khi chưa nhận public set có bỏ sót lớp kiến thức công nghiệp nào cần ưu tiên?
2. Cách mini-eval, gán nhãn và tách holdout có rủi ro sai lệch gì trước private set?
3. Nếu đặc tả GPU/I-O tới muộn, nên ưu tiên lớp nào cho baseline/offline đầu tiên?

## 6. Gate

- **Gửi thầy:** CHƯA GỬI; người gửi: **Huy** (sau khi peer review P0).
- **Phản hồi thầy:** `PENDING`; không ghi `APPROVED` trước khi có bằng chứng phản hồi.
- **Huy quyết định GO/NO-GO phase kế tiếp:** chỉ sau khi cập nhật kết quả thực và các blocker, giữ đúng hạn BTC.
