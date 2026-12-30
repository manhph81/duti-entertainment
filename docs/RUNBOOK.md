# Runbook vận hành — Duti Entertainment (G6.4)

Tài liệu vận hành hằng ngày cho profile **`local`** (`./run.sh`) và **`compose`** (`docker compose up`). Quy trình chạy video P0 xem thêm [P0-RUNBOOK.md](P0-RUNBOOK.md); danh sách lệnh đầy đủ ở [COMMANDS.md](COMMANDS.md); bảo mật ở [SECURITY.md](SECURITY.md).

---

## 0. Máy mới: chỉ cần Docker ([ADR-0037](adr/0037-compose-up-new-machine.md))

Không cài uv, Python, Node / Expo, ffmpeg hay Temporal lên máy: mọi thứ build trong image.

### 0.1. Cài Docker (một lần)

| Máy | Cách |
|---|---|
| **macOS** (Intel hoặc Apple Silicon) | Cài **Docker Desktop** → mở app, chờ biểu tượng cá voi báo *Running*. Nên để Settings → Resources → Memory ≥ 6 GB (bước build app web cần RAM). |
| **Windows + WSL2** | Cách 1: **Docker Desktop for Windows** → Settings → Resources → WSL integration → bật cho distro Ubuntu. Cách 2: Docker Engine ngay trong Ubuntu (`sudo apt install docker.io docker-compose-v2` hoặc theo docs.docker.com/engine/install/ubuntu), rồi `sudo usermod -aG docker $USER` và mở lại terminal. |

Kiểm tra (trong Terminal của Mac / Ubuntu của WSL2): `docker compose version` in ra **v2.24 trở lên**.

### 0.2. Chạy

```bash
git clone <địa chỉ repo> duti-entertainment     # máy đã có repo: git pull
cd duti-entertainment
cp .env.example .env                             # TUỲ CHỌN — chỉ khi cần LINE / đăng bài / key API; bỏ qua vẫn chạy
docker compose up                                # lần đầu build image vài phút; thêm -d để chạy nền
```

- WSL2: clone vào ổ Linux (`~/…`), **không** để repo ở `/mnt/c/…` (build chậm, lỗi quyền).
- Lần đầu: Docker tải image gốc, build Python + app web Expo (stage `web`) — 5–15 phút tuỳ máy. Lần sau vài giây.
- Image build đúng kiến trúc của máy (amd64 trên WSL2, arm64 trên Mac M1/M2/M3) — không cần cờ `--platform`.

### 0.3. Dấu hiệu thành công

1. Log có `init-1 exited with code 0` (dòng `init: secrets …`, `init: library +N file mới`).
2. `docker compose ps` (cửa sổ khác): `temporal`, `postgres`, 7 service `catalog notify qa publish creative beat media` và `gateway` đều **Up (healthy)**; `init` đã *Exited (0)*.
3. Mở **http://localhost:8080/ui/** → app Duti (Expo) hiện ra, **không** bị chuyển sang trang `/remote/login`. UI cũ ở `/ui-legacy/`.
4. Temporal UI: **http://localhost:8233**.
5. Kiểm nhanh bằng lệnh: `curl -s -o /dev/null -w '%{http_code}\n' http://localhost:8080/ui/` → `200`; `curl -s http://localhost:8081/healthz` → `{"ok":true,…}`.

### 0.4. Chạy gì trong Docker, gì phải native

**Bản Docker có mọi tính năng như bản local** ([ADR-0044](adr/0044-compose-equals-local.md)): cùng một bảng capability. Phần cần máy thì giống local — nút luôn hiện, thiếu thì báo lỗi rõ lúc chạy (máy không có GPU NVIDIA, local-ai-agent chưa chạy).

