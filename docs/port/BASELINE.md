# Baseline nguồn của đợt port

| | |
|---|---|
| Repo nguồn | `ai-workspace` (GitHub `origin/main`), thư mục `projects/AI-film-studio/` |
| Commit baseline | `aa7dd8881a7fdbffeb868302909e423cd75bb715` (`aa7dd88`, 2026-12-01 10:52 +0700, đã gồm phần karaoke K1–K6) |
| Tag | không gắn — commit trên là mốc (`port-baseline` = commit này) |
| Test tại baseline | `uv run pytest -q` → **607 passed** · `python -m studio.schemas --check-all` ok (WSL2, 2026-12-01) |
| Kiểm kê | [BASELINE-INVENTORY.md](BASELINE-INVENTORY.md), 367 hạng mục (`make inventory`) |

## Khác biệt có chủ ý so với nguồn (không đổi hành vi)

Ngoài việc đổi đường module theo [ADR-0016](../adr/0016-python-package-layout.md) / [ADR-0017](../adr/0017-tests-by-service.md). Mọi dòng dưới đây do `tools/port/layout.py` áp dụng (sinh lại được bằng `make port-layout`).

| Ở đích | Nguồn | Lý do | Quyết định |
|---|---|---|---|
| `services/bff/remote.py`: `_SESSION_HMAC` | `gateway/remote.py`: `_KEY` | Bộ quét secret (`tools/secret_scan.py`, luật `KEY=value`) đọc nhầm phép gán là giá trị bí mật | chủ dự án, 2026-12-01: đổi tên biến (không nới luật quét) |
| `services/edge/app.py`: `LINE_CS` (< 8 ký tự để dòng `MEDIA_SECRET = LINE_CS or …` không bị bắt) | `gateway/app.py`: `SECRET` | như trên | như trên |
| `services/creative/engine.py`: `FALLBACK_FIELD` (+ 3 file dùng `engine.FALLBACK_FIELD`) | `studio/engine.py`: `FALLBACK_KEY` | như trên | như trên |
| `runner.GUARDED`, `api.CODE_GLOBS`, 2 test quét thư mục code: `services/`, `libs/` | `studio/`, `gateway/` | Tên thư mục code đổi theo ADR-0016 | ADR-0016 |
| Golden G0.3 (`make golden-replay`): `POST /api/lab/try` → `prompt_chars` 18128 | 18121 | Prompt bước script nhúng `skills/directors/script.md`, trong đó 3 lệnh đổi tên module (ADR-0016): +9 −1 −1 = +7 ký tự | ADR-0016 (giá trị chính xác khoá trong `tools/parity/golden_api.py` `KNOWN`) |
| Golden G0.3: `GET /api/tasks/{id}` → `next` (vị trí byte trong log) 42 | 35 | Dòng đầu log là argv: `-m studio.platform` → `-m libs.platform.platform` (+7) | ADR-0016 (như trên) |
| Ảnh nhân vật `library/characters/*/*.png|jpg` không có trong git (`.gitignore`), chỉ có trên đĩa sau `make port-layout` | Được commit trong git | Có thể là ảnh người thật; studio đọc từ đĩa nên hành vi không đổi trên máy đã chạy `make port-layout`, nhưng một bản clone mới không có ảnh mẫu | Chưa chốt — theo `.gitignore` đã có từ G1 |
| *(G3.2e1, sửa tay theo ADR-0018, không qua `layout.py`)* `services/publish/http.py` `PublishHTTPError` và `OAuthError` (nay ở `libs/contracts/publishing.py`, `oauth.py` re-export) kế thừa lớp mới `PublishError(RuntimeError)`; `bff/api.py` bắt `PublishError` thay cho cặp `(PublishHTTPError, OAuthError)` | Hai lớp kế thừa thẳng `RuntimeError` | bff không được import publish (quy tắc 6); vẫn là `RuntimeError`, cùng thông báo, cùng mã HTTP | ADR-0018 |
| *(G4.1, khai báo ở `tools/port/layout.py` `STATIC_PATCHES`)* `run.sh` có thêm bước **5c. Temporal CLI**: `./scripts/temporal.sh install` (lần đầu ~37 MB, sha256 ghim), lỗi mạng → cảnh báo, không dừng; `STUDIO_SKIP_TEMPORAL=1` bỏ qua | Không có (nguồn không có orchestrator riêng) | PLAN G4.1: profile `local` chạy Temporal native, `run.sh` tự tải (ADR-0001) | ADR-0001 |
| *(khai báo ở `tools/port/layout.py` `STATIC_PATCHES`)* `skills/directors/intake.md`: `topic` và `audience` **giữ nguyên như người dùng nhập** (audience: hoặc mặc định lúc tạo job) — không viết lại / rút gọn / thêm chi tiết; chỉ tự viết khi brief chưa có. Golden: prompt intake của nguồn được áp cùng bản vá trước khi so (`golden_api.expected_on_target`) | `topic`: "cụ thể, có góc nhìn" · `audience`: "tuổi, thói quen, nỗi đau" — model (vd gemini-3.1-flash-lite, job 0002) viết lại cả hai dù prompt dặn giữ nguyên | Chủ dự án báo chủ đề bị đổi sau bước brief | chủ dự án, 2026-12-01: sửa skill |
| Đối tượng (`audience`) của job mới **chọn bằng code lúc tạo job**: người dùng nhập → giữ; không nhập → đối tượng của hồ sơ kênh (`libs/contracts/channels.audience_of`; LINE: kênh mặc định, UI: kênh đã chọn); còn lại → `jobs.default_audience`. Khối hồ sơ kênh của intake (`services/catalog/channel.py`) chỉ bảo viết `tone` theo kênh, `audience` giữ nguyên. Golden: `golden_api.INTENTIONAL_TEXT` | Không nhập → `jobs.default_audience`, rồi model viết lại theo hồ sơ kênh (job 0004: đối tượng "con 2–5 tuổi ăn vạ" cho chủ đề trẻ sơ sinh) | Chủ dự án báo đối tượng bị đổi sau bước brief | chủ dự án, 2026-12-01 |
| `services/media/compose.py` (âm thanh cuối): `loudnorm=I=-14:TP=-2`, rồi sau `aresample` thêm `alimiter` −2 dBFS (`level=0`, không bù âm lượng) | `loudnorm=I=-14:TP=-1.5`, không limiter | Job 0004: render QA trượt "True peak ≤ −1 dBTP" (−0.8): loudnorm 1 lượt chỉ nhắm TP, resample + AAC thêm đỉnh giữa mẫu | chủ dự án, 2026-12-01: sửa |
| *(G5.4, ADR-0026)* `services/bff/routes/publish.py`: 5 route (ngắt kết nối, danh sách phát YouTube, huỷ / dời lịch, làm mới bài) gọi `ports.publish().disconnect` / `youtube_playlists` / `cancel_now` / `reschedule_now` / `refresh_all`; khối `with http_interactive(), http_client(), tokens_using()` + `publisher(p)` chuyển nguyên vào `services/publish/interactive.py` | Route ghép trực tiếp client HTTP / Publisher / contextvar của publish | Publish là tiến trình riêng: đối tượng và contextvar không qua RPC được. Cùng thứ tự, cùng lỗi, cùng mã HTTP (golden P-2) | ADR-0026 |
| *(G5.1, yêu cầu chủ dự án 2026-12-04)* `ui/js/api.js` thêm `serviceStatus()`; `ui/js/views/SystemView.js` thêm card **Dịch vụ RPC**, polling mỗi 5 giây và dọn interval khi đóng view | Chưa có API client / card trạng thái tiến trình RPC | Hiển thị health của các service do gateway quản lý trong Trạng thái; giữ nguyên các màn và hành vi nguồn còn lại | Chủ dự án yêu cầu hiển thị trạng thái service trong UI |
| Test dùng job mẫu: `tests/golden/0001` (gitignore, `make port-layout` chép từ baseline) | `projects/0001` (commit trong git, 215 MB) | PLAN §6: không để dữ liệu job thật trong git. Hệ quả: trên CI / Docker (không có thư mục nguồn) các test cần `0001` bị skip; P-5 đo trên máy có nguồn | chủ dự án, 2026-12-01: **không đưa vào git** |

## Bảng delta (thay đổi ở nguồn sau baseline — phải port kèm)

Xem nhanh: `git -C <ai-workspace> log --oneline aa7dd88..origin/main -- projects/AI-film-studio`

| Commit nguồn | Nội dung | Port ở PR / service | Trạng thái |
|---|---|---|---|
| — | (chưa có) | | |
