@AGENTS.md

## Riêng cho Claude Code
- Đang port từ AI-film-studio: làm theo giai đoạn trong `PLAN.md`; mỗi PR một nhóm dòng của `docs/port/BASELINE-INVENTORY.md`.
- Làm video: dùng skill `/produce-video` (`.claude/skills/produce-video/`), tức đi theo `skills/meta/executive-producer.md` và `job next <id>` (`./scripts/job.sh next <id>`). Đọc director skill của stage **trước** khi làm stage đó.
- Khi tới bước render / tải model / train / deploy: theo quy tắc 3 trong AGENTS.md — đưa lệnh, dừng, chờ người dùng báo.
- Quyết định mới hoặc đổi yêu cầu: soạn ADR / sửa SPEC rồi hỏi người dùng, không tự chốt.
