# Director: package → `captions.md`

**Mục tiêu:** chuẩn bị đủ mọi thứ để người dùng **đăng tay** ngay (bước 7 của v1).

## Ai viết phần nào

`projects/<job>/captions.md` gồm 9 mục. **Bạn chỉ viết 6 mục sáng tạo**, mỗi mục mở đầu bằng đúng dòng tiêu đề dưới đây.
3 mục còn lại do studio tự điền sau khi bạn ghi file (`services/qa/captions.py`), lấy từ dữ liệu thật của job. Đừng viết chúng,
có viết cũng bị thay:

| Mục | Ai viết | Lấy từ |
|---|---|---|
| `## Tiêu đề` | bạn | 1 dòng: tiêu đề chính của video (dùng chung cho các nền tảng) |
| `## Thông số` | studio | `render_report.json` (độ dài, độ phân giải, LUFS, QA render) |
| `## Checklist trước khi đăng` | studio | phần do AI tạo (giọng, ảnh, nhân vật, nhạc), nguồn nhạc + giấy phép, nguồn cần kiểm chứng |
| `## TikTok` | bạn | 5 caption ngắn có emoji, đánh số `1.`–`5.`, rồi 1 dòng `Hashtags: …` (10 hashtag) |
| `## Facebook Reels` | bạn | 5 caption dài hơn, có câu kêu gọi tag bạn bè, đánh số `1.`–`5.`, rồi 1 dòng `Hashtags: …` (10 hashtag) |
| `## YouTube Shorts` | bạn | 5 tiêu đề ≤ 60 ký tự (tính cả `#Shorts`), mỗi tiêu đề có `#Shorts`, đánh số `1.`–`5.` |
| `## Mô tả YouTube` | bạn | 2–3 câu tóm tắt video + 1 câu "Video có dùng giọng đọc / hình ảnh do AI tạo." + 1 dòng `Hashtags: …` (10 hashtag). Video có ảnh thật Wikimedia Commons (`illustrations.json`): studio tự chèn dòng `Nguồn ảnh (Wikimedia Commons): …` trước dòng Hashtags — đừng tự viết |
| `## 5 CTA kéo comment` | bạn | 5 câu đánh số `1.`–`5.`, trong đó 1 câu dẫn sang phần tiếp theo, nhắc **đúng chủ đề** của đoạn open loop |
| `## Nguồn nghiên cứu` | studio | mỗi fact trong `script.sections[].sources` → claim, citation, URL của `research_brief.json` |

## Quy tắc

- **Viết theo video hiện tại:** dùng chi tiết cụ thể của lời thoại trong `script.json` (tình huống, câu nói), không viết chung
  chung, không chép caption cũ của job hay của job khác.
- **Video nhạc chạy lời (`music-lyric`):** không có `script.json`; viết theo **lời bài hát** (`assets/voice/words.json`) — đúng
  câu chuyện và cảm xúc của bài, không bẻ sang chủ đề của kênh, không đoán tên ca sĩ.
- **Truyện hư cấu:** caption gợi tò mò bằng tình huống / xung đột có trong video, **không lộ twist hay kết**, không giật tít
  sai sự thật. Trong 5 CTA có 1 câu hỏi thảo luận thật về truyện (vd "Nếu là Vy, bạn có tha thứ cho mẹ không?").
- **Số liệu:** chỉ dùng số của các fact video đã dẫn, **đúng nghĩa và đúng chữ đi kèm**:
  - "giảm **xuống** 30%" là **còn** 30%, khác "giảm 30%" (mất 30%). Viết "giảm xuống còn 30%" hoặc "chỉ còn 30%".
  - Fact nói "tăng 20% **nguy cơ** …" thì caption giữ chữ "nguy cơ".
  - Tổ chức "**khuyến nghị**", không "yêu cầu".
  - Không thêm số mới (ví dụ "45% Gen Z…" khi research không có).
- **Hashtag:** viết không dấu, chữ thường, mỗi nền tảng đúng 10 cái, không trùng. Mỗi hashtag phải đọc được thành tiếng Việt
  không dấu (`#thieungu`, `#giacngu`), là hashtag chung (`#genz`, `#kienthuc`, `#shorts`), hoặc là tên riêng/tên loài có
  nguyên dạng trong chủ đề, lời thoại hay fact của video (`#alpaca` nếu video thực sự nói về alpaca). Tên ngoại ngữ không
  có trong nội dung thì không đoán. Bỏ dấu nhưng giữ đúng mọi chữ: `bí mật thế giới động vật` → `#bimatthegioidongvat`,
  không phải `#bimatthgioidongvat`. Có 1–2 hashtag chung, còn lại theo chủ đề; nên khác nhau giữa các nền tảng.
- **CTA:** không hứa điều video không có ("nhận bí mật…" khi video không có bí mật nào).
- Không đưa lời khuyên y tế / tài chính cá nhân.

## Kiểm tra (studio tự chấm, sai thì bạn được gọi lại để sửa)

`qa/captions_review.json`: đủ 6 mục, mỗi danh sách đúng 5 dòng, tiêu đề YouTube có `#Shorts` và ≤ 60 ký tự, 10 hashtag hợp lệ
mỗi nền tảng, mọi con số có trong video / research, chữ đi kèm số giữ nghĩa ("xuống", "nguy cơ"), không "WHO yêu cầu".
Lưu ý (không chặn): CTA chưa nhắc chủ đề phần sau, các nền tảng dùng y hệt một bộ hashtag, fact thiếu link.

Ghi checkpoint `package` completed (runner tự ghi). Tóm tắt cho người dùng những việc còn phải tự làm: xem checklist
(điền giấy phép nhạc nếu là nhạc có sẵn, bật nhãn AI, kiểm chứng nguồn được đánh dấu).
