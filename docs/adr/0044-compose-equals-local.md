# ADR-0044: Bản Docker (`compose`) dùng được mọi tính năng như bản local

> Ngày: 2026-12-07 · Người quyết định: chủ dự án · Người yêu cầu: chủ dự án (chat: "Tôi muốn docker dùng cũng giống local được dùng full tất cả mọi thứ") · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận (phương án A)** — chủ dự án duyệt trong chat, 2026-12-07 ("Duyệt phương án A")
> Thay một phần: [ADR-0039](0039-compose-full-studio.md) (profile `compose` tắt `ops.machine`), [ADR-0041](0041-compose-local-ai-on-host.md) (`ai.local` chỉ bật khi thêm `compose.localai.yaml`)

## Bối cảnh

So sánh `config/capabilities.yaml` hôm nay, bản Docker khác bản local ở 3 chỗ. Các capability còn lại giống nhau.

| Capability | local | compose (hôm nay) | Bên trong là gì |
|---|---|---|---|
| `ops.machine` | bật | **tắt** | Kiểm tra (`make check` / pytest), doctor, `wsl_check`, tiến trình mồ côi, chọn thư mục PROMPT trên app, số GPU trên Trạng thái. và dán địa chỉ public / LINE webhook (card *Địa chỉ public* bị ẩn trong Docker) |
| `ai.local` | bật | chỉ khi bật `compose.localai.yaml` (biến `STUDIO_LOCAL_AGENT_URL`) | Engine local-ai-agent / Ollama, Lab thử model, giải phóng VRAM |
| `media.gpu_models` | bật | chỉ khi bật `compose.gpu.yaml` (`STUDIO_GPU`) | Ảnh AI, nhạc ACE-Step, LoRA nhân vật, bước asset |

Bản local bật cả 3 dù máy có thể thiếu GPU hay chưa chạy Ollama. Khi thiếu, bước đó báo lỗi rõ lúc chạy. Bản Docker thì ẩn hẳn nút. Chủ dự án muốn Docker giống local.

Hai giới hạn vật lý không bỏ được bằng cấu hình:
- **GPU:** container chỉ thấy GPU NVIDIA khi có `gpus: all` (`compose.gpu.yaml`). Gắn cái này vào stack mặc định thì máy không có NVIDIA (Mac, máy không có card) sẽ không khởi động được. Docker trên Mac không có GPU (Metal / MLX).
- **Thao tác máy chạy trong container:** doctor, `wsl_check`, tiến trình mồ côi xem *container*, không xem máy host. Image không có `make` hay `ps`.

## Phương án đã cân nhắc

| | Cách làm | Được | Mất |
|---|---|---|---|
| **A (đề xuất)** | **Profile `compose` = `local` trong `capabilities.yaml`**: mọi capability có cùng giá trị như `local` (bật `ops.machine`, `ai.local`, `media.gpu_models` vô điều kiện). Kèm phần cần để chạy được thật: **(1)** đưa nội dung `compose.localai.yaml` vào `compose.yaml` mặc định (địa chỉ local-ai-agent / Ollama của máy, đổi bằng `.env`); không chạy thì báo lỗi như bản local. **(2)** GPU: `make compose-up` tự thêm `compose.gpu.yaml` khi máy có `nvidia-smi`; không có GPU thì bước ảnh / nhạc báo "máy không có GPU NVIDIA" lúc chạy, giống local thiếu GPU. **(3)** Thao tác máy: image thêm `make` + `procps`; *Kiểm tra* chạy pytest trong container; doctor báo nền tảng của container (ghi rõ "trong Docker"); `wsl_check` báo "không áp dụng trong Docker". **(4)** Thư mục PROMPT: mount một thư mục của máy (`DUTI_PROMPT_HOST_DIR` trong `.env`, mặc định `./library/prompts`) vào container, app chọn thư mục con trong đó. Card *Địa chỉ public (VS Code → Ports)* / LINE webhook hiện lại trong Docker nhờ `ops.machine` | Docker hiện đủ mọi nút như local; ma trận capability còn 2 cột thật (máy studio / hosting) | Nút có thể hiện mà bấm báo lỗi (máy không GPU, chưa chạy Ollama) — giống local; image lớn hơn chút (`make`, `procps`); sửa test ma trận và test compose |
| B | Chỉ bật `ops.machine` ở `compose`, giữ `ai.local` / `media.gpu_models` theo file bật thêm | Ít đổi hơn, nút GPU / AI local chỉ hiện khi thật sự dùng được | Không phải "full như local": thiếu bước bật thêm thì vẫn ẩn |
| C | Giữ như hiện tại (+ ADR-0044 cho địa chỉ public) | Không đổi | Không đáp ứng yêu cầu |

`hosted` không đổi: vẫn tắt AI local, thao tác máy, GPU (ADR-0011).

## Quyết định

Phương án A.

## Hệ quả (nếu A)

- `config/capabilities.yaml`: cột `compose` giống `local`. Card địa chỉ public và `PUT /api/public-url` giữ `ops.machine`, nên hiện lại trong Docker.
- `compose.yaml`: thêm `STUDIO_LOCAL_AGENT_URL` / `STUDIO_OLLAMA_URL` mặc định trỏ vào máy host (cầu `local-ai-bridge` trên WSL giữ như ADR-0041), mount thư mục PROMPT; `compose.localai.yaml` chỉ còn để tương thích.
- `Makefile` `compose-up`: tự thêm `compose.gpu.yaml` khi có `nvidia-smi`.
- `Dockerfile` (studio stage): thêm `make`, `procps`.
- Task `doctor` / `wsl_check` / `check` chạy được trong container, báo rõ khi đang trong Docker.
- Test: `tests/libs/test_capabilities.py` (ma trận compose = local), `tests/harness/test_compose.py` (env mặc định, mount PROMPT, gpu theo `nvidia-smi`), test task trong container.
- Docs: `docs/RUNBOOK.md` §0, `AGENTS.md` quy tắc 11 (AI local / thao tác máy bật ở `local` **và `compose`**), `MAP.md`, `PLAN.md` 6.6.
- Người dùng chạy: `docker compose up -d --build` rồi thử Kiểm tra, doctor, ảnh / nhạc GPU, engine local.

## Ghi chú khi làm (2026-12-07)

- Token của local-ai-agent (`<DUTI_LOCAL_AGENT_DIR>/.logs`) vẫn mount qua `compose.localai.yaml`. Đưa mount này vào `compose.yaml` thì máy chưa có local-ai-agent sẽ bị Docker tạo thư mục `~/local-ai-agent/.logs` bằng root, làm hỏng lần `git clone` local-ai-agent sau này. `make compose-up` (`tools/compose_files.py`) chỉ thêm file đó khi thư mục đã có; hoặc đặt `STUDIO_LOCAL_AGENT_TOKEN` trong `.env`.
- Thư mục PROMPT mặc định mount `library/` (luôn có), vì cùng lý do; thư mục thật đặt bằng `DUTI_PROMPT_HOST_DIR`.
- *Kiểm tra* trong container chạy `uv run pytest -q -p no:cacheprovider` (image không có Node / app nên không chạy được `make check`).
