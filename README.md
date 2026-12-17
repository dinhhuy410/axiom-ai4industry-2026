> [!WARNING]
> Nhánh thử nghiệm Random Fallback. Chưa được BTC phê duyệt cập nhật, image mới đã build/push và config ID khớp theo log của Huy. Không dùng để nộp hoặc thi khi chưa được phép. Trên nhánh ứng viên này, compose.yaml ghim GPU Random; main vẫn là bản GPU gốc đã nộp. xem [manifest ứng viên](deployment/random-candidate.json) để xác minh source mới. File [compose.random.yaml](compose.random.yaml) ghim image ứng viên đã push; chỉ chạy khi BTC cho phép. Không chạy cùng bản chính. Chưa xác minh lại toàn bộ inventory hoặc nghiệm thu NVIDIA. Nếu cần build lại ứng viên, chỉ dùng Dockerfile.random.
>
> Khi bật AXIOM_RANDOM_FALLBACK=1: chỉ random ở lượt suy luận cuối hoặc API không chỉ định think=0 khi thiếu bằng chứng, đánh dấu answer_origin=random_fallback, không gắn nguồn giả, giữ đáp án RAG lượt nhanh nếu có. Không random khi lỗi GPU, timeout, retrieval lỗi, output sai định dạng. Tắt flag để quay lại strict evidence. Multi-select chọn đều trong các tập không rỗng (chấm exact-match chưa được BTC xác nhận).

<div align="center">

# TEAM AXIOM

### AI4INDUSTRY CHALLENGE 2026

**Hệ thống hỏi đáp mạng truyền thông công nghiệp bằng RAG ngoại tuyến**

Qwen3-4B · BM25 · NVIDIA CUDA · Docker Compose

