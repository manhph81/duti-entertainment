#!/usr/bin/env bash
# Chạy AI Film Studio 1 lệnh — macOS + WSL2 (bash 3.2 OK).
#
#   ./run.sh              # tự chuẩn bị môi trường rồi bật gateway: UI :8080 + cổng public :8081 (LINE qua VS Code → Ports)
#   ./run.sh --no-tunnel  # chỉ cổng UI (không mở cổng public, không nhận tin từ LINE) → http://127.0.0.1:8080/healthz
#   ./run.sh --check      # chỉ chuẩn bị môi trường + chạy test/validate schema, không bật gateway
#
# Tự làm (không hỏi mật khẩu): tạo .env từ .env.example, cài ffmpeg / uv / font (brew hoặc `sudo -n apt-get`),
# uv sync, Whisper cho phụ đề khớp từng từ (lần đầu ~600 MB; STUDIO_SKIP_WHISPER=1 để bỏ qua). Việc cần mật khẩu sudo → dừng, in đúng lệnh để bạn chạy rồi chạy lại ./run.sh.
# Địa chỉ public: VS Code → Ports → Forward 8081 → Public → dán ở UI → Trạng thái (đổi lúc nào cũng được, không cần chạy lại).
# Bật rồi giữ cửa sổ mở, Ctrl+C để dừng.
# Bước sáng tạo: Claude CLI đã đăng nhập → claude · chưa → local (local-ai-agent: Ollama hoặc model API) → chat.
# Log: projects/gateway.log. Chi tiết: docs/P3-LINE.md
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

TUNNEL=1
CHECK_ONLY=0
for a in "$@"; do
  case "$a" in
    --no-tunnel) TUNNEL=0 ;;
    --check) CHECK_ONLY=1 ;;
    -h|--help) sed -n "2,11p" "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Tham số lạ: $a (xem ./run.sh --help)" >&2; exit 2 ;;
  esac
done

# step / ok / warn / die dùng chung với các script khác. (env.sh cũng gài trap Ctrl+C — dev.sh sẽ thay lại.)
# shellcheck source=scripts/lib/env.sh
source "$ROOT/scripts/lib/env.sh"
export PATH="$HOME/.local/bin:$PATH"
unset VIRTUAL_ENV

# Dừng ngay: in lý do + khối lệnh để người dùng tự chạy, rồi chạy lại ./run.sh.
fail_with() {  # fail_with "<lý do>" "<lệnh 1>" ["<lệnh 2>" …]
  printf '\n  \033[31m✘ %s\033[0m\n\n  Chạy lệnh sau rồi chạy lại ./run.sh:\n\n' "$1"
  shift
  for c in "$@"; do printf '    %s\n' "$c"; done
  printf '\n'
  exit 1
}

# sudo KHÔNG hỏi mật khẩu: root, hoặc sudo -n chạy được (NOPASSWD / đã `sudo -v` gần đây).
can_sudo() { [ "$(id -u)" = 0 ] || sudo -n true 2>/dev/null; }
run_sudo() { if [ "$(id -u)" = 0 ]; then "$@"; else sudo -n "$@"; fi; }

envv() { grep -E "^$1=" "$ROOT/.env" 2>/dev/null | tail -n1 | cut -d= -f2- | tr -d '"'"'"'\r' || true; }

# ---------- 1. Nền tảng ----------
step "Nhận diện nền tảng"
case "$(uname -s)" in
  Darwin) PLATFORM=macos ;;
  Linux) if grep -qi microsoft /proc/version 2>/dev/null; then PLATFORM=wsl; else PLATFORM=linux; fi ;;
  *) die "Không hỗ trợ $(uname -s). Trên Windows hãy chạy trong Ubuntu (WSL2)." ;;
