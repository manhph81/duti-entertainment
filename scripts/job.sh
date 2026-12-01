#!/usr/bin/env bash
# Lệnh tắt cho services.orchestrator.job.
#
#   ./scripts/job.sh                  # = status: bảng tiến độ mọi job
#   ./scripts/job.sh 0002             # = status 0002 + next 0002
#   ./scripts/job.sh next 0002        # stage tiếp theo + skill + lệnh
#   ./scripts/job.sh qa 0002          # chấm script (qa_script)
#   ./scripts/job.sh new "chủ đề" ... # = ./scripts/new_job.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
unset VIRTUAL_ENV
run() { uv run python -m services.orchestrator.job "$@"; }

case "${1:-status}" in
  -h|--help) sed -n '2,8p' "$0" | sed 's/^# \{0,1\}//' ;;
  status) shift || true; run status "$@" ;;
  next|fill) run "$@" ;;
  qa) shift; uv run python -m services.qa.qa_script "$@" ;;
  new) shift; exec "$ROOT/scripts/new_job.sh" "$@" ;;
  [0-9][0-9][0-9][0-9]) run status "$1"; echo; run next "$1" ;;
  *) echo "Không hiểu: $1 — xem ./scripts/job.sh --help" >&2; exit 1 ;;
esac
