#!/usr/bin/env bash
# App Duti bản web (Expo, apps/app) lên Vercel; studio (gateway, runner, GPU) vẫn chạy trên máy này — macOS + WSL2.
# Thay ./scripts/ui_deploy.sh (ui/ cũ) từ PLAN U5 (ADR-0010 §4). Vercel phục vụ bản dựng apps/app/dist ở /ui/ (mỗi
# trang 1 rewrite, game Duti Paint ở /ui/duti_pain.html) và chuyển /api/*, /remote/* sang gateway qua tunnel cổng 8080.
#
#   make app-web && ./scripts/app_deploy.sh                           # chỉ dựng dist/studio-app/ (tools/app_vercel.py)
#   ./scripts/app_deploy.sh --backend https://xxxx-8080.asse.devtunnels.ms --preview   # dựng + deploy bản xem thử
#   ./scripts/app_deploy.sh --backend https://xxxx-8080.asse.devtunnels.ms --prod      # dựng + deploy bản chính thức
#
# Cần trước: make app-web (bản dựng mới nhất), STUDIO_REMOTE_PASSWORD (≥ 12 ký tự) trong .env, STUDIO_REMOTE_TEST tắt,
# cổng 8080 Public ở VS Code → Ports, npx vercel login. Sau lần deploy đầu: thêm STUDIO_UI_ORIGINS=https://<tên-miền>
# vào .env rồi chạy lại ./run.sh. Địa chỉ tunnel đổi → chạy lại với --backend mới.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="$ROOT/dist/studio-app"
MODE=""
BACKEND=""
while [ $# -gt 0 ]; do
  case "$1" in
    --preview) MODE=preview ;;
    --prod) MODE=prod ;;
    --backend) shift; BACKEND="${1:-}" ;;
    --backend=*) BACKEND="${1#--backend=}" ;;
    -h|--help) sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Không hiểu tham số: $1" >&2; exit 2 ;;
  esac
  shift
done
envv() { grep -E "^$1=" "$ROOT/.env" 2>/dev/null | tail -n1 | cut -d= -f2- | tr -d '"'"'"'\r' || true; }
source "$ROOT/scripts/lib/paths.sh"

# dựng lại từ đầu (giữ liên kết project Vercel .vercel/)
studio_py tools/app_vercel.py --out "$OUT"

[ -n "$MODE" ] || { echo "   Deploy: ./scripts/app_deploy.sh --backend https://<địa chỉ tunnel 8080> --preview"; exit 0; }

# ---- trước khi đưa app ra internet: cổng 8080 sẽ Public, chỉ còn mật khẩu của studio chặn người lạ
case "$BACKEND" in
  https://*) ;;
  *) echo "✘ Thiếu --backend https://<địa chỉ tunnel cổng 8080> (VS Code → Ports, cột Forwarded Address)" >&2; exit 2 ;;
esac
case "$BACKEND" in *-8081.*) echo "✘ --backend là cổng 8081 (chỉ có webhook LINE) — cần địa chỉ của cổng 8080" >&2; exit 2 ;; esac
PW="$(envv STUDIO_REMOTE_PASSWORD)"
[ "${#PW}" -ge 12 ] || { echo "✘ Cần STUDIO_REMOTE_PASSWORD ≥ 12 ký tự trong .env (services/bff/remote.py) rồi chạy lại ./run.sh" >&2; exit 1; }
case "$(envv STUDIO_REMOTE_TEST | tr '[:upper:]' '[:lower:]')" in
  1|true|yes|on) echo "✘ STUDIO_REMOTE_TEST đang bật (không cần đăng nhập) — tắt trong .env + chạy lại ./run.sh trước khi đưa app ra internet" >&2; exit 1 ;;
esac
command -v npx >/dev/null 2>&1 || { echo "Cần Node.js (npx) để chạy Vercel CLI" >&2; exit 1; }
npx --yes vercel whoami >/dev/null 2>&1 || {
  echo "✘ Chưa đăng nhập Vercel — chạy: npx vercel login   (rồi chạy lại lệnh này)" >&2; exit 1; }
BACKEND="${BACKEND%/}"
cd "$OUT"
ARGS=(deploy --yes --env "STUDIO_BACKEND_URL=$BACKEND")
[ "$MODE" = prod ] && ARGS+=(--prod)
npx --yes vercel "${ARGS[@]}"
ORIG="$(envv STUDIO_UI_ORIGINS)"
echo
echo "👉 Mở link Vercel ở trên → /ui/ → đăng nhập bằng STUDIO_REMOTE_PASSWORD."
echo "   Lần đầu: thêm vào .env  STUDIO_UI_ORIGINS=https://<tên-miền-vercel>  (đang có: ${ORIG:-trống}) rồi chạy lại ./run.sh."
