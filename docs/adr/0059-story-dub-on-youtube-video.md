# ADR-0059: Lồng tiếng truyện lên video YouTube đã tách lời — pipeline `story-dub`

> Ngày: 2026-12-09 · Người quyết định: chủ dự án · Người yêu cầu: chủ dự án (chat: "Tôi đưa câu truyện như file docs/prompts/story.md và 1 url Youtube. sẽ thực hiện tách lời khỏi video, sau đó lồng tiếng đọc truyện trong file story vào video đã tách lời") · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận** (2026-12-09, chủ dự án — chat: "Duyệt ADR-0059") — 5 câu hỏi của bản đầu chốt cùng ngày (mục *Chủ dự án đã chốt*)
> Liên quan: [docs/STORY-DUB-PLAN.md](../STORY-DUB-PLAN.md) (kế hoạch), [docs/BEAT-PLAN.md](../BEAT-PLAN.md) + [KARAOKE-PLAN.md](../KARAOKE-PLAN.md) (tách beat, karaoke), [docs/ANIMATION-PLAN.md](../ANIMATION-PLAN.md) + `pipelines/animation.yaml` (mẫu cho pipeline thứ hai có màn riêng), [ADR-0018](0018-cut-cross-service-imports.md) (port giữa service), [ADR-0050](0050-long-story-video.md) (video > 3 phút = video thường), [ADR-0036](0036-auto-publish-on-create.md) (không tự đăng), AGENTS.md quy tắc 3, 5, 7

## Bối cảnh

Chủ dự án muốn đưa vào **một truyện viết sẵn** (vd `docs/prompts/story.md`: 33 đoạn, ≈ 2.400 âm tiết) và **một link YouTube**. Studio:

1. tải video, **bỏ lời nói / giọng hát** trong tiếng của video, giữ hình + nhạc nền + tiếng động;
2. **đọc nguyên văn truyện** bằng giọng AI đã chọn, lồng lên video đó, có **phụ đề chạy chữ kiểu karaoke**;
3. đi qua **cổng duyệt** và **đăng bài** như các job khác.

Studio đã có gần đủ mảnh:

| Mảnh | Có sẵn ở | Ghi chú |
|---|---|---|
| Link YouTube → `video.mp4` (≤ 15 phút, ≤ 500 MB, ≤ 1080p) | `services/beat/beat_fetch.py`, `beat.fetch(bid, video=True)` | chỉ nhận mã video 11 ký tự |
| Tách giọng khỏi tiếng → `beat.wav` (+ `removed.mp3`), nhiều model | `beat.split` — Demucs `htdemucs` mặc định, `demucs_ft` / `mdx` / `roformer` | ~14 s / 4 phút trên RTX 3050 |
| Đọc từng section → wav + thời lượng thật, giọng riêng của job | `services/media/tts.py` + `voice_choice` (`voice.json` của job) | VieNeu / ZeroTTS / Kokoro (tiếng Anh) |
| Thời điểm thật của từng âm tiết | `services/media/align.py` (Whisper) → `assets/voice/words.json` | đúng thứ karaoke cần |
| Trộn giọng + nhạc hạ khi có lời, −14 LUFS | `compose.final_pass`, `anim_job` (`sidechaincompress`) | đồ thị ffmpeg đã kiểm |
| Pipeline thứ hai có màn riêng, khung 9:16 / 16:9 | Hoạt hình 2D: `pipelines/animation.yaml`, `brief.pipeline` / `brief.aspect`, `apps/app/app/anim/` | runner chạy bước công cụ (`ANIM_TOOLS`) |
| Đăng bài, video > 3 phút = video thường | saga Publish, preflight (ADR-0050) | người bấm |

Truyện mẫu đọc hết ≈ 2.400 / 4,75 ≈ **505 s giọng + nghỉ ≈ 9 phút**; video YouTube dài ngắn bất kỳ.

## Chủ dự án đã chốt (2026-12-09, chat)

1. **Hình thức**: "công cụ riêng kết hợp Tách beat và hoạt hình 2D, có loại job có duyệt và đăng bài" → màn riêng như Hoạt hình 2D, nguồn từ Tách beat, mỗi lần làm là **một job** của pipeline mới, có cổng duyệt + đăng.
2. **Video ngắn hơn lời đọc**: lặp video.
3. **Khung hình**: chọn như các job khác (9:16 / 16:9).
4. **Phụ đề**: như karaoke (chữ sáng dần theo lời đọc).
5. **Giọng đọc**: chọn được.

