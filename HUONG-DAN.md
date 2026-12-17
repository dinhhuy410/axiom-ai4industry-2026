# Hướng dẫn triển khai và nghiệm thu — AXIOM

> GPU Random đã được trưởng nhóm chọn làm bản chính nội bộ (**CONDITIONAL_GO**); BTC chưa xác nhận cập nhật sau hạn hoặc nghiệm thu NVIDIA. Chỉ dùng sau khi BTC cho phép cập nhật. Chỉ thực hiện trên hạ tầng được BTC cấp phép. Không build lại, không sửa image, không chạy hai bản đồng thời.

[← Tổng quan dự án](README.md)

## 1. Điều kiện trước khi chạy

- GitHub public; Linux amd64, Docker Engine và Compose v2.
- NVIDIA driver / Container Toolkit tương thích CUDA 12.6; GPU compute capability 8.0/8.6/8.9/9.0.
- BTC cấp mạng ngoài `tunnel-net`, GPU ID và gateway; port 9006 trống.
- Giữ gateway truy cập UI, chặn Internet đi ra trên cả default network và tunnel-net khi suy luận. Không đưa token vào Compose hoặc log.

## 2. Pull và khởi động GPU

Tại bản clone sạch của `main`:

```bash
sha256sum -c SHA256SUMS.txt --quiet
docker network inspect tunnel-net
docker compose config -q
docker compose pull
docker compose up -d --no-build --pull never
docker compose ps
docker compose logs --tail=100 axiom
curl -fsS http://127.0.0.1:9006/health
```

Đặt biến môi trường `GPU_ID` theo thiết bị BTC cấp trước khi chạy các lệnh Compose; mặc định 0. Không tự thay cấu hình phần cứng hoặc dùng toàn bộ GPU.

**Image chính đã ghim:**

```text
docker.io/dinhhuy04/axiom-ai4industry-2026@sha256:8c1a2120285119704dd7a57a18888df40d11f78ac3a994b74a367e36f22635ba
```

## 3. Checklist nghiệm thu trên máy BTC

- [ ] Container chạy, UI mở qua domain BTC và endpoint health phản hồi.
- [ ] Log `AXIOM_CUDA` xác nhận offload lớp model, ghi nhận VRAM và GPU được cấp.
- [ ] Thử câu hỏi thật có bằng chứng; kiểm tra single, multi, true/false.
- [ ] Ghi lại accuracy trên bộ câu có nhãn, latency, timeout, crash và tỷ lệ đúng hạn.
- [ ] Kiểm chứng không có Internet đi ra khi suy luận, không gọi cloud AI.
- [ ] Kiểm tra khôi phục và phương án CPU khi BTC cho phép.
- [ ] Ghi xác nhận tiếp nhận và quyết định cuối cùng của BTC.

Ví dụ câu tự tạo: “RS-485 sử dụng tín hiệu vi sai. Đúng hay sai?” Mong đợi Đúng và có bằng chứng từ KB. Không dùng câu này thay cho benchmark. Khi thiếu nguồn, UI hiển thị random có cảnh báo, không có bằng chứng; giữ RAG hợp lệ nếu có. BUSY/TIMEOUT/lỗi GPU vẫn báo lỗi. `/health` chỉ phản ánh tình trạng web, không thay thế kiểm thử suy luận.

## 4. GPU gốc / CPU dự phòng

Rollback GPU gốc bằng `compose.gpu-final.yaml` thay cho `compose.cpu.yaml` trong hai lệnh pull/up dưới đây. Chỉ dùng một bản.

Chỉ chuyển khi BTC cho phép. Dừng GPU trước, giữ cùng project, cổng và alias:

```bash
docker compose down
docker compose -f compose.cpu.yaml pull
docker compose -f compose.cpu.yaml up -d --no-build --pull never
docker compose -f compose.cpu.yaml ps
```

CPU dùng image gốc `cpu6-16b`, vẫn giữ yêu cầu đặt trước GPU của cấu hình BTC. Không sửa trọng số, model hay KB. Nếu cần khôi phục repository thay vì chỉ chuyển container, giữ nguyên lịch sử Git và sử dụng commit rollback được phép; không force-push.

**Image CPU đã ghim:**

```text
docker.io/dinhhuy04/axiom-ai4industry-2026@sha256:cc8a4a378b163903fece38e03c2012be438b75fe71f743c5e3dd4965952341f8
```

## 5. Hồ sơ release

| Tệp | Mục đích |
|---|---|
| [compose.yaml](compose.yaml) | Entry point GPU |
| [compose.cpu.yaml](compose.cpu.yaml) | CPU fallback |
| [deployment/manifest.json](deployment/manifest.json) | Digest, config ID và trạng thái GPU |
| [deployment/manifest.cpu.json](deployment/manifest.cpu.json) | Manifest CPU |
| [deployment/gpu-image-inventory.json](deployment/gpu-image-inventory.json) | Inventory đã kiểm của GPU gốc (lịch sử) |
| [app-sha256.json](app-sha256.json) | Hash source ứng dụng |
| [SHA256SUMS.txt](SHA256SUMS.txt) | Checksum repo |
| [licenses/](licenses/) | Notices và nguồn giấy phép |

[Inventory kỳ vọng ứng viên](deployment/random-candidate.json); chưa tái kiểm đủ 39 file.

Không cài wheel CPU vào image CUDA. Cần hoàn tất đối chiếu nghĩa vụ giấy phép phân phối binary. Chưa nghiệm thu NVIDIA, accuracy, latency, recovery, offline trên máy BTC.
