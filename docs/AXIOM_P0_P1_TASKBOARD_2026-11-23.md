# TEAM AXIOM — P0/P1 Taskboard (23–28/11/2026) — DRAFT PENDING CAPACITY

> Chốt **Q40 bởi Huy**. Tất cả task dưới đây là **đề xuất có owner/reviewer/effort**, trạng thái `BACKLOG_PENDING_CAPACITY`. Không tự nhận đã tạo repo, đã assign, đã bắt đầu, đã chạy test hoặc đã nghiệm thu. 20h/người là kịch bản phân bổ trong **P0+P1 cộng lại**, phải sửa khi có capacity/skills xác nhận.

## A. Bảng giao việc P0 — mục tiêu 23/11/2026

**Effort theo owner (bao gồm phần tạo code/test/docs, không gồm deep-review do người khác thực hiện):** Huy 3h coding + 1h lead; mỗi người còn lại 4h coding. Mỗi người thêm 1h review công việc người khác. Kịch bản 5h/người P0.

| Task | Owner | Effort | Deadline đề xuất | Reviewer chính / phụ | DoD có thể kiểm chứng |
|---|---|---|---|---|---|
| `AX-P0-01` Core contracts + CLI orchestrator với stubs, **Huy phải trực tiếp code** | **Huy** | **3h code/test** (+1h lead riêng) | 23/11 | Bình / Đăng | Commit CLI + `tests/test_runner_stub.py`; test ≥4 mock questions bảo toàn ID/order, parse choice, nêu lỗi nội bộ thay vì gán A |
| `AX-P0-02` Seed mock KB + provenance fixture + parser skeleton | Bình | 4h | 23/11 | Đăng / Hùng | Manifest với origin/license/version/checksum cho input được phép; chunk id/source; test build lại fixture |
| `AX-P0-03` Retriever BM25 local skeleton + evidence result | Đăng | 4h | 23/11 | Hùng / Tùng | `retrieve(question, top_k)` trên fixtures; evidence source/chunk/rank; tests IP/hex/Việt–Anh |
| `AX-P0-04` LLM adapter interface + MCQ validator/test | Hùng | 4h | 23/11 | Tùng / Huy | `answer(question,evidence)` với mock; tests choice A–D, invalid output và model unavailable; không hard-code answer fallback |
| `AX-P0-05` Mock eval harness + latency/error/format validator | Tùng | 4h | 23/11 | Huy / Bình | `evaluate` cho labels optional, mock output; `accuracy=N/A` khi thiếu labels; test failure counting |

P0 review rotation dùng **vòng reviewer khởi đầu** theo V2: Huy→Bình/Đăng; Bình→Đăng/Hùng; Đăng→Hùng/Tùng; Hùng→Tùng/Huy; Tùng→Huy/Bình. Mỗi owner có 2 reviewer *khác owner*; mỗi reviewer được giao **2 deep review nhỏ** và nhận xét các deliverable còn lại trong 1h timebox. Thiếu evidence review → task `IN_REVIEW`, không `ACCEPTED`.

## B. Bảng giao việc P1 — mục tiêu 24–28/11/2026

**Effort theo owner:** Huy 9h code/test + 3h lead; mỗi người còn lại 12h code/test. Mỗi người thêm 3h review. Kịch bản 15h/người P1, **chưa ký cam kết**.

| Task | Owner | Effort | Deadline đề xuất | Reviewer chính / phụ (rotation mới) | DoD có thể kiểm chứng |
|---|---|---|---|---|---|
| `AX-P1-01` Runner local end-to-end, error/status contract, internal output adapter; **Huy tự implement và test** | **Huy** | **9h code/test** (+3h lead riêng) | 28/11 | Đăng / Hùng | `run_inference()` ghép owner modules; tests invalid choice, timeout, model/index missing, partial batch; ID/order bất biến; không bịa đáp án |
| `AX-P1-02` Ingestion/chunking/manifest + local rebuildable KB | Bình | 12h | 28/11 | Hùng / Tùng | Seed docs nguồn hợp lệ; manifest/rebuild index, chunk có lineage, test bảng/log không bị cắt nghĩa; license check |
| `AX-P1-03` BM25 retrieval và query variant ablation chuẩn bị | Đăng | 12h | 28/11 | Tùng / Huy | BM25 local top-k + source metadata; test tokenization; đo Recall@k/MRR khi có relevance labels; `stem` và `stem+options` lưu config |
| `AX-P1-04` Eligible local LLM ≤7B + prompt/evidence guard + choice parser | Hùng | 12h | 28/11 | Huy / Bình | Local weights/license/parameter evidence; inference không cloud; answer parser + prompt-injection test; baseline fallback OFF; không claim accuracy nếu chưa có labels |
| `AX-P1-05` Eval benchmark + offline cold start + error report | Tùng | 12h | 28/11 | Bình / Đăng | CLI eval format/latency/crashes; config/commit/data/hardware metadata; fresh-process offline cold-start PASS logs; accuracy only with reviewed labels |

