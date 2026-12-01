# PLAN — Port AI Film Studio → Duti Entertainment (1:1)

> **Trạng thái:** ✅ đã duyệt 2026-12-01 (Temporal — ADR-0001; ADR-0002…0009 theo đề xuất) · G0.1 ✅ (baseline `aa7dd88`) · G1 xong phần agent · G2 gần xong (2.1–2.3 ✅: 607 test xanh, **parity 367/367** `make parity STRICT=1`, P-2 golden khớp; 2.4 WSL2 ✅, còn macOS) · G0.3 ✅ (P-2 + 9 kịch bản P-4 phát lại trùng khớp) · người quyết định: chủ dự án · người thực hiện: AI agent
> Nguồn: `ai-workspace/projects/AI-film-studio` (baseline commit `aa7dd88`) · Đích: repo này
> Bảng kiểm kê parity sinh tự động: [docs/port/BASELINE-INVENTORY.md](docs/port/BASELINE-INVENTORY.md) (367 hạng mục)

## 0. Tóm tắt

- **Port 1:1 = giữ nguyên mọi hành vi người dùng thấy được** (lệnh LINE, web UI, API, CLI, artifact, quy tắc duyệt, đăng bài, tách beat/karaoke, game), **đổi kiến trúc bên trong** sang Orchestrator + Saga microservice theo README của Duti Entertainment.
- **Không viết lại từ đầu.** Bước 1 chép nguyên nguồn sang đây thành *modular monolith*, chạy xanh 607 test → có baseline 1:1 ngay trong repo mới. Sau đó mới tách dần từng service (strangler), mỗi bước phải giữ bộ kiểm parity xanh.
- **Orchestrator:** đề xuất **Temporal** (durable workflow), vì nó khớp sẵn với mô hình hiện tại: cổng duyệt = signal, tạm dừng hết quota = timer bền, resume sau khi tắt máy = replay, khoá GPU = workflow mutex `gpu-lock` cho mọi service dùng GPU. Đã chốt ở ADR-0001 (§9).
- **UI (quyết định 2026-12-01, ADR-0010):** web UI chuyển sang **một app Expo (React Native) cho web + iOS + Android** (`apps/app`). G2 vẫn chép `ui/` cũ làm baseline; app mới làm ở *Track UI* (U0–U5) song song G3–G6, `ui/` cũ chỉ xoá khi đạt P-8.
- **Triển khai (quyết định 2026-12-01, ADR-0011):** 2 profile — `local` (1 máy, parity 1:1) và `hosted` (toàn app trên hosting). AI local (local-ai-agent / Ollama) và thao tác máy **tắt ở `hosted`** qua bảng capability, chặn ở 5 lớp. Giai đoạn **G8**.
- **Ràng buộc giữ nguyên (profile `local`):** chạy local trên macOS + WSL2, `./run.sh` 1 lệnh, GPU/MLX chạy native (không trong Docker trên Mac), cổng public chỉ webhook + media, clean-room OpenMontage, lệnh chạy lâu giao người dùng chạy.

---

## 1. Kết quả study nguồn

### 1.1. Quy mô

| Phần | File | Dòng | Ghi chú |
|---|---|---|---|
| `studio/` (domain + tool) | 76 | 15 105 | 9 stage pipeline, publish 3 nền tảng, series, beat/karaoke, LoRA nhân vật |
| `gateway/` (FastAPI, runner, tác vụ) | 20 | 8 980 | `api.py` 3 088 dòng, `runner.py` 1 855 dòng |
| `ui/js` (JS thuần, không build) | 77 | 9 736 | 13 route menu + drawer job + trang hát + game |
| `tests/` | 44 | 11 983 | **607 passed** khi chạy `uv run pytest -q` hôm nay (≈2 phút) |
| `scripts/` · `schemas/` · `skills/` · `docs/` | 22 · 16 · 14 · 15 | 1 945 · 1 203 · 525 · 3 479 | |
| `projects/0001` (job mẫu, đã commit) | 383 | — | dùng làm dữ liệu golden |

Bề mặt chức năng (đếm tự động, chi tiết từng dòng trong BASELINE-INVENTORY): **106 endpoint HTTP · 25 loại tác vụ nền · 16 lệnh/postback LINE · 17 màn UI · 57 lệnh CLI/script · 16 JSON schema · 16 skill/manifest · 14 nhóm cấu hình · 31 biến môi trường · 25 tài liệu · 44 file test.**

### 1.2. Kiến trúc hiện tại (monolith 1 tiến trình)

```text
LINE ─▶ :8081 (public: webhook, /media ký HMAC, /healthz, redirect TikTok)
UI   ─▶ :8080 (local + token: /ui, /api/*, /remote/login)
                 │
        gateway/app.py — 3 thread nền trong cùng tiến trình:
          runner.tick()        stage sáng tạo (claude -p / local-ai-agent) + bước lâu (assets.sh, render.sh)
          runner.tick_agent()  "agent lane" (Agent chat)
          publish_loop 30s     hẹn giờ đăng (PB7) + series tự đăng (PB8)
        gateway/tasks.py — tác vụ nền từ UI (whitelist argv), khoá GPU chung studio/gpu.py
        gateway/store.py — SQLite: jobs, events
        projects/<job>/ — artifact JSON (validate theo schemas/), checkpoint_<stage>.json, versions/, assets, final.mp4
```

Những điểm **đặc thù phải giữ nguyên** khi port (nếu mất là lệch 1:1):

1. **Vòng đời job** `queued → running → awaiting_human → … → succeeded`, cùng `paused_quota`, `failed`, tạm dừng bởi người dùng; 8 mã lý do lỗi (`claude_quota`, `provider_credit`, `rate_limit`, `daily_limit`, `budget_exceeded`, `qa_failed`, `machine_restart`, `tool_error`) và cách xử lý từng mã (README nguồn §6.4).
2. **Cổng duyệt:** `line.gates` (mặc định proposal + assets); stage gated khác tự qua khi QA đạt → `approved_by: auto`, `human_approved` **luôn** `false` cho lần tự duyệt.
3. **Sửa một bước** → các bước sau về "chưa làm", bản cũ vào `versions/`; job đã phát hành thì sửa trong *bản nháp* (`invalidate`, `versions`, `releases`).
4. **Tiết kiệm quota push LINE:** 1 reply nhận việc + 1 tin mỗi cổng + 1 tin kết thúc.
5. **Khoá GPU chung** cho runner, tác vụ UI, Lab, Ollama — 1 việc nặng một lúc; phát hiện tiến trình mồ côi.
6. **Chọn engine** cho từng bước sáng tạo (lần chạy > job > config > máy): `claude` / `local` (Ollama, model API) / `chat` (agent lane), có model dự phòng.
7. **Đăng bài** không bao giờ tự đăng khi chưa có người bấm; tải lên tiếp khi đứt, không bài trùng; không lộ token ở log/API/`publish.json`.
8. **Bảo mật cổng:** 8081 chỉ 4 nhóm đường; 8080 không bao giờ public (trừ remote login có mật khẩu ≥ 12 ký tự); endpoint `/api` phải qua `guard`.
9. **Nền tảng:** macOS + WSL2, mọi khác biệt ở `studio/platform.py`, `make check` xanh cả hai.
10. **Kết quả máy đọc** `studio/result.py` (`--json`, `STUDIO_RESULT`) để runner/UI báo đúng bước và lý do.

### 1.3. Yêu cầu của đích (README Duti Entertainment)

| Yêu cầu | Diễn giải để thực hiện |
|---|---|
| Thiết kế kiến trúc chi tiết, chuẩn Enterprise | README đích viết lại thành tài liệu kiến trúc (outline ở §8.1); prompt gốc chuyển sang `docs/prompts/architecture-brief.md` |
| **Orchestrator architecture + saga pattern microservice** | 1 service orchestrator giữ luồng + trạng thái; các service khác chỉ nhận lệnh, trả kết quả, có bước bù (compensation) |
| **SDLC (mục 11)** | README đích có §11 SDLC: yêu cầu → thiết kế → hiện thực → review → test → phát hành → vận hành, có cổng người duyệt |
| AI agent hiện thực, con người quyết định/duyệt/chịu trách nhiệm | Mọi ADR, thay đổi SPEC, phát hành đều cần người duyệt; agent không tự commit/push (giữ quy tắc 6 của nguồn) |
| Ghi chép thay đổi theo **Harness với Claude — 4 tầng** | Dựng đủ 4 tầng như nguồn §8 (Nền tảng · Harness · Chất lượng · Vận hành) ngay từ Giai đoạn 1 |

### 1.4. Mâu thuẫn cần giải quyết

