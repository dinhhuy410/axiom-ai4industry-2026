# Team AXIOM — Glossary (Domain AI4Industry)

> BẢN CẬP NHẬT · 11/12/2026 (UTC+7) · Q1–Q60 đã được Huy chốt về phương pháp. Chưa được phép ghi repository; không phải nghiệm thu, cam kết capacity, mentor approval hoặc release GO.

Từ vựng thống nhất khi viết task, dữ liệu, báo cáo và phản biện. Chỉ gồm khái niệm miền nghiệp vụ, không mô tả schema, endpoint hay cách cài đặt.

## Đề thi và kết quả

**Câu hỏi tình huống (Technical Scenario Question)**:
Một yêu cầu xác định phương án đúng dựa trên mô tả sự cố, bối cảnh vận hành hoặc triệu chứng kỹ thuật, có thể kèm log, sơ đồ hay thông số.
_Avoid_: prompt (khi nói về dữ liệu đề thi)

**Câu hỏi trắc nghiệm (MCQ)**:
Câu hỏi yêu cầu chọn một hoặc nhiều phương án được gắn nhãn theo quy định của đề; không mặc định mọi dạng có đúng bốn lựa chọn.
_Avoid_: câu hỏi tự luận

**Phương án lựa chọn (Choice)**:
Một phương án có nhãn do đề quy định; một Choice không nhất thiết là toàn bộ Answer.
_Avoid_: đáp án đầy đủ khi đề cho phép nhiều lựa chọn

**Đáp án (Answer)**:
Lựa chọn hoặc tập lựa chọn được yêu cầu để trả lời một câu hỏi.
_Avoid_: đoạn giải thích, điểm số

**Loại câu hỏi (Question Type)**:
Phân loại theo cách đề yêu cầu biểu đạt đáp án.
_Avoid_: chủ đề câu hỏi, phương pháp suy luận

**Một đáp án (Single-choice)**:
Câu hỏi yêu cầu chọn đúng một phương án.
_Avoid_: multiple-choice

**Nhiều đáp án (Multiple-choice)**:
Câu hỏi cho phép chọn nhiều phương án, số lượng theo quy định đề.
_Avoid_: một đáp án duy nhất

**Đúng/sai (True/False)**:
Câu hỏi yêu cầu đánh giá tính đúng hoặc sai của một mệnh đề. Cấu trúc nhóm nhiều mệnh đề chờ BTC xác nhận.
_Avoid_: mặc định nhóm mệnh đề là multiple-choice

**Câu tính toán (Calculation Question)**:
Câu hỏi cần phép tính để suy ra đáp án; có thể giao cắt với các loại câu hỏi theo cách biểu đạt đáp án.
_Avoid_: một dạng đáp án số độc lập khi đề chưa quy định

**Public Set**:
Tài liệu tri thức và bộ câu hỏi mẫu do BTC công bố để phát triển, thử nghiệm trước thi; sự hiện diện của corpus không chứng minh đã nhận bộ câu hỏi mẫu.
_Avoid_: seed dataset, mock set

**Kho tài liệu BTC (BTC Knowledge Corpus)**:
Tập tài liệu tri thức do BTC cung cấp để xây kho tri thức cho cuộc thi.
_Avoid_: public sample questions

**Câu hỏi mẫu BTC (Public Sample Questions)**:
Các câu hỏi do BTC công bố làm mẫu, khác với tài liệu tri thức và câu hỏi do đội tự tạo.
_Avoid_: corpus, mini-eval tự xây

**Private Set**:
Bộ câu hỏi chưa công bố, được BTC cấp trong ngày thi theo quy định để đánh giá.
_Avoid_: holdout tự tạo

## Tri thức và bằng chứng

**Kho tri thức (Knowledge Base)**:
Tập tài liệu kỹ thuật có xuất xứ rõ ràng, được tổ chức để hệ thống truy xuất phục vụ trả lời câu hỏi.
_Avoid_: đáp án hard-code

