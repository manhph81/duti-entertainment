#!/usr/bin/env bash
# Tạo asset cho một job (giọng đọc, ảnh AI, stock, nhạc) — macOS + WSL2.
#
#   ./scripts/assets.sh 0001                    # chạy tất cả bước còn thiếu
#   ./scripts/assets.sh 0001 --only tts         # chỉ 1 bước: tts | images | stock | music
#   ./scripts/assets.sh 0001 --only images --scenes s01,s03 --force   # làm lại vài ảnh
#   ./scripts/assets.sh 0001 --scenes s03,s04 --redo s01   # ảnh: chỉ vẽ s03,s04 (nếu thiếu / đổi prompt) + vẽ lại s01
#   ./scripts/assets.sh 0001 --skip images      # làm giọng + nhạc, chưa vẽ ảnh
#   ./scripts/assets.sh 0001 --skip music       # bỏ qua nhạc
#   ./scripts/assets.sh 0001 --only tts --voice "Mai Anh"   # đổi giọng job này (@default = về giọng nhân vật / config)
#   ./scripts/assets.sh 0001 --only music --music file   # nhạc có sẵn: chọn đoạn, nghe thử, cắt
#   ./scripts/assets.sh 0001 --only music --music ai     # AI tạo nhạc (ACE-Step, rất lâu lần đầu)
#
# Bước nhạc sẽ HỎI chọn "AI tạo" hay "nhạc có sẵn" nếu không truyền --music.
# Bước nào đã có file sẽ được bỏ qua (chạy lại an toàn). Cuối cùng tạo
# asset_manifest.json + contact_sheet.jpg để duyệt. Log: projects/<job>/assets/run.log
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
usage() { sed -n '2,16p' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-0}"; }

[ $# -ge 1 ] || usage 1
case "$1" in -h|--help) usage 0 ;; esac
JOB="$1"; shift
ONLY=""; SKIP=""; SCENES=""; FORCE=""; MUSIC_MODE=""; VOICE=""; REDO=""
while [ $# -gt 0 ]; do
  case "$1" in
    --only) [ $# -ge 2 ] || usage 1; ONLY="$2"; shift ;;
    --skip) [ $# -ge 2 ] || usage 1; SKIP="$SKIP $2"; shift ;;
    --scenes) [ $# -ge 2 ] || usage 1; SCENES="$2"; shift ;;
    --music) [ $# -ge 2 ] || usage 1; MUSIC_MODE="$2"; shift
             case "$MUSIC_MODE" in ai|file) ;; *) echo "--music phải là ai hoặc file" >&2; exit 1 ;; esac ;;
    --force) FORCE="--force" ;;
    --voice) [ $# -ge 2 ] || usage 1; VOICE="$2"; shift ;;
    --redo) [ $# -ge 2 ] || usage 1; REDO="$2"; shift ;;
    -h|--help) usage 0 ;;
    *) echo "Tham số không hợp lệ: $1" >&2; usage 1 ;;
  esac
  shift
done

source "$ROOT/scripts/lib/paths.sh"
JOB_DIR="$(studio_data_dir)/$JOB"            # = libs.platform.platform.data_dir() (STUDIO_DATA_DIR), như services/orchestrator/runner
[ -f "$JOB_DIR/scene_plan.json" ] || { echo "Không thấy $JOB_DIR/scene_plan.json" >&2; { type studio_result_fail >/dev/null 2>&1 || source "$ROOT/scripts/lib/env.sh"; studio_result_fail "Không thấy scene_plan.json — làm bước Cảnh trước"; }; exit 1; }
mkdir -p "$JOB_DIR/assets"
LOG="$JOB_DIR/assets/run.log"
exec > >(tee -a "$LOG") 2>&1
echo "===== $(date '+%Y-%m-%d %H:%M:%S') assets.sh $JOB ====="

source "$ROOT/scripts/lib/env.sh"
studio_env_check
cd "$ROOT"

want() {  # want <step>: chạy bước này?
  if [ -n "$ONLY" ]; then [ "$ONLY" = "$1" ]; return; fi
  case " $SKIP " in *" $1 "*) return 1 ;; esac
  return 0
}

