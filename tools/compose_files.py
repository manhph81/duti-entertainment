"""`make compose-up`: which compose files / profiles this machine needs (ADR-0044) — printed as docker compose arguments.

- NVIDIA card (`nvidia-smi -L` answers) → `-f compose.gpu.yaml` (AI images / music / LoRA on the card).
- local-ai-agent checked out (<DUTI_LOCAL_AGENT_DIR or ~/local-ai-agent>/.logs exists) → `-f compose.localai.yaml` (its
  token file, read-only). Never added when the folder is missing: Docker would make it as root on the machine.
- Claude Code logged in on the machine (<DUTI_CLAUDE_HOST_DIR or ~/.claude>/.credentials.json exists) →
  `-f compose.claude.yaml` (same login in the containers, ADR-0066). macOS keeps it in the Keychain: no file, not added.
- Docker Engine installed natively in WSL / Linux (not Docker Desktop) → `--profile local-ai-bridge`, so containers reach
  local-ai-agent / Ollama that listen on 127.0.0.1 of the machine.

COMPOSE_FILE / COMPOSE_PROFILES set in the environment or .env win: nothing is printed for that part (the owner chose).
Only key names of .env are read for that, and the values of DUTI_LOCAL_AGENT_DIR / DUTI_CLAUDE_HOST_DIR (folders) — never a secret.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:                   # run as `uv run python tools/compose_files.py` (Makefile)
    sys.path.insert(0, str(ROOT))

from libs.platform.platform import linux_kernel  # noqa: E402 (platform differences live in libs/platform)


def env_file(path: Path = ROOT / ".env") -> dict[str, str]:
    """KEY=value lines of .env for the few keys this tool reads (COMPOSE_FILE, COMPOSE_PROFILES, the two folders)."""
    keep = {"COMPOSE_FILE", "COMPOSE_PROFILES", "DUTI_LOCAL_AGENT_DIR", "DUTI_CLAUDE_HOST_DIR"}
    out: dict[str, str] = {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    for line in lines:
        key, sep, value = line.strip().partition("=")
        key = key.removeprefix("export ").strip()
        if sep and key in keep:
            out[key] = value.strip().strip("'\"")
    return out


def _setting(name: str, dotenv: dict[str, str]) -> str:
    return (os.environ.get(name) or dotenv.get(name) or "").strip()


def has_nvidia() -> bool:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return False
    try:
        r = subprocess.run([exe, "-L"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0 and "GPU" in r.stdout


def docker_desktop() -> bool:
    """Docker Desktop (Windows / Mac) reaches the machine's 127.0.0.1 by itself; unknown → assume it does."""
    exe = shutil.which("docker")
    if not exe:
        return True
    try:
        r = subprocess.run([exe, "info", "--format", "{{.OperatingSystem}}"], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return True
    return r.returncode != 0 or "Docker Desktop" in r.stdout


def _folder(name: str, default: str, dotenv: dict[str, str]) -> Path:
    base = Path(_setting(name, dotenv) or default).expanduser()
    return base if base.is_absolute() else ROOT / base


def agent_logs(dotenv: dict[str, str]) -> Path:
    return _folder("DUTI_LOCAL_AGENT_DIR", "~/local-ai-agent", dotenv) / ".logs"


def claude_login(dotenv: dict[str, str]) -> Path:
    """The login file of the machine's Claude Code — only looked for, never read."""
    return _folder("DUTI_CLAUDE_HOST_DIR", "~/.claude", dotenv) / ".credentials.json"


def args(dotenv: dict[str, str] | None = None, *, nvidia=has_nvidia, desktop=docker_desktop, platform: str | None = None) -> list[str]:
    """platform: a sys.platform-style name ("linux", "darwin") for tests; None = this machine (libs/platform)."""
    dotenv = env_file() if dotenv is None else dotenv
    linux = platform.startswith("linux") if platform is not None else linux_kernel()
    out: list[str] = []
    if not _setting("COMPOSE_FILE", dotenv):
        out += ["-f", "compose.yaml"]
        if nvidia():
            out += ["-f", "compose.gpu.yaml"]
        if agent_logs(dotenv).is_dir():
            out += ["-f", "compose.localai.yaml"]
        if claude_login(dotenv).is_file():
            out += ["-f", "compose.claude.yaml"]
    if not _setting("COMPOSE_PROFILES", dotenv) and linux and not desktop():
        out += ["--profile", "local-ai-bridge"]
    return out


if __name__ == "__main__":
    print(" ".join(args()))
