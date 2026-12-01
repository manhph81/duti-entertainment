# ADR-0062: Hoạt hình 2D và Lồng tiếng truyện làm được tiếng Anh

> Ngày: 2026-12-10 · Người quyết định: chủ dự án · Người yêu cầu: chủ dự án (chat: "Hiện tại mới chỉ có truyện có thể làm voice tiếng anh -> Tôi muốn hoạt hình 2D, lồng tiếng cũng cần được làm tiếng anh nữa") · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận** (2026-12-10, chủ dự án — chọn trên chat: Q1 "Mọi kiểu", Q2 "Mỗi puppet 1 giọng", Q3 "Quy tắc theo chữ", "Duyệt, code luôn")
> Liên quan: [ADR-0049](0049-english-story-video.md) (tiếng Anh đợt 1: chỉ truyện lẻ — ADR này mở rộng, ADR-0049 giữ nguyên), [ADR-0053](0053-kids-animation.md) (hoạt hình cho trẻ em: kiểu story / lesson / values), [ADR-0059](0059-story-dub-on-youtube-video.md) + [ADR-0061](0061-story-dub-library-music.md) (lồng tiếng truyện), `docs/ANIMATION-PLAN.md` A8 (khẩu hình theo âm tiết)

## Bối cảnh

ADR-0049 làm tiếng Anh cho **📖 truyện lẻ**: ô *Ngôn ngữ* khi tạo, `brief.language = "en"`, khối prompt "NGÔN NGỮ ĐẦU
RA: ENGLISH" (`services/creative/language.py`), TTS Kokoro (`tts.en.voice`), độ dài theo **từ/giây**
(`libs/common/script_timing.py`), Whisper theo ngôn ngữ, caption tiếng Anh. Hai loại job còn chặn tiếng Anh:

| Chỗ chặn / gắn tiếng Việt | Hoạt hình 2D (`animation`) | Lồng tiếng truyện (`story-dub`) |
|---|---|---|
| API `POST /api/jobs` | 400 "chỉ làm được 📖 Truyện ngắn" | 400 "hiện đọc truyện tiếng Việt" |
| Prompt | `language.STAGES` thiếu `animation_plan`; skill `kids_*` dạy chữ cái / số tiếng Việt | không có bước sáng tạo (đọc nguyên văn) |
| Giọng | mỗi puppet 1 giọng **VieNeu** (`puppet.json → voice`) | giọng của job (VieNeu) |
| Khẩu hình | `services/media/viseme.py`: âm tiết tiếng Việt → hình miệng | — |
| Chia câu / đọc số / karaoke | — | `dub.py lines`: ≤ 45 **âm tiết**/câu, đọc số tiếng Việt (`viseme.spoken`); `dub_render.word_times` ghép chữ hiện ↔ âm tiết |
| Độ dài ước tính | âm tiết/giây (× nhịp trẻ em) | `contract.estimate_s` âm tiết/giây |

## Quyết định (đề xuất)

1. **API + app**: ô *Ngôn ngữ* (🇻🇳 / 🇬🇧) hiện cả ở **Hoạt hình 2D** (form Tạo video, Loại = hoạt hình) và form
   **Lồng tiếng truyện**; `language: "en"` được nhận cho `pipeline: animation` và `story-dub` (bỏ 2 chỗ 400 ở trên).
   Giao diện, LINE, tóm tắt từng bước vẫn tiếng Việt (như ADR-0049).
2. **Hoạt hình tiếng Anh**
   - Prompt: `language.STAGES` thêm `animation_plan` (chữ trên thẻ, lời thoại); kiểu *lesson* tiếng Anh dạy **chữ cái
     / số tiếng Anh** (A–Z, one–ten) — `kids_lesson.md` thêm phần cho `en` *(câu hỏi Q1)*.
   - Giọng: `puppet.json` thêm `voice_en` (giọng Kokoro, vd `af_heart`); Thư viện puppet có ô chọn + *Nghe thử*. Puppet
     chưa có `voice_en` → bước `voices` báo rõ tên puppet thiếu (như thiếu `voice` bây giờ) *(Q2)*.
   - Khẩu hình: `viseme.py` thêm nhánh tiếng Anh — mỗi từ tách theo cụm nguyên âm / phụ âm môi (m b p → đóng, f v →
     răng, o u w → tròn, còn lại theo nguyên âm), thời điểm như hiện tại (đoạn có tiếng + chia theo độ dài) *(Q3)*.
   - Nhịp trẻ em, QA, caption: dùng lại `speaking_rate(language="en") × kids.tempo`, QA chữ tiếng Việt lẫn vào (ADR-0049
     §5), caption tiếng Anh.