FAILED=""
run_step() {  # run_step <name> <command...>
  local name="$1"; shift
  local start end
  start=$(date +%s)
  # Chạy nền + wait: trap Ctrl+C chạy NGAY (bash hoãn trap khi chờ lệnh foreground).
  local pid rc=0
  "$@" &
  pid=$!
  wait "$pid" || rc=$?
  if [ "$rc" = 0 ]; then
    end=$(date +%s); ok "$name xong sau $((end - start))s"
  else
    warn "$name THẤT BẠI — xem log: $LOG"; FAILED="$FAILED $name"
  fi
}

if want tts; then
  # Video tiếng Anh (ADR-0049): Kokoro-82M đọc — hỏi engine trước khi nạp gói nào
  TTS_PROVIDER="$(uv run python -m services.media.tts "$JOB" --provider 2>/dev/null | tail -n 1)" || TTS_PROVIDER=""
  TTS_WITH=(--with "$VIENEU_PKG"); TTS_NAME="VieNeu"
  if [ "$TTS_PROVIDER" = kokoro ]; then TTS_WITH=(--with "$KOKORO_PKG" --with "$KOKORO_SPACY"); TTS_NAME="Kokoro, tiếng Anh"; fi
  step "1/4 Giọng đọc ($TTS_NAME) — vài phút"
  if [ -n "$VOICE" ]; then
    run_step tts uv run "${TTS_WITH[@]}" --with soundfile python -m services.media.tts "$JOB" $FORCE --voice "$VOICE"
  else
    run_step tts uv run "${TTS_WITH[@]}" --with soundfile python -m services.media.tts "$JOB" $FORCE
  fi
fi

if want images; then
  if [ "$PLATFORM" != "macos" ] && [ "$HAS_CUDA" != 1 ]; then
    warn "Không có Apple Silicon/GPU NVIDIA → bỏ qua ảnh AI local. Dùng fal.ai (chưa hỗ trợ) hoặc chạy trên Mac."
    FAILED="$FAILED images"
  else
    step "2/4 Ảnh AI (mflux + Z-Image-Turbo) — lần đầu tải model ~vài GB, mỗi ảnh có thể vài phút"
    IMG_ARGS=()
    [ -n "$SCENES" ] && IMG_ARGS+=(--only "$SCENES")
    [ -n "$REDO" ] && IMG_ARGS+=(--redo "$REDO")
    run_step images uv run python -m services.media.images "$JOB" ${IMG_ARGS[@]+"${IMG_ARGS[@]}"} $FORCE
  fi
fi

if want stock; then
  step "3/4 Video stock (Pexels)"
  run_step stock uv run python -m services.media.stock "$JOB" $FORCE
fi

interactive() { [ -t 0 ] || [ "${STUDIO_INTERACTIVE:-0}" = 1 ]; }   # STUDIO_INTERACTIVE=1: test qua pipe

ask() {  # ask <biến> <câu hỏi> <mặc định> [timeout giây]: rỗng hoặc hết giờ → mặc định
  local __ans="" __rc=0
  if [ -n "${4:-}" ]; then
    read -r -t "$4" -p "  $2 " __ans || __rc=$?
    # bash 3.2 (macOS) trả 1 khi hết giờ, bash ≥4 trả >128 → coi mọi lỗi + không có chữ là "không chọn"
    if [ "$__rc" -ne 0 ] && [ -z "$__ans" ]; then printf '\n  ⏱ Hết %ss không chọn → dùng mặc định.\n' "$4"; fi
  else
    read -r -p "  $2 " __ans || true
  fi
  printf -v "$1" '%s' "${__ans:-$3}"
}

cfg_music() {  # cfg_music <khóa>: đọc music.<khóa> trong config/studio.yaml (rỗng nếu không có)
  uv run python -c 'import sys, yaml; v = (yaml.safe_load(open("config/studio.yaml")) or {}).get("music", {}).get(sys.argv[1]); print("" if v is None else v)' "$1" 2>/dev/null || true
}

