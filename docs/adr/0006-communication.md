# ADR-0006: Lệnh = activity, truy vấn = REST nội bộ, event = outbox

> Ngày: 2026-12-01 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận — theo đề xuất khi duyệt PLAN**

## Bối cảnh
Cần chọn kiểu giao tiếp giữa service.

## Quyết định
Lệnh đổi trạng thái đi qua Temporal activity (retry/backoff/timeout khai báo). Đọc dữ liệu: REST nội bộ có token service. Event cho UI/notify: outbox của orchestrator.

## Hệ quả
Không cần broker riêng ở profile `local`.

## Phương án đã cân nhắc
Broker (Kafka/NATS) cho mọi giao tiếp