3. **Lồng tiếng truyện tiếng Anh** (truyện viết sẵn tiếng Anh, đọc nguyên văn)
   - `dub.py lines`: chia câu theo **từ** (≤ 30 từ/câu, cắt ở dấu phẩy như bây giờ), đọc số bằng tiếng Anh
     (`2026` → "two thousand twenty-six", `3.5%` → "three point five percent").
   - Giọng: Kokoro (giọng của job, mặc định `tts.en.voice`); form chỉ liệt kê giọng Kokoro khi chọn English.
   - Karaoke: mỗi **từ** một `\kf` (tiếng Anh viết theo từ, không cần ghép âm tiết); Whisper `language: en`.
   - Ước thời lượng (form + brief): từ/giây.
4. **Không đổi**: video tiếng Việt (mặc định `vi`) — prompt, giọng, khẩu hình, test, golden như cũ.
5. **Test**: bff (en nhận cho 2 pipeline, giọng không phải Kokoro → 400), creative (khối ENGLISH ở `animation_plan`),
   media (khẩu hình từ tiếng Anh, `voice_en` / thiếu giọng, chia câu theo từ + đọc số tiếng Anh, karaoke theo từ), app
   (ô Ngôn ngữ ở 2 form, body `language`), render thật khung nhỏ 1 job lồng tiếng tiếng Anh.
6. **Tài liệu**: SPEC nhật ký, PLAN, `docs/STORY-DUB-PLAN.md`, `docs/ANIMATION-PLAN.md`, `docs/COMMANDS.md`,
   `apps/app/COVERAGE.md`, BASELINE "Khác biệt có chủ ý".
7. **Thử thật (người dùng chạy)**: 1 hoạt hình tiếng Anh + 1 lồng tiếng tiếng Anh; agent kiểm khẩu hình, karaoke lệch ≤
   0,3 s, −14 LUFS sau khi bạn báo.

## Câu hỏi đã chốt (2026-12-10): Q1 mọi kiểu · Q2 mỗi puppet 1 giọng Kokoro · Q3 khẩu hình theo chữ

| # | Câu hỏi | Đề xuất của agent |
|---|---|---|
| Q1 | Hoạt hình tiếng Anh gồm những kiểu nào? | **Mọi kiểu** (truyện, kiến thức nhẹ, trẻ em story / values / lesson); lesson tiếng Anh dạy chữ cái / số tiếng Anh |
| Q2 | Giọng tiếng Anh của puppet | **Mỗi puppet 1 giọng Kokoro riêng** (`voice_en`), chọn ở Thư viện puppet; agent điền sẵn đề xuất theo giọng VieNeu hiện có (nam / nữ, trẻ / lớn) để bạn sửa |
| Q3 | Khẩu hình tiếng Anh | **Quy tắc theo chữ** (như trên) — đủ cho hoạt hình 2D; phương án khác: chỉ theo độ to của giọng (đơn giản hơn, miệng kém khớp) |

## Hệ quả

- Hai loại job thêm tiếng Anh; một model TTS (Kokoro) đã có từ ADR-0049, không tải thêm model.
- Mỗi puppet phải có giọng Kokoro mới làm hoạt hình tiếng Anh được.
- Khẩu hình tiếng Anh theo quy tắc chữ kém chính xác hơn tiếng Việt (tiếng Anh viết không theo âm) — chấp nhận cho 2D.

## Phương án đã cân nhắc

- **Dịch truyện tiếng Việt sang tiếng Anh tự động trong Lồng tiếng**: trái nguyên tắc đọc nguyên văn của ADR-0059; để
  ADR riêng nếu cần.
- **Một giọng Kokoro chung cho mọi puppet**: nhanh nhưng các nhân vật nói cùng một giọng — bỏ.
- **Khẩu hình từ phoneme của Kokoro (G2P)**: chính xác hơn nhưng phụ thuộc nội bộ của thư viện TTS; để sau nếu quy tắc
  chữ chưa đủ.
