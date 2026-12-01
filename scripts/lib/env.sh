# shellcheck shell=bash
# Shared environment checks for studio scripts (macOS + WSL2). Bash 3.2 compatible.
# Usage: ROOT=<project root>; source "$ROOT/scripts/lib/env.sh"; studio_env_check
# Sets: PLATFORM (macos|wsl|linux), VIENEU_PKG (vieneu | vieneu[cuda], pinned to VIENEU_VERSION), HAS_CUDA (0|1), KOKORO_PKG + KOKORO_SPACY (ADR-0049)

step() { printf '\n\033[1;34m▶ %s\033[0m\n' "$1"; }
ok()   { printf '  \033[32m✔\033[0m %s\n' "$1"; }
warn() { printf '  \033[33m⚠\033[0m %s\n' "$1"; }
die()  { printf '  \033[31m✘ %s\033[0m\n' "$1"; studio_result_fail "$1"; exit 1; }

# Shell scripts report their OWN failures in the tools' result file (libs/platform/result.py, env STUDIO_RESULT set by the
# runner / UI tasks): studio_result_fail "<message>" [kind]. kind default: missing_input for "thiếu / chưa có / không
# thấy", else tool_error. Does nothing when STUDIO_RESULT is unset (a person running the script by hand).
studio_result_fail() {
  [ -n "${STUDIO_RESULT:-}" ] || return 0
  local msg="$1" kind="${2:-}" tool job
  tool="$(basename "$0" .sh)"
  if [ -z "$kind" ]; then
    case "$msg" in *[Tt]hiếu*|*[Cc]hưa\ có*|*[Kk]hông\ thấy*) kind=missing_input ;; *) kind=tool_error ;; esac
  fi
  msg="${msg//\\/\\\\}"; msg="${msg//\"/\\\"}"; msg="$(printf '%s' "$msg" | tr '\n\t\r' '   ')"
  if [ -n "${JOB:-}" ]; then job="\"$JOB\""; else job=null; fi
  mkdir -p "$(dirname "$STUDIO_RESULT")" 2>/dev/null || true
  printf '{"tool": "%s", "job": %s, "ok": false, "rc": 1, "kind": "%s", "message": "%s", "wrote": [], "data": {}, "warnings": []}\n' \
    "$tool" "$job" "$kind" "$msg" >> "$STUDIO_RESULT" 2>/dev/null || true
}

