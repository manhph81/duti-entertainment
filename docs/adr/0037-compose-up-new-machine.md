# ADR-0037: Máy mới chỉ cần `docker compose up` — stack compose mặc định đủ app

> Ngày: 2026-12-06 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận** — chủ dự án duyệt trước theo đề xuất, 2026-12-06 ("Mọi Q&A sẽ đều chấp nhận theo recommend").
> Thay một phần [ADR-0015](0015-docker-aws-ecs-ecr.md):
> - §1 (bảng stage): thêm stage `web` (Node) build app Expo cho web, `runtime` chép kết quả vào `/app/apps/app/dist`;
> - §2 (profile `compose`): service app **không** còn sau `profiles: ["app"]`; bí mật của stack do container `init` sinh vào volume thay cho `make compose-secrets` → `.compose/`.
>
> Giữ nguyên: ADR-0002 / ADR-0014 / AGENTS.md quy tắc 4.7 và 12 — worker GPU / MLX / Ollama **không** vào image, không Docker trên Mac; profile `local` (`./run.sh`) vẫn là chuẩn parity 1:1; ADR-0011 (2 profile, capability).

## Bối cảnh

Chủ dự án muốn: trên máy mới (WSL2 hoặc macOS) chỉ cần `git clone` / `git pull` rồi `docker compose up` là dùng được app A→Z, không cài tay uv, Python, Node / Expo, ffmpeg, Temporal.

Kiểm tra stack compose của G6.3 (2026-12-06) thấy còn thiếu:

| # | Chỗ thiếu | Hậu quả |
|---|---|---|
| 1 | 7 service RPC + `gateway` nằm trong `profiles: ["app"]` | `docker compose up` chỉ bật Temporal, Postgres, S3 — không có UI |
| 2 | `secrets:` đọc file `.compose/*` do `make compose-secrets` (cần `uv` trên máy) sinh | máy mới: `docker compose up` báo lỗi thiếu file trước khi chạy gì |
| 3 | `.dockerignore` loại `dist`, image không có Node | `/ui/` chỉ có `ui/` cũ; app Expo phải `make app-setup` + `make app-web` trên máy (cần Node) |
| 4 | bff chỉ coi client `127.0.0.1` là "máy này"; trong Docker trình duyệt của máy đi qua cổng publish nên tới từ IP gateway của mạng bridge (Docker Engine: `172.x.0.1`, Docker Desktop: `192.168.65.1`) | mở `http://localhost:8080/ui/` bị chuyển sang `/remote/login` (đang tắt) — không vào được UI |
| 5 | `read_only: true` nhưng app ghi vào `library/` (nhân vật, kênh), `.env` (token đăng bài), `config/studio.local.yaml` | các thao tác đó lỗi `Read-only file system` |
| 6 | Temporal không có healthcheck, service RPC cũng không; `depends_on` chỉ `service_started` | gateway có thể khởi động trước Temporal / service RPC và dừng (ADR-0030: thiếu Temporal = dừng) |
| 7 | Không `restart` | một container dừng thì phải bật tay |

Đã đạt sẵn: ffmpeg + font tiếng Việt trong image; mọi image gốc (python, uv, node, temporal, postgres, seaweedfs) là *multi-arch index* có `linux/amd64` + `linux/arm64` (kiểm bằng `docker buildx imagetools inspect`, 2026-12-06) nên cùng `Dockerfile` build được trên WSL2 và Mac M1; `.env` đã là tuỳ chọn (`required: false`); cổng chỉ mở trên `127.0.0.1`.

## Quyết định

### 1. Một lệnh: `docker compose up`

- Bỏ `profiles: ["app"]`: `docker compose up` bật `init` → `temporal`, `postgres`, `s3` → 7 service RPC → `gateway`. Chỉ `check` (chạy test) còn sau profile `check`.
- Thứ tự bằng `depends_on` + healthcheck: `init` xong (`service_completed_successfully`) → Temporal khoẻ (`temporal operator cluster health`) + Postgres khoẻ → mỗi service RPC khoẻ (`/healthz` có token, [tools/compose_health.py](../../tools/compose_health.py)) → gateway (healthcheck `/healthz`). Mọi service `restart: unless-stopped`.
- `make compose-up` = `docker compose up -d --build` + kiểm cổng; `make compose-app-up` giữ làm tên khác của nó.

### 2. Container `init` thay `make compose-secrets`

[tools/compose_init.py](../../tools/compose_init.py), chạy 1 lần mỗi `up` bằng chính image `duti/app:local` (user 10001, root filesystem chỉ đọc):

1. sinh `postgres_password`, `database_url`, `service_token` vào volume `duti-secrets` (1 lần, không bao giờ ghi đè); các container khác gắn volume này **chỉ đọc** ở `/run/secrets` nên đường `*_FILE` giữ như cũ;
2. tạo `projects/`, `music/`, `state/` trên volume `duti-data`;
3. chép `library/` của image vào volume `duti-library` (gắn ở `/app/library`), **chỉ file còn thiếu** — file đã có (người dùng / app đã sửa) giữ nguyên.

Bí mật vẫn không vào image, không vào `.env`, không in ra log. Volume chỉ container của stack và root trên máy đọc được. `.compose/` cũ không còn được đọc (Postgres chưa được service nào dùng, nên đổi mật khẩu không ảnh hưởng dữ liệu app).

### 3. Image tự build app Expo

