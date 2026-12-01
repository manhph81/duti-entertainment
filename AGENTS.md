# AGENTS.md — Duti Entertainment

Nguồn hướng dẫn **duy nhất** cho mọi agent (Claude Code, Codex, Grok). `CLAUDE.md` chỉ import file này.

- Kiến trúc: [README.md](README.md) · Bản đồ: [MAP.md](MAP.md) (cập nhật mỗi khi thêm / xoá / đổi tên thư mục hoặc file quan trọng)
- Yêu cầu & nghiệm thu: [SPEC.md](SPEC.md) · Kế hoạch: [PLAN.md](PLAN.md) · Quyết định: [docs/adr/](docs/adr/README.md)
- Đang port 1:1 từ AI-film-studio: bảng kiểm [docs/port/BASELINE-INVENTORY.md](docs/port/BASELINE-INVENTORY.md)

## Quy tắc bắt buộc

### 1. Con người quyết định (SDLC — README §11)
- Thay đổi yêu cầu → sửa `SPEC.md` (ghi ngày + người quyết) và **chờ duyệt**. Quyết định kiến trúc → ADR mới trong `docs/adr/` (đổi quyết định = ADR mới, không sửa ADR đã chấp nhận) và **chờ duyệt**.
- Agent không tự đổi phạm vi, không tự chọn thay phương án đã có ADR.

### 2. Clean-room với OpenMontage (AGPL-3.0)
Chỉ học kiến trúc từ README / tài liệu công khai của OpenMontage. **Không copy, không dịch lại, không mở file nguồn** (code, skill `.md`, schema, prompt) của họ. Code của AI-film-studio là của dự án, được chép.

### 3. Lệnh chạy lâu → giao cho người dùng chạy
Render, tải model (TTS, Whisper, Demucs…), train LoRA, cài môi trường nặng, deploy: **không tự chạy**. Viết lệnh từng bước (macOS và WSL2 nếu khác) + dấu hiệu thành công, rồi **dừng và chờ**. Lệnh nhanh (< 1 phút: test, validate, lint) agent tự chạy.

### 4. Chạy được trên macOS và Windows WSL2
1. Đường dẫn chỉ dùng `pathlib.Path`; không hard-code `/Users/...`, `/home/...`, `C:\`.
2. Mọi khác biệt nền tảng nằm trong `libs/platform` (không rải `sys.platform`).
3. Gọi lệnh ngoài bằng `subprocess.run([...])` dạng list, không `shell=True`; không dùng cờ khác nhau BSD/GNU (`sed -i`, `date -d`, `stat -c`…) trong script dự án.
4. Script shell: `#!/usr/bin/env bash`, `set -euo pipefail`, chỉ lệnh POSIX.
5. Xuống dòng LF (`.gitattributes`).
6. Cấu hình theo máy để trong `.env` / `config/studio.yaml`, không phân nhánh theo tên máy.
7. `make check` phải xanh trên cả hai nền tảng. Worker GPU chạy native (không Docker trên Mac).

### 5. Orchestrator + Saga
- Chỉ `services/orchestrator` điều phối (bước tiếp, trạng thái, retry, bù). Service khác không gọi nhau để điều phối.
- Workflow code **deterministic**: không IO, không giờ hệ thống, không random — dùng API của Temporal; mọi IO nằm trong activity.
- Activity phải **idempotent** và khai báo loại bước: **C** (có bù) · **R** (chỉ retry) · **P** (pivot). Activity dài gửi heartbeat.
- Thứ tự stage, cổng, rule đọc từ `pipelines/*.yaml`; không hard-code stage trong workflow.
- Việc dùng GPU phải giữ lease của mutex `gpu-lock` (runner, tác vụ UI, Lab, Ollama — 1 việc nặng một lúc).
- Đổi code workflow đang có lịch sử chạy → theo versioning của Temporal (patch), có test replay.

### 6. Ranh giới service và hợp đồng
- Service chỉ import `libs/*` và chính nó (kiểm bằng import-linter). Không đọc kho dữ liệu của service khác.
- Mọi lệnh / event giữa service có schema trong `libs/contracts`, có version, có test contract hai phía.
- Endpoint `/api/*` giữ đúng path, method, hình JSON của nguồn (parity P-2) trừ khi có ADR.

### 7. Artifact và checkpoint
- Mỗi stage ghi artifact vào `projects/<job-id>/` (qua `ArtifactStore`) và **validate theo `schemas/<tên>.schema.json`** trước khi qua stage sau.
- Trạng thái stage chỉ ghi qua module checkpoint của orchestrator. Một bước đổi (sửa tay / làm lại / khôi phục) thì các bước sau về "chưa làm" (invalidate), bản cũ giữ ở `versions/`; job đã phát hành thì đổi trong *bản nháp*.
- Stage có cổng duyệt không được `completed` khi chưa được duyệt: người duyệt → `human_approved=true` (`approved_by: human`); stage ngoài `line.gates` mà QA tự động đạt → `approved_by: auto`, `human_approved` vẫn `false`. **Không bao giờ ghi `human_approved=true` cho lần tự duyệt.**
- **Không bao giờ tự đăng bài**: saga Publish chỉ start khi có người bấm xác nhận.

### 8. Bí mật
Key chỉ nằm trong `.env` (đã gitignore) ở profile `local`, secret manager ở `hosted` — luôn đọc qua `get_secret`. Không in key ra log, chat, README, commit, API, `publish.json`. `.env.example` chỉ chứa tên biến.

### 9. Git
Người dùng tự commit / push. Không amend, không force-push. Agent không commit trừ khi được yêu cầu rõ.

