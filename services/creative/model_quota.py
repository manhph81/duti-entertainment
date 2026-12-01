"""Models out of their day quota (owner 2026-12-09, job 0061): local_agent.complete skips them until the quota comes back.

Each call used to try the main model and every model dự phòng in order, even when the first ones had already answered
"⛔ hết quota NGÀY" a minute before: one failed call each, every chapter, all day. Now a model whose call ends in
error_kind "quota_day" is written to projects/_models/quota_day.json with the time its quota comes back (the gateway's
"reset khoảng 10/12 08:00", else the next limits.resume_time), and is not called again before that time.

The file is shared by every job and every process (gateway, creative worker, stage CLI): one account's day quota is
the same for all jobs. A record past its time is dropped on the next write."""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import time
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from libs.platform import PROJECT_ROOT
from libs.platform.env import save_json
from libs.platform.platform import data_dir

DATED_RE = re.compile(r"reset[^0-9]{0,15}(\d{1,2})/(\d{1,2})\s+(\d{1,2}):(\d{2})", re.I)   # "reset khoảng 10/12 08:00"
TIME_RE = re.compile(r"reset[^0-9]{0,15}(\d{1,2}):(\d{2})", re.I)                          # "resets at 08:00"


def _path() -> Path:
    """$STUDIO_MODEL_QUOTA (tests), else projects/_models/quota_day.json."""
    raw = os.environ.get("STUDIO_MODEL_QUOTA", "").strip()
    return Path(raw).expanduser() if raw else data_dir() / "_models" / "quota_day.json"


def _limits() -> dict:
    cfg = yaml.safe_load((PROJECT_ROOT / "config" / "studio.yaml").read_text(encoding="utf-8")) or {}
    return cfg.get("limits") or {}


def _load() -> dict[str, float]:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {str(k): float(v) for k, v in data.items() if isinstance(v, (int, float))} if isinstance(data, dict) else {}


def reset_at(error: str, now: float | None = None) -> float:
    """When the model's day quota comes back: the time in its error message, else the next limits.resume_time."""
    lim = _limits()
    tz = ZoneInfo(lim.get("timezone", "Asia/Ho_Chi_Minh"))
    t_now = dt.datetime.fromtimestamp(time.time() if now is None else now, tz)
    m = DATED_RE.search(error or "")
    if m:
        day, month, hh, mm = (int(x) for x in m.groups())
        try:
            t = t_now.replace(month=month, day=day, hour=hh % 24, minute=mm, second=0, microsecond=0)
        except ValueError:
            t = None
        if t is not None:
            if t < t_now - dt.timedelta(days=180):              # "02/01" read in late December
                t = t.replace(year=t.year + 1)
            return t.timestamp()
    m = TIME_RE.search(error or "")
    hh, mm = (int(m.group(1)), int(m.group(2))) if m else (int(x) for x in lim.get("resume_time", "08:00").split(":"))
    t = t_now.replace(hour=hh % 24, minute=mm, second=0, microsecond=0)
    if t <= t_now:
        t += dt.timedelta(days=1)
    return t.timestamp()


def mark(model: str, error: str, now: float | None = None) -> float:
    """The model answered "out of day quota": skip it until reset_at(error). → that time."""
    now = time.time() if now is None else now
    until = reset_at(error, now)
    data = {k: v for k, v in _load().items() if v > now}
    data[model] = until
    save_json(_path(), data)
    return until


def until(model: str, now: float | None = None) -> float | None:
    """The time the model's day quota comes back, if it is still out of quota; else None."""
    t = _load().get(model)
    return t if t is not None and t > (time.time() if now is None else now) else None


def active() -> dict[str, str]:
    """Models still out of their day quota → when it comes back ('08:00 10/12') — the model pickers (ADR-0058)."""
    now = time.time()
    return {m: when(t) for m, t in _load().items() if t > now}


def when(t: float) -> str:
    """'08:00 10/12' in limits.timezone — for logs and the failure banner."""
    return dt.datetime.fromtimestamp(t, ZoneInfo(_limits().get("timezone", "Asia/Ho_Chi_Minh"))).strftime("%H:%M %d/%m")
