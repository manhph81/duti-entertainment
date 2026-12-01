# Biên bản nghiệm thu

Mỗi lớp nghiệm thu do người dùng chạy thật ghi một biên bản ở đây (SPEC, README §11). Agent soạn mẫu và kiểm output (ffprobe, âm lượng, schema, log) **sau khi** người dùng báo đã chạy xong. Chỉ chủ dự án điền ô *Kết luận*.

| Biên bản | Lớp SPEC | PLAN | Trạng thái |
|---|---|---|---|
| [P-7-user.md](P-7-user.md) | P-7 Nghiệm thu người dùng | 7.3 (+ 7.3b TikTok) | 🟡 13 / 19 dòng đạt (agent kiểm 2026-12-09 từ job đã làm), còn 6 dòng người chạy |
| [7.2-tuan-dung-that.md](7.2-tuan-dung-that.md) | 1 tuần dùng thật trên đích (ADR-0052) | 7.2 | 🟡 ngày 2 / 7 (từ 2026-12-08) |
| [P-8-app.md](P-8-app.md) | P-8 UI mới (Expo) web + Android | U4, U5 | ⬜ mẫu, chưa chạy |
| `P-8-ios.md` | P-8 iOS | U4b | ⏸ hoãn (SPEC 2026-12-07: chưa có Apple Developer Program) |
| `P-9-hosted.md` | P-9 Hosted | 8.8 | ⏸ chờ G8.5 (AWS staging) |

Cách ghi một dòng kiểm:
- **Kết quả:** ✅ đạt · ❌ không đạt (ghi lỗi, mở việc sửa) · ⏸ hoãn (ghi lý do + ai quyết).
- **Bằng chứng:** số job, đường dẫn file trong `projects/<job>/`, link bài đăng, ảnh chụp màn hình (để trong `docs/acceptance/evidence/`, không chứa token / mật khẩu / số điện thoại).
- Ngày theo dạng `YYYY-MM-DD`, máy chạy (WSL2 / macOS / iPhone … / Android …).
