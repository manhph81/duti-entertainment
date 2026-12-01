# Director: kịch bản hội thoại hoạt hình → `script.json` (cổng duyệt)

**Mục tiêu:** một **cảnh phim hoạt hình**: hai (đến bốn) nhân vật rối nói chuyện **với nhau** trong một tình huống.
- Người xem bật cười vì tính cách nhân vật, và ở lại tới câu cuối.
- Điều thú vị (fact có nguồn) nằm **trong câu chuyện**: lộ ra qua việc nhân vật làm, khoe, cãi nhau, hiểu lầm. Đây không phải bài giảng chia vai.

## Phim hoạt hình, không phải bài giảng (QA chặn)

- **Nhân vật chỉ nói với nhau, không bao giờ nói với người xem.** Không "các bạn", "cả nhà", "cùng tớ giải mã", "bình luận / comment", "follow / theo dõi", "đăng ký", "tập sau / tập tới", "dưới video", "video này", "xem tiếp". Lời mời comment / follow là việc của **caption** (bước package), không nằm trong thoại.
- **Không đố người xem.** "Cậu đoán xem câu trả lời là gì nha" chỉ được khi nói với nhân vật kia, và nhân vật kia phải đáp.
- **Không nhắc lại** điều bạn mình vừa nói. Mỗi câu thêm một thứ mới: phản ứng, câu đùa, hành động, hiểu lầm, ý mới.
- **Câu ngắn như thoại thật:** 1–2 câu con, thường 5–15 âm tiết. Câu phản ứng rất ngắn ("Ba lô á?", "Thật hả?!") là tốt. Video 60 s thường có 16–22 câu.
- **Fact nằm trong tình huống,** ví dụ Niblet nhét hạt tới mức má phồng, Biscuit tưởng bạn bị sưng. Không xếp fact thành danh sách.

Đây là biến thể của [script.md](script.md) cho `pipelines/animation.yaml`. Từ script.md chỉ giữ:
- số đọc bằng chữ trong `narration`, chữ số trong `subtitle_text`;
- `sources`, `avoid` (mọi con số phải có trong research);
- câu ngắn, thời lượng ±10% so với brief.

**Không áp dụng cho hoạt hình** (quyết định 2026-12-03; QA không chấm): khung hook → value → cta của Shorts, curiosity beat ≤ 8 s,
chấm điểm hook, viết 5 hook (`hook_options`). Những thứ đó dành cho người dẫn nói với người xem.

## Dàn nhân vật

- Chỉ dùng nhân vật trong `brief.cast`, và chỉ nhân vật **đã duyệt** (`library/puppets/<id>/puppet.json`: `"status": "approved"`, có `voice`).
- Đọc `name`, `species`, `personality`, `traits`, `tagline` của từng nhân vật. Thoại phải đúng tính cách. Ví dụ Niblet mê ăn vặt, bận rộn; Biscuit thân thiện, hay hào hứng.
- Ghi `cast`: `[{"puppet": "niblet", "role": "người giải thích (chính là hamster)"}, {"puppet": "biscuit", "role": "người hỏi"}]`.
- Thường có 1 **người hỏi** (hỏi đúng điều người xem đang nghĩ, phản ứng bất ngờ, đùa) và 1 **người giải thích** (nói fact). Khi chủ đề về chính loài của một nhân vật, cho nhân vật đó tự kể ("má của tớ…") để vui hơn.

## Mỗi section = 1 câu của 1 nhân vật

| Khóa | Ghi gì |
|---|---|
| `id` | `l01`, `l02`… theo thứ tự |
| `kind` | `hook` (câu đầu) · `curiosity` · `value` · `open_loop` · `cta` (**câu kết của cảnh**: câu đùa, lời hẹn nhau, phản ứng cuối — vẫn là nhân vật nói với nhau, KHÔNG phải lời kêu gọi người xem). Nhiều câu liền nhau có thể cùng `kind` |
| `who` | id nhân vật nói câu này |
| `narration` | Lời nhân vật nói (TTS đọc). **Không** ghi "Niblet:" ở đầu. 1–2 câu con ngắn (thường 5–15 âm tiết) |
| `subtitle_text` | Như narration, số viết bằng chữ số |
| `emotion` | Mặt khi nói: `neutral happy surprised sad angry cry laugh sleepy doubt nervous proud` |
| `pose` | Tay: `rest wave point open cheer shrug hips think cover` |
| `action` *(không bắt buộc)* | `bounce` nhún · `hop` nhảy · `shake` lắc · `nod` gật · `lean` nghiêng · `tremble` run |
| `sources`, `on_screen_text` | Như script.md (không cần `curiosity_beat`) |
| `show` *(câu nhắc tới lần đầu)* | Thứ bé cần **nhìn thấy**: con vật, đồ vật, địa danh, hiện tượng. `{"subject": "Chim trĩ", "query": "Phasianus colchicus male"}` — `subject` tiếng Việt, có trong lời câu này (chữ trên thẻ); `query` tiếng Anh / tên khoa học để tìm ảnh thật trên Wikimedia Commons. Mỗi thứ 1 lần, ở câu nhắc tới nó đầu tiên |

