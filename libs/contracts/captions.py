"""The captions.md format (ADR-0018): its sections, the checklist items publishing looks for, and the parser.

Pure — no IO. Moved word for word from services/qa/captions.py (AI-film-studio studio/captions.py), which re-exports
these names and keeps writing / reviewing the file. publish reads captions.md through this module.
"""

from __future__ import annotations

import re

MODEL_SECTIONS = {"title": "Tiêu đề", "tiktok": "TikTok", "reels": "Facebook Reels", "shorts": "YouTube Shorts",
                  "description": "Mô tả YouTube", "cta": "5 CTA kéo comment"}
STUDIO_SECTIONS = {"stats": "Thông số", "checklist": "Checklist trước khi đăng", "sources": "Nguồn nghiên cứu"}
LABEL = {**MODEL_SECTIONS, **STUDIO_SECTIONS}
_HEAD = re.compile(r"^\s*(?:#{1,4}\s*(.+?)\s*#*|\*\*(.+?)\*\*:?)\s*$")

# items of the checklist that are done ON / AFTER the post, not before it: posting from the studio (services/publish/
# preflight.py) does not ask to tick them — it turns the label on where the API can, and lists the rest as "sau khi đăng"
AI_LABEL_ITEM = "Bật **nhãn nội dung AI**"
PIN_ITEM = "Ghim comment chứa **Nguồn nghiên cứu**"


def _key(heading: str) -> str | None:
    h = heading.lower()
    if "tiktok" in h:
        return "tiktok"
    if "reels" in h or "facebook" in h:
        return "reels"
    if "mô tả" in h or "mo ta" in h or "description" in h:
        return "description"
    if "youtube" in h or "shorts" in h:
        return "shorts"
    if "cta" in h or "comment" in h:
        return "cta"
    if "checklist" in h:
        return "checklist"
    if "nguồn" in h or "source" in h:
        return "sources"
    if "thông số" in h:
        return "stats"                             # also the old "Tiêu đề và thông số" (it had no title)
    if "tiêu đề" in h or "title" in h:
        return "title"
    return None


def parse(md: str) -> dict[str, str]:
    """{key: body text} of a captions.md; text before the first known heading is dropped, unknown headings stay
    inside the section they follow."""
    out: dict[str, list[str]] = {}
    cur = None
    for line in (md or "").splitlines():
        m = _HEAD.match(line)
        key = _key(m.group(1) or m.group(2)) if m else None
        if key:
            cur = key
            out.setdefault(cur, [])
            continue
        if cur:
            out[cur].append(line.rstrip())
    return {k: "\n".join(v).strip() for k, v in out.items()}
