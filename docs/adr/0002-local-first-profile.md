# ADR-0002: Profile mặc định là `local` (1 máy)

> Ngày: 2026-12-01 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Thay bởi [ADR-0011](0011-deploy-profiles-capabilities.md)** (2026-12-01 — toàn app phải deploy được lên hosting)

## Bối cảnh
Nguồn chạy hoàn toàn trên 1 máy (macOS / WSL2), GPU + MLX native, LINE qua tunnel. Port 1:1 phải giữ điều này.

## Quyết định
Mọi service chạy được trên 1 máy bằng `./run.sh`. Profile `compose` (service CPU trong Docker) và `cloud` (k8s, Postgres, S3) làm sau cutover, không phải điều kiện nghiệm thu.

## Hệ quả
Microservice là ranh giới logic + tiến trình, chưa phải ranh giới máy. Worker GPU luôn native.

## Phương án đã cân nhắc
Cloud ngay từ đầu