| Tính năng | Trong Docker |
|---|---|
| UI, API, LINE, orchestrator, 7 service, dựng / render, video QA, cắt nhạc, Agent chat, đăng bài, hoạt hình 2D ([ADR-0039](adr/0039-compose-full-studio.md)), giọng / phụ đề / beat ([ADR-0040](adr/0040-compose-media-in-app-image.md)), engine `claude` | Chạy trong container |
| AI local (engine `local`, Lab, model Ollama, giải phóng VRAM) | Dùng local-ai-agent / Ollama **đang chạy native trên máy** (bên dưới) |
| Ảnh AI (mflux), nhạc AI (ACE-Step), LoRA nhân vật | GPU NVIDIA của máy: `make compose-up` tự gắn `compose.gpu.yaml` khi thấy `nvidia-smi`. Mac / máy không card: báo "cần GPU" lúc chạy |
| Kiểm tra, doctor, tiến trình mồ côi | Chạy **trong container**: Kiểm tra = bộ test Python, doctor báo môi trường container. `wsl_check` không áp dụng (chạy trên máy) |
| Địa chỉ public (VS Code → Ports) + Webhook LINE | Như bản cũ: VS Code → Ports → cổng **8081** → Public → dán ở *Trạng thái & cấu hình* |
| Thư mục PROMPT (hoạt hình) | Đặt `DUTI_PROMPT_HOST_DIR=<thư mục trên máy>` trong `.env`, `up` lại, rồi chọn trong app ở **Thư mục của máy** (mount chỉ đọc; mặc định `library/`) |
| Trần RAM | Container `gateway` (render, giọng, beat, ảnh / nhạc AI) tối đa `10g`; đổi bằng `DUTI_GATEWAY_MEM` trong `.env`. Vượt trần → bước đó báo lỗi thay vì làm treo cả WSL (job 0054, 2026-12-08) |

**Nên bật bằng `make compose-up`** (thay cho `docker compose up -d --build`): nó tự thêm `compose.gpu.yaml` khi máy có card NVIDIA, `compose.localai.yaml` khi có `~/local-ai-agent`, và cầu `local-ai-bridge` khi Docker Engine cài thẳng trong WSL / Linux (`tools/compose_files.py`). Nếu `.env` đã có `COMPOSE_FILE` / `COMPOSE_PROFILES` thì giữ đúng như bạn đặt. `docker compose up` trơn vẫn chạy được, chỉ không tự gắn GPU / token.

Giọng, phụ đề, beat trong Docker: **lần đầu dùng** mỗi tính năng, tác vụ / bước runner tải gói + model vào volume `duti-models` (VieNeu ~1 GB, Whisper ~0,6 GB, Demucs ~1 GB; xem tiến độ ở log tác vụ), lần sau dùng ngay. Không có GPU NVIDIA thì chạy **CPU** (chậm hơn, Mac Docker luôn CPU).

Ảnh AI / nhạc AI / LoRA (cần `compose.gpu.yaml`): lần đầu bước assets / tác vụ nhân vật cài mflux vào `models/venvs/mflux`, clone + `uv sync` ACE-Step vào `models/ACE-Step-1.5` (PyTorch, vài GB, có thể lâu) — tất cả trong volume `duti-models`, cùng đường chạy như studio native trên WSL2.

**Engine `claude` trong Docker** (ADR-0039 GĐ4): Claude Code CLI có sẵn trong image (phiên bản khoá ở `tools/claude-code/`).

*WSL2 / Linux — dùng chung phiên của máy* ([ADR-0066](adr/0066-compose-shares-claude-login.md)): đã `claude auth login` trên máy thì `make compose-up` tự gắn `compose.claude.yaml`. Tự đặt `COMPOSE_FILE` trong `.env` thì thêm `:compose.claude.yaml` vào cuối. Kiểm tra: `docker compose exec gateway claude auth status` → `"loggedIn": true`. Đăng xuất ở một bên là đăng xuất cả hai.

*macOS (phiên nằm trong Keychain, không dùng chung được) hoặc muốn phiên riêng* — đăng nhập **một lần** trong container (người dùng chạy, mở trình duyệt theo link nó in):
```
docker compose exec -it gateway claude
```
gõ `/login`, làm theo hướng dẫn, xong gõ `/exit`. Thông tin đăng nhập nằm trong volume `duti-data` (`state/claude`, `CLAUDE_CONFIG_DIR`), không vào image / log; `docker compose up --build` không mất. Kiểm tra: `docker compose exec gateway claude -p "ok"` trả lời được. Chưa đăng nhập thì bước dùng engine `claude` báo lỗi đăng nhập — chọn engine khác (Local-AI / Agent chat) hoặc đăng nhập.

