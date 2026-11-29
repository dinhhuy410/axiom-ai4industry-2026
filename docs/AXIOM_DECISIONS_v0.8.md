# Team AXIOM — Decision Log

> Phiên bản 0.8 (execution handover) · Cập nhật: **23/11/2026**. **40 quyết định Q1–Q40 được Huy xác nhận**. Q1–Q39 về phương pháp, Q40 là quyết định chuyển sang triển khai. Chưa có xác nhận code, số đo, capacity hay phê duyệt của thầy Kiên.

## ĐÃ XÁC NHẬN — vòng 1

| ID | Nội dung | Xác nhận | Giới hạn / việc chưa có bằng chứng |
|---|---|---|---|
| SCOPE-01 | Xây modular offline RAG end-to-end trên mock/seed trước public set | Huy: **Đồng ý** | Baseline chưa được chứng minh hoạt động |
| DATA-01 | Seed KB giấy phép hợp lệ + mini-eval có người xác minh; mock tách riêng | Huy: **Đồng ý** | Chưa có tài liệu seed/nhãn/eval được review |
| TEAM-01 | Ownership tạm: Huy/runtime, Bình/data, Đăng/retrieval, Hùng/model, Tùng/eval | Huy: **Đồng ý** | Chờ skill matrix và capacity trước khi giao chính thức |
| CAPACITY-01 | Kịch bản 20 giờ/người/P0–P1 chỉ để ước lượng | Huy: **Đồng ý** | Không suy ra mỗi người đã cam kết 20 giờ |
| GATE-01 | Packet trình thầy Kiên sau P0 và P1 | Huy: **Đồng ý** | Chưa gửi, chưa phê duyệt; mentor gate PENDING |

## ĐÃ XÁC NHẬN — vòng 2

Huy trả lời **Đồng ý** cho Q6–Q11 ngày 22/11/2026. Đây là quyết định về *nguyên tắc thiết kế*, **không** chứng minh đã có code hay benchmark.

| ID | Nội dung | Xác nhận | Giới hạn / chưa có bằng chứng |
|---|---|---|---|
| CONTRACT-02 | Schema nội bộ cho `Question/Evidence/Prediction`, có output adapter theo chuẩn BTC | Huy: **Đồng ý** | Schema I/O chính thức chưa có; chưa implement adapter thật |
| RETRIEVAL-02 | P1 local retriever, so BM25/dense/hybrid bằng ablation; **đã cụ thể hóa bởi SPARSE-FIRST-03: BM25 P1** | Huy: **Đồng ý** | Chưa khóa top-k, embedding, reranker hay thuật toán cuối |
| MODEL-02 | Model chọn bằng điều kiện ≤7B/offline/license và accuracy/tài nguyên/ổn định | Huy: **Đồng ý** | Chưa có model ID, GPU, benchmark, backend/quantization |
| EVAL-02 | Mock test ≠ mini-eval có nhãn được review; thiếu nhãn thì accuracy=N/A | Huy: **Đồng ý** | Chưa có bộ eval đã review hoặc accuracy |
| MEDIA-02 | `attachments` giữ trong schema; unsupported phải thông báo; OCR/vision quyết định sau | Huy: **Đồng ý** | Chưa biết định dạng/cấu phần ảnh BTC |
| OFFLINE-02 | Kiểm tra offline bằng smoke test trong gate P1 | Huy: **Đồng ý** | Chưa chạy offline smoke test, chưa có log |

## ĐÃ XÁC NHẬN — vòng 3 (Q12–Q18)

Huy trả lời **Đồng ý** cho cả Q12–Q18 ngày 22/11/2026. Chốt quy trình/định hướng, không xác nhận đã có benchmark hoặc triển khai.

