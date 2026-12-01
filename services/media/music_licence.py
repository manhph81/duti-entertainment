"""Licence of a job's background music when it is a file (not made by the studio) — the "Checklist trước khi đăng" asks
for it and posting is blocked until it is filled (services/publish/preflight.py, BLANK).

  {"kind": "ai", "tool": "ACE-Step 1.5"}                                — made by AI (by the person, outside this job)
  {"kind": "licensed", "author": "…", "licence": "CC BY 4.0", "url": "https://…"}   — someone else's, with permission

Stored for the job in assets/music/licence.json, and next to the library track as <track>.licence.json so every
later job using the same track gets it filled (services/qa/captions.checklist_block reads both).

  get(job_dir, name)     the licence of this job's music (job first, then the library track) or None
  line(lic, name)        the checklist line, filled
  hint(name)             what the library note of the track says (to suggest "AI" in the UI), or ""
  save(job, lic)         validate → write job + library sidecar, replace the blank line in captions.md
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from libs.platform.platform import data_dir

BLANK_RE = re.compile(r"^(\s*[-*]\s*\[[ xX]\]\s*)Nhạc nền:.*______.*$", re.M)
# Read side (get / hint / suggests_ai / line): libs since ADR-0018 — qa and publish read it too.
from libs.contracts.music_licence import FILE, _library, _read, _side, get, hint, line, suggests_ai  # noqa: E402,F401


from libs.contracts.music_licence import LicenceError  # noqa: F401 (moved, ADR-0018)


def check(lic: dict) -> dict:
    kind = lic.get("kind")
    clean = lambda k, n=200: str(lic.get(k) or "").strip()[:n]       # noqa: E731
    if kind == "ai":
        return {"kind": "ai", "tool": clean("tool", 80) or "AI"}
    if kind == "licensed":
        out = {"kind": "licensed", "author": clean("author"), "licence": clean("licence"), "url": clean("url", 500)}
        if not out["author"] or not out["licence"]:
            raise LicenceError("Cần điền tác giả và giấy phép (vd: CC BY 4.0, Pixabay License, mua bản quyền…)")
        if out["url"] and not out["url"].startswith(("http://", "https://")):
            raise LicenceError("Link giấy phép phải bắt đầu bằng http:// hoặc https://")
        return out
    raise LicenceError("kind là ai hoặc licensed")


def _patch_captions(folder: Path, text: str) -> bool:
    f = folder / "captions.md"
    if not f.is_file():
        return False
    md = f.read_text(encoding="utf-8")
    new = BLANK_RE.sub(lambda _m: text, md, count=1)
    if new != md:
        f.write_text(new, encoding="utf-8")
    return new != md


def save(job: str, lic: dict) -> dict:
    """→ {licence, line, patched: [folders whose captions.md changed]}. Writes the job folder AND the release being
    posted (releases/v<n>/ while a draft is open) — the licence is a fact about the track, not an edit of the video."""
    from libs.contracts.drafts import source                  # which folder gets posted: read side (ADR-0018)
    lic = check(lic)
    jdir = data_dir() / job
    choice = _read_choice(jdir)
    name = choice.get("name") or Path(str(choice.get("src") or "")).name or None
    if choice.get("source") not in ("file", None) or not name:
        raise LicenceError("Nhạc của job này không phải file có sẵn — không cần giấy phép")
    folders = [jdir]
    _v, rel = source(job)
    if rel != jdir:
        folders.append(rel)
    text = line(lic, name)
    patched = []
    for folder in folders:
        out = folder / "assets" / "music" / FILE
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(lic, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if _patch_captions(folder, text):
            patched.append(str(folder.relative_to(data_dir())))
    lib = _library()
    if (lib / name).is_file():
        _side(name).write_text(json.dumps(lic, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"licence": lic, "line": text, "patched": patched}


def _read_choice(jdir: Path) -> dict:
    try:
        return json.loads((jdir / "assets" / "music" / "choice.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