| Nguồn nói | Đích đòi | Cách hoà giải đề xuất |
|---|---|---|
| "Không viết orchestrator bằng code; logic nằm trong manifest + skill" | Orchestrator architecture | Orchestrator (code) chỉ lo **luồng, trạng thái, retry, bù, cổng duyệt**; **thứ tự stage + cổng + rule vẫn đọc từ `pipelines/shorts-viral.yaml`**; nội dung sáng tạo vẫn do director skill + LLM. Manifest vẫn là nguồn sự thật. |
| Chạy hoàn toàn local, 1 máy, không hosting | Microservice, Enterprise | Microservice là **ranh giới logic + tiến trình**, chạy được cả trên 1 máy lẫn hosting. Profile `local` (mặc định, = 1:1) chạy mọi service trên 1 máy bằng `./run.sh`; profile `hosted` deploy toàn app lên hosting (ADR-0011, giai đoạn G8, tiêu chí P-9), AI local (Ollama) chỉ bật ở `local`. |
| SQLite 1 file cho mọi thứ | Database-per-service | Mỗi service 1 kho riêng (SQLite ở `local`, Postgres ở `hosted`) qua lớp repository. |
| 1 tiến trình, thread nền | Service độc lập | Temporal worker cho từng service; `run.sh` khởi động cả cụm bằng 1 process manager. |

---

## 2. Định nghĩa "1:1" và cách đo

Port chỉ được tính là xong khi **cả 9 lớp** đều xanh (P-1…P-8 ở `local`, P-9 ở `hosted`):

| # | Lớp | Tiêu chí | Đo bằng |
|---|---|---|---|
| P-1 | Bề mặt chức năng | 367/367 hạng mục trong BASELINE-INVENTORY có đích và ✅ | `make parity STRICT=1` (đếm hạng mục có *Đích* + ✅ trong BASELINE-INVENTORY; inventory sinh từ commit `aa7dd88` bằng `make inventory`) |
| P-2 | Hợp đồng HTTP | Cùng path, method, mã lỗi, hình JSON cho 106 endpoint; UI chạy **không sửa** trên API mới | Snapshot response từ nguồn (TestClient + dữ liệu fixture) → replay vào BFF đích |
| P-3 | Artifact | Cùng 16 schema, cùng layout `projects/<job>/`; job tạo ở nguồn mở được ở đích và ngược lại | Validate schema + test import `projects/0001` |
| P-4 | Hành vi luồng | Cùng chuỗi chuyển trạng thái, checkpoint, tin LINE, event cho các kịch bản chuẩn (thành công, sửa, huỷ, hết quota, giới hạn ngày, QA trượt, tắt máy, đổi nhạc, series) | Golden run: LLM giả (ghi sẵn) + media giả (`smoke.py`) chạy song song nguồn ↔ đích, so artifact đã chuẩn hoá + dãy tin LINE giả |
| P-5 | Test | 607 test nguồn đều có bản tương ứng xanh ở đích (giữ tên test để truy vết) | Bảng ánh xạ test (§7.2) + CI |
| P-6 | Nền tảng & vận hành | `./run.sh`, `make check`, `make doctor`, `wsl_check.sh` chạy trên macOS + WSL2; cổng 8081 chỉ 4 nhóm đường | Chạy thật trên 2 máy (người dùng) |
| P-7 | Nghiệm thu người dùng | Tiêu chí SPEC P0/P1/P3/Đăng bài của nguồn đạt lại trên đích: 3 video giao qua LINE, ngắt giữa chừng resume được, đăng thử 3 nền tảng | Người dùng chạy, agent kiểm output |
| P-8 | UI mới (Expo) | `apps/app` đủ 17/17 màn trên web + iOS + Android, hành vi trong `COVERAGE.md` có test, ghép thiết bị + push chạy | Jest, Playwright, người dùng duyệt trên máy thật |
| P-9 | Hosted | Toàn app deploy lên hosting; capability tắt bị chặn đủ 5 lớp; không request nào tới Ollama | Test ma trận profile × capability, deploy thật |

---

## 3. Kiến trúc đích đề xuất

### 3.1. Sơ đồ

```text
                 LINE OA                    Trình duyệt (UI tĩnh, giữ nguyên ui/)
                    │ HTTPS (tunnel 8081)              │ :8080 (local + token)
             ┌──────▼──────┐                    ┌──────▼──────┐
             │  edge        │                    │  bff         │  /ui, /api/* (cùng path cũ), /remote/*
             │ webhook,     │                    │ guard, token │
             │ /media ký,   │                    └──────┬──────┘
             │ /healthz,    │   lệnh (start/signal/query workflow)
             │ TikTok redir │──────────┐               │
             └─────────────┘          ▼               ▼
                          ┌────────────────────────────────────┐
                          │ orchestrator  (Temporal workflows)  │  saga: production, step-edit, series,
                          │ đọc pipelines/*.yaml, giữ trạng thái │  publish, beat, character, ops-task
                          │ job, quota/ngày, cổng duyệt, bù      │  DB riêng: jobs, events, tasks
                          └──┬──────┬───────┬──────┬──────┬────┘
              activity queue │      │       │      │      │
        ┌────────────┐ ┌─────▼───┐ ┌▼─────┐ ┌▼─────┐ ┌▼────────┐ ┌──────────┐ ┌──────────┐
        │ creative   │ │ qa      │ │media │ │publish│ │ notify  │ │ catalog  │ │ beat     │
        │ LLM stage  │ │ script, │ │(GPU) │ │YT/FB/ │ │ LINE    │ │ kênh,    │ │ tách beat│
        │ claude/    │ │ hook,   │ │tts,  │ │TikTok,│ │ push/   │ │ nhân vật,│ │ lyrics,  │
        │ local/chat │ │ link,   │ │ảnh,  │ │oauth, │ │ reply,  │ │ nhạc,    │ │ karaoke  │
        │ lab        │ │ video_qa│ │nhạc, │ │hẹn giờ│ │ flex    │ │ giọng,   │ │ (GPU)    │
        └────────────┘ └─────────┘ │render│ └───────┘ └─────────┘ │ learnings│ └──────────┘
                                   └──────┘                         └──────────┘
        Kho artifact dùng chung qua ArtifactStore: projects/<job>/ (FS ở local, R2 ở hosted, MinIO ở compose)
        Hợp đồng: libs/contracts (16 schema artifact + schema lệnh/event) · libs/platform (platform, env, result)
```

### 3.2. Danh mục service

| Service | Trách nhiệm | Module nguồn chuyển vào | Chạy ở profile `local` |
|---|---|---|---|
| **orchestrator** | Saga điều phối mọi luồng; trạng thái job/series/task; quota ngày, tự duyệt, cách sửa, hàng đợi | `gateway/runner`, `store`, `tasks`, `agent_work`, `series_run`, `publish_tick`, `steps`; `studio/checkpoint`, `invalidate`, `versions`, `releases`, `auto_approve`, `fixes`, `orphans`, `gpu` (thành task queue), `tools/job` | Temporal worker + `temporal server start-dev` |
| **bff** | Phục vụ `ui/` + toàn bộ `/api/*` **giữ nguyên path**, `guard`, token, remote login, SSE/poll events | `gateway/api` (tách theo domain, gọi service thay vì import trực tiếp), `remote`, `serve` (phần 8080) | uvicorn :8080 |
| **edge** | Cổng public duy nhất: webhook LINE (kiểm chữ ký, whitelist owner, chống trùng event), `/media` HMAC, `/healthz`, redirect OAuth TikTok/Facebook | `gateway/app` (webhook, media), `media`, `public_url`, `serve` (phần 8081) | uvicorn :8081 |
| **creative** | 6 bước sáng tạo: dựng prompt từ skill + schema, gọi engine, tự ghi artifact; Lab thử model; series plan/story prompt | `gateway/local_agent`, `lab`, `stage_cli`, `series_plan`; `studio/engine`, `model_fit`, `usage`, `story`, `series` (phần prompt), `outline_file` | worker |
| **qa** | Chấm & chặn: QA script, hook, link nguồn, caption, video sau render | `studio/tools/qa_script`, `hookscore`, `video_qa`; `studio/link_check`, `captions` (QA), `script_timing` | worker (CPU) |
| **media** | Mọi việc nặng/GPU: TTS, ảnh, stock, nhạc, cắt nhạc, align, sfx, edit, compose, overlay, đọc nhanh, nhân vật/LoRA, giọng game | `studio/tools/tts`, `images`, `stock`, `music*`, `align*`, `sfx`, `manifest`, `edit`, `compose`, `voice_speed`, `character_*`, `game_voice`, `smoke`; `studio/overlays`, `character`, `asset_status`, `voice_hash`, `voice_choice`, `music_licence` | worker **native** (MLX/CUDA), queue `media-gpu` + `media-cpu`; việc GPU giữ lease mutex `gpu-lock` |
| **publish** | Đăng YouTube/Facebook/TikTok, OAuth + PKCE, token, preflight, tải tiếp, hẹn giờ, series tự đăng | `studio/publish/*`, `studio/series_publish`, `gateway/series_publish`, `studio/tools/publish` | worker + router OAuth (qua edge/bff) |
| **notify** | LINE reply/push/Flex, phân tích lệnh LINE, đếm push, tin vòng đời | `gateway/line_api`, `commands` | worker |
| **catalog** | Hồ sơ kênh, nhân vật, thư viện nhạc/sfx, kho giọng, bài học (learnings, retention), cấu hình creative/tts | `studio/channel`, `learnings`, `tools/retention`, `tools/music_suggest` (gợi ý), config API | API nội bộ |
| **beat** | Tách beat (Demucs), tải YouTube, lời + LRC, karaoke video, chấm điểm hát, lịch sử | `studio/tools/beat*`, `karaoke_pitch`; `studio/lyrics`, `karaoke_score` | worker native (venv riêng như nguồn) |
| **game** (app tĩnh) | Duti Paint + deploy Vercel | `ui/duti_pain.html`, `deploy/vercel-game`, `scripts/game_*` | tĩnh qua bff (sandbox CSP như cũ) |
| **libs** | `contracts` (schemas + lệnh/event), `platform` (platform, env, result, `__init__` MACHINE_KEYS), `common` | `schemas/`, `studio/platform`, `env`, `result`, `schemas.py` | thư viện |

