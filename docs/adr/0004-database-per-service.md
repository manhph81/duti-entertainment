# ADR-0004: Mỗi service một kho dữ liệu

> Ngày: 2026-12-01 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận — theo đề xuất khi duyệt PLAN**

## Bối cảnh
Microservice yêu cầu dữ liệu riêng; nguồn dùng 1 SQLite (`projects/gateway.db`) + file JSON.

## Quyết định
Mỗi service sở hữu kho riêng qua lớp repository: SQLite ở `local`, Postgres ở `cloud`. Không service nào đọc bảng của service khác; muốn dữ liệu thì gọi API / nhận event.

## Hệ quả
Cần tool di trú `gateway.db` → các kho mới (G7.1).

## Phương án đã cân nhắc
Postgres mọi profile