**Bằng chứng truy xuất (Retrieved Evidence)**:
Đoạn nội dung được truy xuất cho một câu hỏi, gắn với nguồn kiểm tra được; ứng viên bằng chứng chưa chắc hỗ trợ đáp án.
_Avoid_: ground-truth

**Bằng chứng từ OCR (OCR-derived Evidence)**:
Bằng chứng có nguồn từ nội dung số hóa của tài liệu scan và có thể đối chiếu lại vùng tài liệu gốc.
_Avoid_: văn bản đã chắc chắn chính xác

**Seed Knowledge Base**:
Kho tri thức thử nghiệm hợp lệ được đội chuẩn bị trước tài liệu chính thức.
_Avoid_: Public Set

**Mock Set**:
Tập đầu vào giả lập kiểm hợp đồng và luồng phần mềm, không đo năng lực đề thật.
_Avoid_: official benchmark

**Mini-eval có kiểm chứng**:
Tập câu hỏi nhỏ đội tự xây, có đáp án và căn cứ được người review đối chiếu.
_Avoid_: điểm private dự kiến

**Manifest nguồn tri thức (Knowledge Provenance Manifest)**:
Bản ghi xuất xứ, quyền sử dụng và phiên bản nguồn tài liệu, hỗ trợ truy vết và kiểm hợp lệ.
_Avoid_: danh mục không có căn cứ nguồn

**Evidence liên quan (Relevant Evidence)**:
Đoạn tri thức được kiểm chứng là thực sự hỗ trợ giải một câu hỏi.
_Avoid_: top-k result chưa kiểm chứng

**Holdout Eval Set**:
Phần câu hỏi có nhãn dành riêng khỏi quá trình chọn và tinh chỉnh hệ thống để kiểm khả năng tổng quát hóa.
_Avoid_: private set BTC

**Khối tri thức (Knowledge Chunk)**:
Đơn vị nội dung trích từ một tài liệu nguồn để truy xuất, giữ mối liên hệ với ngữ cảnh gốc.
_Avoid_: đoạn văn ngẫu nhiên không nguồn

**Bằng chứng không đủ (Weak Evidence)**:
Có đoạn tri thức truy xuất nhưng chưa đủ căn cứ hỗ trợ lựa chọn đáp án.
_Avoid_: No Evidence

**Không có bằng chứng (No Evidence)**:
Retrieval không trả đoạn tri thức dùng được cho câu hỏi.
_Avoid_: Weak Evidence

**Nhãn đang tranh chấp (Disputed Label)**:
Nhãn đáp án có bất đồng chưa giải quyết bằng chứng cứ và kiểm tra độc lập; chưa là nhãn chuẩn để tính accuracy.
_Avoid_: ground truth đã duyệt

**Tập chỉnh sửa (Development Set)**:
Phần câu hỏi đánh giá dùng thử và điều chỉnh hệ thống trong phát triển, khác holdout.
_Avoid_: private set BTC

**Gói bằng chứng (Evidence Context)**:
Những đoạn tri thức được chọn làm bối cảnh một lần trả lời; vẫn truy vết được nguồn và không mặc nhiên liên quan.
_Avoid_: nhãn đáp án, toàn bộ KB

**Trạng thái bằng chứng (Evidence Status)**:
Phân biệt không có kết quả, có kết quả chưa đủ căn cứ và chưa thể kết luận chất lượng.
_Avoid_: điểm BM25 là độ đúng

**Hoán vị phương án (Option Permutation)**:
Phiên bản cùng câu hỏi đổi vị trí phương án và ánh xạ lại nhãn đáp án, giữ nguyên nội dung đúng.
_Avoid_: thay đổi nội dung đáp án chuẩn

**Rò rỉ tập đánh giá (Evaluation Leakage)**:
Nội dung hoặc nhãn dành để kiểm tra độc lập lại ảnh hưởng đến lựa chọn, tinh chỉnh hoặc học hệ thống.
_Avoid_: sử dụng tập dev đúng mục đích

## Quy trình thi và nghiệm thu

