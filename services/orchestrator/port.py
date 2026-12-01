"""OrchestratorPort adapter, in-process (ADR-0018 §2): each method calls the orchestrator function it is named after.

Module attributes are looked up at call time, so a test that patches e.g. checkpoint.write still applies.
"""

from __future__ import annotations

import os

from pathlib import Path

from services.orchestrator import checkpoint, gpu, invalidate, releases, versions
from services.orchestrator import job as jobcli
from services.orchestrator import agent_work as _agent_work
from services.orchestrator import auto_approve as _auto_approve
from services.orchestrator import fixes as _fixes
from services.orchestrator import invalidate as _invalidate
from services.orchestrator import orphans as _orphans
from services.orchestrator import releases as _releases
from services.orchestrator import series_run as _series_run
from services.orchestrator import steps as _steps


class OrchestratorAdapter:
    def checkpoint_write(self, job_id: str, stage: str, status: str, *, artifacts: dict[str, str] | None = None,
                         gated: bool = False, human_approved: bool = False, approved_by: str | None = None,
                         feedback: str | None = None, reason: str | None = None, cost_usd: float | None = None,
                         notes: str | None = None, root: Path | None = None) -> dict:
        return checkpoint.write(job_id, stage, status, artifacts=artifacts, gated=gated, human_approved=human_approved,
                                approved_by=approved_by, feedback=feedback, reason=reason, cost_usd=cost_usd,
                                notes=notes, root=root)

    def checkpoint_reset(self, job_id: str, stage: str, reason: str = "", root: Path | None = None) -> bool:
        return checkpoint.reset(job_id, stage, reason, root)

    def invalidate_downstream(self, stage: str, change: str = "structure", job: str | None = None) -> list[str]:
        return invalidate.downstream(stage, change, job)

    def invalidate_classify(self, job: str, stage: str, old: dict | None, new: dict | None) -> str:
        return invalidate.classify(job, stage, old, new)

    def invalidate_before_change(self, job: str, stage: str, by: str = "", note: str = "",
                                 files: list[str] | None = None) -> dict:
        return invalidate.before_change(job, stage, by, note, files)

    def invalidate_after_change(self, job: str, stage: str, change: str = "structure", by: str = "",
                                old: dict | None = None) -> dict:
        return invalidate.after_change(job, stage, change, by, old)

    def versions_save(self, job: str, stage: str, *, by: str = "", note: str = "", files: list[str] | None = None,
                      move: bool = False) -> str | None:
        return versions.save(job, stage, by=by, note=note, files=files, move=move)

    def releases_open_draft(self, job: str, by: str = "") -> dict:
        return releases.open_draft(job, by)

    def releases_ensure_release(self, job: str) -> dict:
        return releases.ensure_release(job)

    def job_fill(self, job_id: str, plan_mode: str = "require") -> dict:
        return jobcli.fill(job_id, plan_mode)

    def gpu_claim(self, owner: str) -> bool:
        ok = gpu.claim(owner)
        from libs.common import rpc
        if ok and rpc.caller():                             # claimed by another process (ADR-0028)
            gpu.note_caller(owner, rpc.caller())
        return ok

    def gpu_release_caller(self, service: str) -> list[str]:
        return gpu.release_caller(service)

    def gpu_release(self, owner: str) -> None:
        return gpu.release(owner)

    def gpu_holder(self) -> str | None:
        return gpu.holder()

    def run_claude(self, prompt: str, timeout_s: int):
        from services.orchestrator import runner
        return runner.run_claude(prompt, timeout_s)

    def agent_work_job_prompt(self, jid, stage=None):
        return _agent_work.job_prompt(jid, stage)

    def agent_work_series_prompt(self, sid):
        return _agent_work.series_prompt(sid)

    def agent_work_waiting(self, store, ids=None):
        return _agent_work.waiting(store, ids)

    def auto_approve_enabled(self, job):
        return _auto_approve.enabled(job)

    def auto_approve_set_mode(self, job, on, by=''):
        return _auto_approve.set_mode(job, on, by)

    def fixes_length_problem(self, job):
        return _fixes.length_problem(job)

    def fixes_options(self, job, stage, reason):
        return _fixes.options(job, stage, reason)

    def fixes_platform_line(self, video_s, plats, brief_s):
        return _fixes.platform_line(video_s, plats, brief_s)

    def invalidate_impact(self, job, stage, change='structure', old=None, new=None):
        return _invalidate.impact(job, stage, change, old, new)

    def orphans_cached(self, ttl_s=5.0):
        return _orphans.cached(ttl_s)

    def orphans_forget(self):
        return _orphans.forget()

    def orphans_scan(self, owner_pid=None, rows=None):
        return _orphans.scan(owner_pid, rows)

    def releases_discard(self, job):
        return _releases.discard(job)

    def releases_publish(self, job, by='', note=''):
        return _releases.publish(job, by, note)

    def series_run_act(self, sid, action, runner=None):
        return _series_run.act(sid, action, runner)

    def series_run_set_budget(self, sid, max_tokens):
        return _series_run.set_budget(sid, max_tokens)

    def series_run_set_channel(self, sid, cid):
        return _series_run.set_channel(sid, cid)

    def series_run_set_engine(self, runner, sid, plan):
        return _series_run.set_engine(runner, sid, plan)

    def series_run_set_music(self, sid, music):
        return _series_run.set_music(sid, music)

    def series_run_set_retry(self, sid, auto_retry, on_fail):
        return _series_run.set_retry(sid, auto_retry, on_fail)

    def steps_preview(self, job, stage, data):
        return _steps.preview(job, stage, data)

    def steps_restore(self, job, stage, vid):
        return _steps.restore(job, stage, vid)

    def steps_save(self, job, stage, data, by='UI'):
        return _steps.save(job, stage, data, by)

    def task_kind_labels(self) -> dict[str, str]:
        """{kind: label} of the UI task whitelist (the bff lists them; was {k: v.label for k, v in tasks.KINDS.items()})."""
        from services.orchestrator import tasks
        return {k: v.label for k, v in tasks.KINDS.items()}

    def trace_summary(self, job: str, days: int | None = None) -> dict:
        """The per-stage summary of `services.orchestrator.trace <job> --summary` as data (the bff's GET /jobs/{id}/trace)."""
        from services.orchestrator import trace
        spans = trace.spans_of(job, days)
        return {"job": job, "spans": len(spans), **trace.summary(spans)}

    def engine_start(self, runner, publish=None, recover=None):
        """Start the sole Temporal orchestrator (ADR-0030); fail with hosted connection or local install guidance."""
        from libs.platform.env import read_dotenv
        from services.orchestrator import temporal_dev, temporal_worker
        if os.environ.get("DUTI_ORCHESTRATOR") or read_dotenv().get("DUTI_ORCHESTRATOR"):
            print("⚠ DUTI_ORCHESTRATOR trong .env không còn tác dụng (ADR-0030: studio luôn chạy Temporal) — xoá dòng đó",
                  flush=True)
        external = bool(os.environ.get("TEMPORAL_ADDRESS", "").strip())
        up = temporal_worker.server_up(wait_s=30.0 if external else 0.0)
        if not temporal_dev.BIN.is_file() and not up:
            raise SystemExit(
                "orchestrator: không kết nối được Temporal. Hosted/Render: cấu hình TEMPORAL_ADDRESS "
                "(host:7233), TEMPORAL_NAMESPACE và TEMPORAL_API_KEY nếu dùng API key trong Environment/Secrets; "
                "local: chạy ./scripts/temporal.sh install (hoặc ./run.sh, bước 5c tự tải). "
                "Studio không còn chạy bằng thread (ADR-0030)."
            )
        return temporal_worker.Engine(runner, publish=publish, recover=recover).start(start_server=not external)   # G4.3a · G4.5
