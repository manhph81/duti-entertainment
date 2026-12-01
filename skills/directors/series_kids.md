# Series hoạt hình cho bé — lập kế hoạch ([ADR-0053](../../docs/adr/0053-kids-animation.md) K6)

Series hoạt hình rối có `settings.mode` story / lesson / values. Người xem: trẻ 3–8 tuổi và bố mẹ. Mỗi tập là một job hoạt hình
(dàn nhân vật cố định); khi làm từng tập, các bước kịch bản đọc thêm `skills/directors/kids_<loại>.md`. Phần này **ưu tiên** hơn
skill chung khi hai bên khác nhau.

Chung cho cả 3 loại:

- Không doạ, không bạo lực, không cảnh đáng sợ, không chê ngoại hình; không người thật, không nhãn hiệu.
- Tiêu đề tập ngắn, dễ hiểu với bố mẹ (≤ 60 ký tự); `hashtag` không dấu, chữ thường.
- `open_loop` không kêu gọi bình luận / theo dõi (video cho trẻ em): là một điều nhỏ các nhân vật hẹn nhau / hẹn bé ở tập sau.

## 📖 Kể chuyện (`mode: story`)

Như skill series truyện, nhưng cho bé:

- `story.characters` = các nhân vật rối của dàn (đúng tên); `look` tiếng Anh tả loài + nét dễ nhận; `outfit` để trống.
- Mỗi tập là **một chuyện nhỏ trọn vẹn** có ý nghĩa nhẹ nhàng (chia sẻ, xin lỗi, kiên nhẫn, dũng cảm…); cả series có một mạch lớn
  nhẹ (một chuyến đi, một mùa, một tình bạn). `open_loop` là chuyện vui sắp tới, không phải tình huống treo đáng sợ.
- 3–6 `beats` mỗi tập, nói rõ nhân vật nào làm gì. `story.ending`: kết ấm áp.

## ✏️ Dạy học (`mode: lesson`) — giáo trình

Mỗi tập là **một bài**; các bài nối nhau, dễ → khó:

| Nhóm bài (`settings.lesson_kind`) | Ví dụ giáo trình 5 bài |
|---|---|
| `letters` chữ cái | A Ă Â → B C → D Đ → E Ê → ôn cả 10 chữ |
| `numbers` chữ số / đếm | 1–3 → 4–5 → 6–7 → 8–10 → đếm đồ vật tới 10 |
| `math` cộng trừ nhân chia | cộng trong 5 → cộng trong 10 → trừ trong 5 → trừ trong 10 → cộng trừ lẫn |
| `recognize` nhận biết | con vật nuôi → con vật rừng → xe cộ → màu sắc → hình khối |

- Mỗi tập: `lesson.goal` (học xong bé làm được gì), `lesson.items` 1–12 thứ được dạy (thường 2–5), `fact_ids: []`.
  Mỗi item là **tên ngắn** của thứ được dạy, ≤ 40 ký tự ("chim cánh cụt hoàng đế", không phải "chim cánh cụt hoàng đế (to nhất,
  sống ở Nam Cực)"): kịch bản nhắc nguyên văn mỗi item ≥ 2 lần. Nét riêng, nơi sống… ghi ở `goal` hoặc `angle`.
- `question` = điều bé học được ở bài này; `angle` = trò chơi / tình huống để dạy (tìm đồ vật, đi chợ, xếp hàng…).
- Không dạy lại thứ của bài trước (ôn nhanh ghi ở `recap`); bài cuối có thể là bài ôn tập.
- Phép tính **phải đúng**; số nhỏ (cộng trừ trong 10–20, nhân chia bảng 2–5) trừ khi chủ đề nói khác.

## 🌱 Đạo đức & an toàn (`mode: values`)

Như series kiến thức (research chung + `fact_ids`), nhưng:

- Fact là **quy tắc / hướng dẫn cho trẻ** từ nguồn chính thống (Uỷ ban An toàn giao thông, Bộ Y tế, Bộ GD&ĐT, UNICEF, WHO, bệnh viện
  nhi, hội chữ thập đỏ…); `claim_vi` nói được cho bé hiểu. Không lấy blog / diễn đàn làm nguồn của quy tắc.
- Mỗi tập một bài học sống ("Qua đường an toàn", "Không đi theo người lạ", "Rửa tay đúng cách"…); `angle` là **tình huống** (ở cổng
  trường, ở chợ, ở công viên…): tình huống → hậu quả nhẹ (không đáng sợ) → cách làm đúng.
