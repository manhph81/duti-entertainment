"""OrchestratorPort (ADR-0018 §2): the state changes only the orchestrator may make (AGENTS.md rule 7) — writing a
checkpoint, invalidating later steps, keeping a version, opening a draft / snapshotting a release, filling the timing
of a job — plus the GPU lock and the Claude CLI call that live in the orchestrator since the source.

Signatures are those of the source functions (AI-film-studio studio/checkpoint.py, invalidate.py, versions.py,
releases.py, studio/tools/job.py, studio/gpu.py, gateway/runner.py), unchanged. Adapter: services/orchestrator/port.py.
Reading the same data is not here: libs/contracts/checkpoints.py, pipeline.py, releases.py, versions.py.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class OrchestratorPort(Protocol):
    # stage state (services/orchestrator/checkpoint.py)
    def checkpoint_write(self, job_id: str, stage: str, status: str, *, artifacts: dict[str, str] | None = None,
                         gated: bool = False, human_approved: bool = False, approved_by: str | None = None,
                         feedback: str | None = None, reason: str | None = None, cost_usd: float | None = None,
                         notes: str | None = None, root: Path | None = None) -> dict[str, Any]: ...

    def checkpoint_reset(self, job_id: str, stage: str, reason: str = "", root: Path | None = None) -> bool: ...

    # a step changed: later steps go back to "not done" (services/orchestrator/invalidate.py)
    def invalidate_downstream(self, stage: str, change: str = "structure", job: str | None = None) -> list[str]: ...

    def invalidate_classify(self, job: str, stage: str, old: dict | None, new: dict | None) -> str: ...

    def invalidate_before_change(self, job: str, stage: str, by: str = "", note: str = "",
                                 files: list[str] | None = None) -> dict: ...

    def invalidate_after_change(self, job: str, stage: str, change: str = "structure", by: str = "",
                                old: dict | None = None) -> dict: ...

    # versions / releases (services/orchestrator/versions.py, releases.py)
    def versions_save(self, job: str, stage: str, *, by: str = "", note: str = "", files: list[str] | None = None,
                      move: bool = False) -> str | None: ...

    def releases_open_draft(self, job: str, by: str = "") -> dict: ...

    def releases_ensure_release(self, job: str) -> dict: ...

    # timing of the script / scene plan (services/orchestrator/job.py)
    def job_fill(self, job_id: str, plan_mode: str = "require") -> dict: ...

    # the GPU lock (services/orchestrator/gpu.py)
    def gpu_claim(self, owner: str) -> bool: ...

    def gpu_release(self, owner: str) -> None: ...

    def gpu_holder(self) -> str | None: ...

    def gpu_release_caller(self, service: str) -> list[str]:
        """The GPU `service` claimed over RPC, given back: its process died (ADR-0028, the gateway's supervisor)."""
        ...

    # one creative stage through the Claude CLI (services/orchestrator/runner.py)
    def run_claude(self, prompt: str, timeout_s: int) -> Any:
        """A ClaudeResult: ok, text, quota, auth…"""
        ...

    def agent_work_job_prompt(self, jid, stage=None):
        """services.orchestrator.agent_work.job_prompt"""
        ...

    def agent_work_series_prompt(self, sid):
        """services.orchestrator.agent_work.series_prompt"""
        ...

    def agent_work_waiting(self, store, ids=None):
        """services.orchestrator.agent_work.waiting — Jobs handed to the agent ({job, stage}), oldest first; ids = only these."""
        ...

    def auto_approve_enabled(self, job):
        """services.orchestrator.auto_approve.enabled"""
        ...

    def auto_approve_set_mode(self, job, on, by=''):
        """services.orchestrator.auto_approve.set_mode"""
        ...

    def fixes_length_problem(self, job):
        """services.orchestrator.fixes.length_problem — The render is outside brief ±10 % → {video_s, lo, hi, brief_s, voice_s, gaps_s, script_s, voice}; None otherwise."""
        ...

    def fixes_options(self, job, stage, reason):
        """services.orchestrator.fixes.options"""
        ...

    def fixes_platform_line(self, video_s, plats, brief_s):
        """services.orchestrator.fixes.platform_line — “Độ dài 79s: ✓ TikTok (≤ 10 phút) · ✓ Facebook Reels (≤ 90s) · ✓ YouTube Shorts (≤ 3 phút) — …”"""
        ...

    def invalidate_impact(self, job, stage, change='structure', old=None, new=None):
        """services.orchestrator.invalidate.impact — old / new: the step's artifact before / after (a script edited by hand) — makes the voice part exact."""
        ...

    def orphans_cached(self, ttl_s=5.0):
        """services.orchestrator.orphans.cached — scan() at most every ttl_s — the runner / task ticks and the status poll call it every few seconds."""
        ...

    def orphans_forget(self):
        """services.orchestrator.orphans.forget"""
        ...

    def orphans_scan(self, owner_pid=None, rows=None):
        """services.orchestrator.orphans.scan — Process trees of studio work NOT under owner_pid (default: this process = the gateway)."""
        ...

    def releases_discard(self, job):
        """services.orchestrator.releases.discard — Throw the draft away: the job folder becomes the current release again (the draft's files go to versions/)."""
        ...

    def releases_publish(self, job, by='', note=''):
        """services.orchestrator.releases.publish"""
        ...

    def series_run_act(self, sid, action, runner=None):
        """services.orchestrator.series_run.act — pause | resume | skip (the failed / current episode) — the runner's tick does the rest."""
        ...

    def series_run_set_budget(self, sid, max_tokens):
        """services.orchestrator.series_run.set_budget"""
        ...

    def series_run_set_channel(self, sid, cid):
        """services.orchestrator.series_run.set_channel — Channel of the series (docs/CHANNEL-PLAN.md P1): episodes NOT made yet follow the new one. An episode job that exists"""
        ...

    def series_run_set_engine(self, runner, sid, plan):
        """services.orchestrator.series_run.set_engine — Engine / model of the planning and of the episodes NOT made yet (plan = engine.check_plan output; {} = config /"""
        ...

    def series_run_set_music(self, sid, music):
        """services.orchestrator.series_run.set_music — Music of the episodes NOT made yet: None (config) | "ai" | "library" | a library track."""
        ...

    def series_run_set_retry(self, sid, auto_retry, on_fail):
        """services.orchestrator.series_run.set_retry"""
        ...

    def steps_preview(self, job, stage, data):
        """services.orchestrator.steps.preview — Dry run: is it valid, what would become "chưa làm", QA of a script (a warning, never blocking)."""
        ...

    def steps_restore(self, job, stage, vid):
        """services.orchestrator.steps.restore"""
        ...

    def steps_save(self, job, stage, data, by='UI'):
        """services.orchestrator.steps.save"""
        ...

    def task_kind_labels(self) -> dict[str, str]:
        """{kind: label} of the UI task whitelist (services/orchestrator/tasks.py KINDS)."""
        ...

    def trace_summary(self, job: str, days: int | None = None) -> dict:
        """services.orchestrator.trace: {job, spans, stages, total} — time / model calls / tokens / cost per stage (ADR-0031)."""
        ...

    def engine_start(self, runner, publish=None, recover=None):
        """The Temporal engine (stop() at shutdown) around `runner` — the only orchestrator (ADR-0030); no Temporal → SystemExit."""
        ...
