---
paths:
  - "tests/**/*.py"
---

# Test Python

## Bắt buộc

- Đặt ở `tests/<service>/test_*.py`; `tests/harness/` dành cho kiểm cấu trúc repo.
- Test chạm dữ liệu **phải** đặt `STUDIO_DATA_DIR` về `tmp_path`: `tests/bff/test_api.py:22`. conftest không làm hộ; thiếu là ghi vào `projects/` thật.
- Dựng app theo `tests/bff/test_api.py:21-42`: Store ở `tmp_path`, `LineClient(None)`, truyền `claude=` và `script=` giả vào Runner, `TestClient` với `base_url="http://127.0.0.1:8080"`.
- conftest đã chặn `.env`, Temporal thật, service từ xa và mạng: `tests/conftest.py:28-52`. Không gỡ.
- Chạy được trên cả macOS và Linux / WSL2: không dùng đường dẫn cứng, không dựa vào cờ riêng của một phiên bản Node.
- Test chuyển từ nguồn giữ tên và assert; đổi hoặc bỏ phải có ADR (`AGENTS.md` mục 13).

## Bẫy

- Nhiều test tự bỏ qua khi thiếu job mẫu 0001, Temporal CLI hoặc ffmpeg. Đọc số "skipped" trước khi kết luận. `make port-fixtures` khôi phục job 0001.
- Hook `block-test-edits` chặn sửa test có sẵn. Cần sửa thật thì người mở phiên với `ALLOW_TEST_EDITS=1`.
