# Hướng dẫn studio (nghiệp vụ + vận hành) — kế thừa từ AI-film-studio

> **Nguyên văn** các mục nghiệp vụ / vận hành của README và PLAN của AI-film-studio ở commit baseline `aa7dd88`
> ([docs/port/BASELINE.md](port/BASELINE.md)); chỉ đổi tên module theo [ADR-0016](adr/0016-python-package-layout.md)
> (`studio/…`, `gateway/…` → `services/…`, `libs/…`). Sinh bằng `python tools/port/studio_guide.py` — đừng sửa tay,
> sửa nghiệp vụ thì ghi ở [SPEC.md](../SPEC.md) / ADR. Kiến trúc mới (Orchestrator + Saga, service, profile) ở
> [README.md](../README.md). Đường dẫn `~/AI-film-studio` trong ví dụ là thư mục repo cũ: ở đây là thư mục repo này.

**Mục lục:** 2.1. Hỗ trợ macOS và Windows (WSL2) · 3. Học gì từ OpenMontage · 4. Vai trò các AI · 6. Giao việc qua LINE OA · 7. Công cụ và ngân sách · 9. Lộ trình · 10. Rủi ro và câu hỏi mở · Phụ lục PLAN

---

### 2.1. Hỗ trợ macOS và Windows (WSL2)

Một codebase chạy được trên cả hai môi trường. Trên Windows, **mọi thứ chạy bên trong Ubuntu của WSL2**, không chạy trên Windows gốc. Nhờ đó chỉ phải hỗ trợ hai nền tảng: macOS và Linux.

| Hạng mục | macOS (Apple Silicon) | Windows + WSL2 (Ubuntu 22.04/24.04) |
|---|---|---|
| Terminal | Terminal / iTerm | Windows Terminal → tab **Ubuntu** |
| Cài gói hệ thống | `brew install ffmpeg uv node` | `sudo apt install -y ffmpeg nodejs npm` + cài `uv` theo hướng dẫn Linux |
| Python | `uv` quản lý (Python 3.11+) | Như macOS |
| Vị trí repo | `~/…/AI-film-studio` | **`~/AI-film-studio` trong WSL** (không đặt ở `/mnt/c/...`, vì I/O rất chậm) |
| TTS (VieNeu-TTS) | Chế độ CPU (~2× realtime) | Có GPU NVIDIA: chế độ **CUDA** (nhanh hơn rất nhiều); không có GPU: chế độ CPU |
| GPU trong WSL2 | — | Chỉ cần cài **driver NVIDIA trên Windows**, không cài driver trong Ubuntu; kiểm tra bằng `nvidia-smi` |
| Xem `localhost:4040`, `:8080` | Trình duyệt trên máy | Trình duyệt Windows mở được trực tiếp (WSL2 tự chuyển tiếp localhost) |
| Đường dẫn video báo về LINE | `/Users/<you>/…/final.mp4` | Gửi cả hai: `/home/<you>/…/final.mp4` và `\\wsl.localhost\Ubuntu\home\<you>\…\final.mp4`, dán vào Explorer là mở được |
| Giữ máy chạy | Tắt sleep khi cắm điện | Tắt sleep của Windows. WSL2 tự dừng khi không còn process nên phải để `scripts/dev.sh` chạy liên tục |

**Kiểm tra một máy mới:** chạy `./scripts/wsl_check.sh`. Script tự cài những gì còn thiếu, kiểm tra 10 mục kể cả smoke render, rồi xuất báo cáo PASS/FAIL. Xem [P0-RUNBOOK Bước 4](P0-RUNBOOK.md).

**Quy tắc code để chạy được trên cả hai** (ghi trong AGENTS.md):

1. **Đường dẫn:** chỉ dùng `pathlib.Path`, không ghép chuỗi `/`, không hard-code `/Users/...` hay `C:\`. Đường dẫn Windows tạo ở một chỗ duy nhất, `libs/platform/platform.py`, bằng lệnh `wslpath -w`.
2. **Nhận diện nền tảng:** mọi khác biệt nằm trong `libs/platform/platform.py`:
   - `macos`, `wsl` hoặc `linux` (phát hiện WSL qua `/proc/version` có chứa `microsoft`);
   - `has_cuda()` để chọn chế độ chạy TTS;
   - `to_host_path()` để tạo đường dẫn mà người dùng mở được.
3. **Lệnh ngoài:** chỉ gọi `ffmpeg`, `ffprobe` và `claude`. Gọi qua `subprocess.run([...])` dạng list, không dùng `shell=True`, không dùng `sed -i` hay các cờ khác nhau giữa bản BSD (macOS) và GNU (Linux).
4. **Script shell:** chỉ dùng bash và các lệnh POSIX. Bắt đầu file bằng `#!/usr/bin/env bash`. `scripts/dev.sh` chạy được trên cả hai nền tảng.
5. **Xuống dòng:** file `.gitattributes` đặt `* text=auto eol=lf`, để file `.sh` không bị đổi sang CRLF khi checkout trên Windows.
6. **Cấu hình theo máy:** đặt trong `.env`, ví dụ `TTS_DEVICE=auto|cpu|cuda` và `STUDIO_DATA_DIR`. Không phân nhánh trong code bằng tên máy.
7. **Test:** `make check` chạy được trên cả hai. Trước mỗi lần merge, chạy test trên cả macOS và WSL2. Nếu có CI thì dùng matrix `macos-latest` + `ubuntu-latest`.

## 3. Học gì từ OpenMontage

Dự án **không cài và không copy mã** của OpenMontage. Repo đó dùng giấy phép AGPL-3.0: chỉ cần copy code, skill, schema hoặc prompt là cả dự án phải theo AGPL. Vì vậy dự án chỉ học **ý tưởng kiến trúc**, còn mọi file đều tự viết ("clean-room").

