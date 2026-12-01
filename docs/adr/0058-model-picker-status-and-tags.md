# ADR-0058: Bộ chọn model hiện trạng thái và phân loại như local-ai-agent

> Ngày: 2026-12-09 · Người quyết định: chủ dự án · Người soạn: agent (Claude Code)
> Trạng thái: **Chấp nhận** — chủ dự án duyệt 2026-12-09 (chat: "Duyệt ADR-0058")

## Bối cảnh

Chủ dự án (2026-12-09, kèm ảnh bộ chọn model của local-ai-agent): *"cần fill trạng thái model và phân loại như bên
local-ai cho các model của film-studio"*.

Bộ chọn model của local-ai-agent (`ui/index.html`, dữ liệu từ `GET :8888/api/providers/models`):

- nhóm **🆓 Miễn phí — không tốn credit, có giới hạn request/ngày (N)** lên đầu, rồi các nhóm theo mức phù hợp
  (`✓ Model mạnh` / `◐ Model đa năng / nhanh` / `? Chưa phân loại`), mỗi nhóm có số model;
- mỗi dòng: biểu tượng mức phù hợp, **nhãn dùng cho việc gì** (`[Chuyên code]` `[Tài liệu / Knowledge]`
  `[Visual Docs]` `[Multimodal]` `[Đa năng / Reasoning]` — tính từ `capabilities`, `input_modalities`,
  `output_modalities` và tên model), tên model, **trạng thái hạn mức** (`⛔ hết quota ngày` · `⏳ đang giới hạn/phút` ·
  `💳 hết credit`, từ `quota_state` / `quota_text`).

Bộ chọn của film-studio (`apps/app/src/lib/engines.ts`, `GET /api/engines` ← `services/bff/api.py engines_catalog`) chỉ
có: nhóm theo mức hợp với **bước** (Nên dùng / Dùng được / Không nên — theo `stage_need`, tốt hơn nhóm chung của
local-ai), đuôi `· free`, ghi chú `⛔ hết quota hôm nay`. Nó **ẩn** model hết credit (chỉ đếm "đã ẩn N model"), không
có nhóm miễn phí, không có nhãn, không hiện giới hạn theo phút, và không biết các model mà chính studio đã ghi là hết
quota ngày (`projects/_models/quota_day.json`, cùng ngày 2026-12-09).

Đổi hình JSON của `/api/engines` khác nguồn → cần ADR (quy tắc 6, P-2).

## Quyết định

1. **`/api/engines`** — mỗi model trong `local.sources[].models[]` có thêm 2 trường (chỉ khi có giá trị; model Ollama /
   bản ghi golden không đổi):
   - `tags`: danh sách nhãn dùng cho việc gì — cùng quy tắc với `_modelUseTags` của local-ai-agent (capabilities /
     modalities trước, rồi tên model; không có nhãn nào → `["Đa năng / Reasoning"]`). Tính ở bff (một chỗ), app chỉ hiện.
   - `quota`: `{"state": "day" | "minute" | "credit", "text": "<câu giải thích>"}` — từ `quota_state` / `quota_text` của
     local-ai-agent, **hoặc** bản ghi hết quota ngày của chính studio (`services/creative/model_quota`, kèm giờ reset
     "tới 08:00 10/12"). Có `blocked` như cũ cho `day` và thêm cho `credit`.
2. **Model hết credit không còn bị ẩn**: hiện trong nhóm của nó, **làm mờ, không chọn được**, kèm `💳 hết credit`
   (như ảnh của local-ai). `hidden` chỉ còn đếm model không viết được chữ (TTS, embedding, ảnh, nhạc, live…).
3. **App** (`engines.ts` `modelOptions`, dùng cho cả model chính lẫn model dự phòng):
   - nhóm **🆓 Miễn phí (N)** lên đầu (model `free`, không bị chặn);
   - sau đó các nhóm theo bước như hiện tại: `✓ Nên dùng cho <bước> (N)` / `◐ Dùng được (N)` / `✗ Không nên (N)`;
   - mỗi dòng: `✓|◐|✗ [nhãn] [nhãn] tên-model  ⛔/⏳/💳 trạng thái` (cùng thứ tự như local-ai); dòng gợi ý dưới bộ chọn
     thêm `quota.text` khi model đã chọn đang bị giới hạn.
   - danh sách Nguồn giữ nguyên, thêm số model miễn phí của nguồn (`🆓N`).
4. Không đổi: cách chọn model, model dự phòng, việc bỏ qua model hết quota ngày khi chạy (local_agent.complete), giao
   diện `ui/` cũ (chỉ app Expo — `ui/` cũ giữ như nguồn tới P-8).

## Hệ quả

- Người chọn model thấy ngay model nào miễn phí, model nào đang hết quota / hết credit / bị giới hạn theo phút, và model
  hợp việc gì — không phải mở local-ai-agent để xem.
- Danh sách dài hơn (model hết credit hiện lại, làm mờ). Model hết credit vẫn không chọn được.
- `/api/engines` khác nguồn: 2 trường mới trên model API + model hết credit có mặt (`blocked: true`). Ghi ở
  `docs/port/BASELINE.md`; test bff + test app (`engines.test.tsx`); bản ghi golden (gateway tắt, không có model API) không
  đổi.
- Quy tắc nhãn là bản chép của local-ai-agent (repo khác, của dự án): khi local-ai-agent đổi quy tắc, cập nhật theo.

## Phương án đã cân nhắc

- **App tự tính nhãn từ tên model** (không đổi API): thiếu `capabilities` / modalities nên nhãn sai nhiều (Gemini không
  có chữ "vision" trong tên); vẫn phải đổi API cho trạng thái phút / credit. Không chọn.
- **Gọi thẳng `:8888/api/providers/models` từ app**: app không được gọi ra ngoài `/api` của studio (quy tắc 10), và
  thiếu bản ghi hết quota của studio. Không chọn.
- **Bỏ nhóm theo bước, dùng nhóm chung của local-ai** (`Model mạnh` / `Đa năng`): mất phần "hợp với bước này" mà studio
  đang có. Không chọn — giữ nhóm theo bước, chỉ thêm nhóm miễn phí, nhãn, trạng thái.
