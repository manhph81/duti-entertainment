# ADR-0063: Research cần internet — model trên máy không làm bước Research

> Ngày: 2026-12-10 · Người quyết định: chủ dự án · Người soạn: agent (Claude Code)
> Trạng thái: **Thay bởi [ADR-0064](0064-accept-qa-risk-local-model.md)** (2026-12-10) — trước đó chấp nhận 2026-12-10 (chat: "Duyệt ADR-0063")

## Bối cảnh

- Job 0064 (2026-12-10, video kiến thức, kênh Đời Sống, qwen3:8b mọi bước): bước Research viết 4 lần, lần nào cũng có
  link nguồn tự dựng (`nhnn.gov.vn/…/bao-cao-lai-suat-tin-dung-2023`, `gso.gov.vn/…`, `vietinbank.vn/…` 404) → kiểm
  link (`services/qa/link_check.py`) chặn, job dừng. Model Ollama chạy trên máy **không có internet**: prompt đã cảnh
  báo, nhưng nó không có nguồn thật để dẫn, viết lại bao nhiêu lần cũng vậy. qwen3:14b cũng thế (chỉ chậm hơn ~2,3×).
- Lịch sử: chưa job nào qua bước Research bằng model Ollama. Mọi job đã qua dùng Gemini qua local-ai-agent
  (0001–0007, 0023, 0040–0042, 0059, 0061: `gemini-3.1-flash-lite`, `gemini-3.7-flash`, `gemini-3.8-flash`,
  `gemini-flash-latest`) hoặc Agent chat.
- Đặt sẵn `creative.stages.research` trong cấu hình **không giải quyết được**: thứ tự chọn model
  (`services/creative/engine.py` `resolve`) là *lần chạy › job · bước › job › cấu hình · bước › cấu hình › máy* — job
  chọn qwen3:8b cho mọi bước (như 0063, 0064 tạo qua LINE) thắng cấu hình theo bước.
- Chủ dự án (2026-12-10): chọn model mạnh cho job thì không được bị kéo về qwen3:8b; chọn qwen3:8b thì không được làm
  chậm thêm — *"đề xuất khác đi"*, rồi *"Soạn ADR"*.

Bước Research có ở `shorts-viral` (kiến thức, truyện ngắn / truyện dài) và `animation` (mọi loại: facts, story, lesson,
values). Link nguồn được kiểm ở mọi mode; ở truyện / dạy học research còn là bối cảnh, nhân vật, beat — model trên máy
viết yếu hơn model API ở bước "strong" này (`STAGE_NEED`). Chủ dự án (2026-12-10): *"Phải áp cho tất cả"* — mọi bước
Research, không chia theo mode. Không bị ảnh hưởng: tập series lấy research từ kho của series (không gọi model),
`story-dub` (không có bước Research).

## Quyết định

1. **Cấu hình mới** `creative.research_models` (`config/studio.yaml`): danh sách model local-ai **có internet** (model
   API `api:<account_id>:<model_id>`, không nhận tên model Ollama), thử theo thứ tự. Trống = quy tắc tắt (như nguồn).
   `PUT /api/config/creative` nhận / giữ trường này giống `fallback_models` (kiểm cùng cách, lưu không gửi thì giữ);
   trang Trạng thái → Engine có thêm dòng **Research (cần internet)** chọn 1–2 model bằng cùng bộ chọn model (ADR-0058).
2. **Quy tắc** — trong `engine.resolve` cho bước `research`, khi **cả** các điều kiện:
   - engine là `local` và model đã chọn **chạy trên máy** (không phải `api:…`, kể cả "Tự chọn theo máy");
   - **mọi** job có bước Research do model viết — mọi pipeline, mọi mode (kiến thức, truyện, hoạt hình facts / story /
     lesson / values);
   - model đó **không** do người chọn riêng cho bước Research (lớp *lần chạy* hoặc *job · bước*);
   - `creative.research_models` có model;

   thì bước Research dùng `research_models` (model đầu tiên, các model sau là dự phòng — trước danh sách
   `fallback_models` của job), `source = "research cần internet"`. Model hết quota ngày được bỏ qua như mọi model
   (`model_quota`, 2026-12-09).
3. **Không đổi**: job / cấu hình chọn model API → mọi bước dùng đúng model đó, kể cả Research. Engine `claude` / `chat`
   không bị đụng. Các bước khác của job chọn qwen3:8b vẫn chạy qwen3:8b. Người chọn tay model Ollama riêng cho bước
   Research → giữ, chỉ cảnh báo (dòng gợi ý dưới bộ chọn + trace): "model trên máy không có internet — link nguồn
   có thể bị chặn".
4. **Hiện rõ**:
   - kế hoạch engine của job (`stages.research`) trả model thật sẽ dùng + `source`; app ghi
     "Research → gemini-… (model trên máy không có internet)";
   - khi chạy: LINE / log job "⚠ research: model trên máy không có internet → dùng <model>".
5. Profile (ADR-0011): quy tắc chỉ có ý nghĩa khi engine `local` bật (`ai.local`: `local`, `compose`); ở `hosted` không
   đổi gì. Không thêm capability mới.

## Hệ quả

- Job chọn qwen3:8b: Research chạy bằng model API (vài chục giây, link thật), các bước còn lại vẫn nhanh trên máy —
  không phải sửa tay từng job, tạo qua LINE cũng được.
- Bước Research của job "local" gửi brief (chủ đề, đối tượng) tới nhà cung cấp API — như khi chọn model API cho job;
  app đã có cảnh báo "Dữ liệu job sẽ gửi tới nhà cung cấp này", hiện cả cho dòng Research.
- Tốn quota API của bước Research (~4–5 nghìn token / job). Hết mọi model trong `research_models` → bước dừng như
  model hết quota hiện nay (lỗi rõ, chờ reset / đổi model), **không** quay về model trên máy.
- `GET /api/engines` / kế hoạch engine của job có `source` mới; `/api/config/creative` có trường mới → khác nguồn, ghi
  `docs/port/BASELINE.md`. Bản ghi golden: cấu hình không có `research_models` → không đổi.
- Test: ma trận mode × model (kiến thức / truyện / hoạt hình facts · story · lesson · values / tập series lấy từ kho /
  story-dub × Ollama / API / chọn tay riêng bước Research / `research_models` trống / hết quota) ở `tests/creative/test_engine.py`; API config + kế hoạch engine ở
  `tests/bff`; app (`engines.test.tsx`) cho dòng Research và chú thích.

## Phương án đã cân nhắc

- **Đặt `creative.stages.research` trong cấu hình**: bị job chọn qwen3:8b đè (thứ tự ưu tiên hiện có). Không chọn.
- **Đổi thứ tự ưu tiên** (cấu hình theo bước thắng job): đổi nghĩa của mọi cài đặt theo bước đang có, ảnh hưởng mọi
  bước, không chỉ Research. Không chọn.
- **App tự điền model API cho bước Research khi tạo job dùng model trên máy**: job tạo qua LINE không có; job cũ không
  được. Không chọn.
- **Dùng qwen3:14b / model trên máy lớn hơn cho Research**: vẫn không có internet, vẫn bịa link. Không chọn.
- **Cho model trên máy tìm web** (công cụ tìm kiếm trong local-ai-agent): việc lớn ở repo khác, model nhỏ vẫn dễ chép
  sai URL. Có thể xem lại sau.