studio_env_check() {
  # ---------- 1. Nền tảng ----------
  step "Nhận diện nền tảng"
  OS="$(uname -s)"
  case "$OS" in
    Darwin) PLATFORM="macos" ;;
    Linux)
      if grep -qi microsoft /proc/version 2>/dev/null; then PLATFORM="wsl"; else PLATFORM="linux"; fi ;;
    *) die "Không hỗ trợ $OS. Trên Windows hãy chạy script này trong Ubuntu (WSL2)." ;;
  esac
  ok "platform = $PLATFORM ($(uname -m))"
  
  if [ "$PLATFORM" = "wsl" ]; then
    case "$ROOT" in
      /mnt/*) warn "Repo đang ở $ROOT (ổ Windows) → I/O rất chậm. Nên clone lại vào ~/ trong Ubuntu." ;;
    esac
  fi
  
  # ---------- 2. ffmpeg ----------
  step "Kiểm tra ffmpeg"
  if command -v ffmpeg >/dev/null 2>&1 && command -v ffprobe >/dev/null 2>&1; then
    ok "$(ffmpeg -hide_banner -version | head -n1)"
  else
    warn "Chưa có ffmpeg → đang cài"
    if [ "$PLATFORM" = "macos" ]; then
      command -v brew >/dev/null 2>&1 || die "Chưa có Homebrew. Cài theo https://brew.sh rồi chạy lại script."
      brew install ffmpeg
    else
      command -v apt-get >/dev/null 2>&1 || die "Không tìm thấy apt-get. Hãy tự cài ffmpeg rồi chạy lại."
      echo "  (cần mật khẩu sudo của Ubuntu)"
      sudo apt-get update -y && sudo apt-get install -y ffmpeg
    fi
    command -v ffmpeg >/dev/null 2>&1 || die "Cài ffmpeg thất bại"
    ok "Đã cài: $(ffmpeg -hide_banner -version | head -n1)"
  fi
  
  # ---------- 3. uv ----------
  step "Kiểm tra uv (quản lý Python)"
  export PATH="$HOME/.local/bin:$PATH"
  if command -v uv >/dev/null 2>&1; then
    ok "$(uv --version)"
  else
    warn "Chưa có uv → đang cài"
    if [ "$PLATFORM" = "macos" ] && command -v brew >/dev/null 2>&1; then
      brew install uv
    else
      command -v curl >/dev/null 2>&1 || { sudo apt-get update -y && sudo apt-get install -y curl; }
      curl -LsSf https://astral.sh/uv/install.sh | sh
    fi
    command -v uv >/dev/null 2>&1 || die "Cài uv thất bại"
    ok "Đã cài: $(uv --version)"
  fi
  
  # Shell đang activate một venv khác (vd. ~/ai-workspace/.venv) → uv cảnh báo
  # "VIRTUAL_ENV ... does not match". Bỏ nó trong phạm vi script; uv dùng .venv của dự án.
  if [ -n "${VIRTUAL_ENV:-}" ] && [ "${VIRTUAL_ENV}" != "$ROOT/.venv" ]; then
    ok "Bỏ qua venv đang activate ($VIRTUAL_ENV) — dùng $ROOT/.venv"
    unset VIRTUAL_ENV
  fi
  
  # HF_TOKEN (tùy chọn) để tải model từ Hugging Face nhanh hơn. Chỉ đọc đúng biến này từ .env.
  if [ -z "${HF_TOKEN:-}" ] && [ -f "$ROOT/.env" ]; then
    HF_TOKEN="$(grep -E '^HF_TOKEN=' "$ROOT/.env" | tail -n1 | cut -d= -f2- | tr -d '"'"'"'\r' || true)"
    if [ -n "$HF_TOKEN" ]; then export HF_TOKEN; else unset HF_TOKEN; fi
  fi
  if [ -n "${HF_TOKEN:-}" ]; then
    ok "Dùng HF_TOKEN từ .env (không in giá trị)"
  else
    ok "Không có HF_TOKEN → tải model ẩn danh (vẫn chạy được, chỉ có thể chậm hơn)"
  fi
  
  # ---------- 4. GPU ----------
  step "Kiểm tra GPU"
  VIENEU_VERSION="3.9.2"            # the only place that pins it: every script runs `uv run --with "$VIENEU_PKG"`
  VIENEU_PKG="vieneu==$VIENEU_VERSION"
  HAS_CUDA=0
  if command -v nvidia-smi >/dev/null 2>&1 && nvidia-smi -L >/dev/null 2>&1; then
    VIENEU_PKG="vieneu[cuda]==$VIENEU_VERSION"
    HAS_CUDA=1
    ok "Có GPU NVIDIA: $(nvidia-smi -L | head -n1) → VieNeu chạy CUDA"
  else
    ok "Không có GPU NVIDIA → chạy CPU"
  fi
  
  # English voice (ADR-0049, spike): Kokoro-82M + its English G2P. The spaCy model goes in as a wheel because misaki
  # would otherwise pip-install it at first use, which a `uv run --with` env (and the read-only image venv) cannot do.
  KOKORO_PKG="kokoro>=0.9.4"
  KOKORO_SPACY="en_core_web_sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl"

  if [ "${UV_NO_SYNC:-}" = 1 ]; then          # Docker image: dependencies synced at build, /opt/venv read-only (ADR-0040)
    ok "Dependency dự án có sẵn trong image"
  else
    step "Cài dependency dự án (uv sync)"
    (cd "$ROOT" && uv sync -q)
    ok "uv sync xong"
  fi
}

# Ctrl+C / kill phải dừng cả các tiến trình con (uv → python → thread tải model).
# Lần trước, Ctrl+C làm `uv` thoát nhưng python ACE-Step bị "mồ côi" (cha = PID 1)
# và vẫn tải model. Tiến trình mồ côi vẫn ở cùng process group, nên giết cả group.
_studio_kill_tree() {
  local c
  for c in $(pgrep -P "$1" 2>/dev/null); do _studio_kill_tree "$c"; done
  kill -TERM "$1" 2>/dev/null || true
}
studio_stop_all() {
  trap - INT TERM HUP
  printf '\n  \033[33m⏹ Đang dừng tất cả tiến trình con…\033[0m\n'
  local c pgid
  for c in $(pgrep -P $$ 2>/dev/null); do _studio_kill_tree "$c"; done
  pgid="$(ps -o pgid= -p $$ | tr -d ' ')"
  # Chỉ giết cả group khi script là trưởng group (chạy từ terminal) — không đụng shell cha.
  if [ "$pgid" = "$$" ]; then kill -TERM -- "-$pgid" 2>/dev/null || true; fi
  exit 130
}
trap studio_stop_all INT TERM HUP   # HUP: đóng tab terminal cũng dừng cả cây tiến trình (trước đây ảnh AI chạy ngầm tiếp)

# Mở file (ảnh/video) bằng trình xem của máy: studio_open_file <file>
# Runner LINE chạy nền đặt STUDIO_NO_PLAY=1 → không bật cửa sổ trên máy cho mỗi job.
studio_open_file() {
  local f="$1"
  if [ "${STUDIO_NO_PLAY:-0}" = 1 ]; then printf '  (STUDIO_NO_PLAY=1: không mở %s)\n' "$f"; return 0; fi
  if [ "${PLATFORM:-}" = "macos" ]; then open "$f" || true
  elif [ "${PLATFORM:-}" = "wsl" ]; then explorer.exe "$(wslpath -w "$f")" >/dev/null 2>&1 || true
  fi
}

# Phát thử file âm thanh: studio_play_audio <file> [giây]
studio_play_audio() {
  local f="$1" secs="${2:-20}"
  if [ "${STUDIO_NO_PLAY:-0}" = 1 ]; then printf '  (STUDIO_NO_PLAY=1: bỏ qua phát thử %s)\n' "$f"; return 0; fi
  if [ "$(uname -s)" = "Darwin" ] && command -v afplay >/dev/null 2>&1; then
    printf '  🔊 Đang phát thử %ss đầu (Ctrl+C để dừng)…\n' "$secs"
    afplay -t "$secs" "$f" || true
  elif grep -qi microsoft /proc/version 2>/dev/null; then
    printf '  🔊 Mở bằng trình phát của Windows: %s\n' "$(wslpath -w "$f")"
    explorer.exe "$(wslpath -w "$f")" >/dev/null 2>&1 || true
  elif command -v ffplay >/dev/null 2>&1; then
    ffplay -nodisp -autoexit -t "$secs" -loglevel error "$f" || true
  else
    printf '  Mở file để nghe: %s\n' "$f"
  fi
}
