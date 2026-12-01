#!/usr/bin/env bash
# Làm từng stage sáng tạo bằng model local (local-ai-agent/chat.sh), KHÔNG qua LINE.
#
#   ./scripts/stage.sh run <job> [stage]            # stage sáng tạo kế tiếp (intake → research → proposal → script → scene_plan → package)
#   ./scripts/stage.sh run <job> script --feedback "hook mạnh hơn"   # làm lại stage kèm góp ý
#   ./scripts/stage.sh run <job> --auto             # stage có cổng duyệt: tự duyệt nếu QA đạt
#   ./scripts/stage.sh run <job> research --reuse-log   # đọc lại câu trả lời đã lưu (line/local_<stage>.log), không gọi model
#   ./scripts/stage.sh approve <job> [--angle a2]   # duyệt stage đang chờ (proposal: chọn góc a1|a2|a3)
#   ./scripts/stage.sh character <job> library/characters/an-kinh-den   # mọi cảnh có người dùng nhân vật này
#
# Cần Ollama đang chạy (cd ~/local-ai-agent && bash run.sh). assets/render là script riêng: ./scripts/assets.sh, ./scripts/render.sh.
# Log câu trả lời gốc của model: projects/<job>/line/local_<stage>.log. Xem bước tiếp: ./scripts/job.sh <job>
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
case "${1:-}" in ""|-h|--help) sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;; esac
cd "$ROOT"
unset VIRTUAL_ENV
export PATH="$HOME/.local/bin:$PATH"
exec uv run python -m services.creative.stage_cli "$@"
