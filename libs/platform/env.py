"""Small helpers shared by tools: .env reading, HF cache setup, job paths, ffprobe."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from libs.platform import PROJECT_ROOT
from libs.platform.platform import data_dir

HF_CACHE = PROJECT_ROOT / "models" / "hf-cache"


def read_dotenv(path: Path | None = None) -> dict[str, str]:
    """Parse KEY=VALUE lines (no shell expansion). Missing file -> {}.

    DUTI_DOTENV=0 (tests/conftest.py): this machine's .env is never read — nor by a child process a test starts (a
    service process, ADR-0024 / 0025), which inherits the variable: a test must never hold the real LINE token."""
    if path is None and os.environ.get("DUTI_DOTENV") == "0":
        return {}
    path = path or PROJECT_ROOT / ".env"
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip("'\"")
    return values


def http_url(raw: str | None, default_port: int) -> str:
    """An address typed in .env → a full URL: "host.docker.internal" → "http://host.docker.internal:<port>";
    a scheme / port already there is kept; trailing "/" dropped; blank → ""."""
    text = (raw or "").strip().rstrip("/")
    if not text:
        return ""
    if "://" not in text:
        text = f"http://{text}"
    scheme, _, rest = text.partition("://")
    host, slash, path = rest.partition("/")
    if not re.search(r":\d+$", host) and not host.endswith("]"):
        host = f"{host}:{default_port}"
    return f"{scheme}://{host}{slash}{path}".rstrip("/")


def get_secret(name: str) -> str | None:
    """Read secret from env `NAME`, then file `NAME_FILE` (compose secrets / ECS), then `.env` (ADR-0015)."""
    val = os.environ.get(name)
    if val:
        return val
    file_path = os.environ.get(f"{name}_FILE", "").strip()
    if file_path:
        try:
            text = Path(file_path).read_text(encoding="utf-8").strip()
            if text:
                return text
        except OSError:
            pass
    return read_dotenv().get(name) or None


def setup_hf_cache() -> None:
    """Project-local HF cache with real files (onnxruntime rejects symlinked external data).

    Call before importing huggingface_hub / any model library.
    """
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS", "1")
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    os.environ.setdefault("HF_HUB_CACHE", str(HF_CACHE))
    token = get_secret("HF_TOKEN")
    if token:
        os.environ.setdefault("HF_TOKEN", token)


def job_path(job_id: str) -> Path:
    path = data_dir() / job_id
    if not path.is_dir():
        raise SystemExit(f"Job {job_id!r} not found at {path}")
    return path


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def frame_rate(text: str) -> float | None:
    """ffprobe r_frame_rate '30/1' → 30.0, '30000/1001' → 29.97; '0/0' or junk → None."""
    num, _, den = (text or "").partition("/")
    try:
        value = float(num) / float(den or 1)
    except (ValueError, ZeroDivisionError):
        return None
    return round(value, 3) if value > 0 else None


def loudness(f: Path) -> float | None:
    """Integrated loudness (LUFS, EBU R128) of a file's sound, None when it cannot be measured.
    (AI-film-studio studio/tools/beat.py, word for word; services/beat/beat.py re-exports it.)"""
    out = subprocess.run(["ffmpeg", "-nostats", "-i", str(f), "-map", "0:a:0", "-af", "ebur128", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    m = re.findall(r"^\s+I:\s+(-?[\d.]+) LUFS", out, re.M)
    return float(m[-1]) if m else None


def ffprobe(path: Path) -> dict:
    """Return {'duration': s, 'width', 'height', 'fps', 'sample_rate'} where present."""
    exe = shutil.which("ffprobe")
    if not exe:
        raise SystemExit("ffprobe not found — run ./scripts/tts_test.sh --check-only first")
    out = subprocess.run(
        [exe, "-v", "error", "-show_entries",
         "format=duration:stream=codec_type,width,height,r_frame_rate,sample_rate", "-of", "json", str(path)],
        capture_output=True, text=True, check=True,
    )
    data = json.loads(out.stdout)
    info: dict = {}
    if "format" in data and "duration" in data["format"]:
        info["duration"] = round(float(data["format"]["duration"]), 3)
    for stream in data.get("streams", []):
        if stream.get("codec_type") == "video" and "width" in stream:
            info["width"], info["height"] = stream["width"], stream["height"]
            fps = frame_rate(stream.get("r_frame_rate", ""))
            if fps:
                info["fps"] = fps
        if stream.get("codec_type") == "audio" and "sample_rate" in stream:
            info["sample_rate"] = int(stream["sample_rate"])
    return info
