# Lồng tiếng truyện: truyện viết sẵn + link YouTube → job có duyệt + đăng

> Quyết định: [ADR-0059](adr/0059-story-dub-on-youtube-video.md) — **Chấp nhận** 2026-12-09 (job có duyệt + đăng, lặp video, chọn khung, phụ đề karaoke, chọn giọng).
> Đầu vào mẫu: [docs/prompts/story.md](prompts/story.md) — 33 đoạn, ≈ 2.400 âm tiết → ≈ 505 s giọng (4,75 âm tiết/giây) + nghỉ ≈ **9 phút**.

## Luồng (pipeline `story-dub`)

```
App: màn "Lồng tiếng truyện"  (hoặc nút ở Tách beat)
  truyện + link | bài Tách beat · khung 9:16/16:9 · giọng · phụ đề · nhạc nền dB · nguồn quyền dùng
        │  POST /api/jobs {pipeline: "story-dub", …}
        ▼
intake ─► source ──────────────► script ─────────────► voices ─► align ─► render ───────────────► package ─► (Đăng: người bấm)
          BeatPort: fetch video  truyện → section      tts.py    Whisper  lặp/cắt video, khung,     caption,
          + Demucs, chép vào job nguyên văn, chuẩn hoá  giọng job words    karaoke ASS, trộn ducking  nguồn video
          [người duyệt: nghe]    [người duyệt: đọc]                       −14 LUFS → final.mp4       + nhãn AI
                                                                          [Duyệt & đăng bản cuối]
```

Trong `projects/<job>/` (như job thường, thêm):

| File | Nội dung |
|---|---|
| `story.md` | truyện đã làm sạch (chép từ form) |
| `brief.json` | thêm `pipeline: story-dub`, `aspect`, `dub: {link \| beat_id, start_s, end_s, fit_mode, music_db, subtitles, licence}` |
| `source.json` + `assets/source/video.mp4`, `bed.wav`, `removed.mp3` | nguồn đã tách lời (chép từ Tách beat), model tách, thời lượng — `schemas/source.schema.json` |
| `script.json` · `lines.json` | section = khúc đọc (`narration` chuẩn hoá số, `subtitle_text` chữ gốc) — schema hiện có · đoạn của từng section + nghỉ sau nó, sha của truyện / script (giữ bản sửa tay) — `schemas/dub_lines.schema.json` |
| `assets/voice/*.wav`, `timings.json`, `words.json` | từ `tts.py`, `align.py` nguyên trạng |
| `build/dub/subs.ass`, `subs.srt` · `final.mp4` · `render_report.json` | phụ đề · video cuối · QA |

## Các bước

