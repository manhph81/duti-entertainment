# ADR-0068: Khai báo Facebook Reel khác bản gốc và cập nhật test chuyển từ nguồn

> Ngày: 2026-12-30 · Người quyết định: chủ dự án · Người soạn: agent (Claude Code)
> Trạng thái: **Chấp nhận** — chủ dự án duyệt 2026-12-30 (chat: "duyệt ADR-0068")

## Bối cảnh

`make check` đỏ 11 test. Một phần do code đã đổi mà test và bảng khai báo khác biệt với nguồn chưa theo kịp:

- `services/beat` nhận thêm link Facebook Reel, nên `beat_fetch.fetch()` nhận **URL** thay vì ID video. Schema `beat` đã có `facebook` và `source_id`, nhưng chưa có trong `STATIC_PATCHES`.
- Schema `brief` đã có khối `music_lyric` (ADR-0065) và `dub.url`, cũng chưa khai báo.
- `tests/bff/test_ui.py` dùng cờ `--experimental-default-type` của Node. Node 26 đã bỏ cờ này, nên test đỏ trên máy dùng Node mới dù code không sai.

Quy tắc 13 của `AGENTS.md`: đổi assert của test chuyển từ nguồn phải có ADR.

## Quyết định

1. Giữ Facebook Reel và `music_lyric` trong schema; khai báo bằng `STATIC_PATCHES` và một dòng ở `docs/port/BASELINE.md`.
2. `tests/beat/test_beat.py`: ba test đặt tên file giả theo ID video; assert "chỉ tải một lần" so với URL thay vì ID. Ý nghĩa của test giữ nguyên.
3. `tests/bff/test_ui.py`: kiểm cú pháp trên bản sao đặt cạnh `package.json` có `"type": "module"`, chạy được trên mọi bản Node đang dùng. Vẫn kiểm đủ mọi file `ui/js/**/*.js`.

## Hệ quả

- Test vẫn bắt được thay đổi ngoài ý muốn ở hai schema: mọi khác biệt còn lại phải khớp từng byte.
- Máy dùng Node 22 (CI) và Node 26 cho cùng kết quả.

## Phương án đã cân nhắc

- **Trả hai schema về như nguồn**: bỏ, vì sẽ làm hỏng job music-lyric và bài lấy từ Facebook Reel.
- **Bỏ qua test khi Node không có cờ**: bỏ, vì mất phần kiểm cú pháp của `ui/` cũ.
- **Ghim Node 22 trên mọi máy**: không cần cho việc này.
