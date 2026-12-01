# ADR-0061: Lồng tiếng truyện — nhạc nền chọn được: tiếng của video hoặc nhạc từ thư viện

> Ngày: 2026-12-09 · Người quyết định: chủ dự án · Người yêu cầu: chủ dự án (chat: "Nhạc nền (tiếng của video) có thể chọn là option này và 1 option là có nhạc nền lấy từ thư viện nhạc của dự án") · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận** (2026-12-09, chủ dự án — chọn trên chat: Q1 "Bỏ hẳn", Q2 "Lặp một bài", "Duyệt, code luôn")
> Liên quan: [ADR-0059](0059-story-dub-on-youtube-video.md) (pipeline `story-dub`; quyết định "nhạc nền là tiếng của video" được mở rộng ở đây, ADR đó giữ nguyên), [docs/STORY-DUB-PLAN.md](../STORY-DUB-PLAN.md), thư viện nhạc `library/music/` (+ `<bài>.licence.json`), `services/media/anim_job.py` `music_file` / `least_used` (chọn bài cho hoạt hình), preflight đăng: checklist nguồn nhạc

## Bối cảnh

ADR-0059 làm nhạc nền của video lồng tiếng = **tiếng của chính video** sau khi Demucs bỏ lời (`assets/source/bed.wav`),
ở `brief.dub.music_db`, nhỏ đi khi có lời đọc. Chủ dự án muốn thêm một lựa chọn: **nhạc từ thư viện nhạc của dự án**
(`library/music/`, như Tạo video / Hoạt hình 2D đang chọn bài).

Có sẵn: danh sách bài + nghe thử trên app (`GET /api/music…`, ô chọn bài ở màn Tạo video), `music_file` / `least_used`
(chọn bài ít job dùng nhất khi để trống), `assets/music/choice.json` (bài của job — checklist trước đăng đọc nó để hỏi
tác giả / giấy phép, `<bài>.licence.json`), đồ thị trộn có ducking.

## Quyết định

1. `brief.dub.music` = `"video"` (mặc định, như ADR-0059) | `"library"`; khi `library`: `brief.dub.music_track` = tên một
   file trong `library/music/` (để trống → studio chọn bài ít job dùng nhất, như hoạt hình). Schema `brief.dub` thêm 2
   khoá; `music_db` dùng chung cho cả hai (mặc định −12 dB).
2. Bài nhạc ngắn hơn lời đọc → **lặp bài**, nối mờ 2 s; dài hơn → cắt, mờ dần 2,5 s cuối (như hoạt hình). Nhỏ đi khi có
   lời đọc, −14 LUFS như cũ.
3. Render ghi `assets/music/choice.json` (bài, nguồn `library`) → checklist trước đăng hỏi nguồn / giấy phép của bài như
   video thường; caption ghi tên bài. Chọn `video` thì không có `choice.json` nhạc (như bây giờ).
4. App: form *Tạo* thêm ô **Nhạc nền**: *Tiếng của video* · *Nhạc thư viện* (ô chọn bài + nghe thử, dùng lại component
   của màn Tạo video). Trang job, bước *Render*: đổi bài / đổi kiểu nhạc rồi *Render lại* (không phải làm lại giọng).
   CLI: `job new … --music video|library [--music-track <file>]`.
5. Đổi kiểu nhạc / đổi bài sau khi đã render = chỉ `render` (+ `package`) về "chưa làm"; nguồn, câu, giọng giữ nguyên.

## Câu hỏi đã chốt (2026-12-09): Q1 = bỏ hẳn tiếng video, không tách lời · Q2 = lặp một bài

| # | Câu hỏi | Đề xuất của agent |
|---|---|---|
| Q1 | Chọn *nhạc thư viện* thì **tiếng của video** xử lý thế nào? | **Bỏ hẳn tiếng video**: bước `source` chỉ tải video, **không tách lời** (nhanh hơn vài phút, không cần GPU); cổng `source` chỉ xem video. (Phương án khác: vẫn tách lời, giữ tiếng động đã tách rất nhỏ dưới nhạc — giống phim hơn nhưng vẫn tốn Demucs.) |
| Q2 | Truyện dài hơn bài nhạc (truyện 9 phút, bài 3 phút) thì? | **Lặp một bài** nối mờ. (Phương án khác: nối nhiều bài của thư viện liền nhau — đỡ nhàm nhưng đổi không khí giữa truyện.) |

## Hệ quả

- Thêm 2 khoá `brief.dub` (schema `brief` có `STATIC_PATCHES` như D1), nhánh trong `dub.source` (Q1) và `dub_render`
  (đầu vào nhạc + vòng lặp bài), ô chọn trên app, 1 dòng checklist nhạc như video thường.
- Không đổi endpoint: `POST /api/jobs` nhận thêm 2 trường trong `dub`.
- Test: render thật khung nhỏ với bài thư viện giả (lặp / cắt), checklist nguồn nhạc xuất hiện, `video` giữ như cũ.

## Phương án đã cân nhắc

- **Nhạc thư viện + tiếng động đã tách rất nhỏ dưới nhạc** (Q1, phương án 2): giống phim hơn nhưng vẫn tốn Demucs và
  thêm một mức âm lượng phải chỉnh — chủ dự án chọn bỏ hẳn tiếng video.
- **Nối nhiều bài thư viện khi truyện dài** (Q2, phương án 2): đỡ nhàm nhưng đổi không khí giữa truyện, checklist phải
  hỏi giấy phép nhiều bài — chủ dự án chọn lặp một bài.
- **Nhạc AI (ACE-Step) như Tạo video**: chạy GPU lâu với truyện 9 phút; để sau nếu cần (ADR riêng).
