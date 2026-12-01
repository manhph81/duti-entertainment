"""Read side of a job's background-music licence (ADR-0018): assets/music/licence.json, else the library track's
<track>.licence.json, + the checklist line that shows it.

  {"kind": "ai", "tool": "ACE-Step 1.5"}  ·  {"kind": "licensed", "author": "…", "licence": "CC BY 4.0", "url": "…"}

Moved word for word from services/media/music_licence.py (AI-film-studio studio/music_licence.py), which re-exports
these names and keeps validating / saving a licence. qa (caption checklist) and publish (preflight) read it here.
"""

from __future__ import annotations

import json
from pathlib import Path

FILE = "licence.json"


def _library() -> Path:
    from libs.contracts.music_library import library_dir
    return library_dir()


def _read(f: Path) -> dict | None:
    try:
        data = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else None
    except ValueError:
        return None
    return data if isinstance(data, dict) and data.get("kind") in ("ai", "licensed") else None


def _side(name: str) -> Path:
    return _library() / f"{Path(name).stem}.{FILE}"


def get(job_dir: Path, name: str | None) -> dict | None:
    return _read(job_dir / "assets" / "music" / FILE) or (_read(_side(name)) if name else None)


def hint(name: str | None) -> str:
    if not name:
        return ""
    note = _library() / f"{Path(name).stem}.txt"
    return note.read_text(encoding="utf-8").strip()[:600] if note.is_file() else ""


def suggests_ai(name: str | None) -> bool:
    text = f"{name or ''} {hint(name)}".lower()
    return any(k in text for k in ("ace-step", "acestep", "tạo bằng ai", "do ai tạo", "(ai", "ai-generated"))


def line(lic: dict, name: str | None) -> str:
    track = f"“{name}”" if name else "có sẵn"
    if lic["kind"] == "ai":
        return f"- [ ] Nhạc nền: nhạc {track} do AI tạo ({lic['tool']}) — không cần giấy phép, đã gồm trong nhãn AI."
    url = f" ({lic['url']})" if lic.get("url") else ""
    return f"- [ ] Nhạc nền: nhạc {track} — tác giả: {lic['author']} · giấy phép: {lic['licence']}{url} (đã được phép dùng)."


# moved from services.media.music_licence (ADR-0018)
class LicenceError(ValueError):
    """Bad input — shown as-is."""