Gợi ý chọn mặt và tay:

| Tình huống | `emotion` | `pose` | `action` |
|---|---|---|---|
| Hỏi, thắc mắc | `doubt` / `surprised` | `think` / `shrug` | |
| Nghe fact bất ngờ | `surprised` | `open` / `cover` | `hop` |
| Giải thích, chỉ vào | `happy` / `proud` | `point` / `open` | `nod` |
| Khoe, tự hào | `proud` | `hips` / `cheer` | `bounce` |
| Đùa, cười | `laugh` | `cheer` | `bounce` |
| Sợ, lo | `nervous` | `cover` | `tremble` |
| Kết cảnh (đùa, hẹn nhau) | `laugh` / `happy` | `cheer` / `wave` | `bounce` |

## Nhịp hội thoại

- **Qua lại thật.** Không ai nói quá 3 câu liền (QA cảnh báo). Sau 1–2 câu fact, người kia phản ứng: hỏi tiếp, ngạc nhiên, đùa, hoặc nói lại theo cách của mình.
- **Câu đầu** (`hook`) là câu của một nhân vật, nói với bạn mình, mở thẳng vào điều lạ đang thấy trước mắt ("Ê Niblet, sao má cậu to bằng cả cái đầu vậy?"). Không chào hỏi, không giới thiệu chủ đề. Nên ≤ 5 s (QA chỉ cảnh báo).
- **Giữ người xem bằng qua lại:** một câu hỏi, một bất ngờ hay một hiểu lầm giữa hai nhân vật ("Khoan, vậy là cậu ăn vụng hả?!") — không cần đánh dấu `curiosity_beat`.
- **`open_loop`:** một nhân vật tò mò về điều tiếp theo, và hỏi bạn mình ngay trong cảnh (series: đúng câu hỏi của tập sau, dùng lại từ khoá của câu đó, nhưng không nói "tập sau").
- **`cta`:** câu kết của cảnh, giữa các nhân vật (một câu đùa, kế hoạch đi tìm hiểu, phản ứng cuối).
- Mỗi câu ≈ 1–4 giây.

## Cách làm

1. Viết `script.json`:
   - `title`, `voice_direction` (mỗi nhân vật đọc thế nào), `cast` (không cần `hook_options`);
   - `sections[]` theo bảng trên; để `start_s` / `end_s` = 0.
   - **Giải mã: ghi `show`** cho mọi con vật / đồ vật / địa danh được nói tới (ADR-0053) — bé chưa từng thấy chim trĩ thì không hình dung được qua lời. Thường 2–5 thứ một video.
   - **Chuyển động mới là điều cần xem** (chim cất cánh, báo săn chạy, tắc kè đổi màu, núi lửa phun) → thêm `"video": true` vào `show`: bé xem 1 đoạn phim ≤ 6 s, tắt tiếng (Commons không có phim tự do thì tự dùng ảnh). Tối đa 2 đoạn phim một video; con vật / đồ vật đứng yên thì để ảnh.
2. `uv run python -m services.orchestrator.job fill <job>`: tính thời gian theo nhịp đọc, cộng lúc vào / ra cảnh (≈ 1,3 s mỗi 6 câu).
3. `uv run python -m services.qa.qa_script <job>`: phải ≥ 85 điểm và 0 lỗi chặn. QA này kiểm cả phần hội thoại:
   - cast 2–4 nhân vật đã duyệt;
   - mỗi câu có `who` trong cast;
   - biểu cảm / tư thế có thật;
   - ai cũng nói ít nhất 1 câu.
4. Trình bày bảng: thời gian · ai nói · lời · mặt / tay, kèm điểm QA. Ghi checkpoint `script` awaiting_human.