P1 reviewer rotation **dịch 1 bước** so với P0, theo V2: Huy→Đăng/Hùng; Bình→Hùng/Tùng; Đăng→Tùng/Huy; Hùng→Huy/Bình; Tùng→Bình/Đăng. Mỗi người ~3h review gồm 2×60 phút deep review và 4×15 phút whole-team feedback. Reviewers tự chạy test và ghi evidence. Nếu effort vượt estimate, giảm scope/rebalance thay vì buộc overtime.

## C. Cân tải công bằng (giả định 20h mỗi người / P0+P1)

| Thành viên | P0 code/test | P0 review | P0 lead | P0 total | P1 code/test | P1 review | P1 lead | P1 total | Combined | Capacity thật | Utilization thật |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| Huy | 3 | 1 | 1 | 5 | 9 | 3 | 3 | 15 | **20** | **?** | **N/A** |
| Bình | 4 | 1 | 0 | 5 | 12 | 3 | 0 | 15 | **20** | **?** | **N/A** |
| Đăng | 4 | 1 | 0 | 5 | 12 | 3 | 0 | 15 | **20** | **?** | **N/A** |
| Hùng | 4 | 1 | 0 | 5 | 12 | 3 | 0 | 15 | **20** | **?** | **N/A** |
| Tùng | 4 | 1 | 0 | 5 | 12 | 3 | 0 | 15 | **20** | **?** | **N/A** |

- Tổng effort giả định: **100h**, mỗi người 20h (chênh **0%**, *chỉ khi 20h khả dụng là thực tế*).
- Huy code/test **12/20h = 60%**, lead 4h, review 4h; không biến Huy thành người sửa tất cả module.
- `Capacity_i` và `Actual_i`: **CHƯA CÓ DỮ LIỆU**. **Không được công bố board này là phân công chính thức** trước khi đủ 5 xác nhận.
- Nếu capacity không bằng nhau, ưu tiên cân **utilization**, không ép đều giờ; người thiếu giờ thì giảm phạm vi hoặc chuyển task contract có trao đổi và handoff rõ ràng.
- Scope hoãn nếu thiếu giờ: dense/hybrid, rerank, fine-tune, voting/ensemble, OCR/vision chưa có spec, GUI, ablation nâng cao. **Không hoãn** contracts, end-to-end, offline, ≤7B/license, tests và review.

## D. Review checklist và acceptance flow

**Mỗi task:** BACKLOG_PENDING_CAPACITY → READY (sau xác nhận capacity/skills/interface) → IN_PROGRESS (có link PR/commit) → IN_REVIEW → REWORK nếu blocker → ACCEPTED sau **2 deep reviewer** có evidence + sửa lỗi + retest. Không ghi DONE bằng báo miệng.

**Deep review evidence:** reviewer, PR/commit, lệnh test tự chạy, expected/actual, lỗi severity, cách tái hiện, owner sửa, quyết định PASS/PASS_WITH_FIXES/REQUEST_CHANGES và ngày. Cuối phase có **20 whole-team comments** (5 người×4 đồng đội, mỗi người góp ý cho tất cả 4 phần việc khác).

**Gates:** P0 phase packet sau peer review phải **gửi thầy Kiên có bằng chứng gửi**; phản hồi thầy `PENDING` tới lúc có xác nhận; P1 muốn ACCEPTED phải có model ≤7B/license + real KB + retrieval + offline cold-start PASS + benchmark/accuracy policy + peer review.

## E. Checkpoint vận hành và blockers

| Hạng mục | Owner | Khi nào cần | Evidence/Status |
|---|---|---|---|
| Skills/capacity 5 người, cân utilization | Huy thu, từng người cung cấp | Trước khi activate tasks P0 | **CHƯA CÓ DỮ LIỆU** |
| Repo + CI status + branch rules | Huy | Đầu P0 | **CHƯA CÓ LINK** |
| Đăng ký tham gia, biên nhận | Huy | Trước hạn **01/12** | **CHƯA XÁC MINH** |
| Thông báo BTC public set, I/O, GPU | Huy, Hùng/Tùng kiểm kỹ thuật | P0/P1 liên tục | **CHƯA XÁC MINH** |
| Mini-eval nhãn + nguồn review | Tùng điều phối, 5 người xác minh | Trước khi tính accuracy | **CHƯA CÓ BENCHMARK** |
| P0 Phase Packet + gửi thầy | Huy | Sau peer review P0 | **PENDING/CHƯA GỬI** |

**Cách cập nhật hằng ngày (10–15 phút):** owner gửi task ID + evidence link, hours actual/remaining, blockers, ETA; Huy kiểm fair load + ưu tiên và bảo vệ code block. Thay đổi scope cần hiệu chỉnh lại assigned/actual/balance.