| Bước | Nội dung | Ai | Xong khi |
|---|---|---|---|
| **D0** | **Thử thật trước khi code** bằng công cụ có sẵn: (1) `./scripts/beat.sh run "<link>" --video` → nghe `removed.mp3`, xem `karaoke.mp4`: lời đã sạch chưa, nhạc / tiếng động còn đủ không (nếu còn lời: `./scripts/beat.sh split <id> --model demucs_ft`); (2) đọc thử 3 đoạn đầu `story.md` bằng *Đọc thử* trong Kho giọng với 2–3 giọng → đo âm tiết/giây, thời gian máy, câu dài có vấp không, số ("2 giờ sáng", "3 năm tù", "hàng chục tỷ") đọc đúng không. Gửi agent đường dẫn bài beat + giọng đã chọn | **N** chạy → A ghi *Kết quả D0* | biết Demucs đủ sạch với loại video bạn dùng; tốc độ đọc thật; chữ cần chuẩn hoá |
| D1 | **Pipeline + contracts**: `pipelines/story-dub.yaml` (7 stage, cổng, `tool:` lệnh từng stage); `libs/contracts/pipeline.py` `PIPELINES` thêm `story-dub`; `schemas/brief.schema.json` (`pipeline`, khối `dub`, `aspect` cho cả `story-dub`), `schemas/source.schema.json`; runner / `invalidate.py` / `fixes.py` đọc `tool:` của yaml thay cho rẽ nhánh `== "animation"` (test: hoạt hình + shorts chạy y như cũ, golden-replay khớp); `job new --pipeline story-dub --story <file> --link <url>`. Workflow Temporal đổi → patch + test replay | A | ✅ 2026-12-09 code + `tests/orchestrator/test_story_dub_pipeline.py` (23 test); runner đọc `tool:` cho cả hoạt hình (argv cũ giữ nguyên), không đổi workflow Temporal · còn **N** `make check` |
| D2 | **`services/media/dub.py` — source + script** (không model): `source <job>` (BeatPort `add_link` → `fetch(video=True)` → `split`, dùng lại bài đã tách; chép vào `assets/source/`; idempotent theo `video_id` + model) · `script <job>` (`split_story`: đoạn → câu → khúc ≤ 45 âm tiết; chuẩn hoá số cho `narration`; `pause_after` 0,25 / 0,7 s; kiểm nguyên văn: ghép `subtitle_text` = truyện gốc bỏ khoảng trắng). Thêm hàm BeatPort còn thiếu bằng `tools/arch/gen_port.py`. Test `tests/media/test_dub.py`: chia câu `story.md` (không mất / lặp câu, khúc ≤ 45 âm tiết, ngoặc kép giữ nguyên), số đọc đúng, BeatPort giả | A | ✅ 2026-12-09: `dub.py source · lines · align` + `schemas/source.schema.json`, `dub_lines.schema.json`, `tests/media/test_dub.py` (10 test). Khác bản kế hoạch: (1) bước tên `lines` (tên `script` đã là bước sáng tạo ở nhiều nơi); (2) tải / tách chạy bằng lệnh của Tách beat (`./scripts/beat.sh fetch … --video` · `split … --model …`), đọc kết quả qua read side `libs/contracts/beats.py` — chỉ `beat_add_link` qua BeatPort, không thêm hàm port chạy lâu (RPC 30–300 s); (3) nghỉ sau câu / đoạn ghi ở `lines.json` (schema `script` không có chỗ, sửa schema đó làm đổi golden `prompt_chars`); (4) `align`: thiếu Whisper → `words.json` rỗng, render ước lượng. Chạy thử `story.md`: 146 câu · 33 đoạn · ≈ 9,6 phút giọng · câu dài nhất 45 âm tiết · 4 câu có số đọc thành chữ |
| D3 | **`dub.py render`**: `plan_fit` (lặp N vòng + xfade 0,5 s / cắt + fade 1,5 s, `start_s` / `end_s`), khung (`phông mờ`: `split → scale+boxblur` nền + video giữa; `cắt giữa`: `scale+crop`), phụ đề karaoke (`words.json` → ASS `\kf` từng âm tiết, 1–2 dòng trong vùng an toàn; không libass → PNG dự phòng; `subs.srt`), trộn (bed −12 dB + `sidechaincompress` + loudnorm −14 LUFS), `render_report.json` qua QA video có sẵn (khổ, thời lượng = lời + 2 s ± 1 s, 30 fps, LUFS, khung đen / mất tiếng). Mọi lệnh `subprocess.run([...])`. Test với video / tiếng giả `ffmpeg lavfi` 3 s + `words.json` giả: 3 trường hợp fit, 2 khung × 2 khung gốc, ASS đúng thời điểm, argv | A | ✅ 2026-12-09: `services/media/dub_render.py` + `dub.py render`; `tests/media/test_dub_render.py` (9 test, 2 render ffmpeg thật khung nhỏ). Khác kế hoạch: lặp bằng một *vòng mẫu* (đuôi mờ vào đầu, mã hoá 1 lần) nối N lần bằng concat — không đồ thị xfade N nhánh (giữ cả video trong RAM); thiếu libass → không có phụ đề + QA báo đỏ (không làm PNG dự phòng); thời lượng = 1 s + lời + nghỉ + 1 s |
| D4 | **Runner + tác vụ nền**: `scripts/dub.sh source\|script\|voices\|render <job>` (`#!/usr/bin/env bash`, `set -euo pipefail`, `uv run --with vieneu --with soundfile` như `assets.sh`); runner chạy stage `tool:` (source / voices giữ `gpu-lock`, heartbeat); OpsTask `dub_source` / `dub_render` (whitelist, argv từ job id đã kiểm, `gpu=True` cho source); `config/capabilities.yaml` `tasks:` thêm 2 dòng; `make doctor` kiểm libass; test ma trận capability 5 lớp | A | ✅ 2026-12-09: `scripts/dub.sh source\|lines\|voices\|align\|render\|all`, tác vụ `dub_source` (GPU, `--model`) · `dub_voices` (GPU) · `dub_render`, `make doctor` dòng `libass`; capability đã có từ D1. `voices` = `services/media/tts.py` nguyên trạng (không qua `dub.py`) |
| D5 | **API** (`bff`, mọi route qua `guard`): `POST /api/jobs` nhận `pipeline: "story-dub"` + `story` (≤ 20.000 ký tự), `link` \| `beat_id`, `aspect`, `voice`, `language`, `dub {…}` (400: truyện rỗng, link sai, bài beat chưa có video, `chỉ dùng riêng` + tự đăng); `GET /api/beat` thêm cờ có video (đã có `source.video`); preflight chặn đăng khi nguồn *chỉ dùng riêng*. Kiểu trong `libs/contracts` + `make app-types`. Test `tests/bff/test_api.py` (golden P-2 không đổi) | A | ✅ 2026-12-09: `NewJob.story` + `DubOptions`, 400 trước khi có job; `PUT …/publish-auto` + preflight chặn *chỉ dùng riêng*; preflight nhận 1920×1080 cho story-dub 16:9; bước `lines` sửa tay qua `PUT /api/jobs/<job>/steps/lines`; `GET /api/beat` đã có `has_video`; `make app-types` sinh lại; `tests/bff/test_story_dub_api.py` |
| D6 | **App Expo**: `apps/app/app/dub/index.tsx` *Lồng tiếng truyện* (nhóm *Sáng tạo*), tab **Tạo**: ô truyện (dán / tải `.md` `.txt`, đếm âm tiết, ước thời lượng), link YouTube **hoặc** chọn bài Tách beat có video (ghi chú quyền dùng + chọn nguồn), **khung 9:16 / 16:9** + *phông mờ / cắt giữa*, **giọng** (Kho giọng + *Đọc thử*, lọc theo ngôn ngữ), **phụ đề karaoke** bật / tắt, *Nhạc nền* dB, *Bỏ đầu / cuối video*, ô *Tự đăng* (ADR-0036), cảnh báo khi phải lặp > 3 vòng; tab **Danh sách** job `story-dub` → trang job chung. Tách beat: nút **Lồng tiếng truyện** trên bài có video → `/dub?beat=<id>`. Trang job: bước `source` có trình phát *tiếng đã tách / phần đã bỏ* + đổi model tách; bước `script` hiện bảng khúc đọc (sửa chữ đọc). API trong `src/api/`, TanStack Query, skeleton. Jest + `apps/app/COVERAGE.md` + E2E web | A | ✅ 2026-12-09 (chưa E2E / chưa thử trình duyệt): `apps/app/app/dub/index.tsx` (Tạo · Danh sách), `components/dub/DubForm.tsx`, `DubList.tsx`, `components/jobs/DubSteps.tsx` (nguồn: nghe 2 tiếng + Tách lại; khúc đọc: sửa narration → `PUT /steps/lines`; giọng / render: Chạy lại), nút *Lồng tiếng truyện* ở Tách beat, menu Sáng tạo; tsc + ESLint + Jest 41 bộ / 272 test xanh. Thẻ job có `pipeline` ([ADR-0060](adr/0060-job-card-pipeline.md)) → tab Danh sách lọc job story-dub |
| D7 | **Tài liệu**: `docs/COMMANDS.md`, dòng lệnh `AGENTS.md`, `MAP.md`, `docs/STUDIO-GUIDE.md` (thời gian máy), skill `skills/directors/story_dub.md` (agent làm job này thế nào), SPEC nhật ký, PLAN dòng mới, `docs/port/BASELINE.md`, ADR-0059 → Chấp nhận | A | ✅ 2026-12-09: `docs/COMMANDS.md` mục 16, dòng lệnh `AGENTS.md`, `docs/STUDIO-GUIDE.md`, MAP, PLAN U1g, BASELINE (ADR-0059 đã Chấp nhận, SPEC nhật ký từ D1) |
| D8 | **Thử thật**: tạo job từ `story.md` + 1 link trên app, duyệt `source` + `script`, chạy `voices` / `render` (`./scripts/dub.sh … <job>` hoặc nút trên app), xem bản cuối, đăng thử 1 nền tảng nếu nguồn cho phép. Agent kiểm sau khi bạn báo: ffprobe (khung đã chọn, 30 fps, H.264 / AAC, thời lượng), −14 LUFS ± 1, không còn lời gốc ở 3 đoạn nghe thử, karaoke lệch ≤ 0,3 s ở 5 câu | **N** chạy → A kiểm | ghi số đo vào đây |
| D6b | **Nhạc nền chọn được** ([ADR-0061](adr/0061-story-dub-library-music.md), duyệt 2026-12-09): *tiếng của video* hoặc *nhạc thư viện* (`brief.dub.music` / `music_track`); nhạc thư viện → `source` chỉ tải video, render lặp bài nối mờ 2 s, `assets/music/choice.json` cho checklist nguồn nhạc; đổi sau khi tạo = `PUT /api/jobs/{id}/dub/music` (chỉ render làm lại; về tiếng video khi chưa tách → `source` làm lại) | A | ✅ 2026-12-09: `libs/contracts/dub.py` `music_block`, `dub.py source`, `dub_render.py` `music_cmd` / `library_track`, runner, API + 1 endpoint, app (ô *Nhạc nền* ở form + thẻ *Nhạc nền* ở bước Render), test backend + Jest |
| D6c | **Truyện tiếng Anh** ([ADR-0062](adr/0062-english-cartoon-and-story-dub.md), duyệt 2026-12-10): ô *Ngôn ngữ của truyện* (vi / en) → `brief.language`; đọc nguyên văn bằng giọng Kokoro; chia câu ≤ 30 từ, số đọc tiếng Anh, karaoke + Whisper theo từ, ước thời lượng theo từ / giây | A | ✅ 2026-12-10: `libs/contracts/dub.py` (`estimate_s` / `brief_fields` theo ngôn ngữ), `dub.py` (`MAX_WORDS`, `spoken_text`), `dub_render.word_times`, `viseme.spoken(…, "en")`, API bỏ chặn 400, app (ô Ngôn ngữ, giọng Kokoro, đếm từ), test backend + Jest · còn **N**: thử thật 1 truyện tiếng Anh |
| D9 *(sau, ADR riêng)* | Thoại trong ngoặc kép đọc bằng giọng nhân vật, LINE "lồng tiếng <link>", series truyện lồng tiếng | — | — |

