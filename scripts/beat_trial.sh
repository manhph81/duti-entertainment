#!/usr/bin/env bash
# B0 tách beat (docs/BEAT-PLAN.md): cài công cụ tách nguồn rồi thử vài model trên bài mẫu — macOS + WSL2.
#
#   ./scripts/beat_trial.sh install              # venv models/venvs/separator + audio-separator (1 lần; có CUDA ~3 GB)
#   ./scripts/beat_trial.sh fetch <link youtube> # chỉ lấy mp3 của 1 video → <data_dir>/_beat/_in/
#   ./scripts/beat_trial.sh run <file|link> […]  # tách thử → <data_dir>/_beat/_trial/ (link YouTube: tải mp3 trước; model tự tải lần đầu)
#   ./scripts/beat_trial.sh listen               # làm lại <bài>/nghe-thu/ (4–5 đoạn 30 s để so) từ kết quả đã có
#   ./scripts/beat_trial.sh models               # các model bản audio-separator này hỗ trợ
#
# Chọn model khác: BEAT_VOCAL="a.onnx,b.ckpt" BEAT_CROWD="" (bỏ qua) BEAT_DENOISE="" ./scripts/beat_trial.sh run …
# BEAT_FAST=1: fp16 + ít lượt chồng (nhanh hơn, kết quả ở _trial-fast/) · BEAT_BASS_GUARD=0: tắt giữ bass ở pha B/C
# Không chạy cùng lúc với render / tạo asset (6 GB VRAM không đủ cho cả hai).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT/scripts/lib/env.sh"
source "$ROOT/scripts/lib/paths.sh"
unset VIRTUAL_ENV
cd "$ROOT"

VENV="$ROOT/models/venvs/separator"
PY="$VENV/bin/python"
MODELS_DIR="$ROOT/models/separator"
CMD="${1:-}"
[ $# -gt 0 ] && shift

case "$CMD" in
  install)
    studio_env_check
    PKG="audio-separator[cpu]"
    EXTRA=()
    # [gpu]: onnxruntime-gpu needs libcurand, which torch's CUDA wheels do not bring (else .onnx models run on the CPU)
    if [ "$HAS_CUDA" = "1" ]; then PKG="audio-separator[gpu]"; EXTRA=(nvidia-curand); fi
    step "Cài $PKG vào $VENV"
    [ -x "$PY" ] || uv venv --python 3.11 "$VENV"
    uv pip install --python "$PY" --upgrade "$PKG" "yt-dlp[default]" ${EXTRA[@]+"${EXTRA[@]}"}   # yt-dlp: link YouTube → mp3 (cập nhật thường xuyên)
    "$PY" -c 'import audio_separator, torch; print("audio-separator OK · torch", torch.__version__, "· CUDA", torch.cuda.is_available())'
    "$VENV/bin/yt-dlp" --version | sed 's/^/  yt-dlp /'
    ok "Cài xong. Tiếp: ./scripts/beat_trial.sh run <bài 1> <bài 2> <bài 3>"
    ;;
  models)
    [ -x "$VENV/bin/audio-separator" ] || die "Chưa cài: ./scripts/beat_trial.sh install"
    "$VENV/bin/audio-separator" --list_models
    ;;
  fetch)
    [ $# -eq 1 ] || die "Thiếu link: ./scripts/beat_trial.sh fetch <link youtube>"
    uv run --quiet python -m services.beat.beat_fetch "$1"
    ;;
  listen)
    [ -x "$PY" ] || die "Chưa cài: ./scripts/beat_trial.sh install"
    D="$(studio_data_dir)/_beat"
    for o in "$D/_trial" "$D/_trial-fast"; do
      [ -d "$o" ] && "$PY" "$ROOT/scripts/lib/beat_trial.py" --listen-only --out "$o" --models-dir "$MODELS_DIR" || true
    done
    ;;
  run)
    [ -x "$PY" ] || die "Chưa cài: ./scripts/beat_trial.sh install"
    [ $# -gt 0 ] || die "Thiếu file nhạc: ./scripts/beat_trial.sh run <bài 1 | link youtube> [bài 2 …]"
    command -v ffmpeg >/dev/null 2>&1 || die "Chưa có ffmpeg"
    FILES=()
    for a in "$@"; do
      case "$a" in
        http://*|https://*|*youtu.be/*|*youtube.com/*)
          step "Lấy mp3: $a"
          LAST="$(uv run --quiet python -m services.beat.beat_fetch "$a" | tee /dev/stderr | tail -n 1)"
          FILES+=("${LAST#✅ }") ;;
        *) FILES+=("$a") ;;
      esac
    done
    set -- "${FILES[@]}"
    OUT="$(studio_data_dir)/_beat/_trial${BEAT_FAST:+-fast}"
    ARGS=(--out "$OUT" --models-dir "$MODELS_DIR")
    [ -n "${BEAT_FAST:-}" ] && ARGS+=(--fast)
    [ -n "${BEAT_BASS_GUARD+x}" ] && ARGS+=(--bass-guard "$BEAT_BASS_GUARD")
    [ -n "${BEAT_VOCAL+x}" ] && ARGS+=(--vocal "$BEAT_VOCAL")
    [ -n "${BEAT_CROWD+x}" ] && ARGS+=(--crowd "$BEAT_CROWD")
    [ -n "${BEAT_DENOISE+x}" ] && ARGS+=(--denoise "$BEAT_DENOISE")
    "$PY" "$ROOT/scripts/lib/beat_trial.py" "${ARGS[@]}" "$@"
    ;;
  *)
    sed -n '2,12p' "$0"
    exit 2
    ;;
esac