| ID | Quyết định Huy xác nhận | Chứng cứ chưa có |
|---|---|---|
| PROVENANCE-03 | Manifest nguồn/license/version/checksum; nguồn chưa rõ quyền không ingest | Danh sách tài liệu/manifest hợp lệ |
| SPARSE-FIRST-03 | **BM25 local** là retriever baseline **P1**; dense/hybrid theo ablation | Tokenizer, top-k và số đo |
| QUERY-ABLATION-03 | So `stem-only` vs `stem+options` cùng tập | Kết quả thử nghiệm |
| MODEL-SHORTLIST-03 | Gate ≤7B/license/offline/hardware rồi benchmark model chính/dự phòng | Model ID, hardware, score |
| CHOICE-GUARD-03 | Prompt evidence, parser/constrained choice, retry có giới hạn, không đáp án dự phòng hard-code | Code/test parser |
| EVAL-PROTOCOL-03 | Mini-eval có đáp án/nguồn/review, holdout khi đủ, error taxonomy | Mini-eval/labels được review |
| REPRO-03 | Ghi commit/config/data/hardware, fresh-process offline smoke P1 | Benchmark/log offline PASS |

## ĐÃ XÁC NHẬN — vòng 4 (Q19–Q26)

Huy đã trả lời **Đồng ý cho cả 8 quyết định Q19–Q26** trong vòng 4 ngày 22/11/2026. Đây là cam kết về **hướng thiết kế/test**, không phải xác nhận đã triển khai.

| ID | Xác nhận của Huy | Owner tạm | Evidence còn thiếu |
|---|---|---|---|
| `CHUNK-STRUCTURE-04` / Q19 | **Đồng ý** — Cắt chunk theo cấu trúc, bảo toàn bảng/log/mã lỗi và liên kết nguồn | Bình | Không khóa chunk size/overlap khi chưa có tài liệu thật và ablation |
| `TOKEN-ROBUSTNESS-04` / Q20 | **Đồng ý** — Kiểm BM25 tokenizer Việt/Anh, IP, mã lỗi và tên thiết bị | Đăng (Bình phối hợp) | Chưa chọn tokenizer hay normalization rule cuối |
| `EVIDENCE-METRICS-04` / Q21 | **Đồng ý** — Nhãn evidence relevance và Recall@k/MRR riêng với answer accuracy/latency | Đăng + Tùng | Chưa có labels hay số đo thật; chỉ tính khi có nhãn review |
| `EVIDENCE-FALLBACK-04` / Q22 | **Đồng ý** — Ablation strict-evidence so với LLM-prior khi retrieval rỗng/yếu; gắn no_evidence và log | Hùng + Huy | Không hard-code đáp án, không gọi fallback là grounded; giữ nếu thí nghiệm chứng minh lợi ích |
| `UNTRUSTED-EVIDENCE-04` / Q23 | **Đồng ý** — Xem tài liệu truy xuất là dữ liệu không đáng tin như chỉ dẫn; kiểm prompt injection | Hùng + Huy | Chưa có implementation/test pass; không hứa chống injection tuyệt đối |
| `MODEL-FAIR-TEST-04` / Q24 | **Đồng ý** — Benchmark ứng viên LLM trên cùng eval/prompt policy/hardware/điều kiện đo | Hùng + Tùng | Chưa có model/hardware/score; không so chéo máy để kết luận |
| `LABEL-ADJUDICATION-04` / Q25 | **Đồng ý** — Review nhãn MCQ độc lập, xử lý DISPUTED bằng chứng cứ, giữ holdout chưa tối ưu | Tùng + 4 thành viên | Chưa có tập eval được nghiệm thu; không coi nhãn tranh chấp là ground truth |
| `HERMETIC-RELEASE-04` / Q26 | **Đồng ý** — Manifest artifact/dependency local; fresh-start offline test; adapter theo BTC | Các module owners; Huy tích hợp, Tùng kiểm chứng | Chưa biết đóng gói chính thức, chưa có log hoặc gói release |

## ĐÃ XÁC NHẬN — vòng 5 (Q27–Q33)