PR dự kiến: D1 · D2–D3 · D4–D5 · D6; tài liệu D7 đi kèm từng PR.

## Chi tiết kỹ thuật

- **Chia câu**: kết câu ở `. ! ? …` và `."` `!"` `?"`; câu thoại trong ngoặc kép ≤ 45 âm tiết giữ một khúc; tên có gạch nối ("An Nhiên Group - chuyên…") giữ nguyên; dòng trống / ký tự markdown bỏ. Nghỉ 0,25 s sau câu, 0,7 s sau đoạn — cấu hình `config/studio.yaml` `dub.pause_*`.
- **Chuẩn hoá chữ đọc** (chỉ `narration`, phụ đề giữ chữ gốc): số → chữ theo cách narration hiện làm (kiểm ở D0); `subtitle_text` khớp từng âm tiết với `narration` để karaoke tô đúng chữ gốc (dùng lại `align.narration_times` + cách `edit.py` ánh xạ chữ số).
- **Karaoke ASS**: mỗi câu 1 `Dialogue` (start = âm tiết đầu − 0,15 s, end = âm tiết cuối + 0,3 s), mỗi âm tiết `{\kf<cs>}`; màu chưa đọc trắng, đã đọc vàng của studio; viền + bóng đen; cỡ chữ theo khung (9:16 lớn hơn, trong vùng an toàn x 90–990 / y ≤ 1500 như `overlays.py`; 16:9 đáy 10 %). Câu dài > 2 dòng → tách theo khúc.
- **Lặp video**: concat N vòng rồi `xfade=fade:duration=0.5` ở chỗ nối (mã hoá lại); `bed.wav` lặp bằng `acrossfade` cùng điểm. Video ≥ lời: `-t` + `fade=out` hình và tiếng.
- **Mã hoá**: `libx264 -crf 20 -preset medium -pix_fmt yuv420p`, AAC 192k, `+faststart`. Video 9 phút 1080p ≈ vài phút → tác vụ nền / người dùng chạy.
- **Idempotent**: ghi file tạm rồi `os.replace`; `source` bỏ qua khi `video_id` + model khớp; sửa chữ ở `script` → chỉ section đổi đọc lại (hash), `align` / `render` làm lại (quy tắc 7).
- **Đa nền tảng**: `pathlib.Path`, `subprocess.run([...])`, đường dẫn font qua `libs/platform`, không `sed -i` / `date -d` trong `dub.sh`; libass có trên WSL hiện tại, Mac (Homebrew ffmpeg) và image Docker — `doctor` báo nếu thiếu.

