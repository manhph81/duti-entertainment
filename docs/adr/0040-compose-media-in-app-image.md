# ADR-0040: Giọng, phụ đề, beat trong Docker — chạy ngay trong container app, gói và model tải lần đầu vào volume `duti-models`

> Ngày: 2026-12-07 · Người quyết định: chủ dự án · Người yêu cầu: chủ dự án (chat: "Làm tiếp giai đoạn 2") · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận (phương án A)** — chủ dự án duyệt trong chat, 2026-12-07 ("Duyệt phương án A")
> Thay một phần: [ADR-0039](0039-compose-full-studio.md) §"Giai đoạn 2" (service `media-worker` riêng + Temporal task queue `media`). Mục tiêu của ADR-0039 không đổi; GĐ3 (Ollama), GĐ4 (Claude CLI, ảnh / nhạc / LoRA) giữ nguyên.

## Bối cảnh

Khi bắt tay làm GĐ2 của ADR-0039, đọc code thấy:

- Mọi công cụ media đã **tự cài lần đầu dùng** vào `models/` của repo, không cần cài sẵn vào image: VieNeu-TTS qua `uv run --with vieneu` (cache của uv), phụ đề Whisper `models/venvs/whisper` (`align --install`), tách beat `models/venvs/separator` + `models/separator` (`beat.sh install`), model HuggingFace `models/hf-cache`.
- Trong container, `models/` là `/app/models` (chỉ đọc) và image không có `uv` → các bước này không chạy được (giọng của job hoạt hình đang phải chạy native).
- Đã thử trên image hiện tại (2026-12-07): gắn 1 volume vào `/app/models` + thêm `uv` → `uv run --with soundfile python -c "import libs…"` chạy được trong container chỉ đọc, user 1000, gói vào volume.
- Phương án của ADR-0039 (container riêng nhận việc qua Temporal) cần thêm: chạy tiến trình từ xa cho cả runner lẫn tác vụ UI (theo dõi, huỷ, log, file kết quả), chia `gpu-lock` giữa hai container ([ADR-0028](0028-g5-media-gpu-lock.md): một khoá trong gateway), đổi `OpsTaskWorkflow` (versioning + replay). Nhiều phần mới, nhiều chỗ hỏng, trong khi lợi ích chính ("image app không chứa model") đã có sẵn nhờ cài-khi-dùng vào volume.

## Phương án đã cân nhắc

| | Cách làm | Được | Mất |
|---|---|---|---|
| **A (đề xuất)** | Container app (gateway — nơi runner và tác vụ UI chạy) tự chạy công cụ media: image `studio` thêm `uv`; volume `duti-models` gắn vào `/app/models`; gói / model **tải lần đầu dùng** vào volume (lần sau dùng lại, không vào image). GPU NVIDIA: `compose.gpu.yaml` thêm `gpus: all` cho gateway, bật bằng 1 dòng `.env` | Không đổi workflow / runner / TaskManager / `gpu-lock`; cùng script như native (parity); image chỉ nặng thêm `uv` (~40 MB); huỷ tác vụ, log, tiến độ như cũ | Gateway là nơi chạy việc nặng (như studio native); torch / model nằm trong volume (5–30 GB tuỳ dùng) |
| B (ADR-0039 GĐ2) | Service `media-worker` riêng, gateway gửi tiến trình sang qua Temporal queue `media` | Tách tiến trình nặng khỏi gateway; sau này đặt worker ở máy khác | Thêm cơ chế chạy từ xa (runner + tác vụ UI, huỷ, log), `gpu-lock` qua 2 container, đổi workflow có lịch sử; lâu hơn nhiều, rủi ro cao |
| C | Cài sẵn torch + model vào image | Lần đầu không phải chờ tải | Image 6–15 GB, build rất lâu; trái ADR-0039 (model không vào image) |

## Quyết định (đề xuất A)

1. **Image** `studio` (ADR-0039 GĐ1) thêm `uv` (cùng bản ghim digest của stage `uv`) và biến môi trường: `UV_PROJECT_ENVIRONMENT=/opt/venv`, `UV_NO_SYNC=1`, `UV_FROZEN=1`, `UV_PYTHON_DOWNLOADS=never`, `UV_CACHE_DIR=/app/models/uv-cache`, `HF_HOME=/app/models/hf-cache` — `uv run` không bao giờ sửa `/opt/venv` (chỉ đọc), gói thêm (`--with`) và model vào volume.
2. **Volume** `duti-models` → `/app/models` cho gateway (và service nào chạy công cụ media); `init` giao volume cho `DUTI_UID` như `duti-data` (ADR-0038).
3. **Capability**: profile thứ ba `compose` (ADR-0039 §Capability), GĐ2 bật `media.cpu` + `media.local_models`; `ai.local`, `ai.claude_cli` vẫn tắt tới GĐ3 / GĐ4; `ops.machine` tắt. Không có `if profile == …` trong code (ADR-0011).
4. **CPU mặc định**: VieNeu (`vieneu` CPU), faster-whisper CPU, Demucs CPU — chậm hơn GPU nhưng chạy được trên mọi máy (Mac Docker luôn CPU). **NVIDIA**: `compose.gpu.yaml` (`gpus: all` cho gateway); `env.sh` tự chọn `vieneu[cuda]` khi thấy `nvidia-smi`, như native. Bật: thêm `COMPOSE_FILE=compose.yaml:compose.gpu.yaml` vào `.env`.
5. **App**: lần đầu dùng một tính năng media, tác vụ / bước runner in "đang cài … (lần đầu, vài phút)" vào log như native; app hiện tiến độ tác vụ như mọi tác vụ.
6. Runner: `ANIM_NATIVE` giữ nguyên logic — trong container có `uv` + capability bật → bước voices tự chạy ở đây; thiếu thì vẫn chờ lệnh native (không hỏng).

## Hệ quả

- Máy chỉ có Docker: job hoạt hình chạy trọn trong Docker (giọng → dựng → render); kho giọng, nghe thử giọng, phụ đề khớp từ, tách beat / karaoke có trên UI Docker. Lần đầu mỗi tính năng: tải gói + model (VieNeu ~1–2 GB, Whisper ~1,5 GB, Demucs ~1 GB; CUDA lớn hơn).
- Ảnh AI, nhạc AI, LoRA vẫn tắt trong Docker tới GĐ4 (cần GPU NVIDIA).
- Xoá model để lấy chỗ: `docker volume rm duti-entertainment_duti-models` (tải lại khi dùng).
- Nếu sau này cần worker media ở máy khác (hosting, ADR-0014 / G8.7): làm phương án B lúc đó, ADR riêng.
