#!/usr/bin/env bash
# Giọng đọc tiếng Anh — spike Kokoro-82M (ADR-0049 §6, docs/spikes/en-tts.md). macOS, WSL2 và trong Docker (compose).
#
#   ./scripts/tts_en.sh install                 # tải Kokoro + model (~330 MB, 5–15 phút lần đầu) — người dùng chạy
#   ./scripts/tts_en.sh spike                   # đo 3 giọng (af_heart, am_michael, bf_emma) + VieNeu đọc tiếng Anh
#   ./scripts/tts_en.sh spike --voices af_heart,bm_george [--text-file cau.txt] [--no-vieneu]
#   ./scripts/tts_en.sh try --voices am_michael [--text-file cau.txt]   # Kho giọng → Đọc thử (projects/_tts_ab/)
#
# Docker: docker compose exec gateway ./scripts/tts_en.sh install  (gói + model vào volume duti-models, giữ qua lần up sau)
# Kết quả: projects/_tts_en/ (kokoro-<giọng>.wav, result.json, vieneu-en/) · try: projects/_tts_ab/. Bash 3.2 compatible.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT_DIR="${STUDIO_DATA_DIR:-$ROOT/projects}/_tts_en"          # = libs.platform.platform.data_dir()
LOG="$OUT_DIR/run.log"

usage() { sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-0}"; }

CMD="${1:-}"
[ -n "$CMD" ] || usage 1
shift
VOICES=""
TEXT_FILE=""
VIENEU=1
while [ $# -gt 0 ]; do
  case "$1" in
    --voices) [ $# -ge 2 ] || usage 1; VOICES="$2"; shift ;;
    --text-file) [ $# -ge 2 ] || usage 1; TEXT_FILE="$2"; shift ;;
    --no-vieneu) VIENEU=0 ;;
    -h|--help) usage 0 ;;
    *) echo "Tham số không hợp lệ: $1" >&2; usage 1 ;;
  esac
  shift
done
case "$CMD" in install|spike|try) ;; -h|--help) usage 0 ;; *) usage 1 ;; esac

mkdir -p "$OUT_DIR"
exec > >(tee -a "$LOG") 2>&1
echo "===== $(date '+%Y-%m-%d %H:%M:%S') tts_en.sh $CMD $* ====="

source "$ROOT/scripts/lib/env.sh"
studio_env_check
cd "$ROOT"

step "espeak-ng (đọc từ lạ, tên riêng)"
if command -v espeak-ng >/dev/null 2>&1; then
  ok "Có espeak-ng: $(espeak-ng --version 2>/dev/null | head -n1)"
else
  warn "Chưa có espeak-ng — Kokoro vẫn chạy (gói Python tự mang thư viện), nhưng nếu tên riêng đọc sai thì cài:"
  if [ "$PLATFORM" = "macos" ]; then echo "      brew install espeak-ng"; else echo "      sudo apt-get install -y espeak-ng"; fi
fi

kokoro() {
  uv run --with "$KOKORO_PKG" --with "$KOKORO_SPACY" --with soundfile --with psutil python scripts/tts_en.py "$@"
}

if [ "$CMD" = "install" ]; then
  step "Cài Kokoro-82M (lần đầu tải gói + model — có thể mất 5–15 phút)"
  start=$(date +%s)
  kokoro --install || die "Cài Kokoro thất bại — gửi file log $LOG cho agent"
  ok "Xong sau $(( $(date +%s) - start ))s"
  echo
  echo "📣 Báo lại cho agent: \"Kokoro cài xong\" (kèm dòng RAM peak ở trên)."
  exit 0
fi

if [ "$CMD" = "try" ]; then
  [ -n "$VOICES" ] || die "Thiếu --voices <giọng> (vd af_heart)"
  step "Đọc thử Kokoro · $VOICES (lần đầu tải model ~330 MB nếu chưa chạy install)"
  args=(--try --voices "$VOICES")
  [ -n "$TEXT_FILE" ] && args+=(--text-file "$TEXT_FILE")
  kokoro "${args[@]}" || die "Kokoro lỗi — chưa cài? Chạy ./scripts/tts_en.sh install · log: $LOG"
  exit 0
fi

step "Spike Kokoro"
args=()
[ -n "$VOICES" ] && args+=(--voices "$VOICES")
[ -n "$TEXT_FILE" ] && args+=(--text-file "$TEXT_FILE")
kokoro ${args[@]+"${args[@]}"} || die "Kokoro lỗi — gửi file log $LOG cho agent"

if [ "$VIENEU" = 1 ]; then
  step "Phương án D: VieNeu đọc cùng đoạn tiếng Anh (để so)"
  STUDIO_DATA_DIR="$OUT_DIR/vieneu-en" uv run --with "$VIENEU_PKG" --with soundfile python scripts/tts_ab.py \
      --provider vieneu --text-file "${TEXT_FILE:-context/tts_sample_en.txt}" \
    || warn "VieNeu lỗi khi đọc tiếng Anh (ghi vào spike, không chặn)"
fi

step "Kết quả"
cat "$OUT_DIR/result.json"
echo
echo "  Nghe: $OUT_DIR/kokoro-*.wav · VieNeu: $OUT_DIR/vieneu-en/_tts_ab/"
echo
echo "📣 Báo lại cho agent: \"spike xong\" + giọng nào nghe tự nhiên nhất (agent đọc result.json, ghi docs/spikes/en-tts.md)."
