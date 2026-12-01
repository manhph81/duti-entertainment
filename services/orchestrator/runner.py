"""LINE runner: drives one job at a time through pipelines/shorts-viral.yaml.

Token rule (user decision 2026-11-13): Claude is called ONCE per creative stage via
`claude -p` (bounded by a timeout) and exits. Long steps (assets, render) are plain
subprocesses — no AI session is kept open while images render.

Gates over LINE: `line.gates` (default proposal + assets). Other gated stages are
auto-approved when automatic QA passes; the checkpoint records it ("auto: …").
"""

from __future__ import annotations

import contextvars
import datetime as dt
import inspect
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable
from zoneinfo import ZoneInfo

import yaml

from libs.common import line_messages as line_api         # message builders (ADR-0018); the client is injected
from libs.contracts.notify import LineSender
from libs.common import media_urls as media      # signed /media links (ADR-0018)
from libs.contracts.commands import HELP, Command
from services.orchestrator.store import Store
from libs.platform import PROJECT_ROOT, daily_limit
from services.orchestrator import auto_approve, checkpoint, gpu, orphans, outgoing, releases
from libs.common import ports                              # qa (script / hook / captions / links): ADR-0018
from libs.contracts import engines                         # the stage's call context (ADR-0027)
from libs.platform import trace                            # spans + JSON log of the job (ADR-0031)
from libs.platform import capabilities, container         # native-only steps in Docker (ADR-0011 / ADR-0038)
from libs.contracts import series                 # episode_of: read side (ADR-0018)
from libs.contracts import channels               # a new job's audience: its channel's profile (owner 2026-12-01)
from libs.platform import result as studio_result
from libs.platform.env import ffprobe, load_json, save_json
from libs.platform.platform import data_dir, display_paths
from libs.contracts.schemas import has_schema, validate
from services.orchestrator import job as jobcli
from libs.contracts import music_library                  # the music library: read side (ADR-0018)
from libs.common.timecode import fmt as tfmt, parse_time   # shared kernel (ADR-0018)

from libs.contracts.pipeline import CREATIVE  # noqa: E402,F401  (read side, ADR-0018)
# brief keys the studio sets (series, Tạo video, job new): an intake step by a model never changes them
BRIEF_FIXED = ("pipeline", "cast", "aspect", "channel", "mode", "language")   # mode: ADR-0043 · language: ADR-0049
# The topic the person entered is kept through intake when it was given (skills/directors/intake.md "giữ nguyên đúng chủ
# đề"): with a channel picked, the # KÊNH block ("Nói với đúng 1 người: <the channel's audience>") led qwen3:8b to rewrite
# the topic toward the channel's audience (owner 2026-12-10). Empty = the model writes one, as the skill says. Not
# duration_s: a job made without one gets the default 60 and intake sets the real length (a cartoon: 15 s — golden flow 9).
BRIEF_KEPT_IF_SET = ("topic",)


def _keep_brief(store, jid: str, fixed: dict, dropped: list[str]) -> None:
    """Put the studio's keys of the brief back after the model wrote it — BEFORE the schema check: job 0064 (qwen3:8b)
    wrote channel "sống-khéo" (the channel's name, not its id) and a cast, and failed the schema 4 times; the keys were
    only put back after a step that passed."""
    brief = store.read_json(jid, "brief.json", default=None)
    if not isinstance(brief, dict):
        return
    kept = {**{k: v for k, v in brief.items() if k not in dropped}, **fixed}
    if kept != brief:
        store.write_json(jid, "brief.json", kept)
# The steps the runner does itself (no model) are declared in the job's pipeline yaml as `tool:` (ADR-0059; cartoon:
# pipelines/animation.yaml — services/media/anim_job.py, scripts/anim.sh · story-dub: services/media/dub.py, scripts/dub.sh).
# A tool's `native` {task, program, made}: a step that needs the native machine (VieNeu / HyperFrames / Demucs) — its task
# kind (config/capabilities.yaml `tasks`) and the program it needs. In the Docker stack (ADR-0038: same projects/ as the
# native studio) the runner never starts it: it takes what the native command already made, or waits for the person
# to run it (never a failure).
TOOL_PIPELINE = "animation"      # a job without brief.pipeline handed to _anim_step (the tests of the source) is a cartoon
QUOTA_RE = re.compile(r"usage limit|limit reached|rate.?limit|quota|out of credits|credit balance", re.I)
AUTH_RE = re.compile(r"failed to authenticate|not logged in|oauth .*expired|invalid api key|please run /login", re.I)
RESET_RE = re.compile(r"reset[s]?\s+(?:at\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", re.I)


# ClaudeResult crosses the RPC (ADR-0028: creative's series_plan asks run_claude): libs, word for word
from libs.contracts.engines import ClaudeResult  # noqa: E402,F401


from libs.contracts.studio_config import config  # noqa: E402,F401  (read side, ADR-0018)
from libs.platform import artifacts


def claude_allowed_tools(jobs_dir: Path | None = None) -> list[str]:
    """Tools for `claude -p`. File writes are limited to the job folders: research reads untrusted web pages,
    and the runner later executes scripts/ and studio/ — the agent must not be able to change them.

    `//abs/path/**` = absolute path rule (Claude Code permission syntax); Edit rules cover every file-editing tool.
    """
    jobs = f"//{str((jobs_dir or data_dir()).resolve()).lstrip('/')}/**"
    return ["Read", "Glob", "Grep", "WebSearch", "WebFetch", f"Edit({jobs})", f"Write({jobs})",
            "Bash(uv run python -m studio:*)", "Bash(./scripts/job.sh:*)"]


def run_claude(prompt: str, timeout_s: int) -> ClaudeResult:
    """One headless Claude Code call in the project dir. Never interactive, no session kept.

    Permission mode `default` (not acceptEdits): in -p mode anything outside --allowedTools is denied,
    so edits are only possible inside the job folders.
    """
    exe = shutil.which("claude")
    if not exe:
        return ClaudeResult(False, "Không tìm thấy lệnh `claude` (Claude Code CLI)")
    cmd = [exe, "-p", prompt, "--output-format", "json", "--permission-mode", "default",
           "--allowedTools", ",".join(claude_allowed_tools()), "--no-session-persistence"]
    call = engines.current()                                    # the stage's call context (ADR-0027)
    if call.get("engine") == "claude" and call.get("model"):
        cmd += ["--model", call["model"]]                          # sonnet | opus | haiku (services/creative/engine.py)
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    try:
        p = subprocess.run(cmd, cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=timeout_s, env=env)
    except subprocess.TimeoutExpired:
        return ClaudeResult(False, f"Claude chạy quá {timeout_s}s — đã dừng")
    out = (p.stdout or "") + (p.stderr or "")
    try:
        data = json.loads(p.stdout)
        text, is_err = str(data.get("result", "")), bool(data.get("is_error"))
    except (json.JSONDecodeError, TypeError):
        data, text, is_err = {}, out, p.returncode != 0
    pass  # usage: ports.creative() (ADR-0018) —                                       # tokens / cost per job (danh sách video)
    ports.creative().usage_record(call.get("job"), call.get("stage"), "claude", call.get("model") or data.get("model") or "claude",
                 data.get("usage") if isinstance(data, dict) else None, (data.get("duration_ms") or 0) / 1000 if isinstance(data, dict) else None,
                 not is_err and p.returncode == 0, data.get("total_cost_usd") if isinstance(data, dict) else None)
    if (is_err or p.returncode != 0) and AUTH_RE.search(out):      # a successful answer may mention "invalid api key"
        return ClaudeResult(False, text or out, auth=True)
    if QUOTA_RE.search(text if is_err else "") or (p.returncode != 0 and QUOTA_RE.search(out)):
        return ClaudeResult(False, text or out, quota=True)
    return ClaudeResult(not is_err and p.returncode == 0, text or out)


# Code/config the runner executes or serves. A creative stage must never change these (second line of
# defence after claude_allowed_tools: checked by mtime/size around every `claude -p` call).
GUARDED = ("scripts", "services", "libs", "studio", "gateway", "ui", "pipelines", "skills", "schemas", "config", ".claude",
           "run.sh", "Makefile", "pyproject.toml", "uv.lock", "AGENTS.md", "CLAUDE.md")


def code_snapshot(root: Path, names: tuple[str, ...] = GUARDED) -> dict[str, tuple[int, int]]:
    snap: dict[str, tuple[int, int]] = {}
    for name in names:
        base = root / name
        files = [base] if base.is_file() else (p for p in base.rglob("*") if p.is_file()) if base.is_dir() else []
        for f in files:
            if "__pycache__" in f.parts:
                continue
            st = f.stat()
            snap[str(f.relative_to(root))] = (st.st_mtime_ns, st.st_size)
    return snap


def snapshot_changes(before: dict[str, tuple[int, int]], after: dict[str, tuple[int, int]]) -> list[str]:
    return sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))


def run_local(prompt: str, timeout_s: int) -> ClaudeResult:
    """Creative stage via local-ai-agent: POST :8888/api/complete (Ollama or an API provider), chat.sh fallback."""
    r = ports.creative().local_complete(prompt, timeout_s)
    kind = r.get("error_kind") or ""
    text = r.get("text") if r.get("ok") else f"[{kind or 'error'}] {r.get('error') or 'lỗi'}"
    return ClaudeResult(bool(r.get("ok")), text, quota=kind in ("quota_day", "credit"), auth=kind == "auth", kind=kind)


def run_claude_api(prompt: str, timeout_s: int) -> ClaudeResult:
    """Engine claude through the Claude API (ADR-0013, G8.6): creative checks the budget, calls, records the cost.
    kind "budget_exceeded" → the job waits for the owner (Runner._creative_run)."""
    r = ports.creative().claude_api_complete(prompt, timeout_s)
    kind = r.get("error_kind") or ""
    text = r.get("text") if r.get("ok") else (r.get("error") or "lỗi")
    return ClaudeResult(bool(r.get("ok")), text, quota=kind == "credit", auth=kind == "auth", kind=kind)


# Lines from assets.sh / render.sh worth showing in the dev.sh window (the rest stays in the log file).
_PROGRESS = re.compile(r"[✔✘⚠✅⛔▶↷]|\[\d+/\d+\]|THẤT BẠI|lỗi|error", re.I)
_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def say(job_id: str | None, msg: str) -> None:
    """One console line for the dev.sh window (gateway stdout → projects/gateway.log)."""
    ts = dt.datetime.now().strftime("%H:%M:%S")
    print(f"{ts} [{job_id or '----'}] {msg}", flush=True)
    trace.log(None, msg, job=job_id)                      # the same line, as JSON with the trace ids (ADR-0031)


# job_id → the long subprocess running for it (assets.sh / render.sh / edit), so `cancel` can stop it.
_RUNNING: dict[str, subprocess.Popen] = {}
_RUNNING_LOCK = threading.Lock()
RESULTS_KEEP = 20                                         # result files kept per folder (build/results, assets/results)
MODEL_LANE_SLOTS = 2                                      # ADR-0054: model calls at once on the `model` lane (default)


def run_script(args: list[str], log: Path, result_file: Path | None = None) -> int:
    """_run_script under a span of the job (ADR-0031); the tool continues it (env TRACEPARENT)."""
    job_id = next((a for a in args if re.fullmatch(r"\d{4}", str(a))), None)
    name = Path(str(args[0])).name if args else "?"
    if name in ("uv", "python", "python3") and "-m" in args:
        name = str(args[args.index("-m") + 1])
    with trace.job_span(job_id, f"run {name}", tool=name) as sp:
        rc = _run_script(args, log, result_file)
        trace.set_attributes(sp, rc=rc, ok=rc == 0)
    return rc


def _run_script(args: list[str], log: Path, result_file: Path | None = None) -> int:
    args = container.without_uv(args, sys.executable, has_uv=bool(shutil.which("uv")))   # Docker image: no uv (ADR-0038)
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    tp = trace.traceparent()
    if tp:
        env["TRACEPARENT"] = tp
    env.update(STUDIO_INTERACTIVE="0", STUDIO_NO_PLAY="1")
    if result_file:                                       # every studio tool it starts appends its result (libs/platform/result.py)
        env["STUDIO_RESULT"] = str(result_file)
    log.parent.mkdir(parents=True, exist_ok=True)
    job_id = next((a for a in args if re.fullmatch(r"\d{4}", a)), None)
    with open(log, "a", encoding="utf-8") as fh:
        try:
            p = subprocess.Popen(args, cwd=PROJECT_ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, env=env, text=True, encoding="utf-8", errors="replace", bufsize=1)
        except OSError as e:          # not found / not executable: the step fails like a tool would, the job never hangs
            fh.write(f"✘ không chạy được {args[0]}: {e}\n")
            say(job_id, f"   ✘ không chạy được {args[0]}: {e.strerror or e}")
            return 127
        if job_id:
            with _RUNNING_LOCK:
                _RUNNING[job_id] = p
        try:
            for line in p.stdout:                           # full output → log file, key lines → console
                fh.write(line)
                fh.flush()
                last = _ANSI.sub("", line.rstrip("\n").split("\r")[-1]).strip()
                if last and _PROGRESS.search(last) and "it/s" not in last and "s/it" not in last:
                    say(job_id, "   " + last[:160])
            return p.wait()
        finally:
            if job_id:
                with _RUNNING_LOCK:
                    if _RUNNING.get(job_id) is p:
                        del _RUNNING[job_id]


class JobStopped(Exception):
    """The person paused / cancelled the job while a model call was running: drop that call, stop the job here."""


def user_stopped(row: dict | None) -> bool:
    """Paused by the person (tạm dừng job) or cancelled: the runner must not carry on, nor write over that state."""
    return bool(row) and (row.get("state") == "cancelled" or (row.get("state") == "paused" and row.get("reason") == "user"))


def stop_script(job_id: str) -> bool:
    """SIGTERM the long step running for a job; assets.sh/render.sh trap it and stop their whole tree."""
    with _RUNNING_LOCK:
        p = _RUNNING.get(job_id)
    if p is None or p.poll() is not None:
        return False
    p.terminate()
    return True


def recover_interrupted(store: Store, busy: set[str] | None = None) -> list[str]:
    """On gateway start: jobs left 'running' by a crash/Ctrl+C/sleep are queued again.

    Jobs waiting for the user/agent or paused keep their state. The runner then resumes
    each from its first non-completed checkpoint; assets.sh/render.sh skip finished files.
    busy = jobs a process of the previous gateway still works on (services/orchestrator/orphans.py): those wait (paused,
    reason orphan_process) — queuing them would start ACE-Step / render a second time beside the orphan.
    """
    resumed = []
    for j in store.active():
        if j["state"] == "running":
            if busy and j["job_id"] in busy:
                store.update(j["job_id"], state="paused", reason="orphan_process", resume_at=None)
                continue
            store.update(j["job_id"], state="queued", reason="machine_restart")
            resumed.append(j["job_id"])
    return resumed


def resume_time(text: str, cfg: dict, now: dt.datetime | None = None) -> float:
    """Parse 'resets at 3pm' / 'resets 14:00' from the quota message; else next day at limits.resume_time."""
    tz = ZoneInfo(cfg["limits"].get("timezone", "Asia/Ho_Chi_Minh"))
    now = now or dt.datetime.now(tz)
    m = RESET_RE.search(text or "")
    if m:
        h, mi, ap = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "").lower()
        h = h % 12 + (12 if ap == "pm" else 0) if ap else h
        t = now.replace(hour=h % 24, minute=mi, second=0, microsecond=0)
        if t <= now:
            t += dt.timedelta(days=1)
        return (t + dt.timedelta(minutes=5)).timestamp()
    hh, mm = (int(x) for x in cfg["limits"].get("resume_time", "08:00").split(":"))
    t = (now + dt.timedelta(days=1)).replace(hour=hh, minute=mm, second=0, microsecond=0)
    return t.timestamp()


def stage_prompt(job: str, stage: dict, feedback: str | None, qa_issues: list[str] | None) -> str:
    stage = ports.creative().story_stage_spec(job, stage)                          # story-series episode: its skill / rules (services/creative/story.py)
    outs = ", ".join(f"projects/{job}/{o}.json" if o != "captions" else f"projects/{job}/captions.md" for o in stage["outputs"])
    extra = {
        "intake": "brief.json đã có (tạo từ LINE) — chỉ hoàn thiện theo skill.",
        "proposal": "Ghi đúng 3 concept_options, selected_concept = góc bạn đề xuất, approval.status = \"pending\". "
                    "Người dùng sẽ chọn góc qua nút LINE.",
        "script": f"Sau khi viết, chạy `./scripts/job.sh fill {job}` rồi `./scripts/job.sh qa {job}`; sửa tới khi đạt.",
        "scene_plan": f"Sau khi viết, chạy `./scripts/job.sh fill {job}`. Chỉ dùng ai_image và text_card (không có key stock).",
        "animation_plan": f"Sau khi viết, chạy `uv run python -m services.qa.qa_animation {job}`; sửa tới khi 0 lỗi chặn. "
                          "Script.json là nguồn chuẩn: đối chiếu từng `lines[].section` với `script.sections[].who`, "
                          "`lines[].who` phải là chỉ số 0-based của đúng puppet trong `scene.characters`. Khi lệch người nói, "
                          "sửa `animation.json`, KHÔNG sửa `script.json`.",
        "package": "Ghi captions.md theo skill: CHỈ 6 mục sáng tạo (## Tiêu đề, ## TikTok, ## Facebook Reels, ## YouTube Shorts, "
                   "## Mô tả YouTube, ## 5 CTA kéo comment), viết MỚI theo script.json hiện tại (không chép caption cũ). "
                   "Thông số / Checklist / Nguồn nghiên cứu: studio tự điền sau khi bạn ghi, đừng viết. "
                   "Sau đó studio chấm QA caption (số liệu đúng nghĩa, hashtag, độ dài) — sai thì bạn được gọi lại để sửa.",
    }.get(stage["name"], "")
    if stage["name"] == "package" and jobcli.pipeline_name(job) == "music-lyric":     # no script.json: the song itself
        extra = extra.replace("viết MỚI theo script.json hiện tại", "viết MỚI theo lời bài hát bên dưới")
        extra = f"{extra}\n{ports.qa().caption_brief(job)}"
    block = ports.creative().series_prompt_block(job, stage["name"])               # series episode (docs/SERIES-PLAN.md S2)
    if block:
        extra = f"{extra}\n{block}".strip()
    chan = ports.catalog().channel_prompt_block(job, stage["name"])               # channel profile: audience, voice, banned words, look
    if chan:
        extra = f"{extra}\n{chan}".strip()
    lesson = ports.catalog().learnings_prompt_block(stage["name"], job)           # real retention numbers → next videos (channel, then shared)
    if lesson:
        extra = f"{extra}\n{lesson}".strip()
    parts = [
        f"CHẾ ĐỘ LINE (không có người dùng trong phiên này — KHÔNG hỏi lại, tự quyết định hợp lý theo brief). Job {job}, stage `{stage['name']}`.",
        f"1. Đọc skills/meta/executive-producer.md, skills/meta/reviewer.md và {stage['skill']}"
        + (f", rồi {stage['skill_extra']} (theo loại video — ưu tiên khi khác nhau)." if stage.get("skill_extra") else "."),
        f"2. CHỈ làm stage này: ghi {outs}. KHÔNG ghi checkpoint (runner sẽ ghi). KHÔNG chạy scripts/assets.sh hay scripts/render.sh.\n"
        f"   Chỉ được ghi file trong projects/{job}/ — sửa file khác (scripts/, studio/…) bị chặn và làm job dừng.",
        f"3. Xong thì ghi projects/{job}/line/{stage['name']}.txt: tóm tắt tiếng Việt ≤ 700 ký tự để gửi qua LINE.",
        extra,
    ]
    if feedback:
        parts.append(f"GÓP Ý CỦA NGƯỜI DÙNG (bắt buộc làm theo): {feedback}")
    if qa_issues:
        parts.append("QA TỰ ĐỘNG CHƯA ĐẠT, sửa các lỗi sau:\n- " + "\n- ".join(qa_issues))
    return "\n".join(p for p in parts if p)


