#!/usr/bin/env bash
# Temporal dev server của profile local (ADR-0001, PLAN G4.1) — binary native, không Docker.
#
#   ./scripts/temporal.sh install         # tải Temporal CLI (đã ghim version + sha256) vào .temporal/bin/
#   ./scripts/temporal.sh start | stop    # temporal server start-dev trên 127.0.0.1 (:7233, UI :8233)
#   ./scripts/temporal.sh status          # đang chạy? pid, RAM
#   ./scripts/temporal.sh measure [giây]  # RAM / CPU của server (JSON)
#   ./scripts/temporal.sh spike --fresh   # đo nghiệm thu G4.1 (server mới) → .temporal/spike-<nền tảng>.json + ĐẠT / CHƯA ĐẠT
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
unset VIRTUAL_ENV

case "${1:-status}" in
  -h|--help) sed -n '2,8p' "$0" | sed 's/^# \{0,1\}//' ;;
  install|start|stop|status|measure) uv run python -m services.orchestrator.temporal_dev "$@" ;;
  spike) shift; uv run python tools/spike/temporal_spike.py "$@" ;;
  *) echo "Không hiểu: $1 — xem ./scripts/temporal.sh --help" >&2; exit 1 ;;
esac
