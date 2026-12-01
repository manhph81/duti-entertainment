"""Events of the studio as typed messages (ADR-0020): the catalog that turns a row of the orchestrator's event log
(`events(ts, job_id, kind, detail)`, kinds and detail formats as in AI-film-studio) into an envelope

  {"type", "version", "id", "at", "job_id", "source", "data"}

validated by libs/contracts/messages/<type>.v<version>.schema.json.

Producer: services/orchestrator/store.py Store.log() writes the message next to the row (column `msg`, the outbox G4
reads). Consumers read Store.messages(): a row without `msg` (a database from before G3.4, a test inserting rows)
gets its message from the same catalog, so old jobs read the same. The rows and their `detail` text stay as they
were: /api/events and the web UI do not change.
"""

from __future__ import annotations

import datetime as dt
import json
import re

VERSION = 1

# legacy kind → (type, source). state:<s> and <loop>_tick_error are patterns (see _type()).
KINDS = {
    "created": ("JobCreated", "orchestrator"),
    "deleted": ("JobDeleted", "orchestrator"),
    "started": ("JobStarted", "orchestrator"),
    "failed": ("JobFailed", "orchestrator"),
    "stopped": ("JobStopped", "orchestrator"),
    "push": ("LinePushed", "orchestrator"),
    "release": ("ReleasePublished", "bff"),
    "public_url": ("PublicUrlChanged", "bff"),
    "runner_error": ("RunnerError", "edge"),
    "agent_lane_error": ("RunnerError", "edge"),
    "ignored_user": ("LineEventIgnored", "edge"),
    "duplicate_event": ("LineEventIgnored", "edge"),
    "agent": ("AgentActed", "bff"),               # ADR-0051: what an agent did through the MCP server (not a person)
}
TYPES = ("JobCreated", "JobDeleted", "JobStarted", "JobStateChanged", "ApprovalRequested", "JobFailed", "JobStopped",
         "LinePushed", "ReleasePublished", "PublicUrlChanged", "RunnerError", "LineEventIgnored", "AgentActed")
_TICK = re.compile(r"^(\w+)_tick_error\Z")
_RELEASE = re.compile(r"\bv(\d+)\b")


def _type(kind: str) -> tuple[str, str]:
    if kind == "state:waiting_user":
        return "ApprovalRequested", "orchestrator"
    if kind.startswith("state:"):
        return "JobStateChanged", "orchestrator"
    if _TICK.match(kind):
        return "RunnerError", "edge"
    if kind in KINDS:
        return KINDS[kind]
    raise KeyError(f"event kind {kind!r} has no message type (libs/contracts/events.py, ADR-0020)")


def _data(kind: str, detail: str) -> dict:
    if kind.startswith("state:"):
        return {"state": kind[6:], "note": detail}
    if kind in ("failed", "stopped"):
        stage, reason, rest = (detail.split("|", 2) + ["", ""])[:3]
        return {"stage": stage, "reason": reason, "detail": rest}
    if kind == "push":
        if detail.startswith("lifecycle:"):
            return {"lifecycle": detail[len("lifecycle:"):]}
        try:
            types = json.loads(detail)
        except ValueError:
            types = None
        return {"message_types": [str(t) for t in types]} if isinstance(types, list) else {"note": detail}
    if kind == "release":
        m = _RELEASE.search(detail)
        return {"version": int(m.group(1)) if m else None, "note": detail}
    if kind == "public_url":
        return {"url": None if detail == "(xoá)" else detail}
    if kind in ("runner_error", "agent_lane_error") or _TICK.match(kind):
        loop = {"runner_error": "runner", "agent_lane_error": "agent_lane"}.get(kind) or _TICK.match(kind).group(1) + "_tick"
        return {"loop": loop, "trace": detail}
    if kind in ("ignored_user", "duplicate_event"):
        return {"why": kind, "ref": detail}
    if kind == "agent":
        return {"by": "agent", "client": "mcp", "action": detail}
    return {}


def from_log(kind: str, job_id: str | None, detail: str, ts: float, mid: str) -> dict:
    """The message of one event-log row (pure: the same row always gives the same message)."""
    typ, source = _type(kind)
    at = dt.datetime.fromtimestamp(float(ts), dt.timezone.utc).isoformat().replace("+00:00", "Z")
    return {"type": typ, "version": VERSION, "id": mid, "at": at, "job_id": job_id, "source": source,
            "data": _data(kind, detail or "")}


def from_row(row: dict) -> dict:
    """A row of Store.events() → its message: the stored one, else built from the row (id "row-<id>")."""
    if row.get("msg"):
        return json.loads(row["msg"])
    return from_log(row["kind"], row.get("job_id"), row.get("detail") or "", row["ts"], f"row-{row['id']}")


def state_of(msg: dict) -> str | None:
    """The job state a JobStateChanged / ApprovalRequested message says the job entered, else None."""
    if msg["type"] in ("JobStateChanged", "ApprovalRequested"):
        return msg["data"]["state"]
    return None
