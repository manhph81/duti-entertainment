# ADR-0050: Video truyện lẻ dài tới 10–12 phút (~1.800 từ tiếng Anh)

> Ngày: 2026-12-07 · Người quyết định: chủ dự án · Người yêu cầu: chủ dự án (chat: "Tôi muốn hỗ trợ video story lẻ có thể lên đến 1.800 chữ đọc trọn mất khoảng 10–12 phút.") · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận** (2026-12-07, chủ dự án — chat: "Duyệt ADR-0050") — 4 câu hỏi mở theo mặc định: 9:16 · trần 720 s · tối đa 40 ảnh AI · tính 1 video / ngày
> Liên quan: SPEC "Ngoài phạm vi" (nguồn chỉ làm Shorts ≤ 180 s → cần mục nhật ký), [ADR-0043](0043-video-type-on-create.md) (truyện lẻ), [ADR-0048](0048-outline-on-single-video.md) (sườn), [ADR-0049](0049-english-story-video.md) (truyện tiếng Anh, Kokoro), [ADR-0036](0036-auto-publish-on-create.md) (tự đăng), AGENTS.md quy tắc 3 (render / tạo ảnh lâu = người dùng chạy)

## Bối cảnh

Studio là xưởng **video ngắn dọc** — mọi tầng đang chặn ở 180 s:

| Tầng | Hiện tại |
|---|---|
| API | `POST /api/jobs` `duration` 15–180 (`services/bff/api.py`), LINE nhận 15–180 s |
| Schema | `brief.duration_s` 15–180, `channel.defaults.duration_s` 15–180 |
| Truyện | `story_single.md`: 4–7 beat, kể trọn trong 60–180 s; `research_brief.story.beats` không có chương |
| Ảnh | `scene_plan.md`: ~5–7 phút máy mỗi ảnh AI — video 45–90 s dùng 6–12 ảnh |
| Đăng | `config/studio.yaml` `platforms.max_s`: TikTok 600 · Reels 90 · Shorts 180 — preflight chặn video dài hơn |

Prompt mẫu `docs/prompts/story_en.md` của chủ dự án có bản truyện **1.800 chữ**. Đo theo tốc độ đọc:

| Ngôn ngữ | Tốc độ | 1.800 chữ | 10–12 phút cần |
|---|---|---|---|
| Tiếng Anh (Kokoro, ADR-0049) | ~2,5 từ/giây (đo lại ở spike `docs/spikes/en-tts.md`) | **~12 phút** | 1.500–1.800 từ |
| Tiếng Việt (VieNeu) | 4,75 âm tiết/giây (`tts.syllables_per_s`) | ~6,3 phút | 2.850–3.400 âm tiết |

→ Giới hạn nên tính theo **thời lượng** (giây), không theo số chữ; số chữ suy ra từ tốc độ đọc của ngôn ngữ.

Video 10–12 phút **không còn là Shorts / Reels**: YouTube xếp vào video thường (> 3 phút), Facebook đăng như video thường (không phải Reels), TikTok nhận tối đa 10 phút theo cấu hình hiện tại.

## Phương án đã cân nhắc

| | Phương án | Ưu | Nhược |
|---|---|---|---|
| **A (đề xuất)** | **Một job dài**: truyện lẻ 📖 nhận 181–720 s; truyện chia **chương**, script viết **từng chương** rồi ghép, ảnh có trần và dùng lại | Một video liền mạch, kể trọn; dùng lại toàn bộ pipeline lẻ; nhịp giữ chân theo chương | Ảnh / render lâu (hàng giờ); prompt + QA cần biết "chương"; đăng phải tách Shorts / video thường |
| B | Tạo **series truyện** 6–8 tập (đã có) rồi **ghép** các tập thành bản dài | Mỗi tập đăng Shorts được; ít code truyện mới | Mỗi tập có hook / cliffhanger / "previously" → bản ghép lặp, gãy nhịp; thêm bước ghép + caption riêng; vẫn phải mở luồng đăng video dài |
| C | Giữ trần 180 s (như nguồn) | Không đổi gì | Không đáp ứng yêu cầu |

## Quyết định (đề xuất: A)

