"""Which voice reads a job: the job's own choice > its character's voice > its channel's tts_voice > config tts.voice
(web UI "làm lại giọng"; channel: library/channels/<id>/channel.json, services/catalog/channel.py).

  projects/<job>/voice.json            {"voice": "Mai Anh", "at", "by"}   — chosen for this job only
  library/characters/<id>/character.json  "voice": "Trúc Ly"              — default of every job with this character
  config/studio.yaml tts.voice                                            — everything else

The engine (tts.provider) stays the machine's: a job picks a voice OF that engine (assets.sh loads one engine).
An English job (brief.language "en", ADR-0049) is read by tts.en.provider (Kokoro) with its own Kokoro voice, else
tts.en.voice — a character's / channel's voice is Vietnamese and is not used.

choose(job, voice) is the only writer. When the voice that would read the job really changes and the job already has
narration, it is a change of the step Giọng · ảnh · nhạc (AGENTS.md rule 4): a released job gets a draft, the current
voice files are kept as a version, the step and the later ones become "chưa làm" (the final video moves to versions/),
then tts re-reads every section (their hash includes the voice — services/media/voice_hash.py).
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import yaml

from libs.contracts.tasks import KOKORO_VOICE_RE, KOKORO_VOICES
from libs.platform import PROJECT_ROOT
from libs.platform.platform import data_dir

FILE = "voice.json"
DEFAULT = "@default"            # CLI / task value: drop the job's own voice (back to character / config)
SOURCE_LABEL = {"job": "riêng job này", "character": "giọng của nhân vật", "channel": "giọng của kênh",
                "config": "mặc định (config)"}


def _cfg_tts() -> dict:
    return (yaml.safe_load((PROJECT_ROOT / "config" / "studio.yaml").read_text(encoding="utf-8")) or {}).get("tts") or {}


def _load(f: Path) -> dict:
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    except ValueError:
        return {}


def job_language(job: str) -> str:
    """brief.language of the job (ADR-0049): "en" = an English video, read by Kokoro (config tts.en)."""
    from libs.common.script_timing import brief_language
    from libs.platform import artifacts                     # the job's files through the store (ADR-0021)
    try:
        brief = artifacts.store().read_json(job, "brief.json", default=None) or {}
    except ValueError:
        brief = {}
    return brief_language(brief)


def job_voice(job: str) -> str | None:
    return (_load(data_dir() / job / FILE).get("voice") or "").strip() or None


def character_voice(job: str) -> tuple[str, str] | None:
    """(character name, its voice) — the library preset wins over the job's copy (services/media/character.for_job)."""
    from services.media import character
    ch = character.for_job(job)
    return (ch["name"], ch["voice"]) if ch and ch.get("voice") else None


def channel_voice(job: str) -> str | None:
    """tts_voice of the channel the job was MADE for (brief.channel / series channel — services/catalog/channel.explicit_id);
    a job without one (made before the profile, or with the config default only) keeps its voice."""
    from libs.contracts import channels as channel          # read side (ADR-0018)
    cid = channel.explicit_id(job)
    if not cid:
        return None
    try:
        return (channel.usable(channel.load(cid)) or {}).get("tts_voice") or None
    except ValueError:
        return None


def resolve(job: str, tts: dict | None = None, *, own: str | None | bool = False) -> dict:
    """{provider, voice, source: job | character | config, character, config_voice}. own: pretend the job's own choice
    is this (None = none) — what choose() is about to write."""
    tts = tts if tts is not None else _cfg_tts()
    mine = job_voice(job) if own is False else own
    if job_language(job) == "en":                       # English video (ADR-0049): Kokoro reads it, a Kokoro voice only
        en = tts.get("en") or {}
        cfg_voice = en.get("voice") or KOKORO_VOICES[0]
        voice, source = (mine, "job") if mine and KOKORO_VOICE_RE.match(mine) else (cfg_voice, "config")
        return {"provider": en.get("provider") or "kokoro", "voice": voice, "source": source,
                "character": None, "character_voice": None, "config_voice": cfg_voice}
    ch = character_voice(job)
    if mine:
        voice, source = mine, "job"
    elif ch:
        voice, source = ch[1], "character"
    elif channel_voice(job):
        voice, source = channel_voice(job), "channel"
    else:
        voice, source = tts.get("voice"), "config"
    return {"provider": tts.get("provider", "vieneu"), "voice": voice, "source": source,
            "character": ch[0] if ch else None, "character_voice": ch[1] if ch else None, "config_voice": tts.get("voice")}


def choose(job: str, voice: str | None, *, by: str = "", tts: dict | None = None) -> dict:
    """Set (voice) or drop (None / DEFAULT) the job's own voice. → {"before", "after", "changed", "draft", "reset"}."""
    from libs.common import ports                  # writes: orchestrator (ADR-0018)
    jdir = data_dir() / job
    if not jdir.is_dir():
        raise ValueError(f"Không có job {job}")
    voice = None if voice in (None, "", DEFAULT) else " ".join(str(voice).split())
    before = resolve(job, tts)
    after = resolve(job, tts, own=voice)
    changed = before["voice"] != after["voice"]
    voice_dir = jdir / "assets" / "voice"
    has_voice = voice_dir.is_dir() and any(voice_dir.glob("*.wav"))
    report = {"before": before, "after": after, "changed": changed, "draft": None, "reset": []}
    if changed and has_voice:
        report["draft"] = ports.orchestrator().releases_open_draft(job, by=by or "đổi giọng").get("draft")
        ports.orchestrator().versions_save(job, "assets", by=by, note=f"giọng cũ: {before['voice']} (trước khi đổi sang {after['voice']})",
                      files=["asset_manifest.json", "assets/contact_sheet.jpg", "assets/voice", FILE])   # + voice.json: restoring
                                                                                                        # the old voices brings back its name
    f = jdir / FILE
    if voice:
        f.write_text(json.dumps({"voice": voice, "at": dt.datetime.now().isoformat(timespec="seconds"), "by": by},
                                ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    elif f.is_file():
        f.unlink()
    if changed and has_voice:
        rep = ports.orchestrator().invalidate_after_change(job, "assets", by=by or "đổi giọng")
        report["reset"] = [s["stage"] for s in rep.get("reset", [])]
        if ports.orchestrator().checkpoint_reset(job, "assets", reason=f"đổi giọng {before['voice']} → {after['voice']}"):
            report["reset"].insert(0, "assets")
    return report