Stage `web` (`node:22-bookworm-slim`, ghim digest): `npm ci` theo `package-lock.json` rồi `npm run export:web`; `runtime` chép `dist` vào `/app/apps/app/dist`. Compose đặt `DUTI_UI_APP=${DUTI_UI_APP:-expo}` cho gateway nên `/ui/` là app mới, `ui/` cũ vẫn ở `/ui-legacy/`. Không tải script từ CDN lúc chạy (giữ quy tắc 10).

### 4. Trình duyệt của máy được coi là "máy này" — chỉ khi chạy compose

- Biến mới `DUTI_LOCAL_CLIENTS` (chỉ compose đặt, chỉ cho gateway): danh sách IP thêm vào tập client local; chữ `gateway` = gateway của route mặc định trong container (đọc `/proc/net/route`, [libs/platform/container.py](../../libs/platform/container.py)). Compose đặt `"gateway 192.168.65.1"` (Docker Engine trên WSL2 / Linux · Docker Desktop).
- An toàn dựa trên: cổng của gateway chỉ publish ở `127.0.0.1` của máy (test chặn cổng khác); container khác trong stack kết nối bằng IP riêng của nó, không phải IP gateway; kiểm `Host` và header proxy giữ nguyên; cổng public `8081` vẫn chỉ 4 nhóm đường. Không đặt biến = như cũ (profile `local`).

### 5. Chỗ ghi của app chuyển sang volume

- `DUTI_TOKENS_FILE` (mới, [services/publish/tokens.py](../../services/publish/tokens.py)): file token đăng bài thay `.env` của repo → `/var/lib/duti/state/tokens.env`.
- `STUDIO_LOCAL_CONFIG` (có sẵn) → `/var/lib/duti/state/studio.local.yaml`; `library/` → volume `duti-library`; `HOME` / `XDG_CACHE_HOME` → `/tmp`.

### 6. Phần chạy trong Docker và phần phải native

| Trong `docker compose up` | Native (không đổi) — app báo qua capability |
|---|---|
| UI Expo + bff + edge + orchestrator (worker Temporal), 7 service RPC, Temporal, Postgres, S3, ffmpeg (dựng / render CPU, video QA, cắt nhạc), Agent chat, đăng bài, LINE (khi có `.env`) | `ai.local` (Ollama / local-ai-agent), `ai.claude_cli`, `media.local_models` (TTS, ảnh, Whisper, Demucs, LoRA, giọng game), `ops.machine` |

Container chạy `DUTI_PROFILE=hosted` như ADR-0015 §2, nên các tính năng bên phải bị chặn đủ 5 lớp của ADR-0011 (không sập): API 409 `feature_disabled`, `GET /api/capabilities` → app ẩn / hiện lý do, engine bị bỏ qua, cảnh báo khởi động. Lời báo trong `config/capabilities.yaml` nói rõ "cần cài native và chạy `./run.sh`". Muốn dùng model GPU / Ollama: chạy native theo profile `local`, hoặc worker native nối vào Temporal của compose (ADR-0014, G8.7).

## Hệ quả

- (+) Máy mới chỉ cần Docker (Docker Desktop trên Mac; Docker Engine trong WSL2 hoặc Docker Desktop + WSL integration trên Windows).
- (+) Một lệnh cho cả WSL2 (amd64) và Mac M1 (arm64): image build theo kiến trúc của máy.
- (−) Build lần đầu lâu (pip / npm / Expo export, vài phút) và image to hơn (thêm `dist`, không thêm Node vào `runtime`).
- (−) File mới trong `library/` của git chỉ vào volume ở lần `docker compose up --build` sau; file đã có trên volume không được cập nhật theo git (cố ý, để không mất sửa đổi của người dùng).
- (−) Ghi `config/studio.yaml` từ app (đổi engine / giọng TTS mặc định) vẫn lỗi trong Docker vì root filesystem chỉ đọc; các thao tác này chủ yếu thuộc tính năng local (Ollama / TTS) đã tắt ở `hosted`. Việc tiếp theo nếu cần: chuyển các khoá đó sang `studio.local.yaml` (ADR-0035) bằng ADR riêng.
- (−) Render hoạt hình 2D (HyperFrames + chrome-headless-shell, `./scripts/anim.sh install`) chưa có trong image — vẫn chạy native.
- Cập nhật theo: `compose.yaml`, `Dockerfile`, `Makefile`, `tools/compose_{init,health,secrets,golden}.py`, `libs/platform/container.py`, `services/bff/api.py` (`is_local`), `services/publish/tokens.py`, `config/capabilities.yaml` (lời báo), `tests/harness/test_{compose,harness}.py`, `docs/RUNBOOK.md` §0, `docs/DEPLOY-AWS.md`, `SPEC.md` P-6, `PLAN.md` G6.5, `MAP.md`.

## Phương án đã cân nhắc

- **Giữ `profiles: ["app"]`, ghi hướng dẫn `docker compose --profile app up`**: không đạt yêu cầu "chỉ `docker compose up`", vẫn cần `make compose-secrets`.
- **Bind mount cả repo vào container**: `git pull` thấy ngay, nhưng trên WSL2 / Linux user 10001 không ghi được file của người dùng (uid 1000), phải chạy container bằng uid của máy — compose không tự biết uid nếu không có `.env`.
- **Đặt subnet cố định cho mạng compose rồi tin IP gateway đó**: dễ đụng subnet có sẵn trên máy; đọc gateway trong container không cần đoán.
- **Profile thứ ba `docker` bật `ai.local` qua `host.docker.internal:11434`**: đổi ADR-0011 (2 profile) và quy tắc 11; để sau khi có nhu cầu thật.
- **Đưa Ollama / model GPU vào compose**: trái ADR-0002 / 0014 (không GPU trong Docker trên Mac, image không chứa model).
