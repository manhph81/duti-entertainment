"""Sound effects at the cuts: a whoosh between sections, a soft swish between scenes, a pop when a number card appears.

  uv run python -m services.media.sfx --make        # (re)make the built-in sounds in library/sfx/_builtin/
  uv run python -m services.media.sfx --list        # which file each kind uses

The built-in sounds are MADE here by ffmpeg (noise + filters, a short tone) — no download, no licence to track:
they belong to the studio (treat as CC0). To use your own (e.g. Kenney CC0 packs), drop `whoosh.*` / `swish.*` /
`pop.*` (wav · mp3 · ogg · m4a) into library/sfx/ — a file there wins over the built-in one. Only use sounds whose
licence allows it (CC0 is simplest: no credit needed).

edit.py places them (plan()) → edit_decisions.json "sfx" [{kind, file, start_s, gain_db}]; the files are copied into
projects/<job>/assets/sfx/ so a job renders the same later; compose.py mixes them under the voice. config `sfx.*`.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
from pathlib import Path

import yaml

from libs.platform import PROJECT_ROOT

LIB = PROJECT_ROOT / "library" / "sfx"
BUILTIN = LIB / "_builtin"
EXT = (".wav", ".mp3", ".ogg", ".m4a", ".flac")
KINDS = ("whoosh", "swish", "pop")

# ffmpeg lavfi recipes (48 kHz stereo); seeds fixed → the same file on every machine
RECIPES = {
    "whoosh": "anoisesrc=d=0.55:c=pink:r=48000:a=0.5:seed=7,highpass=f=350,lowpass=f=4500,"
              "afade=t=in:d=0.32:curve=exp,afade=t=out:st=0.32:d=0.23,aformat=channel_layouts=stereo",
    "swish": "anoisesrc=d=0.3:c=white:r=48000:a=0.3:seed=3,highpass=f=2200,lowpass=f=9000,"
             "afade=t=in:d=0.12,afade=t=out:st=0.12:d=0.18:curve=exp,aformat=channel_layouts=stereo",
    "pop": "sine=f=720:d=0.14:r=48000,afade=t=in:d=0.004,afade=t=out:st=0.01:d=0.13:curve=exp,aformat=channel_layouts=stereo",
}
# where the sound's peak sits — the file starts this much BEFORE the cut so the peak lands on it
LEAD_S = {"whoosh": 0.3, "swish": 0.12, "pop": 0.0}
DEFAULTS = {"enabled": True, "section_cuts": True, "scene_cuts": True, "cards": True, "min_gap_s": 0.8,
            "gain_db": {"whoosh": -20.0, "swish": -26.0, "pop": -16.0}}


def cfg() -> dict:
    try:
        c = (yaml.safe_load((PROJECT_ROOT / "config" / "studio.yaml").read_text(encoding="utf-8")) or {}).get("sfx") or {}
    except OSError:
        c = {}
    out = {**DEFAULTS, **{k: v for k, v in c.items() if k != "gain_db"}}
    out["gain_db"] = {**DEFAULTS["gain_db"], **(c.get("gain_db") or {})}
    return out


def make_builtin(force: bool = False) -> dict[str, Path]:
    ff = shutil.which("ffmpeg")
    if not ff:
        raise SystemExit("ffmpeg not found")
    BUILTIN.mkdir(parents=True, exist_ok=True)
    out = {}
    for kind, recipe in RECIPES.items():
        f = BUILTIN / f"{kind}.wav"
        if force or not f.is_file():
            subprocess.run([ff, "-v", "error", "-y", "-f", "lavfi", "-i", recipe, str(f)], check=True)
        out[kind] = f
    return out


def source(kind: str) -> Path:
    """library/sfx/<kind>.* (yours) > library/sfx/_builtin/<kind>.wav (made on first use)."""
    mine = next((p for p in sorted(LIB.glob(f"{kind}.*")) if p.suffix.lower() in EXT), None) if LIB.is_dir() else None
    return mine or make_builtin()[kind]


def plan(clips: list[dict], section_of: dict[str, str], total_s: float, c: dict | None = None) -> list[dict]:
    """Where the sounds go: [{kind, at_s (the cut), start_s, gain_db}] — at most one per cut, never closer than min_gap_s."""
    c = c or cfg()
    if not c.get("enabled", True):
        return []
    out: list[dict] = []
    for prev, cur in zip(clips, clips[1:]):
        t = cur["start_s"]
        if cur.get("visual_type") == "text_card" and c.get("cards", True):
            kind = "pop"
        elif section_of.get(cur["scene_id"]) != section_of.get(prev["scene_id"]):
            kind = "whoosh" if c.get("section_cuts", True) else None
        else:
            kind = "swish" if c.get("scene_cuts", True) else None
        if not kind:
            continue
        start = round(t - LEAD_S[kind], 3)
        if start < 0 or t >= total_s - 0.3:
            continue
        if out and t - out[-1]["at_s"] < float(c.get("min_gap_s", 0.8)):
            if kind == "pop" and out[-1]["kind"] != "pop":     # the number card matters more than the cut before it
                out.pop()
            else:
                continue
        out.append({"kind": kind, "at_s": round(t, 3), "start_s": start, "gain_db": float(c["gain_db"][kind])})
    return out


def place(job: Path, events: list[dict]) -> list[dict]:
    """Copy the sounds used into the job (assets/sfx/<kind><ext>) → events with a job-relative `file`."""
    if not events:
        return []
    d = job / "assets" / "sfx"
    d.mkdir(parents=True, exist_ok=True)
    files = {}
    for kind in {e["kind"] for e in events}:
        src = source(kind)
        dst = d / f"{kind}{src.suffix.lower()}"
        for old in d.glob(f"{kind}.*"):
            if old != dst:
                old.unlink()
        if not dst.is_file() or dst.stat().st_size != src.stat().st_size or dst.stat().st_mtime < src.stat().st_mtime:
            shutil.copy2(src, dst)
        files[kind] = f"assets/sfx/{dst.name}"
    return [{**e, "file": files[e["kind"]]} for e in events]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Tiếng động chuyển cảnh (tự tạo, không tải)")
    ap.add_argument("--make", action="store_true", help="tạo lại âm thanh có sẵn trong library/sfx/_builtin/")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args(argv)
    if args.make:
        for k, f in make_builtin(force=True).items():
            print(f"✅ {k}: {f}")
    for k in KINDS:
        f = source(k)
        print(f"  {k:<7} {f.relative_to(PROJECT_ROOT)}{'  (của bạn)' if f.parent == LIB else '  (studio tự tạo)'}")
    return 0


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("sfx", main))