| Mẫu thiết kế học được | Áp dụng trong dự án |
|---|---|
| Agent là bộ điều phối, Python chỉ làm tool + lưu trạng thái | Không viết orchestrator bằng code; logic nằm trong manifest + skill |
| **Pipeline manifest (YAML)** khai báo stage, artifact vào/ra, cổng duyệt, tiêu chí review | `pipelines/shorts-viral.yaml` |
| **Director skill** cho từng stage (Markdown hướng dẫn cách làm) | `skills/directors/<stage>.md`, đưa rule 8 bước v1 vào |
| **Artifact có JSON schema** (brief, script, scene_plan, asset_manifest…) | `schemas/*.schema.json`, validate trước khi qua stage sau |
| **Checkpoint protocol**: `in_progress` → `awaiting_human` → `completed`, lưu lịch sử, resume được | `projects/<id>/checkpoint_<stage>.json` |
| **Decision log** (append-only) + **cost log** | Ghi lại mọi lựa chọn provider và chi phí |
| **Budget governance**: ước tính trước, trần chi phí, hỏi khi vượt | `budget_default_usd` trong manifest |
| **Tool registry** + chọn provider theo điểm | `tools/registry.py`, ban đầu chỉ cần chọn theo thứ tự ưu tiên |
| **Reviewer skill** + self-review sau render (ffprobe, trích frame, đo âm lượng) | `skills/meta/reviewer.md` + `tools/qa/` |
| **Reference video analysis** (làm theo video mẫu) | Để giai đoạn sau |
| Backlot board (theo dõi trực quan) | **Thay bằng LINE**: thông báo stage + cổng duyệt |

## 4. Vai trò các AI

### 4.1. Dev loop — xây hệ thống

| Vai trò | Công cụ | Trách nhiệm |
|---|---|---|
| **Boss** | Claude Code | Brainstorm → spec → plan → chia task → duyệt bản cuối |
| **Worker** | Codex CLI, Grok | Code + test theo task |
| **Reviewer** | Claude Code (session riêng, skill `code-review`) | Chấm output Worker theo checklist |

### 4.2. Runtime loop — sản xuất video

| Vai trò | Công cụ | Director skill |
|---|---|---|
| **Executive Producer** | Claude | `executive-producer` |
| **Researcher** | Claude + web search (Grok API cho trend X — tùy chọn) | `research` |
| **Writer / Director** | Claude | `proposal`, `script`, `scene-plan` |
| **Asset Producer** | Tool ảnh/video/TTS/nhạc | `assets` |
| **Editor** | FFmpeg / Remotion | `edit`, `compose` |
| **QA Reviewer** | Gemini (khác model với Writer) | `meta/reviewer` |
| **Chủ studio** | LINE | Duyệt ở các cổng sáng tạo |

> **Muse (muse.ai) bị loại.** Muse hiện là trợ lý cá nhân của Meta: không có API công khai, mỗi hành động phải được duyệt, và chỉ có ở Mỹ/Canada.

## 6. Giao việc qua LINE OA

