@AGENTS.md

## Riêng cho Claude Code
- Đang port từ AI-film-studio: làm theo giai đoạn trong `PLAN.md`; mỗi PR một nhóm dòng của `docs/port/BASELINE-INVENTORY.md`.
- Làm video: dùng skill `/produce-video` (`.claude/skills/produce-video/`), tức đi theo `skills/meta/executive-producer.md` và `job next <id>` (`./scripts/job.sh next <id>`). Đọc director skill của stage **trước** khi làm stage đó.
- Khi tới bước render / tải model / train / deploy: theo quy tắc 3 trong AGENTS.md — đưa lệnh, dừng, chờ người dùng báo.
- Quyết định mới hoặc đổi yêu cầu: soạn ADR / sửa SPEC rồi hỏi người dùng, không tự chốt.

## Harness (quy trình, rule, Hook)
- Quy trình gói việc, cổng duyệt, baseline: `docs/harness/harness.md` (việc tiếp theo ở §14). Hiện trạng code và lỗi có sẵn: `ARCHITECTURE.md`. Khác `AGENTS.md` thì `AGENTS.md` thắng.
- Rule theo loại file tự nạp từ `.claude/rules/`. Trước khi báo xong: `bash .claude/scripts/quality-gate.sh` (`--quick`: bỏ pytest), dán phần tổng kết và so với baseline ở harness §8. Đổi giao diện thì kiểm trên trình duyệt theo `.claude/rules/fe-layout.md`.
- Test hỏng thì sửa code, không sửa test (Hook chặn). Đăng bài, deploy, push: đưa lệnh cho người chạy (Hook chặn).
- Review: `/code-reviewer <mã>`. Duyệt file bàn giao: `/approve <file>`, chỉ người quyết.
