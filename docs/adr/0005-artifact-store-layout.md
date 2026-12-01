# ADR-0005: Giữ layout `projects/<job>/` sau `ArtifactStore`

> Ngày: 2026-12-01 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận — theo đề xuất khi duyệt PLAN**

## Bối cảnh
Artifact JSON + checkpoint + asset + `final.mp4` nằm trong `projects/<job>/`; schema ở `schemas/`.

## Quyết định
Giữ nguyên layout và 16 schema; truy cập qua interface `ArtifactStore` (FS ở `local`, S3/MinIO ở `cloud`).

## Hệ quả
Job tạo ở nguồn mở được ở đích (parity P-3).

## Phương án đã cân nhắc
Đổi layout theo service
