# ADR-0043: Ô "Loại video" trên màn Tạo video — Kiến thức · Truyện ngắn hư cấu · Hoạt hình 2D

> Ngày: 2026-12-07 · Người quyết định: chủ dự án · Người yêu cầu: chủ dự án (chat: "Màn hình tạo video không có chọn Loại giống như Loại series"; chọn "Kiến thức + Truyện + Hoạt hình") · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận (phương án A)** — chủ dự án duyệt trong chat, 2026-12-07 ("Duyệt phương án A")
> Liên quan: SPEC "Ngoài phạm vi" (tính năng mới chưa có ở nguồn → cần mục nhật ký), docs/SERIES-PLAN.md S5 (series truyện), [ADR-0032](0032-animation-2d.md) (hoạt hình 2D), [ADR-0010](0010-expo-app-web-mobile.md) (app)

## Bối cảnh

- Màn **Tạo series** có ô *Loại series*: 📚 Kiến thức có nguồn (`mode: facts`) / 📖 Truyện nhiều tập hư cấu (`mode: story`).
- Màn **Tạo video** (video lẻ) không có ô này: video lẻ luôn là Kiến thức (pipeline `shorts-viral`: research có nguồn → proposal → script …).
- **Truyện** hiện chỉ có cho *tập của series truyện*: bối cảnh truyện (nhân vật, diễn biến, kết) do bước kế hoạch series viết (`_series/<id>/story_bible.json`); studio tự ghi `research_brief.json` có `story` cho từng tập; các stage dùng biến thể `story:` trong `pipelines/shorts-viral.yaml` (skill `story_script.md`) khi `is_story_job(job)` — tức job có `series_episode.json` mode story. Một video lẻ không có kế hoạch series nên chưa có chỗ nào viết bối cảnh truyện.
- **Hoạt hình 2D** video lẻ đã tạo được bằng API: `POST /api/jobs` với `pipeline: "animation"`, `cast`, `aspect` (trang *Làm hoạt hình 2D*). Chỉ thiếu lối vào ở màn Tạo video.

## Phương án đã cân nhắc

| | Truyện cho video lẻ | Được | Mất |
|---|---|---|---|
| **A (đề xuất)** | Job lẻ có `brief.mode = "story"`. Stage **research** có biến thể `story:` mới: skill `skills/directors/story_single.md` viết `research_brief.json` với `story` (logline, thể loại, giọng, bối cảnh, ≥ 2 nhân vật có `look` tiếng Anh, `beats` của 1 video, `ending`), `facts: []`, không nguồn. `is_story_job` trả đúng cả cho job này → proposal / script / package dùng lại biến thể `story:` đã có (`story_script.md`, rule truyện, caption "Truyện hư cấu, nhân vật không có thật."); khác tập series ở 2 chỗ: không có `previously`, kết bằng `ending` (không cliffhanger). QA nguồn (`link_check`, số liệu phải có nguồn) bỏ qua cho job truyện như tập series truyện | Một job như mọi video lẻ (cổng duyệt, LINE, tự đăng, nhân vật cố định); dùng lại gần hết phần truyện đã có | Thêm 1 skill + 1 biến thể manifest + nhánh trong `story.py`; schema `research_brief` nhận `story` ở job lẻ (đã nhận ở tập series) |
| B | Truyện lẻ = series truyện **1 tập** chạy ngầm (cho `episodes = 1`); màn Tạo video tạo series rồi mở trang series | Gần như không thêm code sáng tạo | Video lẻ hiện như series 1 tập (danh sách series, lịch đăng series); thêm bước lập kế hoạch series trước khi có job; ngược với ý "video lẻ" |
| C | Không làm Truyện lẻ, chỉ thêm Hoạt hình | Không đổi phạm vi | Không đáp ứng yêu cầu |

## Quyết định (phương án A)

1. **App** (`apps/app/app/create.tsx`, `src/lib/createForm.ts`): ô **Loại video** đầu form, như ô Loại series:
   - 📚 **Kiến thức có nguồn** (mặc định — như hiện tại);
   - 📖 **Truyện ngắn hư cấu**: ô *Chủ đề* đổi thành *Ý tưởng truyện* (gợi ý như series truyện), gửi `mode: "story"`;
   - 🎬 **Hoạt hình 2D**: hiện ô chọn *Nhân vật hoạt hình* (cast, 1–4 nhân vật đã duyệt) + *Khung hình* (9:16 / 16:9) như trang Làm hoạt hình 2D, ẩn ô nhân vật ảnh AI / giọng / nhạc không áp dụng; gửi `pipeline: "animation"` qua cùng API đã có.
   - Ô loại ẩn lựa chọn mà profile tắt (capability, ADR-0011) như các nút khác.
2. **API** `POST /api/jobs`: nhận thêm `mode: "facts" | "story"` (mặc định `facts`, sai giá trị → 400); `mode` + `pipeline: animation` cùng lúc → 400. Ghi `brief.mode`. Hợp đồng `NewJobBody` thêm trường (version + test hai phía, AGENTS quy tắc 6); job cũ không có `mode` = `facts`.
3. **Pipeline**: `pipelines/shorts-viral.yaml` stage `research` thêm biến thể `story:` (skill `story_single.md`, rules truyện, không yêu cầu nguồn); `libs/contracts/series.is_story_job` → đúng khi `series_episode.json` mode story **hoặc** `brief.mode == "story"`; `services/creative/story.py` thêm nhánh job lẻ (không `previously`, kết bằng `ending`). LINE: lệnh tạo video giữ nguyên (Kiến thức); Truyện / Hoạt hình chỉ chọn trên app.
4. **Test**: app (Jest: đổi loại → đổi ô, body gửi đi), bff (400 khi sai, `brief.mode`), creative (biến thể research story, `is_story_job` job lẻ, prompt không `previously`), QA bỏ link_check cho job truyện lẻ.
5. **Tài liệu**: SPEC nhật ký (tính năng mới ngoài nguồn), PLAN (dòng mới ở Track UI), `docs/STUDIO-GUIDE.md` (3 loại video).

## Hệ quả

- Video lẻ có 3 loại như series có 2 loại; Hoạt hình có thêm lối vào từ Tạo video (trang Làm hoạt hình 2D giữ nguyên).
- Khác nguồn (AI-film-studio không có Truyện lẻ, không có ô loại): ghi ở docs/port/BASELINE.md "Khác biệt có chủ ý"; golden P-2 / P-4 không đổi vì mặc định vẫn `facts`.
- Một job truyện lẻ chạy thử thật (research story → script → render) do người dùng duyệt từng cổng như video thường.
