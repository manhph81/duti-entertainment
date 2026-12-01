#!/usr/bin/env bash
# Giọng đọc cho game Duti Paint (ui/duti_pain.html) bằng TTS của studio (VieNeu, giọng tts.voice) — macOS + WSL2.
#
#   ./scripts/game_voice.sh                      # đọc các câu chưa có (lần đầu: ~108 câu, vài phút)
#   ./scripts/game_voice.sh --voice "Mai Anh"    # giọng khác (đọc lại mọi câu)
#   ./scripts/game_voice.sh --force              # đọc lại tất cả
#   ./scripts/game_voice.sh --list               # chỉ in các câu game đọc
#
# Kết quả: ui/games/duti_pain/voice/*.mp3 + manifest.js — tải lại tab game là nghe giọng mới.
# Câu đọc sai: ghi cách đọc vào ui/games/duti_pain/voice/say.json rồi chạy lại (services/media/game_voice.py).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT/scripts/lib/env.sh"
studio_env_check
cd "$ROOT"
unset VIRTUAL_ENV
uv run --with "$VIENEU_PKG" --with soundfile python -m services.media.game_voice "$@"
