# Director: script của tập truyện → `script.json` (cổng duyệt)

Dùng cho tập của **series truyện** (`research_brief.story` có mặt; pipeline: biến thể `story:` của stage script).
Video kiến thức dùng `script.md`.

**Mục tiêu:** kể 1 tập truyện hư cấu ~60 giây giữ người xem tới giây cuối và khiến họ phải mở tập sau.

## Đầu vào

`research_brief.story`: `characters` (tên, vai, tính cách), `beats` (diễn biến của tập này, theo thứ tự), `previously`
(các tập trước, 1 dòng / tập), `ending` (chỉ tập cuối), `rules`. Không có fact: **không** số liệu, **không** nghiên cứu,
**không** "Sự thật thứ…", `sources` để trống.

## Cấu trúc (giữ các `kind` của schema)

| Thứ tự | `kind` | Vai trò trong truyện | Độ dài gợi ý |
|---|---|---|---|
| 1 | `hook` | Mở **giữa tình huống**: 1 câu thoại hoặc khoảnh khắc gay cấn nhất của tập ("Tùng vừa làm đổ ly rượu lên váy bà Phạm."). Không chép `story.question` / `story.recap` | ≤ 5s |
| 2 | `curiosity` | Treo điều người xem muốn biết ở tập này. Tập 2 trở đi: ngay đây có 1 câu ≤ 2 giây nối vào cliffhanger tập trước | 3–4s |
| 3… | `value` | Các cảnh truyện: mỗi beat là 1–2 section, kể bằng hành động + thoại ngắn | 4–8s/section |
| n−1 | `open_loop` | Cliffhanger dẫn vào tập sau: tiết lộ, tình huống treo hoặc thoại bỏ lửng — **không bắt buộc là câu hỏi**. Tập cuối: 1 câu dư âm | 3–4s |
| n | `cta` | Đúng `brief.goal`: comment đoán diễn biến + follow xem phần sau | ≤ 4s |

## Quy tắc viết

- **Người dẫn truyện** kể ở ngôi thứ ba, giọng như kể cho bạn thân nghe; thoại nhân vật đặt trong ngoặc kép, ngắn
  ("Anh… anh là bạn trai em thật hả?"). Một giọng TTS đọc tất cả: ghi rõ ai nói ("Vy thì thầm: …").
- **Đúng nhân vật:** tên, vai, tính cách như `characters`. Không thêm nhân vật chính mới. Ai làm / ai nói luôn rõ tên,
  đúng như beats — "anh / cô / hắn" chỉ khi ngay trước đó đã nêu tên người đó; không đổi người làm / người nói.
- **Tự tử / tự hại chỉ kể ẩn ý** (kể cả khi beats / phác thảo viết thẳng — nền tảng giới hạn hoặc gỡ video): giữ sự
  việc, kể bằng điều còn lại (căn phòng trống, lá thư, tin "đã ra đi") và người ở lại; không nói "tự tử / tự sát /
  kết liễu đời mình", không tả cách làm, không cảnh thi thể. QA chặn khi `narration`, `subtitle_text`, `on_screen_text`
  hoặc `title` nói thẳng.
- **Đúng diễn biến:** kể đủ `beats` theo thứ tự; được thêm chi tiết, thoại, cảm xúc — không đổi kết quả của beat, không kể
  trước diễn biến của tập sau (tập sau phải kể lại, tập này bỏ sót beats của chính nó), không lộ `ending` trước tập cuối.
- **Cliffhanger của kế hoạch:** prompt có cliffhanger của tập này (khối SERIES) thì `open_loop` kể đúng khoảnh khắc đó —
  tập sau mở bằng recap dựa vào nó.
- **Cứ ≤ 8 giây phải có một curiosity beat** (`curiosity_beat: true`): twist, câu thoại bất ngờ, bí mật hé lộ, nhân vật
  sắp bị phát hiện — một điều **xảy ra**, không phải câu hỏi.
- **Kể, đừng hỏi.** Mỗi section `value` kể 1 việc: ai làm gì, ai nói gì, kết quả ra sao. Không kết section bằng câu hỏi tu
  từ ("Liệu Nam có qua ải không?"): người xem muốn xem chuyện, câu hỏi lặp lại khiến video không kể được gì. Các section
  `curiosity` + `value` có **tối đa 1** câu người dẫn hỏi người xem (thoại nhân vật trong ngoặc kép thì được hỏi).
  QA cảnh báo khi > 1 và bắt viết lại khi > 2.
- `story.question` là ghi chú của kế hoạch để tập tập trung vào 1 xung đột — người xem thấy câu trả lời qua diễn biến,
  không đọc nó ra.
- **3 giây đầu quyết định:** `hook` là một sự việc cụ thể đang xảy ra (biến cố, đối đầu, phát hiện, câu thoại gây sốc)
  khiến người xem phải biết chuyện gì tiếp theo. Không mở bằng câu sáo ("Bạn sẽ không tin…", "Câu chuyện có thật khiến…").
- **Cảm xúc qua hành động + thoại:** nhân vật khựng lại, giật mình, nói lắp, câu thoại ngắn — thay vì người dẫn kể "anh ấy rất sốc".
- **Mỗi section đẩy truyện đi tới**, căng thẳng tăng dần; bỏ mô tả thừa và chi tiết lặp.
- **Manh mối của twist:** beats có manh mối cài sẵn thì kể rõ chi tiết đó (thoáng qua, không giải thích) để lúc twist lộ
  người xem nhớ lại.
- **Câu ngắn** (≤ 25 âm tiết), động từ mạnh, ít tính từ. Không giảng giải, không rút ra bài học.
- `narration` viết số bằng chữ (cho TTS), `subtitle_text` cùng nội dung nhưng số bằng chữ số.
- `on_screen_text` ≤ 40 ký tự: tên cảnh hoặc câu thoại then chốt ("Bữa cơm ra mắt", "\"Ai cho cậu ngồi đó?\"").
- Thẻ cảm xúc VieNeu (`[cười]`, `[thở dài]`) dùng ít, ở chỗ nhân vật thật sự cười / thở dài.

## Cách làm

1. Viết `script.json`: `title`, `voice_direction` (vd "kể chuyện, hồi hộp ở hook, chậm lại ở cliffhanger"), `sections[]`
   với `id`, `kind`, `narration`, `subtitle_text`, `on_screen_text`, `curiosity_beat`. Để `start_s`/`end_s` = 0, không ghi `sources`.
2. `uv run python -m services.orchestrator.job fill <job>`: tự tính thời gian.
3. `uv run python -m services.qa.qa_script <job>`: ≥ 85 điểm và 0 lỗi chặn (truyện không bị chấm phần nguồn / số liệu).
4. Trình bày bảng: thời gian · đoạn · lời đọc · chữ trên màn hình, kèm điểm QA. Ghi checkpoint `script` awaiting_human.