*macOS — chép phiên của máy, không đăng nhập lần hai* ([ADR-0069](adr/0069-macos-copy-claude-login.md)): thao tác tay, chỉ khi bạn chấp nhận rủi ro bên dưới; `make compose-up` không tự làm. Stack đang chạy, ở gốc repo (macOS có thể hỏi quyền Keychain → *Allow*):
```bash
security find-generic-password -s "Claude Code-credentials" -w \
  | python3 -I -c 'import json,sys; print(json.dumps({"claudeAiOauth": json.load(sys.stdin)["claudeAiOauth"]}))' \
  | docker compose exec -T gateway sh -c 'umask 077; cd /var/lib/duti/state/claude || exit 1
      [ ! -e .credentials.json ] || { echo "da co phien, khong ghi de"; exit 1; }
      cat > .credentials.tmp; [ -s .credentials.tmp ] || { rm -f .credentials.tmp; echo "khong doc duoc phien"; exit 1; }
      mv .credentials.tmp .credentials.json'
docker compose exec gateway claude auth status      # "loggedIn": true
```
Dùng cho cả `gateway` và `creative`; UI cập nhật sau khoảng 1 phút. Lưu ý:
- Đây là **hai bản** của một phiên: một bên làm mới token thì bên kia có thể bị đăng xuất, kể cả CLI trên máy. Đổi tài khoản trên máy thì Docker không đổi theo. Đừng `claude auth logout` trong container.
- Docker bị đăng xuất, hoặc lệnh báo đã có phiên: đăng nhập riêng bằng `docker compose exec -it gateway claude auth login`, không chép lại. CLI trên máy bị đăng xuất: `claude auth login` trên máy.
- Token nằm dạng file trong volume `duti-data`: không chia sẻ, không sao lưu volume này ra ngoài.

**AI local trong Docker** ([ADR-0041](adr/0041-compose-local-ai-on-host.md), mặc định từ [ADR-0044](adr/0044-compose-equals-local.md)): engine `local`, Lab, model Ollama, giải phóng VRAM dùng **local-ai-agent đang chạy native trên máy** (`~/local-ai-agent/scripts/run.sh`, `:8888` + Ollama `:11434`). `compose.yaml` đã trỏ sẵn vào máy (`host.docker.internal`).
1. Env của local-ai-agent (file env nó đọc, vd `.env.dev`): thêm `UI_ALLOWED_HOSTS=host.docker.internal`, rồi chạy lại `scripts/run.sh`.
2. `make compose-up` (tự gắn token `compose.localai.yaml` và cầu `local-ai-bridge` khi cần). Tự đặt `COMPOSE_FILE` trong `.env` thì nhớ giữ `compose.localai.yaml`; Docker Engine cài thẳng trong WSL / Linux thì thêm `COMPOSE_PROFILES=local-ai-bridge` — cầu chỉ nghe ở IP `docker0`, không mở cổng ra LAN. Docker Desktop (Windows, Mac) không cần cầu.
3. Log gateway không còn cảnh báo "local-ai-agent"; app → Lab / chọn engine thấy model.

Địa chỉ khác: `DUTI_LOCAL_AGENT_URL`, `DUTI_OLLAMA_URL` trong `.env`; local-ai-agent clone chỗ khác: `DUTI_LOCAL_AGENT_DIR` (để đọc `.logs/complete-token`; hoặc đặt `STUDIO_LOCAL_AGENT_TOKEN`). Không đặt `STUDIO_LOCAL_AGENT_URL=http://host.docker.internal…` trong `.env`: biến đó là của `./run.sh` native.

Hai cách chạy (Docker và `./run.sh` §1.1) dùng **chung một bản dữ liệu** `projects/` + `library/` của source ([ADR-0038](adr/0038-compose-shares-projects.md)): job làm bằng lệnh native hiện ngay trên UI Docker, output của Docker nằm ở `projects/<job>/`.

Job hoạt hình trên UI Docker chạy trọn trong container: giọng (VieNeu) → dựng trang → render (HyperFrames, HyperFrames khoá phiên bản ở `tools/hyperframes/`). Kiểm tra: `docker compose exec gateway ./scripts/anim.sh doctor` (Node, FFmpeg, Chrome ✔). Docker trên Mac Apple Silicon (arm64) render bằng chromium của Debian vì Chrome cho Testing không có bản linux/arm64.

