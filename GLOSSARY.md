# Team AXIOM — Glossary (Domain AI4Industry)

Từ vựng thống nhất khi viết task, dữ liệu, báo cáo và phản biện hệ thống RAG trả lời tình huống kỹ thuật công nghiệp. Chỉ gồm khái niệm miền nghiệp vụ/đề thi, không mô tả chi tiết cài đặt.

## Đề thi và kết quả

**Câu hỏi tình huống (Technical Scenario Question)**:
Một yêu cầu xác định phương án đúng dựa trên mô tả sự cố, bối cảnh vận hành hoặc triệu chứng kỹ thuật, có thể kèm log, sơ đồ hay thông số.
_Avoid_: prompt (khi nói về dữ liệu đề thi)

**Câu hỏi trắc nghiệm (MCQ)**:
Câu hỏi tình huống cùng bốn phương án được gắn nhãn A, B, C, D, trong đó hệ thống phải chọn một phương án.
_Avoid_: câu hỏi tự luận

**Phương án lựa chọn (Choice)**:
Một trong bốn nhãn A/B/C/D đại diện cho câu trả lời cuối cùng của hệ thống.
_Avoid_: đoạn giải thích (khi nói về output được chấm)

**Public Set**:
Tài liệu tri thức và bộ câu hỏi mẫu do BTC công bố để các đội phát triển, thử nghiệm hệ thống trước ngày thi.
_Avoid_: seed dataset, mock set

**Private Set**:
Bộ câu hỏi chưa được công bố, được BTC cấp cho đội trong ngày thi chính thức để đánh giá kết quả.
_Avoid_: bộ validation tự tạo

## Tri thức và bằng chứng

**Kho tri thức (Knowledge Base)**:
Tập tài liệu kỹ thuật có xuất xứ rõ ràng, được tổ chức để hệ thống truy xuất thông tin phục vụ trả lời câu hỏi.
_Avoid_: đáp án hard-code

**Bằng chứng truy xuất (Retrieved Evidence)**:
Đoạn nội dung được hệ thống truy xuất từ kho tri thức cho một câu hỏi, gắn với nguồn có thể kiểm tra. Đây là **ứng viên bằng chứng**, chưa chắc thực sự hỗ trợ đáp án.
_Avoid_: ground-truth (bằng chứng không đồng nghĩa đáp án đúng)

**Seed Knowledge Base**:
Kho tri thức thử nghiệm hợp lệ được đội chuẩn bị trước khi có tài liệu chính thức của BTC; không được gọi là Public Set.
_Avoid_: public data

**Mock Set**:
Tập đầu vào giả lập dùng để kiểm hợp đồng phần mềm và luồng xử lý; không phải phép đo năng lực trên đề thi thật.
_Avoid_: official benchmark

**Mini-eval có kiểm chứng**:
Tập câu hỏi nhỏ do đội tự xây, có đáp án và căn cứ được người review đối chiếu, dùng cho phép thử ban đầu trước khi có Public Set.
_Avoid_: điểm private dự kiến

**Manifest nguồn tri thức (Knowledge Provenance Manifest)**:
Bản ghi xuất xứ, quyền sử dụng và phiên bản của từng nguồn tài liệu dự kiến hoặc đã đưa vào kho tri thức, hỗ trợ truy vết và kiểm tra tính hợp lệ.
_Avoid_: danh mục tài liệu không có căn cứ nguồn

**Evidence liên quan (Relevant Evidence)**:
Đoạn tri thức được người kiểm chứng xác định là thực sự hỗ trợ giải một câu hỏi, không đơn thuần trùng từ khóa với câu hỏi.
_Avoid_: top-k retrieval result (khi chưa kiểm chứng liên quan)

**Holdout Eval Set**:
Phần câu hỏi đánh giá có nhãn được dành riêng khỏi quá trình chọn và tinh chỉnh hệ thống nhằm kiểm tra khả năng tổng quát hóa trong phạm vi tập tự xây hoặc public hợp lệ.
_Avoid_: private set của BTC

**Khối tri thức (Knowledge Chunk)**:
Đơn vị nội dung trích từ một tài liệu nguồn để phục vụ truy xuất, có mối liên hệ truy vết về ngữ cảnh gốc.
_Avoid_: đoạn văn ngẫu nhiên không có nguồn

**Bằng chứng không đủ (Weak Evidence)**:
Tình trạng hệ thống có truy xuất một hoặc nhiều đoạn tri thức nhưng các đoạn đó chưa đủ căn cứ hỗ trợ lựa chọn đáp án cho câu hỏi.
_Avoid_: không tìm thấy kết quả (no evidence)

