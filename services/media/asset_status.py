"""What a job's voice / images / music are RIGHT NOW, and what "Tạo phần còn thiếu" would do (web UI, bước Giọng · ảnh · nhạc).

Read-only, cheap (file stats + hashes, no model): the same rules the tools use —
  voice   services/media/voice_hash.py (engine + voice + words of each section, timings.json)
  images  services/media/images.image_hash (prompt + seed + model + reference + LoRA, assets/images/index.json)
  music   assets/music/music.wav + music.json (what made it) + choice.json (what was chosen)
"""

from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

import yaml

from libs.platform import PROJECT_ROOT
from libs.platform.platform import data_dir
from services.media import voice_choice
from services.media.voice_hash import section_states

IMAGE_MIN_PER_SCENE = 5          # minutes per AI image on the 6 GB GPU (what the UI already tells people)


def _load(f: Path):
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else None
    except ValueError:
        return None


def _cfg() -> dict:
    return yaml.safe_load((PROJECT_ROOT / "config" / "studio.yaml").read_text(encoding="utf-8")) or {}


def voice(job: str, cfg: dict) -> dict | None:
    jdir = data_dir() / job
    script = _load(jdir / "script.json")
    if not script:
        return None
    if script.get("cast"):                         # a cartoon: each line in ITS character's voice (job 0056)
        cartoon = _cartoon_voice(jdir, cfg)
        if cartoon:
            return cartoon
    chosen = voice_choice.resolve(job, cfg.get("tts") or {})
    provider, name = chosen["provider"], chosen["voice"]
    states = section_states(jdir, script, provider, name)
    by = lambda st: [k for k, v in states.items() if v == st]   # noqa: E731
    t = _load(jdir / "assets" / "voice" / "timings.json") or {}
    return {"provider": provider, "voice": name, "source": chosen["source"], "character": chosen["character"],
            "character_voice": chosen["character_voice"], "config_voice": chosen["config_voice"], "total": len(states), "ok": by("ok"), "missing": by("missing"), "stale": by("stale"),
            "made_with": {"provider": t.get("provider"), "voice": t.get("voice")} if t else None,
            "seconds": t.get("total_voice_s")}


def _cartoon_voice(jdir: Path, cfg: dict) -> dict | None:
    """voice() of a cartoon job: the states of anim_job.plan_voices — per character's voice (puppet.json) and the
    children's tempo, the hash the voices step itself compares. The one-voice check said every line was stale (job 0056:
    20/20 “cần đọc lại” though the voices step had just read them). None: the cast cannot be read → the plain check."""
    from libs.contracts.animation import JobError
    from services.media import anim_job
    provider = (cfg.get("tts") or {}).get("provider", "vieneu")
    try:
        lines = anim_job.plan_voices(jdir, provider)
    except (JobError, OSError, ValueError, KeyError):
        return None
    by = lambda st: [x["id"] for x in lines if x["state"] == st]   # noqa: E731
    t = _load(jdir / "assets" / "voice" / "timings.json") or {}
    joined = lambda vs: ", ".join(dict.fromkeys(vs)) or None       # noqa: E731
    return {"provider": provider, "voice": joined(x["voice"] for x in lines), "source": "character", "character": None,
            "character_voice": None, "config_voice": (cfg.get("tts") or {}).get("voice"), "total": len(lines),
            "ok": by("ok"), "missing": by("missing"), "stale": by("stale"),
            "made_with": {"provider": t.get("provider"), "voice": joined((t.get("voices") or {}).values())} if t else None,
            "seconds": t.get("total_voice_s")}


