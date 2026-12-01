# ADR-0039: `docker compose up` = đủ tính năng web — Docker tự cài công cụ và model khi cần

> Ngày: 2026-12-07 · Người quyết định: chủ dự án · Người yêu cầu: chủ dự án (chat: "ở máy mới chỉ chạy docker compose up đâu có thể dùng full spec của web được → Tôi cần sẽ check và tự install các thư viện cần luôn") · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận (phương án A)** — chủ dự án duyệt trong chat, 2026-12-07 ("Duyệt phương án A")
> Thay một phần: [ADR-0002](0002-local-first-profile.md) / [ADR-0014](0014-media-on-hosting.md) / AGENTS.md quy tắc 4.7 + 12 ("worker GPU / MLX / Ollama không vào image, không Docker trên Mac") — **chỉ cho stack compose trên máy studio**; [ADR-0011](0011-deploy-profiles-capabilities.md) (thêm profile thứ ba); [ADR-0037](0037-compose-up-new-machine.md) §"giới hạn". Image `runtime` cho AWS (ADR-0015) không đổi.

## Bối cảnh

Sau ADR-0037 / 0038, `docker compose up` chạy UI + 7 service + Temporal, dữ liệu chung với native. Nhưng các tính năng sau báo "cần cài native" — máy mới chỉ có Docker thì **không dùng được**:

| Tính năng web | Cần gì | Hiện tại |
|---|---|---|
| Render hoạt hình 2D, ảnh mẫu nhân vật rối | Node + HyperFrames + Chrome chạy ẩn (CPU) | native, `./scripts/anim.sh install` |
| Giọng đọc VieNeu-TTS (video, hoạt hình, kho giọng, giọng game) | gói `vieneu` (CPU / CUDA) + model | native |
| Phụ đề khớp từng từ | faster-whisper (CPU / CUDA) + model | native |
| Tách beat, karaoke | Demucs / audio-separator, yt-dlp, librosa | native |
| Ảnh AI | mflux (MLX — chỉ Mac) / ComfyUI (CUDA) | native |
| Nhạc AI | ACE-Step (GPU) | native |
| Train LoRA nhân vật | GPU, nhiều giờ | native |
| Engine `local` (Lab, stage.sh run) | Ollama / local-ai-agent | native |
| Engine `claude` | Claude Code CLI đã đăng nhập | native |
| doctor, tiến trình mồ côi, VS Code Ports | thao tác trên máy host | native |

Giới hạn kỹ thuật không đổi được:
- **macOS:** Docker Desktop không cho container dùng GPU Apple (Metal / MLX). Trong Docker trên Mac mọi model chạy **CPU**.
- **WSL2 + NVIDIA** (máy hiện tại: RTX 3050 6 GB): Docker Desktop cho container dùng GPU (`gpus`), nhưng compose phải **khai báo trước**; khai báo trên máy không có GPU NVIDIA thì container không khởi động — không tự dò được trong `compose.yaml`.
- Model nặng (Ollama 2–5 GB / model, Whisper ~1.5 GB, ảnh 6–12 GB) **không** đóng vào image: tải lần đầu dùng vào volume, lần sau dùng lại.

## Phương án đã cân nhắc

| | Cách làm | Được | Mất |
|---|---|---|---|
| **A (đề xuất)** | Docker có đủ phần chạy được, **tự cài khi cần**: image app thêm Node + HyperFrames + Chrome; service mới `media-worker` (Python + torch) cài gói / tải model **lần đầu dùng** vào volume `duti-models`; service `ollama` (image chính thức) tự tải model mặc định lần đầu; Claude CLI trong image, đăng nhập 1 lần. CPU mặc định ở mọi máy; NVIDIA bật bằng 1 dòng `.env`. App báo rõ tính năng nào chậm (CPU) / không khả dụng | Máy mới chỉ cần Docker; một bản dữ liệu; không cài gì trên host | Image và volume lớn (vài GB); trên Mac ảnh / nhạc / LoRA bằng CPU quá chậm → vẫn cần worker native hoặc API trả tiền cho phần đó |
| B | Giữ ADR-0037, thêm script cài native tự động (`./run.sh` đã làm việc này) | Nhanh nhất trên Mac (MLX), không đổi kiến trúc | Trái yêu cầu "chỉ `docker compose up`"; mỗi máy phải cài uv, Node, model trên host |
| C | Như A nhưng mọi model GPU chạy bằng API trả tiền (`media.api`, ADR-0014) | Image nhỏ | Tốn tiền mỗi video; mặc định tắt theo ADR-0013 / 0014 |

