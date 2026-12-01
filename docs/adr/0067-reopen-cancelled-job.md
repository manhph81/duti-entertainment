# ADR-0067: Mở lại job đã huỷ; nút bước tiếp theo theo engine đã chọn

> Ngày: 2026-12-28 · Người quyết định: chủ dự án (chat: "làm cả hai thay đổi UI, cho mở lại job đã huỷ") · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận** (chủ dự án duyệt 2026-12-28)

## Bối cảnh

Job 0068 đã huỷ, còn thiếu bước Caption. Người dùng đổi engine sang Claude rồi bấm nút duy nhất của trang: "Làm … bằng model local". Nút này chạy `stage.sh` (tác vụ `stage_run`), luôn dùng model local, nên Claude không được gọi. Runner thì không nhận job đã huỷ (`cancelled` là trạng thái cuối, giữ từ nguồn).

## Quyết định

1. Hành động mới `reopen` của `POST /api/jobs/{id}/action` → `Runner.handle()`: job `cancelled` → `queued`, runner làm tiếp từ bước chưa xong. Path, method và hình JSON không đổi.
2. `cancelled` vẫn là trạng thái cuối với mọi đường ghi khác (`Store.update`); chỉ `Store.reopen` thoát được, nên một bước đang chạy dở lúc huỷ vẫn không tự hồi sinh job.
3. Từ chối mở lại khi: có tác vụ UI trên job; bước bị huỷ chưa dừng hẳn; tập series tạo dở (`series_setup_failed`).
4. Chỉ người bấm trên app. Agent (MCP) không được; LINE không có lệnh này và `resume` trên job đã huỷ vẫn bị từ chối như nguồn.
5. Trang job: bước sáng tạo tiếp theo đặt Claude → nút giao cho runner ("Làm … bằng Claude" / "Mở lại job · chạy bằng Claude"). Các công cụ chạy `stage_run` ghi rõ là luôn dùng model local khi job đặt Claude.

## Hệ quả

- (+) Engine đã chọn trên trang job là engine thật sự chạy khi bấm nút chính.
- (−) Runner làm tiếp mọi bước sau, không chỉ một bước (vẫn dừng ở cổng duyệt; job bật tự duyệt thì chạy tới hết).
- (−) Tin nhắn huỷ trên LINE vẫn ghi "không chạy tiếp được": đúng với LINE, app thì mở lại được.

## Phương án đã cân nhắc

- **Cho `stage.sh` gọi Claude:** thêm đường gọi Claude thứ hai ngoài runner, phải làm lại xử lý quota / đăng nhập / dừng.
- **Cho `resume` nhận job đã huỷ:** đổi hành vi LINE và mở luôn cho agent.
