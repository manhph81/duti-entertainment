# P-7 — Nghiệm thu người dùng (PLAN 7.3)

Tiêu chí: SPEC P-7, gồm P0 / P1 / P3 / Đăng bài kế thừa từ nguồn (SPEC, mục *Kế thừa từ nguồn*). Profile `local`.

- Máy: WSL2 (native `./run.sh` 2026-12-01 → 12-07, Docker `compose` từ 12-07) · Ngày bắt đầu: 2026-12-01 · Commit: `…`
- Người chạy: chủ dự án · Agent kiểm output: 2026-12-09, từ các job đã làm thật trên đích (không chạy lại gì) — ffprobe `final.mp4`,
  `render_report.json`, `qa/*.json`, validate mọi artifact + checkpoint theo `schemas/`, sự kiện trong `projects/studio.db`, log runner, `make secrets`
- Chỉ tính job làm trên **đích**. Job 0009–0045 là dữ liệu chép từ nguồn (`make migrate`, `projects/_migrate/map.json`) — không làm bằng chứng.

## 1. Ba video giao qua LINE (P0, P1, P3)

| # | Kiểm | Cách làm | Agent kiểm sau khi chạy | Kết quả | Bằng chứng |
|---|---|---|---|---|---|
| 1.1 | Video 1 từ LINE tới link `final.mp4` | Nhắn chủ đề cho OA, duyệt các cổng trên LINE | `ffprobe`: 1080×1920, 30 fps, độ dài ±10 %; có giọng + phụ đề + nhạc | ✅ | job 0001 (2026-12-01, LINE, tự duyệt): 1080×1920, 30 fps, h264 + aac, 57,76 s / 60 s; QA render đạt |
| 1.2 | Video 2 | như 1.1 | như 1.1 | ✅ | job 0002 (2026-12-01, LINE): 56,16 s / 60 s, QA render đạt |
| 1.3 | Video 3 | như 1.1 | như 1.1 | ✅ | job 0003 (2026-12-01, LINE, **cổng proposal + assets duyệt tay** trên LINE: `approved_by: human`): 57,2 s / 60 s, QA render đạt |
| 1.4 | QA script ≥ 85, 0 lỗi chặn, cả 3 video liên tiếp | — | `./scripts/job.sh qa <job>` từng job | ✅ | `qa/script_review.json`: 0001 = 100, 0002 = 100, 0003 = 95; 0 lỗi chặn (cả 14 job làm trên đích từ 0046: 92–100) |
| 1.5 | Âm lượng −14 ±1.5 LUFS, true peak ≤ −1 dBTP | — | `ffmpeg … loudnorm` trên `final.mp4` | ✅ | `render_report.json`: −14,2 / −14,3 / −14,3 LUFS; −1,5 / −1,5 / −1,4 dBTP |
| 1.6 | Mỗi stage có artifact hợp lệ schema + checkpoint; `job next` đúng bước | — | validate `projects/<job>/` | ✅ | 0001–0003: 17/17 file hợp lệ (artifact + checkpoint); 0046–0060: 14–18 file / job, 0 lỗi |

## 2. Ngắt giữa chừng rồi chạy tiếp (P1, P3)

| # | Kiểm | Cách làm | Agent kiểm | Kết quả | Bằng chứng |
|---|---|---|---|---|---|
| 2.1 | Ngắt lúc tạo asset → chạy lại không làm lại phần đã xong | Tắt gateway khi đang tạo ảnh / giọng, bật lại | trace job: bước xong không chạy lại; file cũ giữ nguyên (mtime) | ✅ | job 0053, 2026-12-08 07:53: studio khởi động lại giữa bước assets (`machine_restart`, runner_error `CancelledError` ở `_assets`) → tự chạy tiếp; `assets/runner.log`: 15 đoạn giọng “giữ file cũ”, ảnh “đã có, bỏ qua”; video 64,3 s QA đạt |
| 2.2 | Ngắt lúc render → kết quả giống hệt | Tắt khi đang render, bật lại | `final.mp4` đạt như 1.1 | ✅ | job 0054 (truyện dài), 2026-12-08 15:50: khởi động lại giữa lúc render → render chạy lại (`build/runner.log` 08:50:31 UTC), bản v1 684,94 s, QA render 10/10. Không so từng byte với một bản không bị ngắt |
| 2.3 | Hết quota → tạm dừng rồi tự chạy tiếp | Giả lập hết quota (docs/P3-LINE.md) | trạng thái `paused` → tự chạy lại, có tin LINE | ⬜ | chưa có lần hết quota nào trên đích (lần `model_quota` của 0017 / 0019 ngày 2026-11-24/25 là ở nguồn). Cần giả lập |

