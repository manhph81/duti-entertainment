# syntax=docker/dockerfile:1.7
# Duti Entertainment — one image for every Python service (ADR-0015).
#   docker build --target test .      → runs the test suite inside the image (CI)
#   docker build --target runtime .   → image pushed to Amazon ECR, run by ECS Fargate / docker compose
# The command is chosen by the ECS task definition / compose (e.g. `python -m services.bff.serve` after PLAN G2).
# GPU / MLX workers never run in this image: they stay native on the studio machine (ADR-0002, ADR-0014).
# `docker compose up` (ADR-0037) builds `studio` = the files of `runtime` (with the Expo web app exported by the `web`
# stage at /app/apps/app/dist) + Node, HyperFrames and headless Chrome for cartoon renders (ADR-0039), code copied last.
#   docker build --target studio .    → image of the compose stack on a studio machine

ARG PYTHON_IMAGE=python:3.11-slim-bookworm@sha256:ef56ae98435cc40d8a27020b0b32a9941515acd5840f0fba34858bb34dd362d1
ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.12@sha256:3af4716e991d6956a41e573eab705d0ee08500cd829ed30293eb8472f372c65a
ARG NODE_IMAGE=node:22-bookworm-slim@sha256:be979e5523c76fa4d5ca4ebd3099078f220aa47ec39c48ad5b5df9314debd6eb

FROM ${UV_IMAGE} AS uv

# ---- web: the Expo app exported for the web (= make app-web), so no machine needs Node / Expo (ADR-0037) -----------
# Every base image above is a multi-arch index: the same Dockerfile builds on amd64 (WSL2) and arm64 (Mac M1).
FROM ${NODE_IMAGE} AS web
ENV CI=1 EXPO_NO_TELEMETRY=1 NPM_CONFIG_UPDATE_NOTIFIER=false
WORKDIR /web
COPY apps/app/package.json apps/app/package-lock.json ./
# cache mounts (BuildKit): a changed lockfile downloads only what is new; never part of the image
RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund
COPY apps/app/ ./
RUN npm run export:web && test -f dist/index.html

# ---- base: OS packages + non-root user ------------------------------------------------------------------------------
FROM ${PYTHON_IMAGE} AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    VIRTUAL_ENV=/opt/venv \
    PATH=/opt/venv/bin:$PATH \
    DUTI_PROFILE=hosted \
    DUTI_CONTAINER=1 \
    STUDIO_DATA_DIR=/var/lib/duti/projects
