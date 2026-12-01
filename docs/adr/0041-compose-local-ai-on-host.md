# ADR-0041: Docker dùng local-ai-agent đang chạy native trên máy (`STUDIO_LOCAL_AGENT_URL`), cầu nối chỉ mở cho container

> Ngày: 2026-12-07 · Người quyết định: chủ dự án · Người yêu cầu: chủ dự án (chat: "run bằng docker đang không trỏ sang local-ai ở ~/local-ai-agent/scripts/run.sh được -> Fix nó, có thể thêm env khai báo ai_api") · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận (phương án A)** — chủ dự án duyệt trong chat, 2026-12-07 ("Duyệt phương án A")
> Thay một phần: [ADR-0039](0039-compose-full-studio.md) §"Giai đoạn 3" (Ollama trong Docker, engine `local` gọi Ollama trực tiếp). GĐ4 giữ nguyên.

## Bối cảnh

- Trong stack compose, capability `ai.local` tắt cứng (`config/capabilities.yaml`, cột `compose: false`) → engine `local`, Lab, danh sách model, VRAM đều bị chặn, dù trên máy đã có local-ai-agent (`~/local-ai-agent/scripts/run.sh`, `:8888`) và Ollama (`:11434`).
- Đo trên máy WSL2 (2026-12-07): cả hai chỉ nghe ở `127.0.0.1`. Container không tới được `127.0.0.1` của máy. Docker chạy native trong WSL (không phải Docker Desktop), nên `host.docker.internal` (= `host-gateway`, IP cầu `docker0`) chỉ tới được dịch vụ nghe ở IP đó / `0.0.0.0`.
- local-ai-agent chặn header `Host` lạ (chống DNS rebinding; thêm tên qua `UI_ALLOWED_HOSTS`) và `/api/complete` cần `X-Agent-Token`. Ollama URL đang ghi cứng `http://localhost:11434` ở `services/bff/api.py` (VRAM, danh sách model).
- Docker Desktop trên Mac: `host.docker.internal` tới thẳng dịch vụ `127.0.0.1` của macOS, không cần cầu.

## Phương án đã cân nhắc

| | Cách làm | Được | Mất |
|---|---|---|---|
| **A (đề xuất)** | Env `STUDIO_LOCAL_AGENT_URL` / `STUDIO_OLLAMA_URL` cho container; `ai.local` ở profile `compose` **bật khi có `STUDIO_LOCAL_AGENT_URL`**. Trên WSL thêm service `local-ai-bridge` (`compose.localai.yaml`, `network_mode: host`, socat ghim digest) nghe **chỉ ở IP cầu `docker0`** → chuyển tới `127.0.0.1:8888` / `:11434`. Bật bằng 1 dòng `.env` như GPU | Không sửa local-ai-agent (chỉ thêm `UI_ALLOWED_HOSTS=host.docker.internal` vào env của nó); không mở cổng ra LAN; Mac không cần cầu; dùng chung model / key / quota của local-ai như studio native | Thêm 1 container nhỏ trên WSL; local-ai phải đang chạy trên máy (tắt thì engine `local` báo lỗi như native) |
| B | Cho local-ai-agent + Ollama nghe `0.0.0.0` (`UI_HOST`, `OLLAMA_HOST`) | Không thêm container | Mở `:8888` / `:11434` ra cả mạng LAN (WSL mirrored: `eth3` là IP LAN); Ollama không có xác thực; API của local-ai chạy được code → rủi ro cao |
| C | ADR-0039 GĐ3 gốc: Ollama trong Docker, không dùng local-ai | Máy chỉ có Docker vẫn có AI local | Mất model API / quota / 429 của local-ai; tải lại model vào volume; không phải điều chủ dự án cần lúc này (giữ làm việc sau nếu cần) |

## Quyết định (đề xuất A)

1. **Env** (compose, cho mọi service gọi AI local — `gateway`, `creative`): `STUDIO_LOCAL_AGENT_URL` (mặc định trống = tắt), `STUDIO_LOCAL_AGENT_TOKEN` (`.env`, đọc qua `get_secret`; không có thì như native), `STUDIO_OLLAMA_URL` (mặc định `http://localhost:11434`, thay chỗ ghi cứng trong `services/bff`). `extra_hosts: host.docker.internal:host-gateway`.
2. **Capability**: `config/capabilities.yaml` cho phép giá trị `env:<TÊN>` ở một profile = bật khi biến đó có giá trị; `ai.local.compose: env:STUDIO_LOCAL_AGENT_URL`. Đọc trong `libs/platform/capabilities` (không `if profile == …`), có test ma trận. `ops.machine` vẫn tắt trong Docker.
3. **Cầu WSL**: `compose.localai.yaml` thêm service `local-ai-bridge` (`network_mode: host`, user không phải root, chỉ socat) lấy IP `docker0` lúc khởi động, nghe `IP:8888` và `IP:11434`, chuyển tới `127.0.0.1`. Không bao giờ nghe `0.0.0.0`.
4. **Bật** (RUNBOOK §0.4): thêm vào `.env` của duti `STUDIO_LOCAL_AGENT_URL=http://host.docker.internal:8888`, `STUDIO_OLLAMA_URL=http://host.docker.internal:11434`, và trên WSL `COMPOSE_FILE=compose.yaml:compose.localai.yaml` (có GPU: thêm `:compose.gpu.yaml`); trong env của local-ai-agent thêm `UI_ALLOWED_HOSTS=host.docker.internal`, rồi chạy lại `scripts/run.sh`.
5. Khởi động: thiếu / không gọi được local-ai → cảnh báo (lớp 5 của ADR-0011), không dừng stack.

## Hệ quả

- Docker có engine `local`, Lab, danh sách model, giải phóng VRAM như `./run.sh` native — miễn local-ai-agent đang chạy trên máy.
- `gpu-lock` vẫn nằm trong gateway (ADR-0028); Ollama trên máy dùng chung GPU với việc nặng trong Docker như native.
- Máy chỉ có Docker (không có local-ai): `ai.local` vẫn tắt như hiện nay; phương án C để lại cho ADR sau nếu cần.
