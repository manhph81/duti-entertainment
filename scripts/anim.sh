#!/usr/bin/env bash
# Hoạt hình rối 2D (docs/ANIMATION-PLAN.md) bằng HyperFrames — macOS + WSL2.
#
#   ./scripts/anim.sh install                 # 1 lần: HyperFrames (npm) vào models/hyperframes + Chrome chạy ẩn (~150 MB)
#   ./scripts/anim.sh doctor                  # kiểm tra Node ≥ 22.19, FFmpeg, HyperFrames, Chrome
#   ./scripts/anim.sh trial [--voice "…"]     # A0: Niblet + 2 câu giọng VieNeu → projects/_anim/trial/index.html
#   ./scripts/anim.sh demo [--wide]           # A1: Niblet + Biscuit ở hang, Clop + Summit + Noodle ở công viên → projects/_anim/demo/9x16 (--wide: 16x9)
#   ./scripts/anim.sh character <ảnh bảng> | --all [<thư mục>] [--engine chat|claude] [--note "…"]   # A2: bảng thiết kế → nhân vật rối (nháp)
#   ./scripts/anim.sh character-check <id> · character-approve <id> --voice "…" · characters [<thư mục>]
#   ./scripts/anim.sh voices <job> [--force]  # A4: giọng từng nhân vật cho job hoạt hình (VieNeu)
#   ./scripts/anim.sh job-render <job> [--music <file trong library/music>]   # A4: dựng → HyperFrames → nhạc nền → final.mp4
#   ./scripts/anim.sh render [<thư mục>]      # trang → <thư mục>/video.mp4 (mặc định: projects/_anim/trial)
#   ./scripts/anim.sh compose <animation.json> <thư mục>
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT/scripts/lib/env.sh"
source "$ROOT/scripts/lib/paths.sh"
unset VIRTUAL_ENV
cd "$ROOT"
# HyperFrames: models/hyperframes on a machine (install below); baked at DUTI_HF_DIR in the Docker image (ADR-0039)
HF_DIR="${DUTI_HF_DIR:-$ROOT/models/hyperframes}"
HF="$HF_DIR/node_modules/.bin/hyperframes"
# Chrome's system libraries fetched without sudo (Linux / WSL): <HF_DIR>/syslibs/root/usr/lib/<arch>-linux-gnu
SYSLIBS="$HF_DIR/syslibs"
LIBDIR="$SYSLIBS/root/usr/lib/$(uname -m)-linux-gnu"
[ -d "$LIBDIR" ] && export LD_LIBRARY_PATH="$LIBDIR${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
CMD="${1:-}"
[ $# -gt 0 ] && shift

# HyperFrames reads a .env in its working directory: never the studio's (keys) — run it from its own folder
hf() { (cd "$HF_DIR" && "$HF" "$@"); }

chrome_bin() {     # the Chrome HyperFrames renders with: named by PRODUCER_HEADLESS_SHELL_PATH (image), else its cache
  if [ -n "${PRODUCER_HEADLESS_SHELL_PATH:-}" ] && [ -x "$PRODUCER_HEADLESS_SHELL_PATH" ]; then
    printf '%s\n' "$PRODUCER_HEADLESS_SHELL_PATH"; return 0
  fi
  find "$HOME/.cache/hyperframes" -type f -name chrome-headless-shell 2>/dev/null | sort | tail -n 1
}

missing_libs() {   # the .so files Chrome cannot find (empty: none)
  ldd "$1" 2>/dev/null | awk '/not found/ {print $1}' | sort -u
}

pkgs_for() {       # Debian / Ubuntu packages that may hold this library (Ubuntu 24.04 renamed some: …t64)
  case "$1" in
    libnss3.so|libnssutil3.so|libsmime3.so|libssl3.so) echo "libnss3" ;;
    libnspr4.so|libplc4.so|libplds4.so) echo "libnspr4" ;;
    libatk-1.0.so.0) echo "libatk1.0-0t64 libatk1.0-0" ;;
    libatk-bridge-2.0.so.0) echo "libatk-bridge2.0-0t64 libatk-bridge2.0-0" ;;
    libatspi.so.0) echo "libatspi2.0-0t64 libatspi2.0-0" ;;
    libcups.so.2) echo "libcups2t64 libcups2" ;;
    libasound.so.2) echo "libasound2t64 libasound2" ;;
    libdrm.so.2) echo "libdrm2" ;;
    libgbm.so.1) echo "libgbm1" ;;
    libxkbcommon.so.0) echo "libxkbcommon0" ;;
    libXcomposite.so.1) echo "libxcomposite1" ;;
    libXdamage.so.1) echo "libxdamage1" ;;
    libXfixes.so.3) echo "libxfixes3" ;;
    libXrandr.so.2) echo "libxrandr2" ;;
    libpango-1.0.so.0) echo "libpango-1.0-0" ;;
    libcairo.so.2) echo "libcairo2" ;;
    libavahi-common.so.3) echo "libavahi-common3" ;;
    libavahi-client.so.3) echo "libavahi-client3" ;;
    *) echo "" ;;
  esac
}

