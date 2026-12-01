# ADR-0064: Chấp nhận rủi ro QA cho bước do model trên máy viết — bỏ ADR-0063

> Ngày: 2026-12-10 · Người quyết định: chủ dự án · Người soạn: agent (Claude Code)
> Trạng thái: **Chấp nhận** — chủ dự án duyệt 2026-12-10 (chat: "Duyệt ADR-0064")
> Thay ADR-0063 (Research cần internet)

## Bối cảnh

- Job 0064 (2026-12-10, qwen3:8b mọi bước, kênh Đời Sống): bước Script viết lại khoảng 145 lần trong 4 lượt chạy
  (hơn 1,5 giờ máy), lượt nào cũng bị QA chặn, mỗi lượt một lý do khác:
  - thiếu thời lượng (48–53 s / 60 s);
  - thiếu đoạn `cta`;
  - JSON hỏng;
  - một câu sai sự thật ("trả tối thiểu 5% là không tính lãi").

  Prompt đã được sửa (độ dài, câu cần tránh, tự kiểm) và luật so câu cần tránh đã sửa (góc đã chọn), nhưng model nhỏ
  chạy trên máy vẫn không qua hết các lỗi chặn. Job đứng ở `failed`, và nút duy nhất là "Viết lại kịch bản", tức lại
  tốn thêm một lượt.
- Bước Research: model trên máy không có internet, nên link nguồn tự dựng ra bị kiểm link chặn. ADR-0063 xử lý bằng
  cách chuyển bước Research sang model API (`creative.research_models`).
- Chủ dự án (2026-12-10): *"các QA đang chặn do model local → thêm xử lý nếu lỗi và là do model local làm ra → có
  thêm 1 button chấp nhận rủi ro QA để làm tiếp các bước sau"* và *"phần research có chuyển sang model lớn để làm
  phần internet → code về lại như lúc trước đó vì nếu có button chấp nhận rủi ro QA thì vẫn làm được các bước sau"*.
- Nguồn đã có một nút cùng kiểu cho video: "Chấp nhận rủi ro" khi QA render chưa đạt (`services/orchestrator/fixes.py`
  `accept`). Nút đó do người bấm, phải bấm xác nhận thêm một lần trên LINE, ghi lại các mục đã chấp nhận
  (`render_report.json` `accepted`), và khi đăng chỉ cho đúng các mục đó qua (`services/publish/preflight.py`).

## Quyết định

### 1. Nút "Chấp nhận rủi ro QA" cho bước sáng tạo hỏng vì QA

1. **Khi nào có nút:** cả ba điều kiện sau đều đúng.
   - Job `failed` với `reason = qa_failed` ở một bước sáng tạo do runner chạy (`research`, `script`, `scene_plan`,
     `package`, `animation_plan`, `proposal` nếu có QA).
   - **Bản cuối của bước đó do model chạy trên máy viết**: model Ollama, không phải `api:…`, không phải Claude API,
     không phải Agent chat.
   - Bản cuối là JSON đọc được và đúng `schemas/<tên>.schema.json`.

   Không có nút trong các trường hợp sau, và job vẫn chỉ có các cách sửa cũ:
   - file hỏng hoặc sai schema (các bước sau sẽ vỡ);
   - model API hoặc Claude viết;
   - QA video (đã có `accept` riêng).
2. **Runner ghi lại model đã viết bản cuối** khi bước hỏng (`failure.model` của job). Nút dựa vào trường này, không
   đoán từ cấu hình.
3. **Chỉ người bấm.** Trên app có hộp xác nhận liệt kê các lỗi chặn. Trên LINE bấm 2 lần ("Chấp nhận rủi ro QA" →
   "Tôi chấp nhận"), như `accept` của video. Tự duyệt (`auto_approve.json`), agent và MCP không bấm được nút này.
4. **Bấm xong:**
   - Bước đó `completed` với `approved_by: human`, `human_approved=true` (người đã duyệt bản này).
   - Ghi `projects/<job>/qa/accepted_risks.json`: `{<stage>: {by: "human", at, model, issues: [các lỗi chặn], score}}`,
     theo schema mới `schemas/accepted_risks.schema.json`.
   - Job chạy tiếp từ bước sau.
5. **Bước có cổng duyệt** (`script`, `scene_plan`): bấm nút được tính là người duyệt bước đó, không hỏi duyệt thêm lần
   nữa. Muốn đọc hay sửa trước thì vẫn dùng nút sửa tay như hiện nay.
6. **Hết hiệu lực khi bản đó đổi:** làm lại, sửa tay, khôi phục, hoặc invalidate (quy tắc 7) đều xoá mục của bước đó
   trong `accepted_risks.json`, bản cũ vào `versions/`. Bản mới chấm QA lại từ đầu.
7. **Nút "Viết lại" vẫn được gợi ý ⭐.** Nút chấp nhận rủi ro không bao giờ được gợi ý.

### 2. Khi đăng

1. Preflight (`services/publish/preflight.py`) **cảnh báo, không chặn**:
   *"Bước Script chưa đạt QA, bạn đã chấp nhận rủi ro (…)"*, liệt kê từng bước đã chấp nhận.
