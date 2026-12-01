# ADR-0003: Giữ Python 3.11 + FastAPI, UI JS thuần không build

> Ngày: 2026-12-01 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận — theo đề xuất khi duyệt PLAN** · phần *UI JS thuần không build* **thay bởi [ADR-0010](0010-expo-app-web-mobile.md)** (2026-12-01); phần Python + FastAPI vẫn hiệu lực

## Bối cảnh
≈24k dòng Python và 9.7k dòng JS đã chạy, có 607 test. Đổi stack làm parity khó chứng minh.

## Quyết định
Giữ Python ≥ 3.11, `uv`, FastAPI, Pydantic khi cần; UI giữ JS thuần + ES modules, thư viện chép vào `ui/vendor/` (không CDN).

## Hệ quả
Tái dùng tối đa; UI chạy không sửa trên API mới (parity P-2).

## Phương án đã cân nhắc
Go/TypeScript cho service, React cho UI