music_from_file() {
  local mdir="$JOB_DIR/assets/music" src="" from length ok
  if [ -f "$mdir/music.wav" ] && [ -z "$FORCE" ] && interactive; then
    ask ok "Đã có nhạc đã cắt (assets/music/music.wav). Dùng luôn? [Y/n]" "y"
    case "$ok" in n|N) ;; *) studio_play_audio "$mdir/music.wav" 10; return 0 ;; esac
  elif [ -f "$mdir/music.wav" ] && [ -z "$FORCE" ]; then
    ok "Dùng nhạc đã cắt có sẵn (assets/music/music.wav)"; return 0
  fi
  local f has_src=0
  for f in "$mdir"/*; do
    case "$f" in */music.wav) ;; *.mp3|*.wav|*.m4a|*.aac|*.flac|*.ogg|*.MP3|*.WAV|*.M4A) has_src=1 ;; esac
  done
  local def_from="0" def_len="" pick
  if [ "$has_src" = 0 ]; then
    local lib_n
    lib_n="$(uv run python -c 'from services.catalog.music_suggest import library; print(len(library()))' 2>/dev/null || echo 0)"
    if interactive; then
      if [ "$lib_n" != 0 ]; then
        echo "  Thư viện nhạc chung (bài mới nhất trước) + gợi ý đoạn cắt:"
        uv run python -m services.catalog.music_suggest "$JOB" | sed 's/^/    /' | grep -v 'music_cut.sh' || true
      fi
      ask src "Gõ SỐ bài trong thư viện, hoặc kéo thả file nhạc vào đây rồi Enter [1]:" "$([ "$lib_n" != 0 ] && echo 1)"
      src="${src%\"}"; src="${src#\"}"; src="${src%\'}"; src="${src#\'}"; src="${src% }"; src="${src//\\ / }"   # Finder kéo thả: "a\ b.mp3" → "a b.mp3"
    elif [ "$lib_n" != 0 ]; then
      src=1                                   # không có bàn phím: bài mới nhất trong thư viện, đoạn gợi ý
    else
      warn "Chưa có nhạc: chép file vào thư viện chung (config music.library_dir, mặc định library/music/) hoặc vào $mdir rồi chạy: ./scripts/music_cut.sh $JOB --from 0:00"
      return 1
    fi
    case "$src" in
      ''|*[!0-9]*) ;;
      *) pick="$(uv run python -m services.catalog.music_suggest "$JOB" --pick "$src")" || { warn "Không có bài số $src"; return 1; }
         src="${pick%%$'\t'*}"; pick="${pick#*$'\t'}"; def_from="${pick%%$'\t'*}"; def_len="${pick#*$'\t'}"
         ok "Chọn $(basename "$src") · gợi ý từ ${def_from}s, dài ${def_len}s" ;;
    esac
    [ -f "$src" ] || { warn "Không thấy file: $src"; return 1; }
  fi
  if ! interactive; then   # không có bàn phím (chạy tự động): đoạn gợi ý, hoặc từ 0:00
    uv run python -m services.media.music_cut "$JOB" --from "$def_from" ${def_len:+--length "$def_len"} ${src:+--src "$src"}; return $?
  fi
  while :; do
    ask from   "Bắt đầu từ phút nào? (vd 0:30, 45s) [${def_from}s]:" "$def_from"
    ask length "Độ dài? (vd 1:02) [Enter = ${def_len:-bằng độ dài video}${def_len:+s}]:" "$def_len"
    local rc=0
    uv run python -m services.media.music_cut "$JOB" --from "$from" ${length:+--length "$length"} ${src:+--src "$src"} || rc=$?
    src=""                                  # lần sau dùng music_source.* đã giữ lại
    [ "$rc" = 0 ] || [ "$rc" = 2 ] || return "$rc"
    studio_play_audio "$mdir/music.wav" 20
    ask ok "Nhạc ổn chưa? [y = dùng / n = cắt lại / q = bỏ qua]" "y"
    case "$ok" in
      y|Y) ok "Đã chốt nhạc nền"; return 0 ;;
      q|Q) warn "Bỏ qua nhạc — cắt sau bằng ./scripts/music_cut.sh $JOB --from <phút>"; return 1 ;;
    esac
  done
}

