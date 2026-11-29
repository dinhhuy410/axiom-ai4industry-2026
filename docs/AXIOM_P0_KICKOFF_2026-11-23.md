# TEAM AXIOM — /kickoff P0 (23/11/2026)

> **Tài liệu điều hành thực thi — DRAFT**. Quyết định **Q40: CONFIRMED bởi Huy**: đóng băng `AXIOM_PROJECT_BLUEPRINT_v0.7.md` ở mức kiến trúc baseline tạm, bắt đầu triển khai P0/P1. Dữ liệu tiến độ, capacity, repo và benchmark **CHƯA ĐƯỢC CUNG CẤP/XÁC MINH**. Không ghi nhận đã giao task, đã merge, đã chạy test, đã gửi thầy hoặc đã đăng ký nếu chưa có bằng chứng.

## 1. Nguồn sự thật và mục tiêu

- `AGENTS.md` → `TEAM_AXIOM_AI_HUY_LEAD_V2.md` → `AXIOM_PROJECT_BLUEPRINT_v0.7.md` (thiết kế tạm đã freeze bởi Q40) → `AXIOM_DECISIONS_v0.8.md` → tài liệu taskboard này.
- Thể lệ `The_le_cuoc_thi_AI_for_Industry_HaUI.pdf`: RAG có knowledge base/index/retrieval; model sinh đáp án ≤7B; offline tại BTC; output trắc nghiệm A/B/C/D; giấy phép hợp lệ; Điều 6 điểm 70/15/10/5.
- Mốc BTC trong PDF: **đăng ký tới 01/12/2026; checkpoint 07–10/12/2026; thi 12–13/12/2026**. BTC có thể cập nhật các mốc.
- **P0: 23/11/2026 (đề xuất thời gian nội bộ)** — tất cả 5 người có code skeleton và test; ghép runner trên mock; có 2 deep reviews mỗi deliverable và whole-team review; packet P0 để trình thầy Kiên. **Không cần public set để code P0**.
- **P1: 24–28/11/2026 (đề xuất)** — local seed KB → BM25 local → eligible local LLM ≤7B → guarded choice → metrics; offline cold start. P1 EXIT chỉ đạt khi có evidence thực.

## 2. Status tại thời điểm kickoff

| Hạng mục | Trạng thái | Chứng cứ/đầu việc xác minh |
|---|---|---|
| Q40: dùng blueprint v0.7 và chuyển sang code | **CONFIRMED — Huy** | Hội thoại ngày 23/11/2026 |
| Khởi động P0 | **GO — CHỈ PHẠM VI TRIỂN KHAI** | Q40; không đồng nghĩa P0 DONE |
| P0 nghiệm thu | **NOT ACCEPTED / CHƯA CÓ EVIDENCE** | 5 PR, tests, 2 reviews, whole-team comments, advisor packet |
| P1 nghiệm thu | **NO-GO** | local RAG, ≤7B/license, offline, benchmarks, review |
| Repo/CI, URL/commit, tests | **CHƯA CÓ DỮ LIỆU TRONG CÁC FILE HIỆN CÓ** | Huy cung cấp link repo; không khẳng định ngoài đời chưa có |
| Skills và capacity của 5 người | **CHƯA XÁC NHẬN** | Mỗi người tự xác nhận giờ P0/P1, kỹ năng, tài nguyên |
| Đăng ký/public set/I-O spec/GPU BTC | **CHƯA XÁC MINH** | Huy đối chiếu email/kênh BTC; người dùng cho biết chưa nhận public set |
| Thầy Kiên — advisor gate P0 | **PENDING / CHƯA CÓ BẰNG CHỨNG ĐÃ GỬI** | Huy soạn/gửi sau review, ghi link phản hồi thật |

## 3. Ownership đã được Huy đồng ý ở mức tạm (Q3)

| Thành viên | Module tự sở hữu và trực tiếp code | Kiểm thử quan trọng |
|---|---|---|
| **Huy** | Runtime/CLI, orchestration, schema/adapter nội bộ, integration tests và failure contract | ID/order bảo toàn; `status=ERROR` khi lỗi; không gán đáp án giả |
| Bình | Seed document manifest, parsing/chunk lineage, local index build input | License/source/checksum; chunk traceability; deterministic fixture |
| Đăng | Retriever BM25 local, tokenizer, source/evidence contract | Top-k có chunk/source/rank; Vietnamese/English/hex/error-code fixtures |
| Hùng | Local LLM adapter, prompt/evidence boundary, MCQ answer validator | A/B/C/D only on success; invalid output/model missing => error |
| Tùng | Eval/benchmark harness, validation, reproducibility + offline smoke checks | Accuracy=N/A nếu thiếu nhãn; latency/failure metrics; independent run |

**Bắt buộc:** Huy có code deliverable của chính mình. Tùng không nhận toàn bộ deploy. Owner tự sửa lỗi module; người khác chỉ hỗ trợ sau khi ước lượng và tái phân công rõ. Thầy Kiên phản biện/gate, không thực hiện backlog.

## 4. Dependency graph/critical path