## Quyết định

1. **Pipeline mới `pipelines/story-dub.yaml`** (`brief.pipeline = "story-dub"`), các stage:

   | Stage | Làm gì | Ai | Cổng |
   |---|---|---|---|
   | `intake` | brief: truyện → `story.md` của job, link / bài Tách beat, khung, giọng, ngôn ngữ, kiểu phụ đề, mức nhạc nền, nguồn quyền dùng | app / agent | — |
   | `source` | tải video + tách lời qua `BeatPort` (dùng lại bài đã tách nếu có), **chép** `video.mp4` + tiếng đã tách vào `assets/source/` (job tự chứa đủ) → `source.json` | runner (GPU, `gpu-lock`) | **người duyệt**: nghe tiếng đã tách / phần đã bỏ, đổi model tách nếu còn lời |
   | `script` | **không model**: truyện → `script.json` (mỗi section 1 khúc ≤ 45 âm tiết; `narration` = chữ đọc đã chuẩn hoá số, `subtitle_text` = chữ gốc), kiểm **nguyên văn** (mọi câu có mặt, đúng thứ tự) | runner | **người duyệt**: đọc chia câu, sửa chữ đọc |
   | `voices` | `tts.py` nguyên trạng, giọng của job (`voice_choice`) | runner / người dùng chạy tay | — |
   | `align` | `align.py` nguyên trạng → thời điểm từng âm tiết | runner | — |
   | `render` | khớp độ dài + khung + phụ đề karaoke + trộn → `final.mp4` + `render_report.json` | runner / người dùng chạy tay (mã hoá lại vài phút) | QA tự động; bản cuối qua **Duyệt & đăng** như video lẻ |
   | `package` | caption theo truyện (model), nhãn giọng AI, ghi nguồn video | model | — |

   Thứ tự, cổng, lệnh của từng stage chỉ khai báo trong yaml (quy tắc 5). Runner hiện rẽ nhánh `pipeline == "animation"` ở vài chỗ (`runner.py`, `invalidate.py`, `fixes.py`): đổi thành đọc khoá `tool:` của stage trong yaml cho cả hai pipeline thay vì thêm `== "story-dub"`. Nếu đụng code workflow Temporal → patch + test replay.
2. **Đọc nguyên văn, không model viết lại.** Tách đoạn → câu → khúc ≤ 45 âm tiết (câu dài cắt ở dấu phẩy). Nghỉ 0,25 s sau câu, 0,7 s sau đoạn (ghi vào `pause_after` của section). Sửa 1 câu chỉ đọc lại câu đó (`voice_hash` đã có).
3. **Giọng chọn được**: ô giọng lấy danh sách Kho giọng (VieNeu + Kokoro khi ngôn ngữ là tiếng Anh), có *Đọc thử*; lưu như `voice.json` của job, đổi giọng sau khi tạo = các bước từ `voices` về "chưa làm" (quy tắc 7).
4. **Khớp độ dài** (bước `render`):
   - video ngắn hơn lời: **lặp video** (nối N vòng, chuyển mờ 0,5 s ở chỗ nối), tiếng nền lặp cùng điểm nối (`acrossfade`);
   - video dài hơn lời: cắt ở cuối lời + 2 s, mờ dần 1,5 s;
   - tuỳ chọn `start_s` / `end_s` của video gốc (bỏ logo, lời chào).