Huy đã phản hồi **Đồng ý cả 7 câu Q27–Q33** ngày 22/11/2026. Đây là quyết định thiết kế/test, không phải bằng chứng tính năng đã hoàn thành.

| ID | Xác nhận | Owner tạm | Evidence còn thiếu |
|---|---|---|---|
| `EVIDENCE-CONTRACT-05` / Q27 | Truy vết evidence theo source/chunk/vị trí/query variant/rank/score/lý do lấy vào context; không so raw score khác retriever | Bình, Đăng; Huy kiểm contract | Schema, index, retrieved logs và test |
| `CONTEXT-ASSEMBLY-05` / Q28 | Khử trùng lặp, giữ bảng/log, giới hạn context theo model, test cắt mất nội dung | Đăng, Hùng | Chưa có context budget, model hoặc kết quả ablation |
| `FALLBACK-GATING-05` / Q29 | Phân biệt no_evidence/weak_evidence; trigger fallback chỉ chọn bằng mini-eval và strict-evidence đối chứng | Hùng, Tùng | Chưa có nhãn/chỉ số/ngưỡng, chưa bật fallback |
| `OPTION-BIAS-05` / Q30 | Hoán vị A/B/C/D và ánh xạ nhãn chuẩn; kiểm lệch lựa chọn và parser | Hùng, Tùng | Chưa có câu hỏi nhãn rõ hoặc test consistency |
| `SPLIT-LEAKAGE-05` / Q31 | Phát hiện near-duplicate, chia dev/holdout theo nhóm nguồn/chủ đề khi đủ; không tune trên holdout lặp lại | Tùng, Bình | Chưa có dữ liệu, split, nguồn kiểm trùng |
| `BUDGET-POLICY-05` / Q32 | Có timeout/retry/log/error semantics trong runtime; chốt con số sau khi biết BTC hardware/limit | **Huy**, Hùng, Tùng | Chưa có cấu hình hoặc crash/timeout tests; không hard-code đáp án khi lỗi |
| `RELEASE-GATE-05` / Q33 | Baseline checksum + benchmark/review trước promote, restore offline, freeze theo chuẩn BTC | Huy, các module owners; Tùng kiểm chứng | Chưa có release, checksum, rollback log |

## ĐÃ XÁC NHẬN — vòng 6 (Q34–Q39)

Huy đã trả lời **Đồng ý cả sáu quyết định Q34–Q39** ngày 22/11/2026. Đây là chính sách kỹ thuật, không phải xác nhận số đo hoặc code.

| ID | Quyết định đã chốt | Owner | Chưa có bằng chứng |
|---|---|---|---|
| `PACKING-POLICY-06` / Q34 | So `rank_only` với `rank + dedup/diversify`, cùng token budget và eval split | Đăng + Hùng | Chưa có paired eval hoặc chính sách cuối |
| `FALLBACK-SAFE-06` / Q35 | LLM-prior fallback **OFF ở baseline**; chỉ bật nếu accuracy tốt hơn trong mini-eval có review, không tăng rủi ro vi phạm/timeout/crash | Hùng + Tùng; Huy chốt flag | Chưa có gate/threshold hoặc kết quả |
| `OPTION-ROBUSTNESS-06` / Q36 | Option permutation bắt buộc là regression test khi đổi prompt/model; voting/ensemble để sau khi có benchmark | Hùng + Tùng | Chưa chạy regression |
| `PROMOTION-CRITERIA-06` / Q37 | Paired dev-eval + regression + offline/license + review trước promote; holdout không dùng tune lặp | Tùng + Huy + owner | Chưa có candidate/release |
| `FAILURE-CONTRACT-06` / Q38 | Test thiếu index, model load failure, invalid choice, timeout, partial batch; không tạo A–D giả để che lỗi | **Huy** + Hùng + Tùng | Chưa có integration logs; error adapter BTC chưa rõ |
| `RELEASE-REHEARSAL-06` / Q39 | P1 offline cold-start + MCQ; P3 restore từ manifest/checksum trên máy sạch với 2 reviewer độc lập | Tất cả owners; Tùng xác minh, Huy tích hợp | Chưa có PASS, checksum hay review |

