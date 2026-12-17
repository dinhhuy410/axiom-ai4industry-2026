# AXIOM · AI4Industry 2026

Bản triển khai trên main là **cpu6-16b**, chạy Qwen3-4B Q4_K_M với 6 luồng CPU. Image private chứa sẵn model và KB. Compose lấy đúng image theo digest. Không cần tự build hoặc tải model riêng.

## Khởi động cho BTC

Cần quyền đọc GitHub và pull Docker Hub riêng. Máy Linux amd64 phải có Docker Compose v2, mạng ngoài `tunnel-net`, cổng 9006 trống và runtime NVIDIA theo cấu hình BTC. Image dùng CPU nhưng Compose đặt trước một thiết bị NVIDIA. Mặc định GPU_ID là 0. Đặt biến này theo thiết bị BTC cấp nếu khác. Đăng nhập registry bằng tài khoản được phép trước khi chạy.

```sh
git clone --single-branch --branch main https://github.com/dinhhuy410/axiom-ai4industry-2026.git
cd axiom-ai4industry-2026
docker compose up -d --no-build
docker compose ps
curl -fsS http://127.0.0.1:9006/health
```

Truy cập giao diện tại http://127.0.0.1:9006/ trên máy chủ hoặc qua domain BTC. Trong mạng tunnel-net dùng `axiom-ai4i-9006:8000`. Xác minh một câu thật có đáp án và nguồn sau khởi động. Chặn kết nối Internet đi ra khi suy luận, giữ đường truy cập giao diện từ BTC. Không đưa mật khẩu hoặc token vào tệp triển khai.

## Đối chiếu và khôi phục

- [Hướng dẫn triển khai](HUONG-DAN.md) có câu thử và cách dừng dịch vụ.
- [Manifest](deployment/manifest.json) ghi tag, digest, cấu hình và mốc mã nguồn. [Inventory](app-sha256.json) chứa 27 checksum ứng dụng. Chạy `sha256sum -c SHA256SUMS.txt` trên bản clone sạch trước triển khai.
- [Compose CPU dự phòng](compose.cpu.yaml) giống hệt [Compose mặc định](compose.yaml). Chỉ chạy một bản. Dùng `docker compose -f compose.cpu.yaml up -d` nếu cần khôi phục sau khi dừng bản khác.
- [Giấy phép và nguồn phụ thuộc](licenses/README.md) đi kèm image. Không phân phối KB, mô hình, lịch sử kho mã hoặc image ngoài phạm vi được phép.
- Các tài liệu kế hoạch cũ và cấu hình trong sprint-b/ dùng để truy vết. Chỉ triển khai từ Compose ở thư mục gốc. Bản GPU thử nghiệm chưa được dùng trên main.

## Kiểm tra mã nguồn

Trong môi trường Python 3.12 có các phụ thuộc tương ứng web-requirements.txt, chạy `python -m unittest discover -s tests -p "test_*.py" -v`. Các bài tích hợp cần dữ liệu riêng. Kết quả test cục bộ không xác nhận quyền truy cập hay nghiệm thu của BTC.
