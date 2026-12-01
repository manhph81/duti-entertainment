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
Render, tải model (TTS, Whisper, Demucs…), train LoRA, cài môi trường nặng, deploy: **không tự chạy**. Viết lệnh từng bước (macOS và WSL2 nếu khác) + dấu hiệu thành công, rồi **dừng và chờ**. Chỉ kiểm tra output (ffprobe, frame, âm lượng, đường dẫn) **sau khi** người dùng báo xong. Lệnh nhanh (< 1 phút: test, validate, lint) agent tự chạy.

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
- **Không bao giờ tự đăng bài**: saga Publish chỉ start khi có người bấm xác nhận — nút Đăng, hoặc ô *Tự đăng* người tick trên app lúc tạo (`enabled_by: human`, LINE / agent không bật được); video lẻ còn cần người bấm *Duyệt & đăng* bản cuối, series theo lịch PB8 ([ADR-0036](docs/adr/0036-auto-publish-on-create.md)).

### 8. Bí mật
Key chỉ nằm trong `.env` (đã gitignore) ở profile `local`, secret manager ở `hosted` — luôn đọc qua `get_secret`. Không in key ra log, chat, README, commit, API, `publish.json`. `.env.example` chỉ chứa tên biến.

### 9. Git
Người dùng tự commit / push. Không amend, không force-push. Agent không commit trừ khi được yêu cầu rõ.

### 10. UI: app Expo `apps/app/` (web + iOS + Android), service `bff` — [ADR-0010](docs/adr/0010-expo-app-web-mobile.md)
- React Native + TypeScript + Expo Router, một codebase cho 3 nền tảng. Code riêng nền tảng chỉ trong `*.web.tsx` / `*.native.tsx`. Mọi gọi `/api` nằm trong `apps/app/src/api/`, kiểu dữ liệu sinh từ `libs/contracts`; route chỉ khai báo bằng cây `apps/app/app/` (Expo Router), giữ tên đường của `ui/` cũ.
- State ba lớp ([ADR-0034](docs/adr/0034-app-state-management.md)): `axios` chỉ trong `src/api/` (một client, 401 mở lại phiên một lần) · dữ liệu server chỉ qua TanStack Query (`src/queries/`, khoá ở `keys.ts`, poll bằng `refetchInterval` theo nhịp nguồn) · Zustand (`src/stores/`) chỉ cho state của app, không giữ token, không chép dữ liệu server. Màn hình không gọi `axios` / `fetch` / `setInterval` (ESLint chặn). Bảng lớn dần dùng `DataTable` + `Pagination` (server khi API có `page` / `limit`, không đổi API). Mỗi màn có skeleton theo khối. Web = SSG khung + skeleton (`output: "static"`), dữ liệu CSR; không SSR; code chạy lúc build không đụng `window` / storage / `/api`.
- Không tải script từ CDN lúc chạy: bundle tự chứa, phiên bản khoá trong lockfile, CI chạy `npm audit` + kiểm license. Device token / push token chỉ lưu bằng `expo-secure-store`, không log.
- Mỗi màn chuyển từ `ui/` cũ cập nhật `apps/app/COVERAGE.md` và có test (Jest + RN Testing Library; E2E web Playwright). `ui/` cũ (chép ở G2) chỉ được xoá khi đạt P-8 của SPEC.
- Build EAS, cài Xcode / Android SDK, phát hành TestFlight / APK = lệnh chạy lâu → người dùng chạy (quy tắc 3).
- Endpoint mới trong `bff` phải qua `guard` (chỉ local + token) và có test. Hành động trên job đi qua façade `handle()` dùng chung với LINE.
- Thao tác chạy lâu từ UI = saga OpsTask: loại mới khai báo whitelist, dựng `argv` từ tham số đã kiểm — không bao giờ nhận lệnh shell từ trình duyệt; đánh dấu GPU nếu cần.
- Không đưa nội dung `.env` ra API. Link từ dữ liệu model chỉ nhận `http(s)://`.
- Runner bỏ qua job đang có tác vụ UI; lệnh duyệt / sửa trên job đó bị từ chối tới khi tác vụ xong (giữ từ nguồn).
- **`ui/` cũ (tới P-8) giữ quy tắc của nguồn:** JS thuần + ES modules, không bước build; thư viện bên thứ ba chép vào `ui/vendor/` (ghi nguồn + sha384), không tải từ CDN; component = hàm thuần trả tagged template `html` (tự escape) trong `ui/js/components/`; sự kiện qua `data-action` + `on()` (view gỡ trong cleanup); mọi gọi `/api` trong `ui/js/api.js`; menu / tiêu đề / view mỗi route chỉ khai báo ở `ui/js/routes.js`. Test: `tests/bff/test_api.py`, `tests/bff/test_ui.py` (node + `tests/ui/unit.mjs`).

