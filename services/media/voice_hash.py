"""Which voice sections are still valid (no TTS engine, no model cache setup: safe to import anywhere, e.g. the gateway).

A section's wav is valid while the hash of (engine, voice, cleaned narration) recorded in assets/voice/timings.json
still matches; services/media/tts.py writes the hashes and reads again only stale / missing sections.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from libs.platform.env import load_json


def clean(text: str) -> str:
    # Keep VieNeu emotion tags like [cười]; drop emoji that TTS would mispronounce.
    return re.sub(r"[\U0001F300-\U0001FAFF☀-➿]", "", text).strip()


def voice_hash(provider: str, voice: str | None, narration: str) -> str:
    return hashlib.sha1(f"{provider}|{voice or ''}|{clean(narration)}".encode("utf-8")).hexdigest()[:16]


def section_states(job_dir: Path, script: dict, provider: str, voice: str | None) -> dict[str, str]:
    """{section_id: 'ok' | 'missing' | 'stale'} — stale = a wav exists but was read from other words / another voice."""
    t = job_dir / "assets" / "voice" / "timings.json"
    data = load_json(t) if t.is_file() else {}
    old = {x["section_id"]: x.get("hash") for x in data.get("sections", [])}
    # timings written before the per-section hash: the whole file says which voice read it
    other_voice = bool(data.get("voice")) and (data["voice"], data.get("provider", provider)) != (voice, provider)
    out = {}
    for sec in script["sections"]:
        wav = job_dir / "assets" / "voice" / f"{sec['id']}.wav"
        recorded = old.get(sec["id"])
        if not wav.is_file():
            out[sec["id"]] = "missing"
        elif (recorded is not None and recorded != voice_hash(provider, voice, sec["narration"])) or (recorded is None and other_voice):
            out[sec["id"]] = "stale"
        else:
            out[sec["id"]] = "ok"
    return out


def stale_sections(job_dir: Path, script: dict, provider: str, voice: str | None) -> list[str]:
    """Section ids whose wav must be (re)made: missing, or recorded with another hash."""
    return [sid for sid, st in section_states(job_dir, script, provider, voice).items() if st != "ok"]
