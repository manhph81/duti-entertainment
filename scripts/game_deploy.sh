#!/usr/bin/env bash
# Đưa game Duti Paint (apps/game/duti_pain.html + giọng đọc AI) lên Vercel dưới dạng trang tĩnh — macOS + WSL2.
#
#   ./scripts/game_deploy.sh                # chỉ dựng thư mục dist/duti-paint/ (xem thử trước khi đăng)
#   ./scripts/game_deploy.sh --preview      # dựng + deploy bản xem thử (link tạm của Vercel)
#   ./scripts/game_deploy.sh --prod         # dựng + deploy bản chính thức
#
# Lần đầu: npx vercel login (đăng nhập tài khoản Vercel của bạn). Lần deploy đầu Vercel tạo project "duti-paint";
# thư mục dist/duti-paint/.vercel/ (liên kết project) được giữ lại giữa các lần dựng.
# Chỉ game lên Vercel: studio (gateway, runner, GPU) vẫn chạy trên máy. Giọng đọc: ./scripts/game_voice.sh trước.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="$ROOT/dist/duti-paint"
VOICE="$ROOT/apps/game/games/duti_pain/voice"
MODE=""
for a in "$@"; do
  case "$a" in
    --preview) MODE=preview ;;
    --prod) MODE=prod ;;
    -h|--help) sed -n '2,11p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Không hiểu tham số: $a (dùng --preview | --prod)" >&2; exit 2 ;;
  esac
done

[ -f "$ROOT/apps/game/duti_pain.html" ] || { echo "Không thấy apps/game/duti_pain.html" >&2; exit 1; }
if [ ! -f "$VOICE/manifest.js" ]; then
  echo "⚠ Chưa có giọng đọc AI ($VOICE/manifest.js) — game sẽ dùng giọng trình duyệt. Tạo: ./scripts/game_voice.sh" >&2
fi

# dựng lại từ đầu, giữ liên kết project Vercel (.vercel/)
mkdir -p "$OUT"
find "$OUT" -mindepth 1 -maxdepth 1 ! -name .vercel -exec rm -rf {} +
cp "$ROOT/apps/game/duti_pain.html" "$OUT/index.html"
cp "$ROOT/deploy/vercel-game/vercel.json" "$OUT/vercel.json"
if [ -f "$VOICE/manifest.js" ]; then
  mkdir -p "$OUT/games/duti_pain/voice"
  cp "$VOICE/manifest.js" "$OUT/games/duti_pain/voice/"
  find "$VOICE" -maxdepth 1 -name '*.mp3' -exec cp {} "$OUT/games/duti_pain/voice/" \;
fi
N=$(find "$OUT" -name '*.mp3' | wc -l | tr -d ' ')
SIZE=$(du -sh "$OUT" | cut -f1)
echo "✅ Đã dựng $OUT — index.html + $N file giọng ($SIZE)"

if [ -z "$MODE" ]; then
  echo "   Xem thử trên máy: (cd dist/duti-paint && python3 -m http.server 5173) → http://127.0.0.1:5173"
  echo "   Deploy: ./scripts/game_deploy.sh --preview  (hoặc --prod)"
  exit 0
fi
command -v npx >/dev/null 2>&1 || { echo "Cần Node.js (npx) để chạy Vercel CLI" >&2; exit 1; }
cd "$OUT"
if [ "$MODE" = prod ]; then
  npx --yes vercel deploy --prod --yes
else
  npx --yes vercel deploy --yes
fi
