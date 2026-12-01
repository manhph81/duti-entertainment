# ADR-0013: Engine Claude ở hosting — gọi Claude API, chỉ khi chủ studio bật, có trần ngân sách

> Ngày: 2026-12-01 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận** — chủ dự án chọn theo đề xuất (trả lời Q2 của [ADR-0011](0011-deploy-profiles-capabilities.md), phương án c)

## Bối cảnh

- Ở nguồn, engine `claude` = `claude -p` (Claude Code CLI, đăng nhập bằng gói Claude, có `--allowedTools` để tự đọc/ghi file artifact trong `projects/<job>/`). Đây là capability `ai.claude_cli`: chỉ có ở máy đã đăng nhập, nên **chỉ ở profile `local`**.
- Trên hosting, muốn có Claude thì phải gọi **Claude API** bằng API key, tính tiền theo token. Nguồn có chính sách "hết quota thì dừng, mai làm tiếp — không tự chuyển sang API trả tiền" (README nguồn §7.4).
- `ai.local` (Ollama) tắt ở hosting ([ADR-0011](0011-deploy-profiles-capabilities.md)); `ai.chat` (agent lane) vẫn có.

## Quyết định

1. Thêm capability **`ai.claude_api`**. Bật được ở cả 2 profile nhưng **mặc định tắt**; chỉ chủ studio bật trong app (Trạng thái → Engine & model), kèm trần ngân sách. Không tự bật. Không tự chuyển từ `claude_cli` sang `claude_api` khi hết quota gói (chính sách nguồn giữ nguyên).
2. Engine `claude` chọn nơi chạy theo capability đang bật: `ai.claude_cli` (local) → `claude -p` như nguồn; `ai.claude_api` → service `creative` gọi Claude API. Cả hai đều ghi vào `engines.json` + `usage.jsonl` như nguồn. Ở `hosted` nếu `ai.claude_api` đang tắt thì engine `claude` coi như không có → bỏ qua / `engine_unavailable` (ADR-0011).
3. Cách gọi API: `creative` dựng **một prompt tự chứa** (director skill + rule + artifact đầu vào + JSON schema + góp ý / lỗi QA), giống `gateway/local_agent.py` của nguồn. Model trả artifact trong khối `<<<FILE …>>>`; `creative` tự ghi qua `ArtifactStore`. Sau đó vẫn validate schema + QA + retry như mọi engine. Bộ dựng prompt dùng chung cho `local` và `claude_api`.
4. Bước research cần web: bật công cụ web search phía server của Claude API cho riêng bước này. Link nguồn vẫn qua `link_check` như nguồn.
5. Model: giữ bí danh của nguồn (`sonnet` | `opus` | `haiku`, trống = mặc định). Bảng bí danh → model id nằm trong `config/studio.yaml` (`creative.claude_api_models`), không hard-code trong code, để nâng model chỉ là sửa cấu hình.
6. Ngân sách:
   - `creative.claude_api.daily_budget_usd` + `monthly_budget_usd` (mặc định nhỏ, chủ studio đặt);
   - ước tính trước mỗi lần gọi, ghi chi phí thật sau mỗi lần gọi;
   - sắp vượt trần → mã lý do có sẵn **`budget_exceeded`** → `awaiting_human` (tăng ngân sách / engine khác / huỷ), giống nguồn;
   - hiện chi phí trên thẻ video như `usage.jsonl` của nguồn.
7. Bí mật: `ANTHROPIC_API_KEY` chỉ ở secret store (hosted) / `.env` (local), đọc qua `get_secret`, không bao giờ ra log / API.

## Hệ quả

- (+) Bản hosting chạy được đủ 6 bước sáng tạo bằng Claude khi chủ studio muốn, và chi phí bị kiểm soát.
- (+) Một bộ dựng prompt cho `local` và `claude_api` → kết quả 2 engine dễ so sánh (Lab sau này).
- (−) Có chi phí theo token; chất lượng có thể khác `claude -p` vì model không tự đọc thêm file, chỉ thấy những gì trong prompt → kiểm bằng golden run + QA script như các engine khác.
- (−) Thêm 1 nhánh engine phải test: test ma trận capability (bật / tắt × local / hosted) + test ngân sách (`budget_exceeded`).

## Phương án đã cân nhắc

- **(a) Tắt Claude ở hosting, chỉ còn `chat`:** không tốn tiền, nhưng hosting không tự làm bước sáng tạo.
- **(b) Luôn gọi Claude API ở hosting:** trái chính sách "không tự chuyển sang API trả tiền".
- **Chạy `claude -p` trong container:** phải đưa phiên đăng nhập gói Claude cá nhân vào container chạy trên hosting (lộ phiên khi container / image bị truy cập); loại vì lý do bảo mật phiên. Điều khoản sử dụng của gói cho trường hợp này **chưa được xác minh**.

## Đính chính
- 2026-12-01: bỏ khẳng định "không phù hợp điều khoản" ở mục Phương án (chưa có nguồn); lý do loại giữ là bảo mật phiên. Quyết định không đổi. (review 2026-12-01, Nhẹ 2)
