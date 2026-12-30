---
paths:
  - "services/bff/**/*.py"
  - "services/edge/**/*.py"
---

# API của bff

Quy tắc gốc: `AGENTS.md` mục 6, 10, 11. Dưới đây là cách code đang làm.

## Bắt buộc

- Endpoint mới nằm trong `services/bff/routes/<domain>.py`, trong `register(r, c: Ctx)`, luôn có `dependencies=g`: `services/bff/routes/music.py:22-27`. Module mới thêm vào `register_all`: `services/bff/routes/__init__.py:36`.
- Chỉ hai route không qua guard: `services/bff/routes/system.py:21` (phiên) và `services/bff/routes/devices.py:90` (ghép máy). Không thêm route thứ ba.
- Body có kiểu Pydantic. Muốn app có kiểu TypeScript thì khai báo model trong `services/bff/api.py`, vì script sinh kiểu chỉ đọc file đó (`tools/app_types.py:139-146`), rồi chạy `make app-types`.
- Upload: đọc raw body theo luồng và kiểm kích thước hai lần, không dùng multipart: `services/bff/routes/music.py:29-39`.
- Trả thẳng dict / list, không bọc envelope. Lỗi: `HTTPException(status, detail=<câu tiếng Việt cho người dùng>)`.
- Tính năng tắt theo capability: gọi `require_capability`, trả 409 với tiền tố `[feature_disabled]`: `services/bff/api.py:764-767`.
- Hành động trên job đi qua `api.act()` → `runner.handle()`: `services/bff/api.py:1924`, `services/orchestrator/runner.py:2227`.
- Sửa tay một bước: theo đủ thứ tự `runner.exclusive()` → `not_busy` → invalidate trước → ghi → reset → invalidate sau → `runner_waits`: `services/bff/routes/jobs.py:458-467`.
- Gọi service khác qua `ports.<service>()`: `libs/common/ports.py:30-41`.

## Bẫy

- Không có `exception_handler` chung: lỗi của port hoặc capability không bắt sẽ thành 500.
- `services/bff/api.py` khoảng 2.100 dòng; tính năng mới đặt ở `routes/`, không thêm vào đó ngoài model body.
- Thêm pipeline phải sửa cả regex ở `services/bff/api.py:1692`.
- Không thêm `data_dir()` mới trong route: `tests/harness/test_artifact_access.py` đếm và chặn. File tạm của bff để ở `services/bff/repo.py`.
