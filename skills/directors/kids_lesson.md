# ✏️ Dạy học cho bé — hoạt hình rối ([ADR-0053](../../docs/adr/0053-kids-animation.md) K4)

Job hoạt hình có `brief.mode = "lesson"` và `brief.lesson_kind`:

| `lesson_kind` | Dạy gì | Ví dụ `items` |
|---|---|---|
| `letters` | chữ cái (âm, hình chữ, từ bắt đầu bằng chữ đó) | `["A", "Ă", "Â"]` |
| `numbers` | chữ số, đếm | `["1", "2", "3"]` |
| `math` | cộng trừ nhân chia (số nhỏ, có đồ vật để đếm) | `["2 + 1 = 3", "3 + 2 = 5"]` |
| `recognize` | nhận biết con vật, xe cộ, đồ vật, màu, hình | `["con voi", "xe cứu hoả"]` |

Người xem: trẻ 3–8 tuổi và bố mẹ. Phần này **ưu tiên** hơn skill chung khi hai bên khác nhau — nhất là quy tắc "không nói với
người xem" và "không nhắc lại" của Giải mã: bài học **được** nói với bé và **được** lặp lại.

## Bước research — giáo án (không cần nguồn cho chữ / số / phép tính)

`research_brief.json` hợp lệ schema:

- `facts: []` (nhận biết con vật / đồ vật: được thêm fact có nguồn nếu nói một đặc điểm thật, vd "voi dùng vòi để uống nước").
- `lesson`: `kind` = `brief.lesson_kind` · `goal` (xem xong bé làm được gì) · `items` 1–12 thứ, **vừa sức** cho 60 s (thường 3–5) ·
  `steps` ≥ 3 bước dạy (cho xem → đọc cùng → hỏi bé → chờ → khen / sửa nhẹ → ôn lại) · `questions` các câu hỏi bé.
- `angles`: ≥ 3 cách dạy khác nhau (trò chơi, câu chuyện nhỏ, bài hát vần) với `fact_ids: []`; `avoid`: lỗi hay gặp (vd đọc "bê"
  thay vì "bờ").
- Phép tính **phải đúng**; số nhỏ (≤ 20 cho cộng trừ, bảng 2–5 cho nhân chia) trừ khi chủ đề nói khác.

## Bước kịch bản

- Nhân vật **được nói với bé**: "Bé đếm cùng tớ nhé!", "Bé thử đoán xem đây là chữ gì?". Sau mỗi câu hỏi bé, câu kế tiếp
  của nhân vật bắt đầu bằng lời đáp / khen ("Đúng rồi! Là chữ A!") — bước Phân cảnh để một quãng dừng (`pause_after` 1,5–2 s) cho
  bé trả lời.
- Dạy đúng `research_brief.lesson.items` theo thứ tự; **mỗi item được nói ≥ 2 lần** (lặp là cách học).
- Chữ / số / phép tính hiện **to** trên màn: ghi vào `on_screen_text` của câu đó ("A", "3 + 2 = 5") — bước Phân cảnh làm thành thẻ chữ.
- Nhận biết con vật / xe cộ / đồ vật: `show` {subject, query} ở câu nhắc tới lần đầu → bé xem ảnh thật.
- `narration` đọc số bằng chữ ("ba cộng hai bằng năm"), `subtitle_text` ghi chữ số ("3 + 2 = 5").
- Không kêu gọi bình luận / theo dõi / đăng ký (video cho trẻ em). Câu cuối: ôn lại tất cả items + khen bé.

## Bước phân cảnh

- Mỗi `on_screen_text` của kịch bản → 1 thẻ chữ `{"kind": "note", "text": …}` ở cảnh chứa câu đó, `at` gần lúc câu được nói.
- Câu hỏi bé: `pause_after` 1,5–2 s để bé kịp trả lời.