## 3. Đăng thử 3 nền tảng (Đăng bài)

| # | Kiểm | Cách làm | Agent kiểm | Kết quả | Bằng chứng |
|---|---|---|---|---|---|
| 3.1 | YouTube: đăng bằng UI, đúng caption, nhãn AI bật | Bấm Đăng (riêng tư / không công khai) | `publish.json` hợp lệ schema, có link | ✅ | job 0054 bản v2, 2026-12-09 01:04: `by: human`, `ai_label: true`, công khai, tải đủ 282 604 326 / 282 604 326 byte, `publish.json` hợp lệ — https://www.youtube.com/watch?v=V0W7GLgciVg |
| 3.2 | Facebook: đăng / hộp nháp, có nhắc bật nhãn AI tay | Bấm Đăng | như 3.1 | ⬜ | chưa kết nối Facebook (chỉ còn 1 lượt OAuth bỏ dở, đã hết hạn) |
| 3.3 | TikTok: **chỉ hộp nháp** — Direct Post công khai chờ TikTok duyệt app (PLAN 7.3b, đang hoãn) | Bấm Đăng → vào hộp nháp TikTok | `publish.json` trạng thái nháp | ⬜ | chưa kết nối TikTok |
| 3.4 | Không đăng khi chưa có người bấm | Job xong mà không bấm Đăng / không tick Tự đăng | không có bài mới | ✅ | 14 job xong trên đích từ 0046 (gồm 0056–0060 tự duyệt): không có bài nào; bài duy nhất (0054) `by: human` |
| 3.5 | Ngắt giữa lúc tải lên → tải tiếp, không bài trùng | Tắt gateway khi đang tải lên | 1 bài duy nhất | ⬜ | chưa thử trên đích |
| 3.6 | Hẹn giờ đúng (YouTube / Facebook do nền tảng giữ lịch, TikTok gateway đăng đúng giờ) | Hẹn 10–15 phút | giờ đăng thực tế | ⬜ | chưa thử trên đích (lịch series S08 ngày 2026-11-25 là ở nguồn) |
| 3.7 | Không token trong log / API / `publish.json` | — | `make secrets` + quét `projects/_logs/` | ✅ | 2026-12-09: `make secrets` 0 phát hiện; `projects/_logs`, `_traces`, `publish.json`, log runner: 0 file có mẫu token (Google `ya29.`, Facebook `EAA…`, `Bearer …`, `sk-ant-`, `access_token` / `refresh_token`) |

## 4. Karaoke, game, hoạt hình

| # | Kiểm | Cách làm | Agent kiểm | Kết quả | Bằng chứng |
|---|---|---|---|---|---|
| 4.1 | Karaoke 1 bài: tách beat → video karaoke → hát + chấm điểm | Tách beat từ file / link, mở trang hát, ghi âm 1 lần | file beat + video karaoke tồn tại, lần hát có điểm | ⬜ | `projects/_beat/20261201-181738-602f`: beat + `karaoke.mp4` + 5 lần hát có điểm (2026-12-01 18:39, 45 điểm) — chưa rõ làm trên đích hay nguồn (ngày đó cả hai cùng chạy); cần chủ dự án xác nhận hoặc hát 1 bài mới |
| 4.2 | Game Duti Paint chạy | Mở `/ui/game` (web) | — | ✅ | chủ dự án xem `/ui/game` trên Chrome đạt, 2026-12-07 (PLAN U3) |
| 4.3 | 1 tập hoạt hình làm trọn, chủ đề → `final.mp4`, 1 nhân vật rối đã duyệt | Tab Hoạt hình → Sản xuất | `ffprobe` + `qa_animation` đạt | ✅ | job 0056–0060 (2026-12-09, series S13 + 2 video lẻ, dàn rối đã duyệt): 1080×1920, 30 fps, h264 + aac, 58,9–68,6 s, QA render đạt cả 5, QA kịch bản 100 (0059 có thêm `qa/animation_review.json` đạt) |

## Kết luận (chủ dự án)

- [ ] Đạt P-7 · [ ] Đạt, trừ TikTok Direct Post công khai (chỉ hộp nháp, theo dõi ở 7.3b) · [ ] Không đạt
- Ghi chú: … *(agent 2026-12-09: còn ⬜ 2.3 hết quota, 3.2 Facebook, 3.3 TikTok hộp nháp, 3.5 ngắt lúc tải lên, 3.6 hẹn giờ, 4.1 karaoke)*
- Ngày · người duyệt: …