```text
Today: Huy chốt Question/Evidence/Prediction v0 contracts (owner Huy)
                        | (schema + fixtures)
  +---------------------+---------------------+---------------------+
  |                     |                     |                     |
Bình: seed KB      Đăng: BM25 + stub      Hùng: adapter/MCQ     Tùng: validator
  |                     |                     |                     |
  +---------------------+---------------------+---------------------+
                        |
           Huy: CLI runner + stub integration smoke
                        |
      Two deep reviews/owner + all-to-all technical questions
                        |
    Fix/retest → P0 phase packet → thầy Kiên (PENDING)
                        |
          P1: seed KB → local retriever → local ≤7B
                 → choice → eval → offline cold-start
```

**Chống dependency bottleneck:** Không chờ Bình viết xong full data mới cho Đăng làm; dùng `fixtures`/stubs ngay. Không chờ Hùng tải xong model mới cho Huy code runner. Không đợi Huy tích hợp mới cho Tùng viết harness. Mỗi module owner giữ nguyên interface sau khi Huy công bố contract v0; thay đổi có kiểm chứng bằng tests.

## 5. Capacity: kịch bản minh họa, CHƯA GIAO CHÍNH THỨC

**Đề xuất để tính tải, KHÔNG được coi là giờ thật:** 20 giờ/người trong **toàn bộ P0+P1** (P0: 5h; P1: 15h), không phải 20 giờ/ngày. Nguồn: V2 §5 và Q4. Đơn vị code/test gồm implementation, research, test, debug và tài liệu tối thiểu; effort review gồm deep review và whole-team comments.

| Người | P0 code/test | P0 review | P0 lead | P0 tổng | P1 code/test | P1 review | P1 lead | P1 tổng | P0+P1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Huy** | **3h** | 1h | 1h | **5h** | **9h** | 3h | 3h | **15h** | **20h** |
| Bình | 4h | 1h | 0h | 5h | 12h | 3h | 0h | 15h | 20h |
| Đăng | 4h | 1h | 0h | 5h | 12h | 3h | 0h | 15h | 20h |
| Hùng | 4h | 1h | 0h | 5h | 12h | 3h | 0h | 15h | 20h |
| Tùng | 4h | 1h | 0h | 5h | 12h | 3h | 0h | 15h | 20h |

Huy code/test **12/20h = 60%**, review **4h**, lead/mentor/đăng ký **4h**. Tổng dự kiến 5 người **100h** (P0 25h + P1 75h). Trong ví dụ capacity bằng nhau: chênh lệch effort **0%**. **Utilization thực tế CHƯA TÍNH ĐƯỢC** khi chưa có giờ đã cam kết, khó khăn hoặc kỹ năng từng người.

**Review budget mang tính timebox:** P0 mỗi reviewer tối đa ~2 deep reviews × 20 phút + 4 câu hỏi whole-team × 5 phút = 1h; P1 ~2 × 60 phút + 4 × 15 phút = 3h. Nếu đánh giá thực chất cần lâu hơn, tăng effort và giảm coding/scope hoặc tái cân tải, **không bỏ review hoặc overtime vô hình**.

**Trước khi kích hoạt giao việc:** từng người gửi `Capacity_P0 (23/11)`, `Capacity_P1 (24–28/11)`, `core skill`, `thiết bị/tài nguyên`, `blocker/giờ bận`. Chỉ xác nhận `ASSIGNED` khi `Assigned_i ≤ Capacity_i`; aim lệch ≤10% so trung bình nếu capacity tương đương. Bất kỳ tải >100% capacity là **RED**; chênh tải >15% cần lập phương án cân lại. Người capacity thấp không bị ép làm bằng người khác.

## 6. Nhịp thực thi P0 — 23/11/2026 (giờ VN, đề xuất)

- **Khởi đầu:** Huy gửi contract mock, giao diện module và link repo; đồng thời xác minh biên nhận đăng ký, public set/I-O/GPU từ BTC. Không khóa export chính thức khi BTC chưa có spec.
- **Trong ngày:** 5 owners triển khai 5 skeleton độc lập và test riêng; Huy bảo vệ ít nhất một khối coding tập trung, không bị họp chia nhỏ.
- **Khi code sẵn sàng:** thử `run_inference` trên 4 câu mock, check ID/order/choice/errors; mọi lỗi sửa tại module owner.
- **Cuối P0:** 2 deep reviews/deliverable, mỗi người nhận xét phần của 4 người còn lại, sửa blocker và ghi `ACCEPTED` từng task nếu đủ evidence. Huy tổng hợp Phase Review Packet P0 để xin thầy Kiên phản biện; kết quả PENDING tới khi có phản hồi.
- **Nếu capacity thấp:** không kéo P1 vào P0; cắt việc tối ưu nâng cao, cho P0 kéo thêm một cửa sổ nhỏ và điều chỉnh mốc P1; tuyệt đối không bỏ qua gate để tuyên bố PASS.

## 7. Definition of Done & chứng cứ