def images(job: str) -> dict | None:
    from services.media import character
    from libs.platform.platform import detect
    from services.media.images import MODEL, image_hash, load_index, reuse_sources, scene_command
    jdir = data_dir() / job
    plan = _load(jdir / "scene_plan.json")
    if not plan:
        return None
    out_dir = jdir / "assets" / "images"
    index = load_index(out_dir)
    ch = character.for_job(job)                                         # read-only: never writes the job's copy
    macos, low = detect() == "macos", os.environ.get("IMAGE_LOW_RAM") == "1"
    ok, missing, stale, with_char = [], [], [], []
    ai = [s for s in plan.get("scenes", []) if s.get("visual_type") == "ai_image"]
    copy_of = reuse_sources(plan.get("scenes", []))                     # long story (ADR-0050): shows an earlier picture
    state: dict[str, str] = {}
    for sc in ai:
        if sc["id"] in copy_of:
            continue
        out = out_dir / f"{sc['id']}.png"
        cmd, _seed, uses = scene_command(job, sc, str(out), ch, macos=macos, low_ram=low)
        if uses:
            with_char.append(sc["id"])
        recorded = (index.get(sc["id"]) or {}).get("hash")
        if not out.is_file():
            state[sc["id"]] = "missing"
        elif recorded is not None and recorded != image_hash(cmd):
            state[sc["id"]] = "stale"
        else:
            state[sc["id"]] = "ok"
    for cid, src in copy_of.items():                                    # a copy follows its source; missing until copied
        st = state[src]
        if st == "ok":
            entry = index.get(cid) or {}
            if not (out_dir / f"{cid}.png").is_file():
                st = "missing"
            elif entry.get("copy_of") != src or entry.get("hash") != (index.get(src) or {}).get("hash"):
                st = "stale"
        state[cid] = st
    for sc in ai:
        {"ok": ok, "missing": missing, "stale": stale}[state[sc["id"]]].append(sc["id"])
    reused = [sc["id"] for sc in ai if sc["id"] in copy_of]
    return {"model": MODEL, "total": len(ai) - len(copy_of), "ok": ok, "missing": missing, "stale": stale,
            **({"reused": reused} if reused else {}),           # ADR-0050; absent = none (golden P-2)
            "text_cards": sum(1 for s in plan.get("scenes", []) if s.get("visual_type") == "text_card"),
            "other": sum(1 for s in plan.get("scenes", []) if s.get("visual_type") not in ("ai_image", "text_card")),
            "character": {"name": ch["name"], "scenes": with_char, "lora": bool(ch.get("lora")), "seed": ch.get("seed")} if ch else None}


def music(job: str, cfg: dict) -> dict:
    mdir = data_dir() / job / "assets" / "music"
    meta = _load(mdir / "music.json") or {}
    choice = _load(mdir / "choice.json") or {}
    src = choice.get("source") or ("ai" if "ace" in str(meta.get("tool", "")).lower() else ("file" if meta else None))
    label = (choice.get("name") or Path(str(choice.get("src", ""))).name) if src == "file" else ("AI tạo (ACE-Step)" if src == "ai" else None)
    if choice.get("auto_pick"):                         # series music "library": the track is picked at the music step
        label = "Thư viện — chọn bài khi tới bước nhạc"
    return {"file": (mdir / "music.wav").is_file(), "source": src, "label": label, "duration_s": meta.get("duration_s"),
            "cut": {"from_s": choice.get("from_s"), "length_s": choice.get("length_s")} if choice.get("from_s") is not None else None,
            "default_source": (cfg.get("music") or {}).get("default_source", "ai")}


def status(job: str, cfg: dict | None = None) -> dict:
    cfg = cfg or _cfg()
    v, im, mu = voice(job, cfg), images(job), music(job, cfg)
    per_image = image_seconds()                         # measured on this machine (timing-*.json), not a fixed guess
    todo_img = (im["missing"] + im["stale"]) if im else []
    drawn = [x for x in todo_img if x not in (im.get("reused") or [])] if im else []   # a reused scene is a file copy
    return {"voice": v, "images": im, "music": mu,
            "contact_sheet": (data_dir() / job / "assets" / "contact_sheet.jpg").is_file(),
            "todo": {"voice": (v["missing"] + v["stale"]) if v else [], "images": todo_img, "music": not mu["file"],
                     "minutes": round(len(drawn) * per_image / 60)},
            "image_min": round(per_image / 60, 1), "image_s": per_image, "progress": progress(job)}


# ---------------------------------------------------------------- live progress of an assets.sh run (assets/run.log)
_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
_STEPS = (("tts", "Giọng đọc"), ("images", "Ảnh AI"), ("stock", "Video stock"), ("music", "Nhạc nền"))
_STEP_HEAD = re.compile(r"^▶ (\d)/4 ")
STALE_S = 900                      # no new log line for 15 min and no end line: the run died (gateway restarted…)