[Triển khai nhanh](#trien-khai) · [Kiến trúc](#kien-truc) · [Hướng dẫn BTC](HUONG-DAN.md) · [Thông tin release](deployment/manifest.json)

</div>

> [!IMPORTANT]
> **Ứng viên: GPU Random — READY_CANDIDATE_PENDING_BTC_PERMISSION_AND_NVIDIA.** Build và registry khớp theo log Huy, hai checksum file thay đổi đã kiểm tra; chưa nghiệm thu NVIDIA hoặc tái kiểm đủ inventory. GPU gốc và CPU được bảo toàn. Không chạy hai bản đồng thời.

## 01 — Bản bàn giao

| | GPU — bản chính | CPU — dự phòng |
|---|---|---|
| Nhánh | `release/gpu-v2-random` (chờ BTC) | `release/cpu6-16b` |
| Docker tag | `v2-gpu-random` | `cpu6-16b` |
| Cấu hình | [compose.yaml](compose.yaml) | [compose.cpu.yaml](compose.cpu.yaml) |
| Manifest | [GPU](deployment/manifest.json) | [CPU](deployment/manifest.cpu.json) |
| Trạng thái | Chờ BTC nghiệm thu NVIDIA | Bản đã đóng băng |

- **Model:** Qwen3-4B Q4_K_M (4B tham số, Apache-2.0); model và KB giữ nguyên.
- **Suy luận:** llama-cpp-python 0.3.18, CUDA 12.6.3 cho GPU; RAG chạy cục bộ, không gọi cloud AI.
- **Ngân sách:** hai lượt dùng chung 60 giây; không dùng LLM-prior; random có cảnh báo chỉ khi thiếu bằng chứng; fail closed nếu không xác minh GPU offload.
- **Release kỹ thuật bất biến:** [`1c82d38`](https://github.com/dinhhuy410/axiom-ai4industry-2026/commit/1c82d387c210fd197785acd856e4d1c37cbc0588). Đây là GPU gốc. Ứng viên random dùng digest mới; [Compose rollback GPU gốc](compose.gpu-final.yaml).

<a id="trien-khai"></a>

## 02 — Triển khai nhanh cho BTC

**Chỉ chạy sau khi BTC cho phép. Pull-only — không build lại, không tải thêm model hoặc KB.** Repo public, Linux amd64, Docker Engine/Compose v2, NVIDIA driver và Container Toolkit tương thích CUDA 12.6, GPU compute capability 8.0/8.6/8.9/9.0. BTC cấp mạng ngoài `tunnel-net` và GPU_ID (mặc định 0); cổng 9006 phải trống.

```bash
git clone --single-branch --branch release/gpu-v2-random https://github.com/dinhhuy410/axiom-ai4industry-2026.git
cd axiom-ai4industry-2026
sha256sum -c SHA256SUMS.txt --quiet
docker network inspect tunnel-net
docker compose config -q
docker compose pull
docker compose up -d --no-build --pull never
docker compose ps
curl -fsS http://127.0.0.1:9006/health
```

| Thông số triển khai | Giá trị |
|---|---|
| Service | `axiom` |
| Container / alias | `axiom-ai4i-9006` |
| Port host : container | `9006:8000` |
| Mạng ngoài | `tunnel-net` |
| Thiết bị | NVIDIA, `GPU_ID` do BTC cấp |
| Giao diện | `/` qua domain BTC |
| Health check | `/health` |

Xem [hướng dẫn chi tiết](HUONG-DAN.md) để xác minh CUDA, thử RAG thật, kiểm tra offline và rollback. Chặn Internet đi ra ở cả hai mạng khi suy luận; giữ đường truy cập gateway của BTC.

<a id="kien-truc"></a>

## 03 — Kiến trúc hệ thống

```mermaid
flowchart TD
    A["Câu hỏi từ giao diện"] --> B["Chuẩn hóa câu hỏi"]
    B --> C["BM25 retrieval"]
    K[("KB giáo trình đã OCR")] --> C
    C --> D["Context và bằng chứng"]
    D --> E["Qwen3-4B cục bộ"]
    E --> F["Kiểm tra đáp án và thời hạn"]
    F --> G["Kết quả + bằng chứng"]
```

| Thành phần | Vị trí |
|---|---|
| Web UI / HTTP | [index.html](index.html), [web.py](web.py) |
| Điều phối RAG / deadline | [src/core/](src/core/) |
| Retrieval BM25 / context | [src/retrieval/](src/retrieval/) |
| LLM / answer guard / CUDA | [src/inference/](src/inference/) |
| Xử lý KB | [src/data/](src/data/) |
| Regression | [tests/](tests/) |
| Truy vết release | [deployment/](deployment/), [gpu-manifest.json](gpu-manifest.json) |
| Giấy phép và nguồn | [licenses/](licenses/) |

KB và GGUF nằm trong image; không đưa các tài sản này, câu hỏi nội bộ hoặc token lên GitHub. Các file kế hoạch và sprint cũ chỉ là tài liệu lịch sử, không phải entrypoint triển khai. Dockerfile.gpu phục vụ tái dựng ứng viên, không dùng để build trên máy BTC.

## 04 — Kiểm tra chất lượng

| Kiểm tra trước bàn giao | Kết quả |
|---|---|
| ZIP Hotfix | 341/341 checksum |
| Source trong gói | 28/28 checksum |
| App / KB / model trong GPU gốc | 39/39 checksum (lịch sử) |
| File thay đổi trong GPU Random | 2/2 checksum; chưa tái kiểm đủ 39 |
| Registry manifest và config ID | Khớp |
| Compose CLI config | GPU gốc PASS; ứng viên chỉ đổi digest, cần xác minh CLI |
| Offload, accuracy, latency, recovery và offline trên NVIDIA BTC | Chưa nghiệm thu |

Không xem `/health` là bằng chứng suy luận thành công. Xem log `AXIOM_CUDA` và thử một câu thật qua UI. Review độc lập và chấp thuận của BTC vẫn chưa được xác nhận.

## 05 — Nhóm thực hiện

**Team AXIOM:** Huy (trưởng nhóm), Bình, Đăng, Hùng, Tùng.  
**Giảng viên hướng dẫn:** Thầy Kiên.

---

[Hướng dẫn triển khai & rollback](HUONG-DAN.md) · [Checksum repository](SHA256SUMS.txt) · [Docker Hub](https://hub.docker.com/r/dinhhuy04/axiom-ai4industry-2026/tags)
