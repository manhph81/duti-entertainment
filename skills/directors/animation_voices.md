# Director: giọng đọc → dựng → render một tập hoạt hình (`voices`, `compose`, `render`)

**Mục tiêu:** đi từ `animation.json` đã duyệt tới `final.mp4`:
- mỗi câu đọc bằng **giọng của nhân vật nói**;
- miệng mấp máy theo giọng;
- nhạc nền nhỏ đi khi có thoại;
- âm lượng −14 LUFS, kiểm tra xong là đăng được.

Công cụ: `services/media/anim_job.py` · lệnh: `scripts/anim.sh`.

## 1. `voices` (người dùng chạy)

Bước này tải hoặc chạy VieNeu, nên theo quy tắc 2 của AGENTS.md: đưa lệnh, **dừng**, chờ người dùng báo.

```bash
./scripts/anim.sh voices <job>          # chỉ đọc câu mới / câu đổi lời / nhân vật đổi giọng · --force: đọc lại hết
```

- **Giọng** lấy từ `voice` trong `library/puppets/<id>/puppet.json` của nhân vật nói câu đó (`script.sections[].who`).
- **Thời gian:** khoảng 2–4 giây xử lý cho mỗi câu (VieNeu trên máy). Lần đầu tải model mất thêm vài phút.
- **Thành công khi** thấy `✅ Giọng đọc: …s tổng`. File nằm ở `assets/voice/l01.wav…` và `assets/voice/timings.json`.

Khi người dùng báo xong:
1. Đọc `timings.json`. `voices` phải đúng giọng từng nhân vật. Tổng `duration_s` lệch ≤ 15 % so với `script.duration_s`; lệch nhiều thì nhắc cắt hoặc thêm câu.
2. Ghi checkpoint `voices` completed (artifact `voice` = `assets/voice/timings.json`).

## 2. `compose` (agent chạy, vài giây)

```bash
uv run python -m services.media.anim_job compose <job>    # QA phân cảnh + giọng đủ → build/anim/index.html
```

- Xem ít nhất 6 khung hình: mở `build/anim/index.html?t=<giây>` bằng Chrome ẩn (`services.media.puppet.screenshot`), hoặc chụp nhiều khung trong 1 trang (iframe) như ở A1.
- Kiểm: đúng người nói, miệng mở khi có tiếng, phụ đề không tràn, nhân vật vào cảnh đúng lúc.
- Ghi checkpoint `compose` completed (artifact `page` = `build/anim/index.html`).

## 3. `render` (người dùng chạy, vài phút) · cổng duyệt

```bash
./scripts/anim.sh job-render <job> [--music <tên file trong library/music>]
```

Lệnh này chạy lần lượt:
1. dựng lại trang;
2. HyperFrames render ra `build/anim/video.mp4` (chỉ có thoại);
3. trộn **nhạc nền**: file của job (`assets/music/music.wav|mp3`) nếu có, không thì bài đầu của `library/music/`, hoặc `--music`;
4. sidechain cho nhạc nhỏ đi khi có thoại, đưa về −14 LUFS → `final.mp4` + `render_report.json` + `qa/sheet.jpg`.

- **Thời gian:** khoảng 2–6 phút cho video 60 s.
- **Thành công khi** thấy `✅ final.mp4 · …`.

Khi người dùng báo xong:
1. Đọc `render_report.json`. `passed` phải true: đúng khổ, thời lượng trong ±15 % của brief, 30 fps, 48 kHz, −14 ±1,5 LUFS, true peak ≤ −1 dBTP, không khung đen / mất tiếng.
2. **Xem `qa/sheet.jpg`** và 3 khung `qa/hook.jpg`, `middle.jpg`, `cta.jpg`. Tìm: sai cảnh, nhân vật đè nhau, phụ đề lỗi.
3. Trình bày cho người dùng: thời lượng, LUFS, bài nhạc (`assets/music/choice.json`) kèm giấy phép, các khung đã xem. Ghi checkpoint `render` awaiting_human. Người dùng xem `final.mp4` rồi duyệt.

Sau đó là `package` (caption), làm theo [package.md](package.md).
