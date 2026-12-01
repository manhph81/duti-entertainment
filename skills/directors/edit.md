# Director: edit → `edit_decisions.json`

**Mục tiêu:** dựng timeline theo **thời lượng thật** của giọng đọc. Stage này chạy nhanh (dưới 1 giây), agent tự chạy.

## Cách làm

```bash
uv run python -m services.media.edit <job>
```

Tool tự làm các việc sau:
- Xếp các section nối tiếp nhau theo `assets/voice/timings.json`, cách nhau 0.25s, cuối video giữ thêm 0.8s.
- Chia thời gian của mỗi section cho các cảnh trong section đó. Clip liền nhau, không có khoảng đen.
- Cắt phụ đề theo dấu câu, tối đa 6 từ mỗi dòng, không để dòng kết thúc bằng từ nối như "có", "của", "bài kiểm"…
- Tô màu: con số và `highlight_words` (khớp đúng **cụm từ**).
- Hiện tiêu đề theo `on_screen_text`, ẩn khi đang có thẻ số.

## Kiểm tra

- In ra 15 dòng phụ đề đầu và xem có dòng nào bị ngắt giữa cụm từ không. Nếu có, thêm từ đó vào `_WEAK_END` trong `services/media/edit.py` (nhớ thêm test), hoặc sửa `subtitle_text`.
- `duration_s` phải nằm trong `brief.duration_s` ±10% (video 60s → 54–66s). Nếu không, quay lại sửa script; không cắt hay ghép video để bù.
- Ghi checkpoint `edit` completed. Tool tự ghi nếu không thiếu file nào.
