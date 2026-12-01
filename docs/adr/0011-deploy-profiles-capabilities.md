# ADR-0011: Deploy được toàn app lên hosting; AI local (Ollama) chỉ bật khi chạy local

> Ngày: 2026-12-01 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận** cho mục 1–4 · mục 5 đã chốt 2026-12-01: Q1 → [ADR-0012](0012-hosting-platform.md), Q2 → [ADR-0013](0013-claude-on-hosting.md), Q3 → [ADR-0014](0014-media-on-hosting.md) (các dấu ❓ trong bảng mục 2 đọc theo các ADR đó)
> Thay [ADR-0002](0002-local-first-profile.md) (bỏ "chạy hoàn toàn local, cloud để sau cutover")

## Bối cảnh

- Nguồn (AI-film-studio) chỉ chạy trên 1 máy: gateway local, LINE qua dev tunnel, cổng UI 8080 không bao giờ public, mọi model AI chạy trên máy.
- Chủ dự án quyết: **toàn bộ app phải deploy được lên hosting**. Riêng phần **AI local** (engine `local`: `gateway/local_agent.py` → local-ai-agent `:8888` → Ollama `:11434`) chỉ gọi được khi chạy trên máy local; **khi chạy trên hosting thì tắt phần này**.
- Trong nguồn, AI local nằm ở nhiều chỗ:
  - engine `local` trong `studio/engine.py` (cùng `claude`, `chat`);
  - Lab (`POST /api/lab/try`) và giải phóng VRAM (`POST /api/ollama/unload`, `VramButton`);
  - danh sách model Ollama + `model_fit` (`GET /api/engines`); `stage.sh run`, `series_plan` chạy bằng model local;
  - nút "Chạy bằng model local" (`JobTools`), `EnginePicker` / `EngineEditor` / `EngineBadge`, ô engine ở `CreateVideoForm`;
  - log gọi model của local-ai-agent (`/api/status`).
- Ngoài Ollama còn nhiều phần **gắn với máy**: model media (VieNeu-TTS, mflux, ACE-Step, Whisper, Demucs, train LoRA), Claude CLI (`claude -p` đăng nhập gói), quét tiến trình mồ côi (`ps`), `make doctor` / `wsl_check`, dán địa chỉ VS Code Ports, `run.sh`.

## Quyết định

### 1. Hai profile, một codebase

| Profile | Chạy ở đâu | Dùng cho |
|---|---|---|
| `local` | 1 máy macOS / WSL2, `./run.sh` | Parity 1:1 với nguồn (P-1…P-8), sản xuất có GPU / Ollama |
| `hosted` | Hosting (container + DB + object storage + Temporal) | Toàn app truy cập qua internet: app Duti (web + mobile), LINE, đăng bài, series, lịch, kho dữ liệu |

Chọn bằng `DUTI_PROFILE=local|hosted` (env, mặc định `local`). Code **không** rẽ nhánh theo profile: profile chỉ quyết định bộ **capability** được bật.

### 2. Capability: một bảng, kiểm ở mọi lớp

Danh sách capability nằm ở **một chỗ** (`libs/platform/capabilities.py`, sinh từ `config/capabilities.yaml`). Mỗi capability có: tên, mô tả tiếng Việt, profile được bật, lý do khi tắt.

| Capability | `local` | `hosted` | Phạm vi |
|---|---|---|---|
| `ai.local` — local-ai-agent + Ollama | ✅ | ❌ **(quyết định)** | engine `local`, Lab, giải phóng VRAM, danh sách model Ollama / `model_fit`, nút "Chạy bằng model local", `stage.sh run`, series plan bằng model local, fallback model local |
| `ops.machine` — thao tác trên máy | ✅ | ❌ (không có máy để thao tác) | tác vụ `check` / `doctor` / `wsl_check`, tiến trình mồ côi, dán địa chỉ VS Code Ports, `run.sh` |
| `ai.claude_cli` — `claude -p` (gói Claude) | ✅ | ❓ Q2 | engine `claude` |
| `media.local_models` — TTS, ảnh, nhạc, Whisper, Demucs, LoRA | ✅ | ❓ Q3 | bước assets / edit / compose, tách beat, chấm karaoke, nhân vật |
| `ai.chat` — agent lane | ✅ | ✅ | engine `chat` |
| Còn lại: LINE, app, API, đăng bài, series, lịch, kênh, nhạc, giọng (xem / chọn), game | ✅ | ✅ | |

Capability tắt thì bị chặn ở **cả 5 lớp** (phòng thủ nhiều lớp, có test cho từng lớp):

1. **Worker:** service không đăng ký activity / worker của capability đó (vd `creative` ở `hosted` không có activity gọi local-ai-agent) → không có đường nào gọi tới `:8888` / `:11434`.
2. **Chọn engine** (`studio/engine.resolve`): bỏ qua engine bị tắt, đi tiếp các lớp ưu tiên (lần chạy > job > config > máy) và model dự phòng. Không còn engine nào thì job dừng với mã lý do mới **`engine_unavailable`** → `awaiting_human` (báo: "Bước Kịch bản cần model local (Ollama) — bản hosting không có. Chọn engine khác hoặc chạy trên máy local.").
3. **API (`bff`):** endpoint của capability tắt trả **409 `feature_disabled`** kèm lý do tiếng Việt (vd `/api/ollama/unload`, `/api/lab/try`). Ghi cấu hình chọn engine bị tắt (`PUT /api/config/creative`, `PUT /api/jobs/{id}/engine`) cũng bị từ chối.
4. **App Duti:** endpoint mới `GET /api/capabilities` (có `guard` + test). App ẩn nút / lựa chọn của capability tắt và hiện lý do ở trang Trạng thái; không hiện cảnh báo VRAM / Ollama ở `hosted`.
5. **Khởi động:** ở `hosted`, cấu hình còn chọn engine `local` (vd `creative.engine: local`, `stages.*.engine: local`) → log cảnh báo + bỏ qua lớp đó (không chết service), hiện trên trang Trạng thái.