**Ứng viên phát hành (Release Candidate)**:
Phiên bản đề nghị thay baseline sau khi có bằng chứng kiểm thử và được xem xét nghiệm thu; chưa mặc nhiên là bản thi.
_Avoid_: bản đã duyệt

**Cổng nâng phiên bản (Promotion Gate)**:
Điểm kiểm soát ứng viên đủ bằng chứng chính xác, ổn định, tuân thủ và review để thay baseline.
_Avoid_: accuracy tăng đơn lẻ

**Diễn tập offline từ khởi động sạch (Offline Cold-start Rehearsal)**:
Xác minh hệ thống bắt đầu và trả lời bài thử khi không có Internet, không dựa vào phiên chạy sẵn.
_Avoid_: chỉ tắt Internet sau khi model đã tải xong

**Trạng thái lỗi suy luận (Inference Failure)**:
Một lần xử lý không tạo được Answer hợp lệ; không được che bằng một nhãn giả.
_Avoid_: đáp án mặc định

**Lượt câu hỏi (Question Turn)**:
Một lượt trả lời câu hỏi trong trận đấu theo giới hạn thời gian và quy tắc của BTC.
_Avoid_: thời gian model sinh token

**Checkpoint**:
Gói báo cáo kỹ thuật và mã nguồn/hệ thống bản nháp nộp BTC để kiểm hợp lệ.
_Avoid_: sản phẩm đã được chấp thuận

**Baseline**:
Phiên bản tối thiểu chạy đầu-cuối làm mốc so sánh cho thử nghiệm sau.
_Avoid_: mô hình tốt nhất

**Phase Review Packet**:
Bản tổng hợp kết quả, test, review, công sức và rủi ro phase lớn để thầy Kiên phản biện.
_Avoid_: xác nhận đã duyệt

**Acceptance Evidence**:
Mã nguồn, test, log, số đo hoặc biên bản đủ để tái kiểm deliverable.
_Avoid_: báo miệng hoàn thành

**Design Freeze**:
Chốt phương pháp thiết kế, chỉ mở lại khi có thay đổi yêu cầu, blocker hoặc rủi ro nghiêm trọng.
_Avoid_: code accepted, release GO

**Owner**:
Người chịu trách nhiệm cuối cùng về deliverable, sửa lỗi và bàn giao.
_Avoid_: người hỗ trợ không có ownership

**Reviewer**:
Người khác owner kiểm chứng độc lập và ghi bằng chứng.
_Avoid_: người chỉ xác nhận bằng lời

**Effort**:
Thời gian thực tế làm việc cho đội gồm code, nghiên cứu, test, review, tài liệu và điều phối.
_Avoid_: số commit hoặc dòng code

**Capacity**:
Quỹ giờ thực sự có thể dành cho công việc do từng người xác nhận.
_Avoid_: quỹ giờ giả định


**OCR (Optical Character Recognition)**:
Chuyển nội dung scan thành văn bản có thể truy xuất; kết quả cần đối chiếu ảnh gốc, đặc biệt số, ký hiệu, đơn vị, bảng, công thức.
_Avoid_: text gốc đã được xác minh

**Trang PDF / trang in (PDF page / Printed page)**:
Trang vật lý 1-based của file và số trang in trong sách; không đồng nhất. PDF 16 tương ứng trang in 1 theo kiểm tra mẫu.
_Avoid_: page không rõ hệ quy chiếu

**Exact-match nhiều đáp án (Multi exact-match)**:
Metric nội bộ đúng khi tập lựa chọn dự đoán bằng tập nhãn chuẩn, không phụ thuộc thứ tự; không mặc định là cách BTC chấm.
_Avoid_: partial credit chính thức

**Trận đối kháng (Head-to-head match)**:
Đúng ghi điểm, sai chuyển lượt, tối đa 90 giây/câu theo slide tháng 12; thời điểm bắt đầu/kết thúc và tie-break chờ BTC.
_Avoid_: chấm batch offline theo lịch cũ
