# Tiếng động chuyển cảnh

Studio tự tạo 3 âm thanh bằng ffmpeg vào `_builtin/` (không tải, không cần ghi nguồn):

| Tên | Dùng khi |
|---|---|
| `whoosh` | Sang đoạn mới (hook → curiosity → value…) |
| `swish` | Đổi cảnh trong cùng đoạn (nhẹ hơn) |
| `pop` | Thẻ số (text card) hiện ra |

Muốn dùng âm thanh khác: bỏ file `whoosh.*`, `swish.*` hoặc `pop.*` (wav, mp3, ogg, m4a, flac) vào thư mục này. File của bạn được dùng thay âm thanh có sẵn.
**Chỉ dùng âm thanh có giấy phép cho phép**. CC0 (vd các gói của Kenney) là đơn giản nhất vì không cần ghi nguồn.

Bật / tắt, âm lượng: `sfx` trong `config/studio.yaml`. Xem đang dùng file nào: `uv run python -m studio.tools.sfx --list`.
