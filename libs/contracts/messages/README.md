# Schema lệnh / event giữa service (ADR-0020)

`<Tên>.v<N>.schema.json` (JSON Schema 2020-12) + `examples/<Tên>.v<N>.json`. Kiểm: `libs/contracts/messages.py`.
Không sửa file của một version đã phát hành — đổi phá vỡ thì thêm `v<N+1>`.

## Event (G3.4a) — envelope `{type, version, id, at, job_id, source, data}`

Bên phát: `Store.log()` của orchestrator, ghi message vào cột `events.msg` cạnh dòng cũ.
Ánh xạ `kind` cũ → type nằm ở `libs/contracts/events.py`. Hàng `kind` / `detail` và `/api/events` giữ nguyên như nguồn.

| Type | `kind` cũ | `data` | Bên nhận hiện có |
|---|---|---|---|
| `JobCreated` · `JobDeleted` | `created` · `deleted` | `{}` | — |
| `JobStarted` | `started` (lần đầu runner chạy job, tính vào giới hạn / ngày) | `{}` | — |
| `JobStateChanged` | `state:<trạng thái>` (trừ `waiting_user`) | `state`, `note` | bff `job_timing` |
| `ApprovalRequested` | `state:waiting_user` | `state`, `note` | bff `job_timing` |
| `JobFailed` | `failed` (`stage\|reason\|chi tiết`) | `stage`, `reason`, `detail` | bff `_failure` (banner) |
| `JobStopped` | `stopped` | `stage`, `reason`, `detail` | — |
| `LinePushed` | `push` (JSON loại tin, hoặc `lifecycle:<loại>`) | `message_types` \| `lifecycle` | — |
| `ReleasePublished` | `release` (`phát hành v<N>`) | `version`, `note` | — |
| `PublicUrlChanged` | `public_url` (`(xoá)` → `null`) | `url` | — |
| `RunnerError` | `runner_error`, `agent_lane_error`, `<tên>_tick_error` | `loop`, `trace` | — |
| `LineEventIgnored` | `ignored_user`, `duplicate_event` | `why`, `ref` | — |
| `AgentActed` | `agent` (bff: việc agent làm qua MCP — `create`, `feedback`, `pause`, `resume`, `cancel`, `task stage_run`; ADR-0051) | `by: agent`, `client`, `action` | — |

**Khác danh sách ví dụ của ADR-0020.** Tên trong ADR được đặt trước khi đọc kỹ code; ở đây tên theo đúng những gì
code đang ghi:
- `JobStageStarted` thành `JobStarted`: dòng `started` là lúc job bắt đầu, không phải lúc một stage bắt đầu; dòng
  `state:running` không mang tên stage.
- `JobStageCompleted` và `PublishRecorded` **chưa có** vì nguồn không ghi event nào cho hai việc này. Thêm chúng
  nghĩa là thêm dòng vào `/api/events`, tức đổi hành vi, nên để G4 làm khi outbox phát từ checkpoint / bản ghi
  đăng bài.
- Thêm `JobStateChanged` và `LineEventIgnored` để mọi `kind` đang có đều có type.

## Lệnh (G3.4b) — không có envelope, có trường `version`

| Lệnh | Bên phát | Bên nhận |
|---|---|---|
| `Command` | edge: `parse_text` / `parse_postback` (LINE) · bff: UI hành động như LINE | orchestrator `Runner.handle()` (`commands.to_message` / `from_message`) |
| `RenderJob` | orchestrator `outgoing.render_job` (runner bước compose, tác vụ `render`) | media `incoming.render_argv` → argv của `scripts/render.sh` (như trước) |
| `ApproveStage` | bff `api.approve_stage` (nút duyệt của job local) | creative `stage_cli.approve_message` → `approve()` |
| `PublishPost` | UI cũ `PublishDialog.js` `body()` (không sửa; thiếu `version` = 1) | orchestrator tác vụ `publish` (`tasks.py`, kiểm giá trị) |

**`RunStage` chưa có:** runner chạy một stage sáng tạo bằng khoảng 15 lời gọi nhỏ vào port `creative` (dựng prompt,
gọi model, ghi output, kiểm…), chưa có một lời gọi "chạy stage" nào để khoá. Lệnh này thành hình khi G4 gom các lời
gọi đó lại thành một activity.
