# P3: Giao việc qua LINE OA (hướng dẫn chạy)

Nhắn OA trên LINE → máy local tự làm video → gửi về LINE cho anh/chị duyệt. Cuối cùng nhận **đường dẫn `final.mp4`**.

## Cách hoạt động

```text
LINE ──webhook──▶ VS Code Ports (public) ──▶ gateway :8081 (chỉ webhook + media) ──▶ SQLite queue ──▶ runner (1 job/lần)
                                                                        │
     ┌──────────────────────────────────────────────────────────────────┘
     ▼
  Stage sáng tạo (intake, research, proposal, script, scene_plan, package)
     → gọi `claude -p` 1 lần / stage (timeout 20 phút), ghi artifact, THOÁT
  Stage chạy lâu (assets, render)
     → runner chạy ./scripts/assets.sh, ./scripts/render.sh bằng subprocess — KHÔNG có AI chờ
```

**Không tốn token khi chờ.** Lúc máy tạo ảnh (khoảng 1 giờ) hay render, không có phiên Claude nào đang mở. Claude chỉ chạy lúc viết nội dung.

### Cổng duyệt trên LINE (`line.gates` trong `config/studio.yaml`)

> Mọi bước duyệt dưới đây cũng làm được trên **web UI** `http://127.0.0.1:8080/ui/` (bấm vào video → khối *Hành động*), cùng lệnh với LINE — xem [COMMANDS.md mục 10](COMMANDS.md#10-web-ui-http1270018080ui).

| Stage | Duyệt qua LINE? | Cách |
|---|---|---|
| proposal | ✅ | Bot gửi 3 góc kèm nút **Chọn a1 / a2 / a3** |
| script | Tự qua nếu QA ≥ 85 và 0 lỗi chặn | QA chưa đạt: Claude sửa lại (tối đa 2 lần), vẫn chưa đạt thì báo lỗi |
| scene_plan | Tự qua | — |
| nhạc nền (đầu bước assets) | ✅ chọn | Bot gửi **AI tạo nhạc** hoặc tối đa 3 bài có sẵn, mỗi bài kèm **gợi ý đoạn cắt** và **file nghe thử 20s**. Không chọn trong 5 phút → AI |
| assets | ✅ | Bot gửi **contact sheet**, kèm nút **Duyệt → render**, hoặc gõ `sửa #0002 s03,s07` để làm lại ảnh |
| compose (video) | Tự qua nếu QA video đạt | Bot gửi video và đường dẫn |

Mỗi lần tự qua đều được ghi vào checkpoint: `approved_by: "auto"`, `human_approved: false`, `feedback: "auto: …"`; cảnh báo WARN của QA script nằm trong `notes`. Khi anh/chị duyệt thì là `approved_by: "human"`, `human_approved: true`.

Góp ý chữ (`sửa #id <góp ý>`) chỉ dùng cho bước sáng tạo (proposal, script…). Ở bước chọn nhạc, contact sheet và video, máy chạy script chứ không có agent đọc góp ý, nên bot sẽ trả lời bằng các lệnh dùng được (`sửa #id s03,s07`, `nhạc #id`, `duyệt #id`). Lệnh gửi trong lúc job **đang chạy** (`duyệt`, `sửa`, `resume`) bị từ chối; `cancel` thì dừng ngay bước dài đang chạy.

**Quyền của `claude -p`:** chỉ được ghi file trong thư mục job (`projects/<id>/`), không có `acceptEdits`. Nếu agent vẫn sửa được file code/cấu hình (scripts/, studio/, gateway/, config/…), runner dừng job với lý do `agent_outside_job` và liệt kê file. Kiểm tra bằng `git diff` trước khi `resume`.

---

### Ba chế độ làm bước sáng tạo

`dev.sh` (và `run.sh`) tự chọn chế độ, in ra trong log khi khởi động:

| Chế độ | Khi nào | Bước sáng tạo do ai làm |
|---|---|---|
| **claude** | `claude auth status` báo đã đăng nhập | Runner tự gọi `claude -p`, chạy hoàn toàn tự động |
| **local** | Claude CLI chưa đăng nhập **và** có `~/local-ai-agent/chat.sh` | Runner gọi `bash chat.sh` (model Ollama trên máy). Cần Ollama đang chạy: `cd ~/local-ai-agent && bash run.sh` |
| **chat** | Không có cả hai (chỉ cảnh báo, **vẫn chạy**) | Runner nhắn LINE `⏳ Job #0002 chờ agent làm bước …`. Anh/chị nói với agent trong cửa sổ chat **"làm tiếp job 0002"**. Agent làm xong, khoảng 3 giây sau runner tự chạy tiếp |

**Chế độ local hoạt động thế nào:** `chat.sh` chỉ hỏi đáp, model không đọc/ghi file được. Vì vậy runner nhét sẵn vào prompt skill của director, quy tắc, artifact đầu vào và JSON schema, rồi yêu cầu model trả về các khối `<<<FILE tên>>> … <<<END>>>`. Runner tự ghi file, validate schema, chạy `job fill` và QA script như với Claude; sai thì gọi lại kèm danh sách lỗi (`line.local_max_retries`, mặc định 3). Câu trả lời gốc lưu ở `projects/<job>/line/local_<stage>.log`. Muốn đi từng bước bằng tay, không qua LINE: [COMMANDS.md mục 8](COMMANDS.md#8-không-qua-line-bằng-model-local-scriptsstagesh) (`./scripts/stage.sh`).

Giới hạn cần biết: model nhỏ viết tiếng Việt và qua QA script kém hơn Claude; **không có internet** nên `research` chỉ dựa vào kiến thức của model (prompt bắt ghi rõ trong `caveats`, nhưng nên đọc lại nguồn trước khi duyệt). Cấu hình: `line.local_agent_dir`, `line.local_model`, `line.local_timeout_s` trong `config/studio.yaml`; thư mục khác thì đặt `STUDIO_LOCAL_AGENT_DIR` trong `.env`.

Ở cả ba chế độ:
- `assets`, `edit` và `render` **luôn do runner tự chạy**;
- duyệt proposal và contact sheet **trên LINE**.

Muốn ép chọn một chế độ: `STUDIO_CREATIVE_MODE=chat|claude|local ./scripts/dev.sh` (hoặc `./run.sh`).

---

## Cài đặt (làm 1 lần)

### 1. Đăng nhập Claude Code trên máy chạy studio

```bash
claude auth login
```

Máy sẽ chạy lâu dài, nên nên tạo token dài hạn để không bị hết phiên:

```bash
claude setup-token
```

Kiểm tra:

```bash
claude auth status
```

Kết quả phải có `"loggedIn": true`.

> Bước này **không bắt buộc**. Nếu chưa đăng nhập, `dev.sh` chỉ cảnh báo rồi chạy ở **chế độ chat** (xem trên).
>
> **Đã gặp (2026-11-13):** `claude -p` báo `OAuth session expired`. Nếu runner gặp lỗi này, bot sẽ nhắn trên LINE yêu cầu đăng nhập lại, rồi job tạm dừng cho tới khi anh/chị gõ `resume #id`.

### 2. LINE OA và địa chỉ public

Làm theo [README §6.2](../README.md#62-cài-đặt-làm-theo-từng-bước), **Bước 1–4 và 6–8**:
1. Tạo OA.
2. Bật Messaging API.
3. Lấy 3 key.
4. ~~Lấy domain ngrok~~ — không dùng nữa: địa chỉ public lấy từ VS Code → Ports (mục 3).
5. Webhook trên LINE (Bước 6): UI tự đặt khi bấm Lưu địa chỉ public — chỉ cần bật **Use webhook**.
6. Tắt auto-reply (Bước 7).
7. Kết bạn với bot (Bước 8).

Điền 3 dòng sau vào `.env` (mẫu và chú thích có trong `.env.example`). **Không** gửi các giá trị này cho ai, kể cả agent:

```bash
LINE_CHANNEL_SECRET=...            # channel loại Messaging API → Basic settings → Channel secret
LINE_CHANNEL_ACCESS_TOKEN=...      # Messaging API → Channel access token (long-lived)
LINE_OWNER_USER_ID=U...            # Basic settings → Your user ID (tên cũ LINE_USER_ID vẫn được)
```

- **Lấy secret và token từ đúng channel.** Phải là channel **Messaging API** gắn với OA. Nếu anh/chị có thêm channel **LINE Login** (dùng cho LIFF), secret của channel đó **khác** và sẽ làm Verify báo lỗi 401.
- **Không cần LIFF** (`LIFF_ID`, `LIFF_URL`) cho dự án này.
- **Bắt buộc có `LINE_OWNER_USER_ID`.** Nếu để trống, bot **không trả lời ai cả**. Đây là chế độ an toàn: bot không tự mở cho người lạ.

### 3. Chạy studio

```bash
./scripts/dev.sh
```

Script tự kiểm tra môi trường, key LINE và việc Claude đã đăng nhập. Sau đó nó bật gateway trên 2 cổng local (UI `:8080`, cổng public `:8081`) và in ra:

```text
✅ Studio đang nhận việc. Nhắn OA trên LINE: …
```

- **Giữ cửa sổ này mở.** Bấm Ctrl+C để dừng gateway.
- **Log:** `projects/gateway.log`.
- **Test ở máy local, không có LINE:** `./scripts/dev.sh --no-tunnel`, rồi mở http://127.0.0.1:8080/healthz.

**Mở địa chỉ public bằng VS Code → Ports** (thủ công; VS Code đổi địa chỉ thì làm lại bước 3, không cần chạy lại studio).
**WSL2:** cửa sổ VS Code đang *kết nối WSL* (góc trái dưới ghi `WSL: Ubuntu`) chỉ chuyển cổng về Windows, **không có** *Port Visibility*. Mở **cửa sổ VS Code thường trên Windows** (File → New Window, không mở thư mục WSL) rồi làm các bước dưới ở cửa sổ đó — Windows gọi `127.0.0.1:8081` là tới WSL.

1. VS Code → tab **Ports** → **Forward a Port** → `8081`. Lần đầu VS Code hỏi đăng nhập GitHub.
2. Chuột phải dòng 8081 → **Port Visibility → Public**. LINE không đăng nhập GitHub được nên phải *Public*.
3. Copy *Forwarded Address* (dạng `https://xxxx-8081.asse.devtunnels.ms`) → Web UI **Trạng thái → Địa chỉ public** → **Lưu**.
   Gateway tự đặt *Webhook URL* trên LINE (`<địa chỉ>/line/webhook`) và nhờ LINE gọi thử. Toast báo kết quả; dòng *Kết nối* hiện "Trả lời được qua internet".
4. **Làm 1 lần trên LINE Developers** (thẻ Địa chỉ public có nút *Mở trang Messaging API* — trang của channel `line.channel_id` trong `config/studio.yaml`): **Webhook settings → bật Use webhook** (LINE không cho bật qua API), tắt *Auto-reply / Greeting* ở mục *Auto-reply messages*. Thẻ hiện LINE đang gọi URL nào và *Use webhook* Bật/Tắt (hỏi LINE qua Messaging API).

> ⚠ **Chỉ public cổng 8081.** Cổng này chỉ có webhook LINE, `/media` (link video có chữ ký, hết hạn), `/healthz` và redirect TikTok; mọi đường khác trả 404. **Không** public cổng 8080 (UI): dev tunnel đổi `Host` thành `localhost`, nên UI không phân biệt được người ngoài với trình duyệt trên máy.
>
> Pill **LINE: chỉ gửi, không nhận** trên thanh trên cùng = chưa có địa chỉ public hoặc địa chỉ không còn trả lời (VS Code đã đóng / đổi địa chỉ) → dán địa chỉ mới.

---

## Lệnh trên LINE

| Gõ | Việc |
|---|---|
| `video Đêm nay khi bạn ngủ, não bạn làm gì? \| Gen Z \| 60` | Tạo job mới. Đối tượng và số giây có thể bỏ, khi đó dùng mặc định trong config |
| `video Mẹo ngủ ngon` | Tạo job chỉ với chủ đề |
| `status` | Danh sách job đang chạy |
| `status #0002` | Tiến độ của job 0002 |
| `duyệt #0002` | Duyệt bước đang chờ, giống bấm nút |
| `sửa #0002 hook mạnh hơn, bớt số liệu` | Góp ý: Claude làm lại bước đang chờ duyệt |
| `sửa #0002 s03,s07` | (khi đang duyệt ảnh) Làm lại ảnh s03 và s07 |
| `nhạc #0002` | Gửi lại danh sách nhạc + gợi ý (sau khi chép thêm bài vào `library/music/`) |
| `nhạc #0002 1` | Chọn bài 1, cắt theo gợi ý |
| `nhạc #0002 1 0:45 65` | Chọn bài 1, cắt từ 0:45, dài 65 giây |
| `nhạc #0002 ai` | AI tạo nhạc |
| `nhạc #0002 …` *(job đã xong)* | Mở lại job để đổi nhạc: giữ giọng đọc + ảnh, cắt nhạc mới, gửi lại contact sheet → duyệt → render lại + cập nhật caption |
| `giữ nhạc cũ #0002` (hoặc `hủy nhạc #0002`, nút **↩️ Giữ nhạc cũ**) | Đổi ý **trước khi bấm duyệt**: trả lại nhạc cũ, job về "xong" với video cũ, không render lại |
| *(gửi file nhạc)* | 📎 → File: lưu vào thư viện; nếu có job đang chọn nhạc hoặc đang duyệt contact sheet thì gửi lại danh sách với bài mới là số 1 |
| `resume #0002` | Chạy tiếp job đang tạm dừng (hết quota, lỗi, hoặc job tạo bằng `new_job.sh` trong chat) |
| `tạm dừng #0002` | Dừng job **ngay** (web UI: nút *Tạm dừng job*): bước đang chạy bỏ dở — lượt gọi model đang chờ bị bỏ, `assets.sh` / `render.sh` bị dừng — runner làm job khác. `resume #0002` làm lại bước đó. Khác *Tạm dừng series*: cái đó chỉ chặn tập sau, tập đang làm vẫn chạy xong |
| `cancel #0002` | Hủy **cả** job (không dùng để hủy đổi nhạc). Bot **hỏi lại**: bấm **🛑 Có, hủy job** hoặc gõ `cancel #0002 ok` |
| `quota` | Hôm nay đã bắt đầu bao nhiêu video (+ số job đang chờ chạy) trên giới hạn `STUDIO_MAX_VIDEOS_PER_DAY` trong `.env` (trống = không giới hạn), đã gửi bao nhiêu tin push |
| `series <chủ đề> \| <số tập> \| <đối tượng> \| <giây>` | Series nhiều tập (docs/SERIES-PLAN.md): tự duyệt các tập; lập kế hoạch xong bot gửi danh sách tập + nút **Duyệt & chạy** / **Hủy series**. `series` = danh sách series |
| `help` | Hướng dẫn |

### Gợi ý lệnh tiếp theo (không cần nhớ lệnh)

Mọi tin bot gửi hoặc trả lời đều kèm **nút gợi ý** phía trên bàn phím (LINE quick reply) theo đúng bước đang ở, luôn có cách **quay lại / hủy**. Tin trả lời còn có dòng `👉 Gõ tiếp: …` (vì LINE trên máy tính không hiện nút gợi ý).

| Đang ở | Nút gợi ý |
|---|---|
| Chọn góc video | Chọn a1 · a2 · a3 · 🛑 Hủy job |
| Chọn nhạc | 🤖 AI tạo nhạc · 🎵 Bài 1/2/3 · 🔄 Danh sách nhạc · 🛑 Hủy job (video đã xong: ↩️ Giữ nhạc cũ) |
| Duyệt contact sheet | ✅ Duyệt → render · 🎵 Đổi nhạc · 🛑 Hủy job (video đã xong: ↩️ Giữ nhạc cũ) |
| Đang chạy / chờ chạy | 📊 Tiến độ · 🎵 Chọn nhạc trước · 🛑 Hủy job |
| Chờ agent (chế độ chat) | 📊 Tiến độ · 🛑 Hủy job |
| Tạm dừng / lỗi | ▶️ Chạy tiếp · 📊 Tiến độ · 🛑 Hủy job |
| Đã xong | 🎵 Đổi nhạc · 📊 Tiến độ · 📋 Danh sách job · ❓ Hướng dẫn |
| Hỏi xác nhận hủy | 🛑 Có, hủy job · Không |

## Bot sẽ nhắn gì

1. **📥 Đã nhận job #0002** (reply, miễn phí).
2. **🎬 Chọn góc video:** 3 nút. Bấm 1 nút để chọn góc.
3. **🎵 Chọn nhạc nền:** nút **🤖 AI tạo nhạc** / **🎵 Bài 1 (gợi ý)**…, mỗi bài ghi độ dài và đoạn gợi ý cắt (vd `0:11 → 1:16 (65s) — đoạn đều và sôi động nhất`), kèm tin âm thanh nghe thử 20s đoạn đó.
   - Muốn tự chọn đoạn: gõ `nhạc #0002 1 0:45 65`.
   - **Gửi nhạc mới ngay trong LINE:** bấm 📎 → **File**, chọn mp3/m4a/wav/aac/flac/ogg (≤ 50 MB). Bot lưu vào thư viện chung `library/music/`, trả lời `🎵 Đã lưu "ten_bai.mp3" (2:07)…` và gửi lại danh sách, bài vừa gửi là **số 1** (kèm gợi ý cắt + nghe thử). Gửi tin ghi âm/âm thanh cũng được (lưu thành `line_<ngày giờ>.m4a`).
   - Thư viện chung: `library/music/` (bài mới nhất đứng đầu; đổi bằng `music.library_dir`). Chép tay vào thư mục rồi gõ `nhạc #0002` cũng được.
   - Không chọn trong 5 phút (`line.music_choice_timeout_s`) → AI tạo nhạc.
   - Chọn trước cũng được: gõ `nhạc #0002 …` khi job còn đang viết script, bot sẽ không hỏi lại.
4. **🖼️ Đang tạo giọng đọc, ảnh, nhạc…** Có thể mất khoảng 1 giờ, máy tự chạy.
5. **Contact sheet** kèm nút **Duyệt → render**, dòng nhạc đã chọn và **30s nghe thử nhạc đã cắt**. Muốn đổi nhạc lúc này: `nhạc #0002 2 0:30` hoặc `nhạc #0002 ai` → bot cắt lại rồi gửi lại contact sheet.
6. **✅ Hoàn thành:** video, đường dẫn `final.mp4`, link xem nhanh còn hạn 24h, và nhắc bật nhãn AI và điền nguồn nhạc.

**Khi tắt hoặc bật studio** (chỉ gửi nếu có job đang dở; tắt được bằng `line.notify_lifecycle: false`):
- **Ctrl+C `dev.sh`:** bot nhắn `🔌 Studio tạm tắt. Job đang dở: • #0002 · assets (ảnh 4/11) · đang chạy …`. Gateway được tắt êm trước rồi mới dừng các tiến trình khác, để kịp gửi tin này.
- **Bật lại `dev.sh`:** bot nhắn `🟢 Studio đã bật lại. Đang chạy tiếp: #0002 …`.
- **Máy sleep, mất điện, mất mạng:** không gửi được tin "tắt". Lần bật lại sau đó sẽ có tin 🟢.

Nếu có sự cố, bot nhắn **⚠️ tạm dừng** (hết quota: tự chạy tiếp khi quota được làm mới, hoặc 08:00 sáng hôm sau), hoặc **❌ lỗi** (kèm lý do và lệnh `resume`).

## Xử lý sự cố

| Hiện tượng | Cách xử lý |
|---|---|
| Verify trên LINE lỗi | Đã chạy `./scripts/dev.sh` chưa? Mở http://127.0.0.1:4040 để xem request |
| Nhắn mà bot không trả lời | Xem `projects/gateway.log`. Kiểm tra `LINE_OWNER_USER_ID` đúng chưa: bot bỏ qua người khác |
| `🔑 … chưa đăng nhập` | Chạy `claude auth login` trên máy, rồi nhắn `resume #id` |
| Máy sleep hoặc tắt giữa chừng | Bật lại `./scripts/dev.sh`. Job đang chạy dở sẽ tự chạy tiếp từ checkpoint |
| Muốn xem job ở máy | `./scripts/job.sh` hoặc `./scripts/job.sh 0002` |

> **Lưu ý:** gateway đã có test tự động (webhook giả lập, cả luồng với Claude giả, hết quota, hết phiên đăng nhập) và đã chạy được ở máy local. Chưa test với LINE thật, vì `.env` chưa có key và Claude CLI trên máy đang hết phiên đăng nhập.
