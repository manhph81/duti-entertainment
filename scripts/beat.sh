#!/usr/bin/env bash
# Tách beat (docs/BEAT-PLAN.md): bỏ lời (và vỗ tay, tạp âm) khỏi 1 bài nhạc — macOS + WSL2. Cũng là tab *Tách beat*.
#
#   ./scripts/beat.sh install                                # 1 lần: venv models/venvs/separator + model Demucs (~3 GB có CUDA)
#   ./scripts/beat.sh status                                 # đã cài chưa
#   ./scripts/beat.sh run <file | link youtube> [--crowd] [--denoise]   # thêm + lấy nhạc + tách → projects/_beat/<id>/beat.mp3
#   ./scripts/beat.sh new <file | link>  · fetch <id> [--split] · split <id> [--crowd] [--denoise] · list
#
# --crowd: bỏ cả tiếng vỗ tay / đám đông (bản live) · --denoise: giảm tạp âm (bản thu kém). Cả hai giữ lại bass.
# Link YouTube: chỉ video bạn có quyền dùng (của bạn, Creative Commons, nhạc có giấy phép).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
unset VIRTUAL_ENV
cd "$ROOT"
command -v uv >/dev/null 2>&1 || { echo "✘ Chưa có uv — chạy ./run.sh hoặc make setup trước" >&2; exit 1; }
command -v ffmpeg >/dev/null 2>&1 || { echo "✘ Chưa có ffmpeg — chạy ./scripts/wsl_check.sh (WSL) hoặc brew install ffmpeg (macOS)" >&2; exit 1; }
if [ $# -eq 0 ]; then
  sed -n '2,10p' "$0"
  exit 2
fi
exec uv run --quiet python -m services.beat.beat "$@"