1. **Phạm vi**: chỉ **📖 Truyện ngắn hư cấu lẻ** (`brief.mode == "story"`, không phải tập series) được dài hơn 180 s, tới **720 s** *(câu hỏi mở 2)*. Kiến thức, series, hoạt hình giữ ≤ 180 s. Áp cho **cả tiếng Việt và tiếng Anh** (ADR-0049) — thời lượng quyết định, số chữ suy ra từ tốc độ đọc.
2. **App — màn Tạo video**: khi Loại = 📖 Truyện, ô *Thời lượng* có thêm lựa chọn **Dài: 5 · 8 · 10 · 12 phút** (nhập tay 15–720 s); ghi chú dưới ô: số chữ ước tính, số ảnh AI và **thời gian máy ước tính** (vd "≈ 36 ảnh · ≈ 3–4 giờ tạo ảnh"). Loại khác vẫn tối đa 180 s.
3. **API / schema / LINE**:
   - `POST /api/jobs` `duration` mở tới 720; > 180 mà không phải truyện lẻ → **400** "Chỉ 📖 Truyện ngắn được dài hơn 180 giây" (P-2: cùng path / hình JSON, chỉ nới miền giá trị — golden không đổi vì mặc định 60).
   - `brief.schema.json`: `duration_s` tối đa 720 **khi** `mode == "story"` (if/then), còn lại 180. `channel.defaults.duration_s` giữ ≤ 180.
   - LINE giữ 15–180 s (tạo video dài chỉ trên app).
4. **Truyện chia chương** (research, skill `story_single.md`):
   - > 180 s: `story.chapters` (mới, tuỳ chọn ở schema): 3–6 chương, mỗi chương `{title, beats}`; tổng 10–24 beat theo bảng thời lượng trong skill. ≤ 180 s: như hiện tại (không có chương).
   - Giữ mọi luật đã có: **kể trọn và có kết**, hook 3 giây đầu, manh mối cài trước twist, đối đầu trước twist. Thêm: **mỗi chương kết bằng một câu hỏi nhỏ** được trả lời ở chương sau (giữ chân 60–90 s một lần), chương cuối = twist + kết; không "phần 2", không "xem tiếp ở bình luận".
5. **Script viết từng chương** (`story_script.md`, cả local / Claude API / CLI / chat):
   - Mỗi chương một lần gọi model, prompt mang story bible + sườn (ADR-0048) + tóm tắt các chương trước + ngân sách chữ của chương (theo âm tiết/giây hoặc từ/giây). Studio ghép thành một `script.json` (section có `chapter`), QA độ dài **±10 %** trên tổng.
   - Lý do: model nhỏ trên máy (Ollama) viết 3.000+ âm tiết một lần dễ đuối / lặp / cụt; theo chương thì mỗi lần ≈ 1–2 phút lời như video hiện tại.
   - Duyệt ở cổng script như cũ (một lần cho cả truyện); sửa / làm lại được từng chương (invalidate các chương sau theo quy tắc 7).
6. **Cảnh & ảnh có trần** (`scene_plan.md`):
   - Video dài: mỗi ảnh AI giữ **15–20 s** với chuyển động (Ken Burns / cắt cận từ cùng ảnh), thêm thẻ chữ tên chương — trần **≈ 1 ảnh / 18 s, tối đa 40 ảnh** *(câu hỏi mở 3)*. Bảng cảnh ghi tổng ảnh + giờ máy ước tính như hiện có.
   - Tạo ảnh giữ lease `gpu-lock`, gửi heartbeat, **làm tiếp từ ảnh đang dở** khi dừng (activity idempotent — đã có theo từng ảnh, test lại với 40 ảnh).
7. **Âm thanh / render**: TTS theo từng section (đã có); nhạc nền lặp có crossfade đủ độ dài + ducking; Whisper căn phụ đề theo từng chương; render như cũ (lâu hơn — người dùng chạy theo quy tắc 3 khi chạy tay).
8. **Đăng bài** (preflight + publisher):
   - `config/studio.yaml` `platforms.max_s` thêm loại **video thường**: `youtube: 3600`, `facebook: 3600` (TikTok giữ 600). Video > 180 s: YouTube đăng video thường (không `#Shorts`), Facebook đăng video thường (không Reels), TikTok chỉ khi ≤ 600 s.
   - Khung hình: **giữ 9:16** *(câu hỏi mở 1)* — không đổi render / ảnh; preflight bỏ chặn "chỉ 1080×1920" cho video thường khi chọn 16:9 ở đợt sau.
   - Ô *Tự đăng* (ADR-0036) vẫn cần người bấm **Duyệt & đăng** bản cuối.
