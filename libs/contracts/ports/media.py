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

    def puppet_load(self, pid):
        """services.media.puppet.load_puppet — puppet.json (schema `puppet`) + its SVG: built from the kit (services/media/puppet_kit.py) + the character's art.svg"""
        ...

    def puppet_list(self):
        """services.media.puppet.puppets"""
        ...

    def illustrate(self, job, force=False):
        """services.media.commons.fetch — real pictures (Wikimedia Commons, free licences) for the `show` of a cartoon's
        script → illustrations.json (ADR-0053 K2): {subjects, found, missing, kept, file}"""
        ...

    def map_check(self, spec):
        """services.media.maps.check — problems of a scene's map block (ADR-0053 K3): [[level, message]], level BLOCK / WARN"""
        ...

    def puppet_dir(self, pid):
        """services.media.puppet.puppet_dir — library/puppets/<id>/ (the bff serves its preview / compare / avatar)."""
        ...

    def puppet_sheets(self, folder):
        """services.media.puppet_make.sheets — Images directly in `folder` (never anything else, never sub-folders), goc2 before goc10."""
        ...

    def puppet_make_prompt(self, sheet, note='', issues=None, current=''):
        """services.media.puppet_make.build_prompt"""
        ...

    def puppet_make_apply(self, text, sheet, force=False, pid=None):
        """services.media.puppet_make.apply — A model's answer → library/puppets/<id>/ (draft; the old draft kept in versions/<n>/) → check()."""
        ...

    def puppet_make_approve(self, pid, voice=None):
        """services.media.puppet_make.approve"""
        ...

    def puppet_set_voice(self, pid, voice, voice_en=None):
        """services.media.puppet_make.set_voice — The voice of a puppet (PUT /api/anim/puppet/{pid} without approve; source gateway/api.py, here because media owns"""
        ...

    def anim_episode(self, job):
        """services.media.anim_edit.episode"""
        ...

    def anim_edit_card(self, job, edit, by='UI'):
        """services.media.anim_edit.edit_card — đổi / bỏ ảnh of one card (ADR-0053 K2) → {changed, cards, reset, voices, page, warnings}"""
        ...

    def anim_save_lines(self, job, edits, by='UI'):
        """services.media.anim_edit.save_lines — → {changed: [ids], voices: [ids to read again], reset: [stages], page: bool, qa: {...}}"""
        ...
