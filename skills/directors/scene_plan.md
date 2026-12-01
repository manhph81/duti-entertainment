# Director: scene_plan → `scene_plan.json` (cổng duyệt)

**Mục tiêu:** mỗi câu thoại có hình minh họa đúng ý. Nhân vật và phong cách nhất quán trong cả video (bước 4–5 của v1).

## style_bible (viết trước, dùng cho mọi prompt)

- `look`: 1 chuỗi tiếng Anh, **gắn vào cuối mọi prompt** ảnh AI. Mẫu đã dùng tốt ở 0001:
  `cinematic photoreal, vertical 9:16, moody night palette of deep teal and warm amber, soft volumetric light, shallow depth of field, subtle film grain, no text, no letters, no watermark`
- `palette`: kèm mã màu. Màu này cũng là màu highlight của phụ đề.
- `characters[]`: mô tả nhân vật **cố định**, chép **nguyên văn** vào mọi prompt có nhân vật đó. Ví dụ: `Linh, a 20-year-old Vietnamese university student, shoulder-length straight black hair, oversized heather-grey hoodie`.
  Tập của **series truyện**: `description` chỉ là mặt + tóc; trang phục viết riêng trong từng prompt theo cảnh (`Nam, <mặt + tóc>, wearing a black tuxedo, …`), cùng một buổi / một nơi thì cùng trang phục (khối SERIES trong prompt).
  Truyện (series hoặc video lẻ): mỗi cảnh là **một khoảnh khắc cụ thể có trong kịch bản**, ưu tiên khoảnh khắc cảm xúc (đối đầu, phát hiện, phản ứng) — mặt người thật, biểu cảm tự nhiên (không cường điệu), tư thế và bối cảnh thật, ánh sáng điện ảnh có bóng tự nhiên; cảnh đầu là khoảnh khắc của hook. Không vẽ poster phim hay cảnh kịch tính ngẫu nhiên.

## Mỗi cảnh (`scenes[]`, id `s01`…; truyện dài quá 99 cảnh: tiếp `s100`, `s101`…)

- `section_id`: section trong script. Section dài hơn 6s thì có thể chia 2 cảnh.
- `visual_type`:
  - `ai_image`: mặc định.
  - `text_card`: cho con số lớn, ví dụ 0,05%. Agent vẽ lúc compose, không cần prompt.
  - `stock_video`: chỉ dùng khi có key Pexels.
- `description`: mô tả tiếng Việt để người dùng duyệt.
- `prompt` (tiếng Anh), lần lượt: **chủ thể + hành động → bối cảnh → góc máy → ánh sáng → chi tiết kể chuyện** (đồng hồ chỉ giờ, đồ vật), rồi ghép `look`.
  - Không yêu cầu chữ hay số viết trong ảnh, vì model hay vẽ sai. Mọi chữ đều chèn lúc dựng.
  - Đồng hồ thì ghi kiểu "clock showing two o'clock" là được.
- `camera`, `motion`: `zoom_in` / `zoom_out` / `pan_left` / `pan_right` / `none`. Các cảnh liền nhau nên đổi kiểu chuyển động.
- `highlight_words`: từ hoặc cụm sẽ được tô màu hổ phách trong phụ đề. Phải là **cụm có thật trong `subtitle_text`**.

## Cách làm

1. Viết `scene_plan.json`, để `start_s`/`end_s` = 0.
2. `uv run python -m services.orchestrator.job fill <job>`: chia thời gian của từng section cho các cảnh trong section đó.
3. Tự kiểm: mỗi cảnh dài 2.5–7s; ≥ 60% là ảnh AI (`line.scene_ai_image_min`, ví dụ 9/14); cảnh có nhân vật dùng đúng mô tả `characters`.
4. Trình bày bảng: cảnh · giây · loại · nội dung · chuyển động, kèm tổng số ảnh AI và thời gian máy ước tính (khoảng 5–7 phút mỗi ảnh). Ghi checkpoint awaiting_human.
