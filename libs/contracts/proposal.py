"""The angle the person chose at the Proposal gate (proposal.json selected_concept), for the script QA.

Job 0064 (2026-12-10): the avoid myth "Rút tiền mặt thẻ tín dụng tại ATM miễn phí…" and the chosen angle "So sánh chi
phí … khi cần tiền mặt gấp" — a true line naming the thing ("rút tiền mặt thẻ tín dụng … phí 3–4%") shared 5 words
with the myth and was blocked 8 scripts in a row. The words of the chosen angle are the video's subject, like the
topic's: services/qa/qa_script.py does not count them as words that carry an avoid claim.
"""

from __future__ import annotations

ANGLE_KEY = "angle"          # in-memory only: added to the brief handed to the script QA, never written to brief.json


def chosen_angle(proposal: dict | None) -> str:
    """Title + hook of the selected concept ("" when none)."""
    if not isinstance(proposal, dict):
        return ""
    sel = proposal.get("selected_concept")
    for c in proposal.get("concept_options") or []:
        if isinstance(c, dict) and c.get("id") == sel:
            return " ".join(str(c.get(k) or "") for k in ("title", "hook")).strip()
    return ""


def brief_for_qa(brief: dict | None, proposal: dict | None) -> dict:
    """The brief with the chosen angle, for qa_script.review."""
    brief = dict(brief or {})
    angle = chosen_angle(proposal)
    if angle:
        brief[ANGLE_KEY] = angle
    return brief