ORPHAN_REASONS = ("orphan_process", "orphan_stopped")   # paused for a process of a previous gateway / stopped by the person
MUSIC_SWITCH = "switch.json"   # assets/music/: web UI asked to stop the AI music → library (Runner._switch_music)


class Runner:
    def __init__(self, store: Store, line: LineSender, base_url: str, secret: str,
                 claude: Callable[[str, int], ClaudeResult] = run_claude,
                 script: Callable[[list[str], Path], int] = run_script, cfg: dict | None = None,
                 local: Callable[[str, int], ClaudeResult] = run_local,
                 stop: Callable[[str], bool] = stop_script,
                 claude_api: Callable[[str, int], ClaudeResult] = run_claude_api):
        self.store, self.line, self.base_url, self.secret = store, line, base_url, secret
        self.claude, self.script, self.local, self.stop = claude, script, local, stop
        self.claude_api = claude_api                       # engine claude where only the Claude API is on (ADR-0013)
        # the same news to the paired phones (PLAN U4): NotifyPort.app_push, set by the gateway only (tests send none)
        self.app_push: Callable[[str, str, dict], int] | None = None
        self.guard_root = PROJECT_ROOT                     # tests point this at a temp tree
        self.on_change: Callable[..., None] | None = None   # Temporal: wake job-<id> with the command (ADR-0022/0023)
        self._cmd_lock = threading.RLock()                 # handle()/receive_music() — see handle()
        self._active: set[str] = set()                     # jobs inside run() now (runner thread or the agent lane)
        self._dropped: dict[str, threading.Thread] = {}    # model calls left running after “Tạm dừng” (_stoppable)
        self._start_lock = threading.Lock()                # the daily limit is checked + counted by one lane at a time
        self._stepping: set[str] = set()                   # jobs with a stage running in here right now (reopen waits for it)
        self._user_paused: set[str] = set()                # “Tạm dừng” pressed while a step ran (see run)
        self._active_lock = threading.Lock()
        self.cfg = cfg or config()
        self.lcfg = self.cfg.get("line", {})
        self.gates = set(self.lcfg.get("gates", ["proposal", "assets"]))
        self.stages = {s["name"]: s for s in jobcli.pipeline()["stages"]}      # shorts-viral; a job's own: self._spec
        # Engine/model of each creative stage: services/creative/engine.py (run > job > config > what run.sh found).
        self._mode: str | None = None                      # forced (tests, `creative_mode = …`)

    def _spec(self, jid: str, stage: str) -> dict:
        """The stage as THIS job's pipeline defines it (shorts-viral or animation)."""
        if jobcli.pipeline_name(jid) == "shorts-viral":
            return self.stages[stage]
        return next(s for s in jobcli.pipeline(jid)["stages"] if s["name"] == stage)

    def _gates(self, jid: str) -> set[str]:
        """Gates a person must open for this job: none in chế độ tự duyệt (services/orchestrator/auto_approve.py), else
        line.gates + the pipeline's own `gates` (story-dub: source, lines — ADR-0059)."""
        return set() if auto_approve.enabled(jid) else self.gates | jobcli.own_gates(jid)

    def _tool(self, jid: str, stage: str) -> dict | None:
        """The stage's `tool:` in the job's pipeline yaml (ADR-0059) — a step the runner runs itself."""
        return jobcli.tool(jid, stage)

    @property
    def creative_mode(self) -> str:
        """Default engine for creative stages: claude | local | chat."""
        return self._mode or ports.creative().engine_default_engine(self.cfg)

    @creative_mode.setter
    def creative_mode(self, value: str) -> None:
        self._mode = value

    def engine_for(self, jid: str, stage: str) -> dict:
        return ports.creative().engine_resolve(jid, stage, self.cfg, base_engine=self._mode)

    # ---------- tools: exit code + machine-readable results (libs/platform/result.py) ----------
    def _run(self, args: list[str], log: Path) -> tuple[int, list[dict]]:
        """Run a script / tool; (exit code, the results its tools reported). A fake `script` (tests) without the
        result_file parameter still works: no results, the exit code decides as before."""
        rf = log.parent / "results" / f"{time.strftime('%Y%m%d-%H%M%S')}-{Path(args[0]).name}-{os.getpid()}.jsonl"
        rf.parent.mkdir(parents=True, exist_ok=True)
        rf.unlink(missing_ok=True)
        for old in sorted(rf.parent.glob("*.jsonl"))[:-(RESULTS_KEEP - 1)]:   # keep the last RESULTS_KEEP runs only
            old.unlink(missing_ok=True)
        try:
            takes = "result_file" in inspect.signature(self.script).parameters
        except (TypeError, ValueError):
            takes = False
        rc = self.script(args, log, result_file=rf) if takes else self.script(args, log)
        recs = studio_result.read(rf)
        self._last_results = recs
        return rc, recs

    @staticmethod
    def _why(rc: int, recs: list[dict], fallback: str) -> str:
        """The real reason a tool failed (from its result) — else the old "exit N — xem log" text."""
        return studio_result.explain(recs) or fallback

    # ---------- helpers ----------
    def _push(self, job: dict, *messages: dict) -> None:
        cur = self.store.get(job["job_id"])
        if cur and cur["state"] == "cancelled":                 # a stage finishing after `cancel` stays silent
            say(job["job_id"], "· job đã hủy → không gửi LINE")
            return
        messages = list(messages)
        self._app_push(job, messages)
        if messages and "quickReply" not in messages[-1]:      # every push ends with "what can I do next" chips
            messages[-1] = line_api.quick(messages[-1], self.next_actions(job["job_id"]))
        to = job.get("user_id") or ""
        if to in ("", "ui") and getattr(self, "owner", ""):          # made on the web UI / by a series: the studio's owner
            to = self.owner
        if to in ("", "ui"):
            say(job["job_id"], f"· không có người nhận LINE (LINE_OWNER_USER_ID trống) → không gửi: "
                               f"{str(next((m.get('text') or m.get('type') for m in messages), '')).splitlines()[0][:80]}")
            return
        ok = self.line.push(to, messages)
        self.store.log(job["job_id"], "push", json.dumps([m.get("type") for m in messages]))
        first = next((m.get("text") or m.get("altText") or m.get("type") for m in messages), "")
        say(job["job_id"], f"→ LINE{'' if ok else ' (LỖI GỬI)'}: {str(first).splitlines()[0][:120]}")

    def _app_push(self, job: dict, messages: list[dict]) -> None:
        """Push the first line of a LINE message to the paired phones, opening the job (PLAN U4). Never breaks LINE."""
        if self.app_push is None:
            return
        first = next((m.get("text") or m.get("altText") for m in messages if m.get("text") or m.get("altText")), "")
        if not first:
            return
        jid = job["job_id"]
        try:
            self.app_push(f"Job #{jid}", str(first).splitlines()[0][:200], {"url": f"/videos/{jid}", "job_id": jid})
        except Exception as exc:                           # notify down = no phone push, the LINE message still goes
            say(jid, f"· push điện thoại lỗi: {type(exc).__name__}")

    def _url(self, job_id: str, rel: str) -> str:
        base = ports.edge().public_url_get() or self.base_url                   # set on the web UI (VS Code Ports URL changes)
        return media.sign(base, self.secret, job_id, rel, int(self.lcfg.get("media_url_ttl_h", 24)) * 3600)

    def _summary(self, job_id: str, stage: str) -> str:
        f = data_dir() / job_id / "line" / f"{stage}.txt"
        return f.read_text(encoding="utf-8").strip() if f.is_file() else ""

    def _artifacts(self, job_id: str, stage: str) -> dict[str, str]:
        out = {}
        for name in self._spec(job_id, stage).get("outputs", []):
            rel = "captions.md" if name == "captions" else f"{name}.json"
            if (data_dir() / job_id / rel).is_file():
                out[name] = rel
        return out

    def _outputs_valid(self, job_id: str, stage: str) -> bool:
        """Every output of the step is there, reads, and matches its schema — what the next steps need (ADR-0064)."""
        arts = self._artifacts(job_id, stage)
        if any(o not in arts for o in self._spec(job_id, stage).get("outputs", [])):
            return False
        try:
            for name, rel in arts.items():
                if rel.endswith(".json"):
                    data = artifacts.store().read_json(job_id, rel)
                    if has_schema(name):
                        validate(name, data)
        except (ValueError, OSError):
            return False
        return True

    def _note_qa_failed(self, job_id: str, stage: str, engine: str, model: str | None, issues: list[str]) -> None:
        """A creative step given up on its QA: which model wrote its last output and whether that output is usable →
        qa/qa_failed.json, read by services/orchestrator/fixes.py (the "Chấp nhận rủi ro QA" button, ADR-0064)."""
        from libs.contracts import accepted_risks
        review = (artifacts.store().read_json(job_id, "qa/script_review.json", default=None) or {}) if stage == "script" else {}
        blocks = [i["message"] for i in review.get("issues", []) if i.get("level") == "BLOCK"] or \
            [str(i) for i in issues if not str(i).startswith(("[WARN]", "Điểm ", "Đếm âm tiết"))] or [str(i) for i in issues]
        artifacts.store().write_json(job_id, "qa/qa_failed.json", {
            "stage": stage, "engine": engine, "model": model, "valid": self._outputs_valid(job_id, stage),
            "files": sorted(self._artifacts(job_id, stage).values()), "issues": blocks[:20],
            "score": review.get("score"), "at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
            "fix": accepted_risks.FIX_ID})

    def _complete(self, job_id: str, stage: str, auto_note: str | None = None, feedback: str | None = None,
                  notes: str | None = None) -> None:
        """auto_note given = the gate opened automatically (QA passed, stage not in line.gates); else a person approved."""
        gated = self._spec(job_id, stage).get("gate", False)
        auto = auto_note is not None
        checkpoint.write(job_id, stage, "completed", artifacts=self._artifacts(job_id, stage), gated=gated,
                         human_approved=gated and not auto, approved_by=("auto" if auto else "human") if gated else None,
                         feedback=feedback or (f"auto: {auto_note}" if auto_note else None), notes=notes)

    def _fail(self, job: dict, stage: str, reason: str, detail: str) -> None:
        if user_stopped(self.store.get(job["job_id"])):      # a step killed by “Tạm dừng” is not a failure
            self.store.log(job["job_id"], "stopped", f"{stage}|{reason}|{detail[:300]}")
            return
        self.store.update(job["job_id"], state="failed", stage=stage, reason=reason)
        self.store.log(job["job_id"], "failed", f"{stage}|{reason}|{detail}")   # what really went wrong (web UI banner)
        offer = self._fix_message(job["job_id"], stage, reason)                    # the fixes as buttons (services/orchestrator/fixes.py)
        self._push(job, line_api.text(f"❌ Job #{job['job_id']} lỗi ở bước {stage}\nLý do: {detail[:600]}\n"
                                      + ("Chọn cách sửa ở tin dưới (⭐ = nhanh nhất)." if offer else f"Sửa xong gõ: resume #{job['job_id']}")),
                   *([offer] if offer else []))

    def _fix_message(self, jid: str, stage: str, reason: str) -> dict | None:
        """LINE: the fixes of a failure as buttons — same options as the web UI, the recommended one first."""
        from services.orchestrator import fixes
        opts = fixes.options(jid, stage, reason)
        if not opts:
            return None
        return line_api.buttons(f"Job #{jid}: chọn cách sửa", f"🛠 #{jid} · Cách sửa", fixes.line_text(jid, opts),
                                [((("⭐ " if o["recommended"] else "") + o.get("short", o["label"]))[:20], f"action=fix&job={jid}&fix={o['id']}")
                                 for o in opts])

    def _pause_quota(self, job: dict, stage: str, text: str, who: str = "Claude", reason: str = "claude_quota") -> None:
        at = resume_time(text, self.cfg)
        when = dt.datetime.fromtimestamp(at, ZoneInfo(self.cfg["limits"].get("timezone", "Asia/Ho_Chi_Minh"))).strftime("%H:%M %d/%m")
        self.store.update(job["job_id"], state="paused", stage=stage, reason=reason, resume_at=at)
        self.store.log(job["job_id"], "failed", f"{stage}|{reason}|hết quota {who} — tự chạy tiếp lúc {when}: {(text or '')[:300]}")
        self._push(job, line_api.text(f"⚠️ Job #{job['job_id']} tạm dừng ở bước {stage}\nLý do: hết quota {who}\n"
                                      f"→ Tự chạy tiếp lúc {when}. Gõ \"resume #{job['job_id']}\" để thử ngay.\n"
                                      "Các bước đã xong không bị mất."))

    # ---------- main loop ----------
    def exclusive(self):
        """Hold off LINE / UI commands and the runner's housekeeping (job state changes made one at a time)."""
        return self._cmd_lock

    def mark_edited(self, jid: str) -> None:
        """A runner job changed by hand (web UI step edit, draft, discard) waits at its first open step until
        "Chạy tiếp" (resume); nothing left to do → done."""
        with self._cmd_lock:
            row = self.store.get(jid)
            if not row or row["state"] == "cancelled":
                return
            self._settle(row)

    def _render_failed(self, jid: str) -> bool:
        """The video of the job's last render waits for a person with its QA failed (render.sh of a web UI task wrote
        compose awaiting_human): what the runner's own render would have called a failure (_compose → qa_failed)."""
        cp = checkpoint.read(jid, "compose") or {}
        if cp.get("status") != "awaiting_human" or (checkpoint.read(jid, "edit") or {}).get("status") != "completed":
            return False
        rep = artifacts.store().read_json(jid, "render_report.json", default=None) or {}
        return bool(rep) and not rep.get("passed")

    def _settle(self, row: dict) -> None:
        """Runner state of a job changed outside the runner: its first open step waits for "Chạy tiếp" (paused, draft_edit);
        nothing open → done. A render whose QA failed → failed (compose, qa_failed), like _compose: the job page then offers
        the fixes of fixes.py — "Chấp nhận rủi ro" for a video too long (job 0054, 2026-12-09: voice redone in a v2 draft,
        1000 s for 720 s, no way to accept it nor to publish the draft)."""
        from services.orchestrator import invalidate
        jid = row["job_id"]
        first = invalidate.first_open(jid)
        if not first:
            if row["state"] != "done":
                self.store.update(jid, state="done", stage=None, reason=None)
            return
        if self._render_failed(jid):
            if (row["state"], row.get("stage"), row.get("reason")) != ("failed", "compose", "qa_failed"):
                rep = artifacts.store().read_json(jid, "render_report.json", default=None) or {}
                bad ="; ".join(f"{c['name']}: {c['value']}" for c in rep.get("checks", []) if not c.get("pass"))
                self.store.update(jid, state="failed", stage="compose", reason="qa_failed", resume_at=None, feedback=None)
                self.store.log(jid, "failed", f"compose|qa_failed|QA video chưa đạt: {bad}")
            return
        if (row["state"], row.get("stage"), row.get("reason")) != ("paused", first, "draft_edit"):
            self.store.update(jid, state="paused", stage=first, reason="draft_edit", resume_at=None, feedback=None)

    DRAFT_SETTLE_S = 10.0

    def _settle_drafts(self) -> None:
        """A draft changed by a tool the runner did not run (web UI task assets / render, ./scripts/assets.sh --voice opening
        the draft itself): a job the runner thinks done — or paused at an edited step — waits at the draft's first open
        step, or fails on its render's QA, as mark_edited would have said (job 0054, 2026-12-09: the page showed "Hoàn tất",
        no Duyệt, no fix, and "Duyệt & phát hành v2" refused: "Bản nháp chưa xong"). Not while a UI task / an old
        process still works on the job. At most every DRAFT_SETTLE_S."""
        now = time.monotonic()
        if now - getattr(self, "_drafts_at", -1e9) < self.DRAFT_SETTLE_S:
            return
        self._drafts_at = now
        rows = self.store.in_state("done") + [j for j in self.store.in_state("paused") if j.get("reason") == "draft_edit"]
        if not rows:
            return
        busy = self.task_jobs() | {o["job"] for o in orphans.cached() if o["job"]}
        for row in rows:
            if row["job_id"] in busy or not releases.info(row["job_id"])["draft"]:
                continue
            self._settle(row)

    def _resume_after_orphans(self) -> None:
        """A job paused for a process of the previous gateway (recover_interrupted, reason orphan_process) goes on by itself
        once that process is gone (it finished): assets.sh / render.sh skip what is done. orphan_stopped (the person
        stopped the process on purpose) waits for “Chạy tiếp”."""
        paused = [j for j in self.store.in_state("paused") if j.get("reason") == "orphan_process"]
        if not paused:
            return
        busy = {o["job"] for o in orphans.cached() if o["job"]}
        if not orphans.last_scan_ok():                         # `ps` failed: "no orphan" is unknown — wait for the next tick
            return
        for j in paused:
            if j["job_id"] not in busy:
                self.store.update(j["job_id"], state="queued", reason="orphan_done", resume_at=None)
                say(j["job_id"], "↻ tiến trình mồ côi đã dừng → chạy tiếp từ checkpoint")

    def stop_orphan(self, pid: int, stop: Callable[[int], dict] | None = None) -> tuple[dict, bool]:
        """Web UI → Trạng thái → Dừng one tree of services/orchestrator/orphans.scan(). A job paused for it (orphan_process) is marked
        orphan_stopped FIRST, under exclusive() for a moment only (the tick must not requeue it while the tree is being
        stopped; stopping waits up to ~8 s and must not hold LINE / the runner): the person stopped it on purpose, so the
        job waits for “Chạy tiếp”. → (the stopped item, the job waits). ValueError: no such tree (reason put back)."""
        stop = stop or orphans.stop
        item = next((o for o in orphans.scan() if o["pid"] == pid), None)
        jid = (item or {}).get("job")
        with self.exclusive():
            row = self.store.get(jid) if jid else None
            waits = bool(row and row["state"] == "paused" and row.get("reason") == "orphan_process")
            if waits:
                self.store.update(jid, reason="orphan_stopped")
        try:
            out = stop(pid)
        except ValueError:
            if waits:
                with self.exclusive():
                    self.store.update(jid, reason="orphan_process")
            raise
        return out, waits

    def tick(self) -> bool:
        with self._cmd_lock:                                   # same lock as handle(): no lost state updates
            self._pickup_agent_work()
            self._music_timeouts()
            self._release_daily_holds()
            self._resume_after_orphans()
            self._settle_drafts()
            self._series_tick()
        for job in self.store.runnable():
            if self._blocked(job["job_id"]):
                continue                                       # a UI task works on it / its next step waits for the GPU
            if self._run_once(job):
                return True
        return False

    # ---------- engine Agent chat: steps that need no runner work, out of the runner's queue ----------
    def _agent_step(self, jid: str, stage: str) -> bool:
        """A creative step on engine chat: the runner only hands it to the agent (or waits at its gate) — instant."""
        return stage in CREATIVE and self.engine_for(jid, stage)["engine"] == "chat"

    def _next_stage(self, jid: str) -> str | None:
        row = next((r for r in jobcli.rows(jid) if r["status"] != "completed"), None)
        return row["stage"] if row else None

    def _run_once(self, job: dict, agent_lane: bool = False) -> bool:
        """run(job) unless the other thread is in it already. → True when it ran."""
        jid = job["job_id"]
        with self._active_lock:
            if jid in self._active:
                return False
            self._active.add(jid)
        try:
            self.run(job, agent_lane=agent_lane)
        finally:
            with self._active_lock:
                self._active.discard(jid)
        return True

    def tick_agent(self) -> bool:
        """Agent lane (services/edge/app.py, its own thread): what engine Agent chat needs never waits for a long step of another
        job — the agent's finished step is taken back, a series makes its next episode, a job whose next step is a
        creative step on chat is handed to the agent at once, and a job with every step done is finished (done + video on
        LINE — 0021: its caption was done by the agent, the video waited 20 min behind 0020's script). Everything else
        stays with the runner thread (tick)."""
        with self._cmd_lock:
            self._pickup_agent_work()
            self._series_tick()
        for job in self.store.runnable():
            jid = job["job_id"]
            stage = self._next_stage(jid)                      # None = every step done → _finish (quick)
            if (stage and not self._agent_step(jid, stage)) or self._blocked(jid):
                continue
            if self._run_once(job, agent_lane=True):
                return True
        return False

    # ---------- sharing the job folder and the GPU with web UI tasks / Lab ----------
    GPU_STAGES = ("assets", "compose")

    def _stage_needs_gpu(self, jid: str, stage: str) -> bool:
        tool = self._tool(jid, stage) if jobcli.pipeline_name(jid) != "shorts-viral" else None
        if tool:                                                # the yaml says (cartoon: VieNeu yes, HyperFrames on the CPU)
            gpu = tool.get("gpu", False)
            return ports.media().align_uses_gpu() if gpu == "whisper" else bool(gpu)
        if stage in self.GPU_STAGES:
            return True
        if stage == "edit":                                     # Whisper (word timing) on cuda: the GPU like a render
            return ports.media().align_uses_gpu()
        if stage in CREATIVE:
            eng = self.engine_for(jid, stage)
            return eng["engine"] == "local" and not (eng.get("model") or "").startswith("api:")
        return False

    def model_lane_slots(self) -> int:
        """Steps at once on the `model` lane (ADR-0054): STUDIO_MODEL_LANE_SLOTS in .env > orchestrator.model_lane_slots
        of the cfg > MODEL_LANE_SLOTS. 0 = no such lane (every non-chat step on the runner lane, as before). Not in
        config/studio.yaml: that file stays the baseline's (port parity, GET /api/config golden)."""
        raw = os.environ.get("STUDIO_MODEL_LANE_SLOTS", "").strip()
        if not raw:
            raw = (self.cfg.get("orchestrator") or {}).get("model_lane_slots", MODEL_LANE_SLOTS)
        try:
            return max(0, int(raw))
        except (TypeError, ValueError):
            return MODEL_LANE_SLOTS

    def lane_for(self, jid: str, stage: str | None) -> str:
        """The Temporal lane of a job's next step (ADR-0054): `agent` — every step done, or a creative step on engine
        chat (hand-off) · `model` — a creative step that calls a model over the network (local + api:…, claude,
        claude_api: no GPU, minutes of waiting) · `runner` — everything else (Ollama, voices, assets, compose, render…)."""
        if stage is None or self._agent_step(jid, stage):
            return "agent"
        if stage in CREATIVE and self.model_lane_slots() and not self._stage_needs_gpu(jid, stage):
            return "model"
        return "runner"

    def task_jobs(self) -> set[str]:
        """Jobs a web UI background task is working on (services/orchestrator/tasks.py) — the runner must not touch them."""
        tm = getattr(self, "tasks", None)
        return {t["job_id"] for t in tm.active() if t.get("job_id")} if tm else set()

    def _blocked(self, jid: str) -> str | None:
        if jid in self.task_jobs():
            return "task"
        if jid in {o["job"] for o in orphans.cached() if o["job"]}:
            return "orphan"                                    # a process left by a previous gateway still works on it
        row = next((r for r in jobcli.rows(jid) if r["status"] != "completed"), None)
        if row and self._stage_needs_gpu(jid, row["stage"]) and (gpu.busy_for(f"runner:{jid}") or orphans.gpu_busy()):
            return "gpu"
        return None

    def queue_info(self, jid: str) -> dict | None:
        """A queued job, in words for the UI: the step it waits to run, and what it waits for — the runner busy with
        another job (one at a time), jobs ahead of it, a UI task, the GPU, a process left running. None = not queued."""
        row = self.store.get(jid)
        if not row or row.get("state") != "queued":
            return None
        nxt = self._next_stage(jid)
        mine = {jid}
        lane = self.lane_for(jid, nxt)
        # only the runner lane is one at a time: a job whose step is on the model lane (ADR-0054) is not "busy" for it
        on_runner = lambda j, st: self.lane_for(j, st) == "runner"           # noqa: E731
        busy = next(({"job": r["job_id"], "stage": r.get("stage")} for r in self.store.in_state("running")
                     if r["job_id"] not in mine and on_runner(r["job_id"], r.get("stage"))), None)
        ahead = []
        for r in self.store.runnable():
            if r["job_id"] == jid:
                break
            if on_runner(r["job_id"], self._next_stage(r["job_id"])):
                ahead.append(r["job_id"])
        free = lane != "runner"                                  # agent: seconds (hand-off / finish) · model: its own lane
        return {"next": nxt, "busy": None if free else busy, "ahead": [] if free else ahead,
                "blocked": self._blocked(jid), "agent": lane == "agent", "lane": lane}

    def _check_research_links(self, jid: str) -> list[str]:
        """Check the source links of the job's research → the blocking issues (dead links); kept in qa/research_links.json."""
        f = data_dir() / jid / "research_brief.json"
        if not f.is_file():
            return []
        try:
            return ports.qa().links_issues_from(ports.qa().links_save(jid, load_json(f)))[0]
        except (OSError, ValueError) as exc:                  # a broken check never stops the job by itself
            say(jid, f"  ⚠ không kiểm được link nguồn: {exc}")
            return []

    def _check_agent_captions(self, jid: str) -> list[str]:
        """The agent's captions.md, as for a model's package: the studio writes its sections, scores it and keeps
        qa/captions_review.json (publish preflight blocks without it — jobs 0057, 0058, 0060, 0061: the agent never
        saved it) → the blocking issues."""
        try:
            ports.qa().captions_finalize(jid)
            cq = ports.qa().captions_review(jid)
        except (OSError, ValueError) as exc:
            return [f"Không chấm được captions.md: {exc}"]
        ports.qa().captions_save_review(jid, cq)
        return list(cq["issues"])

    def _pickup_agent_work(self) -> None:
        """Chat mode: when the agent finished the stage it was asked for, continue the job. A research whose source
        links do not open (404 / no such host), or captions that fail the caption QA, go back to the agent with the
        issues as góp ý."""
        for job in self.store.in_state("waiting_agent"):
            jid = job["job_id"]
            cp = checkpoint.read(jid, job["stage"]) if job.get("stage") else None
            if not cp or cp["status"] not in ("completed", "awaiting_human"):
                continue
            # only work written AFTER the hand-off counts (a redo keeps the old awaiting_human checkpoint)
            if dt.datetime.fromisoformat(cp["updated_at"]).timestamp() < job["updated"] - 1:
                continue
            dead = self._check_research_links(jid) if job["stage"] == "research" and cp["status"] == "completed" else []
            if dead:
                checkpoint.reset(jid, "research", reason="link nguồn không mở được")
                note = "Sửa research: " + "; ".join(dead)
                self.store.update(jid, feedback=note[:2000])
                say(jid, f"✘ research có {len(dead)} link nguồn không mở được → trả lại agent")
                self._hand_to_agent(self.store.get(jid), "research", note)
                continue
            bad = self._check_agent_captions(jid) if job["stage"] == "package" and cp["status"] == "completed" else []
            if bad:
                checkpoint.reset(jid, "package", reason="QA caption chưa đạt")
                note = "Sửa caption: " + "; ".join(bad)
                self.store.update(jid, feedback=note[:2000])
                say(jid, f"✘ caption chưa đạt QA ({len(bad)} lỗi) → trả lại agent")
                self._hand_to_agent(self.store.get(jid), "package", note)
                continue
            self.store.update(jid, feedback=None)
            say(jid, f"✔ agent đã xong {job['stage']} → chạy tiếp")
            if job["stage"] == "proposal" and cp["status"] == "awaiting_human" and "proposal" in self._gates(jid):
                self._ask_proposal(job)                      # buttons to pick the angle on LINE
            else:
                self.store.update(jid, state="queued")

    def _hand_to_agent(self, job: dict, stage: str, feedback: str | None) -> bool:
        jid = job["job_id"]
        say(jid, f"⏳ chờ agent trong chat làm {stage} — nói: \"làm tiếp job {jid}\"")
        ports.creative().engine_record(jid, stage, "chat")
        self.store.update(jid, state="waiting_agent", stage=stage)
        note = f"\nGóp ý cần làm: {feedback}" if feedback else ""
        self._push(job, line_api.text(f"⏳ Job #{jid} chờ agent làm bước {stage} (chế độ chat).{note}\n"
                                      f"Trong cửa sổ chat, nói: \"làm tiếp job {jid}\" — xong bot tự chạy tiếp."))
        return False

    def run(self, job: dict, agent_lane: bool = False) -> None:
        """Run the job's steps in order until one waits / fails. agent_lane: only Agent chat hand-offs (tick_agent) —
        a step with real work (another creative engine, assets, render) goes back to the queue for the runner thread.

        = begin() then step() until it says stop: the threads call it like this, the Temporal workflow calls the same
        two as activities, one step per stage (ADR-0023)."""
        if not self.begin(job):
            return
        last, repeats = None, 0
        while True:
            go, last, repeats = self.step(job["job_id"], agent_lane, last, repeats)
            if not go:
                return

    def begin(self, job: dict) -> bool:
        """The start of a run: the daily limit (False = held for tomorrow), "started" once, state running."""
        jid = job["job_id"]
        with self._start_lock:                                 # two lanes (tick + tick_agent): count + "started" in one step
            if not self.store.has_event(jid, "started"):
                lim = self._limit()
                if job.get("reason") != "manual_resume" and lim is not None and self.started_today() >= lim:
                    self._hold_for_tomorrow(job)                # hard cap, also for jobs held over from yesterday
                    return False
                self.store.log(jid, "started")
        keep = job.get("reason") if job.get("reason") in ("redo", "music_redo") else None   # read by _assets
        self.store.update(jid, state="running", reason=keep, resume_at=None)
        return True

    def step(self, jid: str, agent_lane: bool, last: str | None, repeats: int,
             lane: str | None = None) -> tuple[bool, str | None, int]:
        """One stage of a run (one pass of the loop of before) → (go on?, last stage, repeats).
        lane: the Temporal lane running it (ADR-0054) — a step of the `model` lane is never run on another lane, and the
        model lane runs nothing else: the job goes back to "queued" and its workflow moves it. None (tick) = as before."""
        job = self.store.get(jid)
        if user_stopped(job):                                  # cancelled / “Tạm dừng” while the last step ran
            return False, last, repeats
        row = next((r for r in jobcli.rows(jid) if r["status"] != "completed"), None)
        if row is None:
            self._finish(job)
            return False, last, repeats
        stage = row["stage"]
        if stage != last:
            say(jid, f"▶ stage {stage} ({'sáng tạo' if stage in CREATIVE else 'runner tự chạy'})")
        repeats = repeats + 1 if stage == last else 0
        last = stage
        if repeats >= 2:                                       # a stage that "succeeds" without completing → stop, don't loop
            self._fail(job, stage, "tool_error", f"Stage {stage} không ghi được checkpoint completed")
            return False, last, repeats
        if agent_lane and not self._agent_step(jid, stage):
            self.store.update(jid, state="queued", stage=stage)     # the runner thread takes it from here
            return False, last, repeats
        if lane in ("runner", "model") and (lane == "model") != (self.lane_for(jid, stage) == "model"):
            self.store.update(jid, state="queued", stage=stage)     # the other lane takes it from here (ADR-0054)
            return False, last, repeats
        self.store.update(jid, stage=stage)
        owner, needs_gpu = f"runner:{jid}", self._stage_needs_gpu(jid, stage)
        if needs_gpu and not gpu.claim(owner):                 # a UI task / Lab took the GPU meanwhile: wait for it
            say(jid, f"⏳ {stage}: GPU đang bận ({gpu.holder()}) — chờ")
            self.store.update(jid, state="queued")
            return False, last, repeats
        self._stepping.add(jid)
        try:
            ok = self._do_stage(job, stage, row["status"])
        except JobStopped:
            say(jid, f"⏸ {stage}: đã dừng theo yêu cầu — bỏ lượt gọi model đang chạy")
            return False, last, repeats
        finally:
            self._stepping.discard(jid)
            if needs_gpu:
                self._release_gpu(jid, owner)
            self._keep_user_pause(jid)
        return bool(ok), last, repeats

    def step_kind(self, jid: str) -> str:
        """What the next step of a job is, for the name of its activity (ADR-0023): creative · assets · edit · compose
        (the manifest's stage names) · finish (every stage done)."""
        stage = self._next_stage(jid)
        return "finish" if stage is None else ("creative" if stage in CREATIVE else stage)

    def _keep_user_pause(self, jid: str) -> None:
        """“Tạm dừng” came while this step ran and the step then wrote its own state (waiting_user, queued…): the
        person's pause wins — put it back (a cancel is never undone)."""
        with self._cmd_lock:
            if jid not in self._user_paused:
                return
            self._user_paused.discard(jid)
            row = self.store.get(jid)
            if row and row["state"] not in ("cancelled", "done") and not user_stopped(row):
                self.store.update(jid, state="paused", reason="user", resume_at=None)

    def _release_gpu(self, jid: str, owner: str) -> None:
        """Give the GPU back after a step — unless a model call of it still runs (paused while Ollama answered): the GPU
        then stays taken, as "dropped-model:<job>", until that call really ends (VRAM is still in use until then)."""
        t = self._dropped.pop(jid, None)
        if not (t and t.is_alive()):
            gpu.release(owner)
            return
        held = f"dropped-model:{jid}"
        if not gpu.transfer(owner, held):
            return

        def wait():
            t.join()
            gpu.release(held)
        threading.Thread(target=wait, name=f"gpu-after-{jid}", daemon=True).start()

    def _fit_script(self, jid: str, timeout_s: int, rounds: int = 2, call: Callable | None = None) -> ClaudeResult | None:
        """local_agent.fit_script, driven from here (ADR-0029): creative plans each rewrite and takes its answer over the
        port; the model call is this runner's own — stoppable (pause / cancel stops it at once), logged as it happens.
        → the call that hit a quota / a refused key / the budget (the fit ends there; a long story's step pauses on it,
        every rewrite kept so far is kept with its chapters, job 0061), else None."""
        cr = ports.creative()
        st = cr.local_fit_start(jid, rounds)
        while True:
            st = cr.local_fit_next(jid, st)
            for m in st.pop("say", []):
                say(jid, m)
            if st.get("prompt") is None:
                return None
            res = self._stoppable(jid, call or self.local, st["prompt"], timeout_s)   # the stage engine: local or Claude API
            st = cr.local_fit_take(jid, st, res.ok, res.text)
            for m in st.pop("say", []):
                say(jid, m)
            if res.quota or res.auth or res.kind == "budget_exceeded":
                return res

    def _stop_budget(self, job: dict, stage: str, r: ClaudeResult) -> None:
        """ADR-0013 §6: the paid model's cap is reached — the owner decides (raise the cap / other engine / cancel)."""
        jid = job["job_id"]
        self.store.update(jid, state="waiting_user", stage=stage, reason="budget_exceeded", resume_at=None)
        checkpoint.write(jid, stage, "awaiting_human", gated=True, reason="budget_exceeded", notes=r.text[:1000])
        self.store.log(jid, "failed", f"{stage}|budget_exceeded|{r.text[:300]}")
        self._push(job, line_api.text(f"💰 Job #{jid} dừng ở bước {stage}: {r.text}\n"
                                      "Tăng trần ở Web UI → Trạng thái → Engine & model, hoặc chọn engine khác, "
                                      f"rồi gõ: resume #{jid}"))

    def _model_stopped(self, job: dict, stage: str, r: ClaudeResult, local: bool, api: bool, call: dict, eng: dict) -> bool:
        """A model call out of quota / with a refused key: the job pauses (True) until the person picks another model or
        fixes the key and resumes."""
        jid = job["job_id"]
        if r.quota:
            if local:
                self._pause_quota(job, stage, r.text, who=f"model {call.get('used_model') or eng['model'] or 'local'}"
                                  + (" (hết credit)" if r.kind == "credit" else ""), reason="model_quota")
            elif api:
                self._pause_quota(job, stage, r.text, who="Claude API (hết credit tài khoản Anthropic)", reason="model_quota")
            else:
                self._pause_quota(job, stage, r.text)
            return True
        if not r.auth:
            return False
        if local:
            self.store.update(jid, state="paused", stage=stage, reason="model_auth", resume_at=None)
            self._push(job, line_api.text(f"🔑 Job #{jid} tạm dừng ở {stage}: model {eng['model'] or 'local'} từ chối key / token.\n"
                                          f"{r.text[:300]}\nKiểm tra tab API Providers của local-ai-agent (hoặc chọn model khác), "
                                          f"xong gõ: resume #{jid}"))
        elif api:
            self.store.update(jid, state="paused", stage=stage, reason="model_auth", resume_at=None)
            self._push(job, line_api.text(f"🔑 Job #{jid} tạm dừng ở {stage}: Claude API từ chối key.\n{r.text[:300]}\n"
                                          "Kiểm tra ANTHROPIC_API_KEY (.env / secret store), xong gõ: "
                                          f"resume #{jid}"))
        else:
            self.store.update(jid, state="paused", stage=stage, reason="claude_auth", resume_at=None)
            self._push(job, line_api.text(f"🔑 Job #{jid} tạm dừng ở {stage}: Claude Code trên máy chưa đăng nhập / hết phiên.\n"
                                          "Trên máy chạy: claude auth login (hoặc claude setup-token)\n"
                                          f"Xong gõ: resume #{jid}"))
        return True

    def _stoppable(self, jid: str, fn: Callable, *args):
        """fn(*args) — a model call that may take many minutes — in a worker thread, checking every second whether the
        person paused / cancelled the job: then JobStopped (the call finishes on its own, its answer is dropped). Runs in
        a copy of this context: libs.contracts.engines.using() (model, fallbacks) is a ContextVar (ADR-0027)."""
        out: dict = {}
        ctx = contextvars.copy_context()

        def work():
            try:
                out["r"] = ctx.run(fn, *args)
            except BaseException as exc:                       # noqa: BLE001 — re-raised in the runner thread
                out["e"] = exc
        t = threading.Thread(target=work, name=f"model-{jid}", daemon=True)
        t.start()
        while True:
            t.join(1.0)
            if not t.is_alive():
                break
            if user_stopped(self.store.get(jid)):
                self._dropped[jid] = t                         # the GPU waits for it (_release_gpu)
                raise JobStopped(jid)
        if "e" in out:
            raise out["e"]
        return out["r"]

    def _do_stage(self, job: dict, stage: str, status: str | None) -> bool:
        """_do_stage_body under a span "stage <name>" in the job's trace (ADR-0031)."""
        with trace.job_span(job["job_id"], f"stage {stage}", stage=stage, status=status) as sp:
            go = self._do_stage_body(job, stage, status)
            trace.set_attributes(sp, ok=bool(go))
            return go

    def _do_stage_body(self, job: dict, stage: str, status: str | None) -> bool:
        """Run one stage. Return True to continue to the next stage, False to stop (wait/pause/fail)."""
        jid, feedback = job["job_id"], job.get("feedback")
        if status == "awaiting_human" and not feedback and job.get("reason") not in ("redo", "music_redo"):
            if auto_approve.enabled(jid):                      # tự duyệt turned on while it waited: open the gate now
                return self._auto_open(job, stage)
            if stage in self._gates(jid):
                self.store.update(jid, state="waiting_user")
                return False
        if stage in CREATIVE:
            return self._creative(job, stage, feedback)
        tool = self._tool(jid, stage) if jobcli.pipeline_name(jid) != "shorts-viral" else None
        if tool:                                                # cartoon / story-dub: a step of its yaml's `tool:` (ADR-0059)
            return self._anim_step(job, stage, tool)
        if stage == "assets":
            return self._assets(job)
        if stage == "edit":
            rc, recs = self._run(["uv", "run", "python", "-m", "services.media.edit", jid], data_dir() / jid / "build" / "runner.log")
            if rc != 0 or not (data_dir() / jid / "edit_decisions.json").is_file():
                self._fail(job, stage, "tool_error", self._why(rc, recs, "edit lỗi") + " — xem build/runner.log")
                return False
            self._complete(jid, "edit")
            return True
        if stage == "compose":
            return self._compose(job)
        self._fail(job, stage, "tool_error", f"Không biết chạy stage {stage}")
        return False

    @staticmethod
    def _tool_of(stage: str, pipeline: str = TOOL_PIPELINE) -> dict | None:
        return jobcli.stage_tool(jobcli.load(pipeline), stage)

    def _anim_step(self, job: dict, stage: str, tool: dict | None = None) -> bool:
        """A step the runner runs itself (`tool:` of the pipeline yaml, ADR-0059): a cartoon's voices / page / video,
        story-dub's source / lines / voices / align / render. Run the tool, then:
        - `video: true` → like a shorts render the video waits for a person only when the step is a gate (else QA passed
          = approved_by auto);
        - a gated step (story-dub source / lines) waits for a person when it is one of the job's gates, else auto;
        - any other step is done. Without `tool` (callers of the source): the cartoon's step of that name."""
        jid = job["job_id"]
        tool = tool or self._tool_of(stage)
        if not tool:
            self._fail(job, stage, "tool_error", f"Không biết chạy stage {stage}")
            return False
        log = data_dir() / jid / "build" / f"runner-{stage}.log"
        native = tool.get("native")
        if native and not self._can_run_here(stage, native):
            if not self._made_natively(jid, stage, native.get("made")):
                return self._wait_native(job, stage, tool)
            rc, recs = 0, []
            say(jid, f"  {stage}: dùng kết quả đã làm trên máy (native)")
        else:
            t0 = time.time()
            rc, recs = self._run([*tool["argv"], jid], log)
            # job-render exits 1 when the video it made fails its QA (job 0056: 77 s for 60 s) — that is not a broken tool:
            # it is told below as qa_failed, so the page / LINE offer the fixes (accept · voice faster · rewrite)
            if rc != 0 and tool.get("video") and self._report_written_since(jid, t0):
                rc = 0
        if rc != 0:
            self._fail(job, stage, "tool_error", self._why(rc, recs, f"{stage} lỗi (exit {rc})") + f" — xem projects/{jid}/build/{log.name}")
            return False
        if not tool.get("video"):
            art = dict(tool.get("artifacts") or {})
            gated = bool(self._spec_or_none(jid, stage).get("gate"))
            if gated and stage in self._gates(jid) and not auto_approve.enabled(jid):
                checkpoint.write(jid, stage, "awaiting_human", artifacts=art, gated=True)
                self.store.update(jid, state="waiting_user")
                self._push(job, line_api.buttons(f"Job #{jid}: duyệt bước {stage}", f"🔎 #{jid} · Duyệt {stage}",
                                                 "Xem trên app rồi bấm Duyệt.", [("Duyệt", f"action=approve&job={jid}")]))
                return False
            if gated:
                checkpoint.write(jid, stage, "completed", artifacts=art, gated=True, approved_by="auto",
                                 feedback=f"auto: {stage} xong")
            else:
                checkpoint.write(jid, stage, "completed", artifacts=art)
            return True
        rep = artifacts.store().read_json(jid, "render_report.json")     # ADR-0021
        if not rep["passed"]:
            bad = "; ".join(f"{c['name']}: {c['value']}" for c in rep["checks"] if not c["pass"])
            self._fail(job, stage, "qa_failed", f"QA video chưa đạt: {bad}")
            return False
        art = {"render_report": "render_report.json"}
        if stage in self._gates(jid) and not auto_approve.enabled(jid):
            checkpoint.write(jid, stage, "awaiting_human", artifacts=art, gated=True)
            self.store.update(jid, state="waiting_user")
            self._push(job, line_api.video(self._url(jid, "final.mp4"), self._url(jid, "qa/hook.jpg")),
                       line_api.buttons(f"Job #{jid}: duyệt video", f"🎬 #{jid} · Duyệt video", "Xem video ở trên.",
                                        [("Duyệt", f"action=approve&job={jid}")]))
            return False
        checkpoint.write(jid, stage, "completed", artifacts=art, gated=True, approved_by="auto",
                         feedback=f"auto: QA video đạt ({rep['duration_s']:.1f}s, {rep.get('integrated_lufs')} LUFS)")
        return True

    def _spec_or_none(self, jid: str, stage: str) -> dict:
        """The stage of the job's pipeline, {} when the job has no such stage (a cartoon step handed in by a test)."""
        try:
            return self._spec(jid, stage)
        except (KeyError, StopIteration):
            return {}

    @classmethod
    def _report_written_since(cls, jid: str, t0: float) -> bool:
        """render_report.json was written by this run (not one left from an earlier render) and says the QA failed."""
        f = cls._job_files(jid) / "render_report.json"
        try:
            return f.stat().st_mtime >= t0 - 1 and load_json(f).get("passed") is False
        except (OSError, ValueError):
            return False

    def _can_run_here(self, stage: str, native: dict | None = None) -> bool:
        native = native or (self._tool_of(stage) or {}).get("native") or {}
        kind, program = native.get("task", ""), native.get("program", "")
        if not capabilities.enabled(capabilities.task_capability(kind)):
            return False
        # the program matters to the real launcher only (a test's fake script runs nothing)
        return self.script is not run_script or bool(shutil.which(program))

    @staticmethod
    def _job_files(jid: str) -> Path:
        """The job folder as real files, for the mtimes of what a tool wrote (no store call for them, ADR-0021)."""
        return artifacts.store().local_path(jid)

    @classmethod
    def _made_natively(cls, jid: str, stage: str, made: str | None = None) -> bool:
        """The native command's output is there and newer than what it was made from (a changed script / page = redo).
        made (the tool's `native.made`): voices · video · source (story-dub: the video + its separated sound, newer
        than the brief); none = by the stage's name, as the cartoon's two."""
        job = cls._job_files(jid)
        made = made or ("voices" if stage == "voices" else "video")
        if made == "source":
            src, brief = job / "source.json", job / "brief.json"
            if not src.is_file():
                return False
            library = load_json(src).get("music") == "library"           # ADR-0061: the video only
            if library and brief.is_file() and ((load_json(brief).get("dub") or {}).get("music") or "video") == "video":
                return False                                                # the video's sound wanted now: separate it
            return ((job / "assets" / "source" / "video.mp4").is_file()
                    and (library or (job / "assets" / "source" / "bed.wav").is_file())
                    and (not brief.is_file() or src.stat().st_mtime >= brief.stat().st_mtime))
        if made == "voices":
            t, script = job / "assets" / "voice" / "timings.json", job / "script.json"
            if not (t.is_file() and script.is_file()) or t.stat().st_mtime < script.stat().st_mtime:
                return False
            have = {r.get("section_id") for r in load_json(t).get("sections", [])}
            ids = [s["id"] for s in load_json(script).get("sections", [])]
            return bool(ids) and all(i in have and (job / "assets" / "voice" / f"{i}.wav").is_file() for i in ids)
        rep, page = job / "render_report.json", job / "build" / "anim" / "index.html"
        return (rep.is_file() and (job / "final.mp4").is_file()
                and (not page.is_file() or rep.stat().st_mtime >= page.stat().st_mtime))

    def _wait_native(self, job: dict, stage: str, tool: dict | None = None) -> bool:
        """Not a failure: the step runs on the native machine; the job waits, and goes on at "Chạy tiếp"."""
        jid = job["job_id"]
        tool = tool or self._tool_of(stage) or {}
        cmd = " ".join([*tool.get("argv", [stage]), jid])
        kind = (tool.get("native") or {}).get("task", "")
        why = capabilities.reason(capabilities.task_capability(kind))
        msg = f"Bước {stage} chạy trên máy (native): {cmd} — xong rồi bấm Chạy tiếp. ({why})"
        self.store.update(jid, state="waiting_user", stage=stage, reason="native_step", resume_at=None)
        self.store.log(jid, "state:waiting_user", msg)       # ApprovalRequested: the person acts next
        say(jid, f"  ⏸ {msg}")
        self._push(job, line_api.text(f"⏸ Job #{jid} chờ bước {stage} trên máy.\nChạy: {cmd}\nXong gõ: resume #{jid}"))
        return False

    def _script_by_chapter(self, jid: str, spec: dict, feedback: str | None, issues: list[str] | None, api: bool) -> ClaudeResult:
        """A long story's script (ADR-0050): the model writes one chapter at a time (a small model cannot write 10
        minutes at once), each with the chapters before it as context; a chapter whose answer cannot be read is asked
        again (up to 2×). The result carries the merged script.json in the usual answer form; a failed call (quota,
        auth, budget, error) is returned as it is. A chapter already written for the very same prompt (a resume after a
        quota pause, job 0061) is taken from the step's cache instead of asked again."""
        fn = self.claude_api if api else self.local
        timeout = int(self.lcfg.get("claude_timeout_s", 1200) if api else self.lcfg.get("local_timeout_s", 1800))
        tag = "claude_api" if api else "local"
        cr = ports.creative()
        cr.chapters_attempt(jid, feedback, issues)              # a resume goes on with this attempt (_creative_run)
        parts: list[dict] = []
        r = ClaudeResult(ok=True, text="")
        for i in range(cr.chapters_count(jid)):
            problems: list[str] = []
            for _try in range(3):
                prompt = cr.chapters_prompt(jid, spec, i, parts, feedback, [*(issues or []), *problems], tag)
                kept = cr.chapters_cached(jid, prompt) if not problems else None
                if kept is not None:
                    parts.append(kept)
                    say(jid, f"  script: chương {i + 1} — dùng lại bản đã viết ({len(kept['sections'])} section)")
                    break
                r = self._stoppable(jid, fn, prompt, timeout)
                artifacts.store().write_text(jid, f"line/{tag}_script_ch{i + 1}.log", r.text)
                if not r.ok or r.quota or r.auth or r.kind == "budget_exceeded":
                    return r
                part, problems = cr.chapters_parse(jid, spec, r.text)
                if part is not None:
                    cr.chapters_keep(jid, prompt, part)
                    parts.append(part)
                    say(jid, f"  script: chương {i + 1} xong ({len(part['sections'])} section)")
                    break
            else:
                return r                                        # unreadable 3×: write_outputs reports it, the stage retries
        return replace(r, text=cr.chapters_answer(jid, parts))

    def _creative(self, job: dict, stage: str, feedback: str | None) -> bool:
        jid = job["job_id"]
        eng = self.engine_for(jid, stage)
        if eng.get("unavailable") or not eng.get("engine"):
            msg = eng.get("reason") or f"Bước {stage} không có engine khả dụng ở profile hiện tại."
            self.store.update(jid, state="waiting_user", stage=stage, reason="engine_unavailable", resume_at=None)
            checkpoint.write(jid, stage, "awaiting_human", gated=True, reason="engine_unavailable", notes=msg)
            self._push(job, line_api.text(f"⚙ Job #{jid} dừng ở bước {stage}: {msg}\nChọn engine khác ở Web UI hoặc chạy trên máy local."))
            return False
        if eng["engine"] == "chat":
            return self._hand_to_agent(job, stage, feedback)
        say(jid, f"  {stage}: {eng['engine']} (theo {eng['source']})" + (f" · {eng['model']} (theo {eng['model_source']})" if eng["model"] else ""))
        with engines.using(eng["engine"], eng["model"], jid, stage, fallbacks=eng.get("fallbacks")) as call:
            return self._creative_run(job, stage, feedback, eng, call)

    @staticmethod
    def _illustrate(jid: str) -> None:
        """ADR-0053 K2: the real pictures of the script's `show` (Wikimedia Commons) before the scene plan is written, so
        the plan can put them on cards. A network failure is not the step's failure: the plan's QA names what is missing."""
        try:
            ports.media().illustrate(jid)
        except Exception as exc:                                # noqa: BLE001 — reported, the step goes on
            from libs.platform import trace
            trace.log("orchestrator", f"ảnh minh hoạ chưa tải được: {exc}", job=jid, stage="animation_plan", level="warn")

    def _creative_run(self, job: dict, stage: str, feedback: str | None, eng: dict, call: dict) -> bool:
        jid = job["job_id"]
        spec = self._spec(jid, stage)
        local = eng["engine"] == "local"
        # claude without the machine's CLI = Claude API (ADR-0013): the same self-contained prompt + <<<FILE>>> path as local
        api = eng["engine"] == "claude" and capabilities.engine_capability("claude") == "ai.claude_api"
        builder = local or api
        store = artifacts.store()                               # ADR-0021
        before = (store.read_json(jid, "brief.json", default=None) or {}) if stage == "intake" else {}
        fixed = {k: v for k, v in before.items() if k in BRIEF_FIXED or (k in BRIEF_KEPT_IF_SET and v not in (None, ""))}
        # a studio key the job did not have is not the model's to add (job 0064: cast ["nữ-chính"] on a facts video)
        dropped = [k for k in BRIEF_FIXED if k not in before] if stage == "intake" else []
        retries = int(self.lcfg.get("local_max_retries", 3) if local else self.lcfg.get("claude_max_retries", 2))
        issues: list[str] | None = None
        if stage == "animation_plan":                          # a resumed step starts from the issues it left
            self._illustrate(jid)
            jd = store.local_path(jid)                          # mtimes: no store call for them (ADR-0021)
            qa_file, animation_file, script_file = jd / "qa" / "animation_review.json", jd / "animation.json", jd / "script.json"
            if qa_file.is_file() and animation_file.is_file() and script_file.is_file():
                if qa_file.stat().st_mtime >= max(animation_file.stat().st_mtime, script_file.stat().st_mtime):
                    previous_qa = load_json(qa_file)
                    if not previous_qa.get("passed"):
                        issues = [i["message"] for i in previous_qa.get("issues", []) if i["level"] == "BLOCK"]
        chapters = ports.creative().chapters_count(jid) if stage == "script" and builder else 0   # long story (ADR-0050)
        if chapters and issues is None:                         # a resume: the attempt a pause stopped, with its QA issues
            issues = ports.creative().chapters_resumed_issues(jid, feedback)   # (its chapters are in the cache, job 0061)
        for _ in range(retries + 1):
            if chapters:                                        # one model call per chapter, merged into one script.json
                r = self._script_by_chapter(jid, spec, feedback, issues, api)
                if r.kind == "budget_exceeded":
                    self._stop_budget(job, stage, r)
                    return False
            elif local:
                r = self._stoppable(jid, self.local, ports.creative().local_build_prompt(jid, spec, feedback, issues), int(self.lcfg.get("local_timeout_s", 1800)))
                raw = data_dir() / jid / "line" / f"local_{stage}.log"      # raw model answer, for debugging bad output
                raw.parent.mkdir(parents=True, exist_ok=True)
                raw.write_text(r.text, encoding="utf-8")
            elif api:
                r = self._stoppable(jid, self.claude_api, ports.creative().local_build_prompt(jid, spec, feedback, issues, engine="claude_api"),
                                    int(self.lcfg.get("claude_timeout_s", 1200)))
                store.write_text(jid, f"line/claude_api_{stage}.log", r.text)   # raw answer, for debugging bad output
                if r.kind == "budget_exceeded":                 # ADR-0013 §6: the owner decides (raise the cap / other engine / cancel)
                    self._stop_budget(job, stage, r)
                    return False
            else:
                before = code_snapshot(self.guard_root)
                r = self.claude(stage_prompt(jid, spec, feedback, issues), int(self.lcfg.get("claude_timeout_s", 1200)))
                touched = snapshot_changes(before, code_snapshot(self.guard_root))
                if touched:                                     # never go on to run scripts the agent may have changed
                    self._fail(job, stage, "agent_outside_job",
                               "Agent đã sửa file ngoài thư mục job (không chạy tiếp, kiểm tra bằng git diff): " + ", ".join(touched[:10]))
                    return False
            if self._model_stopped(job, stage, r, local, api, call, eng):
                return False
            if not r.ok:
                self._fail(job, stage, "tool_error", r.text)
                return False
            if builder:                                         # chat.sh can't touch files: write them, then do what claude -p did itself
                issues = ports.creative().local_write_outputs(jid, spec, r.text)
                if not issues and stage in ("script", "scene_plan"):
                    try:
                        if stage == "scene_plan":
                            ports.creative().local_apply_character(jid)
                        if stage == "script":
                            ports.creative().local_fill_subtitles(jid)
                            stop = self._fit_script(jid, min(int(self.lcfg.get("local_timeout_s", 1800)), 600),
                                                    call=self.claude_api if api else self.local)
                            # quota / key / budget in the length fix of a long story: pause, the fixes made so far are
                            # kept with its chapters (job 0061). A Short goes on to QA as before (its fit just ends).
                            if stop is not None and chapters:
                                if stop.kind == "budget_exceeded":
                                    self._stop_budget(job, stage, stop)
                                else:
                                    self._model_stopped(job, stage, stop, local, api, call, eng)
                                return False
                        # a redone script may have other sections: the old scene plan is then reset, not an error
                        jobcli.fill(jid, plan_mode="if_matches" if stage == "script" else "require")
                    except (SystemExit, ValueError, KeyError, TypeError) as exc:
                        issues = [f"job fill lỗi: {exc}"]
                if issues:
                    continue
            if stage == "intake":                               # before the schema: the studio's keys are not the model's
                _keep_brief(store, jid, fixed, dropped)
            try:
                for name, rel in self._artifacts(jid, stage).items():
                    if rel.endswith(".json") and has_schema(name):
                        validate(name, load_json(data_dir() / jid / rel))
            except ValueError as exc:
                issues = [f"Schema: {exc}"]
                continue
            missing = [o for o in spec["outputs"] if o not in self._artifacts(jid, stage)]
            if missing:
                issues = [f"Chưa ghi {', '.join(missing)}"]
                continue
            if stage == "script":
                ports.qa().hook_annotate_file(data_dir() / jid / "script.json")   # the studio scores the 5 hooks (Local-AI has no shell)
                from libs.contracts.proposal import brief_for_qa              # + the chosen angle (job 0064)
                qa = ports.qa().script_review(store.read_json(jid, "script.json"),
                               brief_for_qa(store.read_json(jid, "brief.json"), store.read_json(jid, "proposal.json", default=None)),
                               store.read_json(jid, "research_brief.json"))
                store.write_json(jid, "qa/script_review.json", qa)
                if not qa["passed"]:
                    issues = [f"[{i['level']}] {i['message']}" for i in qa["issues"]] + [f"Điểm {qa['score']}/100, cần ≥ {qa['min_score']}"]
                    if builder:
                        issues += ports.creative().local_qa_hints(jid)             # QA speaks seconds; the model needs syllable counts
                    continue
                sq = ports.creative().series_script_issues(jid)                          # series episode: open loop → the next episode
                if sq:
                    issues = sq
                    continue
            if stage == "research":                             # every source link must open (services/qa/link_check.py)
                dead, _ = ports.qa().links_issues_from(ports.qa().links_save(jid, store.read_json(jid, "research_brief.json")))
                if dead:
                    issues = dead
                    continue
                oq = ports.creative().series_outline_issues(jid)        # story with a sườn: the person's characters kept (ADR-0048)
                if oq:
                    issues = oq
                    continue
            if stage == "package":                              # studio writes the facts, then QA (services/qa/captions.py)
                ports.qa().captions_finalize(jid)
                cq = ports.qa().captions_review(jid)
                ports.qa().captions_save_review(jid, cq)
                if not cq["passed"]:
                    issues = cq["issues"]
                    continue
            if stage == "animation_plan":                      # the scene plan of a cartoon (services/qa/qa_animation.py)
                pq = ports.qa().animation_plan_review(store.read_json(jid, "animation.json"), store.read_json(jid, "script.json"),
                                                      store.read_json(jid, "brief.json"), jd)
                store.write_json(jid, "qa/animation_review.json", pq)
                if not pq["passed"]:
                    issues = [i["message"] for i in pq["issues"] if i["level"] == "BLOCK"]
                    continue
            if stage == "scene_plan" and builder:
                sp = ports.creative().local_scene_plan_issues(jid)
                if sp:
                    issues = sp
                    continue
            if stage == "scene_plan":
                jobcli.fill(jid)
            break
        else:
            if chapters:                                        # given up: a redo writes new chapters
                ports.creative().chapters_forget(jid)
            if stage == "script":                               # is the research the cause? → services/orchestrator/fixes.py offers to redo it
                self._check_research_links(jid)
            self._note_qa_failed(jid, stage, eng["engine"], call.get("used_model") or eng["model"] or None, issues or [])
            self._fail(job, stage, "qa_failed", "QA chưa đạt sau khi sửa: " + "; ".join(issues or []))
            return False
        if chapters:                                            # the script passed: the chapters kept for a resume are done
            ports.creative().chapters_forget(jid)

        if stage == "intake":                                   # the model rewrote the brief: what the studio set stays
            _keep_brief(store, jid, fixed, dropped)
        self.store.update(jid, feedback=None)
        if call.get("fallback_note"):                           # model dự phòng did this stage (services/creative/engine.py)
            say(jid, f"  ⚠ {stage}: {call['fallback_note']}")
        ports.creative().engine_record(jid, stage, eng["engine"], call.get("used_model") or eng["model"] or None)
        if stage == "proposal" and auto_approve.enabled(jid):
            return self._auto_pick(job)
        if stage == "proposal" and "proposal" in self._gates(jid):
            return self._ask_proposal(job)
        if spec.get("gate") and stage in self._gates(jid):
            checkpoint.write(jid, stage, "awaiting_human", artifacts=self._artifacts(jid, stage), gated=True)
            self.store.update(jid, state="waiting_user")
            self._push(job, line_api.text(f"⏸️ Job #{jid} · {stage} — cần duyệt\n{self._summary(jid, stage)}\n"
                                          f"Trả lời: \"duyệt #{jid}\" hoặc \"sửa #{jid} <góp ý>\""))
            return False
        note = "QA script đạt" if stage == "script" else "QA tự động đạt (line.gates)"
        if auto_approve.enabled(jid):
            note = f"tự duyệt: {note.replace(' (line.gates)', '')}"
        warns = None
        review_f = data_dir() / jid / "qa" / "script_review.json"
        if stage == "script" and review_f.is_file():           # auto-approved: nobody saw the warnings → keep them in the checkpoint
            w = [i["message"] for i in load_json(review_f).get("issues", []) if i["level"] == "WARN"]
            warns = ("WARN: " + "; ".join(w))[:1000] if w else None
        self._complete(jid, stage, auto_note=note if spec.get("gate") else None,
                       feedback=f"theo góp ý: {feedback}" if feedback and not spec.get("gate") else None, notes=warns)
        if stage == "package":
            return True
        return True

    def _ask_proposal(self, job: dict) -> bool:
        jid = job["job_id"]
        prop = load_json(data_dir() / jid / "proposal.json")
        checkpoint.write(jid, "proposal", "awaiting_human", artifacts={"proposal": "proposal.json"}, gated=True)
        hook_score = ports.qa().hook_score                         # comparable hooks: same scorer as the script QA
        body = "\n".join(f"{o['id']}. {o['title']}\n   “{o['hook']}” · hook {hook_score(o['hook'])['score']}/100"
                         for o in prop["concept_options"])
        rec = prop.get("selected_concept")
        actions = [(f"Chọn {o['id']}{' ⭐' if o['id'] == rec else ''}", f"action=pick&job={jid}&angle={o['id']}")
                   for o in prop["concept_options"]][:3] + [("Hủy job", f"action=cancel&job={jid}")]
        self._push(job, line_api.buttons(f"Job #{jid}: chọn góc video", f"🎬 #{jid} · Chọn góc video",
                                         body + (f"\n\n{self._summary(jid, 'proposal')}" if self._summary(jid, "proposal") else ""), actions))
        self.store.update(jid, state="waiting_user")
        return False

    def _assets(self, job: dict) -> bool:
        jid = job["job_id"]
        if not capabilities.enabled("media.gpu_models"):          # hosting: voice / image / music models are on the studio machine
            return self._media_elsewhere(job, "assets")         # (ADR-0014, G8.7)
        log = data_dir() / jid / "assets" / "runner.log"
        mdir = self._mdir(jid)
        choice = self._music_choice(jid)
        if choice is None and not (mdir / "music.wav").is_file() and auto_approve.enabled(jid):
            choice = self._auto_music(job)              # tự duyệt: no question — config default, best library cut
        if choice is None and self.lcfg.get("music_choice", True) and not (mdir / "music.wav").is_file():
            return self._ask_music(job)                 # LINE: AI or a track from the library, with a suggested cut
        if choice and choice.get("auto_pick"):          # series music "library": pick the track now (script → length)
            choice = self._auto_music(job, source="file", by=choice.get("by") or "thư viện")
        mode = (choice or {}).get("source") or self.cfg.get("music", {}).get("default_source", "ai")
        redo = job.get("reason") == "redo" and job.get("feedback")
        music_redo = job.get("reason") == "music_redo"
        if mode == "file" and choice and choice.get("auto_cut"):  # track picked when the job was made: cut it now,
            choice = self._auto_cut(job, choice)                    # the script (→ video length) exists only now
            if choice is None:
                return self._ask_music(job)
        if mode == "file" and choice and not choice.get("applied"):
            rc, recs = self._run(["uv", "run", "python", "-m", "services.media.music_cut", jid, "--src", choice["src"],
                                  "--from", str(choice["from_s"]), "--length", str(choice["length_s"])], log)
            if rc not in (0, 2):
                self._fail(job, "assets", "tool_error", self._why(rc, recs, f"Cắt nhạc lỗi (exit {rc})")
                           + f" — xem projects/{jid}/assets/runner.log")
                return False
            choice["applied"] = True
            save_json(mdir / "choice.json", choice)
        args = ["./scripts/assets.sh", jid, "--music", mode]
        if music_redo:
            args += ["--only", "music"] + (["--force"] if mode == "ai" else [])
            self.store.update(jid, reason=None)
            what = "lại nhạc nền"
        elif redo:
            args += ["--only", "images", "--scenes", job["feedback"], "--force"]
            self.store.update(jid, feedback=None, reason=None)
            what = "lại ảnh " + job["feedback"]
        else:
            what = "giọng đọc, ảnh, nhạc"
        self._push(job, line_api.text(f"🖼️ Job #{jid}: đang tạo {what}…"
                                      + (" (có thể ~1 giờ, máy tự chạy, xong sẽ báo)" if not music_redo else "")))
        rc, recs = self._run(args, log)
        if (mdir / MUSIC_SWITCH).is_file():                  # web UI stopped the AI music on purpose (_switch_music)
            (mdir / MUSIC_SWITCH).unlink(missing_ok=True)    # → only the music again, from the library
            say(jid, "↷ nhạc AI đã dừng theo yêu cầu → làm lại phần nhạc bằng nhạc thư viện")
            return self._assets({**job, "reason": "music_redo"})
        if rc != 0:
            self._fail(job, "assets", "tool_error", self._why(rc, recs, f"assets.sh lỗi (exit {rc})")
                       + f" — xem projects/{jid}/assets/run.log")
            return False
        m = load_json(data_dir() / jid / "asset_manifest.json")
        if not m["complete"]:
            self._fail(job, "assets", "tool_error", f"Thiếu asset: {', '.join(m['missing'])}")
            return False
        if "assets" not in self._gates(jid):
            self._complete(jid, "assets", auto_note="tự duyệt: đủ asset" if auto_approve.enabled(jid) else "đủ asset")
            return True
        checkpoint.write(jid, "assets", "awaiting_human", artifacts={"asset_manifest": "asset_manifest.json"}, gated=True)
        sheet = self._url(jid, "assets/contact_sheet.jpg")
        msgs = [line_api.image(sheet),
                line_api.buttons(f"Job #{jid}: duyệt ảnh", f"🖼️ #{jid} · Duyệt contact sheet",
                                 f"{len(m['scenes'])} cảnh · giọng {m['voice']['total_voice_s']}s\n🎵 Nhạc: {self._music_label(jid)}"
                                 " (nghe thử 30s ở tin dưới)\n"
                                 f"Làm lại ảnh: gõ \"sửa #{jid} s03,s07\"\n"
                                 f"Đổi nhạc: \"nhạc #{jid}\" (danh sách) · \"nhạc #{jid} 1 0:45\" · \"nhạc #{jid} ai\"",
                                 [("Duyệt → render", f"action=approve&job={jid}"), ("Hủy job", f"action=cancel&job={jid}")])]
        prev = self._final_music_preview(jid)
        if prev:
            msgs.append(prev)
        self._push(job, *msgs)
        self.store.update(jid, state="waiting_user")
        return False

    WORKER_RECHECK_S = 120                                  # worker_offline: look again for a worker this often

    def _media_elsewhere(self, job: dict, stage: str) -> bool:
        """A media step where this process has no media models (hosting, ADR-0014). No worker online → paused
        `worker_offline` (one message, then a quiet look every WORKER_RECHECK_S; the steps done stay done). A worker
        online → the hand-off itself needs the R2 artifact sync of G8.5: said plainly, not guessed."""
        jid = job["job_id"]
        if not capabilities.enabled("media.local_worker"):
            first = job.get("reason") != "worker_offline"
            self.store.update(jid, state="paused", stage=stage, reason="worker_offline", resume_at=time.time() + self.WORKER_RECHECK_S)
            if first:
                msg = (f"Job #{jid} chờ máy local để làm giọng đọc / ảnh / nhạc — trên máy chạy: "
                       "uv run python -m services.orchestrator.media_worker --connect <địa chỉ Temporal của hosting>")
                self.store.log(jid, "failed", f"{stage}|worker_offline|{msg}")
                say(jid, f"  ⏸ {msg}")
                self._push(job, line_api.text(f"🖥 {msg}\nMáy online thì job tự chạy tiếp, các bước đã xong không mất."))
            return False
        self._fail(job, stage, "tool_error", "Máy local đang online nhưng giao bước " + stage + " cho worker chưa làm "
                   "(PLAN G8.7 — cần đồng bộ artifact qua R2 của G8.5). Làm bước này trên studio local.")
        return False

    # ---------- background music (asked on LINE before assets) ----------
    @staticmethod
    def _mdir(jid: str) -> Path:
        return data_dir() / jid / "assets" / "music"

    def _music_choice(self, jid: str) -> dict | None:
        f = self._mdir(jid) / "choice.json"
        return load_json(f) if f.is_file() else None

    def _music_timeout_s(self) -> int:
        return int(self.lcfg.get("music_choice_timeout_s", 300))

    def _music_options(self, jid: str, previews: bool) -> list[dict]:
        """Up to 3 library tracks with a suggested cut (+ a 20 s m4a preview each)."""
        mdir, opts = self._mdir(jid), []
        for n, p in enumerate(music_library.library()[:3], 1):
            try:
                s = ports.catalog().music_suggest(jid, p)
                o = {"n": n, "src": str(p), "name": music_library.display_name(p), "total_s": round(s.total_s, 1),
                     "from_s": s.from_s, "length_s": s.length_s, "reason": s.reason, "label": s.label()}
                if previews:
                    rel = f"assets/music/preview_{n}.m4a"
                    o["preview"], o["preview_s"] = rel, ports.catalog().music_preview(p, s.from_s, data_dir() / jid / rel)
                opts.append(o)
            except Exception as exc:                       # a broken file must not block the job
                say(jid, f"⚠ bỏ qua bài {p.name}: {exc}")
        save_json(mdir / "options.json", {"need_s": ports.catalog().music_needed_length(jid), "options": opts})
        return opts

    def _ask_music(self, job: dict) -> bool:
        jid = job["job_id"]
        self._mdir(jid).mkdir(parents=True, exist_ok=True)
        opts = self._music_options(jid, previews=True)
        need = int(ports.catalog().music_needed_length(jid))
        mins = max(1, self._music_timeout_s() // 60)
        lines = [f"Video cần ~{need}s nhạc. Chọn 1:", "0. 🤖 AI tạo nhạc (ACE-Step, chạy local, lần đầu rất lâu)"]
        for o in opts:
            lines.append(f"{o['n']}. 🎵 {o['name']} · dài {tfmt(o['total_s'])[:-2]}\n   gợi ý cắt {o['label']} — {o['reason']}")
        if opts:
            lines.append(f"\n🎧 Nghe thử 20s đoạn gợi ý của từng bài ở các tin bên dưới (theo thứ tự {', '.join(str(o['n']) for o in opts)}).")
            lines.append(f"Tự chọn đoạn: gõ \"nhạc #{jid} 1 0:45 {need}\" (bài 1, từ 0:45, dài {need}s)")
        else:
            lines.append(f"\nThư viện nhạc chung ({self._lib_rel()}/) chưa có bài nào.")
        lines.append(f"➕ Thêm bài: GỬI FILE NHẠC vào chat này (📎 → File, mp3/m4a/wav ≤ {self.MAX_MUSIC_MB} MB) — bot tự gửi lại danh sách."
                     f" Hoặc chép vào {self._lib_rel()}/ rồi gõ \"nhạc #{jid}\"")
        lines.append(f"⏱️ Không chọn trong {mins} phút → AI tạo nhạc.")
        actions = [("🤖 AI tạo nhạc", f"action=music&job={jid}&pick=ai")] + \
                  [(f"🎵 Bài {o['n']} (gợi ý)", f"action=music&job={jid}&pick={o['n']}") for o in opts]
        if self._reopened(jid):                             # finished video: offer to undo the reopen
            actions.append(("↩️ Giữ nhạc cũ", f"action=music&job={jid}&pick=keep"))
            lines.append(f"↩️ Đổi ý: bấm \"Giữ nhạc cũ\" hoặc gõ \"giữ nhạc cũ #{jid}\" — giữ nguyên video đã có.")
        msgs = [line_api.buttons(f"Job #{jid}: chọn nhạc nền", f"🎵 #{jid} · Chọn nhạc nền", "\n".join(lines), actions)]
        msgs += [line_api.audio(self._url(jid, o["preview"]), o["preview_s"]) for o in opts if o.get("preview")]
        self.store.update(jid, state="waiting_user", stage="assets", reason="music_choice")
        self._push(job, *msgs)
        return False

    def _music_timeouts(self) -> None:
        """No answer within line.music_choice_timeout_s → AI music (user decision: default AI)."""
        for job in self.store.in_state("waiting_user"):
            jid = job["job_id"]
            if job.get("reason") != "music_choice" or time.time() - job["updated"] < self._music_timeout_s():
                continue
            cp = checkpoint.read(jid, "assets")
            if cp and cp["status"] == "awaiting_human":      # re-listing at the contact sheet: keep current music
                self.store.update(jid, reason=None)
                continue
            save_json(self._mdir(jid) / "choice.json", {"source": "ai", "by": "timeout"})
            self.store.update(jid, state="queued", reason=None)
            self._push(job, line_api.text(f"⏱️ Job #{jid}: không chọn nhạc trong {max(1, self._music_timeout_s() // 60)} phút"
                                          " → dùng AI tạo nhạc. Đổi sau được ở bước duyệt contact sheet."))

    def pick_library_music(self, jid: str, by: str = "series") -> str:
        """Series music "library": the job takes a library track at its music step (best cut for its own length)."""
        mdir = self._mdir(jid)
        mdir.mkdir(parents=True, exist_ok=True)
        save_json(mdir / "choice.json", {"source": "file", "auto_pick": True, "by": by})
        return "🎵 Nhạc: thư viện — chọn bài và đoạn cắt khi tới bước nhạc"

    def preselect_music(self, jid: str, name: str) -> str:
        """Tạo video → "Chọn bài trong thư viện": remember the TRACK only. The cut needs the video length, known
        after the script — _assets finds the best window then (same as the LINE list) and says so."""
        src = music_library.library_dir() / name
        if "/" in name or name.startswith(".") or src.suffix.lower() not in music_library.AUDIO_EXT or not src.is_file():
            raise ValueError(f"Không thấy bài {name!r} trong thư viện nhạc")
        mdir = self._mdir(jid)
        mdir.mkdir(parents=True, exist_ok=True)
        save_json(mdir / "choice.json", {"source": "file", "src": str(src.resolve()), "name": music_library.display_name(src),
                                         "auto_cut": True, "by": "UI", "applied": False})
        return f"🎵 Nhạc: {music_library.display_name(src)} — tự cắt đoạn hay nhất khi tới bước nhạc"

    def _auto_cut(self, job: dict, choice: dict) -> dict | None:
        jid = job["job_id"]
        src = Path(choice["src"])
        try:
            if not src.is_file():
                raise FileNotFoundError(f"không còn file {src.name} trong thư viện")
            sg = ports.catalog().music_suggest(jid, src)
        except (OSError, ValueError, SystemExit, subprocess.SubprocessError) as exc:
            (self._mdir(jid) / "choice.json").unlink(missing_ok=True)
            self._push(job, line_api.text(f"⚠️ Job #{jid}: không dùng được bài đã chọn ({exc}) → chọn lại nhạc."))
            return None
        choice = {**choice, "from_s": sg.from_s, "length_s": sg.length_s, "reason": sg.reason, "auto_cut": False}
        save_json(self._mdir(jid) / "choice.json", choice)
        self._push(job, line_api.text(f"🎵 Job #{jid}: bài đã chọn lúc tạo — {choice['name']}, cắt {sg.label()} ({sg.reason})."
                                      f" Đổi đoạn/bài ở bước duyệt contact sheet."))
        return choice

    def _music_label(self, jid: str) -> str:
        c = self._music_choice(jid) or {}
        if c.get("auto_pick"):                                 # series "library": the track is chosen at the music step
            return "thư viện — chọn bài và đoạn cắt khi tới bước nhạc"
        if c.get("source") == "file" and c.get("auto_cut"):
            return f"{c.get('name', Path(c['src']).name)}, tự cắt khi tới bước nhạc"
        if c.get("source") == "file":
            return f"{c.get('name', Path(c['src']).name)}, cắt {tfmt(c['from_s'])[:-2]} → {tfmt(c['from_s'] + c['length_s'])[:-2]}"
        meta = self._mdir(jid) / "music.json"
        tool = load_json(meta).get("tool", "") if meta.is_file() else ""
        return "AI tạo (ACE-Step)" if c.get("source") == "ai" or "ace" in tool.lower() else (tool or "—")

    def _final_music_preview(self, jid: str) -> dict | None:
        wav = self._mdir(jid) / "music.wav"
        if not wav.is_file():
            return None
        try:
            dur = ports.catalog().music_preview(wav, 0.0, self._mdir(jid) / "preview_final.m4a", 30.0)
        except Exception as exc:
            say(jid, f"⚠ không tạo được bản nghe thử nhạc: {exc}")
            return None
        return line_api.audio(self._url(jid, "assets/music/preview_final.m4a"), dur)

    MAX_MUSIC_MB = 50

    @staticmethod
    def _lib_rel() -> str:
        lib = music_library.library_dir()
        return str(lib.relative_to(PROJECT_ROOT)) if PROJECT_ROOT in lib.parents else str(lib)

    @staticmethod
    def _safe_name(name: str) -> str:
        """ASCII file name without accents/spaces; keeps the extension."""
        import unicodedata
        stem, ext = Path(name).stem, Path(name).suffix.lower()
        stem = unicodedata.normalize("NFKD", stem.replace("đ", "d").replace("Đ", "D")).encode("ascii", "ignore").decode()
        stem = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._-")[:60] or "nhac"
        return stem + ext

    def receive_music(self, kind: str, file_name: str | None, data: bytes | None) -> str:
        """Owner sent an audio/file message on LINE → save to the common library, re-send the list to the job waiting for it."""
        with self._cmd_lock:
            return self._receive_music(kind, file_name, data)

    def _receive_music(self, kind: str, file_name: str | None, data: bytes | None) -> str:
        if kind == "file" and Path(file_name or "").suffix.lower() not in music_library.AUDIO_EXT:
            return f"📎 Chỉ nhận file nhạc ({', '.join(e[1:] for e in music_library.AUDIO_EXT)}). Gửi lại bằng mục File trong LINE."
        if not data:
            return f"⚠️ Không tải được file từ LINE (lỗi mạng hoặc lớn hơn {self.MAX_MUSIC_MB} MB). Thử gửi lại."
        lib = music_library.library_dir()
        lib.mkdir(parents=True, exist_ok=True)
        name = self._safe_name(file_name) if kind == "file" else dt.datetime.now().strftime("line_%Y%m%d_%H%M%S.m4a")
        dst, k = lib / name, 2
        while dst.exists():
            dst, k = lib / f"{Path(name).stem}-{k}{Path(name).suffix}", k + 1
        dst.write_bytes(data)
        try:
            total = float(ffprobe(dst).get("duration") or 0)
        except Exception:
            total = 0.0
        if total < 5:
            dst.unlink(missing_ok=True)
            return "⚠️ File này không đọc được như nhạc (hoặc ngắn hơn 5 giây) — đã bỏ."
        say(None, f"🎵 nhận nhạc từ LINE → {self._lib_rel()}/{dst.name} ({tfmt(total)[:-2]})")   # library is not under data_dir()
        msg = f"🎵 Đã lưu \"{dst.name}\" ({tfmt(total)[:-2]}) vào thư viện nhạc chung {self._lib_rel()}/."
        waiting = [j for j in self.store.in_state("waiting_user")
                   if j.get("reason") == "music_choice"
                   or ((checkpoint.read(j["job_id"], "assets") or {}).get("status") == "awaiting_human")]
        if waiting:
            job = waiting[-1]
            self._ask_music(job)
            return msg + f"\nĐã gửi lại danh sách nhạc cho job #{job['job_id']} — bài vừa gửi là số 1."
        return msg + "\nBài này sẽ đứng đầu danh sách khi job tới bước chọn nhạc."

    REOPEN_NOTE = "mở lại để đổi nhạc (LINE)"
    APPROVALS = "approvals.json"                               # in BACKUP: approved_by of assets / compose before
    MUSIC_DRAFT_BY = "đổi nhạc (LINE)"
    BACKUP = ".before_music_change"
    MUSIC_FILES = ("music.wav", "music.json", "choice.json", "options.json")

    def _reopened(self, jid: str) -> dict | None:
        """Assets checkpoint written by _reopen_for_music (the done job is waiting for a music change)."""
        cp = checkpoint.read(jid, "assets")
        return cp if cp and cp["status"] == "awaiting_human" and cp.get("feedback") == self.REOPEN_NOTE else None

    def _reopen_for_music(self, jid: str) -> None:
        """Done job, new music: assets back to awaiting_human; edit/compose/package paused so they run again.

        The current music + manifest are backed up so `giữ nhạc cũ #id` can undo it before the new render.
        """
        job, mdir = data_dir() / jid, self._mdir(jid)
        try:                                                    # the finished video stays the release; the new one is a draft
            releases.open_draft(jid, by=self.MUSIC_DRAFT_BY)
        except releases.ReleaseError as exc:
            say(jid, f"⚠ không mở được bản nháp: {exc}")
        bak = mdir / self.BACKUP
        shutil.rmtree(bak, ignore_errors=True)
        bak.mkdir(parents=True)
        for f in [*(mdir / n for n in self.MUSIC_FILES), *mdir.glob("music_source.*"), job / "asset_manifest.json"]:
            if f.is_file():
                shutil.copy2(f, bak / f.name)
        approvals = {st: (checkpoint.read(jid, st) or {}).get("approved_by") for st in ("assets", "compose")}
        (bak / self.APPROVALS).write_text(json.dumps(approvals), encoding="utf-8")   # who opened the gates before
        checkpoint.write(jid, "assets", "awaiting_human", artifacts=self._artifacts(jid, "assets"), gated=True,
                         feedback=self.REOPEN_NOTE)
        for st in ("edit", "compose", "package"):
            if checkpoint.read(jid, st):
                checkpoint.write(jid, st, "paused", reason="music_redo", notes="đổi nhạc → làm lại")
        self.store.update(jid, state="waiting_user", stage="assets", reason=None)

    def _keep_old_music(self, job: dict) -> str:
        """Undo a music change on a finished job: restore music + checkpoints, job is done again (no re-render)."""
        jid = job["job_id"]
        if not self._reopened(jid):
            return (f"Job #{jid} không ở bước đổi nhạc của video đã xong — không có gì để hủy.\n"
                    f"(Đang chọn nhạc cho job mới thì bấm một nút, hoặc gõ \"nhạc #{jid} ai\".)")
        if job["state"] == "running" or job.get("reason") == "music_redo":
            return f"Job #{jid} đang cắt nhạc mới. Đợi bot gửi lại contact sheet rồi gõ lại."
        job_dir, mdir = data_dir() / jid, self._mdir(jid)
        bak = mdir / self.BACKUP
        rel = releases.info(jid)
        if rel["draft"] and rel["current"]:                    # the release holds the old music, video and checkpoints
            releases.discard(jid)                              # (with their real approvals: human / auto)
            shutil.rmtree(bak, ignore_errors=True)
            self.store.update(jid, state="done", stage=None, reason=None, feedback=None)
            return f"↩️ Đã hủy đổi nhạc — job #{jid} giữ nhạc cũ và video cũ (bản phát hành v{rel['current']}):\n{job_dir / 'final.mp4'}"
        approvals = {}
        try:
            approvals = json.loads((bak / self.APPROVALS).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        changed = (mdir / "music.wav").is_file() and \
            (mdir / "music.wav").stat().st_mtime > dt.datetime.fromisoformat(self._reopened(jid)["updated_at"]).timestamp()
        if bak.is_dir():
            for n in self.MUSIC_FILES:
                (mdir / n).unlink(missing_ok=True)
            for old in mdir.glob("music_source.*"):
                old.unlink()
            for f in bak.iterdir():
                if f.name != self.APPROVALS:
                    shutil.copy2(f, (job_dir if f.name == "asset_manifest.json" else mdir) / f.name)
            shutil.rmtree(bak)
        elif changed:
            return f"Không có bản lưu nhạc cũ của job #{jid}. Chọn lại bài/đoạn cũ bằng \"nhạc #{jid} …\" rồi duyệt."
        else:
            (mdir / "options.json").unlink(missing_ok=True)
        auto = approvals.get("assets") == "auto"               # keep who opened the gate before the music change
        checkpoint.write(jid, "assets", "completed", artifacts=self._artifacts(jid, "assets"), gated=True,
                         human_approved=not auto, approved_by="auto" if auto else "human",
                         feedback="giữ nhạc cũ (hủy đổi nhạc qua LINE)")
        for st in ("edit", "compose", "package"):
            cp = checkpoint.read(jid, st)
            if cp and cp["status"] == "paused" and cp.get("reason") == "music_redo":
                if approvals.get(st) == "auto":
                    self._complete(jid, st, auto_note="giữ nguyên (hủy đổi nhạc)")
                else:
                    self._complete(jid, st, feedback="giữ nguyên (hủy đổi nhạc)")
        self.store.update(jid, state="done", stage=None, reason=None, feedback=None)
        return f"↩️ Đã hủy đổi nhạc — job #{jid} giữ nhạc cũ và video cũ:\n{data_dir() / jid / 'final.mp4'}"

    def _resume_refused(self, job: dict) -> str | None:
        """Chạy tiếp would make the same video again: a render that failed its length QA (job 0057: resumed, rendered
        again to the same 73.88 s, failed again). Nothing between the two runs changes the length — one of the fixes
        does (fixes.options: accept / voice_faster / rewrite). None = resume as usual."""
        from services.orchestrator import fixes
        jid, stage = job["job_id"], job.get("stage") or ""
        if job["state"] != "failed" or job.get("reason") != "qa_failed" or stage not in fixes.VIDEO_STAGES:
            return None
        p = fixes.length_problem(jid)
        if not p or not fixes.options(jid, stage, "qa_failed"):
            return None
        return (f"⏸ Job #{jid} trượt QA thời lượng ({p['video_s']:.1f}s, cần {p['lo']:.0f}–{p['hi']:.0f}s): chạy tiếp sẽ "
                f"render lại y hệt và trượt lần nữa. Chọn một cách sửa ở trang job, hoặc gõ: cách sửa #{jid}")

    def _fix(self, job: dict, args: dict) -> str:
        """One of the fixes of a failed job (services/orchestrator/fixes.py), picked on the web UI. The options are computed again
        here: the browser says WHICH fix, never how (factor, …). accept = a person approves the render as it is."""
        from services.orchestrator import fixes, invalidate
        jid, fid = job["job_id"], str(args.get("fix") or "")
        if job["state"] not in ("failed", "paused"):
            return f"Job #{jid} không ở trạng thái lỗi — không có gì để sửa."
        if not fid:                                               # LINE “cách sửa #0017”: the buttons again
            offer = self._fix_message(jid, job.get("stage") or "", job.get("reason") or "")
            if not offer:
                return f"Job #{jid} chưa có cách sửa tự động cho lỗi này ({job.get('reason')}) — xem lý do ở tin lỗi, sửa xong gõ: resume #{jid}"
            self._push(job, offer)
            return f"🛠 Đã gửi các cách sửa của job #{jid} (⭐ = nhanh nhất)."
        opt = next((o for o in fixes.options(jid, job.get("stage") or "", job.get("reason") or "") if o["id"] == fid), None)
        if not opt:
            return f"Cách sửa “{fid}” không còn áp dụng cho job #{jid} (job đã đổi?) — tải lại trang."
        by = f"cách sửa: {opt['label']}"
        anim = jobcli.pipeline_name(jid) != "shorts-viral"         # cartoon / story-dub (ADR-0059): the video step is its yaml's, voices → … → video
        if fid == "accept" and str(args.get("confirm") or "") != "1":   # LINE: one more tap to accept the risk (the UI asks itself)
            self._push(job, line_api.buttons(f"Job #{jid}: xác nhận chấp nhận rủi ro", f"⚠️ #{jid} · Chấp nhận rủi ro?",
                                             f"{opt['effect']}\nVideo giữ nguyên độ dài này khi đăng — bạn tự kiểm tra nền tảng trước khi đăng.",
                                             [("Tôi chấp nhận", f"action=fix&job={jid}&fix=accept&confirm=1")]))
            return f"⚠️ Job #{jid}: bấm “Tôi chấp nhận” ở tin dưới để dùng bản này (không bấm = giữ nguyên)."
        if fid == "accept_qa" and str(args.get("confirm") or "") != "1":   # LINE: one more tap (the app asks itself)
            self._push(job, line_api.buttons(f"Job #{jid}: xác nhận chấp nhận rủi ro QA", f"⚠️ #{jid} · Chấp nhận rủi ro QA?",
                                             f"{opt['effect']}\nVideo có thể sai / lệch như các lỗi trên — bạn tự xem lại trước khi đăng.",
                                             [("Tôi chấp nhận", f"action=fix&job={jid}&fix=accept_qa&confirm=1")]))
            return f"⚠️ Job #{jid}: bấm “Tôi chấp nhận” ở tin dưới để làm tiếp với bản này (không bấm = giữ nguyên)."
        if fid == "accept_qa":
            return self._accept_qa(job, opt)
        if fid == "accept":
            # remember WHICH failed checks the person accepted: posting (services/publish/preflight.py) lets exactly those
            # pass — a new render writes a new report without it
            rf = data_dir() / jid / "render_report.json"
            rep = load_json(rf)
            rep["accepted"] = {"by": "human", "checks": [c["name"] for c in rep.get("checks", []) if not c.get("pass")]
                               or ["?"], "at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
                               "note": opt["effect"][:500]}
            from libs.contracts.schemas import validate
            validate("render_report", rep)
            save_json(rf, rep)
            self._complete(jid, jobcli.video_stage(jid), feedback=f"chấp nhận video như đã render ({opt['label']})")
            self.store.update(jid, state="queued", reason=None)
            say(jid, f"✔ {by}")
            return f"✔ Job #{jid}: {opt['label'].lower()} — chạy tiếp sang Caption."
        if fid == "voice_faster":
            log = data_dir() / jid / "assets" / "runner.log"
            rc, recs = self._run(["uv", "run", "python", "-m", "services.media.voice_speed", jid, "--factor", str(opt["factor"])], log)
            if rc != 0:
                return f"✘ Không đổi được tốc độ giọng: {self._why(rc, recs, f'exit {rc}')} — xem projects/{jid}/assets/runner.log"
            if anim:      # voices again (same words → no TTS; new timings + Whisper syllables for the mouths), page, video
                checkpoint.reset(jid, "voices", reason=by)
                invalidate.after_change(jid, "voices", "structure", by=by)
            else:
                invalidate.after_change(jid, "assets", "structure", by=by)    # edit + render (+ caption) again
            self.store.update(jid, state="queued", stage="voices" if anim else "edit", reason=None, resume_at=None)
            say(jid, f"⏩ {by}")
            return f"⏩ Job #{jid}: giọng đọc ×{opt['factor']:g} — đang dựng + render lại ({opt['effect'].split('.')[0]})."
        if fid == "rewrite":
            note = fixes.rewrite_note(jid)                    # before the voice is moved to versions/ (it is measured)
            invalidate.before_change(jid, "script", by=by, note="trước khi viết lại cho vừa thời lượng")
            checkpoint.reset(jid, "script", reason="viết lại cho vừa thời lượng")
            invalidate.after_change(jid, "script", "structure", by=by)
            self.store.update(jid, state="queued", stage="script", reason=None, resume_at=None, feedback=note)
            say(jid, f"✍️ {by}")
            return f"✍️ Job #{jid}: viết lại kịch bản cho vừa thời lượng (tốn token) — rồi tạo lại giọng, dựng, render."
        if fid == "redo_research":
            note = fixes.research_note(jid)                   # before the reset: it reads the failed QA / dead links
            invalidate.before_change(jid, "research", by=by, note="trước khi làm lại research")
            checkpoint.reset(jid, "research", reason="làm lại research (link nguồn / số liệu)")
            invalidate.after_change(jid, "research", "structure", by=by)    # góc → … → caption: chưa làm
            self.store.update(jid, state="queued", stage="research", reason=None, resume_at=None, feedback=note)
            say(jid, f"🔎 {by}")
            return f"🔎 Job #{jid}: làm lại từ bước Research (tốn token) — rồi chọn lại góc, kịch bản, cảnh, giọng · ảnh, render."
        if fid == "retry_script":
            note = fixes.script_note(jid)
            invalidate.before_change(jid, "script", by=by, note="trước khi viết lại theo lỗi QA")
            checkpoint.reset(jid, "script", reason="viết lại theo lỗi QA")
            invalidate.after_change(jid, "script", "structure", by=by)
            self.store.update(jid, state="queued", stage="script", reason=None, resume_at=None, feedback=note)
            say(jid, f"✍️ {by}")
            return f"✍️ Job #{jid}: viết lại kịch bản theo lỗi QA (tốn token)."
        return f"Cách sửa “{fid}” chưa làm được tự động."

    def _accept_qa(self, job: dict, opt: dict) -> str:
        """ADR-0064: a person lets a creative step go on as it is — its QA blocked it, its last output was written by a
        model of this machine and is valid. The step is completed (a gate: approved by that person), what was accepted
        goes to qa/accepted_risks.json (posting warns, never by itself), the job goes on with the next step."""
        from libs.contracts import accepted_risks
        from services.orchestrator import fixes
        jid, stage = job["job_id"], job.get("stage") or ""
        d = fixes.local_qa_failure(jid, stage)
        if not d or not self._outputs_valid(jid, stage):          # changed since the failure: nothing to accept
            return f"Bản {stage} của job #{jid} không còn dùng được (file hỏng / đã đổi) — chọn cách sửa khác."
        if stage == "scene_plan":                                # what a passed scene plan gets (the loop's `break`)
            try:
                jobcli.fill(jid)
            except (SystemExit, ValueError, KeyError, TypeError) as exc:
                return f"✘ Không điền được phân cảnh của job #{jid}: {exc} — chọn cách sửa khác."
        accepted_risks.accept(jid, stage, d.get("files") or sorted(self._artifacts(jid, stage).values()),
                              engine=d["engine"], model=d.get("model"), issues=d.get("issues") or [], score=d.get("score"))
        ports.creative().engine_record(jid, stage, d["engine"], d.get("model") or None)
        n = len(d.get("issues") or [])
        self._complete(jid, stage, feedback=f"chấp nhận rủi ro QA ({n} lỗi chặn, model {d.get('model') or 'Ollama theo máy'})")
        self.store.update(jid, state="queued", reason=None, resume_at=None, feedback=None)
        say(jid, f"⚠ {stage}: chấp nhận rủi ro QA ({n} lỗi chặn) — chạy tiếp")
        return f"⚠️ Job #{jid}: đã chấp nhận rủi ro QA ở bước {stage} — chạy tiếp các bước sau. Khi đăng sẽ có cảnh báo, không tự đăng."

    def _track_option(self, jid: str, name: str) -> dict:
        """A library track by file name + its best cut for this job's video (like one line of the LINE list)."""
        src = music_library.library_dir() / name
        if not name or "/" in name or name.startswith(".") or src.suffix.lower() not in music_library.AUDIO_EXT or not src.is_file():
            raise ValueError(f"Không thấy bài {name!r} trong thư viện nhạc")
        s = ports.catalog().music_suggest(jid, src)
        return {"n": 0, "src": str(src.resolve()), "name": music_library.display_name(src), "total_s": round(s.total_s, 1),
                "from_s": s.from_s, "length_s": s.length_s, "reason": s.reason, "label": s.label()}

    def _switch_music(self, job: dict, args: dict) -> str:
        """Web UI, while Giọng · ảnh · nhạc runs: stop the AI music (ACE-Step — very slow on a small GPU, job 0017) and
        use the library — a given track, or the best one for the video. Voice and pictures already made stay.
        assets.sh skips the AI step once switch.json is there (services.media.music is stopped if it started), then
        _assets does only the music again (music_redo) with the new choice."""
        jid = job["job_id"]
        # also a job left by a stopped gateway (./run.sh again while ACE-Step ran): paused, reason orphan_process
        orphan = job["state"] == "paused" and job.get("reason") in ORPHAN_REASONS and job.get("stage") == "assets"
        if not (job["state"] == "running" and job.get("stage") == "assets") and not orphan:
            return (f"Job #{jid} không đang tạo nhạc ({job['state']} · {job.get('stage') or '—'}) — đổi nhạc ở mục Nhạc nền "
                    "khi bước Giọng · ảnh · nhạc xong.")
        track = str(args.get("track") or "").strip()
        try:
            msg = self.preselect_music(jid, track) if track else self.pick_library_music(jid, by="UI · dừng nhạc AI")
            if track and (args.get("from") or args.get("length")):      # the person set the cut in the picker
                f = self._mdir(jid) / "choice.json"
                ch = load_json(f)
                total = ports.catalog().music_suggest(jid, Path(ch["src"])).total_s
                start = parse_time(args["from"]) if args.get("from") else 0.0
                if start >= total:
                    raise ValueError(f"Bài chỉ dài {tfmt(total)[:-2]} — chọn điểm bắt đầu sớm hơn")
                length = parse_time(args["length"]) if args.get("length") else ports.catalog().music_needed_length(jid)
                save_json(f, {**ch, "from_s": start, "length_s": min(length, total - start), "auto_cut": False, "applied": False})
                msg += f" (cắt {tfmt(start)[:-2]}, dài {min(length, total - start):.0f}s)"
        except ValueError as exc:
            return f"✘ {exc}"
        from services.orchestrator import orphans
        if orphan:                                            # no runner waits for that assets.sh: stop its whole tree,
            stopped = orphans.stop_music(jid)                 # then only the music again (voice + pictures are there)
            for o in [o for o in orphans.scan() if o["job"] == jid]:
                stopped += orphans.stop(o["pid"])["pids"]
            self.store.update(jid, state="queued", reason="music_redo", resume_at=None)
            say(jid, f"⏹ dừng nhạc AI (tiến trình của gateway trước) → {msg}")
            return f"⏹ Đã dừng nhạc AI của job #{jid}. {msg}. Giọng đọc + ảnh giữ nguyên; runner làm lại phần nhạc ngay."
        save_json(self._mdir(jid) / MUSIC_SWITCH, {"to": track or "library", "at": time.time()})
        stopped = orphans.stop_music(jid)
        say(jid, f"⏹ dừng nhạc AI theo yêu cầu ({len(stopped)} tiến trình) → {msg}")
        return (f"⏹ Đã dừng nhạc AI của job #{jid}" + ("" if stopped else " (chưa bắt đầu — sẽ bỏ qua)")
                + f". {msg}. Giọng đọc + ảnh giữ nguyên; runner làm lại phần nhạc ngay sau đó.")

    def _choose_music(self, job: dict, args: dict) -> str:
        jid, pick = job["job_id"], str(args.get("pick", "list"))
        if job["state"] == "cancelled":
            return f"Job #{jid} đã hủy."
        if pick == "keep":
            return self._keep_old_music(job)
        if job["state"] == "running" and job.get("stage") in ("assets", "edit", "compose"):
            return f"Job #{jid} đang chạy bước {job['stage']}. Đổi nhạc khi bot gửi contact sheet hoặc khi job xong."
        cp = checkpoint.read(jid, "assets")
        reopened = ""
        if cp and cp["status"] == "completed":
            if job["state"] == "running":
                return f"Job #{jid} đang chạy bước {job.get('stage')}. Đợi xong rồi gõ lại."
            self._reopen_for_music(jid)                       # finished video → back to the contact-sheet gate
            job = self.store.get(jid)
            cp = checkpoint.read(jid, "assets")
            reopened = f"🔁 Mở lại job #{jid} để đổi nhạc (giữ nguyên giọng đọc + ảnh; sau đó render lại video).\n"
        at_gate = bool(cp and cp["status"] == "awaiting_human")
        if pick == "list":
            if job["state"] == "running":
                return f"Job #{jid} đang chạy bước {job.get('stage')}. Bot sẽ gửi danh sách nhạc trước khi tạo asset."
            self._ask_music(job)
            return reopened + f"🎵 Đã gửi danh sách nhạc cho job #{jid}."
        mdir = self._mdir(jid)
        mdir.mkdir(parents=True, exist_ok=True)
        if pick == "ai":
            choice, text = {"source": "ai", "by": "LINE"}, "🤖 AI tạo nhạc"
        else:
            f = mdir / "options.json"
            if pick == "track":                               # web UI picker: ANY track of the library, by name
                try:
                    o = self._track_option(jid, str(args.get("track") or ""))
                except ValueError as exc:
                    return f"✘ {exc}"
                pick = o["name"]
            else:
                opts = load_json(f)["options"] if f.is_file() else self._music_options(jid, previews=False)
                o = next((x for x in opts if str(x["n"]) == pick), None)
            if not o:
                return f"Không có bài số {pick}. Gõ \"nhạc #{jid}\" để xem danh sách."
            try:
                start = parse_time(args["from"]) if args.get("from") else o["from_s"]
                length = parse_time(args["length"]) if args.get("length") else o["length_s"]
            except ValueError as exc:
                return str(exc)
            if start >= o["total_s"]:
                return f"Bài {pick} chỉ dài {tfmt(o['total_s'])[:-2]} — chọn điểm bắt đầu sớm hơn."
            length = min(length, o["total_s"] - start)
            choice = {"source": "file", "src": o["src"], "name": o["name"], "from_s": start, "length_s": length,
                      "by": "LINE", "applied": False}
            text = f"🎵 Bài {pick}: {o['name']}, cắt {tfmt(start)[:-2]} → {tfmt(start + length)[:-2]} ({length:.0f}s)"
            if length + 0.5 < ports.catalog().music_needed_length(jid):
                text += f"\n🔁 Ngắn hơn ~{ports.catalog().music_needed_length(jid):.0f}s video cần — đoạn này sẽ tự lặp lại (nối mờ 2s) cho đủ video."
        save_json(mdir / "choice.json", choice)
        text = reopened + text
        if at_gate:
            self.store.update(jid, state="queued", reason="music_redo")
            return text + f"\nĐang làm lại nhạc, xong sẽ gửi lại contact sheet của job #{jid}."
        if job["state"] == "waiting_user" and job.get("reason") == "music_choice":
            self.store.update(jid, state="queued", reason=None)
            return text + f"\nJob #{jid} chạy tiếp: giọng đọc, ảnh, nhạc (máy tự chạy, xong gửi contact sheet)."
        return text + f"\nĐã ghi nhận trước — job #{jid} sẽ dùng nhạc này khi tới bước tạo asset."

    def _compose(self, job: dict) -> bool:
        jid = job["job_id"]
        rc, recs = self._run(ports.media().render_argv(outgoing.render_job(jid)), data_dir() / jid / "build" / "runner.log")
        report_f = data_dir() / jid / "render_report.json"
        # a render that wrote no report this time: the old report must not pass for the new one
        compose_rec = next((r for r in reversed(recs) if r.get("tool") == "compose"), None)
        if rc not in (0, 2) or not report_f.is_file() or (recs and compose_rec is None):
            self._fail(job, "compose", "tool_error", self._why(rc, [r for r in recs if r.get("kind") != "qa_failed"],
                                                               f"render.sh lỗi (exit {rc})") + f" — xem projects/{jid}/build/render.log")
            return False
        rep = load_json(report_f)
        if not rep["passed"]:
            bad = "; ".join(f"{c['name']}: {c['value']}" for c in rep["checks"] if not c["pass"])
            self._fail(job, "compose", "qa_failed", f"QA video chưa đạt: {bad}")
            return False
        if "compose" in self._gates(jid):
            checkpoint.write(jid, "compose", "awaiting_human", artifacts={"render_report": "render_report.json"}, gated=True)
            self.store.update(jid, state="waiting_user")
            self._push(job, line_api.video(self._url(jid, "final.mp4"), self._url(jid, "qa/hook.jpg")),
                       line_api.buttons(f"Job #{jid}: duyệt video", f"🎬 #{jid} · Duyệt video", "Xem video ở trên.",
                                        [("Duyệt", f"action=approve&job={jid}")]))
            return False
        self._complete(jid, "compose", auto_note=f"QA video đạt ({rep['duration_s']:.1f}s, {rep.get('integrated_lufs')} LUFS)")
        return True

    def _finish(self, job: dict) -> None:
        jid = job["job_id"]
        rep = load_json(data_dir() / jid / "render_report.json")
        paths = "\n".join(display_paths(data_dir() / jid / "final.mp4"))
        self.store.update(jid, state="done", stage=None)
        try:                                                    # a finished video is a release (v1; a draft → v2…)
            rel = releases.info(jid)
            # only the draft the runner opened itself (music change on LINE); a web UI draft is published by the person
            if rel["draft"] and rel["draft"].get("by") == self.MUSIC_DRAFT_BY and releases.all_done(jid):
                releases.publish(jid, by="runner", note="đổi nhạc qua LINE")
            else:
                releases.ensure_release(jid)
        except releases.ReleaseError as exc:
            say(jid, f"⚠ chưa lưu được bản phát hành: {exc}")
        msgs = [line_api.text(f"✅ Job #{jid} hoàn thành — {rep['duration_s']:.0f}s, 1080×1920, {rep.get('integrated_lufs')} LUFS\n"
                              f"🎬 Video:\n{paths}\n📝 Caption: projects/{jid}/captions.md\n"
                              f"▶️ Xem nhanh (24h): {self._url(jid, 'final.mp4')}\n"
                              "Trước khi đăng: bật nhãn AI + điền nguồn nhạc (xem captions.md)")]
        if (data_dir() / jid / "qa" / "sheet.jpg").is_file():   # 9 frames of the whole video (services/qa/video_qa.py)
            msgs.insert(0, line_api.image(self._url(jid, "qa/sheet.jpg")))
        if (data_dir() / jid / "qa" / "hook.jpg").is_file():
            msgs.insert(0, line_api.video(self._url(jid, "final.mp4"), self._url(jid, "qa/hook.jpg")))
        warns = [c for c in rep.get("checks", []) if c.get("warn")]
        if warns:
            msgs[-1] = line_api.text(msgs[-1]["text"] + "\n" + "\n".join(f"⚠ {c['name']}: {c['value']}" for c in warns))
        self._push(job, *msgs)

    # ---------- start / stop notices ----------
    STATE_VI = {"queued": "chờ chạy", "running": "đang chạy", "waiting_user": "chờ bạn duyệt",
                "waiting_agent": "chờ agent trong chat", "paused": "tạm dừng"}

    def _progress(self, job: dict) -> str:
        jid, stage = job["job_id"], job.get("stage") or ""
        if stage == "assets":
            plan_f = data_dir() / jid / "scene_plan.json"
            if plan_f.is_file():
                scenes = load_json(plan_f)["scenes"]
                copies = {s.get("id") for s in scenes if s.get("same_image_as")}   # ADR-0050: reused pictures are copies
                total = sum(s.get("visual_type") == "ai_image" and not s.get("same_image_as") for s in scenes)
                img = data_dir() / jid / "assets" / "images"
                done = len([f for f in img.glob("s*.png") if f.stem not in copies]) if total else 0
                return f"assets (ảnh {done}/{total})"
        return stage or "—"

    def lifecycle_message(self, kind: str, resumed: list[str] | None = None) -> str | None:
        """Text for LINE when the studio stops/starts; None when there is nothing in progress."""
        jobs = self.store.active()
        if not jobs:
            return None
        lines = [f"• #{j['job_id']} · {self._progress(j)} · "
                 f"{'chờ bạn chọn nhạc' if j.get('reason') == 'music_choice' else self.STATE_VI.get(j['state'], j['state'])}" for j in jobs]
        if kind == "stop":
            return ("🔌 Studio tạm tắt. Job đang dở:\n" + "\n".join(lines) +
                    "\nBật lại ./scripts/dev.sh sẽ tự chạy tiếp, không mất phần đã xong.")
        head = "🟢 Studio đã bật lại."
        if resumed:
            head += f" Đang chạy tiếp: {', '.join('#' + j for j in resumed)}."
        return head + "\n" + "\n".join(lines)

    def notify_lifecycle(self, kind: str, owner: str, resumed: list[str] | None = None) -> bool:
        if not owner or not self.lcfg.get("notify_lifecycle", True):
            return False
        msg = self.lifecycle_message(kind, resumed)
        if not msg:
            return False
        ok = self.line.push(owner, [line_api.text(msg)])
        self.store.log(None, "push", f"lifecycle:{kind}")
        say(None, f"→ LINE{'' if ok else ' (LỖI GỬI)'}: {msg.splitlines()[0]}")
        return ok

    # ---------- "what next" chips (LINE quick replies) ----------
    def next_actions(self, jid: str | None) -> list[tuple[str, str]]:
        """Context-aware suggestions for the next command (+ how to undo / cancel) for one job."""
        job = self.store.get(jid) if jid else None
        if not job:
            return [("📋 Danh sách job", "status"), ("📊 Quota", "quota"), ("❓ Hướng dẫn", "help")]
        st, reason = job["state"], job.get("reason")
        cancel = ("🛑 Hủy job", f"cancel #{jid}")
        status = ("📊 Tiến độ", f"status #{jid}")
        assets = checkpoint.read(jid, "assets") or {}
        reopened = bool(self._reopened(jid))
        keep = ("↩️ Giữ nhạc cũ", f"giữ nhạc cũ #{jid}")
        if st == "waiting_user" and reason == "music_choice":
            f = self._mdir(jid) / "options.json"
            opts = load_json(f)["options"] if f.is_file() else []
            items = [("🤖 AI tạo nhạc", f"nhạc #{jid} ai")] + [(f"🎵 Bài {o['n']}", f"nhạc #{jid} {o['n']}") for o in opts]
            items.append(("🔄 Danh sách nhạc", f"nhạc #{jid}"))
            return items + ([keep] if reopened else [cancel])
        if st == "waiting_user" and assets.get("status") == "awaiting_human":
            items = [("✅ Duyệt → render", f"duyệt #{jid}"), ("🎵 Đổi nhạc", f"nhạc #{jid}")]
            return items + ([keep] if reopened else [cancel])
        if st == "waiting_user":
            prop_f = data_dir() / jid / "proposal.json"
            cp = checkpoint.read(jid, "proposal") or {}
            if cp.get("status") == "awaiting_human" and prop_f.is_file():
                opts = load_json(prop_f).get("concept_options", [])[:3]
                return [(f"Chọn {o['id']}", f"action=pick&job={jid}&angle={o['id']}") for o in opts] + [cancel]
            return [("✅ Duyệt", f"duyệt #{jid}"), status, cancel]
        if st == "waiting_agent":
            return [status, cancel]
        if st in ("paused", "failed"):
            return [("▶️ Chạy tiếp", f"resume #{jid}"), status, cancel]
        if st in ("queued", "running"):
            items = [status]
            if assets.get("status") != "completed" and job.get("stage") not in ("assets", "edit", "compose"):
                items.append(("🎵 Chọn nhạc trước", f"nhạc #{jid}"))
            return items + [cancel]
        if st == "done":
            return [("🎵 Đổi nhạc", f"nhạc #{jid}"), status, ("📋 Danh sách job", "status"), ("❓ Hướng dẫn", "help")]
        return [("📋 Danh sách job", "status"), ("❓ Hướng dẫn", "help")]

    def reply_messages(self, cmd: Command, text: str) -> list[dict]:
        """Reply to a LINE command, with next-step chips for the job it was about (or the latest active one)."""
        jid = cmd.job
        if cmd.name == "cancel" and jid and text.startswith("⚠️ Hủy CẢ job"):
            return [line_api.quick(line_api.text(text), [("🛑 Có, hủy job", f"cancel #{jid} ok"), ("Không", f"status #{jid}")])]
        if cmd.name == "help":
            return [line_api.quick(line_api.text(text), self.next_actions(None))]
        if not jid or not self.store.get(jid):
            act = self.store.active()
            jid = act[-1]["job_id"] if act and cmd.name not in ("help", "quota", "unknown") else None
            if cmd.name == "video":
                m = re.search(r"#(\d{4})", text)
                jid = m.group(1) if m else jid
        items = self.next_actions(jid)
        typed = [v for _, v in items if not v.startswith("action=")]
        if typed:                                   # LINE on PC has no quick-reply chips → also as text
            text += "\n\n👉 Gõ tiếp: " + " · ".join(typed)
        return [line_api.quick(line_api.text(text), items)]

    # ---------- commands from LINE ----------
    def handle(self, cmd: Command, user_id: str) -> str:
        """Apply a command; return the reply text (sent with the free reply token).

        Commands come from several threads (LINE webhook via asyncio.to_thread, web UI threadpool):
        one at a time, so two "video" messages cannot get the same job id.
        """
        with self._cmd_lock:
            reply = self._handle(cmd, user_id)
        if self.on_change and cmd.job:                     # temporal mode: the job's workflow looks again now
            try:                                           # (the tick would within seconds anyway) — never fails a reply
                self.on_change(cmd.job, cmd)               # signal `command` with its Command v1 (ADR-0020 / 0023)
            except Exception:                              # noqa: BLE001
                import traceback
                traceback.print_exc()
        return reply

    def _handle(self, cmd: Command, user_id: str) -> str:
        if cmd.name == "series":
            from services.orchestrator import series_run
            return series_run.handle_line(self, cmd.args, user_id)
        if cmd.name == "help":
            return (cmd.args.get("error", "") + "\n\n" + HELP).strip()
        if cmd.name == "video":
            return self._new(cmd, user_id)
        if cmd.name == "quota":
            return self._quota_text()
        if cmd.name == "status" and not cmd.job:
            jobs = self.store.active()
            if not jobs:
                return "Không có job nào đang chạy. Gõ: video <chủ đề>"
            return "\n".join(f"#{j['job_id']} · {j['state']} · {j.get('stage') or ''}" for j in jobs)
        job = self.store.get(cmd.job) if cmd.job else None
        if not job and cmd.job and (data_dir() / cmd.job / "brief.json").is_file() and cmd.name in ("resume", "status"):
            self.store.add(cmd.job, user_id)                  # job made with new_job.sh / in chat → adopt it
            self.store.update(cmd.job, state="paused", reason="adopted")
            job = self.store.get(cmd.job)
        if not job:
            return f"Không thấy job #{cmd.job}. Gõ \"status\" để xem danh sách."
        jid = job["job_id"]
        if cmd.name == "status":
            s = jobcli.summary(jid)
            return f"#{jid} · {s['topic']}\nTiến độ {s['done']}/{s['total']} · {s['now']} · trạng thái runner: {job['state']}"
        if cmd.name == "cancel":
            if job["state"] in ("done", "cancelled"):
                return f"Job #{jid} đã {'xong' if job['state'] == 'done' else 'hủy'} — không cần hủy."
            if not cmd.args.get("confirm"):
                return (f"⚠️ Hủy CẢ job #{jid}? Các bước đã làm sẽ dừng hẳn, không chạy tiếp được.\n"
                        f"Chắc chắn: bấm \"Có, hủy job\" (hoặc gõ \"cancel #{jid} ok\"). Không: bấm \"Không\".")
            running = job["state"] == "running"
            self.store.update(jid, state="cancelled")
            if not running:
                return f"🛑 Đã hủy job #{jid}"
            if self.stop(jid):
                return f"🛑 Đã hủy job #{jid} — đã dừng bước {job.get('stage') or ''} đang chạy."
            return (f"🛑 Đã hủy job #{jid}. Bước {job.get('stage') or ''} đang chạy dở sẽ tự dừng khi xong lượt hiện tại;"
                    " bot không chạy tiếp và không gửi gì thêm cho job này.")
        if job["state"] == "running" and cmd.name in ("resume", "pick", "approve", "feedback"):
            # the runner thread owns a running job: changing its state/feedback now would be overwritten or lost
            return (f"⏳ Job #{jid} đang chạy bước {job.get('stage') or ''}. "
                    "Đợi bot gửi tin xin duyệt rồi trả lời (hoặc gõ \"cancel #" + jid + "\" để hủy).")
        if cmd.name in ("resume", "reopen", "pick", "approve", "feedback", "music") and jid in self.task_jobs():
            # a web UI task (render, assets…) writes this job folder right now: approving / redoing would race it
            return (f"⏳ Job #{jid} đang có tác vụ chạy trên web UI. Đợi tác vụ xong (hoặc huỷ nó trên UI) rồi gõ lại.")
        if cmd.name == "pause":
            if job["state"] in ("done", "cancelled"):
                return f"Job #{jid} đã {'xong' if job['state'] == 'done' else 'hủy'} — không cần tạm dừng."
            if job["state"] == "paused" and job.get("reason") == "user":
                return f"Job #{jid} đang tạm dừng rồi — bấm Chạy tiếp (resume #{jid}) để làm tiếp."
            running = job["state"] == "running"
            self.store.update(jid, state="paused", reason="user", resume_at=None)
            if running:
                self._user_paused.add(jid)                     # the step may still write a state: run() puts the pause back
            step = job.get("stage") or ""
            if running and self.stop(jid):
                how = f" — đã dừng bước {step} đang chạy"
            elif running:
                how = f" — bước {step} đang gọi model: bỏ lượt đó trong ~1 giây, runner làm job khác"
            else:
                how = ""
            return (f"⏸ Đã tạm dừng job #{jid}{how}. Bấm Chạy tiếp (resume #{jid}) để làm tiếp"
                    + (" — bước đang dở sẽ làm lại." if running else "."))
        if cmd.name == "reopen":                               # app only (ADR-0067): LINE has no such command, agents may not
            if job["state"] != "cancelled":
                return f"Job #{jid} không ở trạng thái đã huỷ — không cần mở lại."
            if job.get("reason") == "series_setup_failed":     # half-made episode: it must never run outside its series
                return f"✘ Job #{jid} là tập series tạo dở nên không mở lại được — chạy tiếp series để tạo tập mới."
            if jid in self._stepping:                          # the cancelled step has not ended: two runs of one job
                return f"⏳ Bước {job.get('stage') or ''} của job #{jid} chưa dừng hẳn sau khi huỷ — đợi vài giây rồi bấm lại."
            self._user_paused.discard(jid)
            self.store.reopen(jid)
            return f"♻️ Đã mở lại job #{jid} — runner làm tiếp từ bước chưa xong, bằng engine đã chọn cho job."
        if cmd.name == "resume":
            if job["state"] in ("done", "cancelled"):
                return f"Job #{jid} đã {job['state']}."
            refused = self._resume_refused(job)
            if refused:
                return refused
            self._user_paused.discard(jid)
            self.store.update(jid, state="queued", resume_at=None, reason="manual_resume")   # user asked: skip the daily limit
            return f"▶️ Job #{jid} sẽ chạy tiếp ngay."
        if cmd.name == "pick":
            return self._pick(jid, cmd.args.get("angle", ""))
        if cmd.name == "music":
            return self._choose_music(job, cmd.args)
        if cmd.name == "music_switch":
            return self._switch_music(job, cmd.args)
        if cmd.name == "fix":
            return self._fix(job, cmd.args)
        if cmd.name == "approve":
            row = next((r for r in jobcli.rows(jid) if r["status"] == "awaiting_human"), None)
            if not row:
                return f"Job #{jid} không có bước nào đang chờ duyệt."
            if row["stage"] == "proposal":                  # typed "duyệt" = accept the recommended angle (updates proposal.json too)
                rec = load_json(data_dir() / jid / "proposal.json").get("selected_concept", "")
                return self._pick(jid, rec)
            self._complete(jid, row["stage"], feedback="duyệt qua LINE")
            self.store.update(jid, state="queued")
            return f"👍 Đã duyệt {row['stage']} — job #{jid} chạy tiếp."
        if cmd.name == "feedback":
            row = next((r for r in jobcli.rows(jid) if r["status"] == "awaiting_human"), None)
            text = cmd.args.get("text", "")
            if row and row["stage"] == "assets" and re.fullmatch(r"s\d{2}(,\s*s\d{2})*", text.replace(" ", "")):
                self.store.update(jid, state="queued", feedback=text.replace(" ", ""), reason="redo")
                return f"🔁 Sẽ làm lại ảnh {text} cho job #{jid}."
            target = row or next((r for r in jobcli.rows(jid) if r["status"] != "completed"), None)
            if not target or target["stage"] not in CREATIVE:
                # assets/edit/compose are scripts: a free-text note would be ignored there and leak into a later prompt
                where = target["stage"] if target else "nào"
                return (f"Bước {where} của job #{jid} do máy chạy, không có agent đọc góp ý chữ.\n"
                        f"• Làm lại ảnh: \"sửa #{jid} s03,s07\" (số cảnh)\n"
                        f"• Đổi nhạc: \"nhạc #{jid}\"\n"
                        f"• Duyệt: \"duyệt #{jid}\"")
            self.store.update(jid, state="queued", feedback=text)
            return f"✍️ Đã nhận góp ý — agent sẽ sửa {target['stage']} của job #{jid}."
        return "Không hiểu lệnh. Gõ \"help\"."

    # ---------- daily limit (STUDIO_MAX_VIDEOS_PER_DAY in .env; empty = no limit) ----------
    # A video counts on the day the runner STARTS it (event "started", once per job) — not when it was
    # created: jobs adopted from the CLI or held over from yesterday (daily_limit) count too, re-runs don't.
    def _limit(self) -> int | None:
        return daily_limit()

    def _day_start(self) -> float:
        tz = ZoneInfo(self.cfg["limits"].get("timezone", "Asia/Ho_Chi_Minh"))
        return dt.datetime.now(tz).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()

    def started_today(self) -> int:
        return self.store.count_today("started", self._day_start())

    def quota_used(self) -> int:
        """Videos started today + queued jobs that will start (they hold a slot)."""
        waiting = sum(1 for j in self.store.in_state("queued") if not self.store.has_event(j["job_id"], "started"))
        return self.started_today() + waiting

    def _series_tick(self) -> None:
        """Series (docs/SERIES-PLAN.md S2): next episode when one is done, pause on a failed one (services/orchestrator/series_run.py)."""
        from services.orchestrator import series_run
        try:
            series_run.tick(self)
        except Exception as exc:                          # noqa: BLE001 — a broken series file must never stop the runner
            say("-", f"⚠ series: {type(exc).__name__}: {exc}")

    def _release_daily_holds(self) -> None:
        """Jobs paused by the daily limit run again as soon as there is room — the limit was raised / removed in .env."""
        lim = self._limit()
        for job in self.store.in_state("paused"):
            if job.get("reason") != "daily_limit":
                continue
            if lim is not None and self.started_today() >= lim:
                return
            self.store.update(job["job_id"], state="queued", reason=None, resume_at=None)

    def _hold_for_tomorrow(self, job: dict) -> None:
        at = resume_time("", self.cfg)
        self.store.update(job["job_id"], state="paused", reason="daily_limit", resume_at=at)
        when = dt.datetime.fromtimestamp(at, ZoneInfo(self.cfg["limits"].get("timezone", "Asia/Ho_Chi_Minh"))).strftime("%H:%M %d/%m")
        self._push(job, line_api.text(f"⏳ Job #{job['job_id']}: hôm nay đã chạy đủ {self._limit()} video → tự chạy lúc {when}.\n"
                                      f"Muốn chạy ngay: \"resume #{job['job_id']}\"."))

    def _new(self, cmd: Command, user_id: str) -> str:
        lim = self._limit()
        used = self.quota_used()
        audience = (cmd.args.get("audience") or channels.audience_of(channels.default_for_new_job())   # typed › channel
                    or self.cfg.get("jobs", {}).get("default_audience", "Gen Z Việt Nam 18–25"))            # › config
        duration = cmd.args.get("duration") or int(self.cfg.get("video", {}).get("default_duration_s", 60))
        jid = jobcli.next_job_id()
        jobcli.cmd_new(type("A", (), {"id": jid, "topic": cmd.args["topic"], "audience": audience,
                                      "duration": duration, "goal": None, "mode": cmd.args.get("mode"),
                                      "language": cmd.args.get("language")})())
        self.store.add(jid, user_id)
        if lim is not None and used >= lim:
            at = resume_time("", self.cfg)
            self.store.update(jid, state="paused", reason="daily_limit", resume_at=at)
            return f"📥 Đã nhận job #{jid} — \"{cmd.args['topic']}\"\nHôm nay đã đủ {lim} video → xếp hàng, tự chạy sáng mai."
        return (f"📥 Đã nhận job #{jid} — \"{cmd.args['topic']}\" ({duration}s, {audience})\n"
                f"Đang làm: research → proposal. Sẽ gửi 3 góc để bạn chọn.\n"
                + (f"Quota hôm nay: {used + 1}/{lim} video" if lim is not None else f"Hôm nay: {used + 1} video (không giới hạn)"))

    # ---------- chế độ tự duyệt (services/orchestrator/auto_approve.py) ----------
    def _auto_pick(self, job: dict) -> bool:
        """Góc video: the model's recommended angle (selected_concept; the first one if it named none / a wrong one)."""
        jid = job["job_id"]
        prop = artifacts.store().read_json(jid, "proposal.json")
        ids = [o["id"] for o in prop["concept_options"]]
        angle = prop.get("selected_concept") if prop.get("selected_concept") in ids else ids[0]
        if series.episode_of(jid) and "a1" in ids:         # series episode: a1 = the plan's angle
            angle = "a1"
        prop["selected_concept"] = angle
        prop["approval"] = {"status": "approved", "by": "tự duyệt (góc đề xuất)", "at": dt.date.today().isoformat(),
                            "notes": f"Chế độ tự duyệt: chọn góc {angle} theo đề xuất"}
        artifacts.store().write_json(jid, "proposal.json", prop, schema="proposal")
        self._complete(jid, "proposal", auto_note=f"tự duyệt: chọn góc {angle} (đề xuất)")
        title = next(o["title"] for o in prop["concept_options"] if o["id"] == angle)
        say(jid, f"🤖 tự duyệt: góc {angle} — {title}")
        self._push(job, line_api.text(f"🤖 Job #{jid} (tự duyệt): chọn góc {angle} — {title}. Chạy tiếp tới khi ra video."))
        return True

    def _auto_music(self, job: dict, source: str | None = None, by: str = "tự duyệt") -> dict:
        """Nhạc nền without asking: source (default config music.default_source) — file → the library track ranked
        first, cut where the suggester says; ai (or an empty library) → ACE-Step."""
        jid = job["job_id"]
        self._mdir(jid).mkdir(parents=True, exist_ok=True)
        choice = {"source": "ai", "by": by}
        if (source or self.cfg.get("music", {}).get("default_source", "ai")) == "file":
            opts = self._music_options(jid, previews=False)
            if opts:                                          # long enough for the video first (job 0017: newest = 58 s < 67 s)
                need = ports.catalog().music_needed_length(jid)
                o = next((x for x in opts if x["total_s"] + 0.5 >= need), None) or max(opts, key=lambda x: x["total_s"])
                choice = {"source": "file", "src": o["src"], "name": o["name"], "from_s": o["from_s"], "length_s": o["length_s"],
                          "by": by, "applied": False}
            else:
                say(jid, "⚠ thư viện nhạc trống → AI tạo nhạc")
        save_json(self._mdir(jid) / "choice.json", choice)
        say(jid, f"🤖 tự duyệt: nhạc {choice.get('name') or 'AI tạo'}")
        return choice

    def _auto_open(self, job: dict, stage: str) -> bool:
        """A gate that was waiting for a person when tự duyệt was turned on: open it like the runner would have."""
        jid = job["job_id"]
        if stage == "proposal":
            return self._auto_pick(job)
        if stage == "assets":
            m = load_json(data_dir() / jid / "asset_manifest.json")
            if not m.get("complete"):
                self._fail(job, stage, "tool_error", f"Thiếu asset: {', '.join(m.get('missing') or [])}")
                return False
        if stage == "compose" and not load_json(data_dir() / jid / "render_report.json").get("passed"):
            return self._compose(job)                          # QA failed earlier ("Chạy tiếp"): render again, never auto-pass
        self._complete(jid, stage, auto_note="tự duyệt (bật khi bước đang chờ duyệt)")
        return True

    def set_auto(self, jid: str, on: bool, by: str = "UI") -> str:
        """Turn tự duyệt on / off. On while the job waits for a person (angle, music, contact sheet, video) → it goes on."""
        with self._cmd_lock:
            auto_approve.set_mode(jid, on, by)
            job = self.store.get(jid)
            if on and job and job["state"] == "waiting_user":
                self.store.update(jid, state="queued", reason=None if job.get("reason") == "music_choice" else job.get("reason"))
                return f"🤖 Job #{jid}: bật tự duyệt — đang chờ duyệt nên chạy tiếp ngay."
            return f"🤖 Job #{jid}: {'bật' if on else 'tắt'} tự duyệt."

    def _pick(self, jid: str, angle: str) -> str:
        prop = artifacts.store().read_json(jid, "proposal.json", default=None)
        if prop is None:
            return f"Job #{jid} chưa có proposal."
        ids = [o["id"] for o in prop["concept_options"]]
        if angle not in ids:
            return f"Góc {angle!r} không có. Chọn một trong: {', '.join(ids)}"
        prop["selected_concept"] = angle
        prop["approval"] = {"status": "approved", "by": "chủ studio (LINE)", "at": dt.date.today().isoformat(),
                            "notes": f"Chọn góc {angle} qua LINE"}
        artifacts.store().write_json(jid, "proposal.json", prop, schema="proposal")
        self._complete(jid, "proposal", feedback=f"chọn góc {angle} qua LINE")
        self.store.update(jid, state="queued")
        title = next(o["title"] for o in prop["concept_options"] if o["id"] == angle)
        return f"👍 Chọn góc {angle}: {title}\nJob #{jid} chạy tiếp: script → cảnh → tạo ảnh (máy tự chạy, xong gửi ảnh để duyệt)."

    def _quota_text(self) -> str:
        started, used = self.started_today(), self.quota_used()
        waiting = f" + {used - started} chờ chạy" if used > started else ""
        lim = self._limit()
        return (f"📊 Hôm nay: {started}{waiting}{f' / {lim}' if lim is not None else ''} video{'' if lim is not None else ' (không giới hạn)'} · "
                f"{self.store.count_today('push', self._day_start())} tin push đã gửi")
