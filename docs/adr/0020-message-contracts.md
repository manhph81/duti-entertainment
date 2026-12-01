# ADR-0020: Schema lệnh / event giữa service — JSON Schema có version, envelope chung, test contract hai phía

> Ngày: 2026-12-01 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận — chủ dự án duyệt phương án A 2026-12-01**

## Bối cảnh
AGENTS.md quy tắc 6 yêu cầu: mọi lệnh / event giữa service phải có schema trong `libs/contracts`, có version, và có
test contract ở cả hai phía. ADR-0006 đã chốt kênh truyền: **lệnh** đi qua Temporal activity, **truy vấn** qua REST
nội bộ, **event** cho UI / notify qua outbox của orchestrator. PLAN §3.4 nêu ví dụ `JobStageCompleted`,
`ApprovalRequested`, `PublishRecorded`.

Sau G3.2 / G3.3, mọi lời gọi giữa service đã đi qua port in-process (ADR-0018), nhưng còn 4 chỗ chưa có hợp đồng:
- Port truyền `dict` tự do; `Protocol` chỉ khoá **tên tham số**, chưa khoá **hình dữ liệu**.
- Event hiện là bảng `events(ts, job_id, kind, detail)` của `orchestrator/store.py`. Có 13 loại `kind` (`started`,
  `failed`, `stopped`, `push`, `release`, `created`, `deleted`, `public_url`…). Trường `detail` là chuỗi tự do, ví dụ
  `"<stage>|<reason>|<chi tiết>"`.
- UI (`/api/events`) và LINE (`runner._push`) đọc trực tiếp những chuỗi đó.
- G4 sẽ đổi port sang Temporal activity. Payload của activity được Temporal lưu vào lịch sử workflow, nên khi đổi
  hình dữ liệu phải có version, nếu không thì replay sẽ hỏng.

16 schema artifact (`schemas/*.schema.json`, JSON Schema, kiểm bằng `libs/contracts/schemas.py`) giữ nguyên byte
theo P-3. ADR này không đụng tới chúng.

## Quyết định
1. **Định dạng: JSON Schema** (cùng draft và cùng bộ kiểm với 16 schema artifact). File đặt ở
   `libs/contracts/messages/<Tên>.v<N>.schema.json`; `libs/contracts/messages.py` có `validate(name, version, data)`
   và `example(name, version)`. Lý do chọn JSON Schema:
   - một bộ kiểm duy nhất cho cả artifact lẫn message;
   - app Expo sinh kiểu TypeScript thẳng từ đó (ADR-0010);
   - không ràng code nghiệp vụ vào pydantic.
2. **Envelope chung cho mọi event:**
   `{"type", "version", "id", "at", "job_id"?, "source", "data"}`.
   - `type` là tên dạng PascalCase, thì quá khứ (`JobStageCompleted`).
   - `version` là số nguyên, chỉ tăng khi thay đổi phá vỡ.
   - `source` là service phát event.
   - `id` dùng để chống trùng (outbox giao ít nhất một lần).

   Lệnh (input của activity) **không** dùng envelope: mỗi lệnh có schema riêng, kèm trường `version`.
3. **Quy tắc version:**
   - Thêm trường *tuỳ chọn* thì giữ version (schema đặt `additionalProperties: true` ở `data`).
   - Đổi tên, xoá, đổi kiểu hay bắt buộc thêm một trường thì tạo file `v<N+1>`. Bên nhận phải đọc được **N và N−1**
     cho tới khi lịch sử Temporal cũ hết hạn; test kiểm việc này.
   - Không sửa file của một version đã phát hành.
4. **Test contract hai phía**, nằm trong `tests/contracts/`:
   - **Phía phát:** hàm của service sở hữu dựng message (ví dụ `orchestrator.events.stage_completed(…)`). Test gọi
     hàm đó với dữ liệu job mẫu `0001` và validate theo schema.
   - **Phía nhận:** mỗi schema có ví dụ `examples/<Tên>.v<N>.json`. Test đưa ví dụ vào hàm đọc của bên nhận
     (notify, bff `/api/events`) và kiểm rằng không lỗi và kết quả đúng.
   - **Harness:** mỗi `type` có schema, có ví dụ, có ít nhất một bên phát và một bên nhận được đăng ký; ví dụ phải
     validate được.
5. **Phạm vi G3.4.** Chỉ khoá hợp đồng, **không đổi hành vi** (P-2 / P-4 vẫn phát lại trùng khớp):
   - **Event**, ánh xạ từ 13 `kind` đang có:
     - `JobCreated`, `JobDeleted`
     - `JobStageStarted`, `JobStageCompleted`, `JobFailed`, `JobStopped`
     - `ApprovalRequested`, `ReleasePublished`, `PublishRecorded`
     - `LinePushed`, `PublicUrlChanged`, `RunnerError`
   - Bảng `events` và chuỗi `detail` **giữ nguyên** để UI cũ và golden không đổi. Orchestrator ghi thêm cột `msg`
     (JSON đã validate) **song song**. Outbox thật (G4) sẽ đọc từ cột `msg`.
   - **Lệnh:** input của các port mà G4 sẽ thành activity, trước hết là `RunStage`, `ApproveStage`, `RenderJob`,
     `PublishPost` và `Command` của LINE (đã có trong `libs/contracts/commands.py`). Mỗi lệnh có schema và version,
     và adapter validate input khi chạy test.
   - Port chỉ đọc (truy vấn) giữ `dict` như hiện nay. Tới G5, mỗi port chỉ đọc có schema riêng khi chuyển sang REST.

## Hệ quả
- **Được:**
  - G4 thay port bằng Temporal activity mà payload đã có version;
  - UI mới và LINE đọc event có kiểu thay vì tách chuỗi `detail`;
  - app Expo sinh được kiểu TypeScript.
- **Phải trả:**
  - thêm khoảng 20 file schema và ví dụ;
  - mỗi event mới phải có schema, ví dụ, bên phát và bên nhận (harness bắt khi thiếu);
  - cột `msg` làm DB của orchestrator đổi schema. `CREATE TABLE IF NOT EXISTS` + `ALTER TABLE ADD COLUMN` nếu thiếu,
    nên DB cũ vẫn mở được.
- **Không đổi:** 16 schema artifact, path và JSON của `/api/*`, nội dung tin LINE.

## Phương án đã cân nhắc
- **A (đề xuất).** JSON Schema + envelope + ví dụ + test hai phía, như trên.
- **B.** Model pydantic là nguồn, xuất JSON Schema khi build.
  - Ưu điểm: có kiểu Python ngay, FastAPI đã dùng pydantic.
  - Nhược điểm: `libs/contracts` phụ thuộc pydantic; hai nguồn sự thật (model và file xuất ra) dễ lệch nhau;
    version nằm trong tên class.
- **C.** Chỉ dùng `TypedDict` / dataclass trong Python (như ghi chú ở ADR-0018 mục 2).
  - Ưu điểm: nhẹ nhất.
  - Nhược điểm: không kiểm lúc chạy, không sinh được kiểu TS cho app, chưa thoả "test contract hai phía".
- **D.** Để G4 làm cùng Temporal.
  - Nhược điểm: G4 vừa đổi runtime vừa đổi hợp đồng, nên khi replay lỗi sẽ khó biết lỗi do phần nào.
