#!/usr/bin/env bash
# Vercel build of the studio UI (deploy/vercel-ui/vercel.json "buildCommand"): ui/ → public/ui (the output directory).
#   - Git import on vercel.com, Root Directory = projects/AI-film-studio/deploy/vercel-ui: takes ../../ui from the repo
#     (Vercel → Settings → "Include files outside the root directory" on; game voice mp3s are not in git → browser voice)
#   - ./scripts/ui_deploy.sh (CLI): dist/studio-ui/ui is there already
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
SRC=ui
[ -d "$SRC" ] || SRC=../../ui
[ -f "$SRC/index.html" ] || { echo "Không thấy ui/index.html (cần ../../ui hoặc ./ui)" >&2; exit 1; }
rm -rf public
mkdir -p public
cp -R "$SRC" public/ui
# game Duti Paint (apps/game, ADR-0007): vẫn ở /ui/duti_pain.html (CLI: ui_deploy.sh đã chép vào ui/)
[ -d ../../apps/game ] && cp -R ../../apps/game/. public/ui/
echo "UI → public/ui ($(du -sh public | cut -f1))"
