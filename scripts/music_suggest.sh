#!/usr/bin/env bash
# Gợi ý đoạn nhạc nền nên cắt (từ giây nào, dài bao nhiêu) cho 1 job — macOS + WSL2.
#
#   ./scripts/music_suggest.sh 0002                          # mọi bài trong thư viện nhạc chung library/music/
#   ./scripts/music_suggest.sh 0002 --src ~/Downloads/lofi.mp3
#
# In ra gợi ý + lệnh music_cut.sh để chạy luôn.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
[ $# -ge 1 ] || { sed -n '2,7p' "$0" | sed 's/^# \{0,1\}//'; exit 1; }
cd "$ROOT"
unset VIRTUAL_ENV            # tránh cảnh báo uv khi shell đang bật venv khác
exec uv run python -m services.catalog.music_suggest "$@"
