# Reviewer — rubric chấm trước khi trình người dùng

Dùng **trước mọi cổng duyệt**. Phần tự động thì chạy tool. Phần cần mắt người thì agent tự xem và ghi nhận xét.

## Script: `uv run python -m services.qa.qa_script <job>`

Tool chấm thang 100 điểm và in danh sách lỗi. Có 2 mức lỗi:
- **BLOCK (chặn):** phải sửa trước khi trình người dùng.
- **WARN (cảnh báo):** nêu ra khi trình người dùng.

| Tiêu chí | Điểm | Lỗi chặn khi |
|---|---|---|
| Cấu trúc hook → … → cta | 10 | thiếu hook hoặc cta |
| Hook xong trong ≤ 5s | 15 | > 6s |
| Khoảng cách curiosity beat ≤ 8s | 15 | có khoảng > 10s |
| Thời lượng ±10% so với brief | 15 | lệch > 15% |
| Câu ngắn (≤ 25 âm tiết/câu; mỗi câu dài −3 · truyện dài > 180 s: −3 trên mỗi 20 câu, theo tỉ lệ — ADR-0056) | 10 | — |
| Section `hook`/`value` có số thì có `sources` trỏ tới fact có thật; mọi con số ≥ 10, có `%` hoặc thập phân phải có trong `research_brief.facts` | 15 | trỏ tới fact không tồn tại · thiếu `research_brief.json` · số `%`/thập phân không có trong facts (số nguyên ≥ 10 không có → cảnh báo) |
| Không dùng câu trong `avoid` (khớp cụm từ khóa) | 10 | khớp |
| `subtitle_text` có đủ và ghi số bằng chữ số | 10 | — |

**Đạt khi:** điểm ≥ `qa_script_min_score` (85) **và** 0 lỗi chặn.

## Agent tự xem (ghi vào phần trình bày)

- **Số liệu:** đối chiếu từng con số với `research_brief.facts[].claim_vi` và `caveats`. Không được nói quá phạm vi: "ở chuột", "trong một thí nghiệm", "hơn 4 lần" chứ không phải "4,2 lần".
- **Giọng điệu:** đúng `brief.tone`. Không hù dọa, không đưa lời khuyên y tế.
- **Scene plan:** cảnh dài 2.5–7s. Mô tả nhân vật trong mọi prompt giống hệt `style_bible`. Không yêu cầu chữ trong ảnh.
- **Contact sheet** (assets): không có chữ lỗi, tay chân dị dạng, nhân vật lệch mô tả.
- **Video** (compose):
  - Xem 9 frame rải đều (lệnh trong `skills/directors/compose.md`).
  - Chữ đủ dấu, không có ô vuông □.
  - Từ khóa tô màu đúng cụm.
  - Phụ đề không che mặt nhân vật ở cảnh close-up.
