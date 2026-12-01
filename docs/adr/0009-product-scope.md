# ADR-0009: Port đủ 3 mảng: studio video, beat/karaoke, game Duti Paint

> Ngày: 2026-12-01 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận — chủ dự án xác nhận trực tiếp 2026-12-01** · **bổ sung bởi ADR-0032** (mảng thứ 4: hoạt hình rối 2D, 2026-12-06)

## Bối cảnh
Nguồn có 3 mảng: pipeline video (chính), tab Tách beat + karaoke, game Duti Paint.

## Quyết định
Port cả 3 trong phạm vi 1:1. Beat/karaoke = service `beat`; game = `apps/game` tĩnh.

## Hệ quả
Phạm vi lớn hơn, nhưng parity đo được trọn vẹn.

## Phương án đã cân nhắc
Chỉ studio video, 2 mảng còn lại làm sau