# ffmpeg: edit / compose / video QA (media-cpu) · fonts-dejavu-core: Vietnamese glyphs for subtitles drawn by Pillow
# tini: PID 1 that forwards SIGTERM so Temporal workers stop cleanly within the ECS stopTimeout
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core tini ca-certificates \
 && rm -rf /var/lib/apt/lists/* \
 && groupadd --system --gid 10001 duti \
 && useradd --system --uid 10001 --gid duti --home-dir /nonexistent --shell /usr/sbin/nologin duti \
 && install -d -o 10001 -g 10001 /var/lib/duti /var/lib/duti-secrets /var/lib/duti-library
WORKDIR /app

# ---- deps: runtime dependencies only, cached on pyproject.toml + uv.lock --------------------------------------------
FROM base AS deps
COPY --from=uv /uv /bin/uv
ENV UV_PROJECT_ENVIRONMENT=/opt/venv UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --no-install-project

# ---- test: dev dependencies + the whole repo, runs the suite at build time -----------------------------------------
FROM deps AS test
# procps: ps — the tests of orphan / task / GPU process scans (services/orchestrator) run it, like the studio stage
RUN apt-get update \
 && apt-get install -y --no-install-recommends git make procps \
 && rm -rf /var/lib/apt/lists/*
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-install-project
COPY . .
# The image has no .git (see .dockerignore): the secret scan falls back to walking the files.
RUN uv run --frozen pytest -q && uv run --frozen python tools/secret_scan.py

# ---- runtime: what ECS runs -----------------------------------------------------------------------------------------
FROM base AS runtime
COPY --from=deps /opt/venv /opt/venv
# Code is owned by root and read-only for the service user; the container runs with a read-only root filesystem
# (ECS readonlyRootFilesystem) and writes only to /tmp. Artifacts go through ArtifactStore (R2), never the image.
COPY . /app
COPY --from=web /web/dist /app/apps/app/dist
USER 10001:10001
ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["python", "-c", "print('duti image: set the command in the ECS task definition / compose, e.g. python -m services.bff.serve (PLAN G2)')"]

# ---- anim: HyperFrames (version locked in tools/hyperframes) + its headless Chrome, for 2D cartoon renders (ADR-0039) --
FROM ${NODE_IMAGE} AS anim
ARG TARGETARCH
ENV CI=1 NPM_CONFIG_UPDATE_NOTIFIER=false HOME=/opt/hyperframes/home
WORKDIR /opt/hyperframes
COPY tools/hyperframes/package.json tools/hyperframes/package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund --cache /root/.npm
# Chrome for Testing has no linux/arm64 build (Docker on an Apple Silicon Mac): there the studio stage links Debian's
# chromium instead. /opt/hyperframes/chrome is the one fixed path both use (PRODUCER_HEADLESS_SHELL_PATH).
RUN if [ "$TARGETARCH" = "amd64" ]; then \
      ./node_modules/.bin/hyperframes browser ensure \
      && ch="$(find "$HOME/.cache/hyperframes" -type f -name chrome-headless-shell | sort | tail -n 1)" \
      && test -n "$ch" && ln -s "$ch" /opt/hyperframes/chrome; \
    fi \
 && chmod -R a+rX /opt/hyperframes
# ↑ the download is root's (HOME 0700): the app user (DUTI_UID) must read and run it

# ---- claude: Claude Code CLI for the engine claude in Docker (ADR-0039 GĐ4), version locked in tools/claude-code -------
# The npm package brings the native binary of this platform (optional dependency); login is NOT in the image: the
# person runs `claude` once in the container, the credentials stay in CLAUDE_CONFIG_DIR on the volume duti-data.
FROM ${NODE_IMAGE} AS claude
ENV CI=1 NPM_CONFIG_UPDATE_NOTIFIER=false
WORKDIR /opt/claude-code
COPY tools/claude-code/package.json tools/claude-code/package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund --cache /root/.npm \
 && ./node_modules/.bin/claude --version \
 && chmod -R a+rX /opt/claude-code

# ---- studio_deps: everything the compose image needs except the repo's code (ADR-0039) --------------------------------
# The code is copied last (stage studio), as in runtime: a code change rebuilds that one layer in seconds instead of the
# Chrome libraries, Node, HyperFrames, Claude Code and the dev venv below (they change only with their own lock files).
FROM base AS studio_deps
ARG TARGETARCH
# Chrome's system libraries (headless, no X server); chromium itself only where no headless shell exists (arm64)
# gcc / g++: media tools installed on first use (ADR-0040) include sdist-only packages, e.g. diffq for audio-separator
# espeak-ng: Kokoro's English G2P falls back to it for words outside its lexicon (ADR-0049); Kokoro itself installs on
# first use like VieNeu — into /app/models
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      libnss3 libnspr4 libatk1.0-0 libatk-bridge2.0-0 libatspi2.0-0 libcups2 libdrm2 libxkbcommon0 libxcomposite1 \
      libxdamage1 libxfixes3 libxrandr2 libgbm1 libpango-1.0-0 libcairo2 libasound2 libexpat1 libdbus-1-3 \
      fonts-noto-core \
      espeak-ng \
      gcc g++ libc6-dev \
      git \
      make procps \
      $( [ "$TARGETARCH" = "amd64" ] || echo chromium ) \
 && rm -rf /var/lib/apt/lists/*
COPY --from=anim /usr/local/bin/node /usr/local/bin/node
COPY --from=anim /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/npm
COPY --from=anim /opt/hyperframes /opt/hyperframes
COPY --from=claude /opt/claude-code /opt/claude-code
RUN ln -s /opt/claude-code/node_modules/.bin/claude /usr/local/bin/claude \
 && setpriv --reuid=10001 --regid=10001 --clear-groups test -x "$(readlink -f /usr/local/bin/claude)"
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
 && ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
 && { [ -e /opt/hyperframes/chrome ] || ln -s /usr/bin/chromium /opt/hyperframes/chrome; } \
 && node -e 'const [a,b]=process.versions.node.split(".").map(Number); process.exit(a>22||(a===22&&b>=19)?0:1)' \
 && real="$(readlink -f /opt/hyperframes/chrome)" \
 && { [ "$TARGETARCH" != "amd64" ] || ! ldd "$real" | grep "not found"; } \
 && /opt/hyperframes/node_modules/.bin/hyperframes --version \
 && setpriv --reuid=10001 --regid=10001 --clear-groups test -x "$real"
# uv: voices (VieNeu), Whisper, Demucs install themselves on first use, like on a machine (ADR-0040) — into /app/models,
# the volume duti-models; `uv run` never changes /opt/venv (read-only, synced at build): UV_NO_SYNC + UV_FROZEN
COPY --from=uv /uv /usr/local/bin/uv
# the runtime venv of `deps`, then the dev group on top (pytest …): the app's *Kiểm tra* task runs the Python suite in the
# container (ADR-0044) — only pyproject.toml + uv.lock here, so this layer stays cached while the code changes
COPY --from=deps /opt/venv /opt/venv
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv UV_PROJECT_ENVIRONMENT=/opt/venv UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never \
    uv sync --frozen --no-install-project
ENV DUTI_HF_DIR=/opt/hyperframes \
    PRODUCER_HEADLESS_SHELL_PATH=/opt/hyperframes/chrome \
    NPM_CONFIG_UPDATE_NOTIFIER=false \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_NO_SYNC=1 \
    UV_FROZEN=1 \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    UV_CACHE_DIR=/app/models/uv-cache \
    UV_PYTHON_INSTALL_DIR=/app/models/uv-python \
    HF_HOME=/app/models/hf-home \
    DISABLE_AUTOUPDATER=1

# ---- studio: what `docker compose up` runs on a studio machine = runtime's content + cartoon render (ADR-0039) --------
# The AWS image stays `runtime` (ADR-0015); only the compose stack builds this target. Same files as runtime (venv, code,
# Expo web app, tini), the code last: the web app changes only with apps/app, the code with every edit.
FROM studio_deps AS studio
COPY --from=web /web/dist /app/apps/app/dist
COPY . /app
ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["python", "-c", "print('duti image: set the command in compose, e.g. python -m services.bff.serve')"]
USER 10001:10001
