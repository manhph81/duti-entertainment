"""Fail when a file that git would track looks like it holds a secret (Harness tier 3, AGENTS.md rule 8).

Scans tracked + untracked-not-ignored files. Never prints the matched value, only file:line and the rule name.
Usage: python tools/secret_scan.py [root]
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

RULES = {
    "private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "anthropic key": re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}"),
    "openai-style key": re.compile(r"\bsk-[A-Za-z0-9]{32,}"),
    "google api key": re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    "google oauth secret": re.compile(r"\bGOCSPX-[0-9A-Za-z_-]{20,}"),
    "github token": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b"),
    "huggingface token": re.compile(r"\bhf_[A-Za-z0-9]{30,}\b"),
    "facebook token": re.compile(r"\bEAA[A-Za-z0-9]{60,}"),
    "password in url": re.compile(r"\b[a-z][a-z0-9+.-]*://[^/\s:@]+:[^@\s/]{4,}@"),   # user + password inside a connection URL
    # KEY=value in env-style files: any non-empty value for a secret-looking name
    "env secret value": re.compile(r"^(?:[A-Z0-9_]*(?:SECRET|TOKEN|PASSWORD|_KEY))[ \t]*=[ \t]*['\"]?[^\s'\"#]{8,}", re.M),
}
SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".mp3", ".mp4", ".wav", ".zip", ".safetensors", ".lock"}


# Used only when `root` is not a git checkout (e.g. inside the Docker `test` stage, which has no .git).
WALK_SKIP_DIRS = {".git", ".venv", "node_modules", "projects", "models", ".pytest_cache", "__pycache__", ".compose",
                  ".temporal", ".cache", "dist", ".terraform"}


def _is_env_file(name: str) -> bool:
    return (name == ".env" or name.startswith(".env.")) and name != ".env.example"


def files(root: Path) -> list[Path]:
    """Files git would track (tracked + untracked-not-ignored); without git, every file outside WALK_SKIP_DIRS."""
    res = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"],
                         cwd=root, capture_output=True, text=True)
    inside = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=root, capture_output=True, text=True)
    if res.returncode == 0 and inside.returncode == 0:
        return [root / p for p in res.stdout.splitlines() if p]
    out = []
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).parts
        if any(part in WALK_SKIP_DIRS for part in rel[:-1]) or not path.is_file() or _is_env_file(path.name):
            continue
        out.append(path)
    return out


def scan(root: Path) -> list[str]:
    hits = []
    for path in files(root):
        if path.suffix.lower() in SKIP_SUFFIXES or not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for name, rule in RULES.items():
            for m in rule.finditer(text):
                line = text.count("\n", 0, m.start()) + 1
                hits.append(f"{path.relative_to(root)}:{line}: {name}")
    return hits


def main(argv: list[str]) -> int:
    root = Path(argv[0]) if argv else Path(__file__).resolve().parents[1]
    hits = scan(root)
    for h in hits:
        print(h)
    print(f"secret scan: {len(hits)} finding(s)")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
