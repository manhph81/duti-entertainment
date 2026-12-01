"""Background music with ACE-Step 1.5 (local, instrumental).

  python -m services.media.music 0001 [--force] [--caption "..."]
  python -m services.media.music --library <name> --caption "..." [--seconds 90] [--seed N]   # a track for library/music/

First run clones ACE-Step-1.5 into models/ACE-Step-1.5 and installs it with its own
`uv sync` (large: PyTorch + weights). Then runs its CLI with a TOML config.
Skip generation by dropping your own royalty-free file at assets/music/music.(wav|mp3).
Output: assets/music/music.wav
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import time
import zlib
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


def generate(caption: str, duration: int, out_dir: Path, seed: int = 42) -> tuple[Path, float]:
    """One instrumental ACE-Step track of `duration` s → (the newest .wav it wrote under out_dir/acestep_out, seconds)."""
    ensure_repo()
    gen_dir = out_dir / "acestep_out"
    gen_dir.mkdir(parents=True, exist_ok=True)
    cfg = out_dir / "acestep.toml"
    cfg.write_text("\n".join([
        f"caption = {_toml_str(caption)}",
        "instrumental = true",
        f"duration = {duration}",
        'config_path = "acestep-v15-turbo"',
        "thinking = false",
        "batch_size = 1",
        f"seed = {int(seed)}",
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
    return wavs[-1], elapsed


LIBRARY_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{1,60}$")
LIBRARY_LICENCE = {"kind": "ai", "tool": "ACE-Step 1.5"}       # what captions.ai_parts reads (as the first library track)


def library_track(name: str, caption: str, seconds: int = 90, seed: int | None = None, force: bool = False) -> Path:
    """A track for the common library: <library>/<name>_acestep-ai.wav + .licence.json + .txt (credit line), like
    the first one. Never overwrites a track without force. The generator's own files stay in <library>/.acestep/."""
    from libs.contracts.music_library import library_dir
    if not LIBRARY_NAME.match(name):
        raise SystemExit(f"Tên bài {name!r}: chữ thường không dấu, số, gạch ngang (vd vui-nhon-ukulele)")
    if not 20 <= seconds <= 240:
        raise SystemExit("--seconds 20–240")
    lib = library_dir()
    out = lib / f"{name}_acestep-ai.wav"
    if out.exists() and not force:
        raise SystemExit(f"Đã có {out.name} — đặt tên khác hoặc --force")
    work = lib / ".acestep" / name
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    wav, elapsed = generate(caption, seconds, work, seed if seed is not None else zlib.crc32(name.encode()) % 100000)
    shutil.copy2(wav, out)
    save_json(out.with_suffix(".licence.json"), LIBRARY_LICENCE)
    out.with_suffix(".txt").write_text("ACE-Step 1.5", encoding="utf-8")
    save_json(work / "music.json", {"tool": "ACE-Step 1.5 turbo", "caption": caption, "duration_s": seconds, "elapsed_s": elapsed})
    print(f"✅ Bài mới trong thư viện sau {elapsed}s → {out}")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("job_id", nargs="?")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--caption", default=DEFAULT_CAPTION)
    ap.add_argument("--library", metavar="NAME", help="tạo 1 bài cho thư viện nhạc chung (không cần job)")
    ap.add_argument("--seconds", type=int, default=90, help="độ dài bài thư viện (20–240 s)")
    ap.add_argument("--seed", type=int)
    args = ap.parse_args(argv)
    setup_hf_cache()
    if args.library:
        library_track(args.library, args.caption, args.seconds, args.seed, args.force)
        return 0
    if not args.job_id:
        ap.error("cần <job_id> hoặc --library <tên>")

    job = job_path(args.job_id)
    out_dir = job / "assets" / "music"
    out_dir.mkdir(parents=True, exist_ok=True)
    existing = [p for p in (out_dir / "music.wav", out_dir / "music.mp3") if p.is_file()]
    if existing and not args.force:
        print(f"  ↷ Đã có nhạc {existing[0].name} → giữ nguyên, không gọi AI (dùng --force để AI tạo bài mới)")
        return 0

    duration = int(round(load_json(job / "script.json")["duration_s"])) + 3
    wav, elapsed = generate(args.caption, duration, out_dir)
    shutil.copy2(wav, out_dir / "music.wav")
    save_json(out_dir / "music.json", {"tool": "ACE-Step 1.5 turbo", "caption": args.caption,
                                       "duration_s": duration, "elapsed_s": elapsed, "source": str(wav.name)})
    print(f"✅ Nhạc nền xong sau {elapsed}s → assets/music/music.wav")
    return 0


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("music", main))
