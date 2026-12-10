# Team AXIOM — Decision Log v0.9

> BẢN NHÁP REVIEW · 10/12/2026 (UTC+7) · Q1–Q60 đã được Huy chốt về phương pháp. Chưa được phép ghi repository; không phải nghiệm thu, cam kết capacity, mentor approval hoặc release GO.

## 1. Cách đọc và lịch sử

- `CONFIRMED` nghĩa là Huy xác nhận phương pháp, không đồng nghĩa code PASS, review, nghiệm thu hay quyền ghi. `SUPERSEDED (một phần)` giữ lịch sử và chỉ rõ quyết định mới thay phần xung đột.
- Q1–Q39 được ghi nhận 22/11/2026; Q40 23/11/2026. Bảng dưới tái trình bày đầy đủ 40 quyết định từ [Decision Log v0.8](https://github.com/dinhhuy410/axiom-ai4industry-2026/blob/main/docs/AXIOM_DECISIONS_v0.8.md), blob `1c10af766ac8cdf4e13a048a43c3f2e4105c94bf`. Bản gốc vẫn là lịch sử, không ghi đè.
- Q41–Q59: theo các lượt xác nhận và change-set ngày 09/12. Q60: Huy đồng ý trong cuộc trò chuyện ngày 10/12/2026.

## 2. Q1–Q40 — CONFIRMED (lịch sử)

| ID | Mã | Nội dung đã chốt | Giới hạn / cập nhật hiện hành |
|---|---|---|---|
| Q1 | SCOPE-01 | Modular offline RAG end-to-end trên mock/seed trước public set. | Mock là test luồng, corpus chính đã nhận theo Q41. |
| Q2 | DATA-01 | Seed KB giấy phép hợp lệ; mini-eval có người xác minh; mock tách riêng. | Không coi mock hoặc eval tự xây là đề BTC. |
| Q3 | TEAM-01 | Ownership Huy/runtime, Bình/data, Đăng/retrieval, Hùng/model, Tùng/eval. | Ownership/skills được xác nhận cho P0/P1 cũ; capacity mới chưa có. |
| Q4 | CAPACITY-01 | Kịch bản 20h/người P0/P1 chỉ để ước lượng. | Lịch cũ đã hết; 22h/người 30/11–03/12 cũng hết hiệu lực; Q52. |
| Q5 | GATE-01 | Packet trình thầy Kiên sau P0/P1. | PENDING khi chưa có phản hồi. |
| Q6 | CONTRACT-02 | Question/Evidence/Prediction nội bộ, output adapter BTC. | Q47/Q53 mở rộng v2, giữ v1. |
| Q7 | RETRIEVAL-02 | Local retriever, so BM25/dense/hybrid bằng ablation. | Q13/Q55: BM25 trước. |
| Q8 | MODEL-02 | Chọn model qua ≤7B/offline/license, accuracy/tài nguyên/ổn định. | Model ID, engine và quantization chờ đo. |
| Q9 | EVAL-02 | Mock test khác mini-eval có nhãn review; thiếu nhãn accuracy N/A. | Q57 mở rộng metric. |
| Q10 | MEDIA-02 | Giữ attachments; báo unsupported; OCR/vision quyết định sau. | OCR corpus theo Q41/Q48; attachment đề thi vẫn TBD. |
| Q11 | OFFLINE-02 | Offline smoke test là gate P1. | Chưa có PASS được xác minh. |
| Q12 | PROVENANCE-03 | Manifest origin/license/version/checksum; nguồn chưa rõ quyền không ingest. | Q54 mở rộng kiểm trang; quyền phân phối là riêng. |
| Q13 | SPARSE-FIRST-03 | BM25 local làm retriever baseline P1; dense/hybrid nếu ablation chứng minh. | Q55 giữ nguyên. |
| Q14 | QUERY-ABLATION-03 | So stem-only và stem+options trên cùng tập. | Chưa có kết quả. |
| Q15 | MODEL-SHORTLIST-03 | Gate ≤7B/license/offline/hardware rồi benchmark model chính/dự phòng. | Q56 tối đa hai ứng viên; rollback nếu BTC cho phép. |
| Q16 | CHOICE-GUARD-03 | Prompt evidence, parser/constrained choice, retry hữu hạn, không hard-code fallback. | Q53 mở rộng cardinality và nhãn. |
| Q17 | EVAL-PROTOCOL-03 | Mini-eval có đáp án/nguồn/review, holdout khi đủ, error taxonomy. | Q57 cụ thể hóa. |
| Q18 | REPRO-03 | Ghi commit/config/data/hardware; fresh-process offline smoke P1. | Cần log. |
| Q19 | CHUNK-STRUCTURE-04 | Cắt chunk theo cấu trúc, giữ bảng/log/mã lỗi, liên kết nguồn. | Q48/Q54 thêm layout/formula; chưa khóa size/overlap. |
| Q20 | TOKEN-ROBUSTNESS-04 | Test tokenizer Việt/Anh, IP, mã lỗi, tên thiết bị. | Chưa khóa normalize. |
| Q21 | EVIDENCE-METRICS-04 | Nhãn relevance; Recall@k/MRR riêng answer accuracy/latency. | Chỉ tính khi có nhãn kiểm chứng. |
| Q22 | EVIDENCE-FALLBACK-04 | So strict-evidence với LLM-prior khi rỗng/yếu, ghi trạng thái. | Q35 mặc định OFF; không gọi prior là grounded. |
| Q23 | UNTRUSTED-EVIDENCE-04 | Evidence là dữ liệu không đáng tin như chỉ dẫn; test injection. | Không hứa chống injection tuyệt đối. |
| Q24 | MODEL-FAIR-TEST-04 | Cùng eval/prompt policy/hardware/điều kiện đo khi so model. | Không xếp hạng trực tiếp khác máy. |
| Q25 | LABEL-ADJUDICATION-04 | Hai review nhãn độc lập; DISPUTED chờ chứng cứ; holdout không tune. | Q57 áp dụng các dạng câu. |
| Q26 | HERMETIC-RELEASE-04 | Manifest artifact/dependency local, fresh-start offline và adapter BTC. | Q51/Q58 Docker Hub + Compose, quyền staging/pull. |
| Q27 | EVIDENCE-CONTRACT-05 | Source/chunk/span/query variant/rank/raw score/selected reason; không so raw score khác retriever. | Q54 thêm vị trí trang. |
| Q28 | CONTEXT-ASSEMBLY-05 | Dedup, giữ bảng/log, giới hạn token, test mất nội dung khi cắt. | Chưa khóa budget. |
| Q29 | FALLBACK-GATING-05 | Phân biệt no_evidence/weak_evidence, ngưỡng fallback chỉ chọn bằng mini-eval có nhãn. | Q35 OFF baseline. |
| Q30 | OPTION-BIAS-05 | Hoán vị options, ánh xạ lại nhãn chuẩn, test bias/parser. | Q53 mở rộng sang tập lựa chọn; không hoán vị nhóm mệnh đề khi chưa rõ semantics. |
| Q31 | SPLIT-LEAKAGE-05 | Near-duplicate, chia dev/holdout theo nhóm nguồn/chủ đề, không tune holdout lặp. | Cần labels và split log. |
| Q32 | BUDGET-POLICY-05 | Timeout/retry/log/error policy; cấu hình từ hardware/limit, không đáp án giả. | Q49/Q58 90s BTC; 60s server và p95≤20s là mục tiêu thử. |
| Q33 | RELEASE-GATE-05 | Baseline checksum, benchmark/review trước promote, restore offline, freeze đúng chuẩn BTC. | Q51/Q58 thêm image digest, permissions. |
| Q34 | PACKING-POLICY-06 | So rank_only với rank+dedup/diversify cùng token budget/eval split. | Chưa đo. |
| Q35 | FALLBACK-SAFE-06 | LLM-prior OFF baseline; bật chỉ khi mini-eval có review chứng minh lợi ích, không tăng rủi ro. | Huy chốt flag, không hard-code. |
| Q36 | OPTION-ROBUSTNESS-06 | Permutation regression bắt buộc khi đổi prompt/model; voting/ensemble sau benchmark. | Q56 không ensemble baseline. |
| Q37 | PROMOTION-CRITERIA-06 | Paired dev-eval, regression, offline/license và review; không tune holdout. | Đăng ký gate trước mở holdout. |
| Q38 | FAILURE-CONTRACT-06 | Test thiếu index, model load failure, invalid choice, timeout, partial batch; không che lỗi bằng A–D. | Q53 v2 choices=[] ERROR; adapter BTC TBD. |
| Q39 | RELEASE-REHEARSAL-06 | P1 offline cold-start; P3 restore manifest/checksum máy sạch có hai reviewer độc lập. | Q58 bổ sung deployment one-command. |
| Q40 | EXECUTION-FREEZE-07 | 23/11: chốt Blueprint v0.7 làm baseline phương pháp, chuyển P0/P1, Huy vẫn code; mở lại khi BTC/benchmark/blocker. | Đã mở lại bởi BTC tháng 12; Q60 thay freeze, không xóa lịch sử. |

## 3. Q41–Q45 — CONFIRMED

- Q41 BTC-CORPUS-08: OCR giáo trình BTC, provenance và kiểm chất lượng trước thi; no online retrieval khi thi.
- Q42 ANSWER-DOMAIN-08: mở rộng Question/Prediction cho single/multi/true-false, calculation tách kiểu suy luận; bảo toàn regression T01.
- Q43 WEB-DEPLOY-08: web tối giản, FastAPI theo hướng đã đồng ý, Docker Hub/Compose một lệnh.
- Q44 OPTIMIZATION-08: OCR → baseline → eval → cải tiến đo được; compliance là hard gate.
- Q45 REPLAN-08: mốc BTC mới, giữ ownership/review rotation, xác nhận capacity mới trước khi giao.

## 4. Q46–Q52 — CONFIRMED

Q46 Handoff: nghiệm thu #2 theo DoD cũ, tách thay đổi contract; chuẩn bị OCR/model/eval/API mock độc lập không chờ full P0. Không tự merge PR hoặc mở khóa task khi chưa có bằng chứng/capacity.
Q47 Domain: Choice = nhãn phương án; Answer = tập lựa chọn hợp lệ (single/multi/true-false đơn); nhóm mệnh đề đúng/sai là trường hợp chờ BTC, không giả định tương đương multi. v1 adapter giữ `choice`; v2 dùng `choices`, `question_type` rõ, lỗi choices=[]; không có 2 trường cạnh tranh làm nguồn sự thật. Câu tính toán là reasoning tag, không phải dạng output. UNKNOWN/ambiguous báo lỗi hoặc cần input rõ; chờ BTC quyết định format chính thức.
Q48 Corpus: so hai ứng viên OCR trên 15–20 trang đại diện, có dòng văn bản, bảng, công thức, sơ đồ; kiểm ký tự/đơn vị/bit; chọn theo lỗi trọng yếu + effort; chạy toàn bộ 271 trang, manifest trạng thái từng trang, không bỏ âm thầm. Page PDF 1-based khác số trang in. Đính vị trí nguồn, bản OCR raw và corrected; chưa khóa công cụ/ngưỡng.
Q49 Runtime: web/API thin adapter dùng cùng runner; warm model, readiness kiểm model/index, one request active mặc định, queue bị giới hạn, tài nguyên lỗi minh bạch. Đề xuất p95 ≤20s, deadline toàn lượt 90s, server budget 60s tạm để chừa 30s thao tác/hiển thị; đo từ nhận câu ở app, BTC phải làm rõ lúc bắt đầu tính giờ. Retry hữu hạn trong deadline, cancel inference thực, test câu tiếp theo sau timeout.
Q50 Eval: tập tự xây hợp lệ, có nguồn/trang và 2 kiểm chứng nhãn; dev/holdout tách theo nhóm near-duplicate; exact-set match multi là metric nội bộ bảo thủ; true-false từng mệnh đề nếu có spec, báo cáo separately; tính lỗi/timeout trên mẫu số toàn bộ, không loại lỗi; không giả định metric BTC. Calculator local whitelist, không eval/exec, điều kiện/đơn vị rõ, không hard-code Q→A.
Q51 Release/compliance: image pin digest hoặc tag bất biến kèm digest/manifest; BTC có quyền pull, model/index có sẵn trước offline runtime, không network inference; không push công khai corpus/OCR/index khi chưa có quyền. GPU mapping/Compose syntax phụ thuộc BTC; test fresh server, readiness, rollback và mất mạng outbound nhưng giữ đường vào app. Không dùng `network_mode: none` nếu app cần nhận HTTP. Chưa có quyền phân phối hoặc GPU spec thì release gate BLOCKED.
Q52 Capacity/replan: thu giờ còn lại từng người đến 15/12, lịch bận, giờ review/lead/docs/đóng gói và actual effort cũ; thêm 16–18/12 riêng cho nộp/diễn tập/thi. Chỉ giao sau cân tải, mục tiêu 10% lệch nếu capacity tương đương; không vượt capacity; Huy 50–65% code/testing; reserve 10–15% nếu đủ, nếu thiếu cắt optional.

## 5. Q53–Q59 — CONFIRMED

- **Q53 CONTRACT-VALIDATION-09:** Chốt invariant v2: `question_type` bắt buộc tại seam v2, nhãn options duy nhất, giữ nguyên ID và nội dung. `single_choice` và true/false đơn phải có đúng một nhãn có trong options; multi chọn tập không rỗng, không trùng, không ngoài options; cho phép một nhãn ở multi nếu đề không quy định số lượng tối thiểu khác. `choices` theo thứ tự options để serialize ổn định; lỗi `choices=[]`, `status=ERROR`, error_code; không tự suy ra type từ văn bản mơ hồ. Adapter v1 dùng `choice` scalar, không mất dữ liệu khi chuyển single; từ chối chuyển multi sang v1. True/false nhiều mệnh đề và nhãn chính thức chờ BTC. TDD: giữ 13 regression methods hiện có; thêm type/cardinality, duplicate/out-of-range, unknown type, order/permutation, v1/v2 equivalence. Không coi type `calculation` là answer format.
- **Q54 CORPUS-QA-09:** Pilot 15–20 trang; đối chiếu cùng các vùng mẫu, CER trên text có bản chép kiểm chứng, lỗi số/dấu/đơn vị và cấu trúc bảng/công thức riêng; tốc độ/effort ghi rõ. Mỗi trang 1-based có trạng thái OK/REVIEW/FAILED/EXCLUDED_WITH_REASON, hash nguồn và liên kết vị trí. Tất cả 271 trang accounted; không đồng nghĩa 271 trang OCR đúng. Hai reviewer độc lập kiểm pilot, mọi lỗi trọng yếu đã phát hiện phải sửa hoặc ghi blocker; không index đoạn lỗi trọng yếu chưa xử lý. Dùng correction có provenance, không biến câu/đáp án eval thành KB. Ngưỡng CER định lượng sau pilot; không cam kết tỷ lệ OCR chưa đo.
- **Q55 RETRIEVAL-BASELINE-09:** Giữ BM25 local làm baseline đã chốt Q13, cấu trúc section/table/formula, Unicode và mã kỹ thuật; thử stem và stem+options trên cùng dev. Khảo sát top_k 3/5/8 như ứng viên, cùng ngân sách context và model; nếu model chưa chốt thì chỉ kiểm retrieval relevance trước. Hybrid/rerank chỉ thử sau baseline chạy và có capacity; chọn bằng exact accuracy/retrieval metric có nhãn/latency, không tune holdout. Không bắt buộc embedding/vector DB.
- **Q56 MODEL-SELECTION-09:** Hùng shortlist tối đa hai ứng viên open-weight có model ID/revision/license, xác minh tổng tham số gốc ≤7B (quantization không làm model lớn thành hợp lệ), thử offline engine phù hợp phần cứng phát triển và sau đó BTC. So cùng dev, prompt policy/context, hardware và giới hạn thời gian; kiểm parser v2/timeout/VRAM. Chọn một primary và artifact rollback hợp lệ khi được BTC cho phép, không ensemble hoặc fine-tune ở baseline. Không chốt model/quant/runtime version hoặc GPU mapping trước số liệu; không tự đổi weights sau checkpoint.
- **Q57 EVAL-PROTOCOL-09:** Ưu tiên tập nhỏ kiểm được nhãn; mục tiêu ứng viên 40 câu: 24 dev + 16 holdout theo nhóm nội dung, phủ 5 chương, single/multi/TF và ít nhất 8 calculation (tag giao cắt, không cộng thêm vào tổng). Mỗi câu có nguồn/trang, đáp án, phép tính nếu cần và hai reviewer độc lập; loại DISPUTED trước freeze, báo số loại. Nếu thiếu thời gian, giảm số câu có nhãn thay vì bỏ review hoặc chia trùng nhóm; không tuyên bố đại diện private set. Exact-set trên multi, TF đơn exact match, nhóm mệnh đề theo BTC TBD; lỗi/timeout là sai trong mẫu số các câu có nhãn đã khóa. Dev dùng chọn candidate; holdout dùng xác minh sau khi khóa candidate, không tune lặp; báo counts cùng tỷ lệ, latency p50/p95/max, timeout/error count; p95 ≤20s, app budget 60s là mục tiêu thử, giới hạn BTC 90s/lượt. Calculator chỉ hàm whitelist kiểm đơn vị và trace, thử với tham số mới, không lookup đáp án.
- **Q58 SERVING-RELEASE-09:** App một request active mặc định (queue giới hạn), `/health` liveness và `/ready` chỉ true nếu model/index loaded, API nội bộ POST `/answer`, UI nhập câu và type rõ, trả Answer + nguồn + trạng thái, assets local không CDN. Không coi API này là spec BTC. Cancel/kill được worker quá hạn, test request tiếp theo; đo thời gian nhập/hiển thị riêng trong rehearsal. Image fixed digest, manifest checksum và license, quyền pull/staging được BTC xác nhận; test fresh deployment chỉ dùng `docker-compose up -d` sau các bước staging BTC cho phép; sau pull cắt outbound mà giữ inbound HTTP, không preload cache ngầm từ host; rollback thử trước thi. Chưa xác nhận 9006/AXIMO, GPU/driver/Compose, deadline Docker/slide, quyền corpus, operator/scoring/format; giữ blocker chứ không mở release. Không công khai hoặc đính secret vào image/compose.
- **Q59 SCOPE-GATE-09:** Lịch nội bộ ứng viên P0 recovery 09–10/12, P1 real baseline 10–13/12, P3 release 14–15/12; dành 16/12 nộp, 17/12 rehearsal, 18/12 thi. Không hứa hoàn tất P2 riêng nếu capacity thiếu; sửa lỗi bắt buộc theo bằng chứng trong P1/P3, chỉ mở P2 có đủ effort và review/mentor gate. Freeze ưu tiên mandatory: true RAG, OCR QA, local ≤7B, format rõ, time guard, offline, deploy, report/slide, 2 reviews + team review. Optional: hybrid/rerank, fine-tune, ensemble, UI decoration. Mọi issue giữ lịch sử, không tự kích hoạt khi chưa có capacity mới. Không đánh dấu Accepted hoặc bỏ gate chỉ vì sát hạn.

## 6. Q60 / DESIGN-FREEZE-10 — CONFIRMED (10/12/2026)

Huy xác nhận đóng thiết kế phương pháp Q1–Q60, kết thúc grill-with-docs và chuyển sang chuẩn bị Execution. Chủ module lựa chọn các thông số có thể đảo ngược bằng protocol đã duyệt, lưu config/log/test/review. Huy giữ quyền chốt promote, thay interface, ownership, release policy. Chỉ mở lại thiết kế khi có cập nhật BTC, blocker thực nghiệm hoặc rủi ro nghiêm trọng. Không mở vòng grilling về thông số chưa đo.

**Ranh giới quyền:** chỉ tạo bản nháp để Huy review; không ghi repository, không merge PR, không assign thêm việc khi chưa có capacity. Không đồng nghĩa P0/P1 ACCEPTED, advisor APPROVED, release GO.

## 7. Supersession và evidence

| Nội dung lịch sử | Hiện hành |
|---|---|
| Single A/B/C/D là toàn bộ miền đáp án | Q42/Q47/Q53: v1 giữ cho regression; v2 single/multi/TF đơn; format BTC và nhóm mệnh đề chưa xác nhận |
| Chưa có corpus BTC, seed làm dữ liệu thử | Q41/Q48/Q54: corpus scan đã có; seed/mock vẫn độc lập |
| Lịch 07–10/12 checkpoint, 12–13/12 thi | Slide tháng 12: 16/12 checkpoint, 18/12 thi, 19/12 trao giải |
| Packaging TBD | Q43/Q51/Q58: Docker Hub/Compose đã yêu cầu; quyền pull/staging/GPU/port/hạn nộp còn mở |
| Capacity 20h giả định, 22h đã cam kết kỳ cũ | Q52: không tái sử dụng cho kỳ mới; 36h kịch bản vòng 9 cũng không phải capacity |
| Q40 freeze v0.7 | Q60 freeze phương pháp v0.8, chỉ mở lại theo trigger có bằng chứng |
| 70/15/10/5 theo Điều 6 | Giữ định hướng nội bộ; cách áp dụng trong đối kháng chờ BTC, không bịa rubric |

Trạng thái runtime mới nhất do Huy báo và các blocker hiện hành xem [Handoff 11/12](AXIOM_RUNTIME_HANDOFF_2026-12-11.md); roadmap vận hành xem [V3](../TEAM_AXIOM_AI_HUY_LEAD_V3.md). Không biến số liệu mục tiêu thành kết quả. Không có quyết định phương pháp nào đang chờ grilling; cấu hình và quyết định GO còn cần dữ liệu thực.