if want music; then
  step "4/4 Nhạc nền"
  if [ -z "$MUSIC_MODE" ]; then
    MUSIC_DEFAULT="$(cfg_music default_source)"; [ "$MUSIC_DEFAULT" = file ] || MUSIC_DEFAULT=ai
    MUSIC_TIMEOUT="$(cfg_music choice_timeout_s)"; case "$MUSIC_TIMEOUT" in ''|*[!0-9]*) MUSIC_TIMEOUT=10 ;; esac
    if [ "$MUSIC_DEFAULT" = ai ]; then DEF_NUM=1; DEF_TXT="AI tạo nhạc"; else DEF_NUM=2; DEF_TXT="nhạc có sẵn"; fi
    if interactive; then
      echo "  Chọn nguồn nhạc nền:"
      echo "    1) AI tạo nhạc (ACE-Step 1.5, local — lần đầu tải ~10 GB, có thể vài giờ)"
      echo "    2) Nhạc có sẵn (file bạn tự thêm → chọn đoạn, nghe thử, cắt cho vừa video)"
      ask MUSIC_MODE "Chọn [1/2] — không chọn trong ${MUSIC_TIMEOUT}s sẽ dùng $DEF_NUM ($DEF_TXT):" "$DEF_NUM" "$MUSIC_TIMEOUT"
      case "$MUSIC_MODE" in 1|ai) MUSIC_MODE=ai ;; 2|file) MUSIC_MODE=file ;; *) MUSIC_MODE="$MUSIC_DEFAULT" ;; esac
    else
      MUSIC_MODE="$MUSIC_DEFAULT"
    fi
    ok "Nguồn nhạc: $([ "$MUSIC_MODE" = ai ] && echo 'AI tạo (ACE-Step)' || echo 'nhạc có sẵn')"
  fi
  if [ "$MUSIC_MODE" = ai ] && [ -f "$JOB_DIR/assets/music/switch.json" ]; then
    # Web UI "Dừng nhạc AI → nhạc thư viện": the runner does the music again from the library when this run ends
    warn "Đã yêu cầu đổi sang nhạc thư viện → bỏ qua nhạc AI"; FAILED="$FAILED music"
  elif [ "$MUSIC_MODE" = ai ]; then
    run_step music uv run python -m services.media.music "$JOB" $FORCE
  else
    music_from_file || FAILED="$FAILED music"
  fi
fi

step "Tổng hợp asset_manifest + contact sheet"
COMPLETE=1
uv run python -m services.media.manifest "$JOB" || COMPLETE=0

SHEET="$JOB_DIR/assets/contact_sheet.jpg"
if [ -f "$SHEET" ]; then
  studio_open_file "$SHEET"
fi

echo
if [ -n "$FAILED" ]; then
  warn "Bước lỗi:$FAILED — gửi file log $LOG cho agent."
  studio_result_fail "Bước lỗi:$FAILED — xem $LOG"
  exit 1
fi
if [ "$COMPLETE" = 0 ]; then
  warn "Chưa đủ asset — chạy tiếp các bước còn thiếu (xem dòng 'Còn thiếu' ở trên)."
  exit 0
fi
cat <<EOF
👉 Bước tiếp theo:
   1. Xem contact sheet: $SHEET
   2. Ưng thì duyệt:        ./scripts/stage.sh approve $JOB
      Ảnh chưa ưng:         ./scripts/assets.sh $JOB --only images --scenes s03,s07 --force   (đổi số cảnh)
      Đổi nhạc:             ./scripts/assets.sh $JOB --only music --music file   (hoặc --music ai --force)
   3. Render video:         ./scripts/render.sh $JOB        (xem nhanh 15s đầu: --preview 15)
   Job giao qua LINE: bấm "Duyệt → render" trên LINE thay cho bước 2–3.
   Xem tiến độ: ./scripts/job.sh $JOB  ·  hoặc báo agent: "xong assets $JOB"
EOF
