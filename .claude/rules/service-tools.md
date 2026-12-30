---
paths:
  - "services/media/**/*.py"
  - "services/beat/**/*.py"
  - "services/creative/**/*.py"
  - "services/qa/**/*.py"
  - "services/publish/**/*.py"
  - "services/catalog/**/*.py"
  - "services/notify/**/*.py"
  - "libs/platform/**/*.py"
  - "libs/common/**/*.py"
  - "scripts/**"
---

# Service và công cụ dòng lệnh

Quy tắc gốc: `AGENTS.md` mục 4 (macOS và WSL2), 6, 8.

## Bắt buộc

- Công cụ có `main(argv) -> int`, kết thúc bằng `result.run("<tên>", main)`: `services/media/tts.py:138-140`. Thiếu thì `tests/libs/test_result.py` đỏ và runner mất lý do lỗi.
- Service không import service khác; gọi qua `ports`: `libs/common/ports.py:30-41`. Port mới gồm Protocol ở `libs/contracts/ports/` và adapter ở `services/<tên>/port.py`.
- Báo cáo QA phải **đo thật**: `services/media/dub_render.py:487`.
- Bí mật đọc bằng `get_secret`: `libs/platform/env.py:53-66`.
- Đường dẫn: `PROJECT_ROOT` (`libs/platform/__init__.py:6`), `data_dir()` (`libs/platform/platform.py:82`), `artifacts.store()`.
- Gọi lệnh ngoài: `subprocess.run([...])` dạng list, thêm `encoding="utf-8"` khi đọc chữ (tên file và lời thoại có tiếng Việt).
- Script bash chạy được trên bash 3.2 của macOS: không dùng `declare -A`, `mapfile`, `${x,,}`. File `.sh` chạy trực tiếp phải có quyền thực thi trong git.

## Bẫy

- Biến không bí mật trong `.env` chỉ có tác dụng khi tên nằm trong `MACHINE_KEYS`: `libs/platform/__init__.py:10-20`.
- Đốt chữ vào hình cần ffmpeg có libass; `has_ffmpeg_filter` kiểm việc này. Bản ffmpeg thiếu libass làm test render thật tự bỏ qua.
- `studio/`, `gateway/` chỉ là shim cho lệnh gõ tay (`studio/checkpoint.py:1`): không sửa, không import.
