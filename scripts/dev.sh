#!/usr/bin/env bash
# Chạy studio nhận việc qua LINE: gateway (FastAPI + runner) trên 2 cổng local — macOS + WSL2.
#
#   ./scripts/dev.sh              # UI :8080 + cổng public :8081 (public bằng VS Code → Ports)
#   ./scripts/dev.sh --no-tunnel  # chỉ cổng UI (không mở cổng public, không nhận được tin từ LINE)
#
# Cần: .env có LINE_CHANNEL_SECRET, LINE_CHANNEL_ACCESS_TOKEN, LINE_OWNER_USER_ID (README §6.2).
# Địa chỉ public: VS Code → Ports → Forward 8081 → Public → dán vào UI → Trạng thái. Ctrl+C để dừng. Log: projects/gateway.log
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TUNNEL=1
for a in "$@"; do case "$a" in --no-tunnel) TUNNEL=0 ;; -h|--help) sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;; esac; done

source "$ROOT/scripts/lib/env.sh"
studio_env_check
cd "$ROOT"
unset VIRTUAL_ENV

step "Kiểm tra cấu hình LINE + Claude"
envv() { grep -E "^$1=" .env 2>/dev/null | tail -n1 | cut -d= -f2- | tr -d '"'"'"'\r'; }
MISSING=""
for k in LINE_CHANNEL_SECRET LINE_CHANNEL_ACCESS_TOKEN; do [ -n "$(envv $k)" ] || MISSING="$MISSING $k"; done
[ -n "$(envv LINE_OWNER_USER_ID)$(envv LINE_USER_ID)" ] || MISSING="$MISSING LINE_OWNER_USER_ID"
[ -z "$MISSING" ] && ok "LINE: đủ key (không in giá trị)" || warn "Thiếu trong .env:$MISSING — bot sẽ chạy chế độ thử (không gửi được LINE). Xem README §6.2"
# Bước sáng tạo (brief → research → proposal → script → cảnh → caption):
#   claude CLI đã đăng nhập → runner tự gọi `claude -p`
#   chưa đăng nhập / không có → chế độ CHAT: runner chờ agent trong cửa sổ chat làm, xong tự chạy tiếp
if command -v claude >/dev/null 2>&1 && claude auth status 2>/dev/null | grep -q '"loggedIn": *true'; then
  ok "claude: đã đăng nhập → runner tự làm bước sáng tạo (claude -p)"
  export STUDIO_CREATIVE_MODE="${STUDIO_CREATIVE_MODE:-claude}"
else
  # Chưa đăng nhập Claude → gọi model qua local-ai-agent (Ollama hoặc model API) nếu có; không có thì chế độ CHAT.
  # Đường dẫn chat.sh hỏi Python (services.creative.local_agent.chat_script): local-ai-agent ≥ 0.1.1 để ở scripts/chat.sh — trước đây
  # script chỉ tìm <dir>/chat.sh nên máy có local-ai-agent vẫn rơi về CHAT (series không lập được kế hoạch).
  LOCAL_DIR="$(uv run python -c 'from services.creative.local_agent import agent_dir; print(agent_dir())' 2>/dev/null || true)"
  LOCAL_SH="$(uv run python -c 'from services.creative.local_agent import chat_script; print(chat_script())' 2>/dev/null || true)"
  if [ -n "$LOCAL_SH" ] && [ -f "$LOCAL_SH" ]; then
    ok "Claude CLI chưa đăng nhập → CHẾ ĐỘ LOCAL: bước sáng tạo gọi local-ai-agent ($LOCAL_SH — model Ollama hoặc model API)"
    export STUDIO_CREATIVE_MODE="${STUDIO_CREATIVE_MODE:-local}"
    if ! curl -fs -o /dev/null --max-time 2 http://localhost:11434 2>/dev/null; then
      warn "Ollama chưa chạy (localhost:11434) → chỉ dùng được model API (api:…) của local-ai-agent; model Ollama sẽ lỗi cho tới khi bật."
      warn "   Bật: (cd \"$LOCAL_DIR\" && bash run.sh), rồi nhắn LINE \"resume #<id>\" cho job đang lỗi."
    fi
  else
    warn "Claude CLI chưa đăng nhập, không thấy local-ai-agent (${LOCAL_DIR:-~/local-ai-agent}) → CHẾ ĐỘ CHAT: bước sáng tạo do agent trong cửa sổ chat làm"
    warn "   (bot sẽ nhắn LINE khi cần; bạn nói với agent \"làm tiếp job <id>\"). Muốn tự động: claude auth login"
    export STUDIO_CREATIVE_MODE="${STUDIO_CREATIVE_MODE:-chat}"
  fi
fi
PORT="$(uv run python -c 'from services.edge import public_url as p; print(p.ui_port())')"
PUBLIC_PORT="$(uv run python -c 'from services.edge import public_url as p; print(p.port())')"
[ "$TUNNEL" = 1 ] || PUBLIC_PORT=0

