# ADR-0060: Thẻ job có trường `pipeline`

> Ngày: 2026-12-09 · Người quyết định: chủ dự án · Người yêu cầu: AI agent (Claude Code), khi làm D6 của [ADR-0059](0059-story-dub-on-youtube-video.md) · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận** (2026-12-09, chủ dự án — chat: "Thêm pipeline")
> Liên quan: [ADR-0059](0059-story-dub-on-youtube-video.md) (pipeline `story-dub`), [docs/STORY-DUB-PLAN.md](../STORY-DUB-PLAN.md) D6, AGENTS.md quy tắc 6 (hình JSON của `/api/*` giữ như nguồn trừ khi có ADR)

## Bối cảnh

Màn *Lồng tiếng truyện* của app có tab **Danh sách**: các job `story-dub`. Thẻ job (`job_card` trong
`services/bff/api.py`, trả ở `GET /api/jobs`, `GET /api/jobs/{id}` → `card`, `POST /api/jobs/{id}/action` → `card`, tập
của series) không nói job thuộc pipeline nào, nên app không lọc được — chỉ hiện "Gateway này chưa cho biết loại của
từng job". Đọc `brief.json` của từng job từ app thì phải gọi 1 request / job.

## Quyết định

1. Mọi thẻ job có thêm `"pipeline"`: `shorts-viral` | `animation` | `story-dub` — giá trị của
   `libs.contracts.pipeline.pipeline_name(job)` (brief.pipeline, job cũ không có = `shorts-viral`). Trường mới, không đổi
   trường nào đã có, không đổi path / method.
2. Parity P-2: golden của nguồn được bổ sung trường này khi so (`tools/parity/golden_api.py` `_card_pipeline`): job mà
   `GET /api/anim` của golden liệt kê là `animation`, còn lại `shorts-viral` — như nguồn tạo ra chúng.
3. App lọc tab Danh sách theo `pipeline === "story-dub"`; app trỏ vào gateway cũ (thẻ không có trường) vẫn hiện thông
   báo cũ.

## Hệ quả

- Tab Danh sách của *Lồng tiếng truyện* lọc được; các màn khác có thể dùng cùng trường (vd biểu tượng loại job).
- Thêm 1 lần đọc `brief.json` mỗi thẻ (đã đọc trong `summary` cùng lúc; không request mới).
- `ui/` cũ bỏ qua trường mới.

## Phương án đã cân nhắc

- **App đọc `brief.json` của từng job** (`GET /api/jobs/{id}/file/brief.json`): không đổi API nhưng 1 request / thẻ
  (200 thẻ = 200 request mỗi lần mở tab) — bỏ.
- **Endpoint riêng `GET /api/dub/jobs`**: thêm path chỉ cho một màn, trùng phân trang / sắp xếp của `GET /api/jobs` — bỏ.
- **Tham số lọc `?pipeline=` cho `GET /api/jobs`**: cũng là đổi API; vẫn cần biết loại của từng thẻ ở các màn khác — để
  sau nếu danh sách lớn.
