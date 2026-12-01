# Bảng lệnh: ví dụ đầy đủ

Mọi lệnh chạy trong thư mục dự án:
- **macOS:** `cd ~/ai-workspace/projects/AI-film-studio`
- **WSL2:** mở tab **Ubuntu**, rồi chạy lệnh `cd` tương tự.

Lệnh nào cũng có `--help` để xem lại các cách dùng.

## Một video, từ đầu đến cuối

| # | Bước | Lệnh | Ai làm | Thời gian (M1) |
|---|---|---|---|---|
| 1 | Tạo job | `./scripts/new_job.sh "Đêm nay khi bạn ngủ, não bạn làm gì?"` | Bạn hoặc agent | vài giây |
| 2 | Research → proposal → script → scene plan | Trong chat: *"làm tiếp job 0002"* | Agent làm, bạn duyệt | 10–20 phút chat |
| 3 | Tạo asset (giọng đọc, ảnh, nhạc) | `./scripts/assets.sh 0002` | **Bạn chạy** | khoảng 5–7 phút × số ảnh |
| 4 | Render video | `./scripts/render.sh 0002` | **Bạn chạy** | 1–2 phút |
| 5 | Caption, hashtag | Trong chat: *"xong render 0002"* | Agent | vài phút |

Xem tiến độ bất cứ lúc nào: `./scripts/job.sh`.

