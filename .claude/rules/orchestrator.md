---
paths:
  - "services/orchestrator/**/*.py"
  - "pipelines/*.yaml"
---

# Orchestrator

Quy tắc gốc: `AGENTS.md` mục 5, 7.

## Bắt buộc

- `workflows.py` chỉ có code deterministic; IO nằm ở `temporal_worker.py` (activity) và `runner.py` (nghiệp vụ).
- Loại C / R / P **chỉ là chú thích** cạnh `STEP_KINDS`: `services/orchestrator/workflows.py:39-41`. Thêm loại bước thì sửa chú thích, `STEP_KINDS` và `runner.step_kind` cùng lúc.
- Retry: bước dùng `AFTER_CRASH` (không giới hạn, chỉ khi worker chết), nên bước phải chạy lại được: `services/orchestrator/workflows.py:32-36`. Lỗi của chính công việc do runner ghi nhận, không ném lên Temporal.
- Đổi workflow đang có lịch sử: dùng `workflow.patched`: `services/orchestrator/workflows.py:125`. Test replay: `tests/orchestrator/test_workflows.py:342`.
- Việc dùng GPU: `gpu.claim(owner)`, không được thì trả job về `queued`, nhả trong `finally`: `services/orchestrator/runner.py:906-921`.
- Trạng thái stage chỉ ghi bằng `checkpoint.write()` / `reset()`: `services/orchestrator/checkpoint.py:49`.
- Bước do runner tự chạy khai báo ở `tool:` của pipeline: `pipelines/music-lyric.yaml:27-29`, chạy bởi `services/orchestrator/runner.py:1063-1065`.
- Tác vụ từ UI: `@kind(...)` trả `Spec(argv, …)` từ tham số đã kiểm: `services/orchestrator/tasks.py:190-206`.

## Bẫy

- `gpu-lock` là biến trong bộ nhớ tiến trình gateway (`services/orchestrator/gpu.py:16-18`), không phải khoá có hạn trong Temporal. Tiến trình khác không tự thấy.
- Pipeline `shorts-viral` vẫn hard-code `assets` / `edit` / `compose`: `services/orchestrator/runner.py:1066-1077`. Pipeline mới không làm theo.
- Thêm pipeline phải sửa đồng bộ: `pipelines/<tên>.yaml`, `libs/contracts/pipeline.py:18`, `services/orchestrator/invalidate.py:50`, regex ở `services/bff/api.py:1692`.
- `tasks:` trong `config/capabilities.yaml:120` ghi capability của từng loại tác vụ; loại không khai báo mặc định là `core.studio`.
- Test cần Temporal CLI tự bỏ qua khi thiếu: xanh chưa có nghĩa là đã kiểm kịch bản crash.
