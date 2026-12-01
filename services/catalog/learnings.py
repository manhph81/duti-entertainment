"""The channel's learning loop: what real numbers taught us, read by the next videos before they are written.

  library/learnings.md                     shared (jobs of no channel; config `learnings.file` / env STUDIO_LEARNINGS)
  library/channels/<id>/learnings.md       one per channel (docs/CHANNEL-PLAN.md P2): a job MADE for a channel
                                           (brief.channel / its series' channel) writes there

Entries are appended by services/catalog/retention.py (a retention export of a posted video) or by hand
(`uv run python -m services.catalog.retention <job> --note "…"`). Newest entry first, each one "## <date> · #<job> · <title>".
prompt_block(stage, job) puts the newest entries into the proposal / script / package prompts (Claude and local-ai): the
job's channel first (what ITS audience did), then the shared file, inside one character budget — so a hook shape that lost
viewers last week is not written again, and a kids' channel does not learn from a tech channel.
"""

from __future__ import annotations

import datetime as dt
import os
import re
from pathlib import Path

import yaml

from libs.platform import PROJECT_ROOT

STAGES = ("proposal", "script", "package")
PROMPT_CHARS = 1800
HEADER = ("# Bài học từ số liệu thật\n\n"
          "Mỗi mục: một video đã đăng, số liệu giữ chân người xem và điều rút ra. Mới nhất ở trên.\n"
          "Bước Góc · Kịch bản · Caption đọc các mục mới nhất trước khi viết (services/catalog/learnings.py).\n")


def path(cid: str | None = None) -> Path:
    """The channel's file (cid), else the shared one."""
    if cid:
        from services.catalog import channel
        return channel.path(cid).parent / "learnings.md"
    raw = os.environ.get("STUDIO_LEARNINGS")
    if not raw:
        try:
            cfg = yaml.safe_load((PROJECT_ROOT / "config" / "studio.yaml").read_text(encoding="utf-8")) or {}
        except OSError:
            cfg = {}
        raw = (cfg.get("learnings") or {}).get("file") or "library/learnings.md"
    p = Path(raw).expanduser()
    return p if p.is_absolute() else PROJECT_ROOT / p


def entries(text: str | None = None, cid: str | None = None) -> list[str]:
    """'## …' blocks, newest first (as written) — of the channel cid, else of the shared file."""
    if text is None:
        f = path(cid)
        text = f.read_text(encoding="utf-8") if f.is_file() else ""
    return [b.strip() for b in re.split(r"(?m)^(?=## )", text) if b.startswith("## ")]


def channel_of(job: str) -> str | None:
    """The channel the job was made for, if its profile exists (a lesson of a deleted channel goes to the shared file)."""
    from services.catalog import channel
    try:
        cid = channel.explicit_id(job)
        return cid if cid and channel.path(cid).is_file() else None
    except (OSError, ValueError):
        return None


def add(job: str, title: str, lines: list[str], when: dt.date | None = None, cid: str | None = None) -> Path:
    """Put a new entry on top: right before the first "## " entry. Everything else in the file — the header and any
    text written by hand around / between the entries — is kept exactly as it was. cid None = the job's channel."""
    f = path(cid or channel_of(job))
    f.parent.mkdir(parents=True, exist_ok=True)
    text = f.read_text(encoding="utf-8") if f.is_file() else HEADER + "\n"
    head = f"## {(when or dt.date.today()).isoformat()} · #{job} · {title}".strip()
    block = head + "\n" + "\n".join(f"- {x}" for x in lines if x) + "\n"
    m = re.search(r"(?m)^## ", text)
    if m:
        text = text[:m.start()] + block + "\n" + text[m.start():]
    else:
        text = text.rstrip("\n") + "\n\n" + block
    f.write_text(text, encoding="utf-8")
    return f


def _job_channel(job: str | None) -> str | None:
    """The channel whose lessons a job reads: the one it belongs to (brief / series / default — like its profile)."""
    if not job:
        return None
    from services.catalog import channel
    try:
        cid = channel.id_for_job(job)
        return cid if channel.path(cid).is_file() else None
    except (OSError, ValueError):
        return None


def prompt_block(stage: str, job: str | None = None, limit: int = PROMPT_CHARS) -> str:
    """# BÀI HỌC block for a creative prompt: the job's channel first, then the shared file, newest first, `limit`
    characters in all; '' when there is nothing learned yet or the stage does not use it."""
    if stage not in STAGES:
        return ""
    cid = _job_channel(job)
    out, used = [], 0
    for src, label in ((cid, f"kênh {cid}"), (None, "chung")) if cid else ((None, "chung"),):
        for e in entries(cid=src):
            if used + len(e) > limit and out:
                break
            out.append(e[:limit] if not cid else f"[{label}] {e[:limit]}")
            used += len(e)
    if not out:
        return ""
    where = f"library/channels/{cid}/learnings.md rồi library/learnings.md" if cid else "library/learnings.md"
    return (f"# BÀI HỌC TỪ SỐ LIỆU THẬT ({where}, mới nhất trước) — áp dụng khi viết, đừng lặp kiểu hook / "
            "đoạn đã làm người xem bỏ đi:\n" + "\n\n".join(out))
