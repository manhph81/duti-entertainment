#!/usr/bin/env bash
# Tạo ảnh mẫu cho 1 nhân vật trong library/characters/<tên>/ từ prompt.txt (Z-Image-Turbo, local).
#
#   ./scripts/character_preview.sh library/characters/an-kinh-den              # seed 7 → sample-seed7.png
#   ./scripts/character_preview.sh library/characters/an-kinh-den 21           # seed khác → gương mặt khác
#   ./scripts/character_preview.sh library/characters/an-kinh-den 4 --ref library/characters/an-kinh-den/asian-woman-24.jpg --strength 0.5
#       → image-to-image: giữ khuôn mặt/bố cục/màu của ảnh tham chiếu (0.3 = đổi nhiều · 0.5 = cân bằng · 0.7 = gần như giữ nguyên)
#
# Model chỉ đọc chữ: viết đường dẫn ảnh vào prompt.txt KHÔNG có tác dụng — phải dùng --ref.
# Chạy lâu (vài phút/ảnh, lần đầu tải model). Vừa chạy model local thì giải phóng VRAM trước: ollama stop <model>
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
case "${1:-}" in ""|-h|--help) sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;; esac
DIR="$1"; shift
SEED=7; REF=""; STRENGTH="0.5"
while [ $# -gt 0 ]; do
  case "$1" in
    --ref) [ $# -ge 2 ] || { echo "Thiếu đường dẫn sau --ref" >&2; exit 1; }; REF="$2"; shift ;;
    --strength) [ $# -ge 2 ] || { echo "Thiếu số sau --strength" >&2; exit 1; }; STRENGTH="$2"; shift ;;
    *[!0-9]*) echo "Tham số lạ: $1 (xem --help)" >&2; exit 1 ;;
    *) SEED="$1" ;;
  esac
  shift
done
case "$DIR" in /*) ;; *) DIR="$ROOT/$DIR" ;; esac
[ -f "$DIR/prompt.txt" ] || { echo "Không thấy $DIR/prompt.txt" >&2; exit 1; }
if [ -n "$REF" ]; then
  case "$REF" in /*) ;; *) REF="$ROOT/$REF" ;; esac
  [ -f "$REF" ] || { echo "Không thấy ảnh tham chiếu: $REF" >&2; exit 1; }
  case "$STRENGTH" in 0.[0-9]*|1|1.0) ;; *) echo "--strength phải trong 0–1, ví dụ 0.5" >&2; exit 1 ;; esac
fi
cd "$ROOT"
unset VIRTUAL_ENV
export PATH="$HOME/.local/bin:$PATH"
OUT="$DIR/sample-seed$SEED${REF:+-ref$STRENGTH}.png"
uv run python - "$DIR/prompt.txt" "$SEED" "$OUT" "$REF" "$STRENGTH" <<'PY'
import os, re, subprocess, sys, time
from pathlib import Path
from libs.platform.env import setup_hf_cache
from libs.platform.platform import detect
from services.media.images import MODEL, command, ensure_venv

import json
prompt = Path(sys.argv[1]).read_text(encoding="utf-8").strip()
seed, out, ref, strength = int(sys.argv[2]), sys.argv[3], sys.argv[4] or None, float(sys.argv[5])
cj = Path(sys.argv[1]).parent / "character.json"
ch = json.loads(cj.read_text(encoding="utf-8")) if cj.is_file() else {}
lora = str(cj.parent / ch["lora"]) if ch.get("lora") and (cj.parent / ch["lora"]).is_file() else None
if lora and ch.get("trigger") and ch["trigger"] not in prompt:
    from services.media.character import noun
    prompt = f"photo of {ch['trigger']} {noun(ch)}, " + prompt            # the LoRA answers to its trigger word
if re.search(r"\S+\.(jpe?g|png|webp)\b", prompt, re.I):
    print("⚠ prompt.txt có đường dẫn ảnh — model không đọc được file từ prompt. Dùng --ref <ảnh> để giữ khuôn mặt/bố cục.")
setup_hf_cache()
ensure_venv()
print(f"▶ Ảnh mẫu · {MODEL} · seed {seed}" + (f" · ảnh tham chiếu {Path(ref).name} (strength {strength})" if ref else "") + f" → {out}", flush=True)
t0 = time.perf_counter()
cmd = command(prompt, seed, out, macos=detect() == "macos", low_ram=os.environ.get("IMAGE_LOW_RAM") == "1",
              init_image=ref, strength=strength, lora=lora, lora_scale=float(ch.get("lora_scale", 1.0)))
if lora:
    print(f"  LoRA {Path(lora).name} ×{ch.get('lora_scale', 1.0)} · trigger {ch.get('trigger')}", flush=True)
from services.media.images import run_mflux
rc, seed = run_mflux(cmd, Path(out), seed)          # overwrites an old sample (mflux alone writes *_1.png), retries black
if rc != 0 or not Path(out).is_file():
    sys.exit(f"✘ Tạo ảnh lỗi (exit {rc}). Thiếu VRAM: ollama stop <model> rồi chạy lại, hoặc IMAGE_LOW_RAM=1")
print(f"✔ Xong sau {time.perf_counter() - t0:.0f}s: {out}")
PY
if [ "${STUDIO_NO_PLAY:-0}" = 1 ]; then :                     # web UI task / runner: never pop a window
elif grep -qi microsoft /proc/version 2>/dev/null; then explorer.exe "$(wslpath -w "$OUT")" >/dev/null 2>&1 || true
elif [ "$(uname -s)" = Darwin ]; then open "$OUT" || true; fi