## QUYẾT ĐỊNH PHƯƠNG PHÁP CÒN MỞ: KHÔNG CÓ TRONG Q1–Q40

Tất cả Q1–Q40 đã được giải quyết. Những việc vẫn cần **dữ liệu hoặc bằng chứng thật** (model ID, hạ tầng, performance, schema BTC, capacity/skills, registration, mentor approval) **không được đánh dấu CONFIRMED** và không thể giải quyết bằng giả định.

## ĐÃ XÁC NHẬN — Q40: ĐÓNG BĂNG THIẾT KẾ TẠM VÀ BẮT ĐẦU CODE

| ID | Phản hồi từ Huy (23/11/2026) | Phạm vi | Bằng chứng / trạng thái |
|---|---|---|---|
| `EXECUTION-FREEZE-07` / **Q40** | **ĐỒNG Ý:** chốt `AXIOM_PROJECT_BLUEPRINT_v0.7.md` làm baseline thiết kế tạm, chuyển sang `/kickoff P0` và triển khai P0/P1; Huy vẫn trực tiếp code | Chỉ mở lại thiết kế khi có blocker, bằng chứng benchmark hoặc cập nhật của BTC. Tiếp tục xem xét ràng buộc pháp lý/tuân thủ khi có thông tin mới | **CONFIRMED — GO for implementation**, không phải `P0 ACCEPTED`, không phải code/test đã PASS |

**Quyết định vận hành:** Các nhánh Q1–Q40 đã có câu trả lời. Không tiếp tục phỏng vấn kiến trúc khi không có sự kiện mở khóa mới. Các câu hỏi hiện tại cần **dữ liệu thực** (skills/capacity/repo/BTC hardware/schema/public set), không thể trả lời thay Huy bằng suy đoán.

**Tình trạng hiện tại (tài liệu cung cấp, chưa kiểm repo thực):**
- P0 implementation start: **GO** theo Q40, phạm vi skeleton/mock/integration.
- P0 exit/ACCEPTED: **CHƯA NGHIỆM THU**; chưa có PR/tests/reviews/mentor packet xác minh.
- P1 development: **PREPARATORY GO** bằng stubs; P1 exit **NO-GO** khi chưa có local RAG ≤7B/offline test và 2 reviewer/owner.
- Capacity/skills 5 người: **CHƯA CÓ DỮ LIỆU**, 20h/người cho P0+P1 chỉ là kịch bản.
- Mentor gate: **PENDING, CHƯA GỬI** theo bằng chứng đang có.
- Tài liệu thực thi: `AXIOM_P0_KICKOFF_2026-11-23.md` và `AXIOM_P0_P1_TASKBOARD_2026-11-23.md`.

## Cơ chế diễn giải

- `ĐỒNG Ý` = xác nhận quyết định phương pháp; **không** đồng nghĩa PASS/benchmark/đã được thầy Kiên duyệt.
- Mốc timeout, threshold, token budget, top-k, mô hình, format BTC chỉ xác định bằng dữ liệu hạ tầng và test có nguồn.
- Các lựa chọn sau vòng 6 được đánh giá theo 70% accuracy, 15% performance, 10% technical và 5% compliance; các gate compliance tuyệt đối không được vi phạm.

## Nguyên tắc ghi quyết định

- `CONFIRMED` khi Huy chốt rõ trong hội thoại; `PROPOSED` khi AI mới khuyến nghị.
- Advisor gate chỉ `APPROVED` khi có phản hồi thật từ thầy Kiên; hiện `PENDING`.
- Công nghệ có trade-off khó đảo ngược mới cân nhắc ADR riêng sau khi quyết định và có bằng chứng.
- Mốc tiếp theo: kiểm tra đăng ký trước **01/12/2026** và chuẩn bị checkpoint **07–10/12/2026** theo thể lệ hiện có.