def _tail(f: Path, size: int = 400_000) -> str:
    with f.open("rb") as fh:
        fh.seek(max(0, f.stat().st_size - size))
        return fh.read().decode("utf-8", "replace")


def progress(job: str) -> dict | None:
    """The assets.sh run in progress (or the last one if it just ended): which step, voice sections read, pictures
    drawn (+ seconds per picture, minutes left). None: no run log. → {running, ended, steps: {tts|images|stock|music:
    pending|running|done|failed|skipped}, voice: {done, total}, images: {done, total, todo, current, avg_s, left_s}}"""
    f = data_dir() / job / "assets" / "run.log"
    if not f.is_file():
        return None
    text = _ANSI.sub("", _tail(f))
    start = text.rfind("===== ")
    if start < 0:
        return None
    lines = [ln.rstrip() for ln in text[start:].splitlines() if ln.strip() and "it/s]" not in ln and "s/it]" not in ln]
    head = re.search(r"===== (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)", lines[0])
    steps = {k: "pending" for k, _ in _STEPS}
    seen: list[str] = []
    voice = {"done": 0, "total": None}
    img = {"done": 0, "total": None, "kept": 0, "current": None, "times": []}
    cur = None
    ended = None
    for ln in lines[1:]:
        s = ln.strip()
        m = _STEP_HEAD.match(s)
        if m:
            cur = _STEPS[int(m.group(1)) - 1][0]
            steps[cur] = "running"
            seen.append(cur)
            continue
        m = re.match(r"^✔ (tts|images|stock|music) xong", s)
        if m:
            steps[m.group(1)] = "done"
            continue
        m = re.match(r"^⚠? ?(tts|images|stock|music) THẤT BẠI", s)
        if m:
            steps[m.group(1)] = "failed"
            continue
        if cur == "tts":
            m = re.search(r"· (\d+) sections", s)
            if m:
                voice["total"] = int(m.group(1))
            elif re.match(r"^[✔↷] \S+\s+[\d.]+s", s):
                voice["done"] += 1
        if cur == "images":
            m = re.match(r"^▶ Ảnh AI: (\d+) cảnh", s)
            if m:
                img["total"] = int(m.group(1))
            elif (m := re.match(r"^\[(\d+)/(\d+)\] (s\d+)", s)):
                img["current"] = m.group(3)
            elif (m := re.match(r"^✔ (s\d+) xong sau ([\d.]+)s", s)):
                img["done"] += 1
                img["times"].append(float(m.group(2)))
                img["current"] = None
            elif re.match(r"^↷ s\d+ đã có", s):
                img["kept"] += 1
        if "Đủ asset" in s or "Chưa đủ asset" in s or s.startswith("✘") and "assets.sh" in s:
            ended = "ok" if "Đủ asset" in s else "incomplete"
    for k in steps:
        if ended and steps[k] == "running":                  # music reused as is: no "xong" line
            steps[k] = "done"
        if steps[k] == "pending" and seen and k not in seen and ended:
            steps[k] = "skipped"
    fresh = time.time() - f.stat().st_mtime < STALE_S
    running = ended is None and fresh
    if not running and ended is None:
        ended = "stopped"
    todo = (img["total"] - img["kept"]) if img["total"] is not None else None
    times = img["times"][1:] or img["times"]          # the first picture also loads the model
    avg = round(sum(times) / len(times), 1) if times else None
    left = round(max(0, todo - img["done"]) * avg) if (todo is not None and avg and running) else None
    return {"running": running, "ended": ended, "started": head.group(1) if head else None,
            "step": next((k for k in seen[::-1] if steps[k] == "running"), None) if running else None,
            "steps": steps, "voice": voice,
            "images": {"done": img["done"], "total": img["total"], "todo": todo, "kept": img["kept"],
                       "current": img["current"] if running else None, "avg_s": avg, "left_s": left}}


def image_seconds(default_min: float = IMAGE_MIN_PER_SCENE) -> float:
    """Seconds per AI picture on THIS machine: the last runs' timing-*.json (any job), else the 5-minute guess."""
    times = []
    for f in sorted(data_dir().glob("*/assets/images/timing-*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:5]:
        try:
            times += [float(x["elapsed_s"]) for x in json.loads(f.read_text(encoding="utf-8")).get("images", [])]
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return round(sum(times) / len(times), 1) if times else default_min * 60
