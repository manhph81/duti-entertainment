"""MediaPort (ADR-0018 §2): what other services ask media for — the job's character, the job's voice, whether
Whisper needs the GPU.

Signatures are those of the source functions (AI-film-studio studio/character.py, voice_choice.py,
studio/tools/align.py), unchanged. Adapter: services/media/port.py.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol, runtime_checkable


@runtime_checkable
class MediaPort(Protocol):
    # character of a job (services/media/character.py)
    def character_for_job(self, job_id: str, *, fresh: bool = True) -> dict | None: ...

    def character_uses(self, prompt: str, ch: dict) -> bool: ...

    def character_attach(self, job_id: str, preset: Path | str) -> dict: ...

    def character_enforce_plan(self, plan: dict, ch: dict) -> int: ...

    # voice of a job (services/media/voice_choice.py)
    def voice_choose(self, job: str, voice: str | None, *, by: str = "", tts: dict | None = None) -> dict: ...

    # subtitles aligned word by word (services/media/align.py)
    def align_uses_gpu(self) -> bool: ...

    def asset_status_progress(self, job):
        """services.media.asset_status.progress — The assets.sh run in progress (or the last one if it just ended): which step, voice sections read, pictures"""
        ...

    def asset_status_status(self, job, cfg=None):
        """services.media.asset_status.status"""
        ...

    def character_lora_latest_checkpoint(self, preset):
        """services.media.character_lora.latest_checkpoint"""
        ...

    def music_licence_save(self, job, lic):
        """services.media.music_licence.save — → {licence, line, patched: [folders whose captions.md changed]}. Writes the job folder AND the release being"""
        ...

    def voice_cfg_tts(self):
        """services.media.voice_choice._cfg_tts"""
        ...

    def render_argv(self, cmd):
        """services.media.incoming.render_argv"""
        ...
