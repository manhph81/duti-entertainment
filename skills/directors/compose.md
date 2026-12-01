# Director: compose → `final.mp4` + `render_report.json` (người dùng chạy · cổng duyệt)

## Đưa lệnh cho người dùng

```bash
./scripts/render.sh <job>                # final.mp4, khoảng 1–2 phút trên M1
./scripts/render.sh <job> --preview 15   # tùy chọn: xem thử 15 giây đầu
```

- **Thành công khi** thấy `✅ final.mp4` và mọi dòng QA đều `✔`. File `final.mp4` sẽ tự mở.
- **Nếu nhạc có sẵn chưa được cắt**, script sẽ hỏi có cắt ngay không.

Sau đó **dừng**, chờ người dùng báo "xong render <job>".

## Khi người dùng báo xong

1. Đọc `render_report.json`: cần `passed: true`, thời lượng `brief.duration_s` ±10% (60s → 54–66s), −14 ±1.5 LUFS, true peak ≤ −1 dBTP.
   QA máy đã soát thêm (`services/qa/video_qa.py`): khung đen, mất tiếng, định dạng đăng (chặn) và hình đứng yên > 3s (⚠ cảnh báo) — mỗi lỗi kèm giây + cảnh. Có ⚠ thì xem đúng cảnh đó.
2. **Xem 9 frame rải đều:** đọc ảnh `projects/<job>/qa/sheet.jpg` (render tự tạo; video cũ: `uv run python -m services.qa.video_qa <job>`). Xem từng frame:
   - Chữ đủ dấu tiếng Việt.
   - **Không có ô vuông □**: nếu có, nghĩa là ký tự đó font không có, phải bổ sung vào `_EMOJI` trong `services/media/overlays.py`.
   - Highlight đúng cụm.
   - Phụ đề không che mặt nhân vật.
   - Ảnh không bị vỡ khi phóng to.
3. Có lỗi thì sửa code trong `studio/`, thêm test, rồi đưa lại lệnh `render.sh`. Render lại sẽ dùng lại asset, không phải tạo lại.
4. Người dùng duyệt thì ghi checkpoint `compose` completed với `human_approved=True`.