2. **Job có rủi ro đã chấp nhận không tự đăng**, kể cả khi ô *Tự đăng* (ADR-0036) đã tick hay series có lịch PB8.
   Người phải bấm Đăng sau khi xem cảnh báo. LINE báo một dòng: *"Job #… có bước chấp nhận rủi ro QA → chờ bạn bấm
   Đăng"*. Quy tắc 7 ("không bao giờ tự đăng") giữ nguyên, nay chặt hơn.
3. **Link nguồn chết** (`qa/research_links.json`) không in ra phần nguồn của caption / mô tả. Mục đó ghi
   *"(chưa kiểm chứng được nguồn)"*, và checklist caption thêm dòng "Kiểm chứng nguồn" cho fact đó.

### 3. Bỏ ADR-0063 (Research cần internet)

Code trở lại như trước ADR-0063:
- bỏ `_research_needs_internet` trong `services/creative/engine.py`;
- bỏ cấu hình `creative.research_models` (API `PUT /api/config/creative`, `EnginePlan`, `check_research`);
- bỏ thông báo LINE / log `research_note` trong runner;
- bỏ dòng "Research (cần internet)" và cảnh báo offline trên app (`cards.tsx`, `EnginePicker.tsx`, `system.ts`, kiểu
  TS);
- bỏ test `tests/creative/test_research_internet.py` (trừ test chuyển model khi trả lời rỗng: giữ, chuyển sang file
  khác) và các assert `research_models` trong `tests/bff/test_api.py` cùng test app.

Bước Research lại dùng model của job (thứ tự `resolve` như nguồn). Link tự dựng vẫn bị kiểm link chặn, nhưng giờ có
nút chấp nhận rủi ro.

**Không bỏ** (độc lập với ADR-0063):
- chuyển sang model sau khi model trả lời rỗng (`SWITCH`);
- gắn `./config` vào container và báo 409 khi cấu hình chỉ đọc;
- giữ khoá Claude API khi lưu `creative`;
- luật câu cần tránh tính chữ của góc đã chọn;
- sửa prompt kịch bản.

Khoá `research_models` đang có trong `config/studio.yaml` của máy chủ dự án sẽ không còn được đọc. Agent hỏi trước
khi xoá dòng đó (cấu hình của người dùng).

### 4. Năm lớp

Nút là việc của `services/orchestrator` (`fixes.options` + `Runner._fix`). App chỉ hiển thị `fixes` của job như hiện
nay và hiện hộp xác nhận. LINE dùng nút sẵn có của tin lỗi. API không có endpoint mới: đi qua façade `handle()` với
`action=fix&fix=accept_qa`. Không cần capability mới: nút chỉ hiện khi bước do model trên máy viết, và chỉ có ở
profile có `ai.local`.

## Hệ quả

- **Được:**
  - Job chạy bằng model nhỏ trên máy không còn kẹt vô hạn ở QA. Người xem lỗi và tự quyết làm tiếp.
  - Không còn dồn bước Research sang model API (tiết kiệm quota Gemini, không cần cấu hình thêm).
- **Mất / rủi ro:**
  - Video có thể có câu sai sự thật, độ dài lệch, hoặc nguồn chưa kiểm chứng. Chỉ còn người chặn: cảnh báo khi đăng,
    không tự đăng, link chết không in ra.
  - Một bước chấp nhận rủi ro có thể làm bước sau cũng hỏng QA (vd research thiếu fact → kịch bản thiếu nguồn). Mỗi
    bước sau lại có nút riêng nếu cũng do model trên máy viết.
- **Khác nguồn:**
  - Nguồn không có nút này cho bước sáng tạo. Ghi bảng delta `docs/port/BASELINE.md`.
  - Golden P-2: `fixes` của job `qa_failed` ở bước script có thêm một mục. Ghi vào `KNOWN` của
    `tools/parity/golden_api.py`.
- **Test:**
  - `fixes.options`: có nút / không nút theo model, theo schema, theo bước.
  - `Runner._fix accept_qa`: xác nhận LINE 2 lần, `approved_by: human`, `accepted_risks.json`, chạy tiếp.
  - invalidate xoá mục đã chấp nhận.
  - preflight: cảnh báo, không tự đăng.
  - caption: link chết không in ra.
  - app: hộp xác nhận.

## Phương án đã cân nhắc

| Phương án | Vì sao không chọn |
|---|---|
| Giữ ADR-0063 và thêm nút | Chủ dự án muốn bỏ việc chuyển Research sang model API: đã có nút thì không cần |
| Nút cho mọi model (cả API / Claude) | Chủ dự án chỉ yêu cầu cho model trên máy; model API viết sai thì nên viết lại hoặc đổi model |
| Hạ ngưỡng QA khi model trên máy viết | Tự động cho qua câu sai, không có người quyết; video lỗi lặng lẽ đi tiếp |
| Tự chuyển bước hỏng sang model API sau N lần | Tốn quota không báo trước; chủ dự án muốn người quyết |
| Cho qua cả khi JSON hỏng / sai schema | Các bước sau đọc file đó sẽ vỡ; job hỏng ở chỗ khó hiểu hơn |
| Vẫn tự đăng job đã chấp nhận rủi ro | Video có lỗi đã biết lên kênh mà không ai xem lại; trái tinh thần quy tắc 7 |
