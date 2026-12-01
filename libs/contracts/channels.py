"""Read side of channel profiles (ADR-0018): library/channels/<id>/channel.json + config `channel.default`.

  which channel a job belongs to:   brief.channel > its series' settings.channel > default_id()
  default_id():                     config `channel.default` when it has a usable profile, else the ONLY usable profile

Moved word for word from services/catalog/channel.py (AI-film-studio studio/channel.py), which re-exports these
names. DIR and CONFIG live only here: tests point them at a temp folder on THIS module (tests/conftest.py).
Writing (set_default, init / ready) and the prompt / QA rules stay in services/catalog/channel.py.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

from libs.contracts.schemas import validate
from libs.platform import PROJECT_ROOT
from libs.platform.platform import data_dir

DIR = PROJECT_ROOT / "library" / "channels"
CONFIG = PROJECT_ROOT / "config" / "studio.yaml"
FILE = "channel.json"
ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")


def _cfg() -> dict:
    try:
        return (yaml.safe_load(CONFIG.read_text(encoding="utf-8")) or {}).get("channel") or {}
    except OSError:
        return {}


def configured_default() -> str:
    return str(_cfg().get("default") or "main")


def default_id() -> str:
    """config channel.default if that profile is usable; else the one usable profile when there is exactly one.
    (A person who made one channel "tre-em" in the UI expects it to be the default, not a missing "main".)"""
    cid = configured_default()
    try:
        if usable(load(cid)):
            return cid
    except (ValueError, json.JSONDecodeError):
        pass
    ready = [c["id"] for c in list_all() if not c.get("error") and not c.get("draft")]
    return ready[0] if len(ready) == 1 else cid


def path(cid: str) -> Path:
    if not ID_RE.match(cid or ""):
        raise ValueError(f"Mã kênh không hợp lệ: {cid!r} (chữ thường, số, - _)")
    return DIR / cid / FILE


def load(cid: str) -> dict | None:
    f = path(cid)
    if not f.is_file():
        return None
    data = json.loads(f.read_text(encoding="utf-8"))
    validate("channel", data)
    return data


def list_all() -> list[dict]:
    out = []
    for f in sorted(DIR.glob(f"*/{FILE}")) if DIR.is_dir() else []:
        try:
            out.append({"id": f.parent.name, **(load(f.parent.name) or {})})
        except (ValueError, json.JSONDecodeError) as exc:
            out.append({"id": f.parent.name, "error": str(exc)[:200]})
    return out


def _json(f: Path) -> dict:
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    except ValueError:
        return {}


def explicit_id(job: str) -> str | None:
    """The channel a job was MADE for: brief.channel or its series' settings.channel — never the config default.
    (Jobs made before a profile existed have none: a channel voice must not re-voice them.)"""
    from libs.platform import artifacts
    jdir = artifacts.store().local_path(job)
    cid = _json(jdir / "brief.json").get("channel")
    if not cid:
        ep = _json(jdir / "series_episode.json")
        if ep.get("series"):
            from libs.contracts import series
            try:
                cid = (series.load(ep["series"]).get("settings") or {}).get("channel")
            except (FileNotFoundError, ValueError):
                cid = None
    return cid or None


def default_for_new_job() -> str | None:
    """Written into a NEW job's brief (services/orchestrator/job.py cmd_new) when the default channel has a usable profile."""
    try:
        return default_id() if usable(load(default_id())) else None
    except (ValueError, json.JSONDecodeError):
        return None


def id_for_job(job: str) -> str:
    """brief.channel > its series' settings.channel > config channel.default (prompts and QA use this one)."""
    return explicit_id(job) or default_id()


def audience_of(cid: str | None) -> str | None:
    """The audience of a usable channel profile — what a new job of that channel speaks to when the person typed none
    (owner 2026-12-01: decided by code when the job is made, never rewritten by the model)."""
    if not cid:
        return None
    try:
        profile = usable(load(cid))
    except (ValueError, json.JSONDecodeError):
        return None
    return (profile or {}).get("audience") or None


def usable(profile: dict | None) -> dict | None:
    """A profile that applies to jobs: not a draft (sample content nobody reviewed yet)."""
    return profile if profile and not profile.get("draft") else None


def for_job(job: str) -> dict | None:
    """The job's channel profile — None without a file, with a broken file, or while it is still a draft."""
    try:
        return usable(load(id_for_job(job)))
    except (ValueError, json.JSONDecodeError):
        return None


def made_for_kids(profile: dict | None) -> bool:
    """The channel is marked "Dành cho trẻ em" (ADR-0053 K5) — only by its owner on the app, never by the kind of a video."""
    return bool((profile or {}).get("made_for_kids"))


def job_made_for_kids(job: str) -> bool:
    """The job's channel is made for children: YouTube gets selfDeclaredMadeForKids true, captions ask for no comments."""
    return made_for_kids(for_job(job))


# moved from services.catalog.channel (ADR-0018)
STAGES = ("intake", "proposal", "script", "scene_plan", "package")


TEMPLATE = {
    "name": "Tên kênh",
    "handle": "@tenkenh",
    "audience": "Một bạn 20 tuổi, sinh viên năm 2, hay thức khuya ôn bài và lướt điện thoại, muốn ngủ ngon hơn mà không phải bỏ điện thoại",
    "voice": {
        "tone": "Nhanh, gần gũi như kể cho bạn thân, hơi bất ngờ; không giảng giải, không hù dọa",
        "words_use": ["nói thật nha", "xem tới cuối"],
        "words_never": ["cực kỳ", "không thể tin được", "bí mật động trời", "chấn động"],
        "never_claim": ["lời khuyên y tế cá nhân", "chữa khỏi bệnh", "cam kết kết quả"],
        "cta": "Hỏi 1 câu để người xem comment (giờ đi ngủ, thói quen), rồi mời follow để xem phần sau"
    },
    "visual": {
        "look": "cinematic photoreal, vertical 9:16, moody night palette of deep teal and warm amber, soft volumetric light, "
                "shallow depth of field, subtle film grain, no text, no letters, no watermark",
        "palette": "teal #0E3B43, amber #F2A541"
    },
    "tts_voice": None,
    "hashtags": [],
    "notes": "",
    "draft": True,
}
