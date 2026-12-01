# ADR-0048: Ô "Sườn kịch bản & nhân vật" trên màn Tạo video (video lẻ)

> Ngày: 2026-12-07 · Người quyết định: chủ dự án · Người yêu cầu: chủ dự án (chat: "Màn /ui/create chủ đề được nhập ngắn, có ô lên sườn kịch bản, nhân vật không giới hạn ký tự như bản code cũ chứ" → "Có, soạn SPEC") · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận (phương án A)** — chủ dự án duyệt trong chat, 2026-12-07 ("Duyệt phương án A"; giới hạn 6000 như series)
> Liên quan: SPEC "Ngoài phạm vi" (tính năng mới chưa có ở nguồn → cần mục nhật ký), SPEC P-2 (hình JSON của `/api/*`), [ADR-0043](0043-video-type-on-create.md) (ô Loại video, truyện lẻ), docs/SERIES-PLAN.md (ô *Nhân vật & phác thảo* của series), [ADR-0010](0010-expo-app-web-mobile.md) (app)

## Bối cảnh

- Màn **Tạo video** (nguồn `ui/js/components/forms/CreateVideoForm.js` và app `apps/app/app/create.tsx`, giống nhau) chỉ có ô *Chủ đề* (3–200 ký tự, API `topic: Field(min_length=3, max_length=200)`), *Nhân vật cố định* là ô chọn trong `library/characters/`. **Không có** ô để người dùng viết sườn kịch bản hay mô tả nhân vật của riêng video đó.
- Màn **Tạo series** đã có ô *Nhân vật & phác thảo* (`outline`): textarea ≤ 6000 ký tự sau khi làm sạch (API nhận ≤ 8000), nhập từ file `.txt` / `.md` / `.docx` (`PUT /api/series/outline/extract`, không lưu gì), sửa lại ở trang series (`set_outline`). Bước lập kế hoạch series đưa nó vào prompt bằng `series.outline_block` ("PHÁC THẢO CỦA TÁC GIẢ — BÁM SÁT"), QA truyện kiểm nhân vật tác giả đặt tên còn trong bối cảnh (`story.outline_advice`).
- Chủ dự án muốn video lẻ cũng có chỗ "lên sườn" và tả nhân vật dài, giữ ô chủ đề ngắn.

## Phương án đã cân nhắc

| | Cách làm | Được | Mất |
|---|---|---|---|
| **A (đề xuất)** | Ô **Sườn kịch bản & nhân vật** tuỳ chọn trên màn Tạo video (Kiến thức + Truyện), dùng lại đúng phần *phác thảo* của series: cùng giới hạn 6000, cùng nhập từ file, cùng khối prompt "bám sát" (lời dặn viết cho 1 video). Lưu `projects/<job>/outline.md`, các bước sáng tạo đọc file này | Dùng lại gần hết code series; chủ đề vẫn ngắn (dùng làm tiêu đề job / LINE); không đổi golden vì trường tuỳ chọn | Thêm 1 trường API + 1 file job; Hoạt hình 2D chưa có (xem dưới) |
| B | Bỏ giới hạn 200 ký tự của *Chủ đề*, viết sườn thẳng vào chủ đề | Ít code nhất | Chủ đề dài hiện ở danh sách job, LINE, tên thư mục, caption; bước intake giữ nguyên chủ đề (nhật ký 2026-12-01) nên cả đoạn sườn thành "chủ đề"; model khó tách sườn với tiêu đề |
| C | Sườn **không giới hạn** ký tự | Đúng chữ "không giới hạn" | Model local (Ollama) có ngữ cảnh ngắn: sườn quá dài đẩy skill / rule / research ra khỏi ngữ cảnh, model bỏ sót; series đã chọn 6000 vì lý do này. Nếu cần dài hơn, nâng `OUTLINE_MAX` chung cho cả series + video bằng 1 dòng nhật ký |

## Quyết định (phương án A)

