"""MediaPort adapter, in-process (ADR-0018 §2): each method calls the media function it is named after.

Module attributes are looked up at call time, so a test that patches e.g. voice_choice.choose still applies.
"""

from __future__ import annotations

from pathlib import Path

from services.media import align, character, voice_choice
from services.media import asset_status as _asset_status
from services.media import character as _character
from services.media import character_lora as _character_lora
from services.media import music_licence as _music_licence
from services.media import voice_choice as _voice_choice
from services.media import incoming as _incoming


class MediaAdapter:
    def character_for_job(self, job_id: str, *, fresh: bool = True) -> dict | None:
        return character.for_job(job_id, fresh=fresh)

    def character_uses(self, prompt: str, ch: dict) -> bool:
        return character.uses(prompt, ch)

    def character_attach(self, job_id: str, preset: Path | str) -> dict:
        return character.attach(job_id, preset)

    def character_enforce_plan(self, plan: dict, ch: dict) -> int:
        return character.enforce_plan(plan, ch)

    def voice_choose(self, job: str, voice: str | None, *, by: str = "", tts: dict | None = None) -> dict:
        return voice_choice.choose(job, voice, by=by, tts=tts)

    def align_uses_gpu(self) -> bool:
        return align.uses_gpu()

    def asset_status_progress(self, job):
        return _asset_status.progress(job)

    def asset_status_status(self, job, cfg=None):
        return _asset_status.status(job, cfg)

    def character_lora_latest_checkpoint(self, preset):
        return _character_lora.latest_checkpoint(preset)

    def music_licence_save(self, job, lic):
        return _music_licence.save(job, lic)

    def voice_cfg_tts(self):
        return _voice_choice._cfg_tts()

    def render_argv(self, cmd):
        return _incoming.render_argv(cmd)