LOG="$ROOT/projects/gateway.log"
step "Khởi động gateway :$PORT$([ "$PUBLIC_PORT" != 0 ] && printf ' + cổng public :%s' "$PUBLIC_PORT") (log: projects/gateway.log)"
# Nhóm tiến trình riêng: Ctrl+C của terminal không đánh thẳng vào gateway (2 tín hiệu liền nhau làm
# uvicorn "force exit" → bỏ qua lifespan shutdown → không kịp nhắn LINE). dev_stop gửi đúng 1 TERM.
perl -e 'setpgrp(0,0); exec @ARGV' uv run python -m services.bff.serve --port "$PORT" --public-port "$PUBLIC_PORT" >>"$LOG" 2>&1 &
GW=$!

# Ctrl+C: cho gateway tắt êm trước (để kịp nhắn LINE "🔌 Studio tạm tắt"), rồi mới dừng mọi thứ còn lại.
dev_stop() {
  trap - INT TERM HUP
  printf '\n  \033[33m⏹ Đang tắt gateway (nhắn LINE job đang dở)…\033[0m\n'
  kill -TERM "$GW" 2>/dev/null || true
  for _ in $(seq 1 20); do kill -0 "$GW" 2>/dev/null || break; perl -e 'select(undef,undef,undef,0.5)'; done
  studio_stop_all
}
trap dev_stop INT TERM HUP
for _ in $(seq 1 30); do curl -fs "http://127.0.0.1:$PORT/healthz" >/dev/null 2>&1 && break; perl -e 'select(undef,undef,undef,0.5)'; done
curl -fs "http://127.0.0.1:$PORT/healthz" >/dev/null 2>&1 && ok "gateway chạy: $(curl -fs http://127.0.0.1:$PORT/healthz)" || die "gateway không lên — xem $LOG"

LAN_HINT="$(uv run python -m services.bff.serve --hint 2>/dev/null || true)"
LAN_URLS="$(printf '%s\n' "$LAN_HINT" | grep '^🌐' | sed 's/^/   /' || true)"
[ -z "$LAN_URLS" ] || LAN_URLS="$LAN_URLS
"
if [ -n "$LAN_HINT" ]; then
  step "Mở UI từ máy khác trong mạng LAN (STUDIO_LISTEN)"
  printf '%s\n' "$LAN_HINT"
fi

if [ "$PUBLIC_PORT" != 0 ]; then
  step "Địa chỉ public (VS Code → Ports)"
  PUB="$(uv run python -c 'from services.edge import public_url as p; print(p.get())' 2>/dev/null || true)"
  if [ -n "$PUB" ]; then
    ok "đang dùng $PUB (webhook LINE: $PUB/line/webhook) — địa chỉ đổi thì dán lại ở UI → Trạng thái"
  else
    warn "chưa có địa chỉ public → LINE chỉ gửi được, không nhận. Làm mỗi khi VS Code đổi địa chỉ:"
  fi
  cat <<HOWTO
   0. WSL2: dùng cửa sổ VS Code thường trên Windows (File → New Window, KHÔNG kết nối WSL) — cửa sổ "WSL: Ubuntu" không có Port Visibility
   1. VS Code → tab Ports → Forward a Port → gõ 127.0.0.1:$PUBLIC_PORT (không chỉ $PUBLIC_PORT: "localhost" có thể đi IPv6 → 504)
   2. Chuột phải dòng $PUBLIC_PORT → Port Visibility → Public
   3. Copy Forwarded Address → UI http://127.0.0.1:$PORT/ui/#/system → "Địa chỉ public" → Lưu
      (tự đặt Webhook URL trên LINE). Chỉ public cổng $PUBLIC_PORT, KHÔNG public cổng UI $PORT.
HOWTO
fi

cat <<EOF

✅ Studio đang nhận việc.
🖥️  Web UI trên máy này: http://127.0.0.1:$PORT/ui/
${LAN_URLS}   Hoặc nhắn OA trên LINE:
   video Đêm nay khi bạn ngủ, não bạn làm gì? | Gen Z | 60
   status · help
Giữ cửa sổ này mở (Ctrl+C để dừng). Máy sleep/tắt → bật lại script này, job tự chạy tiếp.
Tiến độ hiện ngay bên dưới (đầy đủ: projects/gateway.log · từng job: projects/<job>/assets/runner.log).
────────────────────────────────────────────────────────────────────────
EOF
# Hiện log tiến độ của runner trong cửa sổ này (ẩn dòng truy cập HTTP lặt vặt, kể cả web UI hỏi trạng thái mỗi 5 giây).
tail -n 20 -F "$LOG" 2>/dev/null | grep --line-buffered -vE '"GET /(healthz|media|api|ui)|Started server process|Waiting for application|Application startup|Uvicorn running' &
wait "$GW"
