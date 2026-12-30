#!/usr/bin/env bash
# Quality Gate của repo: cùng các bước với `make check` + `make parity` của CI (.github/workflows/check.yml).
# Chạy HẾT các bước rồi tổng kết, để thấy đủ lỗi (baseline: docs/harness/harness.md §8).
#   bash .claude/scripts/quality-gate.sh           đủ bước, khoảng 3-4 phút
#   bash .claude/scripts/quality-gate.sh --quick   bỏ pytest, khoảng 1 phút
# Đạt: thoát 0. Có bước lỗi: thoát 1. Chạy được trên bash 3.2 (macOS) và Linux / WSL2.
set -uo pipefail
cd "$(dirname "$0")/../.." || exit 1

QUICK=0
case "${1:-}" in
  "") ;;
  --quick) QUICK=1 ;;
  *) echo "Dùng: quality-gate.sh [--quick]" >&2; exit 64 ;;
esac

FAILED=""
step() { # <tên> <lệnh…>
  local name="$1"; shift
  printf '\n==> %s\n' "$name"
  if "$@"; then echo "OK   $name"; else echo "LỖI  $name"; FAILED="$FAILED [$name]"; fi
}

step "schema" make schemas
step "quét bí mật" make secrets
step "ranh giới service" make lint
step "license" make licenses
step "parity" make parity
if [ -d apps/app/node_modules ]; then
  step "app: TypeScript" npm --prefix apps/app run typecheck
  step "app: ESLint" npm --prefix apps/app run lint
  step "app: Jest" npm --prefix apps/app run test
  step "app: npm audit" npm --prefix apps/app audit --omit=dev --audit-level=high
else
  echo "LỖI  apps/app chưa cài: người chạy make app-setup"; FAILED="$FAILED [app chưa cài]"
fi
if [ "$QUICK" = 1 ]; then echo; echo "BỎ QUA pytest (--quick)"; else step "pytest" uv run pytest -q; fi

if [ -n "$FAILED" ]; then printf '\nQuality Gate: KHÔNG ĐẠT:%s\n' "$FAILED"; exit 1; fi
if [ "$QUICK" = 1 ]; then printf '\nQuality Gate: PASS (chưa chạy pytest)\n'; else printf '\nQuality Gate: PASS\n'; fi
