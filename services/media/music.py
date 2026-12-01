"""Background music with ACE-Step 1.5 (local, instrumental).

  python -m services.media.music 0001 [--force] [--caption "..."]

First run clones ACE-Step-1.5 into models/ACE-Step-1.5 and installs it with its own
`uv sync` (large: PyTorch + weights). Then runs its CLI with a TOML config.
Skip generation by dropping your own royalty-free file at assets/music/music.(wav|mp3).
Output: assets/music/music.wav
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import time
from pathlib import Path

from libs.platform import PROJECT_ROOT
from libs.platform.env import job_path, load_json, save_json, setup_hf_cache

REPO_URL = "https://github.com/ace-step/ACE-Step-1.5.git"
REPO_DIR = PROJECT_ROOT / "models" / "ACE-Step-1.5"
DEFAULT_CAPTION = ("lo-fi chillhop instrumental, soft piano and warm electric bass, gentle vinyl crackle, "
                   "relaxed late-night mood, steady 80 bpm, no vocals, background music for narration")


def _toml_str(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _clean_env() -> dict[str, str]:
    """ACE-Step has its own venv; don't leak this project's VIRTUAL_ENV into it — nor the Docker image's uv settings for
    the app's own read-only /opt/venv (UV_PROJECT_ENVIRONMENT, UV_NO_SYNC, UV_FROZEN, UV_PYTHON_DOWNLOADS — ADR-0040):
    `uv sync` in models/ACE-Step-1.5 must build ITS venv there, with the Python its project asks for (ADR-0039 GĐ4)."""
    drop = {"VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT", "UV_NO_SYNC", "UV_FROZEN", "UV_PYTHON_DOWNLOADS"}
    return {k: v for k, v in os.environ.items() if k not in drop}


def ensure_repo() -> None:
    if not (REPO_DIR / "cli.py").is_file():
        git = shutil.which("git") or "git"
        print(f"  ⤓ Clone {REPO_URL} → {REPO_DIR}")
        REPO_DIR.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([git, "clone", "--depth", "1", REPO_URL, str(REPO_DIR)], check=True)
    uv = shutil.which("uv") or "uv"
    print("  ⤓ uv sync trong ACE-Step (lần đầu tải PyTorch, có thể lâu)…", flush=True)
    subprocess.run([uv, "sync"], cwd=REPO_DIR, env=_clean_env(), check=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("job_id")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--caption", default=DEFAULT_CAPTION)
    args = ap.parse_args(argv)

    setup_hf_cache()
    job = job_path(args.job_id)
    out_dir = job / "assets" / "music"
    out_dir.mkdir(parents=True, exist_ok=True)
    existing = [p for p in (out_dir / "music.wav", out_dir / "music.mp3") if p.is_file()]
    if existing and not args.force:
        print(f"  ↷ Đã có nhạc {existing[0].name} → giữ nguyên, không gọi AI (dùng --force để AI tạo bài mới)")
        return 0

    duration = int(round(load_json(job / "script.json")["duration_s"])) + 3
    ensure_repo()
    gen_dir = out_dir / "acestep_out"
    gen_dir.mkdir(exist_ok=True)
    cfg = out_dir / "acestep.toml"
    cfg.write_text("\n".join([
        f"caption = {_toml_str(args.caption)}",
        "instrumental = true",
        f"duration = {duration}",
        'config_path = "acestep-v15-turbo"',
        "thinking = false",
        "batch_size = 1",
        "seed = 42",
        'audio_format = "wav"',
        f"save_dir = {_toml_str(str(gen_dir))}",
    ]) + "\n", encoding="utf-8")

    uv = shutil.which("uv") or "uv"
    print(f"▶ ACE-Step: {duration}s nhạc nền…", flush=True)
    t0 = time.perf_counter()
    subprocess.run([uv, "run", "python", "cli.py", "-c", str(cfg)], cwd=REPO_DIR, env=_clean_env(), check=True)
    elapsed = round(time.perf_counter() - t0, 1)

    wavs = sorted(gen_dir.rglob("*.wav"), key=lambda p: p.stat().st_mtime)
    if not wavs:
        raise SystemExit(f"ACE-Step chạy xong nhưng không thấy file .wav trong {gen_dir}")
    shutil.copy2(wavs[-1], out_dir / "music.wav")
    save_json(out_dir / "music.json", {"tool": "ACE-Step 1.5 turbo", "caption": args.caption,
                                       "duration_s": duration, "elapsed_s": elapsed, "source": str(wavs[-1].name)})
    print(f"✅ Nhạc nền xong sau {elapsed}s → assets/music/music.wav")
    return 0


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("music", main))