9. **Hạn mức**: một video dài tính **1 video** trong `STUDIO_MAX_VIDEOS_PER_DAY`; chi phí model API (khi bật `ai.claude_api` / `media.api`) vẫn theo trần ngân sách `daily_budget_usd` — app cảnh báo ước tính trước khi tạo *(câu hỏi mở 4)*.
10. **Capability**: không thêm (cùng máy / model như truyện ngắn). Ở `hosted`, video dài chỉ chạy khi worker media trên máy gắn vào (như hiện tại).
11. **Test**: app (Jest: lựa chọn Dài chỉ ở Truyện, body `duration` > 180, ước tính ảnh / giờ), bff (720 nhận, 721 → 422, > 180 không phải truyện → 400), schema (`brief` if/then, `story.chapters`), creative (prompt từng chương mang tóm tắt chương trước, ghép script, invalidate chương sau), qa (±10 % theo ngôn ngữ, mỗi chương có câu hỏi nhỏ, chương cuối có kết), media (trần ảnh, nhạc lặp đủ dài), publish (preflight theo loại: Shorts / video thường / TikTok 600), E2E tạo truyện 10 phút tới cổng scene_plan.
12. **Thử thật** (người dùng chạy): 1 truyện tiếng Việt 8 phút + 1 truyện tiếng Anh 12 phút (sau spike Kokoro) tới `final.mp4`; agent kiểm ffprobe (độ dài ±10 %), âm lượng, phụ đề khớp, số ảnh.
13. **Tài liệu**: SPEC nhật ký, PLAN (dòng mới sau U1e), `docs/COMMANDS.md`, `docs/STUDIO-GUIDE.md` (thời gian máy), `apps/app/COVERAGE.md`, `docs/port/BASELINE.md` "Khác biệt có chủ ý", MAP.

## Câu hỏi mở (agent đề xuất mặc định trong ngoặc)

1. **Khung hình** video dài: 9:16 dọc hay 16:9 ngang? *(9:16 ở đợt này — không đổi ảnh / render; YouTube vẫn nhận video dọc dài; 16:9 = ADR sau, vì phải đổi khung ảnh, bố cục chữ, preflight.)*
2. **Trần thời lượng**: 720 s (12 phút, khớp 1.800 từ tiếng Anh) hay 600 s (vừa TikTok)? *(720 s; bản > 600 s preflight không cho chọn TikTok.)*
3. **Trần ảnh AI**: ≈ 1 ảnh / 18 s, tối đa 40 ảnh (≈ 3,5–4,5 giờ máy ở 5–7 phút / ảnh)? *(Đồng ý 40; muốn nhanh hơn thì 1 ảnh / 25 s ≈ 29 ảnh.)*
4. **Hạn mức**: video dài tính 1 video / ngày như video ngắn? *(Tính 1; app hiện thời gian máy ước tính để người tạo tự cân.)*

## Hệ quả

- **Được**: truyện kể trọn 10–12 phút như bản 1.800 chữ của `story_en.md`, cùng pipeline, cùng cổng duyệt; tiếng Việt và tiếng Anh như nhau.
- **Mất / rủi ro**: một job chiếm GPU hàng giờ (runner bỏ qua việc nặng khác trong lúc đó — `gpu-lock`); video dài giữ chân khó hơn Shorts (bù bằng câu hỏi nhỏ mỗi chương); thêm luồng đăng "video thường" phải test với từng nền tảng.
- **Khác nguồn**: thêm vào bảng "Khác biệt có chủ ý" của `docs/port/BASELINE.md`; golden P-2 không đổi (mặc định 60 s, field mới tuỳ chọn).
- **Thứ tự làm** (sau khi duyệt): (1) API + schema + app ô Thời lượng; (2) chương trong research + script theo chương + QA; (3) trần ảnh + nhạc lặp; (4) đăng video thường; (5) thử thật — tiếng Anh chờ spike Kokoro (ADR-0049).
