# Duti Entertainment

> Nền tảng giải trí do nhiều AI agent vận hành, chạy **trên máy local** (macOS Apple Silicon hoặc Windows + WSL2) **hoặc deploy toàn app lên hosting** ([ADR-0011](docs/adr/0011-deploy-profiles-capabilities.md)) theo kiến trúc **Orchestrator + Saga microservice**. Gồm 3 mảng: **Studio video ngắn** (TikTok · Facebook Reels · YouTube Shorts, tiếng Việt), **Tách beat + Karaoke**, **game Duti Paint**. Người dùng giao việc và duyệt qua **LINE OA** hoặc **app Duti** (một app Expo / React Native chạy trên web, iOS và Android — [ADR-0010](docs/adr/0010-expo-app-web-mobile.md)).

**Trạng thái:** đang port 1:1 từ AI-film-studio — [PLAN.md](PLAN.md) · tiêu chí: [SPEC.md](SPEC.md) · quyết định: [docs/adr/](docs/adr/README.md) · bản đồ: [MAP.md](MAP.md)
**Đề bài gốc:** [docs/prompts/architecture-brief.md](docs/prompts/architecture-brief.md)

**Quy trình phát triển: SDLC ([mục 11](#11-sdlc-và-harness-với-claude--4-tầng)).** AI agent hiện thực theo tài liệu này; con người quyết định, duyệt và chịu trách nhiệm. Mọi thay đổi yêu cầu hay quyết định đều ghi lại theo Harness với Claude — 4 tầng.

## Mục lục

1. [Mục tiêu và phạm vi](#1-mục-tiêu-và-phạm-vi)
2. [Bối cảnh hệ thống](#2-bối-cảnh-hệ-thống)
3. [Kiến trúc Orchestrator + Saga](#3-kiến-trúc-orchestrator--saga)
4. [Danh mục service và hợp đồng](#4-danh-mục-service-và-hợp-đồng)
5. [Pipeline sản xuất video](#5-pipeline-sản-xuất-video)
6. [Giao việc qua LINE và app](#6-giao-việc-qua-line-và-app)
7. [Công cụ AI, ngân sách, năng lực](#7-công-cụ-ai-ngân-sách-năng-lực)
8. [Bảo mật và bí mật](#8-bảo-mật-và-bí-mật)
9. [Quan sát, vận hành, triển khai](#9-quan-sát-vận-hành-triển-khai)
10. [Rủi ro và quyết định](#10-rủi-ro-và-quyết-định)
11. [SDLC và Harness với Claude — 4 tầng](#11-sdlc-và-harness-với-claude--4-tầng)

---

## 1. Mục tiêu và phạm vi

**Mục tiêu:** nhắn một câu trên LINE ("video 60s về X cho Y") → hệ thống tự nghiên cứu, đề xuất, viết kịch bản, dựng cảnh, tạo asset, dựng, render, viết caption; dừng ở cổng duyệt; đăng bài khi người bấm xác nhận. Cùng nền tảng đó phục vụ tách beat/karaoke và game.

| Trong phạm vi | Làm sau |
|---|---|
| Profile `local`: mọi service trên 1 máy macOS / WSL2, `./run.sh` 1 lệnh — đủ mọi tính năng, kể cả AI local (Ollama) | — |
| Profile `hosted`: toàn app trên hosting; **AI local (local-ai-agent / Ollama) và thao tác máy bị tắt** ([ADR-0011](docs/adr/0011-deploy-profiles-capabilities.md)) | — |
| Ở `hosted`: Claude qua API khi chủ studio bật ([ADR-0013](docs/adr/0013-claude-on-hosting.md)); media chạy trên máy local gắn làm worker, render trên hosting, API trả tiền dự phòng có ngân sách ([ADR-0014](docs/adr/0014-media-on-hosting.md)); hạ tầng: Vercel (app web) + **AWS ECS Fargate / ECR / RDS / Secrets Manager** + Temporal Cloud + R2 ([ADR-0012](docs/adr/0012-hosting-platform.md), [ADR-0015](docs/adr/0015-docker-aws-ecs-ecr.md)) | — |
| Video dọc 9:16, 15–180s, tiếng Việt (giọng đọc + phụ đề), series nhiều tập | Đa ngôn ngữ |
| 1 chủ studio (LINE owner + token UI + thiết bị đã ghép) | Nhiều người dùng / khách hàng (multi-tenant) |
| App Duti trên web + iOS + Android (phát hành nội bộ: APK, TestFlight) | Đưa lên App Store / Google Play công khai |
| Đăng YouTube · Facebook Page · TikTok, hẹn giờ, series tự đăng | Đo metrics tự động |
| Tách beat, lời bài hát, karaoke, chấm điểm hát; game Duti Paint | — |

**Ràng buộc không đổi** (kế thừa từ AI-film-studio, xem [AGENTS.md](AGENTS.md)): clean-room OpenMontage (AGPL) · lệnh chạy lâu giao người dùng chạy · profile `local` chạy trên macOS + WSL2 · artifact validate theo schema · bí mật chỉ trong `.env` · người dùng tự commit/push.

## 2. Bối cảnh hệ thống

### 2.1. C4 mức 1 — hệ thống và bên ngoài

```text
 Chủ studio ──(LINE app)──▶ LINE Messaging API ──webhook HTTPS──▶ VS Code Ports (dev tunnel, chỉ cổng 8081)
 Chủ studio ──(app Duti: web trên máy / remote login · iOS · Android + device token)──▶ cổng 8080
 Expo push service ◀── notify (thông báo đẩy tới điện thoại)
                                                                                         │
                                         ┌─── Duti Entertainment (1 máy · hoặc hosting) ──▼──────────────┐
                                         │ edge · bff · orchestrator · creative · qa · media · publish   │
                                         │ notify · catalog · beat · Temporal dev server · app web · game│
                                         └───┬───────────────┬───────────────┬──────────────┬───────────┘
                                             ▼               ▼               ▼              ▼
                                  Claude CLI / local-ai-agent   YouTube · Meta Graph   Web (research,   Model local:
                                  (Ollama, model API)            · TikTok API           yt-dlp, link)    VieNeu-TTS, mflux,
                                                                                                         ACE-Step, Whisper, Demucs
```

### 2.2. C4 mức 2 — container

```text
             LINE                                   App Duti (Expo: web tĩnh · iOS · Android)
               │ :8081 public                                │ :8080 local + token
        ┌──────▼──────┐                               ┌──────▼──────┐
        │ edge        │ webhook (chữ ký, owner),      │ bff         │ /ui, /api/* (giữ path cũ),
        │             │ /media HMAC, /healthz,        │             │ guard, remote login, events
        │             │ OAuth redirect                └──────┬──────┘
        └──────┬──────┘                                      │
               │ start / signal / query workflow             │
               ▼                                             ▼
        ┌──────────────────────────────────────────────────────────────┐
        │ orchestrator — Temporal workflows (saga), đọc pipelines/*.yaml │
        │ kho riêng: jobs, events, tasks, outbox                        │
        └──┬────────┬────────┬────────┬────────┬────────┬────────┬─────┘
   activity│ queue  │        │        │        │        │        │
     creative     qa      media     publish   notify   catalog    beat
     (LLM)     (chấm)   (GPU,native) (3 nền tảng) (LINE) (kênh, nhân  (Demucs, lyrics,
                                                           vật, nhạc)   karaoke, GPU)
        └──────── ArtifactStore: projects/<job>/ · library/ (FS ở local, R2 ở hosted) ────────┘
```

## 3. Kiến trúc Orchestrator + Saga

### 3.1. Nguyên tắc

1. **Orchestrator giữ luồng, service giữ nghiệp vụ.** Chỉ `orchestrator` quyết định bước tiếp, trạng thái, retry, bù. Service khác không gọi nhau để điều phối; chúng chỉ thực thi activity và trả kết quả.
2. **Manifest là nguồn sự thật của pipeline.** Thứ tự stage, artifact vào/ra, cổng duyệt, rule, review đọc từ `pipelines/shorts-viral.yaml`; workflow không hard-code stage. Nội dung sáng tạo do director skill (`skills/`) + LLM.
3. **Engine:** Temporal ([ADR-0001](docs/adr/0001-orchestrator-temporal.md)). Workflow code deterministic; mọi IO nằm trong activity.
4. **Activity idempotent.** Chạy lại sau khi đứt không làm lại phần đã xong (hash giọng từng đoạn, ảnh đã có, upload session tải tiếp) — kế thừa SPEC P1 #5 của nguồn.
5. **Mỗi bước khai báo loại:** **C** có bước bù · **R** chỉ retry · **P** pivot (sau đó không quay lại, vd bài đã đăng công khai).

### 3.2. Ánh xạ cơ chế

| Nhu cầu nghiệp vụ | Cơ chế Temporal |
|---|---|
| Cổng duyệt, Duyệt / Sửa / Hủy, chọn góc, chọn nhạc, tạm dừng, chạy tiếp, góp ý | **Signal** (nguồn: LINE owner hoặc UI có token) |
| `status`, `quota`, tiến độ, `job next` | **Query** |
| Hết quota Claude → chờ giờ reset; giới hạn video/ngày → mai chạy; hẹn giờ đăng; hết 300s chưa chọn nhạc → AI | **Timer bền** |
| Tắt máy / WSL dừng (`machine_restart`) | **Replay** khi worker sống lại + heartbeat của activity dài |
| HTTP 429 (`rate_limit`) | **Retry policy** của activity (3 lần, backoff) |
| 1 việc GPU một lúc (runner, tác vụ UI, Lab, Ollama) | Workflow mutex **`gpu-lock`** (ID cố định); activity GPU xin lease trước khi chạy |
| Job đang có tác vụ UI → từ chối duyệt/sửa | Validator của signal (update) trong workflow job |
| Series dài nhiều tập | Child workflow mỗi tập + continue-as-new |

### 3.3. Vòng đời job (không đổi so với nguồn)

```text
queued ──▶ running ──▶ awaiting_human ──▶ running ──▶ … ──▶ succeeded
              ├──▶ paused_quota ──(timer tới giờ reset / signal resume)──▶ running
              ├──▶ paused (người dùng tạm dừng) ──(signal resume)──▶ running
              └──▶ failed (tool_error, không tự sửa) ──(signal fix / redo)──▶ running
```

| Mã lý do | Trạng thái | Xử lý trong saga |
|---|---|---|
| `claude_quota` | `paused_quota` | Timer tới giờ reset đọc được, không thì `limits.resume_time` sáng mai |
| `provider_credit` | `paused_quota` | Chờ signal `resume` |
| `rate_limit` | `running` | Retry policy 3 lần rồi mới báo |
| `daily_limit` | `queued` | Timer tới đầu ngày sau (`STUDIO_MAX_VIDEOS_PER_DAY`) |
| `budget_exceeded` | `awaiting_human` | Chờ signal: tăng ngân sách / cách rẻ hơn / huỷ |
| `qa_failed` | `awaiting_human` | Sau `max_revisions_per_stage` lần → chờ người |
| `machine_restart` | `running` | Replay, báo 1 tin |
| `tool_error` | `failed` | Báo lỗi + 5 dòng log cuối + đường dẫn log; đề xuất cách sửa (`fixes`) |
| `worker_offline` *(mới, ADR-0014)* | `paused` | `hosted`: bước cần máy local (giọng, tách beat…) mà không có worker online → báo 1 tin, tự chạy tiếp khi máy nối vào |
| `engine_unavailable` *(mới, ADR-0011)* | `awaiting_human` | Bước cần engine bị tắt ở profile này (vd Ollama ở `hosted`) và không còn engine dự phòng → hỏi: chọn engine khác / chạy ở máy local |

**Quy tắc duyệt:** stage trong `line.gates` chỉ qua khi có signal từ người → `human_approved=true`, `approved_by: human`. Stage gated khác tự qua khi QA đạt → `approved_by: auto`, `human_approved` **luôn** `false`.

### 3.4. Danh mục saga

| Saga | Bước | Bù / lỗi |
|---|---|---|
| **VideoProduction** | intake → research (+ kiểm link nguồn) → proposal (**chờ chọn góc**) → script (QA ≥ 85, retry) → scene_plan → chọn nhạc → assets (GPU, **chờ duyệt contact sheet**) → edit → compose (GPU, video QA, cổng) → package (QA caption) | Huỷ/sửa: invalidate các bước sau, bản cũ vào `versions/`, nhả GPU, dừng tiến trình con |
| **StepEdit** | xem tác động → lưu bước → invalidate sau → (đã phát hành) ghi bản nháp | Lỗi giữa chừng: khôi phục từ `versions/` |
| **MusicSwap** | chọn bài / AI → cắt → render lại → gửi xem | "Giữ nhạc cũ": khôi phục video trước |
| **SeriesPlan** | research chung → kế hoạch tập (+ story bible) → QA → chờ duyệt | Huỷ: xoá bản nháp |
| **SeriesRun** | child VideoProduction từng tập (tự duyệt), trong ngân sách token | Tập lỗi → dừng các tập sau |
| **Publish** | preflight → mỗi nền tảng: tải lên (R) → **đăng (P)** → ghi `publish.json` | Trước P: huỷ phiên tải; sau P: không gỡ, đánh dấu một phần thành công |
| **ScheduledPublish** | timer → Publish; TikTok lỡ > 1 giờ thì không đăng | Huỷ / đổi giờ = signal |
| **SeriesPublish** | lịch cách N giờ, playlist YouTube, link phần trước/tiếp | Tập lỗi → dừng chuỗi |
| **Beat** | install → fetch → split → lyrics → karaoke → score | Xoá file tạm của bước lỗi |
| **CharacterLoRA** | dataset → prepare → check → train (người dùng chạy) → export | Giữ checkpoint train |
| **OpsTask** | 25 loại tác vụ nền whitelist, argv dựng từ tham số đã kiểm | Huỷ cả nhóm tiến trình |

**Không bao giờ tự đăng:** Publish chỉ được start bởi người bấm xác nhận (UI/CLI), kể cả khi job tự duyệt.

## 4. Danh mục service và hợp đồng

| Service | Trách nhiệm | Task queue | Kho riêng |
|---|---|---|---|
| `edge` | Cổng public duy nhất: webhook LINE (chữ ký, owner, chống trùng), `/media` HMAC hết hạn, `/healthz`, redirect OAuth | — | địa chỉ public |
| `bff` | Bản web của app Expo ở `/ui/` (`ui/` cũ ở `/ui-legacy/` tới P-8) + `/api/*` giữ path cũ, `guard` (local + token + device token), remote login, ghép thiết bị, events | — | phiên, thiết bị |
| `orchestrator` | Mọi saga §3.4, trạng thái job/series/task, quota ngày, tự duyệt, cách sửa | `orchestrator` | jobs, events, tasks, outbox |
| `creative` | 6 bước sáng tạo (prompt = skill + rule + schema + feedback), engine claude / local / chat, model dự phòng, Lab | `creative` | usage |
| `qa` | QA script, hook score, link nguồn, caption, video sau render | `qa` | cache link |
| `media` | TTS, ảnh, stock, nhạc, cắt nhạc, align, sfx, edit, compose, overlay, đọc nhanh, nhân vật/LoRA, giọng game | `media-gpu`, `media-cpu` | — (artifact) |
| `publish` | YouTube / Facebook / TikTok, OAuth + PKCE, token, preflight, tải tiếp, hẹn giờ | `publish` | accounts, posts, pending |
| `notify` | LINE reply / push / Flex, Expo push tới app, phân tích lệnh, đếm push, tin vòng đời | `notify` | push count, push token |
| `catalog` | Kênh, nhân vật, thư viện nhạc / sfx, kho giọng, bài học, cấu hình creative/tts | `catalog` | profiles |
| `beat` | Demucs, yt-dlp, lời + LRC, video karaoke, chấm điểm hát, lịch sử | `beat-gpu` | takes, history |
| `apps/app` | App Duti: Expo (React Native, TypeScript, Expo Router) cho web + iOS + Android; mọi gọi `/api` qua 1 client sinh kiểu từ `libs/contracts` | — | (thiết bị) |
| `apps/game` | Duti Paint tĩnh (sandbox CSP), giọng đọc, deploy Vercel; app nhúng bằng iframe (web) / WebView (mobile) | — | — |

**Thư viện chung:** `libs/contracts` (16 schema artifact + schema lệnh/event có version, test contract hai phía) · `libs/platform` (khác biệt macOS/WSL2, `.env`, kết quả máy đọc `--json` / `STUDIO_RESULT`) · `libs/common`.

**Giao tiếp** ([ADR-0006](docs/adr/0006-communication.md)): lệnh = activity; đọc = REST nội bộ có token service; event cho UI/LINE = outbox. **Dữ liệu** ([ADR-0004](docs/adr/0004-database-per-service.md), [0005](docs/adr/0005-artifact-store-layout.md)): mỗi service 1 kho (SQLite ở `local`); artifact giữ layout `projects/<job>/`.

## 5. Pipeline sản xuất video

Không đổi so với nguồn; manifest `pipelines/shorts-viral.yaml`, director skill `skills/directors/<stage>.md`, rubric `skills/meta/reviewer.md`.

| # | Stage | Artifact | Cổng | Service thực thi |
|---|---|---|---|---|
| 0 | intake | `brief` | — | creative |
| 1 | research | `research_brief` (số liệu có nguồn, link mở được) | — | creative + qa |
| 2 | proposal | `proposal` (3 góc + chi phí) | ✅ người | creative |
| 3 | script | `script` (Hook → Curiosity → Value → Open Loop → CTA) | ✅ (tự qua khi QA đạt) | creative + qa |
| 4 | scene_plan | `scene_plan` + style bible | ✅ (tự qua khi QA đạt) | creative |
| 5 | assets | `asset_manifest` + contact sheet | ✅ người | media |
| 6 | edit | `edit_decisions` + phụ đề từng từ | — | media |
| 7 | compose | `final.mp4` + `render_report` | ✅ (tự qua khi QA đạt) | media + qa |
| 8 | package | `captions.md` × 3 nền tảng | — | creative + qa |
| — | publish (không phải stage) | `publish.json` | người bấm mỗi lần | publish |

## 6. Giao việc qua LINE và app

- **Lệnh LINE** giữ nguyên: `video …`, `series …`, `status`, `resume`, `tạm dừng`, `cancel` (hỏi lại), `duyệt`, `sửa #id <góp ý>`, `nhạc #id …`, `giữ nhạc cũ #id`, `cách sửa #id`, `quota`, `help`, nút Duyệt / Sửa / Hủy, gửi file nhạc. `edge` nhận → `notify` phân tích → `orchestrator` (signal / start). LINE và UI dùng **cùng một façade** `handle()`, không viết lại logic.
- **Tiết kiệm push:** 1 reply nhận việc (miễn phí) + 1 tin mỗi cổng + 1 tin kết thúc.
- **App Duti** (Expo, [ADR-0010](docs/adr/0010-expo-app-web-mobile.md)): web ở `http://127.0.0.1:8080/ui/` (và bản Vercel), iOS + Android sau khi ghép thiết bị bằng QR. Thông báo đẩy song song LINE, cùng quy tắc ít tin. Kết nối tài khoản đăng bài (OAuth) vẫn làm trên bản web ở máy studio. Cùng 13 mục menu (Bảng điều khiển, Tạo video, Series, Nhân vật, Kênh, Tách beat, Duti Paint, Video, Hàng đợi, Kho giọng, Thư viện nhạc, Trạng thái, Hướng dẫn đăng bài) + drawer job + trang hát. Quy tắc UI ở [AGENTS.md](AGENTS.md).
- **Chi tiết nghiệp vụ** (nguyên văn từ AI-film-studio): bảng lệnh, 8 bước cài LINE OA + bảng xử lý lỗi, ràng buộc kỹ thuật, mẫu tin nhắn, 8 mã lý do lỗi và cách xử lý — [docs/STUDIO-GUIDE.md §6](docs/STUDIO-GUIDE.md#6-giao-việc-qua-line-oa). Ví dụ từng lệnh: [docs/COMMANDS.md](docs/COMMANDS.md) · LINE + tunnel: [docs/P3-LINE.md](docs/P3-LINE.md).

## 7. Công cụ AI, ngân sách, năng lực

- **Giọng đọc:** VieNeu-TTS v3 Turbo (mặc định `Trúc Ly`, ~4.75 âm tiết/giây), ZeroTTS dự phòng. **Ảnh:** mflux + Z-Image-Turbo (Mac), ComfyUI (WSL2 GPU). **Nhạc:** ACE-Step 1.5 hoặc thư viện có sẵn. **Phụ đề:** faster-whisper. **Dựng:** FFmpeg + Pillow. **Beat:** Demucs. **LLM:** Claude CLI hoặc local-ai-agent (Ollama / model API). Chỉ dùng weights cho phép thương mại.
- **Ngân sách:** mặc định `$3`/job, `$10`/ngày; chạy local ≈ `$0`. Vượt trần → hỏi người (`budget_exceeded`).
- **Năng lực:** `max_concurrent_jobs: 1`, `STUDIO_MAX_VIDEOS_PER_DAY` trong `.env`; hết quota thì **dừng ở checkpoint, báo LINE, mai làm tiếp** — không tự chuyển sang API trả tiền.
- **Chi tiết** (nguyên văn từ AI-film-studio): A/B giọng đọc + danh sách giọng, bảng công cụ kèm giấy phép code / weights theo máy, model đã loại vì phi thương mại, bảng ngân sách theo mức, cấu hình năng lực — [docs/STUDIO-GUIDE.md §7](docs/STUDIO-GUIDE.md#7-công-cụ-và-ngân-sách). Nền tảng macOS / WSL2, OpenMontage, vai trò AI, lộ trình và rủi ro của nguồn cũng ở đó.

## 8. Bảo mật và bí mật

| Mối đe doạ | Biện pháp |
|---|---|
| Người ngoài gọi API qua tunnel (`local`) | Chỉ `edge` (8081) được public, 4 nhóm đường; `bff` (8080) chỉ local + token; remote login tắt mặc định, mật khẩu ≥ 12 ký tự, giới hạn nhập sai |
| Người ngoài gọi API (`hosted`, UI / API public) | Bắt buộc đăng nhập chủ studio: mật khẩu + TOTP, phiên ký khoá bền, giới hạn sai, CORS theo domain app; device token cho mobile; `edge` có domain + HTTPS cố định |
| Gọi nhầm tính năng chỉ có ở máy local khi `hosted` | Capability chặn 5 lớp: worker không đăng ký · chọn engine bỏ qua · API 409 `feature_disabled` · app ẩn · cảnh báo khởi động |
| Giả mạo webhook | Kiểm `X-Line-Signature`, whitelist `LINE_OWNER_USER_ID`, chống trùng event id |
| Lộ link video | URL `/media` ký HMAC, hết hạn `media_url_ttl_h` |
| Lộ token | Bí mật chỉ trong `.env` (local) / AWS Secrets Manager (hosted) qua 1 interface `get_secret`; `publish/tokens` là nơi duy nhất ghi; redact trong log, API, `publish.json` |
| Lệnh shell từ trình duyệt | Tác vụ nền chỉ từ whitelist `@kind`, argv dựng từ tham số đã kiểm, không `shell=True` |
| Image Docker lộ bí mật / chạy quyền cao | `.dockerignore` loại `.env*`, `.git`, `projects/`; chạy user 10001, root filesystem chỉ đọc; bí mật nạp từ Secrets Manager vào `secrets` của task ECS; ECR tag bất biến + quét lỗ hổng; CI đẩy ECR qua OIDC, không access key tĩnh ([ADR-0015](docs/adr/0015-docker-aws-ecs-ecr.md)) |
| Script bên thứ ba trong UI | Bundle Expo tự chứa, không CDN lúc chạy, lockfile + `npm audit` + kiểm license trong CI; game HTML chạy sandbox CSP |
| Mất / lộ điện thoại | Device token chỉ trong Keychain / Keystore (`expo-secure-store`), gateway giữ hash, thu hồi từng thiết bị; ghép bằng mã QR 1 lần, hết hạn 5 phút, chỉ khi bật `STUDIO_REMOTE_PASSWORD` |
| Giữa các service | Token service cho REST nội bộ; Temporal chỉ nghe `127.0.0.1` ở `local` |

## 9. Quan sát, vận hành, triển khai

- **Quan sát:** OpenTelemetry trace xuyên saga (trace id gắn job id), log JSON có cấu trúc, metric thời gian/token/chi phí từng stage; Temporal UI xem lịch sử workflow. `projects/<job>/usage.jsonl` vẫn ghi để parity.
- **Profile** (`DUTI_PROFILE`, [ADR-0011](docs/adr/0011-deploy-profiles-capabilities.md)): `local` (mặc định: `./run.sh` bật Temporal dev server + mọi service native, đủ capability) · `compose` (`docker compose`: Temporal dev + Postgres + S3 giả lập R2 + service app trong Docker chạy với `DUTI_PROFILE=hosted`, GPU native — [docs/DEPLOY-AWS.md](docs/DEPLOY-AWS.md)) · `hosted` (Vercel + **AWS ECS Fargate, image ở ECR (tag = git SHA), RDS PostgreSQL, Secrets Manager** + Temporal Cloud + R2 — [ADR-0012](docs/adr/0012-hosting-platform.md), [ADR-0015](docs/adr/0015-docker-aws-ecs-ecr.md); tắt `ai.local` + `ops.machine`; máy local gắn làm worker media bằng `./run.sh --worker --connect` — [ADR-0014](docs/adr/0014-media-on-hosting.md)). Capability khai báo 1 chỗ (`config/capabilities.yaml`), code không rẽ nhánh theo profile. Worker GPU **luôn native** (MLX không chạy trong Docker trên Mac). App: web build bằng `expo export`; iOS / Android phát hành nội bộ qua EAS (người dùng chạy build).
- **macOS + WSL2:** mọi khác biệt nền tảng ở `libs/platform`; `make check` xanh trên cả hai; CI matrix `macos-latest` + `ubuntu-latest`.
- **Vận hành:** runbook trong `docs/`, backup `projects/` + kho service, nâng version workflow theo hướng dẫn versioning của Temporal (patch / worker build id).

## 10. Rủi ro và quyết định

Quyết định kiến trúc: [docs/adr/](docs/adr/README.md) (ADR-0001 → 0017). Rủi ro của quá trình port: [PLAN.md §10](PLAN.md#10-rủi-ro).

| # | Rủi ro vận hành | Hướng xử lý |
|---|---|---|
| 1 | Temporal + model nặng trên M1 16 GB | Đo ở spike G4.1; phương án B trong ADR-0001 |
| 2 | Vô tình copy mã OpenMontage (AGPL) | Quy tắc clean-room trong AGENTS.md |
| 3 | Quota Claude / push LINE | Dừng ở checkpoint, tự chạy tiếp; giới hạn tin mỗi job |
| 4 | Tunnel làm lộ máy local | Chỉ `edge` public, chữ ký LINE, URL media ký |
| 5 | Nhãn AI, bản quyền nhạc khi đăng | Checklist trong `captions.md`, nguồn nhạc bắt buộc trước khi đăng |

## 11. SDLC và Harness với Claude — 4 tầng

### 11.1. Vai trò

| Vai trò | Ai | Trách nhiệm |
|---|---|---|
| **Chủ dự án** | Con người | Quyết định yêu cầu, duyệt ADR, duyệt kết quả, commit/push, phát hành, chịu trách nhiệm |
| **Boss** | Claude Code | Soạn spec, plan, ADR; chia task; tổng hợp |
| **Worker** | Claude Code / Codex / Grok | Code + test theo task |
| **Reviewer** | Claude Code (session riêng, skill `code-review`) | Chấm theo checklist + Định nghĩa Done |

### 11.2. Các pha

| Pha | Đầu ra | Ai làm | Cổng người duyệt |
|---|---|---|---|
| 1. Yêu cầu | Thay đổi [SPEC.md](SPEC.md): tiêu chí nghiệm thu đo được | Agent soạn | ✅ |
| 2. Thiết kế | ADR mới trong `docs/adr/`, cập nhật README / MAP | Agent soạn | ✅ |
| 3. Hiện thực | Code + test theo task trong [PLAN.md](PLAN.md) | Agent | — |
| 4. Review | `code-review` + `make check` + `make parity` | Agent reviewer | ✅ đọc diff |
| 5. Test | Unit · contract · golden · eval; bước chạy lâu do người chạy | Agent + người | — |
| 6. Phát hành | Commit, push, tag | **Người** | ✅ |
| 7. Vận hành | Runbook, trace, cost log; sự cố → quay lại pha 1 | Người + agent | — |

**Định nghĩa Done (mỗi PR):** test liên quan xanh · `make check` xanh · `make parity` không đỏ thêm · MAP / COMMANDS / inventory cập nhật · không bí mật trong diff / log · quyết định mới có ADR.

### 11.3. Bốn tầng (nơi ghi chép mọi thay đổi)

| Tầng | Ở repo này | Ghi chép gì | Pha SDLC |
|---|---|---|---|
| **1. Nền tảng** | [AGENTS.md](AGENTS.md), [CLAUDE.md](CLAUDE.md), [MAP.md](MAP.md), `context/` | Quy tắc, bản đồ (cập nhật khi đổi file / thư mục) | Hiểu bài toán |
| **2. Harness** | [SPEC.md](SPEC.md), [PLAN.md](PLAN.md), [docs/adr/](docs/adr/README.md), `.claude/` (settings, rules, skills, agents), MCP, `.env.example` | **Mọi thay đổi yêu cầu → SPEC (có ngày, người quyết); mọi quyết định → ADR** | Yêu cầu → thiết kế → code |
| **3. Chất lượng** | `tests/` (unit, contract, golden, eval), hooks quét secret, reviewer, `make check` + `make parity`, CI, Định nghĩa Done | Baseline test, kết quả review | Test → review → phát hành |
| **4. Vận hành** | Orchestrator, Temporal UI, trace, cost/usage log, runbook, `run.sh` | Sự cố, đo đạc, biên bản nghiệm thu (`docs/acceptance/`) | Vận hành |

**Tái sử dụng:** tầng 1–3 và skill dev loop là phần chung (đóng gói thành template sau); `pipelines/`, `skills/directors/`, `services/` là phần riêng. `AGENTS.md` là nguồn hướng dẫn duy nhất cho mọi agent.
