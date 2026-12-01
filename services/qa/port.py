"""QaPort adapter, in-process (ADR-0018 §2): each method calls the qa function it is named after — no logic here.

Module attributes are looked up at call time, so a test that patches e.g. link_check._fetch still applies.
"""

from __future__ import annotations

from pathlib import Path

from services.qa import captions, hookscore, link_check, qa_script, video_qa
from services.qa import qa_animation as _qa_animation


class QaAdapter:
    def script_review(self, script: dict, brief: dict, research: dict | None, min_score: int | None = None) -> dict:
        return qa_script.review(script, brief, research, min_score)

    def hook_score(self, hook: str, spoken: str | None = None, story: bool = False) -> dict:
        return hookscore.score(hook, spoken, story)

    def hook_section_score(self, sec: dict, story: bool = False) -> dict:
        return hookscore.section_score(sec, story=story)

    def hook_annotate_file(self, path: Path) -> bool:
        return hookscore.annotate_file(path)

    def captions_render(self, job: str, model_parts: dict[str, str]) -> str:
        return captions.render(job, model_parts)

    def captions_finalize(self, job: str) -> str | None:
        return captions.finalize(job)

    def captions_review(self, job: str, md: str | None = None) -> dict:
        return captions.review(job, md)

    def captions_save_review(self, job: str, qa: dict) -> None:
        return captions.save_review(job, qa)

    def caption_brief(self, job: str) -> str:
        return captions.caption_brief(job)

    def links_issues_from(self, results: list[dict]) -> tuple[list[str], list[str]]:
        return link_check.issues_from(results)

    def links_research_issues(self, research: dict | None, fetch=None, budget_s: float | None = None):
        return link_check.research_issues(research, fetch, budget_s)

    def links_save(self, job: str, research: dict | None, fetch=None) -> list[dict]:
        return link_check.save(job, research, fetch)

    def links_dead(self, job: str) -> list[dict]:
        return link_check.dead(job)

    def video_checks(self, video: Path, duration: float, clips: list[dict]) -> list[dict]:
        return video_qa.checks(video, duration, clips)

    def video_contact_sheet(self, video: Path, duration: float, out: Path) -> Path:
        return video_qa.contact_sheet(video, duration, out)

    def animation_plan_review(self, anim, script, brief=None, job=None):
        return _qa_animation.plan_review(anim, script, brief, job)