### 11. Profile và capability ([ADR-0011](docs/adr/0011-deploy-profiles-capabilities.md))
- Ba profile `local` / `hosted` / `compose` (`DUTI_PROFILE`; `compose` = `docker compose up` trên máy studio — [ADR-0039](docs/adr/0039-compose-full-studio.md)). **Không** viết `if profile == …` trong code nghiệp vụ: phần nào chỉ chạy được ở một profile phải khai báo capability trong `config/capabilities.yaml` và kiểm qua `libs/platform/capabilities`.
- AI local (local-ai-agent / Ollama, `:8888` / `:11434`) = capability `ai.local`; thao tác máy (`ps`, doctor, wsl_check, VS Code Ports…) = `ops.machine`. Cả hai bật ở `local` **và `compose`** (Docker trên máy studio = cùng bảng capability với `local`, AI local là local-ai-agent của máy — [ADR-0044](docs/adr/0044-compose-equals-local.md)), tắt ở `hosted`. `ai.claude_api` và `media.api` (trả tiền) **mặc định tắt**, chỉ chủ studio bật, luôn có trần ngân sách ([ADR-0013](docs/adr/0013-claude-on-hosting.md), [ADR-0014](docs/adr/0014-media-on-hosting.md)). Worker media trên máy local gắn vào `hosted` không bao giờ nhận bước sáng tạo bằng Ollama.
- Tính năng mới gắn máy / model local: thêm 1 dòng capability, chặn đủ 5 lớp (worker · chọn engine · API 409 `feature_disabled` · app ẩn qua `GET /api/capabilities` · cảnh báo khởi động) và thêm vào test ma trận.

### 12. Docker và AWS ([ADR-0015](docs/adr/0015-docker-aws-ecs-ecr.md))
- Một `Dockerfile` nhiều stage (`base` → `deps` → `test` → `runtime`) cho mọi service Python; lệnh chạy do ECS task / compose chỉ định, không viết `Dockerfile` riêng cho từng service khi chưa có ADR.
- Image: không bí mật, không `.env`, không `projects/`, không model (giữ `.dockerignore`); chạy user 10001 (stack compose trên máy: user của máy `DUTI_UID`, để ghi `projects/` + `library/` dùng chung với studio native — [ADR-0038](docs/adr/0038-compose-shares-projects.md)), root filesystem chỉ đọc, chỉ ghi `/tmp` và chỗ dữ liệu; base image ghim digest. Worker GPU / MLX / Ollama **không** vào image.
- `get_secret(NAME)` đọc biến `NAME`, rồi tới file `NAME_FILE` (compose secrets). Trên ECS bí mật chỉ đặt ở `secrets` (Secrets Manager) của task definition, không bao giờ ở `environment`.
- Image trên ECR tag = git SHA đầy đủ, bất biến; không dùng `latest`. Đẩy ECR / deploy ECS chỉ qua CI có người duyệt (OIDC) hoặc `scripts/ecr_push.sh` do người dùng chạy.

