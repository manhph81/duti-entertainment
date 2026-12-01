"""Non-secret publishing state of this machine, in <data_dir>/_publish/ (tokens stay in .env — tokens.py).

  accounts.json  {platform: {id, name, at}} — which channel / Page / TikTok account is connected (shown in status);
                 accounts of a channel (tokens.using(<channel>)): {"channels": {<channel>: {platform: {id, name, at}}}}
  quota.json     {"youtube": {"day": "2026-11-25", "used": 1600}} — YouTube units used on the current Pacific day
"""

from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path
from zoneinfo import ZoneInfo

from libs.platform.env import save_json
from services.publish.repo import DIR, state_file as _file, state_load as _load, state_save as _save  # noqa: F401 (ADR-0021)

YOUTUBE_DAY_TZ = ZoneInfo("America/Los_Angeles")     # YouTube quota resets at midnight Pacific time


def accounts(slot: str | None = None) -> dict:
    """{platform: account} of the current account slot (services/publish/tokens.using) or of `slot`."""
    from services.publish import tokens
    s = tokens.current() if slot is None else slot
    data = _load("accounts.json")
    if s:
        return dict((data.get("channels") or {}).get(s) or {})
    return {k: v for k, v in data.items() if k != "channels"}


def set_account(platform: str, account: dict | None) -> None:
    from services.publish import tokens
    s = tokens.current()
    data = _load("accounts.json")
    box = data.setdefault("channels", {}).setdefault(s, {}) if s else data
    if account:
        box[platform] = {**account, "at": dt.datetime.now().astimezone().isoformat(timespec="seconds")}
    else:
        box.pop(platform, None)
    if s and not box:
        data["channels"].pop(s, None)
    if not data.get("channels"):
        data.pop("channels", None)
    _save("accounts.json", data)


def youtube_day(now: dt.datetime | None = None) -> str:
    return (now or dt.datetime.now(dt.timezone.utc)).astimezone(YOUTUBE_DAY_TZ).date().isoformat()


def quota_used(platform: str = "youtube", now: dt.datetime | None = None) -> int:
    q = _load("quota.json").get(platform) or {}
    return int(q.get("used") or 0) if q.get("day") == youtube_day(now) else 0


def add_quota(units: int, platform: str = "youtube", now: dt.datetime | None = None) -> int:
    data = _load("quota.json")
    used = quota_used(platform, now) + int(units)
    data[platform] = {"day": youtube_day(now), "used": used}
    _save("quota.json", data)
    return used
