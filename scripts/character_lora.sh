#!/usr/bin/env bash
# LoRA nhân vật: cùng một gương mặt ở mọi cảnh, đổi được bối cảnh (Z-Image-Turbo, local).
#
#   ./scripts/character_lora.sh library/characters/an-kinh-den dataset     # LÂU: tạo 20 ảnh đa dạng cùng gương mặt (FLUX.2 edit)
#       thêm: --n 4 (thử ít ảnh) · --dry-run · --extra-ref asian-woman-24.jpg · --force
#   ./scripts/character_lora.sh library/characters/an-kinh-den prepare     # caption + lora/train.json (nhanh)
#   ./scripts/character_lora.sh library/characters/an-kinh-den check       # kiểm tra config, không train (nhanh)
#   ./scripts/character_lora.sh library/characters/an-kinh-den train       # RẤT LÂU (hàng chục giờ trên GPU 6 GB); dừng rồi chạy lại = chạy tiếp (--fresh: từ đầu)
#   ./scripts/character_lora.sh library/characters/an-kinh-den export      # lấy LoRA từ checkpoint mới nhất → character.json
#
# Dataset: tự tạo bằng `dataset`, hoặc bỏ 15–25 ảnh của nhân vật vào <thư mục>/dataset/. Xem README của nhân vật.
# Giải phóng VRAM trước khi train: ollama stop <model>. Checkpoint mỗi 25 bước trong lora/training_*/; export lấy cái mới nhất.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
case "${1:-}" in ""|-h|--help) sed -n '2,14p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;; esac
PRESET="$1"; ACTION="${2:-prepare}"; shift 2 || shift $#
cd "$ROOT"
unset VIRTUAL_ENV
export PATH="$HOME/.local/bin:$PATH"
run() { uv run python -m services.media.character_lora "$@"; }
case "$ACTION" in
  dataset)
    LOG="$PRESET/lora/dataset.log"; mkdir -p "$PRESET/lora"
    uv run python -m services.media.character_dataset "$PRESET" "$@" 2>&1 | tee -a "$LOG" ;;
  prepare) run prepare "$PRESET" "$@" ;;
  check)   run train "$PRESET" --dry-run ;;
  train)
    LOG="$PRESET/lora/train.log"; mkdir -p "$PRESET/lora"
    echo "Log: $LOG"
    run train "$PRESET" "$@" 2>&1 | tee -a "$LOG"
    echo "👉 Xong: ./scripts/character_lora.sh $PRESET export" ;;
  export)
    run export "$PRESET" "$@"
    echo "👉 Thử: ./scripts/character_preview.sh $PRESET 7   ·   dùng trong job: ./scripts/stage.sh character <job> $PRESET" ;;
  *) echo "Không hiểu: $ACTION (dataset | prepare | check | train | export)" >&2; exit 1 ;;
esac