## Rủi ro

| Rủi ro | Cách xử lý |
|---|---|
| Demucs tách theo giọng: tiếng cười / la hét mất theo, lời to còn vết | cổng `source`: nghe + đổi model (`demucs_ft` / `mdx` / `roformer` đã có) |
| Chữ cháy sẵn trong hình gốc; hình không hợp nội dung truyện | ngoài phạm vi; `start_s` / `end_s` bỏ đoạn không hợp |
| Lặp nhiều vòng nhàm | app cảnh báo > 3 vòng, gợi ý video dài hơn |
| Thêm pipeline thứ ba phá hoạt hình / shorts | D1 chuyển rẽ nhánh sang khoá `tool:` của yaml, test cả hai pipeline cũ + golden-replay |
| Bản quyền video gốc | nguồn quyền dùng bắt buộc; preflight chặn *chỉ dùng riêng*; caption ghi nguồn |
| Truyện có chi tiết nhạy cảm (đoạn Mộng Dao tự tử) | không chặn khi làm; checklist trước đăng nhắc chính sách nền tảng |
| TTS 9 phút lâu / VieNeu vấp câu dài | khúc ≤ 45 âm tiết; giữ section đã đọc (hash) để chạy tiếp sau khi dừng |

## Kết quả D0

*(chưa chạy)*