**P0 code readiness (KHÔNG phải nghiệm thu):** P0 contract + fixtures đủ rõ; 5 owners biết module và reviewer; capacity được thu để cân việc.

**P0 phase exit/ACCEPTED:** (1) mỗi thành viên, gồm Huy, có PR/commit code tự làm, unit/integration tests và lệnh chạy tái lập; (2) runner mock trả response ID đúng thứ tự, A/B/C/D hoặc nội bộ `ERROR` hợp lệ; (3) 2 deep reviewer khác owner có ghi test/evidence cho từng deliverable; (4) đủ 20 góp ý kỹ thuật có nội dung (5×4); (5) owners sửa blocker; (6) cập nhật actual/remaining hours và retro; (7) P0 packet đã được **gửi thầy Kiên, có bằng chứng gửi** (phản hồi của thầy có thể vẫn `PENDING`). Trạng thái **mentor** theo phản hồi thật, không tự phê duyệt.

**P1 phase exit/ACCEPTED:** tất cả gate P0 + RAG thật từ seed/docs hợp lệ→ index→BM25→ evidence→local LLM ≤7B→MCQ; format hợp lệ; latency/error metrics được ghi; `accuracy=N/A` nếu chưa có eval có nhãn; offline cold-start **PASS** có log; 2 reviewers/owner, all-to-all comments và packet thầy. Một pipeline stub-only **không đủ** đạt P1.

## 8. Rủi ro / quyết định ngay

| Mức | Rủi ro | Owner | Cách xử lý | Điều kiện đưa xuống |
|---|---|---|---|---|
| **RED** | Đăng ký BTC chưa xác minh trước hạn 01/12 | Huy | Kiểm biên nhận/kênh BTC, lưu screenshot/email ID phù hợp | Có biên nhận hợp lệ |
| **AMBER** | Chưa nhận public set dù lịch công bố trong thể lệ là 15/11 | Huy | Hỏi BTC và vẫn code seed KB có giấy phép, không giả định đã phát hành | Có nguồn chính thức hoặc thông tin trả lời |
| **AMBER** | Capacity/skills của 5 người chưa được xác nhận | Huy + tất cả | Thu bảng năng lực và giờ, tính utilization, giảm scope khi vượt | 5/5 phản hồi và board cân |
| **AMBER** | Không có repo/tests được đưa cho AI để kiểm | Mỗi owner; Huy tổng hợp | Link PR/CI/log; không giả định nhóm chưa viết code | Evidence truy xuất được |
| **RED nếu tới P1** | Local model ≤7B / offline chưa chứng minh | Hùng + Tùng | Sàng lọc license/params, setup local; chạy cold-start | License + offline logs PASS |
| **AMBER** | Chưa rõ schema I/O/GPU/timebox BTC | Huy | Theo dõi thông tin BTC; tạm dùng schema nội bộ/adapter | Có spec/hardware được đối chiếu |

## 9. Advisor gate P0 (sau khi peer review)

- **Người chuẩn bị/gửi:** Huy; **thầy Kiên:** reviewer/advisor; trạng thái hiện tại `PENDING / CHƯA GỬI`.
- Packet 1–2 trang: mục tiêu, deliverables 5 người, PR/tests, benchmarks hoặc `N/A`, reviews, workload, rủi ro, kiến trúc, phase tiếp theo.
- Tối đa 3 câu hỏi đề xuất gửi thầy: (1) BM25-first + seed KB khi thiếu public set có rủi ro lĩnh vực nào? (2) mini-eval và review nhãn có tránh thiên lệch/overfit? (3) tiêu chí nào cần nâng ưu tiên khi BTC cung cấp hardware/I-O muộn?
- Thầy chưa phản hồi → `PENDING`, **không** ghi APPROVED. Các tác vụ không phụ thuộc phê duyệt có thể tiếp tục để bảo vệ deadline nhưng phải ghi rủi ro.

## 10. Mẫu dữ liệu cần bổ sung bởi Huy và 5 người (đừng giả định)

```md
Ngày khảo sát: 23/11/2026
Huy: P0 capacity __h; P1 capacity __h; kỹ năng __; tài nguyên __; blocker __
Bình: P0 capacity __h; P1 capacity __h; kỹ năng __; tài nguyên __; blocker __
Đăng: P0 capacity __h; P1 capacity __h; kỹ năng __; tài nguyên __; blocker __
Hùng: P0 capacity __h; P1 capacity __h; kỹ năng __; tài nguyên __; blocker __
Tùng: P0 capacity __h; P1 capacity __h; kỹ năng __; tài nguyên __; blocker __
Repo/branch policy: __ | Đã đăng ký? biên nhận: __
Nguồn public set / I-O / GPU BTC: __ | Thầy Kiên có thể duyệt khi nào: __
```

**Bước tiếp theo (người chịu trách nhiệm):** **Huy** thu đủ 5 phản hồi capacity + repo/đăng ký, điều chỉnh taskboard, tự viết runtime CLI/integration test trong P0. Các owner khác tự code module, có 2 deep reviewers; packet cho thầy sau khi code/review có bằng chứng.
