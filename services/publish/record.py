"""projects/<job>/publish.json (schemas/publish.schema.json): one line per post, never overwritten by a new post.

  load(job)                         {"posts": [...]} ({"posts": []} when the job never posted)
  add(job, platform, release, …)    new post (state uploading) → the post
  update(job, post_id, **fields)    change one post (state, remote_id, url, upload offset, error…)
  active(job, platform, release)    the post that blocks posting that release there again (or None)

Writes are atomic (temp file + os.replace) under a lock, and validated before they land. The file is not part of a
release snapshot (services/orchestrator/releases.SNAPSHOT): discarding a draft never forgets what is already online.
"""

from __future__ import annotations

import datetime as dt
import fcntl
import json
import os
import secrets
from contextlib import contextmanager
from pathlib import Path

from libs.platform.env import save_json
from libs.platform.platform import data_dir
from libs.contracts.schemas import validate
from services.publish.repo import FILE, post_path as path, posts_load as load, posts_locked as _locked, posts_save as _save  # noqa: F401,E501 (ADR-0021)

# a post in one of these states is online, on its way, or waiting in the TikTok inbox → do not post the same again
ACTIVE = ("uploading", "processing", "scheduled", "inbox", "published")


def _now() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def slot_of(rec: dict | None) -> str:
    """The account slot a recorded post was made with ('' = the studio's account; posts made before P3 too)."""
    return ((rec or {}).get("account") or {}).get("channel") or ""


def active(job: str, platform: str, release: int | None) -> dict | None:
    for post in reversed(load(job)["posts"]):
        if post["platform"] == platform and post["release"] == release and post["state"] in ACTIVE:
            return post
    return None


def add(job: str, platform: str, release: int | None, *, by: str = "human", **fields) -> dict:
    now = _now()
    post = {"id": f"p{secrets.token_hex(4)}", "platform": platform, "release": release, "state": "uploading",
            "at": now, "updated": now, "by": by, **fields}
    with _locked(job):
        data = load(job)
        data["posts"].append(post)
        _save(job, data)
    return post


def update(job: str, post_id: str, **fields) -> dict:
    with _locked(job):
        data = load(job)
        for post in data["posts"]:
            if post["id"] == post_id:
                post.update(fields, updated=_now())
                _save(job, data)
                return post
    raise KeyError(f"Không có bài {post_id} trong {path(job)}")
