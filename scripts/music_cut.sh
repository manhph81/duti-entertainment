#!/usr/bin/env bash
# Cắt nhạc nền tự thêm cho vừa video — macOS + WSL2.
#
#   ./scripts/music_cut.sh 0001                          # từ 0:00, dài bằng video
#   ./scripts/music_cut.sh 0001 --from 0:45              # bắt đầu từ phút 0:45
#   ./scripts/music_cut.sh 0001 --from 1:10 --length 1:02
#   ./scripts/music_cut.sh 0001 --src ~/Downloads/lofi.mp3 --from 30s
#   ./scripts/music_cut.sh 0001 --from 0:45 --no-play    # không phát thử
#
# Thời gian: 90 | 1:30 | 1m30s | 45s. File gốc được giữ ở assets/music/music_source.*,
# kết quả là assets/music/music.wav. Sau khi cắt sẽ phát thử 20 giây đầu để nghe.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
usage() { sed -n '2,11p' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-0}"; }
[ $# -ge 1 ] || usage 1
case "$1" in -h|--help) usage 0 ;; esac
JOB="$1"; shift
PLAY=1; ARGS=()
while [ $# -gt 0 ]; do
  case "$1" in
    --no-play) PLAY=0 ;;
    -h|--help) usage 0 ;;
    *) ARGS+=("$1") ;;
  esac
  shift
done

source "$ROOT/scripts/lib/env.sh"
cd "$ROOT"
unset VIRTUAL_ENV

RC=0
uv run python -m services.media.music_cut "$JOB" ${ARGS[@]+"${ARGS[@]}"} || RC=$?
[ "$RC" = 0 ] || [ "$RC" = 2 ] || exit "$RC"

source "$ROOT/scripts/lib/paths.sh"
OUT="$(studio_data_dir)/$JOB/assets/music/music.wav"
if [ "$PLAY" = 1 ] && [ -f "$OUT" ]; then
  studio_play_audio "$OUT" 20
fi
exit "$RC"