5. **Khung hình**: `brief.aspect` 9:16 / 16:9 như hoạt hình. Video gốc khác khung → `fit_mode`: **phông mờ** (mặc định: video gốc ở giữa, nền là chính nó phóng to + làm mờ) hoặc **cắt giữa** (lấp đầy khung). 1080×1920 hoặc 1920×1080, 30 fps.
6. **Phụ đề karaoke**: 1–2 dòng, chữ của câu đang đọc hiện sẵn, **từng âm tiết đổi màu đúng lúc được đọc** (thời điểm lấy từ `words.json`; thiếu Whisper → ước theo âm tiết, ghi vào `render_report.notes`). Vẽ bằng ASS `\kf` qua libass của ffmpeg (đã có trên máy WSL hiện tại; `make doctor` thêm dòng kiểm `ffmpeg -filters` có `ass`); máy không có libass → dự phòng ảnh PNG từng trạng thái chữ bằng Pillow (cùng font / vùng an toàn của `overlays.py`). Kèm `subs.srt` để tải / đăng. Tắt được (ô *Phụ đề*).
7. **Trộn**: giọng + tiếng nền đã tách hạ −12 dB (chỉnh −24…0) + ducking `sidechaincompress` như `anim_job`, loudnorm −14 LUFS, đỉnh −1,5 dBTP.
8. **Màn riêng "Lồng tiếng truyện"** trên app Expo (`apps/app/app/dub/`, nhóm *Sáng tạo*), cách làm như Hoạt hình 2D: tab *Tạo* (form) + tab *Danh sách* (job `story-dub`); xem / duyệt / đăng trên trang job chung `app/videos/[id].tsx` (bước lấy theo pipeline). Ở *Tách beat*, bài có video có nút **Lồng tiếng truyện** → mở màn này với bài đã chọn. Tạo job qua `POST /api/jobs` thêm `pipeline: "story-dub"` + trường mới (giữ path / hình JSON, chỉ nới miền — P-2).
9. **Bản quyền & đăng bài**: mỗi job ghi nguồn video (*video của tôi* / *có giấy phép* / *chỉ dùng riêng*) như `.licence.json` của thư viện nhạc. Preflight **chặn đăng** khi *chỉ dùng riêng*; caption ghi nguồn video + nhãn giọng AI. Đăng vẫn cần người bấm (ADR-0036); > 3 phút = video thường (ADR-0050).
10. **Capability**: `source` + `voices` = `media.local_models` (như `beat_*`, `tts_try`), `render` = `media.cpu`; không thêm dòng mới. Ở `hosted` chỉ chạy khi worker media trên máy gắn vào.
11. **Ranh giới**: pipeline lấy video / tiếng tách qua `BeatPort` (thêm hàm còn thiếu bằng `tools/arch/gen_port.py`), không đọc thư mục `_beat/` trực tiếp; module mới `services/media/dub.py`; `tts.py` / `align.py` không sửa (file port từ nguồn).

## Hệ quả

- **Được**: truyện + link → job ~9 phút có giọng kể đã chọn, phụ đề karaoke, khung 9:16 / 16:9, cổng duyệt, đăng bài — dùng lại Tách beat, TTS, Whisper, trang job, saga Publish.
- **Rủi ro**:
  - Demucs tách theo *giọng*: tiếng cười, la hét có thể mất theo; lời nói to có thể còn vết → cổng `source` để nghe và đổi model.
  - Chữ / phụ đề cháy sẵn trong hình gốc không xoá được; ở 9:16 *phông mờ* chúng nhỏ đi.
  - Lặp video dài (video 1 phút cho truyện 9 phút = 9 vòng) dễ nhàm — app cảnh báo khi > 3 vòng.
  - Thêm pipeline thứ ba: phải gỡ các chỗ runner hard-code `animation` (có test cho cả hai pipeline cũ).
  - Bản quyền video gốc: đăng lại video người khác dễ bị Content ID / gỡ — chặn bằng nguồn quyền dùng.
- **Khác nguồn**: tính năng mới → SPEC "Nhật ký thay đổi yêu cầu", PLAN dòng mới, `docs/port/BASELINE.md` "Khác biệt có chủ ý"; golden P-2 không đổi (mặc định `shorts-viral`, trường mới tuỳ chọn).

## Phương án đã cân nhắc

| | Phương án | Vì sao không chọn |
|---|---|---|
| A (bản đầu) | Công cụ riêng `projects/_dub/<id>/`, không job | Chủ dự án muốn có duyệt + đăng như job |
| C | Truyện dài ADR-0050, thay ảnh AI bằng video YouTube | Model viết lại truyện (không nguyên văn); có research / proposal không cần |
| Phụ đề PNG từng chữ làm cách chính | Không cần libass | ≈ 2.400 âm tiết → hàng nghìn ảnh + lớp overlay; chỉ giữ làm dự phòng |
| Lặp video ping-pong (xuôi rồi ngược) | Không giật ở chỗ nối | Hình chạy ngược (người đi lùi) lộ rõ; chuyển mờ đơn giản hơn |