## Quyết định (phương án A) — làm theo 4 giai đoạn, mỗi giai đoạn một PR, test + RUNBOOK

### Giai đoạn 1 — Render hoạt hình trong Docker (nhỏ, làm ngay)
- Dockerfile `runtime`: Node 22 + `hyperframes` (phiên bản khoá trong lockfile riêng) + Chrome chạy ẩn và thư viện hệ thống của nó; image nặng thêm ~400–600 MB.
- Runner chạy `anim.sh job-render` / ảnh mẫu nhân vật trong container; `ANIM_NATIVE["render"]` tự thành "chạy được ở đây".

### Giai đoạn 2 — `media-worker`: giọng, phụ đề, beat
- Image mới `duti/media:local` (Dockerfile stage `media`, từ `runtime`): torch CPU. Gói và model **cài khi dùng lần đầu** vào volume `duti-models` (pip cache + `HF_HOME` + model): VieNeu-TTS, faster-whisper, Demucs / audio-separator, yt-dlp, librosa. App hiện tiến độ "đang cài …" như tác vụ.
- Bước media của runner và tác vụ UI loại `media.local_models` gửi sang worker qua Temporal (task queue `media`, đã có khung ở ADR-0014 / G8.7) — container app không cài model.
- GPU NVIDIA: `compose.gpu.yaml` (thêm `gpus: all` + torch CUDA cho `media-worker`). Bật bằng 1 dòng trong `.env`: `COMPOSE_FILE=compose.yaml:compose.gpu.yaml`. `init` không bật thay được (compose đọc GPU trước khi chạy).

### Giai đoạn 3 — AI local: Ollama trong Docker
- Service `ollama` (image chính thức, ghim digest), volume `duti-ollama`; lần đầu dùng tự `pull` model mặc định của `config/studio.yaml`. GPU NVIDIA qua `compose.gpu.yaml`. local-ai-agent (`:8888`) không vào Docker: engine `local` gọi Ollama trực tiếp.

### Giai đoạn 4 — Claude CLI, ảnh AI, nhạc AI, LoRA
- Claude Code CLI trong image; đăng nhập 1 lần: `docker compose exec gateway claude auth login` (người dùng chạy), thông tin đăng nhập trong volume `duti-data/state`, không vào image / log.
- Ảnh AI (ComfyUI / diffusers), nhạc ACE-Step, train LoRA: **chỉ bật khi có GPU NVIDIA** (`compose.gpu.yaml`). Trên Mac và máy không GPU: tắt, lý do "cần GPU NVIDIA — hoặc worker native (`./run.sh --worker`, ADR-0014) / API trả tiền".

### Capability
- Profile thứ ba **`compose`** (`DUTI_PROFILE=compose`): `ai.local`, `ai.claude_cli`, `media.cpu`, `media.local_models` bật; `ops.machine` tắt (không có máy host trong container); `ai.claude_api` tắt như cũ. Tính năng cần GPU kiểm thêm "worker có GPU" (worker báo phần cứng khi khởi động) — app ẩn / ghi "chạy CPU, chậm" theo đó. Thêm vào test ma trận capability (ADR-0011, 5 lớp).

## Hệ quả

- Máy mới: `git clone` + `docker compose up` → mọi tính năng web có; công cụ / model tự cài lần đầu dùng (vài phút → vài chục phút tuỳ model, có tiến độ trên app). Máy NVIDIA thêm 1 dòng `.env`.
- Mac trong Docker: giọng, phụ đề, beat, render, AI local chạy CPU (chậm hơn MLX native); ảnh / nhạc / LoRA cần worker native hoặc API.
- Dung lượng: image app +~0,5 GB, `media-worker` ~2–3 GB (CPU) / ~6–8 GB (CUDA), model trong volume tuỳ dùng (5–30 GB).
- AWS (ECS) không đổi: image `runtime`, profile `hosted`.
- Studio native (`./run.sh`, MLX trên Mac) vẫn là đường nhanh nhất và chuẩn parity; không bỏ.