> Ngoài LINE còn có **web UI** chạy local trong gateway (`http://127.0.0.1:8080/ui/`): tạo, duyệt, xem và tải video. Hướng dẫn: [docs/COMMANDS.md mục 10](COMMANDS.md#10-web-ui-http1270018080ui) · thiết kế: [docs/UI-PLAN.md](UI-PLAN.md).

### 6.1. Lệnh

| Lệnh | Ý nghĩa |
|---|---|
| `video <chủ đề> \| <đối tượng> \| <độ dài>` | Tạo job mới |
| `status [#id]` | Xem stage hiện tại và chi phí đã dùng |
| `budget #id <số $>` | Đổi trần ngân sách |
| `cancel #id` | Hủy job |
| `resume #id` | Chạy tiếp job đang tạm dừng ngay, không chờ lịch tự resume. Job trượt QA thời lượng ở bước video thì không chạy lại (sẽ ra video y hệt): bot báo độ dài và chỉ tới `cách sửa #id` |
| `quota` | Xem hôm nay đã làm bao nhiêu video, còn bao nhiêu, và khi nào quota được làm mới |
| Nút **Duyệt / Sửa / Hủy** | Trả lời ở cổng duyệt; chọn "Sửa" thì nhắn kèm góp ý |

### 6.2. Cài đặt (làm theo từng bước)

Cần chuẩn bị:
- một tài khoản LINE cá nhân;
- VS Code (mở thư mục dự án; trên WSL2 dùng Remote - WSL) và một tài khoản GitHub — tab **Ports** của VS Code đưa cổng
  public ra internet (dev tunnel), không cần cài gì thêm.

Trên WSL2, **mọi lệnh bên dưới chạy trong tab Ubuntu**, không chạy trong PowerShell.

#### Bước 1 — Tạo LINE Official Account (OA)

> Bỏ qua bước này nếu đã có OA.

1. Mở https://manager.line.biz và đăng nhập bằng tài khoản LINE.
2. Bấm **Create a LINE Official Account** và điền tên OA (ví dụ `AI Film Studio`), loại hình kinh doanh, email.
3. Bấm **Confirm** rồi **Submit**.
4. Ở bước gói dịch vụ, chọn gói miễn phí (Free / Communication plan).

#### Bước 2 — Bật Messaging API cho OA

1. Trong LINE Official Account Manager, chọn OA vừa tạo.
2. Bấm **Settings** (⚙️, góc trên bên phải) → menu trái **Messaging API** → **Enable Messaging API**.
3. Chọn **Provider**:
   - Nếu chưa có provider, chọn tạo mới và đặt tên, ví dụ `my-studio`.
   - Provider là "chủ sở hữu" của channel và **không đổi được** sau khi chọn.
4. Bỏ trống Privacy policy / Terms of use, bấm **OK**.

Lúc này LINE tự tạo một **Messaging API channel** gắn với OA, và channel xuất hiện trong https://developers.line.biz/console.

#### Bước 3 — Lấy key, ghi vào `.env`

Trong https://developers.line.biz/console, chọn Provider → chọn channel vừa tạo, rồi lấy 3 giá trị sau:

| Giá trị | Vị trí | Biến trong `.env` |
|---|---|---|
| Channel secret | Tab **Basic settings** → *Channel secret* | `LINE_CHANNEL_SECRET` |
| Channel access token | Tab **Messaging API** → cuối trang *Channel access token (long-lived)* → **Issue** | `LINE_CHANNEL_ACCESS_TOKEN` |
| User ID của chính mình | Tab **Basic settings** → cuối trang *Your user ID* (dạng `U1234…`) | `LINE_OWNER_USER_ID` (bot chỉ nhận lệnh từ ID này) |

Ghi các key đó vào `.env` như sau:

```bash
# .env — KHÔNG commit file này
LINE_CHANNEL_SECRET=...
LINE_CHANNEL_ACCESS_TOKEN=...
LINE_OWNER_USER_ID=U...
```

> Không dán các key này vào chat, issue hoặc README. Nếu lỡ để lộ, bấm **Reissue** ở cùng chỗ để tạo key mới.

#### Bước 4 — Bật studio

Trên WSL2, mở tab **Ubuntu** (hoặc terminal của VS Code) và `cd ~/AI-film-studio`:

```bash
./run.sh
```

Gateway nghe 2 cổng trên `127.0.0.1`:
- **8080**: Web UI + API, chỉ dùng trên máy này.
- **8081**: cổng public, chỉ có webhook LINE, `/media` (link video có chữ ký), `/healthz`, redirect TikTok. Mọi đường khác trả 404.

#### Bước 5 — Public cổng 8081 bằng VS Code → Ports

> **WSL2:** cửa sổ VS Code đang *kết nối WSL* (góc trái dưới ghi `WSL: Ubuntu`) chỉ chuyển cổng về Windows, **không có** *Port Visibility*. Mở **cửa sổ VS Code thường trên Windows** (File → New Window, không mở thư mục WSL) rồi làm các bước dưới ở cửa sổ đó — Windows gọi `127.0.0.1:8081` là tới WSL.

1. VS Code → tab **Ports** (cạnh Terminal) → **Forward a Port** → gõ `8081`. Lần đầu VS Code hỏi đăng nhập GitHub.
2. Chuột phải dòng 8081 → **Port Visibility → Public**. LINE không đăng nhập GitHub được nên *Private* không nhận được tin.
3. Copy *Forwarded Address*, dạng `https://xxxx-8081.asse.devtunnels.ms`.

> ⚠ **Chỉ public cổng 8081.** Không public cổng 8080 (UI): dev tunnel đổi `Host` thành `localhost`, nên UI không phân biệt được người ngoài với trình duyệt trên máy.
>
> Địa chỉ đổi khi VS Code tạo lại forward (mở lại VS Code, xoá port…). Khi đó chỉ cần làm lại Bước 5–6, không cần chạy lại studio.

#### Bước 6 — Dán địa chỉ vào Web UI (tự đặt Webhook URL trên LINE)

1. Mở http://127.0.0.1:8080/ui/#/system → thẻ **Địa chỉ public (VS Code → Ports)**.
2. Dán địa chỉ vừa copy → **Lưu** (để tick *Đặt luôn Webhook URL trên LINE*).
3. Gateway gọi LINE Messaging API để đặt *Webhook URL* = `<địa chỉ>/line/webhook` rồi nhờ LINE gọi thử. Toast xanh = thông suốt.
4. Lần đầu: vào https://developers.line.biz/console → channel → tab **Messaging API** → **Webhook settings** → bật **Use webhook**
   (tuỳ chọn: **Error statistics aggregation**). Muốn dán tay thì dán URL ở đây, bấm **Update** rồi **Verify**.

#### Bước 7 — Tắt trả lời tự động của OA

Nếu không tắt, OA sẽ tự trả lời chồng lên bot.

1. Cũng trong tab **Messaging API**, bấm link **Edit** ở mục *Auto-reply messages* (mở LINE Official Account Manager).
2. Trong **Response settings**:
   - **Chat**: Off
   - **Greeting message**: Off
   - **Auto-response**: Off
   - **Webhooks**: On

#### Bước 8 — Kết bạn với bot và thử

1. Tab **Messaging API** → quét **QR code** bằng app LINE trên điện thoại → **Add friend**.
2. Nhắn thử `status`.
3. Xem request từ LINE và mã phản hồi trong `projects/gateway.log` (dòng `POST /line/webhook`):
   - **200** là thông suốt.
   - Mã khác: xem bảng xử lý lỗi bên dưới.

#### Xử lý lỗi thường gặp

| Hiện tượng | Nguyên nhân | Cách sửa |
|---|---|---|
| Lưu địa chỉ báo "LINE gọi thử không được", log không có `POST /line/webhook` | Cổng 8081 chưa **Public**, forward nhầm cổng, hoặc địa chỉ đã đổi | VS Code → Ports: dòng **8081**, Visibility **Public**; copy lại địa chỉ rồi Lưu |
| LINE gọi thử báo `502` / `404` | Studio chưa chạy, hoặc forward cổng 8080 thay vì 8081 | `./run.sh`; forward đúng cổng 8081 |
| Có request nhưng trả `401/403` | Sai `LINE_CHANNEL_SECRET` nên chữ ký không khớp | Copy lại secret ở tab Basic settings |
| Nhắn tin mà bot không phản hồi, OA trả lời tin mặc định | Chưa tắt Auto-response | Làm lại Bước 7 |
| Bot nhận tin nhưng bỏ qua | `LINE_OWNER_USER_ID` sai | Copy lại *Your user ID* ở Bước 3 |
| Bot ngừng nhận tin sau khi tắt máy / mở lại VS Code | Gateway tắt, hoặc VS Code đổi địa chỉ public | `./run.sh`, rồi làm lại Bước 5–6 (pill **LINE: chỉ gửi, không nhận** báo khi địa chỉ không trả lời) |

### 6.3. Ràng buộc kỹ thuật

- **Reply token chỉ dùng được ~1 phút** → reply "Đã nhận" ngay; các kết quả sau đó gửi bằng **push message**, tính vào quota tháng của OA.
- **Gửi video phải qua URL HTTPS** kèm ảnh preview → gateway phục vụ `/media/<id>/…` qua cổng public. URL có token ký và hết hạn sau một thời gian; link luôn dùng địa chỉ public mới nhất.
- **Bảo mật:** kiểm tra chữ ký webhook và whitelist `userId`. Cổng public (8081) chỉ có `/line/webhook`, `/media`, `/healthz`, redirect TikTok; UI/API chỉ ở cổng 8080, không bao giờ được public.
- Địa chỉ VS Code Ports đổi khi tạo lại forward → dán lại ở UI (tự đặt lại webhook LINE), không cần khởi động lại.

### 6.4. Thông báo trạng thái job

Mỗi job chỉ gửi **ít tin nhắn** để tiết kiệm quota push:
- 1 tin báo nhận việc, dùng reply nên miễn phí;
- 1 tin ở mỗi cổng duyệt;
- 1 tin khi kết thúc.

#### Vòng đời job

```text
queued ──▶ running ──▶ awaiting_human ──▶ running ──▶ … ──▶ succeeded
              │                                              
              ├──▶ paused_quota ──(tự resume khi quota mới / sáng mai)──▶ running
              └──▶ failed (lỗi không tự sửa được)
```

#### Mẫu tin nhắn

**1. Nhận việc** (reply ngay khi nhận lệnh):

```text
📥 Đã nhận job #0042 — "5 sự thật về giấc ngủ" (60s, Gen Z)
Đang làm: research → proposal. Sẽ báo khi cần duyệt.
Quota hôm nay: 2/3 video · Ngân sách job: $3.00
```

**2. Đang làm, chờ duyệt** (push ở mỗi cổng):

```text
⏸️ Job #0042 · Bước 3/8 Script — cần anh/chị duyệt
[tóm tắt 3 dòng]                 [Duyệt] [Sửa] [Hủy]
```

**3. Thành công:**

```text
✅ Job #0042 hoàn thành — 58s, 1080×1920, chi phí $1.84, mất 23 phút
🎬 Video:   /home/<you>/AI-film-studio/projects/0042/final.mp4
            \\wsl.localhost\Ubuntu\home\<you>\AI-film-studio\projects\0042\final.mp4   (chỉ WSL2)
📝 Caption: projects/0042/captions.md
▶️ Xem nhanh: https://<địa-chỉ-public>/media/0042/final.mp4?t=…   (hết hạn sau 24h)
```

**4. Tạm dừng / thất bại:**

```text
⚠️ Job #0042 tạm dừng ở bước 5/8 Assets
Lý do: Hết quota Claude (giới hạn usage của gói), làm mới lúc 14:00
→ Tự động làm tiếp lúc 14:05. Gõ "resume #0042" để thử ngay, "cancel #0042" để hủy.
Đã xong: research, proposal, script, scene_plan (không mất gì).
```

#### Nguyên nhân lỗi và cách xử lý

Runner tự phân loại lỗi và báo lý do bằng tiếng Việt dễ hiểu:

| Mã lý do | Ví dụ | Trạng thái | Hệ thống làm gì |
|---|---|---|---|
| `claude_quota` | Gói Claude báo hết usage limit | `paused_quota` | Đọc giờ reset nếu có, không thì chọn 08:00 sáng mai; tự resume |
| `provider_credit` | fal.ai / Gemini hết credit, hoặc thẻ bị từ chối | `paused_quota` | Báo nạp thêm credit; chạy tiếp khi người dùng gõ `resume` |
| `rate_limit` | HTTP 429 từ provider | `running` | Retry có backoff (3 lần) rồi mới báo |
| `daily_limit` | Đã đủ số video/ngày đặt trước | `queued` | Xếp hàng sang ngày mai, báo giờ bắt đầu |
| `budget_exceeded` | Job sắp vượt trần $ | `awaiting_human` | Hỏi: tăng ngân sách / đổi sang cách rẻ hơn / hủy |
| `qa_failed` | Đã sửa 3 lần mà vẫn không đạt rubric | `awaiting_human` | Gửi lý do QA cụ thể và hỏi cách xử lý |
| `machine_restart` | Máy tắt, sleep hoặc WSL bị dừng | `running` | Khi `dev.sh` khởi động lại, tự resume từ checkpoint và báo 1 tin |
| `tool_error` | ffmpeg lỗi, file hỏng, thiếu model TTS | `failed` | Báo lỗi + 5 dòng log cuối + đường dẫn file log |

Mọi trạng thái đều lưu trong SQLite và checkpoint. **Tạm dừng không làm mất các bước đã xong.**

## 7. Công cụ và ngân sách

### 7.1. Giọng đọc tiếng Việt (local, open-source)

#### Kết quả: đã chốt **VieNeu-TTS v3 Turbo**, ZeroTTS làm dự phòng

A/B test ngày 2026-11-13 trên MacBook M1 16 GB (CPU), cùng một đoạn văn 99 âm tiết ([context/tts_sample_vi.txt](../context/tts_sample_vi.txt)). Người dùng nghe và đánh giá **cả hai đều rất tốt**, nên chọn engine theo tốc độ và số lượng giọng.

| | **VieNeu-TTS** (giọng `Trúc Ly`) ✅ | ZeroTTS (giọng `maichi`) |
|---|---|---|
| Thời gian xử lý / thời lượng audio | **8.9s / 20.8s → RTF 0.43** | 19.4s / 21.2s → RTF 0.91 |
| Ước tính cho giọng đọc 60s | **≈ 26s** | ≈ 55s |
| Chất lượng file | 48 kHz mono, −19.2 LUFS, không có khoảng lặng > 0.6s | 48 kHz |
| Số giọng có sẵn | **25** (Bắc · Trung · Nam; tự nhiên / tin tức / kể chuyện) | 8 |
| Giấy phép code / weights | Apache-2.0 / Apache-2.0 | MIT / MIT |
| Kích thước model | ~0.9 GB (+ codec 0.17 GB) | ~0.1 GB (+ codec dùng chung) |

**Nhịp đọc đo được:** khoảng **4.75 âm tiết/giây**, tức video 60s cần script khoảng **285 âm tiết**. Con số này lưu ở `tts.syllables_per_s` trong [config/studio.yaml](../config/studio.yaml) và được dùng để kiểm tra độ dài script.

#### Hướng dẫn sử dụng

Mọi lệnh chạy trong thư mục `AI-film-studio`, trên **macOS** hoặc **tab Ubuntu của WSL2**. Script tự cài ffmpeg và uv nếu thiếu, và tự dùng CUDA nếu WSL2 có GPU NVIDIA.

| Muốn làm gì | Lệnh |
|---|---|
| Kiểm tra / cài môi trường | `./scripts/tts_test.sh --check-only` |
| Đọc thử bằng cả 2 engine | `./scripts/tts_test.sh` |
| Xem danh sách giọng | `./scripts/tts_test.sh --list-voices vieneu` (hoặc `zerotts`) |
| Đọc thử 1 giọng cụ thể | `./scripts/tts_test.sh vieneu --voice "Hải Đăng"` |
| Đọc file văn bản của mình | `uv run --with vieneu --with soundfile python scripts/tts_ab.py --provider vieneu --voice "Trúc Ly" --text-file đường/dẫn/file.txt` |

- **Kết quả:** file `projects/_tts_ab/<engine>-<giọng>.wav`, kèm `result.json` ghi thời gian và RTF.
- **Log:** `projects/_tts_ab/run.log`.
- **Model:** lưu trong `models/hf-cache/` (đã gitignore). Chỉ tải lần đầu.

**Đổi giọng mặc định của studio:** sửa `tts.voice` trong [config/studio.yaml](../config/studio.yaml). Một số giọng gợi ý cho video ngắn:

| Giọng | Mô tả |
|---|---|
| `Trúc Ly` | Nữ, Bắc, tự nhiên — **mặc định** |
| `Hải Đăng` | Nam, Bắc, tự nhiên |
| `Mai Anh` | Nữ, Bắc, tin tức |
| `Thiện Minh` | Nam, Bắc, kể chuyện |
| `Thùy Dung` | Nữ, Nam, tin tức |

**Thẻ cảm xúc:** VieNeu hiểu các thẻ chèn vào giữa câu, ví dụ `[cười]`, `[thở dài]`, `[hắng giọng]`. Script có thể dùng thẻ ở đoạn hook hoặc CTA để giọng đọc sinh động hơn.

**Sự cố đã gặp:**
- **`External data path escapes model directory`:** đã tự xử lý bằng cache riêng chứa file thật. Chi tiết trong [docs/P0-RUNBOOK.md](P0-RUNBOOK.md).
- **Cảnh báo `VIRTUAL_ENV … does not match`** và **`unauthenticated requests to the HF Hub`:** chỉ là cảnh báo, không ảnh hưởng. Có thể điền `HF_TOKEN` vào `.env` để tải model nhanh hơn.

> Clone giọng người thật cần có sự đồng ý của người đó. Nên dùng giọng của chính anh/chị hoặc giọng có sẵn của model.

### 7.2. Bộ công cụ còn lại — ưu tiên open-source chạy local

Khảo sát GitHub và Hugging Face ngày 2026-11-13. Đã kiểm tra giấy phép của **cả code lẫn model weights**: nhiều model có code mở nhưng weights chỉ cho dùng phi thương mại.

**Kết luận theo máy:**
- **Mac M1 16 GB** chạy local tốt các việc: giọng đọc, **ảnh AI**, nhạc nền, phụ đề, dựng video. **Video AI** thì quá nặng nên vẫn cần API, hoặc thay bằng ảnh tĩnh có chuyển động (zoom/pan).
- **WSL2 có GPU NVIDIA từ 8 GB VRAM** chạy local được **toàn bộ**, kể cả video AI.

| Việc | Open-source chạy local (đề xuất) | ⭐ | License code / weights | macOS M1 16 GB | WSL2 + GPU NVIDIA | Dự phòng qua API |
|---|---|---|---|---|---|---|
| **Ảnh AI** | [mflux](https://github.com/mflux-community/mflux) + **Z-Image-Turbo** (6B) | 2.6k | MIT / Apache-2.0 | ✅ Chạy bằng MLX, quantize 8-bit. Có thể chậm, cần đo ở P0 | — | fal.ai (FLUX) |
| | [ComfyUI](https://github.com/Comfy-Org/ComfyUI) + Z-Image-Turbo / FLUX.1-schnell | 147k | GPL-3.0 (gọi qua API, không nhúng code) / Apache-2.0 | ⚠️ Chạy được nhưng chậm | ✅ Đề xuất | |
| **Video AI** | [Wan2.1](https://github.com/Wan-Video/Wan2.1) **T2V-1.3B** | 17k | Apache-2.0 / Apache-2.0 | ❌ Quá nặng | ✅ Cần ~8 GB VRAM, clip 480p | fal.ai (Kling) |
| | [Wan2.2](https://github.com/Wan-Video/Wan2.2) **TI2V-5B** (chữ/ảnh → video) | 19k | Apache-2.0 / Apache-2.0 | ❌ | ✅ GPU 24 GB (hoặc offload) cho 720p | |
| | [LTX-Video](https://github.com/Lightricks/LTX-Video) / LTX-2 | 11k | Apache-2.0 / **license riêng** của Lightricks | ❌ | ⚠️ Phải đọc điều khoản trước khi dùng thương mại | |
| **Thay cho video AI** | Ảnh tĩnh + hiệu ứng zoom/pan bằng `zoompan` của FFmpeg | — | LGPL/GPL | ✅ | ✅ | — |
| **Nhạc nền** | **Hỏi khi chạy** (không chọn trong 10s → ① AI, cấu hình `music.*` trong config/studio.yaml): ① AI tạo bằng [ACE-Step 1.5](https://github.com/ace-step/ACE-Step-1.5) (bản 2B turbo, lần đầu tải ~10 GB) · ② **nhạc có sẵn** → `scripts/music_cut.sh` cắt theo phút bắt đầu + độ dài, nghe thử, xác nhận | 15k | MIT / MIT | ✅ Hỗ trợ MPS, có gói cài sẵn cho Mac | ✅ Cần từ 4 GB VRAM | Thư viện nhạc royalty-free |
| **Phụ đề** (căn thời gian) | **MVP:** đọc TTS từng câu rồi đo thời lượng → biết chính xác mốc thời gian từng câu, không cần ASR | — | — | ✅ | ✅ | — |
| | **Nâng cấp lên từng từ:** [whisper.cpp](https://github.com/ggml-org/whisper.cpp) (Metal/CUDA) hoặc [faster-whisper](https://github.com/SYSTRAN/faster-whisper) / [WhisperX](https://github.com/m-bain/whisperX) | 55k / 27k / 25k | MIT / MIT / BSD-2 | ✅ whisper.cpp dùng Metal | ✅ | — |
| | [PhoWhisper](https://huggingface.co/vinai/PhoWhisper-large) (Whisper tinh chỉnh cho tiếng Việt, của VinAI) | — | BSD-3-Clause | ✅ | ✅ | — |
| **Dựng / render** | **FFmpeg** + **Pillow** (vẽ chữ phụ đề thành ảnh rồi `overlay`) | — | LGPL/GPL · MIT-CMU | ✅ | ✅ | — |
| | [MoviePy](https://github.com/Zulko/moviepy) (tùy chọn) | 15k | MIT | ✅ | ✅ | — |
| | [Remotion](https://github.com/remotion-dev/remotion) (motion graphics) | 73k | **License riêng**: miễn phí cho cá nhân và công ty ≤ 3 người | ✅ | ✅ | — |
| **Stock** | Pexels / Pixabay | — | Miễn phí, có điều khoản riêng | API trực tuyến. ⚠️ **Pexels tạm ngừng cấp key mới** (2026-11-13) → mặc định dùng ảnh AI thay stock | | — |
| **LLM điều phối / viết** | Claude (`claude -p`) | — | — | — | — | — |
| **QA** | Gemini API | — | — | — | — | Claude (session riêng) |
| **Tunnel** | VS Code → Ports (dev tunnel Public, dán địa chỉ ở UI) | — | — | ✅ | ✅ | cloudflared |

**Đã loại vì weights chỉ cho dùng phi thương mại:**
- **MusicGen** ([audiocraft](https://github.com/facebookresearch/audiocraft)): weights CC-BY-NC-4.0.
- **FLUX.1-dev:** không dùng; chỉ dùng **FLUX.1-schnell** (Apache-2.0).
- **Stable Audio Open:** license Stability Community, giới hạn theo doanh thu, nên chỉ để dự phòng.

**Đề xuất cho video thử 0001** (chi phí khoảng $0, tất cả chạy local trên Mac, trừ phần tải stock):
1. Giọng đọc: VieNeu, giọng Trúc Ly.
2. Hình ảnh: **toàn bộ 12 cảnh là ảnh AI** bằng mflux + Z-Image-Turbo (thay cho stock vì Pexels ngừng cấp key), thêm 1 thẻ số; `zoompan` để ảnh tĩnh có chuyển động.
3. Nhạc: ACE-Step 1.5, hoặc thư viện nhạc royalty-free.
4. Phụ đề: lấy mốc thời gian theo từng câu từ TTS, vẽ bằng Pillow.
5. Dựng: FFmpeg.

> **Cần đo ở P0 trước khi chốt:** thời gian sinh 1 ảnh Z-Image trên M1, và thời gian sinh 60s nhạc ACE-Step trên M1. Cả hai đều là bước chạy lâu, nên anh/chị chạy theo lệnh agent đưa.

**Thư viện nhạc chung (`library/music/`) cho hoạt hình** (2026-12-09):
- **Bài nào được chọn:** bài job tự có (`assets/music/music.*`) → bài chọn bằng `--music` → nếu không có, **bài trong thư viện mà các job khác dùng ít nhất** (hoà thì theo tên). Trước đây luôn lấy bài đầu tiên, nên job 0050–0059 cùng một bài lo-fi. Render lại một job vẫn giữ đúng bài nó đã dùng (`assets/music/choice.json`).
- **Thêm bài bằng ACE-Step** (nhạc không lời; chạy lâu, dùng GPU → người dùng chạy lúc studio không render):
  `uv run python -m services.media.music --library <tên> --seconds 90 --caption "<mô tả bằng tiếng Anh>"`
  Lệnh này ghi `library/music/<tên>_acestep-ai.wav`, kèm `.licence.json` (`kind: ai`, để caption ghi nguồn đúng) và `.txt`. Không ghi đè bài cùng tên (trừ khi có `--force`). Seed lấy theo tên bài; đổi bằng `--seed N`. Bài ngắn hơn video thì được lặp lại.
- **Bài tải về** (royalty-free): chép vào `library/music/`, kèm `<tên>.licence.json` ghi tên bài, tác giả, giấy phép.

### 7.3. Ngân sách

Giọng đọc, ảnh AI (local), nhạc, phụ đề và render đều chạy local nên **miễn phí**. Chi phí chỉ phát sinh khi dùng video AI qua API, cộng với LLM.

| Mức | Cách làm | Ước tính / video |
|---|---|---|
| **Local** (P0) | Ảnh AI local + stock + zoompan + nhạc ACE-Step | **$0** (chỉ tốn điện, thời gian máy và quota Claude) |
| **MVP lai** | Như trên + 2–3 clip AI qua API cho đoạn hook | $1–3 |
| **Tiêu chuẩn** | 5–8 clip Kling/Veo Fast qua API, hoặc Wan2.x local nếu có GPU | $3–10 (local: $0) |
| **Cao cấp** | Veo đầy đủ, nhân vật nhất quán, nhiều take | $20+ |

Mặc định `budget_default_usd: 3.00`. Giá provider thay đổi nhanh nên phải kiểm tra lại trước khi chốt.

### 7.4. Năng lực sản xuất mỗi ngày

Runner dùng gói Claude qua `claude -p`, nên bị giới hạn usage theo từng khung giờ và theo tuần. Cách làm:

1. **Đo ở P0.** Ghi lại số token và thời gian của từng stage cho 1 video, lưu vào `cost_log`. Từ đó tính ra *số video tối đa trong một khung usage*.
2. **Giả định ban đầu** (trước khi đo): **3 video/ngày**, chạy **tuần tự từng video một**.
3. **Cấu hình** trong `config/studio.yaml`:

   ```yaml
   limits:
     # số video / ngày: STUDIO_MAX_VIDEOS_PER_DAY trong .env (trống = không giới hạn)
     max_concurrent_jobs: 1       # máy local: 1 job/lần
     daily_budget_usd: 10.00      # tổng $ provider (ảnh/video) mỗi ngày
     resume_time: "08:00"         # giờ tự chạy tiếp nếu không đọc được giờ reset
     timezone: "Asia/Ho_Chi_Minh"
   ```

4. **Khi hết quota:**
   - Job **tạm dừng ở checkpoint**, không bị hủy.
   - Hệ thống báo lý do qua LINE.
   - Đến giờ reset quota (hoặc sáng hôm sau) thì tự chạy tiếp.

   Đây là chính sách mặc định: **"thiếu thì dừng, mai làm tiếp"**. Hệ thống không tự chuyển sang API trả tiền.

5. **Làn `model` (ADR-0054):** bước sáng tạo gọi model qua mạng (Local-AI với model `api:…`, Claude) chạy ở làn
   riêng, tối đa `STUDIO_MODEL_LANE_SLOTS` (trong `.env`) bước cùng lúc (trống = 2; `0` = tắt, mọi bước ở làn runner như cũ).
   Render / dựng / giọng của job khác không còn chờ sau các lượt gọi này. Hai lượt chạy cùng lúc có thể cùng qua kiểm
   tra trần ngân sách rồi cùng gọi, nên **có thể vượt trần tối đa giá của 1 lượt gọi**; cũng dễ chạm rate limit của
   một tài khoản API hơn (model dự phòng tự đỡ). Muốn chặt: `STUDIO_MODEL_LANE_SLOTS=1`.

6. **Claude chưa đăng nhập:** bộ chọn Engine & model trên app (Tạo video, Series, Hoạt hình, Trạng thái) ghi
   “Claude — chưa đăng nhập” khi Claude Code trên máy studio có nhưng chưa đăng nhập; job chọn Claude lúc đó sẽ dừng
   ngay bước đầu (`claude_auth`). Chọn Local-AI / Agent chat, hoặc đăng nhập: `claude auth login` (native) /
   `docker compose exec gateway claude auth login` (Docker), rồi `resume #id`. Danh mục engine lưu tạm vài phút nên
   nhãn có thể còn một lúc sau khi đăng nhập.

## 9. Lộ trình

| Giai đoạn | Việc | Xong khi |
|---|---|---|
| **P0 — Khung + thử tay** | Tầng 1–2; `libs/platform/platform.py`; schema + checkpoint; cài VieNeu-TTS và ZeroTTS rồi A/B test; tự tay làm 1 video bằng Claude Code theo pipeline | Có 1 video 60s tiếng Việt **trên cả macOS và WSL2**; đo được token, chi phí, thời gian từng stage → chốt số video/ngày (`STUDIO_MAX_VIDEOS_PER_DAY` trong `.env`) |
| **P1 — Pipeline** | `shorts-viral.yaml` + đủ director skill + tool (tts, image, video, subtitle, ffmpeg, qa) | 3 video liên tiếp đạt rubric QA, resume được khi lỗi giữa chừng |
| **P2 — Chất lượng** | Tầng 3: tests, eval, hooks, `make check` | `make check` xanh |
| **P3 — LINE** | Gateway + tunnel + runner headless + cổng duyệt bằng Flex Message + thông báo trạng thái (§6.4) + quota/tự resume (§7.4) | Giao 1 video từ LINE đến khi nhận đường dẫn `final.mp4`; giả lập hết quota → job tạm dừng, sau đó tự chạy tiếp |
| **P4 — Đóng gói** | Tách phần chung thành plugin/template | Dự án mới dựng được trong < 30 phút |
| *Sau* | Series tự đăng (PB8), đo metrics | — |

**Cách làm việc ở các bước chạy lâu** (render, tải model, gen asset): agent đưa lệnh từng bước, anh/chị chạy trên máy rồi báo lại khi xong; agent chỉ kiểm tra output sau khi được báo. Chi tiết P0: [docs/P0-RUNBOOK.md](P0-RUNBOOK.md).

## 10. Rủi ro và câu hỏi mở

| # | Vấn đề | Hướng xử lý |
|---|---|---|
| 1 | Vô tình copy mã hoặc skill của OpenMontage (AGPL) | Quy tắc clean-room ghi trong AGENTS.md: không mở file nguồn của họ khi viết file tương ứng; chỉ tham khảo README/kiến trúc |
| 2 | Runner headless dùng gói Claude (`claude -p`) bị giới hạn usage | Đo ở P0 rồi đặt `STUDIO_MAX_VIDEOS_PER_DAY` trong `.env` (trống = không giới hạn); hết quota thì **tạm dừng ở checkpoint, báo LINE, mai làm tiếp** (§7.4) |
| 3 | Hai môi trường (macOS / WSL2) chạy khác nhau: đường dẫn, GPU, xuống dòng, I/O của `/mnt/c` | Mọi khác biệt gom vào `libs/platform/platform.py`; 7 quy tắc code ở §2.1; test trên cả hai trước khi merge |
| 3b | Máy yếu, render Remotion và TTS cùng lúc bị chậm | Chạy tuần tự từng stage; ưu tiên FFmpeg; trên WSL2 dùng GPU cho TTS nếu có |
| 4 | Tunnel làm lộ máy local ra internet | Chỉ mở 2 route, kiểm tra chữ ký LINE, URL media có token ký và hết hạn |
| 5 | Nhãn nội dung AI, bản quyền nhạc khi đăng tay | Checklist trong `captions.md`: bật nhãn AI, chỉ dùng nhạc có license |
| 6 | Quota push message của LINE OA | Mỗi job chỉ gửi: 1 tin nhận việc (reply, miễn phí) + 1 tin ở mỗi cổng duyệt + 1 tin kết thúc (thành công kèm đường dẫn video, hoặc thất bại kèm lý do và lịch làm tiếp) — §6.4 |
| 7 | WSL2 tự dừng hoặc Windows sleep giữa chừng | Tắt sleep; khi `dev.sh` khởi động lại thì tự resume từ checkpoint và báo 1 tin |

**Câu hỏi mở:**
- Pipeline bài viết tin tức (v1) có giữ lại thành pipeline riêng không?

## Phụ lục — PLAN của AI-film-studio tại baseline (trạng thái P1 · P3 · Đăng bài)

### PLAN — P1: Pipeline (khung xong) → P3: LINE

Mục tiêu (README §9): biến quy trình làm tay của P0 thành **pipeline lặp lại được**.

- **Đầu vào:** chủ đề và đối tượng người xem.
- **Agent làm:** đọc manifest + director skill rồi đi lần lượt từng stage, dừng ở các cổng duyệt.
- **Người dùng làm:** chỉ chạy các bước tốn thời gian (assets, render).

**Xong khi:** 3 video liên tiếp đạt rubric QA, và job bị ngắt giữa chừng thì resume được từ checkpoint.

| # | Việc | Ai | Trạng thái |
|---|---|---|---|
| 1 | `pipelines/shorts-viral.yaml` v1.0: stage, artifact, cổng duyệt, rule, lệnh, tiêu chí review | Agent | ✅ |
| 2 | Meta skill: `executive-producer` (vòng điều phối, resume), `reviewer` (rubric) | Agent | ✅ |
| 3 | 9 director skill (`skills/directors/*.md`), gồm rule 8 bước của v1 | Agent | ✅ |
| 4 | `services/orchestrator/job.py`: `new` / `status` / `next` (tạo job, xem tiến độ, chỉ ra bước tiếp theo) | Agent | ✅ |
| 5 | `services/qa/qa_script.py`: chấm tự động script (hook, nhịp tò mò, độ dài, nguồn, câu cấm) | Agent | ✅ |
| 6 | Entry skill `/produce-video` cho Claude Code | Agent | ✅ |
| 7 | ~~Video 0002–0004 làm trong chat~~ → **chuyển sang P3**: 3 video giao qua LINE là bài test nghiệm thu P1 + P3 | — | ➡️ P3 |
| 8 | Thử resume → làm trong P3 (tắt máy / Ctrl+C runner rồi bật lại) | — | ➡️ P3 |
| — | (Mang từ P0) chạy `wsl_check.sh` trên WSL2 thật | Người dùng | ⬜ |

P0 đã lưu ở [docs/plan-p0.md](plan-p0.md).

---

### P3: Giao việc qua LINE OA

**Quyết định của người dùng (2026-11-13):**
- **Bỏ P2 riêng.** Test thật bằng P3. P2 chỉ giữ phần tối thiểu: test tự động cho mọi module mới.
- **Lồng tiếng truyện** (job `story-dub`, [ADR-0059](adr/0059-story-dub-on-youtube-video.md)): runner tự chạy `dub.sh source / voices / render`; người duyệt *tiếng đã tách*, *bảng câu* và bản cuối. Truyện ≈ 9 phút: tách lời 2–6 phút (GPU), giọng 5–10 phút (VieNeu CUDA), render 3–8 phút — chi tiết [COMMANDS.md mục 16](COMMANDS.md). Nguồn *chỉ dùng riêng* không đăng được (preflight chặn).
- **Runner tự chạy bước lâu** (`assets.sh`, `render.sh`) bằng tiến trình Python thường. **Không có AI agent ngồi chờ** trong lúc tạo ảnh hay render, nên không tốn token. Claude chỉ được gọi **1 lần cho mỗi stage sáng tạo** (`claude -p`, có timeout) rồi thoát.
- **Cổng duyệt qua LINE:**
  - **Proposal:** chọn góc bằng nút bấm.
  - **Contact sheet ảnh:** duyệt hoặc làm lại ảnh.
  - Script, scene plan và video cuối **tự qua khi QA tự động đạt**. Mỗi lần tự qua đều ghi lại trong checkpoint. Cấu hình ở `line.gates`.

| # | Việc | Ai | Trạng thái |
|---|---|---|---|
| 1 | `services/notify/line_api.py`: kiểm tra chữ ký webhook, reply/push, Flex message (nút chọn góc, duyệt ảnh) | Agent | ✅ |
| 2 | `services/orchestrator/store.py`: SQLite lưu job, trạng thái, lịch resume, nhật ký, đếm push | Agent | ✅ |
| 3 | `services/notify/commands.py`: phân tích lệnh `video …`, `status`, `resume`, `cancel`, `quota`, postback | Agent | ✅ |
| 4 | `services/edge/media.py`: URL ký HMAC, hết hạn sau 24h, để gửi ảnh/video qua tunnel | Agent | ✅ |
| 5 | `services/orchestrator/runner.py`: chạy từng stage (Claude cho stage sáng tạo, subprocess cho bước lâu), tự duyệt khi QA đạt, phát hiện hết quota → tạm dừng → tự resume | Agent | ✅ |
| 6 | `services/edge/app.py` (FastAPI) + `scripts/dev.sh` (gateway + ngrok) | Agent | ✅ |
| 7 | `claude auth login` (đang hết phiên) + cấu hình LINE Developers + ngrok + `.env` — [docs/P3-LINE.md](P3-LINE.md) | **Người dùng** | ⬜ |
| 8 | Test thật: 3 video giao qua LINE; thử tắt máy giữa chừng rồi resume | Người dùng + agent | ⬜ |

---

### Đăng bài: YouTube · Facebook · TikTok — [docs/PUBLISH-PLAN.md](PUBLISH-PLAN.md)

| # | Việc | Ai | Trạng thái |
|---|---|---|---|
| PB0 | Tạo app Google / Meta / TikTok, điền `.env` — [docs/PUBLISH-SETUP.md](PUBLISH-SETUP.md) | **Người dùng** | ✅ |
| PB1 | Khung `services/publish/`, `publish.sh --dry-run`, schema, test MockTransport | Agent | ✅ |
| PB2–PB4 | YouTube · Facebook Page · TikTok (hộp nháp): đăng nhập, tải lên tiếp được, trạng thái | Agent → người dùng thử thật | code ✅ · ⬜ đăng thử thật |
| PB5 | Hộp thoại Đăng bài, trang tài khoản, API, tác vụ `publish` (LINE `đăng …` chưa làm) | Agent | ✅ (trừ LINE) |
| PB6 | Audit TikTok (Direct Post công khai) | **Người dùng** | ⬜ |
| PB7 | Hẹn giờ job lẻ: YouTube `publishAt`, Facebook `SCHEDULED`, TikTok hàng đợi của gateway; huỷ / đổi giờ | Agent | ✅ |
| PB8 | Series tự đăng cách 3 giờ + danh sách phát YouTube | Agent | ⬜ |
