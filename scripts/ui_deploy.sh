#!/usr/bin/env bash
# Web UI của studio lên Vercel; studio (gateway, runner, GPU) vẫn chạy trên máy này — macOS + WSL2.
# Vercel phục vụ ui/ và chuyển /api/*, /remote/* sang gateway qua tunnel cổng 8080 (deploy/vercel-ui/api/proxy.js).
#
#   ./scripts/ui_deploy.sh                                            # chỉ dựng dist/studio-ui/
#   ./scripts/ui_deploy.sh --backend https://xxxx-8080.asse.devtunnels.ms --preview   # dựng + deploy bản xem thử
#   ./scripts/ui_deploy.sh --backend https://xxxx-8080.asse.devtunnels.ms --prod      # dựng + deploy bản chính thức
#
# Cần trước: STUDIO_REMOTE_PASSWORD (≥ 12 ký tự) trong .env, STUDIO_REMOTE_TEST tắt, cổng 8080 Public ở VS Code → Ports
# (proxy của Vercel không đăng nhập GitHub được), npx vercel login. Sau lần deploy đầu: thêm
# STUDIO_UI_ORIGINS=https://<tên-miền-vercel> vào .env rồi chạy lại ./run.sh (gateway mới nhận lệnh từ trang đó).
# Địa chỉ tunnel đổi → chạy lại với --backend mới.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="$ROOT/dist/studio-ui"
MODE=""
BACKEND=""
while [ $# -gt 0 ]; do
  case "$1" in
    --preview) MODE=preview ;;
    --prod) MODE=prod ;;
    --backend) shift; BACKEND="${1:-}" ;;
    --backend=*) BACKEND="${1#--backend=}" ;;
    -h|--help) sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Không hiểu tham số: $1" >&2; exit 2 ;;
  esac
  shift
done
envv() { grep -E "^$1=" "$ROOT/.env" 2>/dev/null | tail -n1 | cut -d= -f2- | tr -d '"'"'"'\r' || true; }

# dựng lại từ đầu, giữ liên kết project Vercel (.vercel/)
mkdir -p "$OUT"
find "$OUT" -mindepth 1 -maxdepth 1 ! -name .vercel -exec rm -rf {} +
cp -R "$ROOT/ui" "$OUT/ui"
cp -R "$ROOT/apps/game/." "$OUT/ui/"   # game Duti Paint (apps/game, ADR-0007): vẫn ở /ui/duti_pain.html
cp -R "$ROOT/deploy/vercel-ui/api" "$OUT/api"
cp "$ROOT/deploy/vercel-ui/vercel.json" "$OUT/vercel.json"
cp "$ROOT/deploy/vercel-ui/build.sh" "$OUT/build.sh"
echo "✅ Đã dựng $OUT ($(du -sh "$OUT" | cut -f1)) — ui/ + api/proxy.js + vercel.json + build.sh"

[ -n "$MODE" ] || { echo "   Deploy: ./scripts/ui_deploy.sh --backend https://<địa chỉ tunnel 8080> --preview"; exit 0; }

# ---- trước khi đưa UI ra internet: cổng 8080 sẽ Public, chỉ còn mật khẩu của studio chặn người lạ
case "$BACKEND" in
  https://*) ;;
  *) echo "✘ Thiếu --backend https://<địa chỉ tunnel cổng 8080> (VS Code → Ports, cột Forwarded Address)" >&2; exit 2 ;;
esac
case "$BACKEND" in *-8081.*) echo "✘ --backend là cổng 8081 (chỉ có webhook LINE) — cần địa chỉ của cổng 8080" >&2; exit 2 ;; esac
PW="$(envv STUDIO_REMOTE_PASSWORD)"
[ "${#PW}" -ge 12 ] || { echo "✘ Cần STUDIO_REMOTE_PASSWORD ≥ 12 ký tự trong .env (services/bff/remote.py) rồi chạy lại ./run.sh" >&2; exit 1; }
case "$(envv STUDIO_REMOTE_TEST | tr '[:upper:]' '[:lower:]')" in
  1|true|yes|on) echo "✘ STUDIO_REMOTE_TEST đang bật (không cần đăng nhập) — tắt trong .env + chạy lại ./run.sh trước khi đưa UI ra internet" >&2; exit 1 ;;
esac
command -v npx >/dev/null 2>&1 || { echo "Cần Node.js (npx) để chạy Vercel CLI" >&2; exit 1; }
BACKEND="${BACKEND%/}"
cd "$OUT"
ARGS=(deploy --yes -e "STUDIO_BACKEND_URL=$BACKEND")
[ "$MODE" = prod ] && ARGS+=(--prod)
npx --yes vercel "${ARGS[@]}"
ORIG="$(envv STUDIO_UI_ORIGINS)"
echo
echo "👉 Mở link Vercel ở trên → /ui → đăng nhập bằng STUDIO_REMOTE_PASSWORD."
echo "   Lần đầu: thêm vào .env  STUDIO_UI_ORIGINS=https://<tên-miền-vercel>  (đang có: ${ORIG:-trống}) rồi chạy lại ./run.sh."