Giữ nguyên ở gốc repo (không phải service): `pipelines/`, `skills/`, `config/studio.yaml`, `library/`, `context/`, `site/`, `ui/`, `scripts/` (giữ tên lệnh cũ, bên trong gọi service), `.claude/skills/produce-video`.

### 3.3. Danh mục saga

Phân loại bước: **C** = có bước bù · **P** = pivot (điểm không quay lại, vd đã đăng công khai) · **R** = chỉ retry.

| Saga | Bước (theo thứ tự) | Bù / xử lý lỗi | Thay cho nguồn |
|---|---|---|---|
| **VideoProduction** | intake(C) → research(C, link_check) → proposal(C, **chờ signal pick**) → script(C, QA, retry ≤ N) → scene_plan(C) → chọn nhạc (signal / timer 300s → AI) → assets(C, GPU, **chờ duyệt contact sheet**) → edit(C) → compose(C, GPU, video_qa, cổng) → package(C, QA caption) | Huỷ/sửa: `invalidate` các bước sau + chuyển bản cũ vào `versions/`, nhả GPU, dừng tiến trình con; hết quota → timer tới giờ reset (không huỷ); vượt ngân sách → chờ signal; QA trượt 3 lần → chờ người | `runner.run/_do_stage/_creative/_assets/_compose/_finish` |
| **StepEdit** | dry-run tác động → lưu bước mới → invalidate các bước sau → (nếu đã phát hành) ghi vào bản nháp | Lỗi giữa chừng: khôi phục từ `versions/` | `gateway/steps`, `invalidate`, `releases` |
| **MusicSwap** (job đã xong) | chọn bài/AI → cắt → render lại → gửi xem | "giữ nhạc cũ": khôi phục video trước | `_switch_music`, `_keep_old_music`, `_reopen_for_music` |
| **SeriesPlan** | research chung → lập kế hoạch tập (+ story bible nếu truyện) → QA → chờ duyệt | Huỷ: xoá bản nháp kế hoạch | `gateway/series_plan` |
| **SeriesRun** | lần lượt tạo child **VideoProduction** từng tập (tự duyệt) theo ngân sách token | Tập lỗi → dừng các tập sau, báo; huỷ series → huỷ child đang chạy | `gateway/series_run`, `_series_tick` |
| **Publish** | preflight → (mỗi nền tảng song song) tải lên tiếp được (R) → **đăng (P)** → ghi `publish.json` | Trước P: huỷ phiên tải lên; sau P: không gỡ bài, chỉ đánh dấu một phần thành công + báo | `studio/publish/run`, tác vụ `publish` |
| **ScheduledPublish** | timer tới giờ → Publish; lỡ > 1 giờ → không đăng (TikTok) | Huỷ / đổi giờ = signal | `publish_tick`, `schedule`, tác vụ `publish_due` |
| **SeriesPublish** | lịch cách N giờ → Publish từng tập + playlist YouTube + link phần trước/tiếp | Tập lỗi → dừng chuỗi | `series_publish` |
| **Beat** | install → fetch (yt-dlp) → split (Demucs) → lyrics → karaoke → score | Lỗi: xoá file tạm của bước | tác vụ `beat_*` |
| **CharacterLoRA** | dataset → prepare → check → train (người dùng chạy) → export | Lỗi: giữ checkpoint train | tác vụ `char_*` |
| **OpsTask** | 25 loại tác vụ nền whitelist (argv dựng từ tham số đã kiểm) | Huỷ cả nhóm tiến trình | `gateway/tasks` |

Ánh xạ cơ chế: cổng duyệt / Duyệt·Sửa·Hủy / pick / nhạc = **signal**; `status`, `quota`, `job next` = **query**; tạm dừng hết quota, giới hạn ngày, hẹn giờ = **timer bền**; `machine_restart` = **replay tự động** (thay `recover_interrupted`); khoá GPU = **workflow mutex `gpu-lock`** (ID cố định): mọi activity GPU của `media`, `beat`, Lab, tác vụ UI và Ollama xin lease trước khi chạy. Không dùng "queue 1 slot" vì mỗi service có worker + queue riêng, giới hạn theo queue không chặn được 2 service cùng chạy GPU; job đang có tác vụ UI → lệnh duyệt/sửa bị từ chối (giữ quy tắc 7 nguồn).

### 3.4. Hợp đồng & dữ liệu

- `libs/contracts`: 16 schema artifact chép nguyên + schema mới cho lệnh/event giữa service (vd `JobStageCompleted`, `ApprovalRequested`, `PublishRecorded`); mỗi schema có version, test contract hai phía.
- Giao tiếp: **lệnh** qua Temporal activity (có retry/backoff — thay retry 429 thủ công); **truy vấn** REST nội bộ (bff → service); **event** cho UI/notify qua outbox của orchestrator.
- Dữ liệu: mỗi service một kho (`jobs/events/tasks` ở orchestrator; `accounts/posts/pending` ở publish; `takes/history` ở beat…). Artifact giữ layout `projects/<job>/` qua `ArtifactStore` để job cũ dùng được nguyên.
- Bí mật: giữ `.env` ở `local` (nơi duy nhất ghi `.env` vẫn là `publish/tokens`); profile `hosted` dùng AWS Secrets Manager (ADR-0015) qua cùng interface `get_secret()`.

---

## 4. Chiến lược: chép trước, tách sau (strangler)

```text
G0 đóng băng nguồn ─▶ G1 harness repo đích ─▶ G2 modular monolith (= nguồn, 607 test xanh) ─▶ G3 ranh giới + hợp đồng
   ─▶ G4 orchestrator + saga (Temporal) ─▶ G5 tách từng service ─▶ G6 enterprise hardening ─▶ G7 cutover + nghiệm thu
```

Lý do: chép nguyên trước cho **parity 100% ngay ngày đầu**; mọi bước sau là refactor dưới lưới test, mỗi PR nhỏ và đảo ngược được. Không có giai đoạn nào bộ parity được phép đỏ khi merge.

---

## 5. Kế hoạch theo giai đoạn

Ký hiệu *Ai*: **A** = agent làm · **N** = người dùng làm/duyệt.

### G0 — Đóng băng baseline nguồn

| # | Việc | Ai | Xong khi |
|---|---|---|---|
| 0.1 | ✅ Commit phần karaoke ở nguồn → baseline = commit `aa7dd88` (đã push, [docs/port/BASELINE.md](docs/port/BASELINE.md)) | N | Từ đây nguồn chỉ sửa lỗi, tính năng mới làm ở đích |
| 0.2 | ✅ Kiểm kê tự động → `docs/port/BASELINE-INVENTORY.md` (`make inventory`, chạy lại trên tag) | A | 367 dòng, đối chiếu MAP.md nguồn không sót module |
| 0.3 | Ghi golden: snapshot response 106 endpoint (fixture data), dãy tin LINE giả + checkpoint của 9 kịch bản P-4, output LLM giả cho từng stage — 2026-12-01 ✅ phần A: `make golden` / `make golden-replay` (`tools/parity/golden_api.py`): 145 lời gọi phủ 106/106 endpoint + 25 loại tác vụ + 16 lệnh LINE (tin trả lời), ghi từ nguồn trong sandbox, đích phát lại trùng khớp · ✅ phần B+C: `tools/parity/golden_flow_src.py` — 9 kịch bản P-4 (thành công, sửa, huỷ, hết quota, giới hạn ngày, QA trượt, tắt máy, đổi nhạc, series 3 tập) chạy hết luồng, LLM giả = artifact job 0001 theo stage, media giả; 61 bước, mỗi bước giữ trạng thái job, checkpoint, tin LINE, event, lệnh, nguyên văn prompt; đích phát lại trùng khớp → **G0.3 xong** | A | Thư mục `tests/golden/` + lệnh tái tạo |
| 0.4 | ✅ Duyệt kế hoạch này + các ADR ở §9 (2026-12-01) | N | Ghi quyết định vào `docs/adr/` |

### G1 — Harness 4 tầng cho repo đích

| # | Việc | Ai | Xong khi |
|---|---|---|---|
| 1.1 | ✅ Tầng 1: `AGENTS.md` (7 quy tắc nguồn + quy tắc microservice/saga/hợp đồng), `CLAUDE.md`, `MAP.md`, `context/` | A | Agent mới đọc là làm được |
| 1.2 | ✅ (chờ đọc duyệt) `README.md` = tài liệu kiến trúc 11 mục (outline §8.1), prompt gốc → `docs/prompts/architecture-brief.md` | A → N duyệt | Có §11 SDLC + §Harness |
| 1.3 | 🟡 Tầng 2 (còn `.claude/` settings + skills → chép cùng code ở G2): `SPEC.md` (tiêu chí P-1…P-7 + SPEC cũ của nguồn), `PLAN.md` (file này), `docs/adr/` (ADR-0001…0015), `.claude/` (settings, skills `produce-video`, rules) , `.env.example` | A | |
| 1.4 | ✅ Tầng 3: `Makefile` (`setup`, `check`, `parity`, `inventory`, `secrets`; `doctor`/`lint` thêm ở G2), quét secret `tools/secret_scan.py`, `.gitattributes` LF, CI matrix macOS + ubuntu | A | `make check` chạy được (repo rỗng) |

