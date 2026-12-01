"""CatalogPort adapter, in-process (ADR-0018 §2): each method calls the catalog function it is named after."""

from __future__ import annotations

from pathlib import Path

from services.catalog import channel, learnings, music_suggest
from services.catalog import channel as _channel
from services.catalog import learnings as _learnings
from services.catalog import music_suggest as _music_suggest


class CatalogAdapter:
    def channel_prompt_block(self, job: str, stage: str) -> str:
        return channel.prompt_block(job, stage)

    def channel_caption_issues(self, job: str, tagsets: dict[str, set[str]], profile: dict | None = None) -> list[str]:
        return channel.caption_issues(job, tagsets, profile)

    def learnings_prompt_block(self, stage: str, job: str | None = None) -> str:
        return learnings.prompt_block(stage, job)

    def music_needed_length(self, job_id: str) -> float:
        return music_suggest.needed_length(job_id)

    def music_suggest(self, job_id: str, src: Path):
        return music_suggest.suggest(job_id, src)

    def music_preview(self, src: Path, start: float, out: Path, seconds: float = 20.0) -> float:
        return music_suggest.preview(src, start, out, seconds)

    def channel_block_for(self, p, stage):
        return _channel.block_for(p, stage)

    def channel_set_default(self, cid):
        return _channel.set_default(cid)

    def learnings_entries(self, text=None, cid=None):
        return _learnings.entries(text, cid)

    def learnings_path(self, cid=None):
        return _learnings.path(cid)
