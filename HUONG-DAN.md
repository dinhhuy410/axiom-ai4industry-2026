# AXIOM | Triển khai bản cpu6-16b
Chỉ dùng trong phạm vi bàn giao riêng cho BTC. Image chứa KB và model. Gói tài liệu không chứa hai thành phần này. Giữ tài liệu giấy phép đi kèm image.

## Cấu hình AXIOM
Dùng compose.yaml với cổng 9006:8000, alias và container axiom-ai4i-9006, shm_size 2gb. BTC cấp domain qua alias. Image được ghim theo manifest Docker Hub.

    docker.io/dinhhuy04/axiom-ai4industry-2026@sha256:cc8a4a378b163903fece38e03c2012be438b75fe71f743c5e3dd4965952341f8

## Điều kiện triển khai
Một máy Linux amd64 có Docker Engine, Compose hỗ trợ đặt trước thiết bị NVIDIA và runtime thiết bị tương thích. Bản thử dùng CPU 6 luồng, n_gpu_layers=0. BTC cần xác nhận chấp nhận chế độ CPU. Việc đặt trước GPU vẫn đòi hỏi hạ tầng có thiết bị phù hợp. GPU_ID mặc định là 0 và BTC có thể thay đổi. Không cấu hình count.

## Trước khi chạy
1. Đăng nhập Docker Hub bằng tài khoản được cấp quyền tải. Không ghi thông tin đăng nhập vào Compose hoặc form.
2. Kiểm tra image trong compose.yaml khớp dòng trên. Giữ GPU_ID. Không sử dụng template hoặc build lại.
3. Xác minh tunnel-net là mạng ngoài do BTC cấp. Kiểm tra gateway giới hạn truy cập, cổng không phơi ra Internet, và quy tắc chặn kết nối ra ngoài trên cả default lẫn tunnel-net. Header X-Axiom không thay thế xác thực. Dùng máy sạch được phép và có đủ tài nguyên.

## Lệnh sau khi đủ điều kiện
    docker network inspect tunnel-net
    docker compose -f compose.yaml config
    docker compose -f compose.yaml pull
    docker compose -f compose.yaml up -d --no-build --pull never
    docker compose -f compose.yaml ps

Kiểm tra đúng một service axiom, cổng đích 8000, không có build hoặc volume. Đối chiếu RepoDigests sau pull với registry và soát SHA256SUMS.txt. Truy cập /health qua gateway và mở / trên domain BTC. Kiểm tra /health chỉ cho biết trạng thái web. Thử thật một câu qua giao diện để xác minh suy luận.

## Câu thử tự tạo
    Câu hỏi (đúng hay sai?): RS-485 sử dụng tín hiệu vi sai.

Chọn “Phân tích câu hỏi”. Mong đợi Đúng và mã bằng chứng. Khi BUSY, đợi lượt trước hoàn tất. Nếu TIMEOUT hoặc thiếu nguồn, không sử dụng kết quả. Kiểm tra lại bằng câu mới. Ghi nhận thời gian, trạng thái, số nguồn và xác nhận chính sách chặn Internet của cả hai mạng khi suy luận. Không chủ động treo worker trên hệ thống phục vụ thi đấu.

## Dừng và lưu bằng chứng
    docker compose -f compose.yaml stop

Giữ lại image và checksum. Lưu phiên bản, cấu hình đã loại bí mật, kết quả truy cập, xác nhận mạng và biên nhận. Chưa kiểm chứng pull từ registry hay khởi động trên máy BTC.