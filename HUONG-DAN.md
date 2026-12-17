# AXIOM · AI4Industry 2026 — GPU v2 Hotfix

**CONDITIONAL_GO — GPU build và registry đã xác minh; chờ BTC nghiệm thu NVIDIA thật.** `main` dùng GPU; CPU `cpu6-16b` được giữ nguyên ở `release/cpu6-16b`, `backup/main-cpu-0d3724f` và `compose.cpu.yaml`. Không chạy đồng thời hai bản.

Qwen3-4B Q4_K_M (4B, Apache-2.0), BM25 RAG offline, llama-cpp-python 0.3.18 CUDA 12.6.3, hai lượt dùng chung ngân sách 60 giây. Model và KB không đổi. Không dùng LLM-prior guess. Bản GPU yêu cầu đúng một GPU được cấp và fail closed khi không xác minh offload.

## BTC: pull-only
Cần quyền đọc GitHub private, Docker Engine/Compose v2 Linux amd64, NVIDIA driver/Container Toolkit tương thích CUDA 12.6, GPU compute capability 8.0/8.6/8.9/9.0, mạng ngoài `tunnel-net` do BTC cấp, port 9006 trống. Đặt GPU_ID theo GPU được cấp (mặc định 0). Image chứa sẵn model/KB, không build lại. Giữ đường truy cập gateway và chặn Internet đi ra ở cả hai mạng khi suy luận.

```sh
git clone --single-branch --branch main https://github.com/dinhhuy410/axiom-ai4industry-2026.git
cd axiom-ai4industry-2026
sha256sum -c SHA256SUMS.txt --quiet
docker network inspect tunnel-net
docker compose config -q
docker compose pull
docker compose up -d --no-build --pull never
docker compose ps
docker compose logs --tail=100 axiom
curl -fsS http://127.0.0.1:9006/health
```

Kiểm tra log `AXIOM_CUDA` xác nhận các lớp được offload, VRAM, và thử câu thật có nguồn bằng chứng qua giao diện. `/health` riêng không chứng minh suy luận. Chưa xác nhận accuracy, latency, recovery hoặc offline trên NVIDIA thật. Xem `deployment/manifest.json`, `gpu-manifest.json` và `app-sha256.json` để truy vết. Dockerfile.gpu chỉ để tái dựng bản ứng viên; BTC không cần chạy build. Không cài lại wheel CPU vào image CUDA.

## Rollback nếu GPU không đạt
Chỉ thực hiện khi BTC cho phép trên hệ thống được cấp. Dùng cùng project, port và alias; dừng GPU trước khi chuyển CPU:

```sh
docker compose down
docker compose -f compose.cpu.yaml pull
docker compose -f compose.cpu.yaml up -d --no-build --pull never
```

CPU vẫn ghim digest gốc, không sửa model/KB. `licenses/` chứa notices và chỉ mục nguồn; hoàn tất đối chiếu nghĩa vụ phân phối binary theo giấy phép. Không đưa bộ câu hỏi nội bộ, KB, GGUF hoặc token lên GitHub. Tệp kế hoạch/sprint lịch sử không phải entrypoint triển khai.