### G2 — Modular monolith = nguồn (parity ngày đầu)

| # | Việc | Ai | Xong khi |
|---|---|---|---|
| 2.1 | Chép code + ui + scripts + skills + schemas + pipelines + library + site + deploy + docs nguồn vào layout mới (`services/<tên>/…`, `libs/…`) theo bảng §3.2, **chưa đổi logic**, chỉ đổi import | A | Không còn import kiểu `from gateway.x` lạc chỗ |
| 2.2 | Chép 44 file test, sửa import; `tests/ui/*.mjs` chạy như cũ | A | **607 passed** (≥ baseline), `studio.schemas --check-all` ok |
| 2.3 | `./run.sh` vẫn 1 tiến trình như cũ, cổng 8080/8081 y hệt | A | `make parity` P-1, P-2, P-3 xanh |
| 2.4 | Chạy thử thật trên macOS + WSL2 — 2026-12-01 WSL2: `./run.sh --check` ✅ · `./run.sh --no-tunnel` ✅ (healthz, UI, guard 401) · `./run.sh` cổng public ✅ (8081 chỉ loopback, `/ui` + `/api` → 404, `/healthz` ok) · LINE ✅ (Verify + `status`: `POST /line/webhook` 200 từ LINE, có trả lời) → **WSL2 đạt** · còn: macOS | N | P-6 xanh ở mức monolith |

### G3 — Ranh giới & hợp đồng (vẫn 1 tiến trình)

| # | Việc | Ai | Xong khi |
|---|---|---|---|
| 3.1 | `import-linter`: service chỉ import `libs/*` và chính nó — 2026-12-01 ✅ khung: `make lint` trong `make check`, 172 import chéo của G2 khoá làm baseline chỉ được giảm; cách cắt: ADR-0018 (duyệt 2026-12-01) | A | 0 vi phạm |
| 3.2 | Cắt phụ thuộc chéo thành port/adapter in-process (vd runner gọi `MediaPort.render()` thay vì `subprocess` trực tiếp) — theo ADR-0018: ✅ a1 read model `libs/contracts/{checkpoints,pipeline,releases,versions,series}.py` (172 → 159) · ✅ a2 `libs/contracts/channels.py` (DIR / CONFIG chỉ còn ở đó, `channel.py` đọc động; 159 → 155) · ✅ b1 shared kernel `libs/common/{script_timing,line_messages}.py` + `libs/contracts/{commands,studio_config,notify}.py` (155 → 145) · ✅ b2 khung port `libs/common/ports.py` (bảng 1 chỗ) + `libs/contracts/ports/qa.py` (QaPort) + `services/qa/port.py` + `libs/contracts/captions.py` (145 → 128) · ✅ b3 port `catalog` + `libs/contracts/music_library.py` + kernel `libs/common/channel_rules.py` (128 → 117; ngoài bff không còn ai import catalog / notify, trừ `edge.app → notify.line_api` = chỗ ráp app) · ✅ c1 port `media` + kernel `libs/common/timecode.py` + `libs/contracts/{job_media,music_licence,beats,drafts}.py` (117 → 103) · ✅ c2 port `publish` (saga ScheduledPublish / SeriesPublish ở lại orchestrator theo PLAN §3.3) + `libs/contracts/publishing.py` (103 → 89) · ✅ d1 port `orchestrator` (mọi ghi trạng thái của media / creative / publish đi qua orchestrator — quy tắc 7; khoá GPU, `run_claude`) + `studio_config.config / platform_max`, `pipeline.CREATIVE / stage_artifact` (89 → 71) · ✅ ADR-0019 (duyệt A): `services/edge/app.py` = composition root, 9 cặp tách nhóm riêng có test → baseline phải về 0 còn **62** · ✅ d2 port `creative` (37 phương thức, sinh từ chữ ký thật: `tools/arch/gen_port.py`) + `edge` + kernel `media_urls` + `libs/contracts/{routes,engines}.py` + khoá series dùng chung (62 → 43) · ✅ e1 `bff` đi qua port (thêm 2 port: `beat`, `bff` cho `series_run`) + `libs/contracts/{runtime,tasks,characters}.py` (Protocol `JobStore` / `TaskQueue` cho kiểu, quy tắc của tác vụ UI), hằng / lớp lỗi bff hiển thị chuyển vào contracts, `PublishError` (43 → **0**). Sau đây: tách `api.py` thành router theo domain (3.3) | A | Test xanh, 0 vi phạm |
| 3.3 | Tách `gateway/api.py` 3 088 dòng thành router theo domain trong bff, mỗi router gọi port — ✅ 94 endpoint của `router()` chuyển nguyên văn vào `services/bff/routes/{system,jobs,characters,channels,music,beat,engines,voices,series,ui_tasks,publish}.py` (`register(r, Ctx)`); `api.py` còn guard, hàm đọc dùng chung, model, helper chung, router OAuth / UI tĩnh; không route nào che route khác (`tests/harness/test_bff_routes.py`) | A | P-2 xanh |
| 3.4 | Schema lệnh/event trong `libs/contracts` + test contract — ADR-0020 (duyệt A): ✅ a 12 event (`libs/contracts/messages/`, `events.py`; `Store.log` ghi song song cột `msg`, bff `job_timing` / `_failure` đọc message; `tests/contracts/`) · ✅ b 4 lệnh: `Command` (LINE / UI → `Runner.handle`), `RenderJob` (orchestrator → media `incoming.render_argv`), `ApproveStage` (bff → creative `stage_cli.approve_message`), `PublishPost` (UI → tác vụ `publish`). Sang G4 (chưa có lời gọi / event nào ở nguồn để khoá): lệnh `RunStage`, event `JobStageCompleted`, `PublishRecorded` | A | ✅ |
| 3.5 | `ArtifactStore` + repository DB theo service (SQLite) — ADR-0021 (duyệt A): ✅ a `libs/platform/artifacts.py` (FS, validate schema khi ghi, `local_path` có đếm), read model `libs/contracts` + versions / releases của orchestrator qua store, baseline `data_dir()` theo service chỉ giảm (190 → 182, `tests/harness/test_artifact_access.py`), nghiệm thu `tests/contracts/test_import_0001.py` · ✅ b 8 artifact có schema ghi qua store (`write_json(schema=…)` ở chỗ nguồn đã validate: brief, proposal, edit_decisions, asset_manifest, render_report; research_brief + fill script / scene_plan qua store, không thêm kiểm; 182 → 174) · ✅ c `services/{orchestrator,publish,beat,creative}/repo.py`: chỗ duy nhất của service mở kho của nó (`studio.db`: Store + TaskRepo; `_publish/*.json`, `publish.json` của job, `pending.json`, lịch đăng series; `beat.json`; `series.json`), chuyển nguyên văn, module cũ re-export, không đổi định dạng (174 → 168, `tests/harness/test_repositories.py`) | A | Import `projects/0001` xanh ✅ |

### G4 — Orchestrator + saga

