# Thư viện nhạc chung

Bỏ file nhạc nền dùng chung cho mọi job vào đây (mp3, m4a, wav, aac, flac, ogg). Gửi file nhạc qua LINE cũng được lưu vào đây.

- Đặt tên file theo tên bài để dễ ghi nguồn, vd `ten-bai_tac-gia.mp3`.
- Chỉ dùng nhạc có giấy phép phù hợp (ghi tên bài, tác giả, giấy phép khi đăng).
- File nhạc **không** được commit (`.gitignore`); chỉ README này được commit.
- Đổi thư mục: `music.library_dir` trong `config/studio.yaml` hoặc biến môi trường `STUDIO_MUSIC_DIR`.

Xem gợi ý đoạn cắt cho một job: `./scripts/music_suggest.sh <job>`.