**Không bật `./run.sh` khi gateway Docker đang chạy** (hai runner cùng ghi `projects/studio.db`). Đổi sang native: `docker compose stop gateway` rồi `./run.sh`; quay lại Docker: dừng `./run.sh` rồi `docker compose up -d`. Lệnh lẻ (`job`, `anim.sh`, `render.sh`) chạy native lúc UI Docker mở là bình thường.

### 0.5. Dữ liệu, cổng, dừng

- Dữ liệu job + thư viện = thư mục `projects/` và `library/` của source (bind mount, dùng chung với studio native — [ADR-0038](adr/0038-compose-shares-projects.md)); backup như studio native.
- Riêng của Docker (volume): `duti_duti-data` (`state/`: token đăng bài, cài đặt máy của Docker), `duti_duti-secrets` (mật khẩu Postgres + token giữa service, tự sinh), `duti_duti-models` (gói + model media tải lần đầu dùng — xoá để lấy chỗ: `docker compose down && docker volume rm duti_duti-models`, tải lại khi dùng), `duti_temporal-home`, `duti_postgres`, `duti_s3`.
- Container app chạy bằng user của máy `DUTI_UID:DUTI_GID` (mặc định `1000:1000` = user đầu tiên của WSL2; Mac không cần). Máy Linux có uid khác: `echo "DUTI_UID=$(id -u)" >> .env && echo "DUTI_GID=$(id -g)" >> .env`.
- Bản chép cũ trước ADR-0038 (volume `duti_duti-library`, `duti-data/projects`, `duti-data/music`) không còn dùng; xoá khi muốn lấy lại chỗ: `docker compose down && docker volume rm duti_duti-library && docker run --rm -v duti_duti-data:/d alpine rm -rf /d/projects /d/music` (dữ liệu thật ở `projects/` của source không bị đụng).
- **Vào từ điện thoại / máy khác trong mạng LAN** ([ADR-0045](adr/0045-compose-lan-access.md)): thêm vào `.env` `DUTI_LAN_BIND=0.0.0.0` và `STUDIO_REMOTE_PASSWORD=<mật khẩu ≥ 12 ký tự>`, rồi `make compose-up`. Mở `http://<IP máy>:8082/ui/` → trang đăng nhập → nhập mật khẩu. Trên chính máy studio vẫn dùng `http://localhost:8080/ui/` (không mật khẩu). Cổng 8082 luôn bắt đăng nhập, kể cả từ chính máy. Mật khẩu đi qua HTTP thường: chỉ dùng Wi-Fi tin cậy. WSL2 không bật *mirrored networking*: IP của WSL khác IP của Windows, máy khác phải đi qua Windows — chạy PowerShell (Admin) `netsh interface portproxy add v4tov4 listenport=8082 listenaddress=0.0.0.0 connectport=8082 connectaddress=<IP WSL>` và mở cổng 8082 trong Windows Firewall.
- Cổng (chỉ `127.0.0.1`): UI `8080`, public LINE / media `8081`, LAN `8082` (mở ra LAN khi `DUTI_LAN_BIND=0.0.0.0`), Temporal `7233` / UI `8233`, Postgres `15432`, S3 `18333`. Trùng cổng → đặt `DUTI_UI_PORT`, `DUTI_PUBLIC_PORT`, `DUTI_TEMPORAL_PORT`, `DUTI_TEMPORAL_UI_PORT`, `DUTI_POSTGRES_PORT`, `DUTI_S3_PORT` trong `.env` rồi `docker compose up` lại.
- Dừng: `Ctrl+C` (hoặc `docker compose down`) — giữ dữ liệu. **`docker compose down -v` xoá luôn mọi volume dữ liệu.**
- Cập nhật code: `git pull && docker compose up --build`.

### 0.6. Sự cố hay gặp

