#!/usr/bin/env bash
# Test giọng đọc tiếng Việt (VieNeu-TTS vs ZeroTTS) — chạy được trên macOS và WSL2.
#
#   ./scripts/tts_test.sh                     # kiểm tra/cài môi trường + chạy cả 2 engine
#   ./scripts/tts_test.sh vieneu              # chỉ VieNeu
#   ./scripts/tts_test.sh zerotts --voice maichi
#   ./scripts/tts_test.sh --list-voices vieneu
#   ./scripts/tts_test.sh vieneu --voice "Trúc Ly" --text-file cau.txt   # đọc câu của bạn
#   ./scripts/tts_test.sh --check-only        # chỉ kiểm tra/cài môi trường, không chạy TTS
#
# Tự cài nếu thiếu: ffmpeg (brew / apt), uv. Kết quả: projects/_tts_ab/
# Viết tương thích bash 3.2 (bash mặc định của macOS).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT_DIR="${STUDIO_DATA_DIR:-$ROOT/projects}/_tts_ab"          # = libs.platform.platform.data_dir()
LOG="$OUT_DIR/run.log"

PROVIDERS=""
VOICE=""
TEXT_FILE=""
CHECK_ONLY=0
LIST_VOICES=0

usage() { sed -n '2,11p' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-0}"; }

while [ $# -gt 0 ]; do
  case "$1" in
    vieneu|zerotts) PROVIDERS="$PROVIDERS $1" ;;
    all) PROVIDERS="vieneu zerotts" ;;
    --voice) [ $# -ge 2 ] || usage 1; VOICE="$2"; shift ;;
    --text-file) [ $# -ge 2 ] || usage 1; TEXT_FILE="$2"; shift ;;
    --check-only) CHECK_ONLY=1 ;;
    --list-voices) LIST_VOICES=1 ;;
    -h|--help) usage 0 ;;
    *) echo "Tham số không hợp lệ: $1" >&2; usage 1 ;;
  esac
  shift
done
[ -n "$PROVIDERS" ] || PROVIDERS="vieneu zerotts"

mkdir -p "$OUT_DIR"
exec > >(tee -a "$LOG") 2>&1
echo "===== $(date '+%Y-%m-%d %H:%M:%S') tts_test.sh $* ====="

source "$ROOT/scripts/lib/env.sh"
studio_env_check
cd "$ROOT"

if [ "$CHECK_ONLY" = 1 ]; then
  step "Báo cáo môi trường (make doctor)"
  uv run python -m libs.platform.platform
  echo; ok "Môi trường sẵn sàng. Chạy lại không kèm --check-only để test giọng đọc."
  exit 0
fi

# ---------- 6. Chạy TTS ----------
run_engine() {
  local provider="$1" pkg
  if [ "$provider" = "vieneu" ]; then pkg="$VIENEU_PKG"; else pkg="zerotts"; fi
  local args=(--provider "$provider")
  [ "$LIST_VOICES" = 1 ] && args+=(--list-voices)
  [ -n "$VOICE" ] && args+=(--voice "$VOICE")
  [ -n "$TEXT_FILE" ] && args+=(--text-file "$TEXT_FILE")
  step "TTS: $provider  (lần đầu sẽ tải model — có thể mất 5–15 phút)"
  local start end
  start=$(date +%s)
  uv run --with "$pkg" --with soundfile python scripts/tts_ab.py "${args[@]}" || return 1
  end=$(date +%s)
  ok "$provider xong sau $((end - start))s (gồm cả thời gian tải model nếu là lần đầu)"
}

FAILED=""
for p in $PROVIDERS; do
  if ! run_engine "$p"; then
    warn "$p THẤT BẠI — xem log: $LOG"
    FAILED="$FAILED $p"
  fi
done

[ "$LIST_VOICES" = 1 ] && exit 0

# ---------- 7. Tóm tắt ----------
step "Kiểm tra nhanh file âm thanh"
found=0
for f in "$OUT_DIR"/*.wav; do
  [ -e "$f" ] || continue
  found=1
  info=$(ffprobe -v error -show_entries stream=sample_rate,channels:format=duration \
         -of default=noprint_wrappers=1:nokey=0 "$f" | tr '\n' ' ')
  ok "$(basename "$f"): $info"
done
[ "$found" = 1 ] || warn "Không có file .wav nào trong $OUT_DIR"

if [ -f "$OUT_DIR/result.json" ]; then
  step "result.json"
  cat "$OUT_DIR/result.json"
fi

step "Mở thư mục để nghe"
if [ "${STUDIO_NO_PLAY:-0}" = 1 ]; then
  echo "  $OUT_DIR"                                            # web UI task: the UI plays the files itself
elif [ "$PLATFORM" = "macos" ]; then
  open "$OUT_DIR" || true
  echo "  $OUT_DIR"
elif [ "$PLATFORM" = "wsl" ]; then
  WIN_DIR="$(wslpath -w "$OUT_DIR" 2>/dev/null || echo "$OUT_DIR")"
  explorer.exe "$WIN_DIR" >/dev/null 2>&1 || true
  echo "  $WIN_DIR"
else
  echo "  $OUT_DIR"
fi

echo
if [ -n "$FAILED" ]; then
  warn "Engine lỗi:$FAILED — gửi file log $LOG cho agent."
  exit 1
fi
cat <<'EOF'
📣 Báo lại cho agent:
  1. Nội dung result.json ở trên (hoặc dán cả output này)
  2. Điểm 1–5 cho mỗi file: tự nhiên · đúng dấu · nhịp đọc
EOF
