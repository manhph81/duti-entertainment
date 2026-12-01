# PLAN — Web UI cho AI Film Studio

> **Trạng thái: xong 7/7 bước (2026-11-22).** Hướng dẫn dùng: [COMMANDS.md mục 10](COMMANDS.md#10-web-ui-http1270018080ui). Phần dưới giữ làm tài liệu thiết kế.

Mục tiêu: một dashboard chạy local để **xem, tạo, duyệt và quản lý video** mà không cần LINE hay terminal. Bố cục học theo ảnh mẫu (thanh bên trái, lưới "Video của tôi" có tab trạng thái); giao diện học theo [`~/local-ai-agent/ui/index.html`](../../../../local-ai-agent/ui/index.html) (nền tối, màu nhấn indigo). Khác bản tham khảo: **chia component thành file riêng**, không dồn 3.500 dòng vào một file.

## 1. Quyết định kỹ thuật

| Mục | Chọn | Lý do |
|---|---|---|
| Phục vụ UI | Gateway FastAPI hiện có (`gateway/app.py`) mount `ui/` tại `/ui`, API JSON dưới `/api/*` | Không thêm server; runner, store, checkpoint đã ở cùng tiến trình |
| Framework | **Vanilla JS, ES modules** (`<script type="module">`), không bước build | Giống bản tham khảo (không npm), chạy được ngay trên macOS + WSL2 |
| CSS | Tailwind CDN + `tailwind.config` giống bản tham khảo (`brand` indigo, `darkMode: 'class'`) | Cùng giao diện |
| Icon | lucide (CDN) | Giống bản tham khảo |
| Cập nhật dữ liệu | Polling 5 giây cho job đang chạy (như `setInterval(loadSystemStatus, 5000)` ở bản tham khảo) | Đơn giản; SSE để sau |
| Bảo mật | API chỉ trả lời khi **không** đi qua ngrok (từ chối `X-Forwarded-*`, Host không phải localhost) **và** có token: cookie `studio_token` (HttpOnly, SameSite=Strict) do `GET /api/session` đặt — chính `/api/session` cũng chỉ trả lời local — hoặc header `X-Studio-Token`. Token sinh mới mỗi lần bật gateway, hoặc cố định bằng `STUDIO_UI_TOKEN` trong `.env`. Tắt `/docs`, `/openapi.json` | Gateway đang mở ra internet qua ngrok cho LINE webhook; không được để lộ API xoá/duyệt job |

## 2. Cấu trúc thư mục

```text
ui/
  index.html                  # khung: <aside id="sidebar"> <header id="topbar"> <main id="view">, nạp CDN + js/app.js
  css/app.css                 # vài lớp dùng chung (scrollbar, .stage-step.*, .card)
  js/
    app.js                    # khởi động: mount Sidebar/Topbar, router, polling
    router.js                 # hash router: #/videos, #/videos/0003, #/create, #/characters …
    api.js                    # fetch wrapper (token, lỗi → toast), mọi gọi /api/* nằm ở đây
    store.js                  # state + subscribe(): jobs, counts, filter, selection, status
    util/
      html.js                 # html`` tagged template + escape (chống XSS từ topic/caption)
      format.js               # thời lượng 0:15, "21 giờ trước", nhãn trạng thái tiếng Việt
    components/               # mỗi file: export function X(props) → chuỗi HTML; export function bindX(root, handlers)
      Sidebar.js              # logo, nhóm menu (Tổng quan · Sáng tạo · Quản lý · Hệ thống), badge HOT/MỚI, phiên bản
      Topbar.js               # tiêu đề + breadcrumb, ô Truy cập nhanh (Ctrl+K), pill LINE, pill runner (Rảnh/Đang chạy), chế độ sáng tạo
      StatusTabs.js           # Tất cả · Đang chạy · Đang chờ · Chờ duyệt · Tạm dừng · Hoàn tất · Lỗi — kèm số đếm
      Toolbar.js              # Chọn nhiều, ô tìm video, nút "Tạo video"
      VideoGrid.js            # lưới card responsive (2→6 cột), EmptyState khi rỗng
      VideoCard.js            # thumbnail 9:16, badge trạng thái, nút ▶, tiêu đề 2 dòng, chip (nhân vật / chế độ), thời lượng, "Tạo 21 giờ trước", Đăng · Tải · Xoá
      Pagination.js           # "1–50 / 164", 50/trang, « ‹ Trang 1/4 › »
      StatusBadge.js          # màu theo trạng thái (dùng chung card, drawer, bảng hàng đợi)
      Modal.js · Toast.js · ConfirmDialog.js · EmptyState.js · Spinner.js
      VideoPlayer.js          # <video> 9:16 trong modal
      job/
        JobDrawer.js          # panel phải khi bấm card: tiêu đề, trạng thái, hành động
        PipelineSteps.js      # 9 stage intake → package (style .stage-step.active/passed/failed/waiting như bản tham khảo)
        ApprovalPanel.js      # chọn góc a1/a2/a3 · duyệt contact sheet · góp ý (sửa)
        ArtifactTabs.js       # Script · Cảnh · Ảnh (contact sheet) · Nhạc · Caption · Log
      forms/
        CreateVideoForm.js    # chủ đề, đối tượng, giây, nhân vật, nguồn nhạc, chế độ sáng tạo
    views/
      DashboardView.js        # thẻ số: video hôm nay / quota, job đang chạy, chờ duyệt, GPU/VRAM, Ollama
      VideosView.js           # Toolbar + StatusTabs + VideoGrid + Pagination (+ JobDrawer theo route)
      QueueView.js            # Hàng đợi & lịch sử: bảng job + bảng events (store.events)
      CreateView.js           # CreateVideoForm toàn trang
      CharactersView.js       # library/characters: ảnh mẫu, character.json, trạng thái dataset/LoRA
      MusicView.js            # library/music: danh sách, nghe thử, độ dài, nguồn
      VoicesView.js           # giọng VieNeu (giọng đang dùng trong config)
      SystemView.js           # trạng thái Ollama / Claude CLI / ngrok / GPU, config/studio.yaml (chỉ xem)
gateway/api.py                # APIRouter /api/* (tách khỏi app.py)
tests/test_api.py             # TestClient cho mọi endpoint
```

Quy ước component: **hàm thuần trả HTML** (dễ đọc, dễ test bằng snapshot chuỗi), sự kiện gắn bằng **event delegation** qua `data-action="approve" data-job="0003"` ở `bindX()`; view gọi `api.js`, component không tự fetch.

## 3. Ánh xạ ảnh mẫu → studio

| Ảnh mẫu | Trong studio | Nguồn dữ liệu |
|---|---|---|
| Bảng điều khiển | DashboardView | `/api/status`, `/api/jobs?counts=1` |
| Tạo video (HOT) | CreateView / modal | `POST /api/jobs` → `Runner.handle(video …)` |
| Đạo diễn AI, Tạo nhanh | (bỏ) — thay bằng **Nhân vật** | `library/characters/*` |
| Dựng video, Chỉnh sửa nhanh | Trong JobDrawer: làm lại ảnh, đổi nhạc, render lại | các lệnh `sửa`, `nhạc` của runner |
| Video của tôi | VideosView | `/api/jobs` |
| Hàng đợi & lịch sử | QueueView | `store.jobs` + `store.events` |
| Kho giọng · Tư liệu | VoicesView · MusicView | config `tts`, `library/music` |
| Telegram: ngắt | Pill **LINE**: đã cấu hình / chưa | `line_configured` từ `/healthz` |
| Rảnh | Pill runner: Rảnh / Đang chạy #0003 · assets | `store.active()` |
| Tab Đang chạy/Đang chờ/Đã hẹn giờ/Nháp/Tạm dừng/Hoàn tất/Lỗi | running · queued+waiting_agent · paused(resume_at) · (job chưa vào store) · paused · done · failed | `jobs.state` + checkpoint |
| Card: Đăng · Tải · Xoá | Copy caption (captions.md) · tải final.mp4 · chuyển job vào `projects/_trash/` (có xác nhận) | file trong job |

Trạng thái hiển thị gộp **2 nguồn**: job giao qua LINE/UI có `state` trong SQLite; job làm bằng `stage.sh`/chat chỉ có checkpoint → suy ra từ `jobcli.summary()` (xong hết = Hoàn tất, có `awaiting_human` = Chờ duyệt, `failed` = Lỗi, còn lại = Nháp).

## 4. API cần thêm (`gateway/api.py`)

| Method | Đường dẫn | Trả về / làm gì |
|---|---|---|
| GET | `/api/status` | chế độ sáng tạo, LINE đã cấu hình, runner đang làm gì, Ollama (model đang nạp), GPU/VRAM (`nvidia-smi`), quota hôm nay |
| GET | `/api/jobs?state=&q=&page=&size=` | danh sách + `counts` theo tab: id, topic, audience, duration, state, stage, tiến độ x/9, thumbnail, có final.mp4, nhân vật, thời điểm tạo |
| GET | `/api/jobs/{id}` | chi tiết: 9 stage (status, updated, feedback), proposal options, script (section + thời gian), scene plan, asset manifest, render_report, captions, `line/*.txt` |
| GET | `/api/jobs/{id}/file/{path}` | ảnh/video/âm thanh trong job (chặn `..`, chỉ trong thư mục job) |
| POST | `/api/jobs` | tạo job (`video <chủ đề> \| <đối tượng> \| <giây>`), tuỳ chọn gắn nhân vật |
| POST | `/api/jobs/{id}/action` | `{action: approve \| pick \| feedback \| music \| resume \| cancel, …}` → `Runner.handle()` (tái dùng logic LINE, không viết lại) |
| DELETE | `/api/jobs/{id}` | chuyển vào `projects/_trash/<id>` (không xoá thật) |
| GET | `/api/session` | đặt cookie token (chỉ local) — UI gọi đầu tiên |
| GET | `/api/characters`, `/api/characters/{id}/file/{path}`, `/api/music`, `/api/music/file/{tên}`, `/api/events?limit=&job=` | thư viện nhân vật, nhạc, nhật ký |

Thumbnail card: `qa/` frame của render → `assets/contact_sheet.jpg` → ảnh cảnh đầu tiên → ô màu + icon.

## 5. Các bước làm

| # | Việc | Xong khi |
|---|---|---|
| 1 ✅ | `gateway/api.py` bản đọc: status, jobs (list/detail/file), characters, music, events + bảo vệ ngrok/token + `tests/test_api.py` | Xong 2026-11-22: 5 test API, thử trên dữ liệu thật (job 0001, 13 ms/lần liệt kê) |
| 2 ✅ | Khung UI: `index.html`, `app.js`, `router.js`, `routes.js`, `api.js`, `store.js`, `util/*`, **Sidebar**, **Topbar**, Toast, Modal, Placeholder + view tạm cho mọi menu | Xong 2026-11-22: mở `http://127.0.0.1:8080/ui/` thấy khung, pill trạng thái lấy từ `/api/status`, sáng/tối, thu gọn menu, Ctrl+K. Test: `tests/test_ui.py` (phục vụ local, node kiểm cú pháp + unit) |
| 3 ✅ | **VideosView**: StatusTabs, Toolbar (Chọn nhiều + tìm), VideoGrid, VideoCard, Pagination, VideoPlayer, StatusBadge, EmptyState | Xong 2026-11-22: lọc tab + tìm + phân trang lưu trong URL (`#/videos?view=done&q=…&page=2`), xem/tải video, tải nhiều video, Đăng = sao chép caption, tự làm mới 10s khi còn job đang chạy; `#/videos/<id>` mở thẻ tóm tắt (chi tiết đầy đủ ở bước 4). Xoá: bước 5 |
| 4 ✅ | **JobDrawer** (`components/job/`): DrawerHeader, NextStep, PipelineSteps, ArtifactTabs + `panels.js` (Tổng quan · Kịch bản · Cảnh · Giọng/ảnh/nhạc · Caption · Nhật ký) | Xong 2026-11-22: `#/videos/<id>[?tab=script]` mở panel phải; banner "đang chờ gì" kèm lệnh để sao chép; tự làm mới 5s khi job chưa xong (không làm gián đoạn video/âm thanh đang phát); link nguồn research chỉ http(s) |
| 5 ✅ | Hành động: API `POST /api/jobs`, `POST /api/jobs/{id}/action` (approve · pick · feedback · music · resume · cancel → `Runner.handle()`; job làm trên máy → `stage_cli.approve`), `DELETE /api/jobs/{id}` (→ `projects/_trash/`, số job không dùng lại). UI: CreateView + CreateVideoForm, ApprovalPanel, ConfirmDialog, xoá từng job / hàng loạt | Xong 2026-11-22: tạo job (kèm nhân vật, nhạc AI) → mở thẳng panel job; chọn góc, duyệt, góp ý/làm lại ảnh, AI tạo lại nhạc, chạy tiếp, giao job local cho runner, huỷ, xoá. 3 test API mới + unit UI; thử thật trên server xem thử (POST `text/plain` bị từ chối) |
| 6 ✅ | DashboardView, QueueView, CharactersView, MusicView, VoicesView, SystemView + `components/common.js` (PageHeader, Card, StatCard, KeyValue, CommandBlock, JobTable, EventList) + `GET /api/config` | Xong 2026-11-22: đủ menu bên trái. Thẻ số liệu, việc chờ duyệt, hàng đợi + nhật ký lọc theo job, nhân vật (ảnh ref/mẫu, dataset, LoRA, lệnh từng bước), thư viện nhạc nghe thử, giọng đang dùng + nghe thử, trạng thái máy + config (không lộ .env). Nút sao chép lệnh dùng chung (`data-copy`) |
| 7 ✅ | Tài liệu: `docs/COMMANDS.md` mục 10 (mở UI, từng trang, làm 1 video bằng UI, job LINE vs local, xoá, phím tắt, bảo mật, sự cố), quy tắc code UI trong `AGENTS.md` (mục 7), link UI ở `README.md` và `docs/P3-LINE.md`, `dev.sh`/`run.sh` in link UI khi bật (và ẩn request poll của UI khỏi console) | Xong 2026-11-22 |

Mỗi bước là một lần review được; bước 1–3 là bản dùng được đầu tiên (xem video), 4–5 thay được LINE.

## 6. Rủi ro / cần chốt

- **Lộ API qua ngrok**: bắt buộc chặn ở bước 1 trước khi có endpoint ghi (POST/DELETE).
- **Job ngoài store** (tạo bằng `stage.sh`): hành động duyệt/resume qua UI sẽ "nhận" job vào store như lệnh `resume #id` trên LINE (`Runner.handle` đã làm việc này).
- **Chạy stage bằng model local từ UI** (nút "Chạy bước tiếp" gọi `stage.sh`): cần quản lý tiến trình nền, để sau bước 5; trước mắt hiển thị lệnh để copy.
- **Nền sáng hay tối**: ảnh mẫu nền sáng, bản tham khảo nền tối → mặc định **tối** như bản tham khảo, có nút đổi sáng/tối ở Topbar (`darkMode: 'class'`).
- **Đăng lên TikTok/Reels**: chưa có tích hợp; nút "Đăng" = sao chép caption + mở thư mục video.

---

# Giai đoạn 2 — Mọi thao tác bằng nút bấm (không còn "chép lệnh")

**Yêu cầu (2026-11-22):** những chỗ UI đang chỉ in lệnh (thêm/cắt nhạc, đổi giọng, thêm nhân vật, tạo asset, render, train…) phải thành **nút bấm**; cần tham số thì có ô nhập ngay trên UI.

## A. Danh sách lệnh đang hiện → nút sẽ thay

| Ở đâu | Lệnh hiện tại | Thành nút / form | Loại |
|---|---|---|---|
| Thư viện nhạc | `cp … library/music/` | **Tải nhạc lên** (chọn file mp3/m4a/wav ≤ 50 MB, ghi chú nguồn) · **Xoá bài** · **Sửa ghi chú** | nhanh |
| Thư viện nhạc / job | `music_suggest.sh <job>` | **Gợi ý đoạn cắt** (chọn job + bài) → hiện đoạn gợi ý + nghe thử | nhanh |
| Thư viện nhạc / job | `music_cut.sh <job> --from 0:45` | **Dùng bài này cho job**: chọn job, ô *bắt đầu* (gợi ý sẵn), *độ dài*, nghe thử đoạn cắt | nhanh |
| Kho giọng | `tts_test.sh --list-voices vieneu` | **Danh sách giọng** (nạp 1 lần, cache) | lâu lần đầu |
| Kho giọng | `tts_test.sh vieneu --voice "…"` | **Đọc thử** (chọn giọng + câu mẫu sửa được) → phát file | lâu |
| Kho giọng | sửa `tts.voice` trong config | **Dùng giọng này** (ghi `config/studio.yaml`, giữ comment) | nhanh |
| Nhân vật | (tạo thư mục tay) | **Thêm nhân vật**: tên, mô tả, identity, prompt, tải ảnh tham chiếu | nhanh |
| Nhân vật | `character_preview.sh … [--ref --strength]` | **Tạo ảnh mẫu**: seed, có/không ảnh tham chiếu, strength → ảnh hiện vào lưới · **Đặt làm ref** | lâu (GPU) |
| Nhân vật | `character_lora.sh dataset/prepare/check/train/export` | Nút theo từng bước + lưới ảnh dataset có nút **Xoá ảnh lệch mặt** | lâu (GPU, train ~24 giờ) |
| Job (panel) | `stage.sh character <job> …` | Ô **Nhân vật** trong panel job | nhanh |
| Job (panel) | `stage.sh run <id> [stage] [--feedback]` | **Chạy bước bằng model local** (+ góp ý) | lâu (Ollama) |
| Job (panel) | `assets.sh <id> [--only images --scenes … --force]` | **Tạo giọng · ảnh · nhạc** · **Làm lại ảnh s03,s07** (chọn cảnh bằng checkbox trên lưới Cảnh) | lâu (GPU) |
| Job (panel) | `render.sh <id> [--preview 15]` | **Render** · **Xem thử 15s** | 1–2 phút |
| Trạng thái | `make check` · `make doctor` · `wsl_check.sh` | **Chạy kiểm tra** → kết quả trong khung log | vài phút |
| Trạng thái | `ollama stop <model>` | **Giải phóng VRAM** (dừng model Ollama đang nạp) | nhanh |
| Trạng thái | `./run.sh` | *(giữ nguyên — gateway đang chạy thì nút này vô nghĩa)* | — |

## B. Thiết kế

**1. Tác vụ nền (`gateway/tasks.py`)** — chạy lệnh lâu không chặn UI:
- **Danh sách trắng**: mỗi *loại tác vụ* (`assets`, `render`, `stage_run`, `music_cut`, `char_preview`, `char_dataset`, `char_lora`, `tts_voices`, `tts_try`, `check`, `doctor`, `wsl_check`) tự dựng `argv` từ tham số đã kiểm tra (regex số job, tên file, seed…). **Không bao giờ nhận lệnh shell từ trình duyệt.**
- Chạy bằng `subprocess.Popen` (nhóm tiến trình riêng, `STUDIO_INTERACTIVE=0`, `STUDIO_NO_PLAY=1`), log ra `projects/_tasks/<id>.log`, trạng thái lưu SQLite (`tasks` trong `studio.db`).
- **Một tác vụ GPU một lúc** (assets, render, ảnh mẫu, dataset, train, TTS, model local): tác vụ sau xếp hàng. Không chạy khi runner đang làm bước dài của chính job đó (tránh hai tiến trình ghi cùng thư mục).
- **Huỷ** = gửi TERM cả nhóm tiến trình (như Ctrl+C). Gateway tắt thì tác vụ dừng theo; train LoRA bấm lại là **chạy tiếp từ checkpoint** (đã có).
- API: `POST /api/tasks {kind, params}` · `GET /api/tasks` · `GET /api/tasks/{id}?since=<byte>` (trạng thái + log tăng dần) · `POST /api/tasks/{id}/cancel`.

**2. Tác vụ nhanh** (gọi thẳng, trả kết quả ngay): tải nhạc lên / xoá / ghi chú, gợi ý đoạn cắt, đổi giọng, thêm nhân vật, đặt ref, xoá ảnh dataset, gắn nhân vật cho job, `ollama stop`.
- **Tải file lên** gửi thân request thô (`PUT /api/music/upload?name=…`), không thêm thư viện `python-multipart`; giới hạn dung lượng + đuôi file, tên file được làm sạch.
- **Sửa config** chỉ đổi đúng dòng cần đổi (giữ comment), cập nhật luôn `runner.cfg`.

**3. UI**
- `components/TaskButton.js`: nút chạy tác vụ (có form tham số nếu cần) → mở **TaskLog** (khung log tự cuộn, nút Huỷ, trạng thái) → xong thì làm mới trang đang xem.
- `components/TaskTray.js` + pill trên Topbar: "⚙ 1 tác vụ đang chạy" → bấm xem danh sách; trang **Hàng đợi & lịch sử** thêm bảng *Tác vụ*.
- Mỗi chỗ đang dùng `CommandBlock` đổi thành nút/form; giữ một dòng nhỏ "lệnh tương đương" (thu gọn) cho ai thích terminal.

## C. Các bước

| # | Việc | Xong khi |
|---|---|---|
| 1 ✅ | `gateway/tasks.py` + API tác vụ + `TaskButton`/`TaskLog`/`TaskTray` + test | Xong 2026-11-22: trang Trạng thái có nút Chạy test / Kiểm tra môi trường / Kiểm tra máy; khung log trực tiếp, Huỷ (dừng cả nhóm tiến trình), pill ⚙ trên Topbar, bảng Tác vụ nền ở Hàng đợi. Thử thật: doctor chạy xong, check huỷ giữa chừng không để lại tiến trình |
| 2 ✅ | Job panel: **Tạo giọng·ảnh·nhạc**, **Làm lại ảnh** (chọn cảnh), **Render / Xem thử 15s**, **Chạy bước bằng model local**, ô **Nhân vật** | Xong 2026-11-22: tác vụ `assets` · `render` · `stage_run`; khối *Công cụ* (`job/JobTools.js`) cho job làm trên máy; banner "bước tiếp theo" có nút làm luôn; tab Cảnh tick cảnh → Làm lại ảnh; `PUT /api/jobs/{id}/character`. Từ chối tác vụ khi runner đang chạy/sắp chạy job đó |
| 3 ✅ | Thư viện nhạc: tải lên, xoá, ghi chú, gợi ý đoạn cắt, **Dùng cho job** (cắt nhạc) | Xong 2026-11-22: `PUT /api/music/upload` (thân thô, ≤ 50 MB, dùng chung đường nhận nhạc của LINE), ghi chú nguồn, xoá → `<thư viện>/.trash/`, `GET /api/music/suggest`, tác vụ `music_use` (cắt + làm lại contact sheet nếu job đã có asset), thời lượng từng bài |
| 4 ✅ | Kho giọng: danh sách giọng, đọc thử, **Dùng giọng này** | Xong 2026-11-22: tác vụ `tts_voices` (cache `projects/_tts_ab/voices-<engine>.json`) · `tts_try` (giọng + câu tự gõ ≤ 600 ký tự → file tạm, `tts_test.sh --text-file`); `GET /api/voices`, `GET /api/voices/sample/{file}`, `PUT /api/config/tts` (sửa đúng dòng `tts.voice`/`provider`, giữ comment, đọc lại kiểm tra trước khi ghi); Công cụ job có *Phần: chỉ giọng đọc* để làm lại giọng |
| 5 ✅ | Nhân vật: thêm nhân vật, ảnh mẫu, đặt ref, dataset (xem/xoá ảnh), prepare/check/train/export | Xong 2026-11-22: `#/characters/<id>` (components `components/character/`); `POST/PUT /api/characters`, `PUT /api/characters/{id}/upload?to=folder|dataset` (chỉ PNG/JPG/WEBP theo magic bytes, ≤ 20 MB, tên an toàn), `DELETE /api/characters/{id}/file/…` (→ `.trash/`, không xoá ảnh ref); tác vụ `char_preview` · `char_dataset` · `char_prepare` · `char_check` · `char_train` (hỏi xác nhận) · `char_export`; khoá sửa dataset/character.json khi tác vụ liên quan đang chạy; trang tự làm mới 5s, giữ chữ đang gõ |
| 6 ✅ | Trạng thái: kiểm tra (check/doctor/wsl_check), giải phóng VRAM · tài liệu COMMANDS mục 10 | Xong 2026-11-22: `POST /api/ollama/unload` (= `ollama stop` mọi model đang nạp, qua API Ollama `keep_alive: 0`; từ chối khi model local đang chạy một bước), nút **Giải phóng VRAM** (`components/VramButton.js`) ở Trạng thái + cạnh mọi việc dùng GPU (asset, ảnh mẫu, dataset, train, đọc thử giọng); banner job lỗi ở bước asset/render có nút chạy lại. Không còn `CommandBlock` nào trên UI — lệnh chỉ còn ở dạng “lệnh tương đương” gấp gọn. **Giai đoạn 2 xong 6/6** |

**Rủi ro:** tác vụ GPU tranh VRAM với runner/Ollama (6 GB) → hàng đợi GPU + nút giải phóng VRAM; train 24 giờ phụ thuộc gateway sống → nhắc rõ trên UI; script tương tác (hỏi nhạc, mở Explorer) → chạy với `STUDIO_INTERACTIVE=0` và tắt mở file khi chạy từ UI.