### 10. UI: app Expo `apps/app/` (web + iOS + Android), service `bff` — [ADR-0010](docs/adr/0010-expo-app-web-mobile.md)
- React Native + TypeScript + Expo Router, một codebase cho 3 nền tảng. Code riêng nền tảng chỉ trong `*.web.tsx` / `*.native.tsx`. Mọi gọi `/api` nằm trong `apps/app/src/api/`, kiểu dữ liệu sinh từ `libs/contracts`; route chỉ khai báo bằng cây `apps/app/app/` (Expo Router), giữ tên đường của `ui/` cũ.
- Không tải script từ CDN lúc chạy: bundle tự chứa, phiên bản khoá trong lockfile, CI chạy `npm audit` + kiểm license. Device token / push token chỉ lưu bằng `expo-secure-store`, không log.
- Mỗi màn chuyển từ `ui/` cũ cập nhật `apps/app/COVERAGE.md` và có test (Jest + RN Testing Library; E2E web Playwright). `ui/` cũ (chép ở G2) chỉ được xoá khi đạt P-8 của SPEC.
- Build EAS, cài Xcode / Android SDK, phát hành TestFlight / APK = lệnh chạy lâu → người dùng chạy (quy tắc 3).
- Endpoint mới trong `bff` phải qua `guard` (chỉ local + token) và có test. Hành động trên job đi qua façade `handle()` dùng chung với LINE.
- Thao tác chạy lâu từ UI = saga OpsTask: loại mới khai báo whitelist, dựng `argv` từ tham số đã kiểm — không bao giờ nhận lệnh shell từ trình duyệt; đánh dấu GPU nếu cần.
- Không đưa nội dung `.env` ra API. Link từ dữ liệu model chỉ nhận `http(s)://`.

### 11. Profile và capability ([ADR-0011](docs/adr/0011-deploy-profiles-capabilities.md))
- Hai profile `local` / `hosted` (`DUTI_PROFILE`). **Không** viết `if profile == …` trong code nghiệp vụ: phần nào chỉ chạy được ở một profile phải khai báo capability trong `config/capabilities.yaml` và kiểm qua `libs/platform/capabilities`.
- AI local (local-ai-agent / Ollama, `:8888` / `:11434`) = capability `ai.local`: **chỉ bật ở `local`**. Thao tác máy (`ps`, doctor, wsl_check, VS Code Ports…) = `ops.machine`, cũng chỉ ở `local`. `ai.claude_api` và `media.api` (trả tiền) **mặc định tắt**, chỉ chủ studio bật, luôn có trần ngân sách ([ADR-0013](docs/adr/0013-claude-on-hosting.md), [ADR-0014](docs/adr/0014-media-on-hosting.md)). Worker media trên máy local gắn vào `hosted` không bao giờ nhận bước sáng tạo bằng Ollama.
- Tính năng mới gắn máy / model local: thêm 1 dòng capability, chặn đủ 5 lớp (worker · chọn engine · API 409 `feature_disabled` · app ẩn qua `GET /api/capabilities` · cảnh báo khởi động) và thêm vào test ma trận.

### 12. Docker và AWS ([ADR-0015](docs/adr/0015-docker-aws-ecs-ecr.md))
- Một `Dockerfile` nhiều stage (`base` → `deps` → `test` → `runtime`) cho mọi service Python; lệnh chạy do ECS task / compose chỉ định, không viết `Dockerfile` riêng cho từng service khi chưa có ADR.
- Image: không bí mật, không `.env`, không `projects/`, không model (giữ `.dockerignore`); chạy user 10001, root filesystem chỉ đọc, chỉ ghi `/tmp`; base image ghim digest. Worker GPU / MLX / Ollama **không** vào image.
- `get_secret(NAME)` đọc biến `NAME`, rồi tới file `NAME_FILE` (compose secrets). Trên ECS bí mật chỉ đặt ở `secrets` (Secrets Manager) của task definition, không bao giờ ở `environment`.
- Image trên ECR tag = git SHA đầy đủ, bất biến; không dùng `latest`. Đẩy ECR / deploy ECS chỉ qua CI có người duyệt (OIDC) hoặc `scripts/ecr_push.sh` do người dùng chạy.

### 13. Port 1:1 (tới khi PLAN G7 xong)
- Mỗi PR port cập nhật dòng tương ứng trong `docs/port/BASELINE-INVENTORY.md` (cột *Đích*, *Parity*).
- Giữ tên + assert của test nguồn khi chuyển; bỏ / đổi test nào phải có ADR.
- Thay đổi ở nguồn sau baseline `aa7dd88` phải ghi vào bảng delta trong [docs/port/BASELINE.md](docs/port/BASELINE.md) và port kèm.

## Ngôn ngữ
Tài liệu, tin nhắn LINE: tiếng Việt. Code, tên biến, commit message: tiếng Anh.

## Lệnh thường dùng

```bash
make check     # test harness + (sau G2) toàn bộ test service + validate schema
make parity    # tiến độ parity với AI-film-studio (PORT_SOURCE=<đường dẫn nguồn>)
make inventory # sinh lại docs/port/BASELINE-INVENTORY.md từ commit baseline (giữ ID + cột đã điền)
make docker-test / docker-build   # image Docker (chạy lâu lần đầu → người dùng chạy)
make compose-up / compose-down    # Temporal + Postgres + S3 trên máy (profile compose)
./scripts/ecr_push.sh --region ap-southeast-1   # đẩy image lên ECR (người dùng chạy) — docs/DEPLOY-AWS.md
```
Các lệnh của studio (`./run.sh`, `./scripts/*.sh`, `job next`…) có sau G2, ví dụ đầy đủ ở `docs/COMMANDS.md`.
