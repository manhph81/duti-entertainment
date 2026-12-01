"""Tự đăng chọn lúc tạo video (ADR-0036): projects/<job>/publish_auto.json — read / written by the bff (the person's
choice in the app, "Duyệt & đăng") and by the gateway tick services/orchestrator/auto_publish.py.

Only a person in the app turns it on (enabled_by "human", source "app"); a file that says otherwise is ignored. A
video is posted only after a person approved the final cut: the "Duyệt & đăng" button (approved_by "human" here), or
the build stage's own checkpoint approved by a person.
"""

from __future__ import annotations

import datetime as dt

from libs.contracts import checkpoints, pipeline
from libs.platform import artifacts

FILE = "publish_auto.json"
SCHEMA = "publish_auto"
PLATFORMS = ("youtube", "facebook", "tiktok")
STATES = ("waiting", "awaiting_approval", "started", "blocked", "off")


class AutoPublishError(ValueError):
    """Shown as is (400 / 409)."""


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def load(job: str) -> dict | None:
    try:
        return artifacts.store().read_json(job, FILE, default=None)
    except ValueError:
        return None


def _save(job: str, data: dict) -> dict:
    artifacts.store().write_json(job, FILE, data, schema=SCHEMA)
    return data


def active(data: dict | None) -> bool:
    """On, and turned on by a person in the app — anything else never posts."""
    return bool(data and data.get("enabled") and data.get("enabled_by") == "human" and data.get("source") == "app")


def enable(job: str, platforms: list[str], privacy: dict | None = None, at: str | None = None) -> dict:
    plats = [p for p in PLATFORMS if p in set(platforms or [])]
    if not plats:
        raise AutoPublishError("Chọn ít nhất một nền tảng để tự đăng")
    unknown = set(platforms or []) - set(PLATFORMS)
    if unknown:
        raise AutoPublishError(f"Nền tảng không hợp lệ: {', '.join(sorted(unknown))}")
    priv = {k: v for k, v in (privacy or {}).items() if k in plats and k in ("youtube", "tiktok") and v}
    data = {"enabled": True, "enabled_by": "human", "source": "app", "enabled_at": _now(), "platforms": plats,
            "privacy": priv, "at": (at or None), "state": "waiting", "approved_by": None, "approved_at": None,
            "note": None, "task": None}
    try:
        return _save(job, data)
    except ValueError as exc:                       # schema: a privacy value the platform does not have
        raise AutoPublishError(f"Thiết lập tự đăng không hợp lệ: {exc}") from exc


def disable(job: str) -> dict | None:
    data = load(job)
    if not data:
        return None
    return _save(job, {**data, "enabled": False, "state": "off"})


def update(job: str, **changes) -> dict:
    data = load(job) or {}
    return _save(job, {**data, **changes})


def approve(job: str) -> dict:
    """The person pressed "Duyệt & đăng" on the finished video."""
    data = load(job)
    if not active(data):
        raise AutoPublishError("Job này không bật tự đăng")
    if data["state"] == "started":
        raise AutoPublishError("Đã giao đăng rồi — xem tiến trình trong Đăng bài")
    return _save(job, {**data, "approved_by": "human", "approved_at": _now(), "state": "awaiting_approval", "note": None})


def final_stage(job: str) -> str | None:
    """The stage that makes final.mp4 (outputs render_report): compose (shorts-viral) / render (animation)."""
    for s in pipeline.pipeline(job).get("stages") or []:
        if "render_report" in (s.get("outputs") or []):
            return s["name"]
    return None


def final_by_human(job: str, data: dict | None = None) -> bool:
    data = data if data is not None else load(job)
    if data and data.get("approved_by") == "human":
        return True
    st = final_stage(job)
    cp = checkpoints.read(job, st) if st else None
    return bool(cp and cp.get("status") == "completed" and cp.get("approved_by") == "human")


def task_params(job: str, data: dict) -> dict:
    """The "publish" task's params — the same shape the Đăng bài dialog sends (apps/app/src/lib/publish.ts postParams)."""
    out: dict = {"job": job, "to": ",".join(data["platforms"]), "confirmed": "1"}
    if data.get("privacy"):
        out["privacy"] = dict(data["privacy"])
    if data.get("at"):
        out["at"] = data["at"]
    return out
