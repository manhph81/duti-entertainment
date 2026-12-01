# PLAN — P0 (lưu trữ, xong 2026-11-13 — chỉ còn kiểm tra WSL2 thật)

| # | Việc | Ai | Trạng thái |
|---|---|---|---|
| 1 | Tầng 1–2: AGENTS, CLAUDE, MAP, SPEC, PLAN, .gitattributes, .env.example, config | Agent | ✅ |
| 2 | `studio/platform.py` + `checkpoint.py` + `schemas.py` + 4 schema + test | Agent | ✅ 25 test pass (macOS) |
| 3 | Chuẩn bị môi trường | Người dùng | ✅ macOS · ⬜ **WSL2 chưa chạy thật** (mới thử Linux trong container Ubuntu) |
| 4 | Runbook bước 2: A/B test TTS (tải model) | **Người dùng chạy** | ✅ macOS — cả 2 được người dùng đánh giá “tuyệt vời” |
| 5 | Chốt `tts.provider` | Agent | ✅ **VieNeu** (RTF 0.43 vs ZeroTTS 0.91, 25 vs 8 giọng, Apache-2.0); ZeroTTS dự phòng |
| 6 | Schema đủ 9 artifact | Agent | ✅ |
| 7 | Tool assets: tts ✅ (chạy thật: 57.2s giọng, 19s xử lý) · images (mflux) · stock (Pexels) · music (ACE-Step) · manifest + contact sheet — `scripts/assets.sh` | Agent | ✅ code · 🟡 images/stock/music chưa chạy thật |
| 8 | Job 0001: intake → research → proposal → script → scene_plan | Agent + người dùng | ✅ |
| 9 | Job 0001: assets (12 ảnh, nhạc cắt 0:30–1:30.5) + render final.mp4 (103s, QA đạt) | Người dùng | ✅ |
| 10 | Kiểm tra final.mp4, package `captions.md`, bảng đo đạc | Agent | ✅ render lại 77.8s, 2 lỗi chữ đã hết |

## Đối chiếu SPEC P0 (2026-11-13)

| # | Tiêu chí | Kết quả |
|---|---|---|
| 1 | `make check` xanh trên macOS và WSL2 | ✅ macOS (42 test) · ✅ Ubuntu container · ⬜ WSL2 thật |
| 2 | `make doctor` đúng nền tảng | ✅ macOS · ⬜ WSL2 thật |
| 3 | A/B TTS + chốt engine | ✅ VieNeu (Trúc Ly) |
| 4 | Mọi stage qua schema + cổng duyệt có `human_approved` | ✅ 9/9 stage completed |
| 5 | final.mp4 1080×1920, 30 fps, 54–66s, giọng + phụ đề + nhạc, −14 LUFS | ✅ 60.5s, −14.3 LUFS, −1.4 dBTP |
| 6 | Bảng đo đạc + chốt `max_videos_per_day` | 🟡 đã đo thời gian máy (~75–90 phút/video, ảnh chiếm ~90%); token Claude chưa đo → giữ `max_videos_per_day: 3` |