esac
ok "platform = $PLATFORM ($(uname -m))"
case "$ROOT" in
  /mnt/*) [ "$PLATFORM" = wsl ] && warn "Repo ở $ROOT (ổ Windows) → I/O rất chậm. Nên clone lại vào ~/ trong Ubuntu." ;;
esac

# ---------- 2. .env ----------
step "Kiểm tra .env"
if [ ! -f "$ROOT/.env" ]; then
  cp "$ROOT/.env.example" "$ROOT/.env"
  chmod 600 "$ROOT/.env" 2>/dev/null || true
  warn "Chưa có .env → đã tạo từ .env.example. Điền key LINE (README §6.2) rồi chạy lại để nhận việc qua LINE."
else
  ok ".env có sẵn (không in giá trị)"
fi

# ---------- 3. ffmpeg ----------
step "Kiểm tra ffmpeg"
if command -v ffmpeg >/dev/null 2>&1 && command -v ffprobe >/dev/null 2>&1; then
  ok "$(ffmpeg -hide_banner -version | head -n1)"
else
  warn "Chưa có ffmpeg → đang cài"
  if [ "$PLATFORM" = macos ]; then
    command -v brew >/dev/null 2>&1 || fail_with "Chưa có Homebrew" '/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"'
    brew install ffmpeg
  else
    command -v apt-get >/dev/null 2>&1 || die "Không thấy apt-get. Hãy tự cài ffmpeg rồi chạy lại ./run.sh."
    can_sudo || fail_with "Cài ffmpeg cần sudo (không hỏi mật khẩu trong script)" \
      "sudo apt-get update -y && sudo apt-get install -y ffmpeg" "# hoặc: sudo -v && ./run.sh"
    run_sudo apt-get update -y && run_sudo apt-get install -y ffmpeg
  fi
  command -v ffmpeg >/dev/null 2>&1 || die "Cài ffmpeg thất bại"
  ok "Đã cài: $(ffmpeg -hide_banner -version | head -n1)"
fi

# ---------- 4. uv + dependency ----------
step "Kiểm tra uv"
if command -v uv >/dev/null 2>&1; then
  ok "$(uv --version)"
else
  warn "Chưa có uv → đang cài"
  if [ "$PLATFORM" = macos ] && command -v brew >/dev/null 2>&1; then
    brew install uv
  else
    command -v curl >/dev/null 2>&1 || fail_with "Thiếu curl để cài uv" "sudo apt-get install -y curl"
    curl -LsSf https://astral.sh/uv/install.sh | sh
  fi
  command -v uv >/dev/null 2>&1 || die "Cài uv thất bại"
  ok "Đã cài: $(uv --version)"
fi

step "Cài dependency Python (uv sync)"
uv sync -q
ok "uv sync xong"

# ---------- 5. Font tiếng Việt (chỉ cần cho phụ đề khi render → thiếu thì cảnh báo, không dừng) ----------
step "Kiểm tra font phụ đề"
FONT="$(uv run python -c 'from services.media.overlays import font_path; print(font_path() or "")' 2>/dev/null || true)"
if [ -z "$FONT" ] && [ "$PLATFORM" != macos ] && command -v apt-get >/dev/null 2>&1; then
  if can_sudo && run_sudo apt-get install -y fonts-dejavu-core >/dev/null 2>&1; then
    FONT="$(uv run python -c 'from services.media.overlays import font_path; print(font_path() or "")' 2>/dev/null || true)"
  fi
fi
if [ -n "$FONT" ]; then
  ok "$FONT"
else
  warn "Chưa có font hỗ trợ tiếng Việt (chỉ ảnh hưởng bước render). Cài: sudo apt-get install -y fonts-dejavu-core — hoặc đặt STUDIO_FONT trong .env"
fi

# ---------- 5b. Whisper: phụ đề khớp từng từ (thiếu thì tự cài; lỗi → cảnh báo, phụ đề dùng ước lượng) ----------
step "Whisper (phụ đề khớp từng từ)"
if [ "${STUDIO_SKIP_WHISPER:-0}" = 1 ]; then
  warn "Bỏ qua (STUDIO_SKIP_WHISPER=1) — phụ đề dùng ước lượng theo âm tiết"
elif uv run python -m services.media.align --status >/dev/null 2>&1; then
  ok "Đã có (models/venvs/whisper + model trong models/hf-cache)"
else
  echo "  Chưa có → cài 1 lần: faster-whisper (~150 MB) + model (small ≈ 480 MB), vài phút tùy mạng…"
  if uv run python -m services.media.align --install; then
    ok "Whisper sẵn sàng"
  else
    warn "Cài Whisper chưa xong (mạng?) — studio vẫn chạy, phụ đề dùng ước lượng. Thử lại: uv run python -m services.media.align --install"
  fi
fi

# ---------- 5b2. Bản đồ cho phông "map" của hoạt hình (ADR-0053 K3; ~3 MB, 1 lần; lỗi → cảnh báo) ----------
step "Bản đồ hoạt hình (Natural Earth)"
if [ "${STUDIO_SKIP_MAPS:-0}" = 1 ]; then
  warn "Bỏ qua (STUDIO_SKIP_MAPS=1) — cảnh bản đồ chờ tới khi có"
elif uv run python -m services.media.maps status >/dev/null 2>&1; then
  ok "Đã có (library/animation/maps/)"
elif uv run python -m services.media.maps ensure >/dev/null 2>&1; then
  ok "Đã tải + dựng library/animation/maps/vn.json, world.json"
else
  warn "Tải bản đồ chưa xong (mạng?) — studio vẫn chạy, cảnh bản đồ chờ tới khi có. Thử lại: uv run python -m services.media.maps ensure"
fi

# ---------- 5c. Temporal CLI (ADR-0001: orchestrator; lần đầu ~37 MB; STUDIO_SKIP_TEMPORAL=1 để bỏ qua) ----------
step "Temporal CLI"
if [ "${STUDIO_SKIP_TEMPORAL:-0}" = 1 ]; then
  warn "Bỏ qua (STUDIO_SKIP_TEMPORAL=1)"
elif ./scripts/temporal.sh install >/dev/null 2>&1; then
  ok "Đã có (.temporal/bin/temporal)"
else
  warn "Tải Temporal CLI chưa xong (mạng?) — studio vẫn chạy (chưa dùng tới trước G4.2). Thử lại: ./scripts/temporal.sh install"
fi

# ---------- 6. Chỉ kiểm tra ----------
if [ "$CHECK_ONLY" = 1 ]; then
  step "make check (pytest + schema)"
  uv run pytest -q
  uv run python -m libs.contracts.schemas --check-all
  printf '\n\033[1;32m✔ Môi trường sẵn sàng.\033[0m Bật studio: ./run.sh\n'
  exit 0
fi

# ---------- 8. Gateway đã chạy sẵn? ----------
PORT="$(uv run python -c 'from services.edge import public_url as p; print(p.ui_port())')"
if curl -fs "http://127.0.0.1:$PORT/healthz" >/dev/null 2>&1; then
  step "Gateway đã chạy sẵn"
  ok "http://127.0.0.1:$PORT/healthz → $(curl -fs "http://127.0.0.1:$PORT/healthz")"
  warn "Muốn chạy lại: Ctrl+C ở cửa sổ đang chạy ./run.sh (hoặc ./scripts/dev.sh) rồi chạy lại."
  exit 0
fi

# ---------- 9. Bật gateway (UI + cổng public) ----------
mkdir -p "$ROOT/projects"
if [ "$TUNNEL" = 1 ]; then
  exec "$ROOT/scripts/dev.sh"
else
  exec "$ROOT/scripts/dev.sh" --no-tunnel
fi
