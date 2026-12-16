# AXIOM · cpu6-16b

Bản chụp mã nguồn của image CPU 6 luồng. Nhánh này có lịch sử riêng để tránh kéo theo dữ liệu OCR và KB của các nhánh phát triển. Chỉ chuyển giao cho bên được cấp quyền.

## Triển khai

Dùng [Compose chính thức](compose.yaml) và [hướng dẫn triển khai](HUONG-DAN.md). Đăng nhập Docker Hub bằng tài khoản được cấp quyền trước khi pull. Mạng ngoài tunnel-net do BTC cung cấp. Cổng 9006 chuyển đến 8000, alias axiom-ai4i-9006. GPU_ID mặc định là 0, còn backend suy luận dùng CPU. Không chạy Compose thử nghiệm trong sprint-b để triển khai.

- [Docker Hub riêng](https://hub.docker.com/r/dinhhuy04/axiom-ai4industry-2026) · tag `cpu6-16b`
- Manifest linux/amd64 · `sha256:cc8a4a378b163903fece38e03c2012be438b75fe71f743c5e3dd4965952341f8`
- Config · `sha256:5b0f523803ff97638fcd491ed967fc444cef1c2698ea86ec205d6c9c1c162ca0`
- ZIP nguồn gốc · `bd51d7b7f5c09f92967090e9f590c67849540cfe4ed0e9bdb9f241d562a9d262`

## Đối chiếu

[app-sha256.json](app-sha256.json) chứa 27 tệp dưới /app, tính trên byte gốc. README và bảng băm của ZIP gốc được giữ trong snapshot/. Khi đọc snapshot/SHA256SUMS.txt, ánh xạ README.md sang snapshot/README.md, các đường dẫn khác tính từ gốc nhánh. SHA256SUMS.txt ở thư mục gốc bao phủ bản release trừ chính bảng băm.

Dockerfile, Dockerfile.cpu và các script đóng gói lưu lại quy trình gốc. Dockerfile.cpu phụ thuộc axiom:local-16b. Git không chứa GGUF, KB, TAR hoặc thông tin đăng nhập, nên chỉ checkout sẽ không đủ để dựng lại image. Giữ gói giấy phép đi kèm image. Xem model.json, model-source.json và web-requirements.txt.

## Kiểm thử

Dùng Python 3.12 với các thư viện web theo web-requirements.txt và Docker Compose. Chạy tại gốc nhánh bằng PowerShell.

```powershell
python -m unittest discover -s tests -p "test_*.py"
docker compose -f compose.yaml config --quiet
Push-Location sprint-b
try { python -m unittest test_compose } finally { Pop-Location }
```

Test Compose Sprint B kiểm tra mẫu tham số hóa gốc, chạy riêng với đúng fixture của nó. Compose triển khai được kiểm tra riêng theo digest, cổng, alias, mạng và GPU_ID. Các test tests/live và tests/integration cần Windows cùng tài nguyên riêng theo biến RAG_MANIFEST, RAG_KB hoặc IT08_ROOT. Không tính những ca bị bỏ qua là đã chạy với model thật.
