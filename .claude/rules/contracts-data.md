---
paths:
  - "libs/contracts/**"
  - "schemas/**"
  - "config/**/*.yaml"
  - "services/**/repo.py"
  - "tools/port/**"
---

# Hợp đồng và dữ liệu

Quy tắc gốc: `AGENTS.md` mục 6, 7, 13.

## Bắt buộc

- Artifact: ghi bằng `store().write_json(..., schema="<tên>")` để file sai không xuống đĩa: `libs/platform/artifacts.py:89-95`.
- Message: thêm trường tuỳ chọn thì giữ version; đổi khác thì tạo file `<Tên>.v<N+1>`, không sửa file cũ: `libs/contracts/messages.py:8-10`.
- Loại event mới: thêm vào `libs/contracts/events.py:23` và `WRITTEN` trong `tests/contracts/test_events.py`.
- Đổi schema, message hoặc body của bff: chạy `make app-types`.
- File kho dữ liệu chỉ service chủ được mở: bảng chủ ở `tests/harness/test_repositories.py:12-14`.
- SQLite không có công cụ migration: thêm cột bằng `ALTER TABLE` khi thiếu: `services/orchestrator/repo.py:42-45`. Đổi khác kiểu này phải có ADR.

## Bẫy

- `schemas/`, `config/studio.yaml` và nhiều file tĩnh bị so từng byte với bản gốc: `tests/harness/test_port_parity.py:86-101`. Muốn đổi phải khai báo ở `STATIC_PATCHES` / `STATIC_OWN` trong `tools/port/layout.py` và có ADR.
- File sinh tự động, không sửa tay: `apps/app/src/api/types.gen.ts` (`make app-types`), `.importlinter` (`tools/arch/boundaries.py --write`).
- `compose.yaml` có Postgres và S3 nhưng chưa service nào dùng. Dữ liệu thật là SQLite và JSON trong `projects/`.
