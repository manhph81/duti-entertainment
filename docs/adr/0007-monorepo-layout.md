# ADR-0007: Monorepo

> Ngày: 2026-12-01 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận — theo đề xuất khi duyệt PLAN**

## Bối cảnh
Một người vận hành, nhiều service, chung hợp đồng.

## Quyết định
Monorepo: `services/<tên>/`, `libs/{contracts,platform,common}/`, `ui/`, `apps/game/`; `pipelines/ skills/ schemas/ config/ library/ context/ site/ scripts/` ở gốc như nguồn.

## Hệ quả
Một lệnh `make check` cho cả repo; ranh giới giữ bằng import-linter.

## Phương án đã cân nhắc
Polyrepo
