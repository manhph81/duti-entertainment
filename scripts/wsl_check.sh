#!/usr/bin/env bash
# Kiểm tra dự án chạy được trên máy mới (WSL2 / Linux / macOS) — 1 lệnh, xuất báo cáo.
#
#   ./scripts/wsl_check.sh              # ~3–5 phút lần đầu (cài ffmpeg, uv, font, dependency)
#   ./scripts/wsl_check.sh --with-tts   # thêm: đọc thử VieNeu (tải model ~1 GB, +5–15 phút)
#
# Báo cáo: projects/_wsl_check/report.txt — gửi file này cho agent.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WITH_TTS=0
for a in "$@"; do
  case "$a" in --with-tts) WITH_TTS=1 ;; -h|--help) sed -n '2,7p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;; esac
done
OUT_DIR="$ROOT/projects/_wsl_check"; mkdir -p "$OUT_DIR"
REPORT="$OUT_DIR/report.txt"; : > "$REPORT"
exec > >(tee -a "$OUT_DIR/run.log") 2>&1
echo "===== $(date '+%Y-%m-%d %H:%M:%S') wsl_check.sh $* ====="

source "$ROOT/scripts/lib/env.sh"
set +e   # env.sh chạy với -e ở script khác; ở đây tự ghi PASS/FAIL từng mục
PASS=0; FAILN=0
result() {  # result <PASS|FAIL|WARN|INFO> <mục> <chi tiết>
  printf '%-5s %-28s %s\n' "$1" "$2" "$3" >> "$REPORT"
  case "$1" in PASS) PASS=$((PASS+1)); ok "$2: $3" ;; FAIL) FAILN=$((FAILN+1)); warn "$2: $3" ;; *) ok "$2: $3" ;; esac
}

{ echo "AI Film Studio — kiểm tra môi trường"; echo "Thời gian: $(date '+%Y-%m-%d %H:%M:%S')";
  echo "Máy: $(uname -srm)"; grep -m1 -i microsoft /proc/version 2>/dev/null; echo; } >> "$REPORT"

# 1. Môi trường (ffmpeg, uv, GPU, uv sync) — dùng lại đúng phần mà assets.sh/render.sh dùng
( set -e; studio_env_check ) && result PASS "Môi trường (env.sh)" "ffmpeg + uv + uv sync" \
                             || result FAIL "Môi trường (env.sh)" "xem run.log"
export PATH="$HOME/.local/bin:$PATH"; unset VIRTUAL_ENV
cd "$ROOT"

# 2. Nền tảng + vị trí repo
P="$(uv run python -c 'from libs.platform.platform import detect; print(detect())' 2>/dev/null)"
result INFO "Nền tảng" "${P:-?}"
case "$ROOT" in
  /mnt/*) result FAIL "Vị trí repo" "$ROOT nằm trên ổ Windows (/mnt) → rất chậm; clone lại vào ~/" ;;
  *) result PASS "Vị trí repo" "$ROOT" ;;
esac

# 3. Xuống dòng LF (CRLF làm hỏng script .sh)
CRLF="$(grep -rlI $'\r' scripts studio tests Makefile config 2>/dev/null | head -5 | tr '\n' ' ')"
[ -z "$CRLF" ] && result PASS "Xuống dòng LF" "không có CRLF" \
               || result FAIL "Xuống dòng LF" "CRLF trong: $CRLF (git config core.autocrlf false rồi clone lại)"

# 4. Font tiếng Việt cho phụ đề
FONT="$(uv run python -c 'from services.media.overlays import font_path; print(font_path())' 2>/dev/null)"
if [ -z "$FONT" ] && command -v apt-get >/dev/null 2>&1; then
  warn "Chưa có font tiếng Việt → cài fonts-dejavu-core (cần sudo)"
  sudo apt-get install -y fonts-dejavu-core >/dev/null && \
    FONT="$(uv run python -c 'from services.media.overlays import font_path; print(font_path())' 2>/dev/null)"
fi
[ -n "$FONT" ] && result PASS "Font tiếng Việt" "$FONT" || result FAIL "Font tiếng Việt" "không tìm thấy"

# 5. ffmpeg filter cần dùng
FF="$(ffmpeg -hide_banner -filters 2>/dev/null)"
MISS=""; for f in zoompan overlay sidechaincompress amix adelay loudnorm afade ebur128; do
  grep -qE " $f " <<<"$FF" || MISS="$MISS $f"; done   # here-string: tránh SIGPIPE + pipefail
[ -z "$MISS" ] && result PASS "ffmpeg filters" "$(ffmpeg -version | head -1 | cut -d' ' -f1-3)" \
               || result FAIL "ffmpeg filters" "thiếu:$MISS"

# 6. Unit test
T="$(uv run pytest -q 2>&1 | tail -1)"
grep -q " passed" <<<"$T" && ! grep -q failed <<<"$T" && result PASS "make check (pytest)" "$T" \
                                                            || result FAIL "make check (pytest)" "$T"
uv run python -m libs.contracts.schemas --check-all >/dev/null 2>&1 && result PASS "Schemas" "hợp lệ" || result FAIL "Schemas" "lỗi"

# 7. Đường dẫn hiển thị cho người dùng (WSL → \\wsl.localhost\...)
PATHS="$(uv run python -c 'from pathlib import Path; from libs.platform.platform import display_paths; print(" | ".join(display_paths(Path("projects"))))' 2>/dev/null)"
result INFO "Đường dẫn hiển thị" "$PATHS"
if [ "$P" = wsl ]; then
  grep -q '\\\\' <<<"$PATHS" && result PASS "Đường dẫn Windows" "có" || result FAIL "Đường dẫn Windows" "không tạo được (wslpath?)"
  command -v explorer.exe >/dev/null && result PASS "explorer.exe" "mở được file từ WSL" || result FAIL "explorer.exe" "không thấy (interop tắt?)"
fi

# 8. GPU
if command -v nvidia-smi >/dev/null 2>&1 && nvidia-smi -L >/dev/null 2>&1; then
  result INFO "GPU" "$(nvidia-smi -L | head -1)"
else
  result INFO "GPU" "không có NVIDIA → TTS chạy CPU; ảnh AI local cần Mac hoặc GPU NVIDIA"
fi

# 9. Smoke render (edit → compose với asset giả, không cần model)
S="$(uv run python -m services.media.smoke 2>&1)"; echo "$S" | tail -8
grep -q "SMOKE OK" <<<"$S" && result PASS "Smoke render" "$(echo "$S" | grep -E 'final.mp4 ·' | sed 's/^[^f]*//')" \
                               || result FAIL "Smoke render" "$(echo "$S" | grep -iE 'lỗi|error' | head -2 | tr '\n' ' ')"

# 10. (tùy chọn) TTS thật
if [ "$WITH_TTS" = 1 ]; then
  R="$(uv run --with "$VIENEU_PKG" --with soundfile python scripts/tts_ab.py --provider vieneu 2>&1 | tail -12)"
  RTF="$(echo "$R" | grep '"rtf"' | tr -dc '0-9.')"
  [ -n "$RTF" ] && result PASS "TTS VieNeu" "RTF $RTF ($VIENEU_PKG)" || result FAIL "TTS VieNeu" "xem run.log"
fi

{ echo; echo "TỔNG: $PASS PASS · $FAILN FAIL"; } >> "$REPORT"
echo; cat "$REPORT"
echo
echo "📣 Gửi cho agent nội dung file: $REPORT"
[ "$P" = wsl ] && echo "   (Windows: $(wslpath -w "$REPORT" 2>/dev/null))"
[ "$FAILN" = 0 ]
