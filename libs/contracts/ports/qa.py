"""QaPort (ADR-0018 §2): the checks other services ask qa for — script QA, hook score, captions, source links, video.

Signatures are those of the source functions (AI-film-studio studio/tools/qa_script.py, hookscore.py, studio/captions.py,
link_check.py, studio/tools/video_qa.py), unchanged. Adapter: services/qa/port.py.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Protocol, runtime_checkable

Fetch = Callable[[str, str, float], int]     # (url, method, timeout) → HTTP status


@runtime_checkable
class QaPort(Protocol):
    # script (services/qa/qa_script.py)
    def script_review(self, script: dict, brief: dict, research: dict | None, min_score: int | None = None) -> dict: ...

    # hooks (services/qa/hookscore.py)
    def hook_score(self, hook: str, spoken: str | None = None, story: bool = False) -> dict: ...

    def hook_section_score(self, sec: dict, story: bool = False) -> dict: ...

    def hook_annotate_file(self, path: Path) -> bool: ...

    # captions.md (services/qa/captions.py): the studio's sections + caption QA
    def captions_render(self, job: str, model_parts: dict[str, str]) -> str: ...

    def captions_finalize(self, job: str) -> str | None: ...

    def captions_review(self, job: str, md: str | None = None) -> dict: ...

    def captions_save_review(self, job: str, qa: dict) -> None: ...

    def caption_brief(self, job: str) -> str: ...

    # research source links (services/qa/link_check.py)
    def links_issues_from(self, results: list[dict]) -> tuple[list[str], list[str]]: ...

    def links_research_issues(self, research: dict | None, fetch: Fetch | None = None,
                              budget_s: float | None = None) -> tuple[list[str], list[str]]: ...

    def links_save(self, job: str, research: dict | None, fetch: Fetch | None = None) -> list[dict]: ...

    def links_dead(self, job: str) -> list[dict]: ...

    # rendered video (services/qa/video_qa.py)
    def video_checks(self, video: Path, duration: float, clips: list[dict]) -> list[dict]: ...

    def video_contact_sheet(self, video: Path, duration: float, out: Path) -> Path: ...

    def animation_plan_review(self, anim, script, brief=None, job=None):
        """services.qa.qa_animation.plan_review — animation.json of an episode → {passed, blocking, issues, metrics}."""
        ...