Job tạo ở `local` có `engine_plan.json` chọn `local` rồi chuyển lên `hosted`: không lỗi, rơi vào lớp 2 (`engine_unavailable` → hỏi người).

### 3. Hosting thay đổi gì ở mạng và bảo mật

- `edge` có tên miền cố định + HTTPS: webhook LINE đặt một lần, không cần dev tunnel. Dán địa chỉ public (VS Code Ports) chỉ có ở `local`.
- **UI / API được public ở `hosted`** (khác nguyên tắc "8080 không bao giờ public" của `local`) nên **bắt buộc đăng nhập chủ studio**:
  - mật khẩu mạnh + TOTP, phiên ký bằng khoá bền (không theo tiến trình);
  - device token cho mobile ([ADR-0010](0010-expo-app-web-mobile.md));
  - giới hạn đăng nhập sai, CORS chỉ cho domain của app.
- `local` giữ nguyên mô hình cũ (8080 local + token, remote login tuỳ chọn) để parity.
- Bí mật: `.env` ở `local`; secret manager ở `hosted`. Token đăng bài do studio tự ghi (`publish/tokens`) lưu vào kho bí mật / DB mã hoá, không ghi file.
- Dữ liệu: Postgres + object storage ở `hosted` ([ADR-0004](0004-database-per-service.md), [ADR-0005](0005-artifact-store-layout.md) đã cho phép).

### 4. Nghiệm thu

- Parity 1:1 (P-1…P-8) đo ở profile `local`.
- Thêm **P-9 (hosted)**:
  - deploy toàn app bằng IaC;
  - mọi capability tắt bị chặn đủ 5 lớp, kiểm bằng test ma trận profile × capability;
  - test mạng: ở `hosted`, không có request nào tới local-ai-agent / Ollama;
  - LINE, app web + mobile, đăng bài, series chạy trên hosting.

### 5. Câu hỏi mở (chờ chủ dự án quyết — ghi ADR mới khi chốt)

| # | Câu hỏi | Phương án | Đề xuất của agent |
|---|---|---|---|
| Q1 | Hosting ở đâu? | (a) Vercel cho app web + container (Fly.io / Render / Railway) cho service + Temporal Cloud + Postgres + R2/S3 · (b) VPS / k8s tự quản lý (tự chạy Temporal) · (c) cloud lớn (AWS / GCP) | (a): ít vận hành nhất; Vercel không chạy được worker Temporal / tiến trình dài nên chỉ host app web |
| Q2 | Engine `claude` ở hosting? | (a) tắt, ở hosting chỉ còn `chat` · (b) gọi Claude API bằng API key (**trả tiền theo token** — trái chính sách "không tự chuyển sang API trả tiền" của nguồn nên phải có ngân sách riêng) · (c) như (b) nhưng chỉ khi chủ studio bật | (c) |
| Q3 | Bước media (giọng, ảnh, nhạc, render, tách beat) ở hosting? | (a) tắt → hosting chỉ điều phối, duyệt, xem, đăng; job dừng ở assets chờ máy local · (b) **máy local gắn vào làm worker**: worker GPU trên máy kết nối *ra* Temporal của hosting (không cần tunnel), chỉ nhận việc media; có thể bật `ai.local` cho worker này · (c) GPU thuê trên cloud · (d) API trả tiền (fal.ai…) trong ngân sách | (b), (d) làm dự phòng có ngân sách |

Lưu ý với Q3 (b): nếu chọn, Ollama vẫn **chỉ chạy trên máy local**. Bản hosting không gọi Ollama; chỉ máy local (worker) nhận việc rồi tự gọi. Điều này vẫn đúng với quyết định "hosting thì tắt AI local". Bật hay không là quyết định riêng.

## Hệ quả

- (+) Truy cập toàn app mọi lúc, không phụ thuộc máy bật / dev tunnel cho phần điều phối, duyệt, xem, đăng.
- (+) Capability gom 1 chỗ: thêm phần gắn máy mới thì chỉ khai báo 1 dòng, test ma trận tự phủ.
- (−) Thêm profile thứ hai để kiểm thử và vận hành: IaC, secret manager, Postgres, object storage, Temporal hosted, chi phí hosting.
- (−) UI / API public ở `hosted` → bề mặt tấn công lớn hơn; cần đăng nhập mạnh + threat model riêng.
- (−) Tới khi chốt Q2 / Q3, bản hosting chưa tự sản xuất video từ đầu tới cuối.
- Cập nhật theo: ADR-0002 (thay), SPEC (P-9 + mã lý do `engine_unavailable`), PLAN (G6.3 thành bắt buộc → G8), README §1, §2, §3.3, §8, §9, AGENTS (quy tắc capability), BASELINE-INVENTORY (gắn capability cho từng hạng mục EP / TK / UI / CLI).

## Phương án đã cân nhắc

- **Giữ local-only (ADR-0002):** không đáp ứng yêu cầu deploy toàn app.
- **Rẽ nhánh `if profile == "hosted"` rải trong code:** dễ sót một chỗ gọi Ollama; trái nguyên tắc gom khác biệt môi trường vào một nơi (`libs/platform`).
- **Deploy cả local-ai-agent + Ollama lên hosting (GPU cloud):** trái quyết định của chủ dự án; tốn GPU thường trực.