| Triệu chứng | Cách xử lý |
|---|---|
| `/ui/` chuyển sang `/remote/login` | Docker của máy cho trình duyệt đi từ IP khác `gateway` / `192.168.65.1`: xem `docker compose logs gateway`, rồi đặt IP thấy được vào `DUTI_LOCAL_CLIENTS` (sửa `compose.yaml`) hoặc dùng mật khẩu `STUDIO_REMOTE_PASSWORD` trong `.env` |
| Build dừng ở `npm ci` / `export:web` (`Killed`, exit 137) | Thiếu RAM: Docker Desktop → Resources → Memory ≥ 6 GB; WSL2: tăng `memory=` trong `%UserProfile%\.wslconfig` |
| `port is already allocated` | Đổi cổng trong `.env` (mục 0.5) |
| Một service *unhealthy* | `docker compose logs <service>`; `docker compose restart <service>` |
| `init` thoát 1: `user …:… không ghi được /var/lib/duti/projects` | uid của bạn khác 1000: ghi `DUTI_UID` / `DUTI_GID` vào `.env` (mục 0.5) rồi `docker compose up -d` |
| Gateway không khởi động: `could not select device driver "nvidia"` / `no GPU` | `.env` có `COMPOSE_FILE=…compose.gpu.yaml` trên máy không có GPU NVIDIA (hoặc Docker chưa bật GPU): xoá dòng đó rồi `docker compose up -d` |
| Log gateway: `local-ai-agent (…) từ chối Docker` / app báo AI local lỗi 400 | Chưa thêm `UI_ALLOWED_HOSTS=host.docker.internal` vào env của local-ai-agent, hoặc chưa chạy lại `scripts/run.sh` của nó |
| Log gateway: `không gọi được local-ai-agent` | local-ai-agent chưa chạy trên máy; Docker Engine native trong WSL: thêm `COMPOSE_PROFILES=local-ai-bridge` (mục 0.4) |
| Bước / tác vụ engine `claude` báo `Invalid API key` / `Please run /login` | Chưa đăng nhập Claude Code trong Docker: `docker compose exec -it gateway claude` → `/login` (mục 0.4) |
| Ảnh AI / nhạc AI / LoRA báo lỗi không có GPU | Máy có card NVIDIA: bật bằng `make compose-up` (tự gắn `compose.gpu.yaml`), hoặc giữ `compose.gpu.yaml` trong `COMPOSE_FILE` của `.env`. Máy không card / Mac: tính năng này không chạy được (dùng API trả tiền) |
| `http://<IP máy>:8080` không vào được | Đúng thiết kế: 8080 chỉ cho chính máy. Từ máy khác dùng cổng LAN `8082` (mục 0.5, [ADR-0045](adr/0045-compose-lan-access.md)) |
| `http://<IP máy>:8082` báo "đăng nhập đang tắt" | Chưa đặt `STUDIO_REMOTE_PASSWORD` (≥ 12 ký tự) trong `.env`: đặt rồi `make compose-up` |
| Tác vụ *wsl_check* báo "không áp dụng trong Docker" | Đúng thiết kế (ADR-0044): chạy `./scripts/wsl_check.sh` trên máy; trong Docker dùng *Kiểm tra môi trường* (doctor) |
| Lần đầu nghe thử giọng / phụ đề / tách beat lâu | Đang tải gói + model vào `duti-models` (một lần); xem log tác vụ trên app |
| Đã từng chạy `make compose-secrets` (`.compose/`) | Không còn dùng: bí mật nay ở volume `duti-secrets`; có thể xoá `.compose/` |

---

## 1. Khởi động, kiểm tra sức khoẻ và dừng

### 1.1. Profile `local` (1 máy macOS / WSL2)

```bash
make doctor          # kiểm nền tảng, ffmpeg, ffprobe, CUDA, đường dẫn
./run.sh             # bật Temporal CLI + gateway :8080 (UI) + :8081 (public LINE/media) + 7 service RPC
./run.sh --check     # kiểm tra môi trường không bật server
```

- **UI local:** `http://127.0.0.1:8080/ui/`
- **Temporal UI:** `http://127.0.0.1:8233`
- **Public LINE webhook / `/media`:** chỉ public cổng `8081` qua VS Code → Ports (không bao giờ public `8080`), dán URL vào UI → Trạng thái.
- **Dừng:** `Ctrl+C` trong cửa sổ `./run.sh` (gateway gửi tin LINE lifecycle, dừng Temporal worker, tắt 7 tiến trình service con và dọn biến môi trường).

### 1.2. Profile `compose` (kiểm thử dạng hosting trên máy)

> Build Docker lần đầu mất vài phút → người dùng tự chạy ([AGENTS.md](../AGENTS.md) quy tắc 3).

```bash
docker compose up -d --build           # = make compose-up: init + temporal, postgres, s3 + 7 service RPC + gateway (§0)
uv run python tools/compose_golden.py  # kiểm tra sức khoẻ Temporal, 7 service /healthz, cổng 8080/8081, /ui/ 200
make compose-down                      # dừng toàn bộ stack (giữ volume dữ liệu)
```