**Không có bằng chứng (No Evidence)**:
Tình trạng retrieval không trả về đoạn tri thức để dùng cho câu hỏi.
_Avoid_: evidence không đủ mạnh

**Nhãn đang tranh chấp (Disputed Label)**:
Nhãn đáp án MCQ có bất đồng chưa được giải quyết bằng nguồn chứng minh và kiểm tra độc lập, vì vậy chưa được coi là nhãn chuẩn để tính accuracy.
_Avoid_: ground truth đã duyệt

**Tập chỉnh sửa (Development Set)**:
Phần câu hỏi đánh giá được sử dụng để thử và điều chỉnh hệ thống trong giai đoạn phát triển, phân biệt với tập holdout.
_Avoid_: private set của BTC

**Gói bằng chứng (Evidence Context)**:
Tập những đoạn tri thức truy xuất được lựa chọn làm bối cảnh cho một lần trả lời MCQ; mỗi đoạn vẫn giữ khả năng truy vết nguồn và không mặc nhiên là relevant evidence.
_Avoid_: nhãn đáp án chuẩn, toàn bộ kho tri thức

**Trạng thái bằng chứng (Evidence Status)**:
Phân loại khả năng cung cấp căn cứ của lần truy xuất, phân biệt không có kết quả (`No Evidence`), có kết quả nhưng chưa đủ căn cứ (`Weak Evidence`) và tình trạng chưa thể kết luận chất lượng.
_Avoid_: điểm số BM25 được coi trực tiếp là độ đúng

**Hoán vị phương án (Option Permutation)**:
Một phiên bản của cùng MCQ được tạo bằng cách đổi vị trí bốn phương án A/B/C/D, đồng thời ánh xạ lại nhãn đáp án để giữ nguyên nội dung đúng.
_Avoid_: thay đổi nội dung đáp án chuẩn

**Rò rỉ tập đánh giá (Evaluation Leakage)**:
Tình trạng nội dung hoặc nhãn của câu hỏi lẽ ra dành để kiểm tra độc lập lại ảnh hưởng đến việc lựa chọn, tinh chỉnh hoặc học hệ thống.
_Avoid_: sử dụng tập dev có chủ đích để phát triển

## Quy trình thi và nghiệm thu

**Ứng viên phát hành (Release Candidate)**:
Một phiên bản hệ thống được đề nghị thay thế baseline sau khi có bằng chứng kiểm thử và được xem xét nghiệm thu; chưa mặc nhiên là bản sẽ mang đi thi.
_Avoid_: bản đã duyệt (khi chưa qua gate)

**Cổng nâng phiên bản (Promotion Gate)**:
Điểm kiểm soát xác định một phiên bản ứng viên có đủ bằng chứng về độ chính xác, ổn định, tuân thủ và review để thay baseline hay không.
_Avoid_: chỉ số accuracy tăng (khi chưa đủ kiểm định)

**Diễn tập offline từ khởi động sạch (Offline Cold-start Rehearsal)**:
Phép xác minh hệ thống có thể bắt đầu và trả lời bài thử trong điều kiện không có Internet, không phụ thuộc vào một phiên chạy sẵn.
_Avoid_: test chỉ tắt Internet sau khi model đã tải xong

**Trạng thái lỗi suy luận (Inference Failure)**:
Một lần xử lý câu hỏi không thể tạo đáp án hợp lệ; phải được phân biệt với đáp án A/B/C/D có căn cứ và không được che bằng một nhãn giả.
_Avoid_: đáp án mặc định



**Checkpoint**:
Gói báo cáo kỹ thuật và bản nháp mã nguồn/hệ thống nộp cho BTC ở Giai đoạn 2 để kiểm tra hợp lệ.
_Avoid_: sản phẩm đã được chấp thuận (nếu chưa có bằng chứng)

**Baseline**:
Phiên bản hệ thống tối thiểu có thể chạy từ đầu đến cuối và làm mốc so sánh cho các thí nghiệm sau.
_Avoid_: mô hình tốt nhất

**Phase Review Packet**:
Bản tổng hợp kết quả, test, review, công sức và rủi ro của một phase lớn để thầy Kiên phản biện.
_Avoid_: xác nhận đã duyệt (nếu chưa có phản hồi)

**Acceptance Evidence**:
Mã nguồn, bài test, log, kết quả đo hoặc biên bản đủ cho người khác tái kiểm một deliverable.
_Avoid_: báo miệng hoàn thành