> Chưa đăng nhập Claude và không muốn dùng LINE? Làm từng bước bằng model local: xem [mục 8](#8-không-qua-line-bằng-model-local-scriptsstagesh).
> Nhân vật cố định (cùng gương mặt mọi video), dataset và LoRA: xem [mục 9](#9-nhân-vật-cố-định-và-lora-scriptscharacter_sh).
> Làm bằng chuột trên trình duyệt: **Web UI** `http://127.0.0.1:8080/ui/` — xem [mục 10](#10-web-ui-http1270018080ui).

---

## 1. Tạo job: `scripts/new_job.sh`

```text
./scripts/new_job.sh "<chủ đề>" ["<đối tượng>"] [<độ dài giây>]
```

| Tham số | Bắt buộc | Mặc định khi bỏ trống | Đổi mặc định ở |
|---|---|---|---|
| `<chủ đề>` | ✅ | (không có, nếu bỏ trống thì script hỏi) | — |
| `<đối tượng>` | — | `Gen Z Việt Nam 18–25` | `jobs.default_audience` trong `config/studio.yaml` |
| `<độ dài giây>` | — | `60` | `video.default_duration_s` trong `config/studio.yaml` |

Ví dụ:

```bash
# Chỉ chủ đề → đối tượng "Gen Z Việt Nam 18–25", dài 60 giây
./scripts/new_job.sh "Đêm nay khi bạn ngủ, não bạn làm gì?"

# Chủ đề + đối tượng → dài 60 giây
./scripts/new_job.sh "Mẹo tiết kiệm lương" "Người mới đi làm 22–30 tuổi"

# Đủ 3 tham số
./scripts/new_job.sh "5 thói quen buổi sáng của người thành công" "Dân văn phòng 25–35" 45

# Không tham số → hỏi lần lượt (Enter = dùng mặc định)
./scripts/new_job.sh
```

Kết quả: tạo `projects/<số job>/brief.json` và in số job. Số job tự tăng: 0002, 0003…

Lệnh đầy đủ tương đương, dùng khi cần thêm `--goal` hoặc `--id`:

```bash
uv run python -m services.orchestrator.job new "Đêm nay khi bạn ngủ, não bạn làm gì?" \
  --audience "Gen Z Việt Nam 18–25" --duration 60 \
  --goal "Comment giờ đi ngủ và follow để xem phần 3" --id 0002
```

## 2. Xem tiến độ: `scripts/job.sh`

```bash
./scripts/job.sh              # bảng mọi job: tiến độ · bước hiện tại · ai làm · chủ đề
./scripts/job.sh 0002         # chi tiết 0002 + bước tiếp theo
./scripts/job.sh next 0002    # chỉ bước tiếp theo (skill + lệnh + checklist)
./scripts/job.sh qa 0002      # chấm script: cần ≥ 85/100 và 0 lỗi chặn
./scripts/job.sh fill 0002    # (agent dùng) tính lại thời gian script + cảnh
uv run python -m services.qa.link_check 0002   # kiểm link nguồn của research_brief.json (✘ chết · ? chưa xác nhận) → qa/research_links.json
```

Link nguồn **chết** (404 / 410 / tên miền không tồn tại) chặn kế hoạch series và bước Research như một lỗi QA; link
không xác nhận được (403 — nhiều trang chặn truy cập tự động —, timeout) chỉ là cảnh báo để người kiểm tay. Kịch bản
trượt QA vì research (link chết, lỗi `avoid` / `numbers` / `sources`) → bảng job đưa cách sửa **⭐ Làm lại từ bước
Research** (khi có link chết) hoặc **Viết lại kịch bản theo lỗi QA**.

## 3. Tạo asset: `scripts/assets.sh`

```bash
# Chạy tất cả bước còn thiếu: giọng đọc → ảnh AI → (stock) → nhạc
./scripts/assets.sh 0002

# Chỉ 1 bước: tts | images | stock | music
./scripts/assets.sh 0002 --only tts
./scripts/assets.sh 0002 --only images

# Làm lại 2 ảnh chưa ưng (s03, s07)
./scripts/assets.sh 0002 --only images --scenes s03,s07 --force

# chỉ vẽ một phần ảnh lần này (~5 phút/ảnh): s03,s04 nếu còn thiếu / đổi prompt + vẽ lại s01 dù đã khớp
./scripts/assets.sh 0002 --scenes s03,s04 --redo s01
# làm giọng + nhạc, chưa vẽ ảnh
./scripts/assets.sh 0002 --skip images

# Bước nhạc: chọn sẵn nguồn, không hỏi
./scripts/assets.sh 0002 --only music --music file   # nhạc có sẵn: chọn đoạn → nghe thử → cắt
./scripts/assets.sh 0002 --only music --music ai     # AI tạo (ACE-Step, lần đầu tải ~10 GB)

# Bỏ qua nhạc
./scripts/assets.sh 0002 --skip music

# đổi giọng cho riêng job này (đọc lại mọi đoạn); @default = về giọng của nhân vật / config
./scripts/assets.sh 0002 --only tts --voice "Mai Anh"
./scripts/assets.sh 0002 --only tts --voice @default
```

- **Bước nhạc** hỏi `1) AI` hay `2) nhạc có sẵn`. Không chọn trong **10 giây** thì dùng **1 (AI)**. Cấu hình ở `music.default_source` và `music.choice_timeout_s`.
- **Chạy lại an toàn:** cái gì đã có thì bỏ qua. Ctrl+C sẽ dừng hẳn mọi tiến trình con.
- **Log:** `projects/<job>/assets/run.log`.
- **Chỉ làm phần thiếu / đã đổi:** giọng đọc lại đoạn nào chưa có hoặc đổi chữ / giọng (hash trong `assets/voice/timings.json`); ảnh vẽ lại cảnh nào chưa có hoặc đổi prompt / seed / nhân vật (hash trong `assets/images/index.json`). `--force` = làm lại cả phần đã có.
- **Giọng nào đọc job:** giọng riêng của job (`projects/<job>/voice.json`) → giọng của nhân vật (`voice` trong `library/characters/<id>/character.json`, sửa ở trang *Nhân vật*) → `tts.voice` trong config. Engine (`tts.provider`) vẫn là của máy. Đổi giọng trên job đã có giọng: job đã phát hành mở bản nháp, giọng cũ giữ trong lịch sử bước, *Giọng · ảnh · nhạc* / Dựng / Render / Caption thành "chưa làm" (`services/media/voice_choice.py`).
- **Web UI:** bước *Giọng · ảnh · nhạc* có khung **Hiện tại** (đoạn giọng / cảnh ảnh nào có, thiếu, sẽ làm lại; nhạc đang dùng) và dòng *Bấm nút sẽ: …* (số đoạn, số ảnh, ~phút) theo phần chọn; ô *Giọng* chọn giọng cho riêng job (báo trước số đoạn đọc lại, hỏi lại khi phải làm lại các bước sau); chọn *Chỉ giọng đọc* / *Chỉ ảnh* thì ô nhạc ẩn, *Chỉ ảnh* / *Chỉ nhạc* thì ô giọng ẩn. Danh sách *Ảnh sẽ vẽ lần này*: mặc định tick cảnh chưa có / đổi prompt, bỏ tick để để dành lần sau, tick cảnh ✓ để vẽ lại; số ảnh + ~phút đổi theo tick. Bước *Cảnh* có nhãn ✓ khớp / ↻ sẽ làm lại / chưa có trên từng ảnh. Dữ liệu: `services/media/asset_status.py` (chỉ đọc). Đang chạy `assets.sh` (runner hoặc nút): khung **Đang tạo giọng · ảnh · nhạc** ở đầu bước — bước nào xong / đang chạy, giọng x/y đoạn, ảnh x/y (đang vẽ sXX, ~giây/ảnh, còn ~phút), đọc từ `assets/run.log`. Ước tính phút/ảnh lấy từ thời gian vẽ thật trên máy (`assets/images/timing-*.json`). Ảnh / contact sheet / giọng / video làm lại cùng tên vẫn hiện bản mới: link file có `?v=<giờ sửa file mới nhất>` và API trả `Cache-Control: no-cache`; khi job có tác vụ nền đang chạy, drawer tự tải lại 3 giây/lần tới khi xong (cả khi đã đóng cửa sổ nhật ký), không cần F5.
- **Tiếp theo:** xem `assets/contact_sheet.jpg` → `./scripts/stage.sh approve <job>` → `./scripts/render.sh <job>` (mục 5).

## 4. Cắt nhạc có sẵn: `scripts/music_cut.sh`

```bash
./scripts/music_cut.sh 0002                              # từ 0:00, dài bằng video
./scripts/music_cut.sh 0002 --from 0:45                  # bắt đầu từ phút 0:45
./scripts/music_cut.sh 0002 --from 1:10 --length 1:02    # từ 1:10, dài 1 phút 2 giây
./scripts/music_cut.sh 0002 --src ~/Downloads/lofi.mp3 --from 30s   # dùng file khác
./scripts/music_cut.sh 0002 --from 0:45 --no-play        # không phát thử
```

- **Cách ghi thời gian:** `90` · `1:30` · `1m30s` · `45s`.
- **File gốc được giữ** ở `assets/music/music_source.*`. Kết quả là `assets/music/music.wav`.
- **Bài ngắn hơn video** (vd bài 58s, video 70s): đoạn cắt **tự lặp lại**, mỗi chỗ nối mờ 2 giây (`--crossfade 3` để đổi), tới hết video + 3s rồi fade-out. Không muốn lặp: `--no-loop` (cuối video không có nhạc). Đoạn cắt dưới 8s không lặp. Áp dụng cho mọi cách chọn nhạc (UI, LINE, series *Thư viện*).

**Gợi ý nên cắt từ đâu, dài bao nhiêu** (đoạn to và đều nhất, bỏ qua intro im; độ dài = video + 4s):

```bash
./scripts/music_suggest.sh 0002                          # mọi bài trong thư viện
./scripts/music_suggest.sh 0002 --src ~/Downloads/lofi.mp3
```

Ví dụ kết quả: `1. music_source.mp3 (job 0001) · dài 2:07 · gợi ý 0:11 → 1:16 (65s)`, kèm sẵn lệnh `music_cut.sh` để chạy.
**Thư viện nhạc chung:** `library/music/` cho mọi job (bài anh/chị chép vào hoặc **gửi file qua LINE**, mới nhất đứng đầu). Đổi chỗ: `music.library_dir` trong `config/studio.yaml` hoặc `STUDIO_MUSIC_DIR`. File nhạc không commit.
Khi một job dùng bài nào, bài đó được **chép** vào `projects/<job>/assets/music/music_source.*` — job không phụ thuộc thư mục của job khác.
`./scripts/assets.sh <job>` (bước nhạc → "nhạc có sẵn") cũng liệt kê thư viện: gõ số bài, Enter để nhận đoạn gợi ý.

## 5. Render: `scripts/render.sh`

```bash
./scripts/render.sh 0002                # final.mp4 + QA tự động
./scripts/render.sh 0002 --preview 15   # chỉ 15 giây đầu → preview.mp4 (xem nhanh style)
```

- **Kết quả:**
  - `projects/<job>/final.mp4`
  - `render_report.json` (QA: 1080×1920 · thời lượng brief ±10%, 60s → 54–66s · −14 LUFS · true peak ≤ −1 dBTP
    · **không khung đen ≥ 0.5s** (đen thật, `pix_th` 0.02 — cảnh đêm rất tối không tính) **· không mất tiếng ≥ 1.5s** (trừ 1.5s cuối) · định dạng H.264 + yuv420p + AAC + faststart
    · ⚠ hình đứng yên > 3s ở cảnh ảnh — chỉ cảnh báo, thẻ chữ được đứng yên). Lỗi nào cũng ghi **giây + cảnh**, vd `12.0–13.0s (s04)`.
  - `qa/*.jpg` + **`qa/sheet.jpg`** (9 khung rải đều cả video; LINE gửi kèm khi video xong)
- **Soát lại một video đã render** (không render lại, ~5 giây cho video 60s):
  ```bash
  uv run python -m services.qa.video_qa 0002          # ✔ / ✘ / ⚠ từng mục + qa/sheet.jpg
  uv run python -m services.qa.video_qa 0002 --json
  ```
- **QA trượt vì khung đen / mất tiếng / định dạng:** bảng job (và LINE "cách sửa") có nút **Chấp nhận rủi ro**; gợi ý chỉ ra cảnh cần làm lại ảnh / giọng.
- **Video dài / ngắn quá so với brief** (truyện và hoạt hình rối): ba nút **Chấp nhận rủi ro** · **Đọc nhanh ×…** (atempo, 0 token) · **Viết lại kịch bản**.
  Hoạt hình: chấp nhận = mở bước Render; đọc nhanh = chạy lại Giọng nhân vật (không đọc TTS lại, chỉ đo + khớp miệng) → dựng → render.
- **Log:** `projects/<job>/build/render.log`.
- **Tiếp theo:** xem `final.mp4` → `./scripts/stage.sh approve <job>` → caption: `./scripts/stage.sh run <job>` (mục 8) hoặc trong chat *"xong render <job>"*.

## 4b. Hồ sơ kênh

Một file cho mỗi kênh: `library/channels/<id>/channel.json`. Kênh mặc định = `channel.default` trong `config/studio.yaml` nếu
kênh đó dùng được; không thì **kênh duy nhất đã lưu** (hết nháp). Chưa có kênh nào dùng được thì studio chạy như cũ.
Kênh là gốc của video và series ([docs/CHANNEL-PLAN.md](CHANNEL-PLAN.md)).

**Web UI:** menu **Sáng tạo → Kênh** (`#/channels`): *Thêm kênh* (mã + tên, có nội dung mẫu) → sửa hồ sơ → *Lưu*; *Xem prompt* = đúng đoạn
mỗi bước (Brief · Góc video · Kịch bản · Cảnh · Caption) nhận được.
- Trang của 1 kênh: **Tạo video cho kênh này** / **Tạo series cho kênh này**, danh sách series + video của kênh, **Đặt làm mặc định**.
  Mục *Điền sẵn khi tạo* (`defaults`): đối tượng ngắn, độ dài, nhân vật, nhạc nền, tự duyệt.
- Form **Tạo video** và **Series**: ô *Kênh* luôn ở đầu form (kênh nháp hiện nhưng khoá, kèm link sửa). Chọn kênh thì các ô trên
  được điền từ `defaults` của kênh; ô bạn đã sửa tay giữ nguyên. `#/create?channel=<id>` mở form với kênh đó; `#/series?channel=<id>` lọc series của kênh, thêm `&new=1` thì mở luôn form tạo.
- Danh sách **Video của tôi** có nhãn 📺 kênh + ô lọc kênh (`#/videos?channel=<id>`); thẻ series có nhãn kênh (🎞 = series).
- Đổi kênh: chi tiết video → dòng 📺 → *đổi*. Brief chưa xong thì đổi ngay. Brief đã xong thì hỏi lại, rồi Research → Caption làm lại
  (bản cũ giữ trong `versions/`, job chờ *Chạy tiếp*). Series: trang series → *đổi*. Các tập chưa làm theo kênh mới, tập đã có video giữ kênh cũ.

API: `GET/POST /api/channels` · `PUT /api/channels/<id>` · `PUT /api/channels/<id>/default` · `GET /api/channels/<id>/preview` ·
`channel` trong `POST /api/jobs` và `POST /api/series` · `PUT /api/jobs/<id>/channel {channel, redo}` · series action `set_channel` ·
lọc `GET /api/jobs?channel=<id>`, `GET /api/series?channel=<id>` · `GET /api/channels/<id>/learnings` ·
`GET /api/publish/accounts?channel=<id>` · `POST /api/publish/connect/<nền tảng> {channel, page_id}` · `POST /api/publish/disconnect/<nền tảng>?channel=<id>`.

**Tài khoản đăng bài theo kênh (P3):** trang Kênh → *Tài khoản đăng bài của kênh* → Kết nối YouTube / Facebook (điền Page ID
của kênh) / TikTok, dùng **cùng app** đã tạo ở docs/PUBLISH-SETUP.md. Video thuộc kênh đăng bằng tài khoản của kênh; nền tảng
kênh chưa kết nối riêng thì dùng tài khoản chung (Trạng thái → Tài khoản đăng bài). Hộp thoại Đăng bài ghi rõ “tài khoản của
kênh …”. Mỗi bài nhớ tài khoản đã đăng (`publish.json` → `account`): huỷ / đổi giờ / làm mới luôn dùng đúng tài khoản đó.
Quota YouTube vẫn tính chung (quota thuộc app). YouTube app ở chế độ Testing: thêm Gmail của kênh vào Test users;
TikTok sandbox: thêm tài khoản vào Target users.

```bash
uv run python -m services.catalog.channel init                 # tạo library/channels/main/channel.json mẫu (NHÁP) → mở ra sửa
uv run python -m services.catalog.channel ready                # sửa xong → áp dụng cho các job (bỏ "draft")
uv run python -m services.catalog.channel init --id congnghe   # kênh thứ hai
uv run python -m services.catalog.channel list
uv run python -m services.catalog.channel default tre-em       # đặt kênh mặc định (ghi channel.default, giữ comment trong config)
uv run python -m services.catalog.channel show --job 0002      # hồ sơ + đúng đoạn mỗi bước sáng tạo nhận được
```

| Trường | Dùng ở đâu |
|---|---|
| `audience` (1 người cụ thể), `voice.tone`, `voice.words_use` | prompt Brief · Góc · Kịch bản · Caption |
| `voice.words_never` | prompt + QA script và QA caption **cảnh báo** từng chữ |
| `voice.never_claim`, `voice.cta`, `notes` | prompt Góc · Kịch bản · Caption |
| `visual.look`, `visual.palette` | prompt Cảnh → `style_bible` (series tập ≥ 2 vẫn giữ style tập 1) |
| `tts_voice` | giọng đọc: job > nhân vật > **kênh** > config — chỉ với job **thuộc kênh rõ ràng** (`brief.channel` / series có kênh); job cũ không bị đọc lại |
| `hashtags` (tối đa 3, `#khongdau`) | prompt Caption + QA caption **bắt buộc** trên mọi dòng Hashtags |
| `defaults` (`audience`, `duration_s`, `character`, `music`/`music_track`, `auto_approve`) | điền sẵn form Tạo video / Series khi chọn kênh |

- Job thuộc kênh nào: `brief.channel` > series `settings.channel` (mọi tập của series) > kênh mặc định. Job **mới** tự ghi
  `brief.channel` = kênh mặc định (khi kênh đó đã có hồ sơ không phải nháp).
- Hồ sơ mới tạo (`init`, nút *Thêm kênh*) là **nháp** (`"draft": true`): không áp dụng cho job nào, không chọn được ở form tạo video,
  cho tới khi bấm *Lưu & áp dụng* trên UI hoặc chạy `channel ready`.
- Sửa `channel.json` có hiệu lực ngay cho bước tiếp theo (không cần chạy lại `./run.sh`); bước đã xong không tự làm lại.

## 5a. Phụ đề khớp từng từ (Whisper)

`./run.sh` tự cài khi thiếu (1 lần: faster-whisper ~150 MB + model `small` ≈ 480 MB vào `models/`). Sau đó bước **Dựng**
(runner, `render.sh`) tự nghe giọng đọc các đoạn có giọng mới và đặt mỗi dòng phụ đề đúng giây chữ được đọc.

```bash
uv run python -m services.media.align --status          # ✅ sẵn sàng / ✘ chưa có
uv run python -m services.media.align --install         # cài tay (giống ./run.sh)
uv run python -m services.media.align 0002              # nghe lại giọng job 0002 → assets/voice/words.json
uv run python -m services.media.align 0002 --force      # nghe lại mọi đoạn
```

- Chưa cài / lỗi / `STUDIO_ALIGN=0` → phụ đề dùng ước lượng theo âm tiết như trước (không bao giờ chặn render).
- Đoạn nào Whisper nghe khớp < 50% số âm tiết → đoạn đó giữ ước lượng. `edit_decisions.json` → `notes` ghi "khớp từng từ (Whisper) x/y đoạn".
- Model / thiết bị: `align.*` trong `config/studio.yaml` (`medium` chính xác hơn, ~1.5 GB). Bỏ qua lúc `./run.sh`: `STUDIO_SKIP_WHISPER=1 ./run.sh`.

## 5a2. Tiếng động chuyển cảnh

Bước **Dựng** tự đặt tiếng động ở chỗ cắt, **Render** trộn dưới giọng đọc (không cần lệnh riêng):

| Âm | Khi nào | Âm lượng mặc định |
|---|---|---|
| `whoosh` | sang đoạn mới (hook → curiosity → value…) | −20 dB |
| `swish` | đổi cảnh trong cùng đoạn | −26 dB |
| `pop` | thẻ số (text card) hiện ra — thay tiếng cắt ngay trước nó | −16 dB |

- Âm thanh do studio **tự tạo bằng ffmpeg** (`library/sfx/_builtin/`, không tải, không cần ghi nguồn). Muốn âm khác: bỏ
  `whoosh.*` / `swish.*` / `pop.*` vào `library/sfx/` (chỉ âm có giấy phép cho phép, CC0 là đơn giản nhất).
- Bật / tắt từng loại, khoảng cách tối thiểu, âm lượng: `sfx` trong `config/studio.yaml` → render lại.
- Video **không có nhạc nền** giờ xuất âm thanh **stereo** (trước đây mono) để trộn được tiếng động — nghe như cũ, file 2 kênh.
- `edit_decisions.json` → `sfx` (giây + loại) · `notes` ghi "Tiếng động: 8 whoosh · 3 swish · 5 pop". File đã dùng được chép vào
  `projects/<job>/assets/sfx/` để render lại sau vẫn giống.

```bash
uv run python -m services.media.sfx --list     # mỗi loại đang dùng file nào
uv run python -m services.media.sfx --make     # tạo lại âm có sẵn
```

## 5b. Chấm hook và vòng học

**Chấm hook trước khi đọc giọng** (bước Kịch bản tự làm; tự chạy để thử):

```bash
uv run python -m services.qa.hookscore --hook "Thức 24 tiếng, não bạn mất 10% khả năng ghi nhớ."
uv run python -m services.qa.hookscore hooks.txt      # mỗi dòng 1 hook → xếp hạng
uv run python -m services.qa.hookscore --job 0002     # hook + hook_options của script.json
```

- Điểm 0–100 = 0,6 × trung bình + 0,4 × tiêu chí yếu nhất (cụ thể · nói với bạn · tò mò · hệ quả · gọn). Dưới 50 → QA script cảnh báo (không chặn).
- Đây là luật kinh nghiệm trên chữ, không phải dự đoán lượt xem — số thật đến từ retention bên dưới.

**Vòng học: retention của video đã đăng → bài học cho video sau:**

```bash
uv run python -m services.catalog.retention 0002 ~/Downloads/retention.csv        # file xuất từ YouTube Studio
uv run python -m services.catalog.retention 0002 --points "0:100,3:68,10:52,30:40,58:31"   # đọc từ biểu đồ (TikTok, Reels…)
uv run python -m services.catalog.retention 0002 --note "comment hỏi phần 3 nhiều"          # chỉ ghi chú
```

- Lấy file YouTube: Studio → video → Analytics → Engagement → biểu đồ "Audience retention" → tải về (CSV).
- Cột đọc: "Audience retention" (% người xem còn ở lại). Cột "Relative audience retention" (so với video khác) không bao giờ dùng; file chỉ có cột đó thì bị từ chối. Tên cột đã dùng được in ra và lưu trong `qa/retention.json` (`columns`).
- In ra: % rời sau 3 giây · % mất khi hết hook · % xem tới cuối · các "vực" (rơi ≥ 6 điểm trong 2 giây) kèm **đoạn + câu đang nói** · 1 câu rút ra.
- Ghi `projects/<job>/qa/retention.json` và thêm 1 mục lên đầu file bài học (`--no-learn` để không ghi):
  job thuộc kênh → **`library/channels/<kênh>/learnings.md`**, không thuộc kênh nào → **`library/learnings.md`** (chung).
  Bước Góc / Kịch bản / Caption của video sau đọc bài học **của kênh nó trước**, rồi bài học chung (kênh khác không đọc).
  Xem trên UI: trang Kênh → *Bài học từ số liệu thật*.
- Ngưỡng: `learnings.hook_swipe_warn` (35%), `learnings.cliff_min` (6) trong `config/studio.yaml`.

## 5c. Kết quả máy đọc được (`--json`, `STUDIO_RESULT`)

**Mọi** lệnh `python -m studio…` / `gateway…` (pipeline, `job`, `stage` (stage.sh), `publish` (publish.sh), `channel`, `link_check`,
`schemas`, `platform`, `smoke`, `hookscore`, `retention`, `music_suggest`, `character_*`, `series_plan`, `agent_work`) báo kết quả
theo một khuôn chung (`libs/platform/result.py`). `assets.sh` / `render.sh` tự ghi lỗi của chính script (thiếu `scene_plan.json`,
thiếu `asset_manifest.json`, bước lỗi) — `studio_result_fail` trong `scripts/lib/env.sh`.

```bash
uv run python -m services.media.edit 0002 --json        # chữ cho người → stderr, đúng 1 dòng JSON → stdout
STUDIO_RESULT=/tmp/r.jsonl ./scripts/render.sh 0002   # mỗi công cụ render.sh chạy ghi 1 dòng vào file
```

```json
{"tool": "compose", "job": "0002", "ok": false, "rc": 2, "kind": "qa_failed",
 "message": "QA video chưa đạt: Thời lượng 54–66s: 70.10s", "wrote": ["final.mp4", "render_report.json"],
 "data": {"passed": false, "duration_s": 70.1, "failed_checks": ["…"]}, "warnings": [], "elapsed_s": 96.2}
```

- `kind` khi lỗi: `tool_error` (crash) · `missing_tool` (ffmpeg / model / venv) · `missing_input` (thiếu file của bước trước) ·
  `qa_failed` · `incomplete` (thiếu asset) · `user_input`.
- `message` khi lỗi: lý do công cụ tự ghi, nếu không thì **dòng `✘ …` cuối cùng** công cụ in ra; sai tham số (argparse) → `user_input`.
- `video_qa`, `hookscore`, `retention`, `publish` có `--json` riêng — muốn khuôn chung thì dùng `--json-result`.
- Không chạy qua `result.run`: `align_worker` (chạy trong venv Whisper) và `services.bff.serve` (server).
- Runner (LINE / UI) đặt `STUDIO_RESULT` cho mỗi lần chạy (`projects/<job>/{assets,build}/results/*.jsonl`) và báo **đúng bước + lý do**,
  vd `❌ … Lý do: images: ảnh s03 lỗi (mflux exit 1)` thay vì `assets.sh lỗi (exit 1)`. Tác vụ nền trên UI ghi lý do vào ghi chú của tác vụ.
  Công cụ không báo kết quả → runner dùng mã thoát như trước.

## 6. Kiểm tra môi trường và giọng đọc

```bash
./scripts/tts_test.sh --check-only                 # kiểm tra / tự cài ffmpeg, uv
./scripts/tts_test.sh                              # đọc thử VieNeu + ZeroTTS
./scripts/tts_test.sh --list-voices vieneu         # danh sách giọng
./scripts/tts_test.sh vieneu --voice "Hải Đăng"    # thử 1 giọng
./scripts/tts_test.sh vieneu --voice "Hải Đăng" --text-file cau.txt   # đọc câu của bạn
./scripts/tts_en.sh install                        # giọng tiếng Anh Kokoro-82M (ADR-0049): tải gói + model ~330 MB (người dùng chạy)
./scripts/tts_en.sh spike                          # đo 3 giọng Kokoro + VieNeu đọc tiếng Anh → projects/_tts_en/ (docs/spikes/en-tts.md)
docker compose exec gateway ./scripts/tts_en.sh install   # trong stack compose: vào volume duti-models (cần image mới có espeak-ng)
./scripts/wsl_check.sh                             # máy mới (WSL2/Linux): 10 mục, báo cáo PASS/FAIL
./scripts/wsl_check.sh --with-tts                  # thêm đọc thử VieNeu
make check                                         # chạy test + kiểm tra schema
make doctor                                        # nền tảng · ffmpeg · GPU · đường dẫn
```

## 7. LINE: `./run.sh` / `scripts/dev.sh` (P3)

`./run.sh` là lệnh 1 dòng bật studio: tự tạo `.env` từ `.env.example`, cài ffmpeg / uv / font (không hỏi mật khẩu sudo; cần sudo thì dừng và in lệnh), `uv sync`, rồi gọi `scripts/dev.sh`. Gateway nghe 2 cổng trên `127.0.0.1`: **8080** (UI + API, chỉ dùng trên máy) và **8081** (cổng public: chỉ webhook LINE, `/media`, `/healthz`, redirect TikTok — `line.public_port`). Không còn dùng ngrok.

**Public cho LINE bằng VS Code → Ports** (làm lại mỗi khi VS Code đổi địa chỉ, không cần chạy lại studio). **WSL2:** cửa sổ VS Code đang *kết nối WSL* (góc trái dưới ghi `WSL: Ubuntu`) chỉ chuyển cổng về Windows, **không có** *Port Visibility*. Mở **cửa sổ VS Code thường trên Windows** (File → New Window, không mở thư mục WSL) rồi làm các bước dưới ở cửa sổ đó — Windows gọi `127.0.0.1:8081` là tới WSL.

1. VS Code → tab **Ports** → **Forward a Port** → gõ **`127.0.0.1:8081`** (đăng nhập GitHub nếu được hỏi). Gõ `8081` trơn thì VS Code nối tới `localhost`, có thể đi IPv6 `::1` — WSL mirrored không thông đường đó → lúc được lúc 504.
2. Chuột phải dòng 8081 → **Port Visibility → Public** (LINE không đăng nhập GitHub được nên *Private* không nhận được).
3. Copy *Forwarded Address* (dạng `https://xxxx-8081.asse.devtunnels.ms`) → UI **Trạng thái → Địa chỉ public** → **Lưu**. Mặc định gateway tự đặt *Webhook URL* trên LINE (Messaging API) và nhờ LINE gọi thử; link video gửi qua LINE dùng địa chỉ mới ngay.
4. **Làm 1 lần trên LINE Developers** (thẻ Địa chỉ public có nút *Mở trang Messaging API* — trang của channel `line.channel_id` trong `config/studio.yaml`): **Webhook settings → bật Use webhook** (LINE không cho bật qua API), tắt *Auto-reply / Greeting* ở mục *Auto-reply messages*. Thẻ hiện LINE đang gọi URL nào và *Use webhook* Bật/Tắt (hỏi LINE qua Messaging API).

⚠ Chỉ public cổng **8081**. **Không** public cổng 8080: dev tunnel đổi `Host` thành `localhost` nên UI không phân biệt được với trình duyệt trên máy. Cổng 8081 không có UI/API (trả 404) nên public nó là an toàn. Địa chỉ lưu ở `projects/public_url.json`; `PUBLIC_URL` (hoặc `NGROK_DOMAIN` cũ) trong `.env` chỉ là giá trị mặc định khi chưa dán.

```bash
./run.sh                   # chuẩn bị môi trường + bật gateway: UI :8080 + cổng public :8081
./run.sh --no-tunnel        # chỉ cổng UI (không mở cổng public 8081)
./run.sh --check            # chỉ chuẩn bị môi trường + make check, không bật gateway
```

**Web UI**: khi gateway chạy, mở `http://127.0.0.1:8080/ui/` trên chính máy này (không mở được qua địa chỉ public) — xem [mục 10](#10-web-ui-http1270018080ui).

Bước sáng tạo tự chọn chế độ khi khởi động: Claude CLI đã đăng nhập → `claude`; chưa → `local` (gọi `~/local-ai-agent/chat.sh`, cần Ollama); không có → `chat`. Ép chọn: `STUDIO_CREATIVE_MODE=claude|local|chat ./run.sh`. Chi tiết: [P3-LINE.md](P3-LINE.md).

```bash
claude auth login            # 1 lần: runner cần Claude Code đã đăng nhập
./scripts/dev.sh             # gateway: UI :8080 + cổng public :8081 → nhận việc từ LINE OA (qua VS Code → Ports)
./scripts/dev.sh --no-tunnel # chỉ cổng UI, test local (http://127.0.0.1:8080/healthz)
```

Lệnh nhắn trên LINE (`video … | … | …`, `status`, `duyệt`, `sửa`, `nhạc`, `resume`, `cancel`, `quota`) xem ở [P3-LINE.md](P3-LINE.md#lệnh-trên-line).

## 8. Không qua LINE, bằng model local: `scripts/stage.sh`

Dùng khi Claude CLI chưa đăng nhập và muốn tự đi từng bước (hoặc debug một stage). Script gọi `~/local-ai-agent/chat.sh` (Ollama), tự ghi artifact, validate schema, chạy `job fill` + QA script rồi ghi checkpoint. Dùng chung code với chế độ `local` của gateway (`services/creative/local_agent.py`) nên lỗi và điểm QA giống nhau. **Không cần gateway, LINE hay địa chỉ public.**

**Điều kiện:** Ollama đang chạy: `cd ~/local-ai-agent && bash run.sh`.

```text
./scripts/stage.sh run <job> [stage] [--feedback "…"] [--auto] [--retries N] [--model qwen3:8b|api:<account_id>:<model>]
./scripts/stage.sh approve <job> [stage] [--angle a1|a2|a3]
```

| Tham số | Ý nghĩa |
|---|---|
| `run <job>` | Làm stage sáng tạo kế tiếp chưa xong (intake → research → proposal → script → scene_plan → package) |
| `run <job> <stage>` | Làm (lại) đúng stage đó |
| `--feedback "…"` | Góp ý bắt buộc làm theo khi làm lại |
| `--auto` | Stage có cổng duyệt: tự duyệt nếu QA đạt (mặc định dừng ở `awaiting_human`) |
| `--retries N` | Số lần gọi lại khi sai schema/QA (mặc định `line.local_max_retries` = 3) |
| `--reuse-log` | Không gọi model: đọc lại câu trả lời đã lưu ở `line/local_<stage>.log` (dùng khi lần trước bị loại vì lỗi parse, đỡ chờ vài phút) |
| `approve <job>` | Duyệt stage đang chờ duyệt (proposal: chọn góc bằng `--angle`, mặc định góc model đề xuất) |
| `character <job> <thư mục>` | Gắn nhân vật cố định (`library/characters/<tên>`) cho job: mọi cảnh có người là nhân vật đó |

### Ví dụ: job 0003 từ đầu đến cuối (từng lệnh)

Mỗi lệnh xong đều in `👉 Bước tiếp theo`; quên thì chạy `./scripts/job.sh 0003`.

**0. Bật Ollama** (cửa sổ riêng, 1 lần):
```bash
cd ~/local-ai-agent && bash run.sh
```

**1. Tạo job** (ép số 0003; không cần số cụ thể thì dùng `./scripts/new_job.sh "<chủ đề>"`):
```bash
uv run python -m services.orchestrator.job new "Thức trắng 1 đêm, não mất gì?" --audience "Gen Z Việt Nam 18–25" --duration 60 --id 0003
```

**1b. (Tuỳ chọn) Nhân vật cố định cho mọi cảnh** — dùng nhân vật trong `library/characters/` (xem [README nhân vật](../library/characters/an-kinh-den/README.md)). Làm **trước bước 5 (scene plan)**:
```bash
./scripts/stage.sh character 0003 library/characters/an-kinh-den
```
Mọi cảnh có người sẽ là nhân vật đó: scene plan bắt buộc ≥ 60% cảnh ảnh AI có nhân vật, mô tả được chép nguyên văn vào prompt; bước ảnh dùng cùng seed (và LoRA nếu đã train) — `assets.sh` in dòng `👤 Nhân vật An: N/M cảnh`. Tạo nhân vật mới, dataset và LoRA: xem [mục 9](#9-nhân-vật-cố-định-và-lora-scriptscharacter_sh).

**2. intake → research → proposal** (model local; chạy 3 lần, mỗi lần 1 stage):
```bash
./scripts/stage.sh run 0003
```

**3. Chọn góc** (xem `projects/0003/proposal.json`):
```bash
./scripts/stage.sh approve 0003 --angle a1
```

**4. Script** (model viết → tự chỉnh độ dài từng section → QA ≥ 85), xem `projects/0003/script.json` rồi duyệt:
```bash
./scripts/stage.sh run 0003
./scripts/stage.sh approve 0003
```

**5. Scene plan**, xem `projects/0003/scene_plan.json` rồi duyệt:
```bash
./scripts/stage.sh run 0003
./scripts/stage.sh approve 0003
```

**6. Giọng đọc, ảnh, nhạc** (**bạn chạy**, lâu nhất: ~5–7 phút/ảnh), xem `projects/0003/assets/contact_sheet.jpg` rồi duyệt:
```bash
./scripts/assets.sh 0003
./scripts/stage.sh approve 0003
```

**7. Render video** (**bạn chạy**, 1–2 phút; gồm cả bước edit). Xem thử 15s đầu trước nếu muốn:
```bash
./scripts/render.sh 0003 --preview 15
./scripts/render.sh 0003
```
Xem `projects/0003/final.mp4` (QA tự động in ✔/✘ ở cuối), ưng thì duyệt:
```bash
./scripts/stage.sh approve 0003
```

**8. Caption, hashtag** (model local) → `projects/0003/captions.md`:
```bash
./scripts/stage.sh run 0003
```
- **Caption gồm 2 phần:** model viết 6 mục sáng tạo (Tiêu đề, TikTok, Facebook Reels, YouTube Shorts, Mô tả YouTube, 5 CTA) theo lời thoại hiện tại; studio tự điền *Thông số* (render_report), *Checklist* (phần do AI tạo, nguồn nhạc / giấy phép, nguồn cần kiểm chứng) và *Nguồn nghiên cứu* (fact kịch bản dẫn) — `services/qa/captions.py`. QA caption (`qa/captions_review.json`, hiện ở bước Caption trên UI): số liệu đúng nghĩa (“xuống 30%” ≠ “giảm 30%”, giữ “nguy cơ”, “khuyến nghị”), không thêm số, 10 hashtag không dấu đọc được mỗi nền tảng, tiêu đề YouTube ≤ 60 ký tự có #Shorts, đủ 5 dòng mỗi mục — sai thì model được gọi lại để sửa.

| # | Bước | Lệnh | Ai làm |
|---|---|---|---|
| 1 | Tạo job | `uv run python -m services.orchestrator.job new … --id 0003` | Bạn |
| 1b | Nhân vật cố định (tuỳ chọn) | `./scripts/stage.sh character 0003 library/characters/an-kinh-den` | Bạn |
| 2 | intake → research → proposal | `./scripts/stage.sh run 0003` ×3 | Model local |
| 3 | Chọn góc | `./scripts/stage.sh approve 0003 --angle a1` | Bạn |
| 4 | Script | `stage.sh run 0003` → `stage.sh approve 0003` | Model + bạn duyệt |
| 5 | Scene plan | `stage.sh run 0003` → `stage.sh approve 0003` | Model + bạn duyệt |
| 6 | Asset | `./scripts/assets.sh 0003` → `stage.sh approve 0003` | **Bạn chạy** |
| 7 | **Render** | `./scripts/render.sh 0003` → `stage.sh approve 0003` | **Bạn chạy** |
| 8 | Caption | `./scripts/stage.sh run 0003` | Model local |

Làm lại một stage kèm góp ý: `./scripts/stage.sh run 0003 script --feedback "hook mạnh hơn"`. Xem tiến độ và bước tiếp theo: `./scripts/job.sh 0003`.

### Cần biết

- **`script` tự chỉnh độ dài từng section:** model nhỏ hay viết quá ngắn (job 0001: 123–164 âm tiết cho video 60s). Sau khi model viết script, các section quá ngắn/dài được gửi lại cho model **từng đoạn một** (prompt nhỏ, nhanh) với số từ cụ thể và câu cuối gây tò mò, rồi mới chấm QA. Muốn dùng lại script vừa viết mà không viết lại từ đầu: `./scripts/stage.sh run <job> script --reuse-log`.
- **Model nhỏ viết tiếng Việt và qua QA kém hơn Claude.** `script` có thể không đạt ngay: lệnh tự gọi lại kèm danh sách lỗi; hết lượt thì checkpoint ghi `failed` và in lệnh chạy lại.
- **Không có internet:** `research` chỉ dựa vào kiến thức của model (prompt bắt ghi rõ trong `caveats`). Đọc lại `research_brief.json` và nguồn trước khi duyệt proposal.
- **Model nhỏ hay suy luận dài:** prompt có dòng đầu `/no_think` (`line.local_prompt_prefix`) để Qwen3 trả lời thẳng; model khác thì đặt `""`. Phần suy luận (trước `</think>`) và lỗi tự ngắt dòng của `ollama run` được runner gỡ trước khi đọc file.
- **Câu trả lời gốc của model** lưu ở `projects/<job>/line/local_<stage>.log`: xem khi một stage ghi sai.
- Job tạo kiểu này **không** nằm trong hàng đợi gateway. Muốn giao nốt qua LINE thì nhắn `resume #0003` (gateway sẽ nhận job).
- `assets`, `edit`, `compose` luôn là script riêng (`assets.sh`, `render.sh`); `stage.sh run` ở các stage này chỉ in lại lệnh cần chạy.

## 9. Nhân vật cố định và LoRA: `scripts/character_*.sh`

Một nhân vật (ví dụ An) xuất hiện **cùng gương mặt** trong mọi video. Mọi bước dưới đây cũng làm được bằng nút ở Web UI → **Nhân vật** (mục 10). Mỗi nhân vật là một thư mục `library/characters/<tên>/` — chi tiết và mẹo: [README của An](../library/characters/an-kinh-den/README.md).

```text
prompt.txt ──character_preview──▶ ảnh mẫu (chọn 1 làm ref)
   ref ──character_lora dataset──▶ dataset/ (20 ảnh cùng mặt, khác bối cảnh) ──xem, xoá ảnh lệch──▶
   prepare ─▶ check ─▶ train (hàng giờ) ─▶ export ─▶ character.json có lora
   job: stage.sh character <job> <thư mục> ─▶ scene plan ─▶ assets.sh (mọi cảnh có nhân vật dùng LoRA)
```

### 9.1 Thư mục nhân vật

| File | Vai trò |
|---|---|
| `prompt.txt` | Prompt chân dung đầy đủ để tạo ảnh mẫu |
| `character.json` | `name`, `description` (chép vào prompt mọi cảnh, phải bắt đầu bằng `An, …`), `identity` (chỉ mặt + tóc, dùng khi tạo dataset), `ref` (ảnh mẫu đã ưng), `seed`, `strength` (0 = tắt image-to-image cho cảnh), sau khi train thêm `lora`, `lora_scale`, `trigger` |
| `dataset/` | Ảnh train + caption `.txt` (không commit) |
| `lora/` | `train.json`, log, checkpoint, `<trigger>.safetensors` (không commit) |

### 9.2 Ảnh mẫu → chọn `ref`

```bash
./scripts/character_preview.sh library/characters/an-kinh-den 4                       # chỉ từ prompt.txt
./scripts/character_preview.sh library/characters/an-kinh-den 4 --ref library/characters/an-kinh-den/asian-woman-24.jpg --strength 0.5
```

Ra `sample-seed<N>[-ref<S>].png`. Ưng ảnh nào thì ghi tên vào `"ref"` trong `character.json`. Model chỉ đọc chữ: ghi đường dẫn ảnh trong `prompt.txt` không có tác dụng, phải dùng `--ref`.

### 9.3 Tạo dataset (20 ảnh cùng gương mặt)

```bash
./scripts/character_lora.sh library/characters/an-kinh-den dataset --n 3                  # thử 3 ảnh trước
./scripts/character_lora.sh library/characters/an-kinh-den dataset                        # đủ 20 ảnh (ảnh đã có được bỏ qua)
./scripts/character_lora.sh library/characters/an-kinh-den dataset --only 4,13 --force    # làm lại vài ảnh
```

| Tham số | Ý nghĩa |
|---|---|
| `--n N` | Chỉ N cảnh đầu trong 20 cảnh soạn sẵn (`SHOTS` trong `services/media/character_dataset.py`) |
| `--only 4,13` | Chỉ các ảnh số này (kèm `--force` để làm lại) |
| `--force` | Làm lại kể cả ảnh đã có |
| `--extra-ref <ảnh>` | Thêm ảnh gốc làm tham chiếu (ví dụ `asian-woman-24.jpg`); mọi `ref_*` trong `dataset/` được dùng cùng lúc (tối đa 3) |
| `--quantize 8` | Giữ mặt tốt hơn 4-bit, tốn bộ nhớ hơn (4-bit đã dùng ~9 GB) |
| `--dry-run` | Chỉ in lệnh |

- Model: **FLUX.2 [klein] 4B edit** (4-bit, local; lần đầu tải vài GB), khoảng 5 phút/ảnh trên RTX 3050. Nó sửa ảnh `ref` thành cảnh mới (cận mặt / nửa người / toàn thân, nhiều bối cảnh, quần áo) và giữ gương mặt theo `identity`.
- Ra `dataset/shot_XX.png` + `shot_XX.txt` (`photo of anvn woman, <thứ thay đổi>`), kèm chính ảnh tham chiếu `ref_XX`. Log: `lora/dataset.log`.
- **Tự xử lý:** ảnh ra **đen** (lỗi NaN, log có `invalid value encountered in cast`) được thử lại với seed khác; chạy lại `dataset` cũng làm lại ảnh đen cũ. Ảnh cũ bị thay hẳn (trước đây mflux ghi thêm `shot_XX_1.png`).
- **Bắt buộc xem từng ảnh:** xoá ảnh lệch mặt (thành người khác, mất mái, mặt dài…) — xoá cả `.txt` cùng tên. Còn dưới 10 ảnh thì `train` từ chối chạy.
- Mặt bị đổi nhiều: viết `identity` chi tiết hơn (mặt tròn, mắt nâu to, mái thưa…), thêm `--extra-ref`, thử `--quantize 8`. Cách khác: tạo ảnh bằng Gemini (*"same woman, same face, now …"*) rồi chép vào `dataset/`.

### 9.4 Train LoRA

```bash
ollama stop qwen3:4b                                                    # giải phóng GPU trước (Web UI: nút Giải phóng VRAM)
./scripts/character_lora.sh library/characters/an-kinh-den prepare      # caption + lora/train.json (nhanh)
./scripts/character_lora.sh library/characters/an-kinh-den check        # mflux kiểm tra config (nhanh)
./scripts/character_lora.sh library/characters/an-kinh-den train        # RẤT LÂU (~24 giờ trên RTX 3050) — dừng rồi chạy lại = chạy tiếp; --fresh = từ đầu
./scripts/character_lora.sh library/characters/an-kinh-den export       # adapter mới nhất → lora/anvn.safetensors + character.json
```

- `prepare`: thêm trigger `anvn` vào đầu mọi caption (giữ caption đã viết), tạo `preview1/2.txt`, `lora/train.json` (Z-Image-Turbo 4-bit, rank 16, **384px, ~600 bước, checkpoint mỗi 25 bước**). In ước tính thời gian. Đổi: `prepare --steps 800 --res 512`.
- **Thời gian thật trên RTX 3050 6 GB:** 253 giây/bước ở 512px (model 6B phải tràn sang RAM). 600 bước ở 384px ≈ 24 giờ. Lần train đầu (1500 bước, checkpoint mỗi 250) dừng ở bước 249 sau 18 giờ và **mất hết** vì chưa tới lần lưu đầu — nay lưu mỗi 25 bước và `train` tự **chạy tiếp** từ checkpoint mới nhất.
- Ảnh vẽ thử: `lora/training_<ngày giờ>/preview/<số bước>_preview_image_preview1.png`. Ảnh `0000000_…` là model **chưa học** (không giống nhân vật là đúng); xem từ `0000300_…`.
- Chưa kiểm chứng train trên GPU 6 GB: hết bộ nhớ thì giảm `max_resolution` trong `lora/train.json` (384), hoặc train ở máy GPU ≥ 16 GB rồi chép `lora/anvn.safetensors` về.
- Sau `export`: thử `./scripts/character_preview.sh library/characters/an-kinh-den 7` (tự dùng LoRA). Ảnh "cứng"/lặp bố cục dataset → giảm `lora_scale` (0.7–0.8).

### 9.5 Dùng trong video

```bash
./scripts/stage.sh character <job> library/characters/an-kinh-den       # trước scene plan; đổi character.json thì chạy lại
./scripts/stage.sh run <job> scene_plan                                  # ≥ 60% cảnh ảnh AI có nhân vật
./scripts/assets.sh <job> --only images --force                          # 👤 Nhân vật An: N/M cảnh · seed · LoRA
```

Prompt mỗi cảnh được ghép **cảnh trước, nhân vật sau** (`Scene: … Subject: anvn woman, <description>`) để cảnh nào cũng khác bố cục. Chưa có LoRA: gương mặt chỉ *na ná* (cùng mô tả + seed). Không dùng `strength` > 0 cho cảnh: với ảnh selfie làm tham chiếu, mọi cảnh thành bản sao bức selfie.

**Job luôn đọc nhân vật từ thư viện:** khi tạo ảnh, `assets.sh` đọc lại `library/characters/<tên>/character.json` (không dùng bản chép cũ trong job) và ghi bản mới vào `projects/<job>/character.json` — log in `↻ Nhân vật An: lấy bản mới trong thư viện (…)`. Nhờ vậy sửa `strength`/mô tả hay export LoRA xong là job cũ cũng dùng luôn khi làm lại ảnh. Ngoại lệ: thư viện đổi **tên** nhân vật hoặc hỏng (thiếu file LoRA/ref) → dùng bản trong job.

## 10. Web UI: `http://127.0.0.1:8080/ui/`

Dashboard chạy trong gateway — làm mọi việc ở trên bằng chuột, không cần LINE hay terminal: các bước chạy lâu (`stage.sh run`, `assets.sh`, `render.sh`, đọc thử giọng, ảnh mẫu, dataset, train LoRA) là **nút bấm** chạy thành tác vụ nền. Mỗi nút có “lệnh tương đương” gấp gọn bên dưới cho ai thích terminal. Thiết kế và cấu trúc code: [UI-PLAN.md](UI-PLAN.md).

**Mở:** bật studio rồi mở link mà `./run.sh` in ra (cổng = `line.port`, mặc định 8080):
```bash
./run.sh --no-tunnel        # hoặc ./run.sh nếu cần cả LINE
```
Mở `http://127.0.0.1:8080/ui/` **trên chính máy chạy gateway** (WSL2: mở bằng trình duyệt Windows được).

| Trang | Dùng để |
|---|---|
| Bảng điều khiển | Video hôm nay / quota, đang chạy, **chờ bạn duyệt**, lỗi, GPU; việc chờ duyệt + video + sự kiện gần đây |
| Tạo video | Chủ đề, đối tượng, độ dài, **nhân vật cố định**, nhạc: **chọn bài trong thư viện** (mặc định khi thư viện có bài; nghe thử ngay; tới bước nhạc runner tự cắt đoạn hay nhất theo độ dài video thật) · hỏi khi tới bước nhạc · AI tạo, **giọng đọc** (trống = giọng của nhân vật / config), **🤖 Tự duyệt — ra video luôn**: runner tự chọn góc đề xuất, tự qua Kịch bản / Cảnh / Giọng · ảnh · nhạc / Render khi QA đạt, nhạc theo bài đã chọn hoặc config; checkpoint ghi `approved_by: auto` (bật / tắt sau ở drawer: nút *Tự duyệt*, đang chờ duyệt thì chạy tiếp ngay; file `projects/<job>/auto_approve.json`, `services/orchestrator/auto_approve.py`) → mở thẳng job mới |
| Nhân vật | **Thêm nhân vật** (tên, mô tả “<Tên>, …”, seed) → trang nhân vật: **Tạo ảnh mẫu** (seed, ảnh tham chiếu + mức bám) · tải ảnh có sẵn · **Đặt làm ref** · xoá ảnh (→ `.trash/`) · **Tạo dataset** / làm lại ảnh số … · xem & xoá ảnh dataset lệch mặt · tải ảnh vào dataset · LoRA **Chuẩn bị → Kiểm tra → Train** (hỏi xác nhận; gateway phải bật suốt lúc train, tắt rồi bấm lại = chạy tiếp) **→ Export** · sửa mô tả / identity / prompt.txt / seed / độ mạnh LoRA. Mỗi bước = lệnh mục 9 |
| Job lỗi / tạm dừng | Dòng trạng thái trên bảng job hiện **lỗi thật** thay cho mã (`qa_failed`…): từng điều kiện QA không đạt (render: `render_report.json`; bước khác: câu lỗi của runner, lưu ở sự kiện `failed`), kèm 💡 cách sửa — vd video dài: giọng đọc thật so với kịch bản ước, *Chạy tiếp chỉ render lại* → làm lại Kịch bản ngắn hơn / đổi giọng; hết quota → đổi model (`services/bff/api._failure`). **Cách sửa** (nút, `services/orchestrator/fixes.py`, cách nhanh nhất cho video tốt được ⭐ đề xuất): video dài / ngắn → *Chấp nhận rủi ro* (0 token, vài giây — ghi rõ nền tảng nào đăng được / KHÔNG đăng được theo `platforms.max_s` trong config: TikTok 10 phút, Facebook Reels 90s, YouTube Shorts 3 phút; hỏi xác nhận) · *Đọc nhanh ×f + render lại* (0 token, ~2 phút, `services.media.voice_speed`, ffmpeg atempo ≤ ×1.3) · *Viết lại kịch bản* (tốn token). Đổi nhạc không đổi độ dài video. **LINE:** tin ❌ lỗi kèm tin **🛠 Cách sửa** (cùng các cách, ⭐ đề xuất là nút đầu); *Chấp nhận rủi ro* hỏi thêm nút **Tôi chấp nhận**; gõ `cách sửa #0017` để nhận lại tin này |
| Chọn / đổi nhạc của 1 job | Bảng job → bước *Giọng · ảnh · nhạc* → **Nhạc nền → 🎵 Đổi nhạc**: mọi bài trong thư viện, nghe thử, độ dài so với video (*đủ dài* / *ngắn hơn ~Ns*), chọn bài là điền đoạn cắt gợi ý (sửa được *Từ* / *dài*) → **Dùng bài này**. Video đã làm: mở lại job, chỉ làm lại nhạc rồi dựng + render lại (`Runner._choose_music`, `pick: track`). *Tự chọn bài hợp nhất* giờ ưu tiên bài đủ dài cho video |
| Nhạc AI chạy quá lâu | Bảng job → bước *Giọng · ảnh · nhạc* → khung **Nhạc nền · AI đang tạo**: chọn bài trong thư viện (hoặc *Tự chọn bài hợp nhất*) → **Dừng nhạc AI → dùng nhạc thư viện**. Dừng đúng tiến trình ACE-Step của job (`services/orchestrator/orphans.stop_music`), giọng + ảnh giữ nguyên, runner làm lại riêng phần nhạc (`Runner._switch_music`, `assets/music/switch.json`). Chỉ hiện khi bước đang chạy và nhạc chọn là AI |
| Thanh trên cùng | **Code mới — chạy lại ./run.sh**: code / config đổi sau khi bật studio (gateway vẫn chạy bản cũ, tuỳ chọn mới trên trang bị bỏ qua — vd *Tự duyệt*). **Giao diện mới — tải lại trang** (bấm là tải lại): file `ui/` đổi sau khi mở tab — tab vẫn chạy màn hình cũ, nút / tuỳ chọn mới chưa hiện (`/api/status` `ui_version`). **LINE: chỉ gửi, không nhận**: chưa có địa chỉ public hoặc địa chỉ không trả lời (cổng 8081 chưa Public ở VS Code → Ports / VS Code đổi địa chỉ) — bot vẫn gửi tin nhưng bấm nút / trả lời trên LINE không tới máy; duyệt trên UI hoặc dán địa chỉ mới ở Trạng thái → Địa chỉ public |
| Series | **Series video** (S1, `docs/SERIES-PLAN.md`): engine *Agent chat* (không có model): series vẫn tạo được, ô *Tự duyệt các tập* tự bỏ tick; trang series có khung **💬 Lập kế hoạch bằng Agent chat** — *Chép prompt* rồi dán vào agent chat (Claude Code / Codex mở thư mục dự án): agent chạy `uv run python -m services.creative.series_plan S01 --print-prompt`, ghi câu trả lời vào `projects/_series/S01/plan_answer.md`, nộp bằng `--answer` (QA như model; chưa đạt → lỗi hiện trên trang, đề bài lần sau kèm lỗi + bản trước); agent không chạy được lệnh → *Hiện đề bài đầy đủ*, dán câu trả lời vào ô *Nộp kế hoạch*. *Đồng ý sửa theo đề xuất* không dùng được với Agent chat (nhờ agent sửa / sửa tay). **Chạy các tập bằng Agent chat:** duyệt kế hoạch xong, trang series có khung **💬 Làm các tập bằng Agent chat** — *Chép prompt*, dán 1 lần vào agent chat: agent lặp `uv run python -m services.orchestrator.agent_work S08` (job nào đang chờ agent, bước gì) → làm bước đó theo `/produce-video` → chờ / lặp; runner làm asset / render, bước có cổng duyệt thì agent dừng chờ bạn. Trang video của job đang chờ agent có khung **💬 Chờ agent chat làm bước …** với prompt riêng của job. Tạo tập, giao bước, nhận bước agent làm xong chạy ở luồng riêng (*agent lane*, 2 giây/lần) — không chờ runner đang bận job khác. **Loại series** — 📚 *Kiến thức có nguồn* (mặc định) hoặc 📖 *Truyện nhiều tập* (S5: model dựng nhân vật, bối cảnh, kết truyện + 3–6 diễn biến mỗi tập, tập kết bằng cliffhanger — tiết lộ / tình huống treo, không cần là câu hỏi; ô *Điều người xem muốn biết* tuỳ chọn; trang chi tiết hiện *Bối cảnh truyện* và ô *Diễn biến* mỗi tập thay cho fact; mỗi lưu ý của kế hoạch có *💡 Đề xuất* + nút **Đồng ý sửa theo đề xuất** (model chỉ sửa chỗ đó, xong duyệt lại; đề xuất đã đổi từ lúc bạn mở trang → 409, tải lại); **model dự phòng** (form tạo / *Engine & model → đổi* / Trạng thái): model chính lỗi 503 / quá tải / hết quota → tự chuyển sang dự phòng 1, 2 (`docs/ENGINE-PLAN.md` §11); provider lỗi (503, 429, quá tải) → chờ 30 s / 90 s rồi gọi lại (timeout thì không gọi lại — đổi model ngay), vẫn lỗi thì *🧠 Engine & model → đổi* (áp cho kế hoạch + tập chưa làm, ☑ lập lại kế hoạch ngay); tạo nhầm loại → nút *Đổi sang series truyện / kiến thức* khi chưa làm tập nào — kế hoạch cũ cất ở `versions/`, lập lại kế hoạch; kịch bản kể truyện, không số liệu / nguồn), chủ đề lớn (truyện: ý tưởng truyện), **Nhân vật & phác thảo** (tuỳ chọn, ≤ 12000 ký tự — model giữ đúng nhân vật / diễn biến bạn viết, chỉ tự nghĩ phần trống; gõ hoặc **📄 Chọn file .txt / .md / .docx** — chỉ đọc chữ điền vào ô, không lưu file; sửa lại ở trang chi tiết), số tập 3–10, độ dài, đối tượng, nhân vật, giọng, nhạc nền (config / AI / thư viện — mỗi tập tự chọn bài / 1 bài chung; trang chi tiết luôn hiện nguồn nhạc thật kèm nút *đổi*, áp dụng cho tập chưa làm), engine & model, ☑ Tự duyệt các tập, ☑ Duyệt kế hoạch → model lập **research chung + danh sách tập** (tác vụ nền `series_plan`, QA: không trùng câu hỏi / fact, open loop tập k = câu hỏi tập k+1, tập cuối không open loop). Trang chi tiết `#/series/S01`: sửa tiêu đề / câu hỏi / góc / fact / thứ tự, thêm / bớt tập, *Lưu & kiểm tra*, *Duyệt kế hoạch*, *Lập lại* (kèm góp ý), *Huỷ*. Ước tính thời gian / token từ các video đã làm. **Chạy (S2):** *Duyệt kế hoạch & chạy* → runner tạo tập 1 (1 video thường, research lấy từ research chung, cùng giọng / nhân vật / nhạc / model / tự duyệt), tập xong → tập sau; kịch bản có câu nhắc tập trước + open loop hỏi câu hỏi tập sau, caption "Phần k/N:" + hashtag series (QA chặn). **Tập lỗi → tự chạy lại** (mặc định 2 lần, chờ 1 phút mỗi lần, báo LINE; chỉnh ở form tạo hoặc nút *đổi* — 0–3 lần), vẫn lỗi thì *tạm dừng* (mặc định) hoặc *bỏ qua tập đó, chạy tập sau*; job bị bạn huỷ thì không tự chạy lại. Tạm dừng (báo LINE): bấm *Chạy tiếp* ở job đó (bước Render lỗi QA thì render lại) — series chuyển lại *Đang chạy* ngay khi job chạy lại, tập đó xong thì làm tập sau; hoặc *Bỏ qua tập lỗi*. Giọng đọc thật dài hơn ước tính → bước Dựng tự rút khoảng nghỉ giữa đoạn (0,25 → ≥ 0,08 giây) và đuôi (0,8 → ≥ 0,3 giây); ngắn hơn → kéo dài đuôi (giữ khung cuối, tới 2,5 giây) rồi khoảng nghỉ (tới 0,45 giây) — để video vừa thời lượng ±10 %. Tin LINE của job tạo trên UI / series gửi tới `LINE_OWNER_USER_ID`. **Theo dõi (S3):** khung *Các tập* (ảnh, Phần k/N, trạng thái, bước đang chạy, thời gian + token từng tập, bấm mở video), dòng tổng (x/N tập xong · máy … · token · còn ~…), *Sao chép caption cả bộ* (theo thứ tự đăng), *Xem ở Video của tôi* (`#/videos?series=S01`). Thẻ video có nhãn `📺 S01 · 2/5`; drawer job có dòng "Tập 2/5 của series … · trước #… · sau #…". LINE báo khi series tạm dừng và khi xong. **S4:** đang chạy vẫn sửa được kế hoạch của các tập **chưa tạo** (sửa, đổi thứ tự, thêm / bớt; tập đã làm khoá); sửa một tập đã xong (bản nháp) → cảnh báo nếu open loop / câu nhắc của tập kề lệch; **giới hạn token cả series** (form tạo, nút *đổi* — hết thì tạm dừng trước tập kế tiếp); LINE: `series <chủ đề> | <số tập>` (kế hoạch gửi về LINE kèm nút *Duyệt & chạy*), `series` = danh sách series. CLI: `uv run python -m services.creative.series_plan S01 [--feedback "…"]` · Agent chat: `… S01 --print-prompt` / `… S01 --answer <file | ->` |
| Làm hoạt hình 2D | **Hoạt hình rối** (`#/anim`, `docs/ANIMATION-PLAN.md` A6–A7).
<br>• **Sản xuất:** nhập chủ đề, bấm ảnh để chọn 2–4 nhân vật **đã duyệt** (nhân vật nháp / chưa có giọng bị làm mờ), *1 video* hoặc *series* (ô *Số tập* chỉ hiện khi chọn series), khổ 9:16 / 16:9, giây / tập, kênh (mặc định *Hoạt hình*), ☑ tự duyệt khi đạt QA → **Tạo**. Series mở trang series để lập kế hoạch. Danh sách tập hoạt hình hiện tiến độ, bước tiếp và *Xem + sửa*.
<br>• **Nhân vật:** bảng mẫu (bấm để xem lớn), *So với bảng gốc*, chọn giọng → *Nghe thử* (giọng đã có bản đọc thử thì phát ngay; chưa có thì đọc thử 1 câu bằng tác vụ `tts_try` rồi phát; đang phát thì cùng nút thành *Tạm dừng* → *Nghe tiếp*; đổi giọng hoặc nghe nhân vật khác thì giọng cũ dừng; giọng chọn mà chưa lưu được giữ khi tab tự làm mới) → *Lưu giọng*, *Duyệt* nhân vật nháp (cần giọng). Cột bảng thiết kế liệt kê ảnh trong thư mục PROMPT — chọn ngay trên app: **📁 Chọn thư mục** (duyệt thư mục trên máy: thư mục nhà, ổ C: ở WSL / ổ ngoài ở macOS; mỗi thư mục ghi số ảnh) → *Dùng thư mục này*, *Bỏ chọn* để về giá trị của config; lưu ở `config/studio.local.yaml` của máy (gitignore). Thứ tự: `STUDIO_PROMPT_DIR` trong `.env` (khi có thì app chỉ hiện, không đổi được) > chọn trên app > `anim.prompt_dir` của `config/studio.yaml`. Chỉ có ở profile `local` (`ops.machine`, ADR-0035); *Vẽ*: Claude chạy tác vụ nền `anim_character`, agent chat thì mở khung *chép đề bài → dán câu trả lời* (hoặc nhắn agent `vẽ nhân vật từ bảng <tên>`; ô trống bấm Nộp chỉ nhắc, không gửi; studio làm sạch, kiểm tra, ra nhân vật nháp).
<br>• **Phông:** 5 phông, mỗi phông xem ở khung dọc lẫn khung ngang.
<br>• **Xem + sửa một tập** (`#/anim/job/<id>`): trang dựng chạy ngay trong trình duyệt có giọng (▶ / ⏸, kéo thanh tua; ▶ ở từng câu để xem từ câu đó; chưa có nhạc nền).
<br>• Mỗi câu đổi được người nói, lời, phụ đề, mặt, tay, hành động → **Lưu câu đã sửa**: kịch bản + phân cảnh lưu cùng lúc (bản cũ vào `versions/`), các bước sau về "chưa làm". Chỉ đổi mặt / tay / hành động thì trang dựng lại ngay; đổi lời / người nói thì **Đọc giọng** (tác vụ `anim_voices`, chỉ câu đổi) rồi **Dựng + render** (`anim_render`), hoặc *Chạy tiếp job* để runner làm hết. |
| Video của tôi | Lưới video: tab trạng thái, tìm, phân trang, xem / tải / sao chép caption, **chọn nhiều** (tải, xoá). Mỗi thẻ: **⏱ thời gian** từ lúc tạo tới lúc xong (rê chuột: máy làm bao lâu, chờ duyệt / quota bao lâu) và **🔤 token model** (+ $ nếu Claude báo) — `projects/<job>/usage.jsonl` (`services/creative/usage.py`; job cũ: nhật ký `.logs/complete-calls.jsonl` của local-ai-agent); job đang ở bước Giọng · ảnh · nhạc: *ảnh 3/8 · còn ~4 phút* |
| Chi tiết job (bấm vào video) | **Tiến trình 9 bước bấm được** → chi tiết bước: trạng thái, ai làm (engine/model), nội dung (brief, research, góc video, kịch bản, cảnh, giọng · ảnh · nhạc, video + QA, caption), duyệt / chọn góc / góp ý ở bước đang chờ, công cụ của đúng bước đó (làm lại bằng model, nhân vật, tạo asset, render). Header: xem / tải video, caption, contact sheet, **Nhật ký**, Chạy tiếp / Giao cho runner / Huỷ / Xoá. Link thẳng tới bước: `#/videos/0001?step=script`. **Sửa tay kịch bản:** bước Kịch bản → *Sửa tay* (từng đoạn: lời đọc, phụ đề, chữ trên hình, nguồn; thêm / xoá / đổi thứ tự; đếm giây) → *Kiểm tra* (QA + ảnh hưởng) → *Lưu*. Chỉ sửa chữ (cùng các đoạn) thì giữ Cảnh + ảnh, giọng đọc chỉ làm lại đoạn đã đổi. **Sửa tay Brief / Research / Góc video / Caption:** nút *Sửa tay* ở bước đó (đổi Brief = làm lại từ Research; chọn / viết góc = duyệt luôn). *Lịch sử* → *So sánh* xem khác biệt với bản hiện tại. Link mở thẳng trình sửa: `#/videos/0001?step=script&edit=1`. **Sửa tay cảnh:** bước Cảnh → *Sửa tay* (loại cảnh, prompt cạnh ảnh hiện tại, góc máy, chuyển động, chữ nổi bật; thêm / xoá / đổi thứ tự; tỉ lệ ảnh AI) → chỉ vẽ lại cảnh đổi prompt / loại (~5 phút/ảnh); chỉ đổi chuyển động / mô tả thì giữ hết ảnh, chỉ render lại. **Bản phát hành / bản nháp:** job đã xong là *bản phát hành v1*; làm lại / sửa một bước → mở *bản nháp v2* (v1 vẫn xem / tải được), các bước sau thành "chưa làm" (bản cũ vào *Lịch sử* của bước); làm xong hết → **Duyệt & phát hành v2**, hoặc **Huỷ nháp** để về đúng v1. File: `projects/<job>/releases/v<n>/`, `versions/`, `release.json` |
| Hàng đợi & lịch sử | Thứ tự runner làm, mọi job, nhật ký lọc theo job |
| Kho giọng · Thư viện nhạc | **Kho giọng**: giọng đang dùng, **Đọc thử** (chọn engine + giọng, gõ câu riêng hoặc để trống = đoạn mẫu → nghe ở *Bản đọc thử*), **Danh sách giọng** theo engine (bấm *Lấy danh sách* lần đầu — tải model), **Dùng giọng này** (ghi `tts.voice` vào `config/studio.yaml`, giữ comment; áp dụng lần tạo giọng sau — job đã có giọng: *Công cụ → Phần: chỉ giọng đọc* + *làm lại*) · **Thư viện nhạc**: tải bài lên (kèm ghi chú nguồn), nghe, sửa ghi chú, xoá (→ `.trash/`), **Dùng cho job…** (gợi ý đoạn cắt, chỉnh bắt đầu/độ dài, nghe thử → cắt vào job, job đã có asset thì làm lại contact sheet) |
| Trạng thái & cấu hình | Runner, chế độ sáng tạo, LINE, Ollama (model đang nạp), GPU (VRAM); nút **Chạy test** · **Kiểm tra môi trường** · **Kiểm tra máy (đầy đủ)** · **Giải phóng VRAM** (= `ollama stop` mọi model); **Engine & model**: mặc định cho 6 bước sáng tạo + riêng từng bước (Claude sonnet/opus/haiku · Ollama · model API của local-ai-agent) → lưu `config/studio.yaml` → `creative`; `config/studio.yaml` (chỉ xem); **Tiến trình ngoài gateway** (`GET /api/orphans`, `POST /api/orphans/{pid}/stop`; pill đỏ trên thanh trên + thẻ ở trang này): assets.sh / render.sh / ACE-Step / mflux còn chạy sau khi gateway tắt (*mồ côi*) hoặc chạy tay — runner không chạy lại job đó (job `paused`, lý do `orphan_process`) và không khởi động tác vụ GPU khác; tiến trình tự xong → job **tự chạy tiếp** từ checkpoint; bạn bấm **Dừng** (TERM, 8 giây sau KILL) → job giữ `paused` (`orphan_stopped`), bấm *Chạy tiếp* ở trang video để làm lại bước đó  |

**Một video bằng UI:** Tạo video → (runner làm research, proposal) → trong job bấm **chọn góc** → (kịch bản, cảnh) → khi chờ contact sheet: xem tab *Giọng · ảnh · nhạc*, bấm **Duyệt → render** → (render, caption) → **Xem video** / **Tải** / **Sao chép caption**. Video chưa xong: card hiện thanh tiến độ, trang tự làm mới.

**Job làm trên máy — làm hết bằng nút** (panel job → khối *Công cụ* + banner *Bước tiếp theo*): *Chạy bằng model local* (chọn bước, góp ý, tự duyệt nếu QA đạt) · *Tạo giọng · ảnh · nhạc* (tất cả hoặc chỉ giọng / ảnh / nhạc; nhạc AI / theo config / bỏ qua; làm lại phần đã có) · *Render* / *Xem thử 15s* · chọn *Nhân vật*. Ảnh chưa ưng: tab **Cảnh** → tick cảnh → **Làm lại ảnh đã chọn**. Mỗi nút mở khung log; xong thì panel tự cập nhật. **Duyệt** (khối *Hành động*): Góc video → bấm thẻ góc; Kịch bản / Cảnh → **Duyệt** hoặc ghi góp ý → **Làm lại … bằng model local** ngay bên dưới; contact sheet → **Duyệt → render** (duyệt xong tự chạy render); video → **Duyệt Render**. Checkpoint ghi “duyệt qua UI” (hay “qua CLI” khi dùng `stage.sh approve`).

**Job giao qua LINE / UI vs job làm trên máy (`stage.sh`):** card ghi *LINE* hoặc *Local*. Job local duyệt/chọn góc được ngay trong UI; góp ý, đổi nhạc, huỷ cần runner → bấm **Giao cho runner** (= `resume #id` trên LINE) hoặc dùng lệnh UI gợi ý.

**Xoá** = chuyển thư mục job vào `projects/_trash/<id>-<ngày giờ>` (khôi phục: chuyển lại vào `projects/`). Số job không bao giờ dùng lại. Job đang chạy phải huỷ trước.

**Chọn engine & model:** Claude (`claude -p`, chọn được sonnet/opus/haiku) hoặc **Local-AI** = local-ai-agent: model Ollama của máy, hoặc model API (Gemini, OpenRouter, Groq… đã thêm ở tab API Providers của local-ai-agent). Thứ tự ưu tiên: lần chạy (nút *Chạy bằng model local* có ô model) > job (*Tạo video* / khối *Engine & model của job*) > *Trạng thái → Engine & model* (riêng bước > mặc định) > máy (`run.sh`). Model API cần gateway local-ai-agent: `cd ~/local-ai-agent && bash scripts/dev_ui.sh`. **Chọn / so sánh model từ local-ai-agent:** `http://127.0.0.1:8888` → tab **AI Film** (định tuyến 6 bước, chạy thử 1 bước với 2–3 model trên job mẫu mà không ghi vào job, nhật ký gọi theo model). Hết quota ngày / hết credit → job tạm dừng (`model_quota`), chạy tiếp lúc `limits.resume_time` hoặc gõ `resume`. Lệnh: `./scripts/stage.sh run <job> [bước] --model api:<account_id>:<model>`.

**Ai làm bước nào:** trang *Trạng thái → Ai làm bước nào* có bảng 9 bước. Các bước sáng tạo (Brief, Research, Góc video, Kịch bản, Cảnh, Caption) do **Claude** (`claude -p`, khi Claude CLI đã đăng nhập), **Model local** (Ollama qua `chat.sh`) hoặc **Agent chat** làm, theo chế độ runner chọn lúc bật `./run.sh`. Nút *Chạy bằng model local* luôn dùng model local. Giọng · ảnh · nhạc, Dựng, Render chạy bằng công cụ trên máy, không dùng AI chat. Trong mỗi job, dưới từng bước có nhãn: viền liền = đã làm thật bằng engine đó (ghi trong `projects/<job>/engines.json`), viền nét đứt = sẽ làm bằng engine đó. Bước làm trước khi có tính năng này không có ghi nhận.

**Giải phóng VRAM:** GPU 6 GB không chứa nổi model local (Ollama) cùng lúc với ảnh / giọng / train. Bấm **Giải phóng VRAM** (trang Trạng thái, hoặc nút nhỏ cạnh *Tạo giọng · ảnh · nhạc*, *Tạo ảnh mẫu*, *Tạo dataset*, *Train*, *Đọc thử*) trước các bước đó; model tự nạp lại khi bước sáng tạo cần. Nút từ chối khi model local đang chạy một bước (giải phóng lúc đó thì nó nạp lại ngay).

**Tác vụ nền:** mọi nút chạy việc lâu (kiểm tra máy, model local, tạo asset, render, cắt nhạc, đọc thử giọng, ảnh mẫu, dataset, train…) mở **khung log trực tiếp** có nút **Huỷ**; đóng khung thì tác vụ vẫn chạy — xem lại ở pill ⚙ trên cùng hoặc *Hàng đợi & lịch sử → Tác vụ nền*. Một tác vụ GPU một lúc (cái sau xếp hàng). Tác vụ đang chờ ghi rõ **ai giữ GPU** ("chờ GPU: job #0031 đang chạy bước script — model chạy trên máy (Ollama)" + link mở job; tác vụ khác; Lab; model của job đã dừng chưa trả lời xong; tiến trình ngoài gateway). Runner chạy bước sáng tạo bằng model Ollama trên máy cũng giữ GPU tới khi bước đó xong: muốn đọc thử ngay thì *Tạm dừng* job đó. Log: `projects/_tasks/<id>.log`. Tắt gateway thì tác vụ dừng theo.

**Phím tắt:** `Ctrl+K` tìm video (gõ `3` hoặc `#0003` để mở job 0003) · `Esc` đóng panel / hộp thoại. Nút ☀/🌙 đổi nền sáng/tối, nút ⟳ làm mới.

**Mở UI bằng IP trong mạng LAN** (điện thoại / máy khác cùng Wi-Fi, không qua tunnel):

1. `.env`: `STUDIO_LISTEN=0.0.0.0` (hoặc `line.listen` trong `config/studio.yaml`) + `STUDIO_REMOTE_PASSWORD` ≥ 12 ký tự → `./run.sh`.
   Cổng UI 8080 nghe mọi card mạng; cổng public 8081 (LINE) vẫn chỉ 127.0.0.1.
2. `./run.sh` in địa chỉ, vd `http://192.168.2.137:8080/ui` → mở trên điện thoại → đăng nhập bằng mật khẩu (trên chính máy chạy
   studio vẫn vào thẳng `http://127.0.0.1:8080/ui`).
3. **WSL2 chế độ NAT** (mặc định): máy khác chưa vào được — `./run.sh` in 2 cách làm trên Windows: **A)** `.wslconfig`
   `networkingMode=mirrored` + mở firewall Hyper-V (ổn định, nên dùng) · **B)** `netsh interface portproxy` + firewall (IP của WSL
   đổi sau khi khởi động lại → làm lại; Windows có thể thấy chính mình là "máy khác" và hỏi đăng nhập).
4. HTTP trong LAN không mã hoá (trang đăng nhập có nhắc): chỉ dùng ở mạng nhà; ngoài đường dùng địa chỉ https của tunnel.

**Mở UI từ máy / điện thoại khác** (tắt mặc định, `services/bff/remote.py`):

1. Thêm vào `.env` một dòng `STUDIO_REMOTE_PASSWORD=<mật khẩu ≥ 12 ký tự>` rồi chạy lại `./run.sh`.
2. VS Code → Ports → Forward `8080`, để **Private** (GitHub hỏi đăng nhập trước — lớp khoá thứ nhất).
3. Mở `https://<địa chỉ 8080>/ui` → trang **đăng nhập** của studio → nhập mật khẩu (lớp khoá thứ hai). Phiên giữ 12 giờ;
   đổi mật khẩu hoặc chạy lại studio là mọi máy từ xa phải đăng nhập lại. Sai 5 lần / 15 phút (hoặc 20 lần / giờ) → khoá tạm.
   Đăng xuất: `POST /remote/logout`. Không bao giờ dùng mật khẩu này ở nơi khác; cổng 8081 (LINE) không có UI.
4. **Mã TOTP (tuỳ chọn ở máy, bắt buộc ở bản hosting — PLAN G8.4):** `uv run python -m services.bff.remote totp-new` in
   `STUDIO_REMOTE_TOTP=…` + link `otpauth://` → quét / dán vào app xác thực, thêm dòng đó vào `.env` (hosting: secret store) rồi
   chạy lại. Từ đó đăng nhập cần thêm mã 6 số; mỗi mã dùng 1 lần. Bản hosting: thêm `STUDIO_SESSION_KEY` (≥ 32 ký tự) để phiên
   không mất khi khởi động lại. Chi tiết: `docs/SECURITY.md` §4.
**Web UI trên Vercel** (studio vẫn chạy trên máy; Vercel chỉ phục vụ giao diện và chuyển `/api` về máy qua tunnel):

1. `.env`: `STUDIO_REMOTE_PASSWORD` ≥ 12 ký tự, `STUDIO_REMOTE_TEST` tắt → `./run.sh`.
2. VS Code → Ports → cổng `8080` → **Public** (proxy của Vercel không đăng nhập GitHub được — khi đó chỉ còn mật khẩu studio chặn
   người lạ). Copy địa chỉ, dạng `https://xxxx-8080.asse.devtunnels.ms`.
3. `npx vercel login` rồi `./scripts/ui_deploy.sh --backend https://xxxx-8080.asse.devtunnels.ms --preview` (hoặc `--prod`).
4. Lần đầu: thêm `STUDIO_UI_ORIGINS=https://<tên-miền-vercel>` vào `.env` → `./run.sh` (không có thì gateway từ chối mọi nút bấm
   từ trang Vercel: "khác origin"). Mở `https://<tên-miền-vercel>/ui` → trang đăng nhập → mật khẩu.
5. Địa chỉ tunnel 8080 đổi → chạy lại bước 3 với `--backend` mới.

**App Duti mới (Expo) trên Vercel** — thay `ui_deploy.sh` từ PLAN U5 (ADR-0010 §4), cùng bước 1, 2, 4, 5 như trên:
`make app-web` (dựng `apps/app/dist`) rồi `./scripts/app_deploy.sh --backend https://xxxx-8080.asse.devtunnels.ms --preview`
(hoặc `--prod`; không tham số = chỉ dựng `dist/studio-app/` bằng `tools/app_vercel.py`). Mỗi trang của app một rewrite
(`/ui/videos/<id>` → trang `videos/[id]` dựng sẵn), game Duti Paint ở `/ui/duti_pain.html` (sandbox), `/api` + `/remote` qua
cùng proxy `deploy/vercel-ui/api/proxy.js`.

**Hoặc import repo trên vercel.com** (tự deploy mỗi lần push): *Add New → Project → Import* repo `ai-workspace` →
**Root Directory** = `projects/AI-film-studio` → *Environment Variables*: `STUDIO_BACKEND_URL` =
`https://xxxx-8080.asse.devtunnels.ms` → Deploy. `projects/AI-film-studio/vercel.json` (`builds`: `ui/` tĩnh +
`deploy/vercel-ui/api/proxy.js`) tắt việc Vercel tự nhận là app FastAPI; `.vercelignore` chỉ cho `ui/`, `deploy/vercel-ui/`,
`vercel.json` lên Vercel (không `.env`, không `projects/`, không gateway). Rồi bước 4 như trên. Giọng đọc AI của game không có
trong git → bản này dùng giọng trình duyệt. Địa chỉ tunnel đổi: sửa biến rồi *Redeploy*.

> Vercel báo *"[FASTAPI_ENTRYPOINT_NOT_FOUND] … add [tool.vercel] entrypoint"*: bản đã push chưa có `vercel.json` ở
> `projects/AI-film-studio/` — push bản mới rồi *Redeploy*. **Không** thêm entrypoint: gateway cần GPU, runner chạy nền, file
> job, không chạy trên Vercel.

Giới hạn: tải file lớn qua Vercel (nhạc, file phác thảo) bị giới hạn kích thước request của Vercel; video xem qua Vercel tính vào
băng thông của tài khoản Vercel. Không dùng `STUDIO_REMOTE_TEST` khi 8080 Public (script từ chối deploy).

4. **Chỉ để thử:** `STUDIO_REMOTE_TEST=true` trong `.env` → qua tunnel 8080 **không cần đăng nhập** (ai có link là điều khiển được studio — giữ tunnel Private). Topbar hiện pill đỏ *Từ xa: KHÔNG cần đăng nhập*, log gateway cảnh báo lúc bật. Chỉ áp dụng cho yêu cầu qua tunnel (tới gateway qua 127.0.0.1) — máy trong LAN (`STUDIO_LISTEN`) vẫn phải đăng nhập. Tắt: xoá dòng đó rồi chạy lại `./run.sh`.

**Bảo mật:** UI và `/api/*` chỉ có ở cổng 8080 — cổng public 8081 (VS Code → Ports) trả 404 cho mọi thứ trừ webhook LINE / `/media` / `/healthz` / redirect TikTok; request có `X-Forwarded-*` hoặc Host không phải localhost bị chặn 403; mọi lệnh cần cookie token mà `/api/session` đặt (SameSite=Strict). `/docs`, `/openapi.json` đã tắt. Key trong `.env` không bao giờ hiện trên UI. Token cố định (tuỳ chọn): `STUDIO_UI_TOKEN` trong `.env`.

| Sự cố | Cách xử lý |
|---|---|
| Trang trắng / không có màu | UI tải Tailwind + icon từ CDN → máy cần internet lần đầu |
| `404` khi mở `http://127.0.0.1:8080/` hoặc `/ui/` | Gateway đang chạy bản cũ → Ctrl+C rồi `./run.sh` lại (bản mới tự chuyển `/` sang `/ui/`) |
| `403 UI/API chỉ dùng trên máy local` | Đang mở qua địa chỉ public / IP khác → mở `127.0.0.1:8080` trên máy chạy gateway |
| Toast "Không mở được phiên làm việc" / `401` | Gateway vừa khởi động lại → tải lại trang (UI tự mở lại phiên) |
| Pill "Mất kết nối gateway" | Gateway tắt → `./run.sh` |

Test của UI: `uv run pytest -q tests/test_api.py tests/test_ui.py` (cần `node` cho phần JS; không có node thì phần đó tự bỏ qua).

## 11. Đăng bài: `scripts/publish.sh`

Cài app cho 3 nền tảng trước: [PUBLISH-SETUP.md](PUBLISH-SETUP.md). Kế hoạch: [PUBLISH-PLAN.md](PUBLISH-PLAN.md).

**Trên web UI** (cách chính):
0. Chưa có app: **Hệ thống → Hướng dẫn tạo app đăng bài** — hướng dẫn từng bước, máy còn thiếu gì, giá trị cần dán (nút Chép), tải `site.zip` + icon.
1. *Trạng thái & cấu hình* → **Tài khoản đăng bài** → **Kết nối** từng nền tảng (mở tab đăng nhập; xong tab tự báo, thẻ
   hiện tên kênh / Page / tài khoản). TikTok cần địa chỉ public (Trạng thái → Địa chỉ public); địa chỉ đổi thì thêm Redirect URI mới ở TikTok Login Kit.
2. *Video của tôi* → nút **Đăng** trên thẻ video (hoặc **Đăng bài** trên bảng job) → chọn nền tảng, caption, quyền xem,
   hẹn giờ, sửa chữ nếu muốn → tick checklist → **Đăng** → xác nhận. Việc đăng chạy nền (tác vụ `publish`), xong hiện
   trạng thái + link ở mục *Đã đăng* của hộp thoại; **Làm mới trạng thái** để hỏi lại nền tảng.
3. **Hẹn giờ:** trong hộp thoại chọn **Hẹn giờ đăng** → gõ giờ (`26/11 19:00`, `19h`, `mai 8h`, `tối nay 9h`… rồi Enter),
   hoặc chọn ngày + giờ trên lịch (nút **Lịch**), hoặc bấm một mốc (*Sau 1 giờ*, *Tối nay 19:00*, *Sáng mai 08:00*…).
   Sớm nhất 15 phút sau bây giờ. YouTube / Facebook giữ lịch hộ (máy tắt vẫn đăng); **TikTok: studio tự đăng đúng giờ — máy
   và `./run.sh` phải đang bật**, trễ quá 1 giờ thì không đăng mà báo lỡ giờ. Bài đang hẹn có **đổi giờ** (YouTube, TikTok)
   và **huỷ hẹn** ở mục *Đã đăng*.

4. **Series tự đăng:** trang *Series* → mở series → khung **Lịch đăng** → *bật tự đăng…*: chọn nền tảng, cách nhau
   (mặc định 3 giờ), lên lịch *khi cả series xong* hoặc *xong tập nào lên lịch tập đó*, danh sách phát YouTube, giờ tập 1
   (trống = 30 phút sau khi bắt đầu, tròn giờ) → tick ô cho phép → **Bật tự đăng**. Studio tự hẹn từng tập đúng thứ tự
   (YouTube công khai đúng giờ, cùng 1 danh sách phát, link phần trước / tiếp; Facebook hẹn giờ; TikTok studio tự đẩy đúng
   giờ). Tập nào lỗi / chưa đạt kiểm tra → **dừng**, bảng ghi lý do: *thử lại* hoặc *bỏ qua* tập đó, **Tiếp tục**,
   **Dừng tự đăng**, **Huỷ các lịch chưa phát**.
5. **Tự đăng chọn lúc tạo (ADR-0036):** form *Tạo video* / *Tạo hoạt hình* có ô **📤 Tự đăng lên kênh khi xong** — chọn
   nền tảng, quyền xem YouTube, đăng ngay hoặc hẹn giờ. Video xong → báo LINE; mở trang video (hoặc *Xem + sửa* tập hoạt
   hình) → khung **📤 Tự đăng** → xem video rồi bấm **Duyệt & đăng**: trong ≤ 30 giây studio kiểm tra như hộp Đăng bài
   (checklist coi như đã đồng ý) rồi đăng, caption số 1. Không đạt → khung ghi lý do, mở Đăng bài xử lý tay. *Tắt tự đăng*
   bất cứ lúc nào trước khi đăng. Video ngang 16:9 bị chặn ở bước kiểm tra (chỉ nhận 1080×1920). Form *Tạo series* (và series
   hoạt hình) có ô **Tự đăng các tập** = đúng cài đặt *Lịch đăng* ở mục 4, bật ngay sau khi tạo series (không cần duyệt từng tập).

**Trên terminal:**

| Lệnh | Làm gì |
|---|---|
| `./scripts/publish.sh accounts` | Mỗi nền tảng: đủ mã app trong `.env` chưa, đã kết nối kênh nào (không in giá trị) |
| `./scripts/publish.sh connect youtube` | Đăng nhập Google 1 lần → refresh token ghi vào `.env`. In link → mở trình duyệt → Cho phép. WSL2: trình duyệt không mở được `127.0.0.1` thì chép địa chỉ trên thanh địa chỉ dán vào terminal |
| `./scripts/publish.sh connect facebook` · `connect tiktok` | Như trên, nhưng cần gateway đang chạy (`./run.sh`): Facebook / TikTok gửi về địa chỉ của gateway |
| `./scripts/publish.sh disconnect youtube` | Gỡ quyền (YouTube, TikTok) + xoá token khỏi `.env`. Facebook: chỉ xoá token, gỡ app tay |
| `… accounts --channel tre-em` · `connect youtube --channel tre-em` · `connect facebook --channel tre-em --page-id 123…` · `disconnect … --channel tre-em` | Tài khoản **riêng của kênh** (cùng app). Video thuộc kênh đăng bằng tài khoản này; nền tảng kênh chưa kết nối riêng thì dùng tài khoản chung |
| `./scripts/publish.sh 0001 --dry-run` | Kiểm tra + xem trước cả 3 nền tảng, không gọi mạng |
| `./scripts/publish.sh post 0001 --to youtube,facebook,tiktok --confirm-checklist` | **Đăng thật** (YouTube riêng tư theo `publish.privacy.youtube`; TikTok vào hộp nháp). Hỏi lại `[y/N]` trước khi gửi |
| `… --caption 2` | Caption số 2 của `captions.md` |
| `… --privacy youtube=public` | Quyền xem YouTube: `private` (mặc định) · `unlisted` · `public` |
| `… --at 2026-11-26T19:00:00+07:00` | Hẹn giờ (YouTube: riêng tư tới giờ rồi tự công khai) |
| `… --edit sua.json` | Sửa tay trước khi đăng: `{"youtube": {"title": "…", "text": "…"}}` |
| `… --again` | Đăng lại dù bản phát hành này đã lên nền tảng đó |
| `… --yes` | Không hỏi lại (chỉ dùng khi đã xác nhận ở nơi khác) |
| `./scripts/publish.sh status 0001 --refresh` | Các lần đăng của job + hỏi lại nền tảng: đang xử lý → đã đăng / hẹn giờ / hộp nháp TikTok / lỗi. Gateway cũng tự hỏi lại bài *đang xử lý* (1 phút / lần trong giờ đầu, rồi 10 phút, 1 giờ; tới 3 ngày) và bản nháp TikTok trong hộp thư (30 phút / lần, 7 ngày); hộp thoại Đăng bài đang mở thì hỏi 30 giây / lần |
| `./scripts/publish.sh playlists` | Danh sách phát của kênh YouTube (mã + tên + số video) |
| `./scripts/publish.sh post 0001 --to youtube --thumbnail s02 --playlist PLxxxx --confirm-checklist` | YouTube: hình thu nhỏ = ảnh cảnh `s02` (mặc định `publish.youtube.thumbnail: s01`; `none` = để YouTube chọn khung) · thêm vào danh sách phát có sẵn. Tạo danh sách mới: hộp thoại Đăng bài (*+ Tạo danh sách phát mới…*) hoặc `--edit` với `{"youtube": {"playlist_new": "Tên"}}`. Lỗi đặt ảnh / danh sách không làm hỏng bài: ghi ở ghi chú của bài |
| `./scripts/publish.sh schedule 0001 p1a2b3c4d --at 2026-11-27T20:00` | Đổi giờ một bài đang hẹn (mã bài xem ở `status`). `--cancel` = huỷ hẹn (YouTube: video ở lại riêng tư · Facebook: xoá Reel hẹn giờ · TikTok: rút khỏi hàng chờ) |
| `./scripts/publish.sh post-due 0001 p1a2b3c4d` | Bài TikTok đang hẹn: đăng ngay (gateway tự gọi đúng giờ) |
| `./scripts/publish.sh series-post S01 2` | Series tự đăng: lên lịch tập 2 ngay (gateway tự gọi khi tới lượt) |

- Đăng **bản phát hành hiện tại** của job. Job đang có bản nháp thì vẫn đăng bản phát hành (`releases/v<n>/`).
- **Đứt giữa chừng** (Ctrl+C, mất mạng, tắt máy): chạy lại đúng lệnh → tải tiếp từ chỗ dừng, không tạo bài thứ hai.
- Mã thoát: `0` xong · `1` còn mục chặn / đăng lỗi · `2` sai tham số / chưa hỗ trợ · `3` trả lời "không" / dừng giữa chừng.
- Quota YouTube: studio ghi số đơn vị đã dùng theo ngày giờ Thái Bình Dương (`projects/_publish/quota.json`), hết thì chặn
  tới khi reset (~14–15h giờ Việt Nam).
- TikTok mặc định `publish.tiktok.mode: inbox`: video vào hộp nháp, caption phải chép rồi dán trong app.
- Nhạc nền là **file có sẵn** (thư viện / tự tải lên): phải ghi nguồn trước khi đăng — khung **Nguồn nhạc nền** trong hộp thoại (nhạc do AI tạo, hoặc tác giả + giấy phép). Lưu một lần cho bài đó, video sau dùng cùng bài tự điền.

## 12. Game Duti Paint: giọng đọc AI `scripts/game_voice.sh`

Tab *Giải trí → Duti Paint* (`#/game`) chạy `apps/game/duti_pain.html` (địa chỉ vẫn `/ui/duti_pain.html`) trong sandbox. Game đọc chữ cái, chữ số bằng giọng đã tạo
sẵn bằng VieNeu (giọng `tts.voice`); câu chưa có giọng AI thì dùng giọng của trình duyệt (trên Windows / WSL thường không
có giọng Việt chuẩn). Chữ cái đứng riêng đọc theo **âm** như cô dạy lớp 1 ("B" → "bờ", "K" → "ca", "Y" → "i dài" — bảng
`LETTER_SOUND` trong `services/media/game_voice.py`); từ tiếng Anh ("Apple", "Two ducks") đọc bằng giọng tiếng Anh
Kokoro (`tts.en`, ADR-0049) rồi ghép với phần tiếng Việt trong cùng một file.

```bash
./scripts/game_voice.sh                      # đọc các câu chưa có (lần đầu ~108 câu, vài phút, dùng GPU) — hoặc nút “Tạo giọng đọc AI” ở tab game
./scripts/game_voice.sh --voice "Mai Anh"    # giọng khác (đọc lại mọi câu)
./scripts/game_voice.sh --force              # đọc lại tất cả
./scripts/game_voice.sh --list               # chỉ in các câu game đọc
```

- **Kết quả:** `apps/game/games/duti_pain/voice/*.mp3` + `manifest.js` (không commit). Xong thì tải lại trang game.
- **Câu vẫn đọc sai** (vd muốn "B" đọc là "bê"): ghi vào `apps/game/games/duti_pain/voice/say.json`
  `{"Chữ B! Bé hãy đọc theo cô: B!": "Chữ bê! Bé hãy đọc theo cô: bê!"}` rồi chạy lại — chỉ câu đó được đọc lại, VieNeu
  đọc đúng chữ đã ghi (không đổi chữ cái, không tách tiếng Anh).
- Sửa câu trong game (thêm màn, đổi lời): chạy lại lệnh, câu mới được đọc, file của câu cũ bị xoá.

**Đưa game lên Vercel** (trang tĩnh — chỉ game; studio vẫn chạy trên máy vì cần gateway, GPU, file job):

```bash
npx vercel login                        # lần đầu: đăng nhập tài khoản Vercel của bạn
./scripts/game_deploy.sh                # dựng dist/duti-paint/ (index.html + giọng AI + vercel.json), xem thử trên máy
./scripts/game_deploy.sh --preview      # deploy bản xem thử (link tạm)
./scripts/game_deploy.sh --prod         # deploy bản chính thức
```

- Lần deploy đầu Vercel tạo project `duti-paint`; liên kết lưu ở `dist/duti-paint/.vercel/` (giữ lại khi dựng lại, không commit).
- `deploy/vercel-game/vercel.json`: mp3 cache 1 năm (tên file theo hash nội dung), `index.html` + `manifest.js` luôn hỏi lại.
- Đổi giọng / sửa game: chạy `./scripts/game_voice.sh` rồi `./scripts/game_deploy.sh --prod` lại.

## 13. Tách beat: tab *Tách beat* · `scripts/beat.sh` ([BEAT-PLAN.md](BEAT-PLAN.md))

**Web UI:** menu *Sáng tạo → Tách beat* (`http://127.0.0.1:8080/ui/#/beat`). Lần đầu bấm **Cài công cụ tách beat**
(khoảng 3 GB, vài phút). Rồi tải file nhạc lên hoặc dán link YouTube → **Tách beat** → nghe *Bản gốc / Beat / Phần đã bỏ*,
tải mp3 / wav, hoặc **Đưa vào thư viện nhạc**. Lấy nhạc và tách chạy nền (cửa sổ nhật ký, khoá GPU chung với render).

```bash
./scripts/beat.sh install                                    # 1 lần: venv models/venvs/separator + model Demucs (+ yt-dlp)
./scripts/beat.sh status                                     # đã cài chưa
./scripts/beat.sh run "https://youtu.be/<mã video>"          # thêm + lấy nhạc + tách → projects/_beat/<id>/beat.mp3
./scripts/beat.sh run bai.mp3 --crowd                        # bản live: bỏ cả tiếng vỗ tay / đám đông
./scripts/beat.sh run bai.mp3 --denoise                      # bản thu kém: giảm tạp âm
./scripts/beat.sh list                                       # các bài đã thêm
./scripts/beat.sh split <id> [--model demucs|demucs_ft|mdx|roformer] [--crowd] [--denoise]   # tách (lại) 1 bài bằng model đã chọn — mỗi model giữ 1 bản
./scripts/beat.sh use <id> <model>                           # dùng bản đã tách bằng model đó làm beat
```

- **Model:** mặc định Demucs `htdemucs` (MIT), fp16 — khoảng 14 giây cho bài 4 phút trên RTX 3050 (chọn ở B0). Ô **Model** cho chọn thêm Demucs FT · MDX-Net Inst HQ3 · BS-RoFormer; mỗi model giữ 1 bản, khung *So sánh các bản tách* → *Dùng bản này* ([BEAT-PLAN.md](BEAT-PLAN.md) mục Chọn model tách).
- **Bỏ vỗ tay / Giảm tạp âm:** tắt mặc định (bài thu phòng có thể mỏng đi một chút); khi bật, phần bị bỏ dưới 150 Hz được trả lại beat (giữ bass).
- **Mỗi bài:** `projects/_beat/<id>/` — `beat.json` (schema `beat`), `source.*`, `beat.mp3` / `beat.wav`, `removed.mp3`. Xoá → `projects/_trash/beat-<id>-…`.
- **Đưa vào thư viện nhạc:** chép `beat.mp3` + ghi chú nguồn; không tự ghi giấy phép (checklist trước khi đăng sẽ hỏi).
- **Link YouTube:** chỉ 1 video, ≤ 15 phút, không live; chỉ dùng cho video bạn có quyền. Lỗi tải → `./scripts/beat.sh install` lại (cập nhật yt-dlp).

### Karaoke ([KARAOKE-PLAN.md](KARAOKE-PLAN.md))

Dán link YouTube → **Lấy video + tách beat (karaoke)** → **Hát karaoke** (`#/beat/<id>/sing`): video karaoke (hình gốc +
beat) phát, micro thu → **Dừng & chấm điểm**. Điểm = cao độ 60 % (× đủ bài) + nhịp 25 % + đủ bài 15 %, so với giọng ca sĩ
gốc (phần lời Demucs tách ra); độ trễ micro tự bù. Bài rap / nói: bỏ ô **Chấm cao độ** rồi **Chấm lại**.

```bash
./scripts/beat.sh run "https://youtu.be/<mã>" --video        # tải video + tách beat + video karaoke (projects/_beat/<id>/karaoke.mp4)
./scripts/beat.sh fetch <id> --video                         # bài đã có: lấy thêm video (có beat rồi thì ghép karaoke luôn)
./scripts/beat.sh score <id> <n>                             # chấm lại lần hát n (projects/_beat/<id>/takes/<n>.json)
./scripts/beat.sh lyrics <id>                                # lời karaoke + thời gian từ phụ đề YouTube → projects/_beat/<id>/lyrics.json
```

- **Người hát + lịch sử:** gõ tên ở ô *🎤 Người hát* trước khi hát; dừng hát → cửa sổ chấm điểm (điểm /100). Tab *Tách beat* → *Lịch sử karaoke*: lọc theo ngày hát / người hát, điểm trung bình theo người.
- **Lời chạy trên video:** tự lấy khi tải video (phụ đề YouTube; không có phụ đề người đăng thì lấy *lời trong mô tả video*, thời gian từ phụ đề tự động), tô màu từng chữ; câu chữ nghiêng = máy nghe; nút ⛶ = toàn màn hình cả lời. *Sửa lời* (dán LRC hoặc lời thường), *Canh lời bằng tay* (bấm Space mỗi khi bắt đầu câu), thanh *Lời sớm / trễ*, tải `.lrc`.
- **Tai nghe / Loa ngoài:** chọn đúng cái đang dùng. Loa ngoài: không phát giọng mình ra loa (tránh rú), lọc tiếng loa khỏi bản thu, nút *Đo độ trễ loa* cho lời khớp tiếng loa Bluetooth. Có cổng chặn ồn và tự tắt khi phát hiện rú.
- **Nghe giọng mình khi hát:** ô *🎧 Nghe giọng mình* + *Tự cân giọng* (micro nhỏ tự tăng tới ≈ −20 dB, có nén + chặn đỉnh) + thanh *Giọng / Vang / Nhạc*, nút *Thử micro* để chỉnh trước. Vang chỉ để nghe, không vào bản chấm. Tai nghe Bluetooth trễ nhiều: dùng tai nghe có dây.
- **Phải đeo tai nghe.** Micro chỉ chạy trên `http://127.0.0.1:8080` hoặc địa chỉ **https** của tunnel; mở bằng IP LAN (http) thì tải file ghi âm lên.
- Mỗi lần hát: `takes/<n>.webm` (bản thu), `<n>.json` (schema `karaoke_take`: điểm, biểu đồ cao độ, đoạn cần luyện), `<n>.mix.mp3` (giọng bạn + beat, đã khớp nhịp).
- Video ≤ 1080p (ưu tiên H.264 + AAC, mở được cả trên Safari), ≤ 500 MB, ≤ 15 phút.

### Thử nghiệm B0 (so sánh model): `scripts/beat_trial.sh`

```bash
./scripts/beat_trial.sh install                              # 1 lần: venv models/venvs/separator (audio-separator + yt-dlp), có CUDA ~3 GB
./scripts/beat_trial.sh fetch "https://youtu.be/<mã video>"  # chỉ lấy mp3 → projects/_beat/_in/
./scripts/beat_trial.sh run bai1.mp3 "https://youtu.be/<mã>" # tách thử nhiều model → projects/_beat/_trial/<bài>/listen/
./scripts/beat_trial.sh listen                               # làm lại <bài>/nghe-thu/: bản gốc + 1 beat mỗi model, cùng đoạn 30 s, to bằng nhau
./scripts/beat_trial.sh models                               # model audio-separator hỗ trợ
BEAT_VOCAL="htdemucs.yaml" BEAT_CROWD="" BEAT_DENOISE="" ./scripts/beat_trial.sh run bai1.mp3   # chỉ 1 model, bỏ 2 pha sau
```

- **Nghe thử:** chỉ cần mở `<bài>/nghe-thu/` (4–5 file + `HUONG-DAN.txt`); `listen/` chứa mọi file, chỉ để soi thêm.
- **Ba pha:** bỏ lời (3 model) → bỏ vỗ tay / đám đông → giảm tạp âm. Mỗi pha có file nghe `*-beat.mp3` và phần đã bỏ `*-da-bo.mp3`; thời gian và VRAM trong `projects/_beat/_trial/report.md`.
- **Link YouTube:** chỉ 1 video, ≤ 15 phút, không live; playlist / kênh / trang khác bị từ chối. Chỉ dùng cho video bạn có quyền (của bạn, Creative Commons, nhạc có giấy phép). Tải lỗi → chạy lại `install` để cập nhật yt-dlp.
- `BEAT_FAST=1` = fp16 + ít lượt chồng (nhanh hơn, kết quả ở `projects/_beat/_trial-fast/`). Pha B/C mặc định **giữ bass** (phần bị bỏ dưới 150 Hz trả lại beat); `BEAT_BASS_GUARD=0` để tắt.
- Không chạy cùng lúc với render / tạo asset (GPU 6 GB).

## 14. Hoạt hình rối 2D (A0–A1 của [ANIMATION-PLAN.md](ANIMATION-PLAN.md)): `scripts/anim.sh`

```bash
./scripts/anim.sh install                      # 1 lần (bạn chạy): HyperFrames (npm) → models/hyperframes + Chrome chạy ẩn
./scripts/anim.sh doctor                       # Node ≥ 22.19, FFmpeg, HyperFrames, Chrome
./scripts/anim.sh trial [--voice "Trúc Ly"]    # A0: Niblet + 2 câu giọng VieNeu → projects/_anim/trial/index.html
./scripts/anim.sh demo [--wide]                # A1: Niblet + Biscuit ở hang, Clop + Summit + Noodle ở công viên, mỗi nhân vật 1 giọng
                                               #     → projects/_anim/demo/9x16/ (--wide: 16x9/); giọng chung ở projects/_anim/demo/voice/
./scripts/anim.sh render                       # → projects/_anim/trial/video.mp4 (+ lint.json)
./scripts/anim.sh render projects/_anim/demo/9x16   # render thư mục khác
./scripts/anim.sh compose <animation.json> <thư mục>   # animation.json (schema animation) → trang HyperFrames
uv run python -m services.media.puppet sheet [<id> …]  # dựng lại puppet.svg + preview.png (mọi tư thế / biểu cảm / miệng) của nhân vật
python3 scripts/anim_backgrounds.py library/animation/backgrounds   # vẽ lại 5 phông vuông
# A5: series hoạt hình (mỗi tập = 1 job hoạt hình cùng dàn nhân vật; runner LINE tự chạy từng tập)
uv run python -m services.creative.series new "<chủ đề>" --episodes 3 --pipeline animation --cast niblet,biscuit --channel hoat-hinh [--aspect 16:9] [--music <bài>]
uv run python -m services.creative.series_plan <S..> [--print-prompt | --answer plan.md]   # lập kế hoạch (model / agent chat)
uv run python -m services.creative.series approve <S..> · list
# A4: giọng từng nhân vật → dựng → render (nhạc nền giảm khi có thoại, −14 LUFS) → final.mp4
./scripts/anim.sh voices <job> [--force]          # bạn chạy (VieNeu) — xong thì Whisper nghe lại câu mới đọc: giờ từng tiếng cho miệng (A8)
uv run python -m services.media.anim_job compose <job>   # agent: build/anim/index.html (xem ?t=…)
./scripts/anim.sh job-render <job> [--music <file trong library/music>]   # bạn chạy: final.mp4 + render_report.json + qa/sheet.jpg
# A3: job hoạt hình (pipelines/animation.yaml): intake → research → proposal → script (hội thoại) → animation_plan
uv run python -m services.orchestrator.job new "Vì sao hamster phồng má" --audience "…" --pipeline animation --cast niblet,biscuit [--aspect 16:9] [--channel hoat-hinh]
uv run python -m services.qa.qa_script <job>      # kịch bản hội thoại (thêm kiểm tra nhân vật / biểu cảm / tư thế)
uv run python -m services.media.commons <job> [--force]   # ảnh thật cho `show` của kịch bản (Wikimedia Commons, CC0 / PD / CC BY / CC BY-SA) → media/illustrations/ + illustrations.json (ADR-0053; runner tự chạy trước bước Phân cảnh)
uv run python -m services.media.maps ensure | status | fetch-build   # bản đồ Natural Earth (~3 MB) → library/animation/maps/vn.json + world.json cho phông "map" (ADR-0053 K3; ./run.sh và docker compose up (init) tự chạy ensure; STUDIO_SKIP_MAPS=1 bỏ qua; luôn có Hoàng Sa, Trường Sa của Việt Nam + Biển Đông)
uv run python -m services.qa.qa_animation <job>   # phân cảnh animation.json (mỗi ảnh đã tải phải có thẻ, đúng tác giả + giấy phép; ghim bản đồ đúng nước)
# A2: bảng thiết kế (thư mục PROMPT: chọn trên app tab Nhân vật, hoặc STUDIO_PROMPT_DIR / anim.prompt_dir — ADR-0035) → nhân vật rối nháp
./scripts/anim.sh characters                   # bảng nào đã có nhân vật
./scripts/anim.sh character /mnt/c/Users/Administrator/Documents/AI/PROMPT/goc25.jpg [--note "…"] [--engine chat|claude]
./scripts/anim.sh character --all              # cả thư mục, bỏ qua bảng đã vẽ (--force: vẽ lại)
./scripts/anim.sh character-check <id>         # làm sạch + kiểm tra + preview.png + compare.png
./scripts/anim.sh character-approve <id> --voice "Mai Anh"
```

- **Engine `chat`** (mặc định khi máy không có `claude`):
  1. Lệnh ghi prompt vào `projects/_anim/characters/<bảng>/prompt.md`.
  2. Bạn nhắn agent: "vẽ nhân vật từ <prompt.md>".
  3. Agent trả 2 khối FILE vào `answer.txt` rồi chạy `uv run python -m services.media.puppet_make apply <answer.txt> --sheet <ảnh>`.
- **Engine `claude`:** tự chạy `claude -p` (chỉ cho quyền đọc), tự sửa tới khi qua kiểm tra, rồi tự xem `compare.png`.

- **Xem trước không cần render:** mở `index.html?t=<giây>` trong trình duyệt (trang tự tua tới giây đó).
- **Nhân vật rối:** hợp đồng ở [library/puppets/README.md](../library/puppets/README.md).
  - `art.svg` là hình riêng của nhân vật (nhóm back / body / head).
  - `puppet.json` chứa rig: chỗ đặt mắt, miệng, tay.
  - Mắt, lông mày, miệng, hiệu ứng và tay do bộ chung `services/media/puppet_kit.py` vẽ.
  - Có 5 nhân vật: niblet, clop, noodle, summit, biscuit.
- **Phông:** `library/animation/backgrounds/` gồm room, burrow, library, park, snowfield. Mỗi phông là 1 file vuông dùng cho cả 9:16 và 16:9.
- **Trong `animation.json`:**
  - tư thế: `rest wave point open cheer shrug hips think cover`;
  - biểu cảm: `neutral happy surprised sad angry cry laugh sleepy doubt nervous proud`, mỗi biểu cảm có miệng khi im và hiệu ứng riêng;
  - `action`: `bounce hop shake nod lean tremble`;
  - `reactions` của người nghe: `who` + biểu cảm / tư thế / hành động;
  - nhân vật `enter` / `exit`: `left right bottom fade pop`, kèm `enter_at`, `enter_line` hoặc `exit_at`.
- **Tự động:** mỗi câu thoại được chỉnh về −14 LUFS; miệng theo độ to của giọng (đóng / hé / mở, giữ ≥ 2 khung), chớp mắt 3–5 s / lần, thẻ ẢNH THẬT, nhãn địa điểm, phụ đề ngắt theo dấu câu.

## 15. MCP cho agent: `services/bff/mcp` ([ADR-0051](adr/0051-studio-mcp-server.md))

Agent (Claude Code, Codex…) đọc job / stage tiếp theo / trace / QA của studio qua MCP thay vì đọc thẳng `projects/`.
Server chạy **stdio** (agent tự bật tiến trình), chỉ gọi `/api` của gateway đang chạy trên máy này. Studio phải bật trước:
`./run.sh` hoặc `docker compose up`.

```bash
make setup                                                    # cài cả group agent (gói mcp) — lần đầu
uv run --group agent python -m services.bff.mcp               # chạy tay để thử: chờ client MCP trên stdin (Ctrl+C thoát)
DUTI_MCP_WRITE=1 uv run --group agent python -m services.bff.mcp   # + nhóm ghi
DUTI_MCP_API=http://127.0.0.1:8090 uv run --group agent python -m services.bff.mcp   # gateway ở cổng khác (chỉ địa chỉ trên máy này)
```

- **Claude Code** (chạy trong repo, macOS hoặc trong WSL): `.mcp.json` ở gốc repo đã khai báo server `duti-studio`. Mở Claude Code
  trong thư mục repo, chấp nhận server khi được hỏi, rồi xem bằng `/mcp`.
- **Claude Code chạy trên Windows, repo trong WSL**: lệnh `uv` của `.mcp.json` không chạy được từ Windows. Thêm server riêng cho
  máy này (không commit), từ thư mục repo:
  `claude mcp add --scope local duti-studio -- wsl -d ubuntu --cd /home/<bạn>/projects/duti-entertainment -- bash -lc "uv run --group agent python -m services.bff.mcp"`
  (`bash -lc` để có `uv` trong PATH của WSL).
- **Codex** (`~/.codex/config.toml`, theo máy):
  ```toml
  [mcp_servers.duti-studio]
  command = "uv"
  args = ["run", "--group", "agent", "python", "-m", "services.bff.mcp"]
  cwd = "/đường/dẫn/tới/duti-entertainment"
  ```
- **Bật nhóm ghi** cho riêng máy / phiên: thêm `"env": {"DUTI_MCP_WRITE": "1"}` vào server trong cấu hình của client
  (không sửa `.mcp.json` đã commit).

| Nhóm | Tool | Gọi |
|---|---|---|
| Đọc (luôn bật) | `studio_status` · `jobs_list` · `job_get` · `job_artifact` · `job_next` · `job_trace` · `script_qa` | `GET /api/status`, `/capabilities`, `/jobs`, `/jobs/{id}`, `/jobs/{id}/file/…` (chỉ artifact chữ trong danh sách), `/jobs/{id}/trace` |
| Ghi (`DUTI_MCP_WRITE=1`) | `job_create` · `job_feedback` · `job_pause` · `job_resume` · `job_cancel` · `stage_run` | `POST /api/jobs` (không tự duyệt / tự đăng), `/jobs/{id}/action` (chỉ góp ý, dừng, chạy tiếp, huỷ), `/tasks` (chỉ `stage_run`, không `--auto`) |

**Không có trong MCP:** duyệt, chọn góc, sửa bước, đăng bài, bật tự duyệt / tự đăng, xoá job, cài đặt, render / ảnh /
train / cài model (lệnh lâu: `job_next` trả lệnh để người dùng chạy). Mọi request của MCP mang header
`X-Studio-Client: mcp`: gọi route khác → 403 `[agent_forbidden]`; capability `agent.mcp` tắt (bản hosting) → 409
`[feature_disabled]`. Việc agent làm ghi event `agent` (`AgentActed`, `by: agent`), xem ở *Sự kiện* của job.

**Dấu hiệu chạy được:** trong Claude Code, `/mcp` hiện `duti-studio` ✔ với 7 tool (13 khi bật nhóm ghi); hỏi "job 0001
đang ở bước nào" → agent gọi `job_next`. Studio tắt → tool trả "Studio chưa bật ở http://127.0.0.1:8080".

## 16. Lồng tiếng truyện: `scripts/dub.sh` ([ADR-0059](adr/0059-story-dub-on-youtube-video.md), [STORY-DUB-PLAN.md](STORY-DUB-PLAN.md))

Đọc **nguyên văn** một truyện viết sẵn bằng giọng AI, lồng lên một video YouTube đã bỏ lời, có phụ đề karaoke. Job có
duyệt + đăng như video lẻ; nguồn *chỉ dùng riêng* không bao giờ được đăng.

```bash
# 1. Tạo job (hoặc app → Lồng tiếng truyện; hoặc tab Tách beat → nút Lồng tiếng truyện trên bài có video)
uv run python -m services.orchestrator.job new "Người vợ bị phụ bạc" --pipeline story-dub \
    --story docs/prompts/story.md --link "https://youtu.be/<id>" --licence mine [--aspect 16:9] [--fit crop] [--start 5 --end 300] \
    [--music-kind library [--music-track "<bài trong library/music>"]] [--language en]
# 2. Từng bước (runner tự chạy khi studio bật; chạy tay khi cần)
./scripts/dub.sh source 0007 [--model demucs_ft]   # tải video + tách lời (Tách beat) → assets/source/  · lần đầu: tải model
./scripts/dub.sh lines 0007 [--force]              # story.md → script.json (chia câu ≤ 45 âm tiết, số đọc thành chữ)
./scripts/dub.sh voices 0007 [--force]             # giọng đọc từng câu (giọng của job: voice.json / Kho giọng)
./scripts/dub.sh align 0007                        # Whisper: thời điểm từng chữ (chưa cài → ước lượng)
./scripts/dub.sh render 0007                       # lặp / cắt video, khung, karaoke, trộn → final.mp4 + render_report.json
./scripts/dub.sh all 0007                          # voices → align → render (sau khi đã duyệt source + lines)
```

| Bước | Cổng | Ghi gì | Thời gian máy (truyện ≈ 9 phút) |
|---|---|---|---|
| `source` | **người nghe** tiếng đã tách / phần đã bỏ (còn lời → *Tách lại* bằng model khác) | `source.json`, `assets/source/video.mp4`, `bed.wav`, `removed.mp3` | tải + Demucs: 2–6 phút (GPU), lâu hơn trên CPU |
| `lines` | **người đọc** bảng câu, sửa chữ đọc (cột *narration*) | `script.json`, `lines.json` | < 1 s |
| `voices` | — | `assets/voice/<câu>.wav`, `timings.json` | VieNeu CUDA ≈ 5–10 phút; CPU ≈ 2× thời lượng |
| `align` | — | `assets/voice/words.json` | Whisper ≈ 1–3 phút |
| `render` | **Duyệt & đăng** bản cuối | `final.mp4`, `render_report.json`, `build/dub/subs.ass`, `subs.srt` | mã hoá 1080p ≈ 3–8 phút |

- **Video ngắn hơn lời đọc** → lặp: đuôi mỗi vòng mờ dần vào đầu vòng sau (0,5 s); QA ghi số vòng, cảnh báo khi > 3.
  **Dài hơn** → cắt đúng độ dài lời + 2 s, mờ dần 1,5 s cuối. `--start` / `--end` bỏ đoạn đầu / cuối video.
- **Khung**: `brief.aspect` 9:16 (mặc định) / 16:9; video khác khung → `blur` (phông mờ, mặc định) hoặc `crop` (cắt giữa).
- **Nhạc nền** ([ADR-0061](adr/0061-story-dub-library-music.md)): *tiếng của video* (mặc định — đã bỏ lời) hoặc *nhạc thư
  viện* (`--music-kind library`, một bài của `library/music/`; trống = bài ít job dùng nhất). Nhạc thư viện: tiếng gốc
  của video bỏ hẳn, bước `source` chỉ tải video (không tách lời, không cần GPU); bài ngắn hơn lời đọc → lặp, nối mờ 2 s;
  checklist trước đăng hỏi tác giả / giấy phép của bài. Cả hai ở `music_db` (mặc định −12 dB), tự nhỏ đi khi có lời
  đọc; cả bài −14 LUFS.
- **Đổi nhạc nền sau khi tạo**: app → trang job → bước *Render video* → *Đổi nhạc nền* (`PUT /api/jobs/<job>/dub/music`):
  chỉ render làm lại, giọng giữ nguyên; quay về *tiếng của video* khi nguồn chưa tách → bước `source` làm lại (tách + nghe duyệt).
- **Truyện tiếng Anh** ([ADR-0062](adr/0062-english-cartoon-and-story-dub.md)): app → *Ngôn ngữ của truyện* = English
  (hoặc `--language en`) — đọc nguyên văn bằng giọng Kokoro (cài như video tiếng Anh: `./scripts/tts_en.sh install`),
  chia câu ≤ 30 **từ**, số đọc bằng tiếng Anh (`2026` → two thousand twenty-six), karaoke + Whisper theo từng từ, caption
  tiếng Anh. Hoạt hình 2D tiếng Anh: mỗi nhân vật cần *Giọng tiếng Anh* (Kokoro) ở Hoạt hình 2D → Nhân vật.
- **Phụ đề karaoke** cần ffmpeg có libass (`make doctor` → dòng `libass`). Thiếu → video không có phụ đề và QA báo đỏ.
- Sửa chữ đọc: app → trang job → bước *Chia câu*, hoặc `PUT /api/jobs/<job>/steps/lines` — chỉ câu đổi được đọc lại.
- Tác vụ nền trên app: `dub_source` (GPU), `dub_voices` (GPU), `dub_render`.

**Dấu hiệu chạy được:** `render` in `✅ final.mp4 · … phút · -14.x LUFS · QA đạt`; `ffprobe final.mp4` = khung đã chọn,
30 fps, H.264 / AAC.

## Đổi mặc định: `config/studio.yaml`

| Khóa | Mặc định | Dùng cho |
|---|---|---|
| `jobs.default_audience` | `Gen Z Việt Nam 18–25` | `new_job.sh` khi không nhập đối tượng |
| `video.default_duration_s` | `60` | `new_job.sh` khi không nhập độ dài |
| `tts.voice` | `Trúc Ly` | Giọng đọc VieNeu |
| `music.default_source` | `ai` | Bước nhạc khi không chọn |
| `music.choice_timeout_s` | `10` | Số giây chờ chọn nguồn nhạc (terminal, `assets.sh`) |
| `music.library_dir` | `library/music` | Thư viện nhạc chung cho mọi job |
| `line.music_choice` | `true` | Hỏi chọn nhạc trên LINE trước bước assets |
| `line.music_choice_timeout_s` | `300` | Không chọn nhạc trên LINE trong 5 phút → AI tạo nhạc |
| `STUDIO_MAX_VIDEOS_PER_DAY` (trong `.env`) | trống | Số video runner được **bắt đầu chạy** mỗi ngày; job tạo thêm → xếp hàng, tự chạy ngày sau (08:00). **Trống / 0 = không giới hạn** (bỏ mức cố định 3 video/ngày, 2026-11-23). Đổi xong chạy lại `./run.sh`; job đang hoãn vì giới hạn cũ tự chạy tiếp khi còn chỗ |
| `line.gates` | `[proposal, assets]` | Cổng duyệt qua LINE; stage khác tự qua khi QA đạt |
| `line.claude_timeout_s` | `1200` | Thời gian tối đa cho 1 lần gọi Claude / stage |
| `line.local_agent_dir` | `~/local-ai-agent` | Thư mục có `chat.sh` cho chế độ `local` (hoặc `STUDIO_LOCAL_AGENT_DIR` trong `.env`) |
| `line.local_model` | *(trống)* | Model Ollama cho chế độ `local`; trống = `chat.sh` tự chọn theo máy |
| `line.local_timeout_s` | `1800` | Thời gian tối đa cho 1 lần gọi `chat.sh` / stage |
| `line.local_max_retries` | `3` | Số lần gọi lại khi model sai schema/QA (`local` và `stage.sh`) |
| `line.api_timeout_s` | `300` | Model API (`api:<tài khoản>:<model>`) **im lặng** từng này giây (không trả thêm chữ nào, kể cả lúc chờ chữ đầu tiên) = đang kẹt hạn mức / quá tải → chuyển sang model dự phòng. Model còn đang trả lời thì không bị cắt (gateway local-ai-agent trả stream); gateway bản cũ: là trần tổng (`local_timeout_s` chỉ dành cho Ollama trên máy) |
| `line.model_total_timeout_s` | `1800` | Trần tổng cho 1 lần gọi model qua gateway khi model vẫn đang trả lời (stream) |
| `line.local_prompt_prefix` | `/no_think` | Dòng đầu prompt chế độ `local`: tắt suy luận Qwen3. Model khác: `""` |
| `line.port` | `8080` | Cổng gateway: LINE webhook, web UI `/ui/`, API `/api/` |
| `link_check.enabled` | `true` | Kiểm link nguồn của research (`services/qa/link_check.py`); `false` = máy không có mạng |
| `link_check.timeout_s` · `cache_days` | `8` · `3` | Chờ mỗi link tối đa 8 giây; nhớ kết quả mở được / chết 3 ngày |
| `publish.platforms` | `[youtube, facebook, tiktok]` | Nền tảng chọn sẵn khi đăng (`publish.sh --to` ghi đè) |
| `publish.caption` | `1` | Caption chọn sẵn (1–5) của `captions.md` |
| `publish.privacy.youtube` | `private` | Quyền xem YouTube khi đăng job lẻ (Q4: riêng tư 2 tuần đầu) |
| `publish.youtube.category_id` | `27` | Danh mục YouTube (27 Giáo dục · 22 Con người & blog · 24 Giải trí) |
| `publish.facebook.graph_version` | `v26.0` | Phiên bản Graph API |
| `publish.tiktok.mode` | `inbox` | `inbox` = hộp nháp (chưa audit) · `direct` = đăng thẳng (cần `publish.tiktok.audited: true`) |