- **Worker GPU / Ollama:** không chạy trong Docker. Chạy native trên máy và nối vào Temporal của compose ở `127.0.0.1:7233` (xem [DEPLOY-AWS.md](DEPLOY-AWS.md)).

---

## 2. Quan sát & xử lý sự cố

### 2.1. Trace & Log theo job ([ADR-0031](adr/0031-observability.md))

```bash
uv run python -m services.orchestrator.trace <job>            # cây span từ gateway → Temporal → RPC → tool con
uv run python -m services.orchestrator.trace <job> --summary  # tổng thời gian, token, chi phí theo stage
uv run python -m services.orchestrator.trace <job> --json     # output máy đọc
```

- File trace: `projects/_traces/<YYYY-MM-DD>.jsonl` (xoay theo ngày, giữ `DUTI_TRACE_KEEP_DAYS=14` ngày).
- File log JSON: `projects/_logs/<YYYY-MM-DD>.jsonl` (gồm `trace_id`, `span_id`, `service`, `job`, `msg`).

### 2.2. Bảng xử lý sự cố thường gặp

| Triệu chứng | Nguyên nhân khả dĩ | Cách xử lý |
|---|---|---|
| Gateway dừng khi khởi động với thông báo thiếu Temporal | Chưa cài Temporal CLI hoặc server chưa lên ([ADR-0030](adr/0030-remove-threads-mode.md)) | Chạy `./scripts/temporal.sh install` (hoặc `./run.sh`, bước 5c tự tải) · kiểm `./scripts/temporal.sh status` |
| `Service <name> không trả lời` (`ServiceUnavailable`) | Tiến trình service con chết > 3 lần / 5 phút | Xem log của gateway; kiểm `config/services.yaml`. Rollback tạm 1 service về in-process bằng đặt `DUTI_SERVICES_REMOTE` trong `.env` (vd bỏ service lỗi ra) rồi khởi động lại |
| Job báo `GPU đang bận` dù không có job nào chạy | Tiến trình con hoặc tác vụ trước bị treo giữ `gpu-lock` | Mở UI → **Trạng thái** → kiểm tra tiến trình mồ côi → bấm **Dừng** (`POST /api/orphans/{pid}/stop`) hoặc khởi động lại gateway (`on_death` tự nhả GPU của service chết) |
| Job `paused_quota` hoặc `failed (tool_error)` | Hết quota Claude / model, hoặc lỗi công cụ con | Chạy `./scripts/job.sh next <job>` xem nguyên nhân + 5 dòng log cuối + gợi ý sửa (`fixes`); khi hết quota chờ timer bền tự chạy tiếp hoặc gửi `resume` |
| `make compose-up` / `compose-app-up` báo cổng `:0` trên WSL2 | Windows giữ dải cổng khi bật `networkingMode=mirrored` | Đặt `DUTI_POSTGRES_PORT`, `DUTI_S3_PORT`, `DUTI_TEMPORAL_PORT`, `DUTI_UI_PORT`, `DUTI_PUBLIC_PORT` sang cổng khác trong `.env` rồi chạy lại |

---

## 3. Backup & Restore (`projects/` + DB)

### 3.1. Các kho cần sao lưu

| Kho | Vị trí (`local`) | Ghi chú |
|---|---|---|
| Orchestrator DB | `projects/studio.db` (`jobs`, `events`, `tasks`) | **Không** `cp` trực tiếp khi gateway đang chạy; dùng `sqlite3.Connection.backup()` qua `tools/backup.py` |
| Artifact & job | `projects/<job-id>/` (`brief`, `script`, `assets/`, `final.mp4`, `publish.json`, `versions/`) | Nguồn sự thật của pipeline |
| Series / Beat / Publish | `projects/_series/`, `projects/_beat/`, `projects/_publish/`, `projects/public_url.json` | Kho riêng của `creative`, `beat`, `publish`, `edge` ([ADR-0021](adr/0021-artifact-store-repositories.md)) |
| Thư viện & cấu hình | `library/` (`channels/`, `music/`, `sfx/`, `characters/`, `learnings.md`), `config/` | Không chứa secret |
| Bí mật | `.env`, `.compose/` | **Không** đưa vào archive chung; sao lưu riêng được mã hoá |

