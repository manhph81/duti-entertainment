# ADR-0001: Orchestrator dùng Temporal

> Ngày: 2026-12-01 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận — chủ dự án chọn trực tiếp khi duyệt PLAN, xác nhận lại 2026-12-01**

## Bối cảnh
README đích yêu cầu *Orchestrator architecture + saga pattern microservice*. Nguồn (AI-film-studio) điều phối bằng `gateway/runner.py`
(1 855 dòng, 3 thread nền trong 1 tiến trình, trạng thái SQLite + checkpoint file). Vòng đời job có: chờ người duyệt nhiều ngày,
tạm dừng tới giờ reset quota, giới hạn video/ngày, tự chạy tiếp sau khi tắt máy, khoá GPU dùng chung.

## Quyết định
Dùng **Temporal** (Python SDK `temporalio`) làm engine của service `orchestrator`.

- Mỗi luồng nghiệp vụ là 1 workflow (saga); bước = activity chạy ở worker của service sở hữu.
- Cổng duyệt / lệnh người dùng = **signal**; `status`, `quota`, `job next` = **query**; hết quota, giới hạn ngày, hẹn giờ đăng = **timer bền**.
- Tắt máy giữa chừng = Temporal replay (thay `recover_interrupted`); activity dài (assets, render) gửi heartbeat và phải idempotent.
- Khoá GPU = workflow mutex `gpu-lock` (1 người giữ) cho mọi service dùng GPU, kể cả Ollama/Lab.
- Profile `local`: `temporal server start-dev` (1 binary, native macOS/WSL2), `run.sh` tự tải.

## Hệ quả
- (+) Khớp sẵn vòng đời job; bỏ được nhiều code tự viết (retry, timer, recover).
- (−) Thêm 1 tiến trình nền; workflow phải deterministic (không IO trong workflow code).
- Rủi ro RAM trên M1 16 GB khi chạy cùng mflux/TTS → **spike G4.1 đo trước**; nếu không đạt, quay lại phương án B (orchestrator tự viết + outbox + NATS JetStream) bằng ADR mới.

## Phương án đã cân nhắc
B: orchestrator tự viết + outbox + NATS JetStream · C: giữ runner, chỉ tách service
