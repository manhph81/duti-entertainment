"""Engine "Agent chat": what the agent in the chat window has to do now, and the prompt the person pastes there.

  uv run python -m services.orchestrator.agent_work [S08 | 0021]     # jobs waiting for the agent (of a series / one job) + the step

The runner hands a creative step (intake … package) to the agent (state waiting_agent, Runner._hand_to_agent) and takes
the job back when that step's checkpoint is written (_pickup_agent_work); assets / render stay with the runner. The web UI
shows job_prompt on a waiting job and series_prompt on a chat series, so the person does not have to know the commands.
Exit 0 = there is work (printed) · 3 = nothing for the agent right now (printed why) · 1 = unknown id.
"""

from __future__ import annotations

import argparse
import re
import sys

from services.orchestrator.store import Store
from libs.contracts import series

SERIES_RE = re.compile(r"^S[0-9]{2,3}\Z")
JOB_RE = re.compile(r"^[0-9]{4}\Z")
STAGE_LABEL = {"intake": "Brief", "research": "Research", "proposal": "Đề xuất góc", "script": "Kịch bản",
               "scene_plan": "Cảnh", "package": "Caption"}


def job_prompt(jid: str, stage: str | None = None) -> str:
    step = f" — đang chờ bước {stage} ({STAGE_LABEL.get(stage, stage)})" if stage else ""
    return (f"Làm tiếp job {jid} của AI Film Studio (engine Agent chat, gateway đang chạy job này){step}.\n"
            f"1. Dùng skill /produce-video: chạy ./scripts/job.sh next {jid}, đọc director skill của bước đó rồi làm "
            "(ghi artifact, validate schema, checkpoint qua services/orchestrator/checkpoint.py).\n"
            "2. Chỉ làm bước sáng tạo (intake, research, proposal, script, scene_plan, package). Asset / render: gateway "
            "tự chạy — KHÔNG chạy assets.sh / render.sh.\n"
            f"3. Xong 1 bước: chờ ~15 giây rồi chạy uv run python -m services.orchestrator.agent_work {jid} — còn bước chờ agent thì "
            "làm tiếp; báo chờ duyệt thì dừng, để tôi duyệt trên web UI.")


def series_prompt(sid: str) -> str:
    return (f"Làm series {sid} của AI Film Studio bằng Agent chat (gateway tạo từng tập, runner làm asset / render).\n"
            f"Lặp tới khi series {sid} xong:\n"
            f"1. Chạy: uv run python -m services.orchestrator.agent_work {sid} — in job đang chờ agent và bước cần làm.\n"
            "2. Có việc → làm đúng bước đó theo skill /produce-video (./scripts/job.sh next <job>, director skill, "
            "checkpoint qua services/orchestrator/checkpoint.py). Chỉ bước sáng tạo — KHÔNG chạy assets.sh / render.sh.\n"
            "3. Không có việc (runner đang làm asset / render, hoặc chờ tôi duyệt) → chờ 60 giây rồi chạy lại bước 1. "
            "Báo chờ duyệt thì dừng và nhắn tôi duyệt trên web UI; báo series xong thì dừng.")


def waiting(store: Store, ids: set[str] | None = None) -> list[dict]:
    """Jobs handed to the agent ({job, stage}), oldest first; ids = only these."""
    rows = [r for r in store.in_state("waiting_agent") if ids is None or r["job_id"] in ids]
    return [{"job": r["job_id"], "stage": r.get("stage")} for r in sorted(rows, key=lambda r: r.get("updated") or 0)]


def _why_idle(store: Store, jobs: list[str]) -> str:
    """Nothing for the agent: say what the jobs are doing instead."""
    for jid in jobs:
        r = store.get(jid) or {}
        st = r.get("state")
        if st == "waiting_user":
            return f"job {jid} chờ bạn duyệt ({r.get('stage')}) trên web UI — dừng, nhắn người dùng duyệt"
        if st in ("running", "queued"):
            return f"job {jid} đang {'chạy' if st == 'running' else 'xếp hàng'} ({r.get('stage') or '…'}) — runner làm, chờ rồi xem lại"
        if st in ("paused", "failed"):
            return f"job {jid} {st} ({r.get('reason') or r.get('stage') or ''}) — xem trang video, bấm Chạy tiếp nếu cần"
    return ""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="services.orchestrator.agent_work", description="Việc đang chờ agent chat (engine Agent chat)")
    ap.add_argument("target", nargs="?", default="", help="S08 (series) | 0021 (job) | trống = mọi job")
    a = ap.parse_args(argv)
    store = Store()
    ids, jobs, label = None, [], "mọi job"
    if SERIES_RE.match(a.target):
        try:
            data = series.load(a.target)
        except (FileNotFoundError, ValueError):
            print(f"✘ Không có series {a.target}")
            return 1
        jobs = [e["job"] for e in data["episodes"] if e.get("job")]
        ids, label = set(jobs), f"series {a.target}"
        if data["state"] in ("done", "cancelled"):
            print(f"✔ Series {a.target} đã {'xong' if data['state'] == 'done' else 'huỷ'} — dừng.")
            return 3
    elif JOB_RE.match(a.target):
        if not store.get(a.target):
            print(f"✘ Gateway không biết job {a.target}")
            return 1
        ids, jobs, label = {a.target}, [a.target], f"job {a.target}"
    elif a.target:
        print("✘ Dạng S08 (series) hoặc 0021 (job)")
        return 1
    work = waiting(store, ids)
    if not work:
        why = _why_idle(store, list(reversed(jobs)))
        if SERIES_RE.match(a.target) and not why:
            d = series.load(a.target)
            why = {"approved": "đã duyệt, gateway đang tạo tập kế tiếp — chờ vài giây rồi xem lại",
                   "paused": "series tạm dừng — bấm Chạy tiếp trên trang Series",
                   "review": "kế hoạch chờ bạn duyệt trên web UI"}.get(d["state"], f"series đang “{d['state']}”")
        print(f"○ Chưa có việc cho agent ({label}){': ' + why if why else ''}.")
        return 3
    for w in work:
        print(f"▶ Job {w['job']} chờ agent làm bước {w['stage']} ({STAGE_LABEL.get(w['stage'], w['stage'])})")
        print(f"   ./scripts/job.sh next {w['job']}   → đọc director skill, làm bước đó, ghi checkpoint")
    print("Xong bước: chờ ~15 giây (gateway nhận, chạy tiếp) rồi chạy lại lệnh này.")
    return 0


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("agent_work", main))
