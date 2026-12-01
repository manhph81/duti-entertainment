#!/usr/bin/env bash
# Tạo job video mới.
#
#   ./scripts/new_job.sh "<chủ đề>" ["<đối tượng>"] [<độ dài giây>]
#
#   ./scripts/new_job.sh "Đêm nay khi bạn ngủ, não bạn làm gì?"
#       → đối tượng mặc định "Gen Z Việt Nam 18–25", dài 60 giây
#   ./scripts/new_job.sh "Mẹo tiết kiệm lương" "Người mới đi làm 22–30 tuổi"
#       → dài 60 giây
#   ./scripts/new_job.sh "5 thói quen buổi sáng" "Dân văn phòng 25–35" 45
#   ./scripts/new_job.sh            # không tham số → hỏi lần lượt (Enter = mặc định)
#
# Mặc định đổi trong config/studio.yaml: jobs.default_audience, video.default_duration_s.
# Xem tất cả lệnh: docs/COMMANDS.md
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
case "${1:-}" in -h|--help) sed -n '2,14p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;; esac
cd "$ROOT"
unset VIRTUAL_ENV

cfg() {  # cfg <section> <key>
  uv run python -c 'import sys, yaml; v = (yaml.safe_load(open("config/studio.yaml")) or {}).get(sys.argv[1], {}).get(sys.argv[2]); print("" if v is None else v)' "$1" "$2" 2>/dev/null || true
}
DEF_AUD="$(cfg jobs default_audience)"; DEF_AUD="${DEF_AUD:-Gen Z Việt Nam 18–25}"
DEF_DUR="$(cfg video default_duration_s)"; DEF_DUR="${DEF_DUR:-60}"

TOPIC="${1:-}"; AUD="${2:-}"; DUR="${3:-}"
if [ -z "$TOPIC" ]; then
  read -r -p "Chủ đề video: " TOPIC
  [ -n "$TOPIC" ] || { echo "Cần nhập chủ đề." >&2; exit 1; }
  [ -n "$AUD" ] || read -r -p "Đối tượng người xem [$DEF_AUD]: " AUD
  [ -n "$DUR" ] || read -r -p "Độ dài (giây) [$DEF_DUR]: " DUR
fi
AUD="${AUD:-$DEF_AUD}"; DUR="${DUR:-$DEF_DUR}"
case "$DUR" in ''|*[!0-9]*) echo "Độ dài phải là số giây, ví dụ 60" >&2; exit 1 ;; esac

uv run python -m services.orchestrator.job new "$TOPIC" --audience "$AUD" --duration "$DUR"
JOB="$(uv run python -c 'from services.orchestrator.job import next_job_id; print(f"{int(next_job_id()) - 1:04d}")')"
echo
uv run python -m services.orchestrator.job next "$JOB"
echo
echo "📣 Báo agent: \"làm tiếp job $JOB\" (agent hoàn thiện brief → research → proposal để duyệt)"
