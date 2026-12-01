# ADR-0014: Bước media ở hosting — máy local gắn làm worker, API trả tiền làm dự phòng có ngân sách

> Ngày: 2026-12-01 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận** — chủ dự án chọn theo đề xuất (trả lời Q3 của [ADR-0011](0011-deploy-profiles-capabilities.md), phương án b + d)

## Bối cảnh

- Media của nguồn chạy bằng model trên máy, cần GPU hoặc MLX:
  - giọng đọc VieNeu-TTS, ảnh mflux / ComfyUI, nhạc ACE-Step;
  - phụ đề từng từ bằng Whisper, tách beat bằng Demucs, chấm cao độ karaoke (librosa);
  - train LoRA nhân vật, giọng game.
- Dựng và render (edit, compose, overlay, sfx, video QA) chỉ cần ffmpeg + Pillow (CPU).
- Ở hosting không có GPU / MLX. Thuê GPU cloud thường trực thì tốn kém.
- `ai.local` (Ollama) **tắt ở hosting**, theo quyết định ở ADR-0011.

## Quyết định

### 1. Worker media trên máy local gắn vào hosting

- Trên máy local (macOS / WSL2) chạy chế độ **worker**:

  ```bash
  ./run.sh --worker --connect <hosted>
  ```

  Máy chỉ chạy worker của `media` (GPU) và `beat`, kết nối **ra** Temporal Cloud ([ADR-0012](0012-hosting-platform.md)). Không mở cổng, không cần tunnel.
- Capability mới **`media.local_worker`**: ở `hosted` bật khi có ít nhất 1 worker đang online. Worker báo hiện diện qua heartbeat; app hiện pill *Máy local: online / offline*.
- Worker chỉ nhận việc media / beat / nhân vật. **`ai.local` vẫn tắt ở `hosted`**: worker không nhận bước sáng tạo, bản hosting không bao giờ gọi Ollama. Muốn đổi phải có ADR mới.
- Dữ liệu:
  - worker kéo artifact đầu vào từ R2 về cache local và đẩy kết quả lên R2 qua `ArtifactStore`;
  - khoá R2 của worker chỉ có quyền trên bucket studio;
  - idempotent theo hash (hash giọng từng đoạn, ảnh đã có), nên đứt mạng thì chạy lại không làm lại phần đã xong.
- Khoá GPU (`gpu-lock`) vẫn áp dụng trên máy worker, kể cả khi người dùng chạy việc local khác cùng lúc.

### 2. Phần CPU chạy ngay trên hosting

Capability **`media.cpu`** bật ở cả 2 profile. Các bước edit, compose (ffmpeg + Pillow), overlay, sfx, video QA, cắt nhạc chạy trong container `media-cpu` trên hosting. Nhờ vậy bản hosting vẫn render được khi đã có giọng + ảnh.

### 3. Dự phòng khi không có worker

Mỗi bước có cách xử lý riêng. API trả tiền chỉ dùng khi chủ studio **bật `media.api`** và còn ngân sách.

| Bước | Có worker | Không có worker |
|---|---|---|
| Giọng đọc (TTS) | VieNeu trên máy | **Chờ máy** — không dùng API TTS để giữ đúng giọng của kênh / nhân vật |
| Ảnh cảnh | mflux / ComfyUI trên máy | `media.api` bật → API ảnh (vd fal.ai) trong ngân sách; tắt → chờ máy |
| Clip video AI (nếu scene plan có) | Wan2.x trên máy (nếu có GPU) | `media.api` bật → API video (vd Kling qua fal.ai) trong ngân sách; tắt → chờ máy |
| Nhạc nền | ACE-Step trên máy | Tự chọn **nhạc có sẵn** trong thư viện (luồng "nhạc có sẵn" của nguồn, miễn phí) |
| Phụ đề từng từ (Whisper) | Whisper trên máy | Ước lượng theo âm tiết (dự phòng sẵn có của nguồn) |
| Tách beat, chấm cao độ karaoke, train LoRA, giọng game | Trên máy | Chờ máy |
| Edit, compose, video QA | Hosting (`media.cpu`) | Hosting |

- **Chờ máy** = mã lý do mới **`worker_offline`** → trạng thái `paused`, báo 1 tin (LINE / push): *"Job #0042 chờ máy local để làm giọng đọc — bật `./run.sh --worker`"*. Khi worker online, Temporal tự giao việc tiếp; không mất bước nào đã xong.
- Ngân sách API: `media.api.daily_budget_usd` + `job_budget_usd`; sắp vượt → `budget_exceeded` → `awaiting_human` như nguồn. Mọi lựa chọn provider + chi phí ghi vào decision log / cost log như nguồn.
- Chỉ dùng provider và weights cho phép thương mại (nguyên tắc nguồn §7.2).

## Hệ quả

- (+) Bản hosting làm trọn video khi máy local online, không tốn GPU cloud. Khi máy tắt, job vẫn đi tiếp tới đâu được thì đi, chỉ chờ ở bước bắt buộc.
- (+) Không mở cổng nào trên máy local: worker chỉ kết nối ra.
- (−) Thêm chế độ chạy `--worker`, đồng bộ artifact qua R2, heartbeat hiện diện → thêm test: worker đứt giữa chừng, 2 worker cùng lúc, đổi máy.
- (−) Ảnh / video từ API có thể khác style của ảnh local → giữ style bible + seed khi được; contact sheet vẫn qua cổng duyệt của người.
- Mã lý do mới `worker_offline` → cập nhật README §3.3 và kịch bản golden.

## Phương án đã cân nhắc

- **(a) Tắt hẳn media ở hosting:** hosting không bao giờ làm trọn video.
- **(c) GPU thuê trên cloud:** tốn chi phí thường trực; mflux / MLX không chạy được (chỉ Apple Silicon).
- **Chỉ (d) API trả tiền:** tốn tiền mọi video, trái chính sách "không tự chuyển sang API trả tiền".
