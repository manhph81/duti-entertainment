#!/usr/bin/env bash
# Lồng tiếng truyện (ADR-0059, docs/STORY-DUB-PLAN.md) — các bước chạy lâu của một job story-dub — macOS + WSL2.
#
#   ./scripts/dub.sh source <job> [--model demucs_ft]   # video YouTube + tách lời (Tách beat) → assets/source/ (lần đầu: tải model)
#   ./scripts/dub.sh lines <job> [--force]              # story.md → script.json (chia câu nguyên văn, không model)
#   ./scripts/dub.sh voices <job> [--force] [--voice "…"]   # giọng đọc từng câu (VieNeu; Kokoro nếu video tiếng Anh)
#   ./scripts/dub.sh align <job>                        # thời điểm từng chữ (Whisper) cho phụ đề karaoke
#   ./scripts/dub.sh render <job>                       # lặp / cắt video, khung, karaoke, trộn → final.mp4 + render_report.json
#   ./scripts/dub.sh all <job>                          # voices → align → render (sau khi đã duyệt source + lines)
#
# Job tạo bằng: uv run python -m services.orchestrator.job new "<tiêu đề>" --pipeline story-dub --story <file> --link <url> --licence mine
# Log: projects/<job>/build/dub/run.log
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
usage() { sed -n '2,11p' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-0}"; }

[ $# -ge 2 ] || usage 1
CMD="$1"; JOB="$2"; shift 2
case "$CMD" in source|lines|voices|align|render|all) ;; -h|--help) usage 0 ;; *) echo "Lệnh không có: $CMD" >&2; usage 1 ;; esac
case "$JOB" in [0-9][0-9][0-9][0-9]) ;; *) echo "Job phải là 4 chữ số (vd 0007): $JOB" >&2; exit 1 ;; esac

source "$ROOT/scripts/lib/env.sh"
source "$ROOT/scripts/lib/paths.sh"
unset VIRTUAL_ENV
cd "$ROOT"
JOB_DIR="$(studio_data_dir)/$JOB"
[ -f "$JOB_DIR/brief.json" ] || die "Không thấy job $JOB ($JOB_DIR/brief.json)"
mkdir -p "$JOB_DIR/build/dub"
exec > >(tee -a "$JOB_DIR/build/dub/run.log") 2>&1
echo "===== $(date '+%Y-%m-%d %H:%M:%S') dub.sh $CMD $JOB $* ====="

voices() {
  studio_env_check
  local provider with
  provider="$(studio_py -m services.media.tts "$JOB" --provider 2>/dev/null | tail -n 1)" || provider=""
  with=(--with "$VIENEU_PKG")
  [ "$provider" = kokoro ] && with=(--with "$KOKORO_PKG" --with "$KOKORO_SPACY")
  step "Giọng đọc từng câu (${provider:-vieneu}) — truyện 9 phút: vài chục phút lần đầu"
  uv run --quiet "${with[@]}" --with soundfile python -m services.media.tts "$JOB" "$@"
}

case "$CMD" in
  source)
    step "Nguồn: video + tách lời (Tách beat) → $JOB_DIR/assets/source"
    studio_py -m services.media.dub source "$JOB" "$@"
    ;;
  lines)  studio_py -m services.media.dub lines "$JOB" "$@" ;;
  voices) voices "$@" ;;
  align)  studio_py -m services.media.dub align "$JOB" ;;
  render)
    step "Render lồng tiếng → $JOB_DIR/final.mp4"
    studio_py -m services.media.dub render "$JOB"
    ;;
  all)
    voices "$@"
    studio_py -m services.media.dub align "$JOB" || warn "Whisper chưa có — phụ đề đặt chữ theo ước lượng"
    step "Render lồng tiếng → $JOB_DIR/final.mp4"
    studio_py -m services.media.dub render "$JOB"
    ;;
esac
