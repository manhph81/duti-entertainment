"""CatalogPort (ADR-0018 §2): what other services ask catalog for — the channel / learnings blocks of a creative
prompt, the channel's caption rule, and picking a window of a library track.

Signatures are those of the source functions (AI-film-studio studio/channel.py, learnings.py,
studio/tools/music_suggest.py), unchanged. Adapter: services/catalog/port.py. Reading the library / profiles is not
here: libs/contracts/music_library.py, channels.py.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class CatalogPort(Protocol):
    # channel profile (services/catalog/channel.py)
    def channel_prompt_block(self, job: str, stage: str) -> str: ...

    def channel_caption_issues(self, job: str, tagsets: dict[str, set[str]], profile: dict | None = None) -> list[str]: ...

    # what real retention numbers taught (services/catalog/learnings.py)
    def learnings_prompt_block(self, stage: str, job: str | None = None) -> str: ...

    # music library windows (services/catalog/music_suggest.py)
    def music_needed_length(self, job_id: str) -> float: ...

    def music_suggest(self, job_id: str, src: Path) -> Any:
        """A Suggestion: src, total_s, from_s, length_s, reason, label()."""
        ...

    def music_preview(self, src: Path, start: float, out: Path, seconds: float = 20.0) -> float: ...

    def channel_block_for(self, p, stage):
        """services.catalog.channel.block_for — The # KÊNH block of one profile for one step (web UI "xem prompt" shows the same text)."""
        ...

    def channel_set_default(self, cid):
        """services.catalog.channel.set_default — Write channel.default in config/studio.yaml, line by line (comments and order stay). The profile must be usable."""
        ...

    def learnings_entries(self, text=None, cid=None):
        """services.catalog.learnings.entries — '## …' blocks, newest first (as written) — of the channel cid, else of the shared file."""
        ...

    def learnings_path(self, cid=None):
        """services.catalog.learnings.path — The channel's file (cid), else the shared one."""
        ...
