"""Chấp nhận rủi ro QA (ADR-0064): projects/<job>/qa/accepted_risks.json — the creative steps a PERSON let go on although
their QA blocked them (the step's last output was written by a model of this machine and is valid JSON / schema).

{stages: {<stage>: {by: "human", at, engine, model, issues: [the blocking issues], score, files: {<rel>: sha256}}}}

An entry counts only while the step's files are the ones accepted (`files` hashes): a redo, a manual edit, a restore
or an invalidation writes other files, so the acceptance is gone without anyone having to remember to drop it (the
stale entry is pruned at the next accept). Written by services/orchestrator (Runner._fix "accept_qa"); read by the
publish checks (a warning on Đăng bài, never posted by itself — auto publish / series PB8 stop) and the job page.
"""

from __future__ import annotations

import datetime as dt
import hashlib

from libs.platform import artifacts

FILE = "qa/accepted_risks.json"
SCHEMA = "accepted_risks"
FIX_ID = "accept_qa"
STAGE_LABEL = {"intake": "Brief", "research": "Research", "proposal": "Góc", "script": "Kịch bản", "scene_plan": "Phân cảnh",
               "package": "Caption", "animation_plan": "Phân cảnh hoạt hình"}


def _hash(job: str, rel: str) -> str | None:
    try:
        text = artifacts.store().read_text(job, rel, default=None)
    except ValueError:                                  # not UTF-8 text: not an output the runner validates
        return None
    return hashlib.sha256(text.encode("utf-8")).hexdigest() if text is not None else None


def load(job: str) -> dict:
    """{stage: entry} as written (stale ones too)."""
    try:
        data = artifacts.store().read_json(job, FILE, default=None)
    except ValueError:
        return {}
    stages = data.get("stages") if isinstance(data, dict) else None
    return stages if isinstance(stages, dict) else {}


def _current(job: str, entry: dict) -> bool:
    files = entry.get("files") or {}
    return bool(files) and all(_hash(job, rel) == h for rel, h in files.items())


def active(job: str) -> dict:
    """{stage: entry} — the acceptances whose files are still the accepted ones."""
    return {st: e for st, e in load(job).items() if isinstance(e, dict) and _current(job, e)}


def accept(job: str, stage: str, files: list[str], *, engine: str, model: str | None, issues: list[str],
           score: int | float | None = None) -> dict:
    """A person accepted the step as it is (the runner checked it may be). Stale entries are dropped."""
    data = active(job)
    data[stage] = {"by": "human", "at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
                   "engine": engine, "model": model or None, "issues": [str(i)[:500] for i in issues][:20] or ["?"],
                   "score": score, "files": {rel: _hash(job, rel) for rel in files if _hash(job, rel)}}
    artifacts.store().write_json(job, FILE, {"stages": data}, schema=SCHEMA)
    return data[stage]


def summary(job: str) -> str:
    """"Kịch bản (3 lỗi chặn)" · … — "" when nothing accepted."""
    return " · ".join(f"{STAGE_LABEL.get(st, st)} ({len(e.get('issues') or [])} lỗi chặn)" for st, e in active(job).items())
