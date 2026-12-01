# ADR-0008: Chép code không kèm lịch sử git

> Ngày: 2026-12-01 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận — theo đề xuất khi duyệt PLAN**

## Bối cảnh
Nguồn nằm trong repo `ai-workspace` (chung với dự án khác).

## Quyết định
Chép nội dung tại baseline commit `aa7dd88` ([docs/port/BASELINE.md](../port/BASELINE.md)); thay đổi sau đó ghi vào bảng delta. Lịch sử cũ tra ở repo nguồn.

## Hệ quả
Repo đích sạch; truy vết qua tag nguồn.

## Phương án đã cân nhắc
`git filter-repo` giữ lịch sử thư mục