### 3.2. Lệnh Backup / Verify / Restore (`tools/backup.py`)

```bash
uv run python tools/backup.py create --dry-run                 # xem danh sách file sẽ sao lưu
uv run python tools/backup.py create                           # tạo backups/duti-backup-<timestamp>.tar.gz (hot-backup studio.db + SHA-256 manifest)
uv run python tools/backup.py verify backups/duti-backup-*.tar.gz
uv run python tools/backup.py restore backups/duti-backup-<ts>.tar.gz --target /path/to/repo --dry-run
```

> Khôi phục thật: dừng gateway (`Ctrl+C`) trước khi chạy `restore --force` để tránh ghi đè lên DB đang mở.

### 3.3. Backup stack `compose`

- Postgres: `docker compose exec -T postgres pg_dump -U duti duti > backup.sql`
- Volume dữ liệu app (`duti-data`): dừng stack hoặc tạo container tạm mount `duti-data` để tar ra ngoài.

---

## 4. Quy trình nâng version Temporal Workflow ([AGENTS.md](../AGENTS.md) quy tắc 5)

Code workflow trong [services/orchestrator/workflows.py](../services/orchestrator/workflows.py) phải **deterministic** vì Temporal tái phát (replay) history của các workflow đang chạy khi worker khởi động lại hoặc xử lý signal/timer.

1. **Phân loại thay đổi:**
   - **Chỉ sửa trong activity** (`runner.py`, `temporal_worker.py` bên trong hàm activity, logic service): không đổi lịch sử command của workflow → không cần `patched()`.
   - **Đổi chuỗi command / signal / timer / retry của workflow** (`VideoProductionWorkflow`, `StudioTickWorkflow`, `OpsTaskWorkflow`): **bắt buộc** dùng `workflow.patched("<tên-patch>")` (ví dụ `PER_STEP = "g4-per-step"` hiện có).
2. **Giữ nhánh cũ cho history đang chạy:**
   - Khi `workflow.patched("<tên-patch>")` trả `True` → chạy logic mới; khi `False` (replay history cũ) → giữ nguyên logic cũ.
3. **Kiểm chứng replay trước khi merge:**
   - Thêm/cập nhật history mẫu trong `tests/orchestrator/histories/*.json`.
   - Chạy `uv run pytest tests/orchestrator/test_workflows.py` (kiểm `Replayer.replay_workflow()` cho mọi history cũ + mới).
4. **Triển khai & dọn patch cũ:**
   - Deploy worker mới (Temporal hỗ trợ rolling restart).
   - Chỉ sau khi **mọi** workflow chạy trước patch đã kết thúc (hoặc qua `continue_as_new`) trên Temporal UI `:8233`, mới chuyển `workflow.patched(...)` sang `workflow.deprecate_patch(...)`, và ở lần phát hành kế tiếp mới xoá hẳn nhánh cũ.

---

## 5. Di trú dữ liệu từ AI-film-studio (PLAN G7.1, [ADR-0042](adr/0042-migrate-source-data.md))

1. Dừng studio đang ghi `projects/studio.db`: `./run.sh` (Ctrl+C) hoặc `docker compose stop gateway`.
2. Xem trước (không ghi gì): `make migrate` (nguồn mặc định `../ai-workspace/projects/AI-film-studio`, khác thì `PORT_SOURCE=<đường dẫn>`). Đọc: job chép, job **đổi số** (đích đã có số đó), file thư viện khác nhau (giữ bản của đích), dung lượng cần.
3. Chép thật: `make migrate APPLY=1` (vài phút, ~10 GB). Dấu hiệu thành công: dòng `ĐÃ CHÉP`, có `projects/_migrate/map.json` (số cũ → mới) + `report-<thời điểm>.json` + bản sao `studio-<thời điểm>.db` của DB trước khi ghi.
4. Bật lại studio → trang Video thấy các job nguồn; job đổi số tra ở `map.json`.
5. Chạy lại `make migrate APPLY=1` an toàn: job đã chép bỏ qua, file giống bỏ qua. Hoàn tác: dừng studio, chép lại `studio-<thời điểm>.db` thành `projects/studio.db`, xoá các thư mục job có trong `map.json`.

Nguồn chỉ được đọc (không sửa, không xoá). Không chép `.env`, `_trash`, `public_url.json` và các thư mục tạm.
