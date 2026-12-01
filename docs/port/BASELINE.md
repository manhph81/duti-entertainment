# Baseline nguồn của đợt port

| | |
|---|---|
| Repo nguồn | `ai-workspace` (GitHub `origin/main`), thư mục `projects/AI-film-studio/` |
| Commit baseline | `aa7dd8881a7fdbffeb868302909e423cd75bb715` (`aa7dd88`, 2026-12-01 10:52 +0700, đã gồm phần karaoke K1–K6) |
| Tag | không gắn — commit trên là mốc (`port-baseline` = commit này) |
| Test tại baseline | `uv run pytest -q` → **607 passed** · `python -m studio.schemas --check-all` ok (WSL2, 2026-12-01) |
| Kiểm kê | [BASELINE-INVENTORY.md](BASELINE-INVENTORY.md), 367 hạng mục (`make inventory`) |

## Bảng delta (thay đổi ở nguồn sau baseline — phải port kèm)

Xem nhanh: `git -C <ai-workspace> log --oneline aa7dd88..origin/main -- projects/AI-film-studio`

| Commit nguồn | Nội dung | Port ở PR / service | Trạng thái |
|---|---|---|---|
| — | (chưa có) | | |
