# Director: assets → `asset_manifest.json` (người dùng chạy · cổng duyệt)

**Mục tiêu:** có đủ giọng đọc, ảnh và nhạc nền. Đây là bước **chạy lâu**, nên người dùng chạy trên máy của họ.

## Đưa lệnh cho người dùng

```bash
./scripts/assets.sh <job>
```

Nói rõ với người dùng:

- **Thời gian dự kiến** (M1):
  - TTS: khoảng 30s.
  - Ảnh: **N × 5–7 phút**.
  - Nhạc: nếu chọn AI, lần đầu tải khoảng 10 GB nên có thể mất vài giờ; nếu dùng nhạc có sẵn thì chỉ vài giây.
- **Bước nhạc sẽ hỏi** chọn 1 (AI) hay 2 (nhạc có sẵn). Không chọn trong 10s thì mặc định là AI. Nếu job đã có sẵn file nhạc thì chế độ AI giữ nguyên file đó.
- **Không chạy việc nặng khác song song**, vì sẽ làm ảnh chậm gấp đôi.
- **Thành công khi** thấy `✅ Đủ asset — chờ duyệt contact sheet`, và `assets/contact_sheet.jpg` tự mở.
- **Ngắt giữa chừng** bằng Ctrl+C rồi chạy lại cùng lệnh: phần đã có sẽ được bỏ qua.

Sau đó **dừng**, chờ người dùng báo "xong assets <job>".

## Khi người dùng báo xong

1. `uv run python -m services.media.manifest <job>`: phải báo `complete`.
2. Đọc `assets/voice/timings.json`: tổng giọng đọc phải lệch không quá ±15% so với `script.duration_s`.
3. **Xem `assets/contact_sheet.jpg`**, và xem riêng ảnh nào đáng ngờ. Tìm: chữ lỗi, tay chân dị dạng, nhân vật lệch mô tả, sai bối cảnh.
4. Trình bày: tổng giọng đọc, số ảnh, nguồn nhạc (`music.json`), các ảnh nên làm lại. Lệnh làm lại một ảnh:
   ```bash
   ./scripts/assets.sh <job> --only images --scenes s07 --force
   ```
5. Người dùng duyệt thì ghi checkpoint `assets` completed với `human_approved=True`.

## Lỗi đã gặp (xem P0-RUNBOOK)

`.png unknown extension` (môi trường tạm của uv bị xóa), ảnh chạy rất chậm (`--low-ram`/bf16 trên M1), Pexels ngừng cấp key, Ctrl+C không dừng ACE-Step. Cả 4 lỗi đã được sửa trong tool.