### 13. Port 1:1 (tới khi PLAN G7 xong)
- Mỗi PR port cập nhật dòng tương ứng trong `docs/port/BASELINE-INVENTORY.md` (cột *Đích*, *Parity*).
- Giữ tên + assert của test nguồn khi chuyển; bỏ / đổi test nào phải có ADR.
- Thay đổi ở nguồn sau baseline `aa7dd88` phải ghi vào bảng delta trong [docs/port/BASELINE.md](docs/port/BASELINE.md) và port kèm.
- Thư mục nguồn đã bị xoá (2026-12-08, [ADR-0052](docs/adr/0052-source-removed-cutover.md)): nguồn = bản chụp baseline `038b4f4` trong `docs/port/source-038b4f4.tar.gz` (đọc qua `tools/port/layout.open_source`), không đọc repo khác; bảng delta và golden đóng băng.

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
make port-fixtures / golden / golden-replay    # job mẫu 0001 + ảnh nhân vật từ baseline (máy mới) · golden G0.3 ghi từ nguồn / phát lại vào đích
make lint                                      # ranh giới service (import-linter, ADR-0018) — baseline chỉ được giảm
make app-setup · app-check · app-types · app-web   # app Expo apps/app (ADR-0010/0034): cài lần đầu (người dùng chạy) · typecheck + ESLint + Jest + audit (trong make check) · sinh kiểu TS từ contracts · xuất web → /ui/ khi DUTI_UI_APP=expo (ui/ cũ ở /ui-legacy/)
make app-e2e [ARGS=…]                              # E2E web Playwright (P-8): bản app-web trên gateway thật + dữ liệu tạm (tools/app_e2e_server.py) · không trong make check · cần make app-web mới + Chromium
make port-delta TO=<commit> [APPLY=1] [DELETE=1]  # delta của nguồn (ADR-0033): báo cáo · APPLY chép file tĩnh sạch · code / test chỉ liệt kê đích
make migrate [APPLY=1]   # dữ liệu nguồn → đích (G7.1, ADR-0042): mặc định dry-run · APPLY=1 chép (người dùng chạy) · job trùng số → số mới, projects/_migrate/map.json
# make port-layout: KHÔNG chạy nữa — từ G3, services/ libs/ đã khác baseline (lệnh tự từ chối)
```

Lệnh của studio (giữ từ nguồn, tên module theo ADR-0016; ví dụ đầy đủ: [docs/COMMANDS.md](docs/COMMANDS.md) — khi thêm / đổi lệnh, cập nhật file đó):

```bash
./run.sh                          # 1 lệnh bật studio: tự chuẩn bị môi trường → gateway UI :8080 + cổng public :8081 (--no-tunnel · --check)
# Public cho LINE: VS Code → Ports → 8081 → Public → dán địa chỉ ở UI → Trạng thái (KHÔNG public 8080) — docs/COMMANDS.md mục 7
# Web UI: http://127.0.0.1:8080/ui/ (chỉ local) — docs/COMMANDS.md mục 10 · code: ui/ + services/bff/api.py · kế hoạch: docs/UI-PLAN.md
./scripts/stage.sh run <job> [--model …] · approve <job> [--angle a2]   # stage sáng tạo bằng local-ai-agent (Ollama / model API), không qua LINE
make setup · make check · make doctor   # uv sync · test + schema + secret · nền tảng, ffmpeg, GPU, đường dẫn
./scripts/new_job.sh "<chủ đề>" ["đối tượng"] [giây]   # tạo job (không tham số → hỏi lần lượt)
./scripts/job.sh                  # tiến độ mọi job · ./scripts/job.sh 0002 → tiến độ + bước tiếp
./scripts/job.sh next <job>       # stage tiếp theo + skill + lệnh
./scripts/job.sh qa <job>         # chấm script (≥ 85, 0 lỗi chặn)
uv run python -m services.<service>.<tool> <job> --json   # kết quả 1 dòng JSON (libs/platform/result.py) · STUDIO_RESULT=<file> cho cả assets.sh / render.sh (tool nào ở service nào: ADR-0016)
uv run python -m services.media.sfx --list | --make   # tiếng động chuyển cảnh (config sfx.*, file riêng: library/sfx/)
uv run python -m services.catalog.channel init [--id main] · show [--job <job>] · list · default <id>   # hồ sơ kênh (library/channels/<id>/channel.json)
uv run python -m services.media.align <job> | --install | --status   # phụ đề khớp từng từ (Whisper; ./run.sh tự cài)
uv run python -m services.qa.hookscore --hook "…" | hooks.txt | --job <job>   # chấm hook 0–100 (script viết 5, giữ 1)
uv run python -m services.catalog.retention <job> retention.csv | --points "0:100,3:68,…"   # vòng học → library/learnings.md
uv run python -m services.qa.link_check <job>   # link nguồn của research_brief.json phải mở được (✘ chết = chặn)
./scripts/assets.sh <job> · ./scripts/render.sh <job> · ./scripts/wsl_check.sh
./scripts/temporal.sh install | start | stop | status | measure | spike   # Temporal dev server native (ADR-0001, G4.1: docs/spikes/G4.1-temporal.md) — install / spike = người dùng chạy
# Orchestrator = Temporal, không còn chế độ thread (ADR-0030, 2026-12-02): runner + agent lane là worker; thiếu Temporal → gateway dừng, chạy ./scripts/temporal.sh install
uv run python -m services.orchestrator.trace <job> [--summary] [--json]   # trace của 1 job qua mọi tiến trình (ADR-0031): projects/_traces/ · log JSON: projects/_logs/ · DUTI_TRACE=0 tắt
uv run --group agent python -m services.bff.mcp   # MCP `duti-studio` cho agent (ADR-0051, stdio, .mcp.json): đọc job / bước tiếp / trace / QA · DUTI_MCP_WRITE=1 thêm tạo job, góp ý, dừng, stage_run — docs/COMMANDS.md mục 15
./scripts/character_preview.sh library/characters/<tên> [seed]   # ảnh mẫu nhân vật
./scripts/character_lora.sh library/characters/<tên> dataset|prepare|check|train|export   # LoRA nhân vật (train chạy hàng giờ → người dùng chạy)
./scripts/music_suggest.sh <job>  # gợi ý đoạn nhạc nên cắt · ./scripts/music_cut.sh <job> --from 0:45
./scripts/game_voice.sh [--voice …] [--force] [--list]   # giọng đọc AI (VieNeu) cho game apps/game/duti_pain.html → apps/game/games/duti_pain/voice/
./scripts/beat.sh install · run <file|link youtube> [--video] [--crowd] [--denoise] · list · split <id> [--model demucs|demucs_ft|mdx|roformer] · use <id> <model> · score <id> <n> · lyrics <id>   # tách beat + karaoke (docs/BEAT-PLAN.md · KARAOKE-PLAN.md) · so sánh model: scripts/beat_trial.sh
./scripts/game_deploy.sh [--preview | --prod]   # game lên Vercel; deploy = người dùng chạy (npx vercel login trước)
./scripts/dub.sh source|lines|voices|align|render|all <job>   # lồng tiếng truyện (ADR-0059, job story-dub: truyện + video YouTube đã tách lời, karaoke) — docs/COMMANDS.md mục 16
./scripts/ui_deploy.sh --backend https://<tunnel 8080> [--preview | --prod]   # web UI cũ lên Vercel, /api → gateway trên máy (cần STUDIO_REMOTE_PASSWORD, 8080 Public, rồi STUDIO_UI_ORIGINS)
./scripts/app_deploy.sh --backend https://<tunnel 8080> [--preview | --prod]  # app Expo (make app-web trước) lên Vercel, thay ui_deploy.sh từ U5 (tools/app_vercel.py)
./scripts/publish.sh accounts [--channel <kênh>] · ./scripts/publish.sh <job> --dry-run   # đăng bài: kết nối (chung / của kênh) · xem trước (docs/PUBLISH-PLAN.md)
```

## Pipeline
Điều phối: `skills/meta/executive-producer.md` · rubric: `skills/meta/reviewer.md` · manifest: `pipelines/shorts-viral.yaml` · mỗi stage có 1 skill trong `skills/directors/`. Nghiệp vụ chi tiết (lệnh LINE, mã lỗi, công cụ, ngân sách): [docs/STUDIO-GUIDE.md](docs/STUDIO-GUIDE.md).
Khi studio đang chạy, đọc trạng thái job / studio ưu tiên qua MCP `duti-studio` (`job_next`, `job_get`, `job_trace`, `script_qa`) thay vì đọc thẳng `projects/`. MCP không có duyệt / đăng — đó vẫn là việc của người ([ADR-0051](docs/adr/0051-studio-mcp-server.md)); không gọi `/api` bằng tay để vượt qua.