1. **App** (`apps/app/app/create.tsx`, `src/lib/createForm.ts`): dưới ô *Chủ đề / Ý tưởng truyện*, ô **Sườn kịch bản & nhân vật** (tuỳ chọn, nhiều dòng, đếm `n/6000 ký tự`, nút *Nhập từ file* `.txt` / `.md` / `.docx`) — dùng lại `OutlineField` của series, ví dụ mẫu theo loại (Kiến thức: các ý / thứ tự muốn nói; Truyện: nhân vật + diễn biến + kết). Ẩn khi Loại = Hoạt hình 2D. *Chủ đề* giữ 3–200 ký tự.
2. **API** `POST /api/jobs` (`NewJobBody`, `libs/contracts`): thêm `outline: str | None` (`max_length=8000`), làm sạch bằng `clean_outline` (dùng chung với series, > 6000 sau khi làm sạch → 400 kèm số ký tự); `outline` + `pipeline: animation` → 400. Hợp đồng có version + test hai phía (quy tắc 6). Không gửi `outline` = như hiện tại (golden P-2 / P-4 không đổi).
3. **Lưu**: `projects/<job>/outline.md` qua `ArtifactStore` (không nằm trong `brief.json` — bước intake do model viết lại brief, có thể làm rơi trường). Bản sao lưu theo `versions/` như artifact khác.
4. **Prompt**: `local_agent.build_prompt` (và đường Claude / chat dùng cùng khối) thêm khối "SƯỜN CỦA TÁC GIẢ — BÁM SÁT" cho các stage sáng tạo brief · research · proposal · script · scene_plan khi job có `outline.md`:
   - Kiến thức: research phải có nguồn cho đúng các ý trong sườn; 3 góc video đều theo sườn; script giữ thứ tự ý; chỉ tự thêm phần sườn để trống. Số liệu vẫn phải có nguồn như cũ (sườn không thay nguồn).
   - Truyện (ADR-0043): sườn là nguồn chính của `story` — giữ tên, vai, tính cách, ngoại hình (dịch sang tiếng Anh cho `look`), diễn biến, twist, kết.
   - Có cả *Nhân vật cố định* (thư viện): ngoại hình trong ảnh theo nhân vật thư viện (seed / LoRA), sườn chỉ quyết vai và tính cách.
5. **QA**: job truyện lẻ có sườn → dùng lại `story.outline_advice` (nhân vật tác giả đặt tên phải có trong `story.characters`), như series truyện.
6. **Trang job**: thẻ *Sườn của bạn* chỉ đọc (khi có). **Sửa sườn sau khi tạo: chưa làm ở bước này** (cần action mới + làm lại các bước sau — đề xuất riêng nếu cần).
7. **LINE**: lệnh `video <chủ đề> | <đối tượng> | <giây>` giữ nguyên, không có sườn.
8. **Test**: app (Jest: ô hiện / ẩn theo loại, đếm ký tự, body có `outline`), bff (400 khi quá dài / đi với animation, ghi `outline.md`), contracts (hai phía), creative (khối sườn có trong prompt các stage trên, không có khi không có file; truyện lẻ + `outline_advice`), E2E tạo video có sườn.
9. **Tài liệu**: SPEC nhật ký, PLAN (dòng mới Track UI), `docs/STUDIO-GUIDE.md`, `apps/app/COVERAGE.md`, `docs/port/BASELINE.md` "Khác biệt có chủ ý".

## Hệ quả

- Video lẻ có chỗ lên sườn / tả nhân vật như series; chủ đề vẫn ngắn.
- Khác nguồn (AI-film-studio không có sườn cho video lẻ) → ghi ở BASELINE.md; `ui/` cũ (đang giữ để test) không có ô này.
- Giới hạn 6000 dùng chung với series; đổi sau bằng 1 dòng nhật ký SPEC.
- Hoạt hình 2D và sửa sườn sau khi tạo: ngoài phạm vi ADR này.
