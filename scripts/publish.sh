#!/usr/bin/env bash
# Đăng video lên YouTube / Facebook Page / TikTok (docs/PUBLISH-PLAN.md).
#
#   ./scripts/publish.sh accounts                     # mã app + kết nối của 3 nền tảng (không in giá trị)
#   ./scripts/publish.sh connect youtube              # đăng nhập 1 lần → token vào .env (facebook | tiktok: cần ./run.sh)
#   ./scripts/publish.sh 0001 --dry-run               # = post 0001 --dry-run: kiểm tra + nội dung sẽ gửi
#   ./scripts/publish.sh post 0001 --to youtube,facebook,tiktok --confirm-checklist   # đăng thật (hỏi lại)
#   ./scripts/publish.sh status 0001 --refresh        # các lần đăng của job + trạng thái mới nhất
#   ./scripts/publish.sh schedule 0001 p1a2b3c4d --at 2026-11-27T20:00   # đổi giờ (--cancel = huỷ hẹn)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
unset VIRTUAL_ENV
run() { uv run python -m services.publish.publish "$@"; }

case "${1:-}" in
  ""|-h|--help) sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//' ;;
  accounts|playlists|connect|disconnect|post|status|schedule|post-due|series-post) run "$@" ;;
  [0-9][0-9][0-9][0-9]) run post "$@" ;;
  *) echo "Không hiểu: $1 — xem ./scripts/publish.sh --help" >&2; exit 1 ;;
esac
