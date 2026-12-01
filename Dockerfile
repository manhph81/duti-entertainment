# syntax=docker/dockerfile:1.7
# Duti Entertainment — one image for every Python service (ADR-0015).
#   docker build --target test .      → runs the test suite inside the image (CI)
#   docker build --target runtime .   → image pushed to Amazon ECR, run by ECS Fargate / docker compose
# The command is chosen by the ECS task definition / compose (e.g. `python -m services.bff` after PLAN G2).
# GPU / MLX workers never run in this image: they stay native on the studio machine (ADR-0002, ADR-0014).

ARG PYTHON_IMAGE=python:3.11-slim-bookworm@sha256:ef56ae98435cc40d8a27020b0b32a9941515acd5840f0fba34858bb34dd362d1
ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.12@sha256:3af4716e991d6956a41e573eab705d0ee08500cd829ed30293eb8472f372c65a

FROM ${UV_IMAGE} AS uv

# ---- base: OS packages + non-root user ------------------------------------------------------------------------------
FROM ${PYTHON_IMAGE} AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    VIRTUAL_ENV=/opt/venv \
    PATH=/opt/venv/bin:$PATH \
    DUTI_PROFILE=hosted \
    STUDIO_DATA_DIR=/var/lib/duti/projects
# ffmpeg: edit / compose / video QA (media-cpu) · fonts-dejavu-core: Vietnamese glyphs for subtitles drawn by Pillow
# tini: PID 1 that forwards SIGTERM so Temporal workers stop cleanly within the ECS stopTimeout
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core tini ca-certificates \
 && rm -rf /var/lib/apt/lists/* \
 && groupadd --system --gid 10001 duti \
 && useradd --system --uid 10001 --gid duti --home-dir /nonexistent --shell /usr/sbin/nologin duti \
 && install -d -o 10001 -g 10001 /var/lib/duti
WORKDIR /app

# ---- deps: runtime dependencies only, cached on pyproject.toml + uv.lock --------------------------------------------
FROM base AS deps
COPY --from=uv /uv /bin/uv
ENV UV_PROJECT_ENVIRONMENT=/opt/venv UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# ---- test: dev dependencies + the whole repo, runs the suite at build time -----------------------------------------
FROM deps AS test
RUN apt-get update \
 && apt-get install -y --no-install-recommends git make \
 && rm -rf /var/lib/apt/lists/*
RUN uv sync --frozen --no-install-project
COPY . .
# The image has no .git (see .dockerignore): the secret scan falls back to walking the files.
RUN uv run --frozen pytest -q && uv run --frozen python tools/secret_scan.py

# ---- runtime: what ECS runs -----------------------------------------------------------------------------------------
FROM base AS runtime
COPY --from=deps /opt/venv /opt/venv
# Code is owned by root and read-only for the service user; the container runs with a read-only root filesystem
# (ECS readonlyRootFilesystem) and writes only to /tmp. Artifacts go through ArtifactStore (R2), never the image.
COPY . /app
USER 10001:10001
ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["python", "-c", "print('duti image: set the command in the ECS task definition / compose, e.g. python -m services.bff (PLAN G2)')"]
