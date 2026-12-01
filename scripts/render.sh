#!/usr/bin/env bash
# Dựng + render video cho một job — macOS + WSL2.
#
#   ./scripts/render.sh 0001                # edit + render final.mp4 (~1–2 phút trên M1)
#   ./scripts/render.sh 0001 --preview 15   # chỉ render 15 giây đầu → preview.mp4 (xem nhanh style)
#
# Cần: ./scripts/assets.sh <job> đã chạy đủ. Kết quả: projects/<job>/final.mp4,
# render_report.json (QA tự động), qa/*.jpg (frame mẫu). Log: projects/<job>/build/render.log
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
usage() { sed -n '2,8p' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-0}"; }
[ $# -ge 1 ] || usage 1
case "$1" in -h|--help) usage 0 ;; esac
JOB="$1"; shift
PREVIEW=""
while [ $# -gt 0 ]; do
  case "$1" in
    --preview) [ $# -ge 2 ] || usage 1; PREVIEW="$2"; shift ;;
    -h|--help) usage 0 ;;
    *) echo "Tham số không hợp lệ: $1" >&2; usage 1 ;;
  esac
  shift
done

source "$ROOT/scripts/lib/paths.sh"
JOB_DIR="$(studio_data_dir)/$JOB"            # = libs.platform.platform.data_dir() (STUDIO_DATA_DIR), như services/orchestrator/runner
[ -f "$JOB_DIR/asset_manifest.json" ] || { echo "Chưa có asset_manifest.json — chạy ./scripts/assets.sh $JOB trước" >&2; { type studio_result_fail >/dev/null 2>&1 || source "$ROOT/scripts/lib/env.sh"; studio_result_fail "Chưa có asset_manifest.json — chạy bước Giọng · ảnh · nhạc trước"; }; exit 1; }
mkdir -p "$JOB_DIR/build"
LOG="$JOB_DIR/build/render.log"
exec > >(tee -a "$LOG") 2>&1
echo "===== $(date '+%Y-%m-%d %H:%M:%S') render.sh $JOB ${PREVIEW:+--preview $PREVIEW} ====="

source "$ROOT/scripts/lib/env.sh"
studio_env_check
cd "$ROOT"

MDIR="$JOB_DIR/assets/music"
UNCUT=0
for f in "$MDIR"/*; do case "$f" in *.mp3|*.m4a|*.flac|*.ogg|*.aac) UNCUT=1 ;; esac; done
if [ ! -f "$MDIR/music.wav" ] && [ "$UNCUT" = 1 ]; then
  warn "Nhạc có sẵn CHƯA được cắt cho vừa video (sẽ dùng nguyên bài, cắt từ 0:00)."
  if [ -t 0 ]; then
    read -r -p "  Cắt nhạc bây giờ (chọn đoạn + nghe thử)? [Y/n] " ans || true
    case "${ans:-y}" in n|N) ;; *) "$ROOT/scripts/assets.sh" "$JOB" --only music --music file || exit 1 ;; esac
  fi
fi

step "Cập nhật asset_manifest + edit_decisions (theo thời lượng giọng đọc thật)"
STUDIO_RESULT= uv run python -m services.media.manifest "$JOB" >/dev/null || true   # allowed to fail here: no result line (it would hide the real error)
uv run python -m services.media.edit "$JOB" || { [ -n "$PREVIEW" ] || die "Thiếu asset — xem dòng ⚠ ở trên"; }

if [ -n "$PREVIEW" ]; then
  step "Render preview ${PREVIEW}s"
  ARGS="--preview $PREVIEW"; OUT="$JOB_DIR/preview.mp4"
else
  step "Render final.mp4 — có thể 5–10 phút, cứ để máy chạy"
  ARGS=""; OUT="$JOB_DIR/final.mp4"
fi
RC=0
# shellcheck disable=SC2086
uv run python -m services.media.compose "$JOB" $ARGS & PID=$!
wait "$PID" || RC=$?

if [ -f "$OUT" ]; then
  studio_open_file "$OUT"
fi

echo
case "$RC" in
  0) if [ -n "$PREVIEW" ]; then cat <<EOF
👉 Đây là bản xem thử ($PREVIEW s). Ưng style thì render bản đầy đủ: ./scripts/render.sh $JOB
EOF
     else cat <<EOF
👉 Bước tiếp theo:
   1. Xem video: $OUT
   2. Ưng thì duyệt:        ./scripts/stage.sh approve $JOB
   3. Caption + hashtag:    ./scripts/stage.sh run $JOB      (model local; hoặc báo agent: "xong render $JOB")
   Chưa ưng: làm lại ảnh/nhạc bằng ./scripts/assets.sh $JOB --only images|music … rồi ./scripts/render.sh $JOB
   Job giao qua LINE: không cần làm gì, bot tự gửi video lên LINE.
EOF
     fi
  ;;
  2) warn "Render xong nhưng QA tự động CHƯA ĐẠT (xem các dòng ✘ ở trên)."
     cat <<EOF
👉 Sửa rồi render lại: ./scripts/render.sh $JOB
   Vẫn muốn dùng bản này: ./scripts/stage.sh approve $JOB   ·   hoặc báo agent: "render $JOB QA lỗi"
EOF
  ;;
  *) warn "Render lỗi — gửi log $LOG cho agent."; studio_result_fail "Render lỗi (compose) — xem $LOG"; exit 1 ;;
esac
