"""What a person waits on in the web UI (ADR-0026, G5.4): the five blocks the bff routes composed out of publish's own
objects — an HTTP client, a Publisher, the interactive timeouts and the channel's token slot (contextvars of THIS
process) — moved here word for word, so the bff asks for data over the port instead of holding publish's objects.

Each one: services/bff/routes/publish.py before G5.4 (AI-film-studio gateway/api.py), same order of `with`, same errors
(the bff still turns them into 404 / 409 / 502).
"""

from __future__ import annotations

import time

from libs.contracts import publishing
from services import publish as _publish
from services.publish import http, record, run, state, tokens


def disconnect(platform: str, cid: str) -> bool:
    """POST /publish/disconnect/{platform}: revoke at the platform + forget the token (of channel `cid`)."""
    with http.interactive(), http.client() as c, tokens.using(cid):     # one try, short timeouts: the person waits
        return _publish.publisher(platform).disconnect(c)


def youtube_playlists(slot: str) -> dict:
    """GET /publish/youtube/playlists: the channel's playlists ({"items": [], "connected": False} when not connected).
    A PublishError goes to the caller (the bff answers 502)."""
    with tokens.using(slot):
        if not tokens.token("youtube"):
            return {"items": [], "connected": False}
        acc = (state.accounts().get("youtube") or {}).get("name")
        with http.interactive(), http.client() as c:                    # the dialog waits: one try, short timeouts
            return {"items": _publish.publisher("youtube").playlists(c), "connected": True, "account": acc,
                    "channel": slot or None}


def cancel_now(job: str, post_id: str) -> dict:
    """POST /jobs/{job}/post/{post}/cancel — one call, the person waits."""
    with http.interactive():
        return run.cancel(job, post_id)


def reschedule_now(job: str, post_id: str, at: str) -> dict:
    """POST /jobs/{job}/post/{post}/reschedule — one call, the person waits."""
    with http.interactive():
        return run.reschedule(job, post_id, at)


def refresh_all(job: str, budget_s: float) -> list[str]:
    """POST /jobs/{job}/post/refresh: ask every live post of the job again, ≤ budget_s in all → the problems."""
    problems = []
    end = time.monotonic() + budget_s
    with http.interactive(), http.client() as c:                        # the person waits: no retries, ≤ budget_s in all
        for post in record.load(job)["posts"]:
            if post["state"] not in ("processing", "scheduled", "inbox", "published"):
                continue
            if time.monotonic() > end:
                problems.append(f"{post['platform']}: chưa hỏi kịp — bấm Làm mới lần nữa")
                continue
            try:
                run.refresh(job, post["id"], client=c)
            except publishing.PublishError as exc:
                problems.append(f"{post['platform']}: {exc}")
    return problems