| # | Việc | Ai | Xong khi |
|---|---|---|---|
| 4.1 | Spike Temporal trên macOS + WSL2: `temporal server start-dev` chạy native, tự tải binary trong `run.sh` | A → N chạy thử | Đo RAM/CPU nền; nếu không đạt → phương án B của ADR-001 — 🟡 công cụ xong (`scripts/temporal.sh`, CLI 1.10.1 ghim sha256, `tools/spike/temporal_spike.py`; ngưỡng đề xuất + lệnh: `docs/spikes/G4.1-temporal.md`), WSL2 ✅ đạt cả 5 ngưỡng SPEC (rảnh 182 MB · 1 job ≤ 0,85 s · sau tải 272 MB · 200/200), macOS M1 **hoãn** (chủ dự án 2026-12-01: hoàn thành WSL2 trước); ✅ `run.sh` tự tải binary (bước 5c, `STUDIO_SKIP_TEMPORAL=1` để bỏ qua) |
| 4.2 | `VideoProductionWorkflow` đọc manifest, signal/query/timer như §3.3; `Runner.handle()` thành façade gửi signal (LINE + UI dùng chung, như quy tắc 7 nguồn) | A | 88 test `test_gateway` + `test_steps`, `test_tasks` chạy trên Temporal test env (time-skipping) — ADR-0022 (duyệt A): 🟡 2a-1 xong: `services/orchestrator/{workflows,temporal_worker}.py` (`VideoProductionWorkflow` + 2 `StudioTickWorkflow`, activity `advance` = `Runner.run`, 2 queue × 1 activity, timer bền `resume_at`, signal từ `Runner.handle`), công tắc `DUTI_ORCHESTRATOR` (lúc đầu mặc định `threads`), `tests/orchestrator/test_workflows.py` (bảng quyết định, 1 job trên server dev thật, replay history) · ✅ 2a-2: golden P-4 ở chế độ `temporal` trùng khớp 9/9 (`test_the_nine_flows_replay_on_temporal`: cùng chuỗi tin LINE / event / lệnh / prompt + job cuối; từng bước cũng trùng 8/9, `series_run` chỉ lệch ranh giới bước vì nhịp agent lane) · ✅ chạy thật: 0002 (tự duyệt) + 0003 (cổng `proposal`, `assets`) đúng trên Temporal → **mặc định = Temporal** (chủ dự án 2026-12-01; `DUTI_ORCHESTRATOR=threads` để về thread) · ✅ 2b (ADR-0023): `Runner.run` = `begin` + `step` (cùng code cho thread), workflow sau `patched("g4-per-step")`: `begin` → `step_creative|assets|edit|compose|finish|other` (C/R/P), signal `command` mang `Command` v1, query thêm stage + lệnh cuối, retry khi crash; history 2a + 2b đều replay (`tests/orchestrator/histories/`). `gpu-lock` Temporal: G5 (ADR-0023) |
| 4.3 | Các saga còn lại (StepEdit, MusicSwap, Series*, Publish*, Beat, CharacterLoRA, OpsTask) | A | Test tương ứng xanh — ADR-0023: ✅ a đăng bài theo lịch = `StudioTickWorkflow` lane `publish` (queue riêng, 30 s) · ✅ b mỗi tác vụ UI (25 loại: Beat, LoRA, đăng bài…) = `OpsTaskWorkflow`, activity `run_task` (chờ GPU, chạy, thu kết quả — đúng code `TaskManager.tick`), API `TaskManager` giữ nguyên · Series chạy trong `StudioTickWorkflow` (`_series_tick`) · StepEdit / MusicSwap / SeriesPlan: lệnh đồng bộ trong `Runner.handle` / bff + signal `command` (không workflow riêng) |
| 4.4 | Kịch bản lỗi: kill -9 giữa assets/render → replay, không làm lại phần xong (SPEC P1 #5); hết quota giả → tự resume | A | P-4 xanh cả 9 kịch bản — ✅ `tests/orchestrator/test_crash.py` (server dev thật + tiến trình thật `crash_child.py`): `kill -9` giữa assets → tiến trình mới chạy lại đúng bước assets (attempt 2), các bước trước không chạy lại; hết quota → timer bền → tự chạy tiếp tới `done` |
| 4.5 | Gỡ 3 thread nền + `recover_interrupted` | A | Không còn vòng `tick()` — ADR-0023: ✅ a ở chế độ Temporal không còn thread nền nào (runner, agent, đăng bài, tác vụ), `recover_interrupted` = activity của `StudioStartWorkflow` chạy 1 lần lúc engine khởi động (giữ event / tin LINE `machine_restart` của P-4) · 🟡 b ([ADR-0030](docs/adr/0030-remove-threads-mode.md), duyệt A 2026-12-02, **trước khi đo M1**): gateway luôn chạy Temporal (bỏ 3 luồng nền + `tasks.start()`, nhánh `engine is None`, `DUTI_ORCHESTRATOR`; thiếu Temporal → dừng với hướng dẫn cài), `Runner.tick` / `tick_agent` chỉ còn là "một nhịp" cho test nguồn + golden P-4 khớp từng bước (`test_the_studio_never_ticks_by_itself`), test lifespan dùng `FakeEngine` (`tests/conftest.py`) — ✅ WSL2 2026-12-02: golden 5/5 (gồm 9 flow trên Temporal), `make check` 831 test xanh · macOS M1 (G4.1) vẫn chưa đo, không còn đường lùi (rủi ro đã chấp nhận) |

### G5 — Tách service (mỗi service = 1 PR + 1 dòng parity)

Thứ tự từ ít rủi ro đến nhiều: **catalog → notify + edge → qa → publish → creative → beat → media (GPU)**.
Mỗi service: tiến trình riêng, kho riêng, worker riêng, healthcheck, test contract hai phía, `run.sh` khởi động thêm nó, P-1…P-5 vẫn xanh. Media làm cuối vì liên quan GPU/MLX native và tiến trình mồ côi.

Cách làm chung: [ADR-0024](docs/adr/0024-service-processes.md) (duyệt A 2026-12-01).
- `python -m services.<svc>.serve` chạy trên 127.0.0.1, có `/healthz` + `/rpc/<phương thức>` và token.
- `libs/common/rpc.py` (`RemoteAdapter` cùng `Protocol`) được chọn theo `config/services.yaml` `remote`.
- Gateway (`services/edge/supervisor.py`) bật / giám sát / tắt service; `run.sh` không đổi.

| # | Service | Nghiệm thu | Trạng thái |
|---|---|---|---|
| 5.1 | catalog | contract hai phía (`tests/catalog/test_rpc_process.py`: cùng 12 lời gọi in-process = qua RPC, lệnh ghi `channel_set_default`) · bảo mật (token mọi route, chỉ 127.0.0.1) · supervisor (bật lại khi chết, tối đa 3 lần / 5 phút rồi `failed`, tắt gateway không còn tiến trình con, gateway bị `kill -9` thì service tự thoát) · golden P-2 + P-4 với catalog là tiến trình riêng (`test_*_with_catalog_as_its_own_process`, có log chứng minh lời gọi đi qua RPC) · `GET /api/services` + card **Dịch vụ RPC** trong UI → Trạng thái (state, pid, port, số lần restart; cập nhật mỗi 5 giây) | ✅ kiểm thử tập trung trên WSL2: API, route guard, UI unit (62 passed) + `make lint`; ✅ chủ dự án chạy `make check` thành công trên WSL2 2026-12-04 (Contracts: 2 kept, 0 broken; license: 0 issue); còn: người dùng chạy `./run.sh`, xác nhận 7 service hiện `Đang chạy`, thử luồng thật từng mảng (các mục 5.2–5.7) |
| 5.2 | notify + edge ([ADR-0025](docs/adr/0025-g5-notify-edge.md), duyệt A) | notify = tiến trình con (`NotifyPort`, token LINE chỉ đọc ở notify, gateway / runner gửi qua `PortLine`; notify không trả lời = như LINE mất mạng) · edge = chính gateway, RPC của edge trên socket nội bộ 127.0.0.1 cho tiến trình con · test: `tests/notify/test_notify_process.py` (contract hai phía, token chỉ ở notify, notify chết) · `tests/edge/test_edge_rpc.py` (9 lời gọi qua socket nội bộ = in-process, không trên cổng UI / public / LAN, tắt cùng gateway) · golden P-2 + P-4 với `catalog,notify` là tiến trình riêng (so khớp từng tin LINE) · `DUTI_DOTENV=0` trong test: tiến trình con không đọc `.env` thật | ✅ trên WSL2 2026-12-01: golden 4/4, `make check` 805 test xanh → mặc định `remote: [catalog, notify]`, `gateway: [edge]`; còn: chạy thật `./run.sh` (người dùng) |
| 5.3 | qa (ADR-0024, không cần ADR mới) | `services/qa/serve.py` · contract hai phía (`tests/qa/test_qa_process.py`: chấm script, hook, caption — qa hỏi catalog qua RPC lồng nhau —, link nguồn trả tuple, hai lệnh ghi file của job cho cùng file) · tham số `fetch` kiểu hàm không qua RPC (không nơi gọi nào truyền; báo `TypeError` rõ ràng) · golden P-2 + P-4 với `catalog,notify,qa` (bản vá `link_check` của golden áp cả trong tiến trình qa) | ✅ trên WSL2 2026-12-01: golden 4/4, `make check` 809 test xanh → mặc định `remote: [catalog, notify, qa]`; còn: chạy thật `./run.sh` (người dùng) |
| 5.4 | publish ([ADR-0026](docs/adr/0026-g5-publish.md), duyệt A) | `services/publish/serve.py` · 5 khối ghép trong route bff → `services/publish/interactive.py` (`disconnect`, `youtube_playlists`, `cancel_now`, `reschedule_now`, `refresh_all`), port bỏ `http_client` / `http_interactive` / `publisher` / `tokens_using` · codec `datetime` / `date` / `timedelta` · lỗi lớp `services.*` về lớp cha gần nhất (bff vẫn bắt `PublishError`, giữ `.status`) · token chỉ ở publish, `DUTI_DOTENV=0` chặn cả đọc / ghi `.env` của `tokens.py` · test `tests/publish/test_publish_process.py` (21 lời gọi hai phía, edge qua RPC, không request nào ra mạng) · golden P-2 + P-4 với `catalog,notify,qa,publish` | ✅ trên WSL2 2026-12-01: golden 4/4, `make check` 815 test xanh → mặc định `remote: [catalog, notify, qa, publish]`; còn: chạy thật `./run.sh` + thử kết nối / ngắt kết nối một nền tảng (người dùng) |
| 5.5 | creative ([ADR-0027](docs/adr/0027-g5-creative.md), duyệt A) | `services/creative/serve.py` · `engine.using` / `current` (contextvar model của stage) → `libs/contracts/engines.py`, port bỏ `engine_using` / `engine_current`, runner gọi libs · RPC mang ngữ cảnh lời gọi hai chiều (`rpc.CONTEXT`: model / model dự phòng / job / stage tới creative, `fallback_from` / `fallback_note` về runner; giá trị mặc định dùng chung không bao giờ bị ghi) · timeout RPC theo `timeout_s` / `budget_s` + 60 s · test `tests/creative/test_creative_process.py` (14 lời gọi hai phía, ngữ cảnh đi về giống in-process, không model nào bị gọi thật) · golden P-2 + P-4 với `catalog,notify,qa,publish,creative` | ✅ (sau ADR-0028) trên WSL2 2026-12-01: golden 4/4, `make check` 821 test xanh — gỡ khỏi `remote` mặc định cùng ngày: Lab của creative lấy GPU bằng khoá của chính tiến trình creative, không phải `gpu-lock` của gateway (hai việc GPU cùng lúc được) → bật lại sau ADR-0028; RPC chuyển cả stdout của lời gọi về người gọi (bff bắt thông báo của `stage_cli_approve_message`); còn: chạy thật `./run.sh` + một stage sáng tạo bằng local-ai-agent (người dùng) · ⚠ `test_series_skip_cancels_the_running_episode…` lỗi 1 lần trong `make check` lúc 22:54, không tái hiện được (chạy riêng, cả file, lần sau đều xanh) — theo dõi |
| 5.6 | beat (ADR-0024, không cần ADR mới) | `services/beat/serve.py` · 17 phương thức dữ liệu của tab Tách beat / trang hát (file tải lên qua RPC dạng `bytes`, thư mục bài dạng `Path`, `BeatError` từ libs vẫn được bff bắt) · việc nặng (tách beat, lời, chấm bài hát — venv model) vẫn là OpsTask `beat.sh` · test `tests/beat/test_beat_process.py` (service thật `python -m services.beat.serve`, `ffprobe` thật trên một WAV tự sinh) · golden P-2 + P-4 với `catalog,notify,qa,publish,creative,beat` | ✅ trên WSL2 2026-12-01: golden 4/4, `make check` 822 test xanh → mặc định `remote: [catalog, notify, qa, publish, creative, beat]`; còn: chạy thật `./run.sh` + tải một bài lên tab Tách beat (người dùng) |
| 5.7 | media + một `gpu-lock` ([ADR-0028](docs/adr/0028-g5-media-gpu-lock.md), duyệt A) | gateway phục vụ port orchestrator trên socket nội bộ (`gateway: [edge, orchestrator]`): **một `gpu-lock` cho mọi tiến trình** (sửa lỗi Lab của creative giữ khoá riêng, G5.5), mọi lần ghi trạng thái từ service khác do orchestrator làm · `X-Duti-Caller` + supervisor: tiến trình con chết → GPU nó giữ được trả · `ClaudeResult` sang `libs/contracts/engines.py` · `services/media/serve.py` (12 phương thức) · `assets.sh` / `render.sh` giữ như cũ · worker Temporal của media + `gpu-lock` trên Temporal → G8 · test `tests/orchestrator/test_gpu_process.py` (GPU xuyên tiến trình, `kill -9` trả GPU, port orchestrator qua RPC), `tests/media/test_media_process.py` · golden P-2 + P-4 với mọi service riêng + edge / orchestrator phục vụ ở tiến trình golden | ✅ trên WSL2 2026-12-02: golden 4/4, `make check` 827 test xanh, vòng lặp toàn bộ test 2/2 (hai test series chập chờn của `test_gateway.py` hết: luồng nền của lifespan lấn sang test sau — `tests/conftest.py` chờ chúng) → mặc định `remote: [catalog, notify, qa, publish, beat, media]` — creative gỡ lại 2026-12-02 (job 0005: runner truyền hai hàm callback cho `local_fit_script`) → **sửa theo ADR-0029** (`fit_start` / `fit_next` / `fit_take`, runner tự chạy vòng gọi model; `tests/harness/test_port_calls.py` chặn hàm truyền qua port), creative trở lại `remote` (✅ `make check` 2026-12-02); `Supervisor.host` báo lỗi nếu RPC nội bộ không trả lời (trước: chờ 30 s im lặng — golden chậm 10 phút); **chạy thật 2026-12-02 (chủ dự án): Lab gọi trong lúc job 0005 giữ GPU → "GPU đang bận (runner:0005)"** — một khoá cho tiến trình creative và gateway |

### Track UI — App Expo cho web + iOS + Android (ADR-0010, song song G3–G6)

Bắt đầu sau G2 (khi `/api` chạy trong repo này). `bff` giữ nguyên path `/api` qua G3–G5 nên app không phải sửa theo việc tách service.

| # | Việc | Ai | Xong khi |
|---|---|---|---|
| U0 | Khung `apps/app`: Expo Router + TypeScript, NativeWind + lucide, client `/api` sinh kiểu từ `libs/contracts`, đăng nhập web (cookie/token như cũ), `make check` chạy typecheck + lint + Jest, `bff` phục vụ bản `expo export -p web` ở `/ui/` và `ui/` cũ ở `/ui-legacy/` | A | Mở được khung app trên web; CI xanh |
| U1 | Màn lõi: Bảng điều khiển, Video, Hàng đợi, drawer job (PipelineSteps, ArtifactTabs, ApprovalPanel, StepPanel, ReleaseBar), Tạo video | A | Tạo + duyệt + xem 1 video trên web mới; COVERAGE cập nhật |
| U2 | Series, Nhân vật (gallery, dataset, LoRA), Kênh, Kho giọng, Thư viện nhạc, Trạng thái & cấu hình (engine, địa chỉ public, tài khoản), sửa bước (Script/ScenePlan editor, diff), hộp thoại Đăng bài + hẹn giờ | A | 13/17 màn |
| U3 | Tách beat + Karaoke (ghi âm: `expo-audio` native, MediaRecorder trên web), Hướng dẫn đăng bài (markdown), game Duti Paint (iframe web / WebView mobile) | A | 17/17 màn trên web |
| U4 | Mobile: ghép thiết bị (QR + device token, endpoint mới có guard + test), push qua `notify`, `expo-secure-store`, cấu hình EAS (internal distribution, TestFlight) | A → **N** build + cài | Giao + duyệt + xem 1 video hoàn toàn trên điện thoại (iOS + Android) |
| U5 | Nghiệm thu P-8 trên 3 nền tảng → xoá `ui/` cũ + `/ui-legacy/`, cập nhật `deploy/vercel-ui` sang bản Expo | **N** duyệt → A | Biên bản trong `docs/acceptance/` |

### G6 — Enterprise hardening

| # | Việc | Xong khi |
|---|---|---|
| 6.1 | Quan sát: OpenTelemetry trace xuyên saga (trace id = job id), log JSON có cấu trúc, metric stage/thời gian/token/chi phí (thay dần `usage.jsonl`, giữ file để parity) | 1 job xem được toàn bộ trace — [ADR-0031](docs/adr/0031-observability.md) (duyệt A 2026-12-02): `libs/platform/trace.py` (trace id = sha256 của job id, span: activity `begin` / `step_<kind>` · `stage <tên>` · `model call` (token, chi phí) · `rpc <svc>.<method>` hai phía qua `traceparent` · `run <công cụ>` / `tool <tên>` qua env `TRACEPARENT`; thuộc tính theo danh sách cho phép), file `projects/_traces/<ngày>.jsonl` (giữ 14 ngày), OTLP tuỳ chọn, log JSON `projects/_logs/`, lệnh `services.orchestrator.trace <job> [--summary] [--json]`; test `tests/libs/test_trace.py` (gồm tiến trình service thật), golden P-2 / P-4 với trace bật — ✅ WSL2 2026-12-02: golden 5/5 (trace bật), `make check` 844 test xanh; **nghiệm thu: trace job 0006 thật** — 1 cây qua gateway → creative → catalog, `model call` có token, `--summary` theo stage; chỉ ghi span của studio (FastAPI tự sinh span có `url.query` → no-op, Đính chính ADR-0031) |
| 6.2 | Bảo mật: threat model, token giữa service, edge allow-list (vẫn 4 nhóm đường), quét secret ở hook + CI, SBOM + kiểm license dependency (giữ nguyên tắc chỉ dùng weights được thương mại) | ✅ WSL2 2026-12-04: [docs/SECURITY.md](docs/SECURITY.md) (threat model), `get_secret` hỗ trợ `*_FILE` (`libs/platform/env.py`, `libs/common/rpc.py`), [tools/sbom.py](tools/sbom.py) (`make licenses` trong `make check` + `make sbom`), [.githooks/pre-commit](.githooks/pre-commit) (`make hooks`), [tests/edge/test_security.py](tests/edge/test_security.py) + [tests/libs/test_sbom.py](tests/libs/test_sbom.py) |
| 6.3 | Profile `compose` (ADR-0015): ✅ khung có sẵn từ G1 (`Dockerfile` nhiều stage, `compose.yaml` Temporal + Postgres + S3, CI `docker.yml`); thêm block service app vào `compose.yaml` theo từng service ở G2 → G5, worker GPU nối Temporal của compose | ✅ WSL2 2026-12-04: [compose.yaml](compose.yaml) đủ 7 service RPC + `gateway` (`profiles: ["app"]`, `read_only`, `duti-data:/var/lib/duti`, `service_token` secret `0644` trong `.compose/` `0700`), `Supervisor` nhận service ngoài, `Engine` đọc `TEMPORAL_ADDRESS`, [tools/compose_golden.py](tools/compose_golden.py), [tests/harness/test_compose.py](tests/harness/test_compose.py); 11/11 container Up, Temporal + 7 RPC `/healthz` + RPC roundtrip + cổng `:8081` allow-list xanh |
| 6.4 | Runbook vận hành, backup `projects/` + DB, quy trình nâng version workflow | ✅ WSL2 2026-12-04: [docs/RUNBOOK.md](docs/RUNBOOK.md) (vận hành `local`/`compose`, xử lý sự cố, nâng version workflow Temporal `patched()`/`Replayer`), [tools/backup.py](tools/backup.py) (hot backup SQLite `studio.db` + `projects/` + `library/` + `config/`, SHA-256 manifest, loại `.env`), [tests/harness/test_backup.py](tests/harness/test_backup.py) |

### G8 — Profile `hosted` (ADR-0011)

Q1–Q3 đã chốt: [ADR-0012](docs/adr/0012-hosting-platform.md) hosting · [ADR-0013](docs/adr/0013-claude-on-hosting.md) Claude API · [ADR-0014](docs/adr/0014-media-on-hosting.md) media. Phần capability (8.1–8.3) làm được ngay sau G3.

| # | Việc | Ai | Xong khi |
|---|---|---|---|
| 8.1 | `config/capabilities.yaml` + `libs/platform/capabilities.py`, `DUTI_PROFILE`; gắn capability cho từng dòng EP / TK / UI / CLI trong BASELINE-INVENTORY | A | 🟡 Triển khai xong: [config/capabilities.yaml](config/capabilities.yaml), [libs/platform/capabilities.py](libs/platform/capabilities.py), 205/205 dòng EP/TK/UI/CLI đã gắn `[cap: …]`; `tests/libs/test_capabilities.py` 7/7 xanh; ✅ `make check` trên WSL2 (chủ dự án, 2026-12-04; Contracts 2 kept / 0 broken, license 0 issue); còn `make parity` |
| 8.2 | Chặn 5 lớp: worker không đăng ký · `engine.resolve` bỏ engine tắt → `engine_unavailable` · API 409 `feature_disabled` · `GET /api/capabilities` + app ẩn nút · cảnh báo khởi động | A | 🟡 Backend/API đã triển khai; `tests/libs/test_capabilities.py` 7/7 xanh, gồm ma trận hosted. Phần app Expo vẫn thuộc Track UI; `make check` ✅ 2026-12-04; còn `make parity` và phần app Expo |
| 8.3 | Saga: mã lý do `engine_unavailable` → `awaiting_human` (chọn engine khác / chạy ở local); job chuyển từ local lên hosted có `engine_plan` = local | A | 🟡 Triển khai xong: `Runner._creative()` chuyển `waiting_user` + checkpoint `awaiting_human` (`engine_unavailable`) + báo LINE; test capability/saga 7/7 xanh. `make check` ✅ 2026-12-04; còn `make parity` |
| 8.4 | Đăng nhập hosted: mật khẩu + TOTP, phiên khoá bền, giới hạn sai, CORS theo domain app; threat model hosted | A → N duyệt | Test bảo mật xanh |
| 8.5 | Hạ tầng AWS (ADR-0012 + ADR-0015): spike ước tính chi phí (NAT, ALB, RDS, Fargate) + thử LINE tải video qua `/media` redirect (dự phòng stream) → ADR bổ sung; Terraform `deploy/aws/terraform/` (VPC, ALB `hook.` / `api.`, ECS Fargate mỗi service, ECR lifecycle, RDS PostgreSQL mỗi service 1 DB, Secrets Manager, IAM task role tối thiểu, CloudWatch) + R2 + DNS + Temporal Cloud + Vercel; job deploy ECS trong CI sau cổng duyệt; `staging` + `production` | A soạn → **N** chạy Terraform + deploy | `staging` chạy trên ECS |
| 8.6 | Claude API (ADR-0013): capability `ai.claude_api` mặc định tắt, bộ dựng prompt dùng chung với engine `local`, web search cho research, bảng bí danh model trong config, trần ngân sách ngày / tháng → `budget_exceeded` | A | Test ma trận + ngân sách xanh |
| 8.7 | Media (ADR-0014): `./run.sh --worker --connect`, heartbeat hiện diện + pill, đồng bộ artifact qua R2, `media-cpu` trên hosting, dự phòng từng bước (`media.api` có ngân sách, nhạc thư viện, phụ đề theo âm tiết), mã `worker_offline` | A → **N** chạy worker thật | Golden: worker đứt giữa chừng, 2 worker, không worker |
| 8.8 | Nghiệm thu P-9 trên hosting thật | **N** | Biên bản `docs/acceptance/` |

### G7 — Cutover & nghiệm thu

| # | Việc | Ai | Xong khi |
|---|---|---|---|
| 7.1 | Tool di trú: `projects/`, `library/`, `projects/gateway.db`, `_publish/`, `_series/`, `_beat/`, `public_url.json` → đích | A | Chạy lại được, có dry-run |
| 7.2 | Chạy song song 1 tuần: nguồn (chỉ đọc) và đích trên cùng dữ liệu đã chép | N | Không chênh lệch P-4 |
| 7.3 | Nghiệm thu P-7: 3 video qua LINE, ngắt giữa chừng resume, đăng thử 3 nền tảng, karaoke 1 bài, game chạy | N | Biên bản trong `docs/acceptance/` |
| 7.3b | (duyệt 2026-12-01) Mang từ PLAN nguồn (còn ⬜ tại baseline): PB6 audit TikTok để bật Direct Post công khai; `wsl_check.sh` trên WSL2 thật (đã gộp vào 2.4) | N | TikTok duyệt app, hoặc ghi rõ "chỉ hộp nháp" trong biên bản |
| 7.4 | Đóng nguồn: chuyển read-only, README nguồn trỏ sang đây | N | |

---

## 6. Ánh xạ tài liệu, lệnh và dữ liệu

| Nguồn | Đích |
|---|---|
| README §1–§10 | README đích §1–§10 (nội dung nghiệp vụ giữ nguyên, phần kiến trúc viết lại theo §3) |
| `docs/*-PLAN.md`, `COMMANDS.md`, `P0-RUNBOOK.md`, `P3-LINE.md`, `PUBLISH-SETUP.md`, `prompts-v1.md` | `docs/` giữ tên; `COMMANDS.md` cập nhật lệnh nhưng **giữ ví dụ cũ chạy được** |
| `scripts/*.sh`, `run.sh`, `Makefile` | Giữ nguyên tên + tham số; bên trong gọi service / CLI mới |
| `python -m studio.tools.<x>` | Giữ được qua shim `studio` (gói tương thích) tới khi hết G7, rồi đổi sang `duti <x>` (ghi trong COMMANDS) |
| `projects/0001` | `tests/golden/0001` (fixture cục bộ, `make port-layout` chép từ baseline) — không để dữ liệu job thật trong git nữa (chủ dự án chốt 2026-12-01: không commit; CI / Docker skip các test cần `0001`) |

---

## 7. Bộ kiểm parity

### 7.1. Thành phần (`tools/parity/`)

Hiện có (G1): `make inventory` (sinh inventory từ commit baseline, ID ổn định) + `make parity` (đếm tiến độ, `STRICT=1` cho nghiệm thu). Các mục 2–5 dưới đây làm ở G0.3 / G2 và gắn vào `make parity`.

1. **inventory** — chạy cùng script kiểm kê trên tag nguồn và trên đích; thiếu hạng mục nào là đỏ.
2. **api-contract** — replay snapshot G0.3 vào bff; so status + khoá JSON + kiểu giá trị (bỏ qua thời gian, id).
3. **golden-run** — 9 kịch bản P-4 với `FakeLLM` + `FakeLine` + media smoke; so artifact chuẩn hoá, checkpoint, dãy tin LINE, event.
4. **schema** — 16 schema đích giống byte nguồn (trừ khi có ADR đổi version).
5. **ui** — `tests/ui/unit.mjs`, `proxy.mjs` cho `ui/` cũ tới P-8; app mới: Jest + Playwright theo `apps/app/COVERAGE.md` (17 màn).

### 7.2. Ánh xạ test (607 test)

| Nhóm test nguồn | Cách port |
|---|---|
| Domain thuần: `test_checkpoint`, `test_script_timing`, `test_job_qa`, `test_hook_learning`, `test_captions`, `test_link_check`, `test_lyrics`, `test_karaoke_score`, `test_sfx`, `test_video_qa`, `test_edit_compose`, `test_tools`, `test_result`, `test_platform`, `test_channel`, `test_character`, `test_engine`, `test_model_fit`, `test_voice_choice`, `test_asset_status`, `test_align`, `test_beat*`, `test_game_voice`, `test_publish*`, `test_series*` (phần domain) | Chép nguyên vào service tương ứng, chỉ đổi import |
| HTTP: `test_api` (52), `test_ui`, `test_public_url` | Chạy vào bff/edge; thêm kiểm "mọi endpoint mới có guard" |
| Luồng: `test_gateway` (88), `test_steps`, `test_tasks`, `test_stage_cli`, `test_progress_usage`, `test_gpu`, `test_orphans`, `test_series_publish`, `test_publish_schedule` | Viết lại thành test workflow (Temporal test env), **giữ tên test + assert**; test nào không giữ được phải có ADR giải thích |

---

## 8. SDLC & Harness áp dụng cho repo đích

### 8.1. Outline README đích (tài liệu kiến trúc)

1. Mục tiêu & phạm vi (studio video + beat/karaoke + game, 1 chủ studio) · 2. Bối cảnh hệ thống (C4 mức 1–2) · 3. Orchestrator + saga (§3 kế hoạch này) · 4. Danh mục service & hợp đồng · 5. Pipeline sản xuất (giữ bảng 9 stage) · 6. Giao việc qua LINE + app Duti · 7. Công cụ AI, ngân sách, năng lực/ngày · 8. Bảo mật & bí mật · 9. Quan sát & vận hành (profile local / compose / hosted) · 10. Rủi ro & ADR · **11. SDLC + Harness 4 tầng**.

### 8.2. SDLC (§11 README đích)

| Pha | Đầu ra | Ai làm | Cổng người duyệt |
|---|---|---|---|
| Yêu cầu | Thay đổi `SPEC.md` (tiêu chí nghiệm thu đo được) | Agent soạn | ✅ chủ dự án |
| Thiết kế | ADR trong `docs/adr/`, cập nhật README/MAP | Agent soạn | ✅ |
| Hiện thực | Code + test theo task trong `PLAN.md` | Agent (Claude/Codex) | — |
| Review | `code-review` skill (session riêng) + `make check` + `make parity` | Agent reviewer | ✅ đọc diff |
| Test | Unit · contract · golden · eval rubric; chạy thật bước lâu | Agent + người (bước lâu) | — |
| Phát hành | Người dùng commit/push, tag | **Người** | ✅ |
| Vận hành | Runbook, trace, cost log, sự cố → quay lại pha Yêu cầu | Người + agent | — |

### 8.3. Harness 4 tầng (ghi chép mọi thay đổi)

| Tầng | Ở repo đích | Ghi chép gì |
|---|---|---|
| 1. Nền tảng | `AGENTS.md`, `CLAUDE.md`, `MAP.md`, `context/` | Quy tắc, bản đồ (cập nhật khi đổi file/thư mục) |
| 2. Harness | `SPEC.md`, `PLAN.md`, `docs/adr/`, `.claude/` (rules, skills, agents, settings), MCP, `.env.example` | **Mọi thay đổi yêu cầu → SPEC; mọi quyết định → ADR (ngày, người quyết, lý do)** |
| 3. Chất lượng | `tests/` (unit, contract, golden, eval), hooks, reviewer, `make check` + `make parity`, định nghĩa Done | Kết quả review, baseline test |
| 4. Vận hành | Orchestrator, quan sát, runbook, cost/usage log, `run.sh` | Sự cố, đo đạc, nghiệm thu |

**Định nghĩa Done cho mỗi PR port:** test liên quan xanh · `make parity` không đỏ thêm · MAP/COMMANDS cập nhật · dòng BASELINE-INVENTORY đổi sang ✅ kèm service đích · không token trong log/diff.

---

## 9. Quyết định kiến trúc (đã chốt)

| ADR | Câu hỏi | Đề xuất | Phương án khác |
|---|---|---|---|
| 001 | Công cụ orchestrator | **Temporal** (dev server 1 binary chạy native macOS/WSL2; signal/timer/replay khớp vòng đời job) | B: orchestrator tự viết trên SQLite/Postgres + outbox + NATS JetStream (nhẹ hơn, nhiều code hơn) · C: giữ runner, chỉ tách service (không đạt "saga" đúng nghĩa) |
| 002 | Profile mặc định | ~~`local` 1 máy, `cloud` sau cutover~~ → thay bởi ADR-011 | — |
| 003 | Ngôn ngữ / UI | **Giữ Python 3.11 + FastAPI**; ~~giữ UI JS thuần~~ → phần UI thay bởi ADR-010 | — |
| 004 | Kho dữ liệu | **DB riêng mỗi service, SQLite ở local, Postgres ở hosted** qua repository | Postgres mọi nơi (thêm Docker cho Mac) |
| 005 | Artifact | **Giữ layout `projects/<job>/` sau `ArtifactStore`** | Đổi layout (vỡ import job cũ) |
| 006 | Giao tiếp | **Lệnh = activity Temporal, truy vấn = REST nội bộ, event = outbox** | Broker riêng cho mọi thứ |
| 007 | Bố cục repo | **Monorepo** `services/`, `libs/`, `apps/app` (Expo), `ui/` cũ tới P-8, `apps/game`, giữ `pipelines/ skills/ schemas/ config/ library/` ở gốc | Polyrepo |
| 008 | Lịch sử git | **Chép không kèm lịch sử**, ghi commit nguồn trong ADR | `git filter-repo` giữ lịch sử thư mục |
| 009 | Phạm vi sản phẩm | **Port đủ cả 3 mảng**: studio video, beat/karaoke, game Duti Paint | Chỉ studio video, 2 mảng còn lại làm sau |
| 010 | UI | ✅ **Một app Expo (React Native) cho web + iOS + Android**, chuyển kiểu strangler, xoá `ui/` cũ khi đạt P-8 (chủ dự án quyết 2026-12-01) | Hybrid (mobile native + WebView, web giữ JS thuần) |
| 011 | Triển khai | ✅ **2 profile `local` / `hosted`; AI local (Ollama) chỉ bật ở `local`**, capability chặn 5 lớp (chủ dự án quyết 2026-12-01) | Giữ local-only; rẽ nhánh `if hosted` rải trong code |
| 012 | Hosting | ✅ Vercel (app web) · Temporal Cloud · R2 · domain · staging/production — phần container / Postgres / secret thay bởi ADR-015 | VPS/k8s tự quản · chỉ Vercel |
| 015 | Docker + AWS | ✅ 1 `Dockerfile` nhiều stage, `compose.yaml`; hosting trên **ECS Fargate**, image ở **ECR** (tag = SHA, bất biến, scan), RDS, Secrets Manager, CI đẩy ECR qua OIDC (chủ dự án quyết 2026-12-01) | Fly.io / Render / Railway · EKS · App Runner · EC2 tự quản |
| 013 | Claude ở hosting | ✅ Claude API, chỉ khi chủ studio bật, trần ngân sách | Tắt · luôn dùng API |
| 014 | Media ở hosting | ✅ Máy local gắn làm worker; CPU (render) trên hosting; API trả tiền dự phòng có ngân sách | Tắt · GPU thuê · chỉ API |

---

## 10. Rủi ro

| # | Rủi ro | Giảm thiểu |
|---|---|---|
| 1 | Tách service làm lệch hành vi tinh vi của `runner.py` (1 855 dòng, nhiều nhánh nhạc/sửa lỗi) | G2 chép nguyên trước; golden-run 9 kịch bản; giữ tên + assert 88 test gateway |
| 2 | Temporal nặng cho máy M1 16 GB đang chạy mflux/TTS | Spike G4.1 đo trước; phương án B sẵn trong ADR-001 |
| 3 | GPU/MLX không chạy trong Docker trên Mac | Worker GPU luôn native; Docker chỉ cho service CPU ở profile `compose` |
| 4 | Nguồn tiếp tục thay đổi trong lúc port | Baseline commit `aa7dd88`; mọi thay đổi nguồn sau đó phải port kèm (bảng delta trong docs/port/BASELINE.md) |
| 5 | `api.py` quá lớn, dễ sót endpoint khi tách | Inventory tự động + api-contract replay |
| 6 | Clean-room OpenMontage bị vi phạm khi viết lại orchestrator | Giữ quy tắc 1 trong AGENTS.md đích; orchestrator thiết kế từ README nguồn + Temporal docs |
| 7 | Lộ secret khi tách service (token publish, LINE) | Một interface `get_secret`, test redact port nguyên, hook quét secret |
| 8 | Khối lượng lớn (≈35k dòng + 607 test) | Mỗi PR một dòng parity; G2 làm trong 1 lượt, G5 theo từng service |
| 9 | Viết lại ~9.7k dòng UI sang React Native, một số tính năng DOM (kéo thả, diff, iframe, ghi âm web) khó trên RN Web | `ui/` cũ chạy song song ở `/ui-legacy/` tới P-8; code riêng web trong `*.web.tsx`; mỗi màn 1 PR + COVERAGE |
| 10 | Build / phát hành iOS cần macOS hoặc EAS cloud, tài khoản Apple Developer | Android làm trước được trên WSL2; iOS do người dùng build trên Mac / EAS |
| 11 | Sót một chỗ gọi Ollama / thao tác máy ở `hosted` | Capability 1 bảng + chặn 5 lớp + test ma trận + test mạng (không request tới `:8888` / `:11434`) |
| 12 | UI / API public ở `hosted` → bề mặt tấn công lớn | Đăng nhập + TOTP, threat model riêng, `local` giữ mô hình cũ |

---

## 11. Việc làm ngay sau khi duyệt

1. ✅ Anh/chị commit + push phần karaoke ở nguồn → baseline `aa7dd88` (G0.1).
2. ✅ Anh/chị chốt ADR-001 (Temporal), ADR-009 (đủ 3 mảng) và các câu hỏi còn lại theo đề xuất (ADR-010 → 014) — 2026-12-01.
3. Agent làm G0.2–G0.3 và G1, rồi G2 (chép nguyên, 607 test xanh trong repo này).