# Chrome needs a few system libraries WSL / minimal Linux lacks (libnss3, libnspr4…). With a password-free sudo:
# apt-get install. Else: apt-get download (no root) + dpkg-deb -x into $SYSLIBS, used through LD_LIBRARY_PATH.
fix_chrome_libs() {
  [ "$(uname -s)" = "Linux" ] || return 0
  local ch miss round pkg cand got
  ch="$(chrome_bin)"
  [ -n "$ch" ] || die "Không thấy Chrome của HyperFrames — chạy lại: ./scripts/anim.sh install"
  miss="$(missing_libs "$ch")"
  [ -z "$miss" ] && { ok "Chrome đủ thư viện"; return 0; }
  warn "Chrome thiếu thư viện: $(echo $miss)"
  command -v apt-get >/dev/null 2>&1 || die "Thiếu thư viện cho Chrome và máy không có apt-get — tự cài: $(echo $miss)"
  if sudo -n true 2>/dev/null; then
    step "Cài thư viện cho Chrome (sudo apt-get)"
    pkgs=""
    for lib in $miss; do pkgs="$pkgs $(pkgs_for "$lib" | awk '{print $1}')"; done
    sudo -n apt-get install -y $pkgs || true
  fi
  for round in 1 2 3; do                               # a downloaded library can need another one
    miss="$(missing_libs "$ch")"
    [ -z "$miss" ] && break
    step "Tải thư viện cho Chrome vào $SYSLIBS (không cần sudo) — lượt $round"
    mkdir -p "$SYSLIBS/debs" "$SYSLIBS/root"
    for lib in $miss; do
      cand="$(pkgs_for "$lib")"
      [ -n "$cand" ] || { warn "Không biết gói nào chứa $lib"; continue; }
      got=""
      for pkg in $cand; do
        if (cd "$SYSLIBS/debs" && apt-get download "$pkg" >/dev/null 2>&1); then got="$pkg"; break; fi
      done
      [ -n "$got" ] && ok "$lib ← $got" || warn "Không tải được gói cho $lib ($cand)"
    done
    for deb in "$SYSLIBS"/debs/*.deb; do
      [ -f "$deb" ] && dpkg-deb -x "$deb" "$SYSLIBS/root"
    done
    export LD_LIBRARY_PATH="$LIBDIR${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
  done
  miss="$(missing_libs "$ch")"
  [ -z "$miss" ] || die "Chrome vẫn thiếu: $(echo $miss) — cài bằng tay: sudo apt-get install -y libnss3 libnspr4 libatk1.0-0t64 libatk-bridge2.0-0t64 libcups2t64 libdrm2 libxkbcommon0 libatspi2.0-0t64 libxcomposite1 libxdamage1 libxfixes3 libxrandr2 libgbm1 libpango-1.0-0 libcairo2 libasound2t64"
  ok "Chrome đủ thư viện ($LIBDIR)"
}

# hyperframes doctor, read the studio's way: its optional extras (transcription, TTS, music) are things the studio
# already does itself (Whisper, VieNeu, ACE-Step / library) → shown as "không cần" with their hints hidden; the result
# is judged only on what rendering needs (Node, FFmpeg, Chrome). Returns 1 when one of those fails.
studio_doctor() {
  local out
  out="$(hf doctor 2>&1)" || true
  printf '%s\n' "$out" | awk '
    /✗ whisper-cpp/    { print "  · whisper-cpp      không cần — studio có Whisper riêng (faster-whisper, services.media.align)"; skip=1; next }
    /✗ TTS \(Kokoro\)/ { print "  · TTS (Kokoro)     không cần — studio đọc bằng VieNeu (Kokoro không có tiếng Việt)"; skip=1; next }
    /✗ BGM \(MusicGen\)/ { print "  · BGM (MusicGen)   không cần — studio có ACE-Step + thư viện nhạc (MusicGen: giấy phép cấm thương mại)"; skip=1; next }
    /Some checks failed/ { next }
    skip && /^ {10,}/  { next }
    { skip=0; print }'
  if printf '%s\n' "$out" | grep -E "✗ (Node\.js|FFmpeg|FFprobe|Chrome)" >/dev/null; then
    warn "Thiếu thứ cần để render (dòng ✗ ở trên)"
    return 1
  fi
  ok "Đủ để render (Node, FFmpeg, Chrome)"
}

need_node() {
  command -v node >/dev/null 2>&1 || die "Chưa có Node.js — cần ≥ 22.19 (https://nodejs.org)"
  local v; v="$(node -p 'process.versions.node')"
  node -e 'const [a,b]=process.versions.node.split(".").map(Number); process.exit(a>22||(a===22&&b>=19)?0:1)' \
    || die "Node $v quá cũ — HyperFrames cần ≥ 22.19"
  ok "Node $v"
}

case "$CMD" in
  install)
    need_node
    command -v ffmpeg >/dev/null 2>&1 || die "Chưa có ffmpeg"
    [ -z "${DUTI_HF_DIR:-}" ] || { ok "HyperFrames đã có sẵn trong image ($HF_DIR)"; studio_doctor; exit 0; }
    step "Cài HyperFrames vào $HF_DIR (phiên bản khoá trong tools/hyperframes)"
    mkdir -p "$HF_DIR"
    cp "$ROOT/tools/hyperframes/package.json" "$ROOT/tools/hyperframes/package-lock.json" "$HF_DIR/"
    (cd "$HF_DIR" && npm ci --no-fund --no-audit)
    step "Tải Chrome chạy ẩn cho HyperFrames"
    hf browser ensure
    fix_chrome_libs
    step "Kiểm tra (hyperframes doctor)"
    studio_doctor || die "Cài chưa đủ để render — xem dòng ✗ ở trên"
    ok "Cài xong. Tiếp: ./scripts/anim.sh trial  rồi  ./scripts/anim.sh render"
    ;;
  doctor)
    need_node
    command -v ffmpeg >/dev/null 2>&1 && ok "$(ffmpeg -hide_banner -version | head -n1)" || warn "Chưa có ffmpeg"
    [ -x "$HF" ] || die "Chưa cài HyperFrames: ./scripts/anim.sh install"
    fix_chrome_libs
    studio_doctor
    ;;
  trial)
    studio_env_check
    uv run --quiet --with "$VIENEU_PKG" --with soundfile python -m services.media.puppet trial "$@"
    ;;
  demo)
    studio_env_check
    uv run --quiet --with "$VIENEU_PKG" --with soundfile python -m services.media.puppet demo "$@"
    ;;
  voices)
    [ $# -ge 1 ] || die "Thiếu job: ./scripts/anim.sh voices <job>"
    studio_env_check
    TTS_WITH=(--with "$VIENEU_PKG")                 # an English cartoon (ADR-0062): Kokoro reads it
    if [ "$(studio_py -m services.media.anim_job provider "$1" 2>/dev/null | tail -n 1)" = kokoro ]; then
      TTS_WITH=(--with "$KOKORO_PKG" --with "$KOKORO_SPACY")
    fi
    uv run --quiet "${TTS_WITH[@]}" --with soundfile python -m services.media.anim_job voices "$@"
    ;;
  job-render)
    [ $# -ge 1 ] || die "Thiếu job: ./scripts/anim.sh job-render <job>"
    [ -x "$HF" ] || die "Chưa cài HyperFrames: ./scripts/anim.sh install"
    JOB="$1"; shift
    DIR="$(studio_data_dir)/$JOB/build/anim"
    step "Dựng trang hoạt hình (job $JOB)"
    studio_py -m services.media.anim_job compose "$JOB"
    step "Render HyperFrames → $DIR/video.mp4"
    START=$(date +%s)
    (cd "$DIR" && "$HF" lint --json > lint.json 2>&1 || true)
    (cd "$DIR" && "$HF" render -c index.html -o video.mp4)
    ELAPSED=$(( $(date +%s) - START ))
    step "Nhạc nền + −14 LUFS + kiểm tra → final.mp4"
    studio_py -m services.media.anim_job finish "$JOB" --render-elapsed "$ELAPSED" "$@"
    ;;
  character)
    [ $# -ge 1 ] || die "Thiếu ảnh: ./scripts/anim.sh character <ảnh bảng> | --all [<thư mục>]"
    if [ "$1" = "--all" ]; then
      shift
      if [ $# -ge 1 ] && [ "${1#--}" = "$1" ]; then DIR_ARG="$1"; shift; else DIR_ARG="$(studio_py -c 'from services.media.puppet_make import prompt_dir; print(prompt_dir() or "")')"; fi
      [ -n "$DIR_ARG" ] || die "Chưa có thư mục PROMPT: ./scripts/anim.sh character --all <thư mục> (hoặc anim.prompt_dir trong config/studio.yaml)"
      studio_py -m services.media.puppet_make make --all "$DIR_ARG" "$@"
    else
      studio_py -m services.media.puppet_make make "$@"
    fi
    ;;
  character-check)
    [ $# -ge 1 ] || die "Thiếu id: ./scripts/anim.sh character-check <id>"
    studio_py -m services.media.puppet_make check "$1"
    ;;
  character-approve)
    [ $# -ge 1 ] || die "Thiếu id: ./scripts/anim.sh character-approve <id> --voice \"…\""
    studio_py -m services.media.puppet_make approve "$@"
    ;;
  characters)
    studio_py -m services.media.puppet_make list "$@"
    ;;
  compose)
    [ $# -ge 2 ] || die "Thiếu tham số: ./scripts/anim.sh compose <animation.json> <thư mục>"
    studio_py -m services.media.puppet compose "$1" --out "$2"
    ;;
  render)
    [ -x "$HF" ] || die "Chưa cài HyperFrames: ./scripts/anim.sh install"
    DIR="${1:-$(studio_data_dir)/_anim/trial}"
    [ -f "$DIR/index.html" ] || die "Không thấy $DIR/index.html — chạy ./scripts/anim.sh trial trước"
    step "Render $DIR/index.html"
    START=$(date +%s)
    (cd "$DIR" && "$HF" lint --json > lint.json 2>&1 || true)
    (cd "$DIR" && "$HF" render -c index.html -o video.mp4)
    ok "Xong sau $(( $(date +%s) - START )) giây → $DIR/video.mp4  (kết quả lint: $DIR/lint.json)"
    ;;
  *)
    sed -n '2,13p' "$0"
    exit 2
    ;;
esac
