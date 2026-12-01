"""Tools of the studio's MCP server (ADR-0051): one table, and a thin client of the running gateway's /api.

No MCP SDK here (services/bff/mcp/__main__.py registers these methods), so the tests run without the `agent` group.
Every call goes to /api with `X-Studio-Client: mcp`: the bff guard, capabilities, the façade handle() and the
"a UI task works on this job" refusals all apply, and services/bff/agent_policy.py lets an agent reach only the
routes of TOOLS. Nothing here reads projects/ or imports the runner.

Groups: "read" is always on; "write" only with DUTI_MCP_WRITE=1 in the MCP client's env. No tool approves, picks,
edits a step, publishes, turns on auto-approve / auto-publish, or starts long work (AGENTS.md rules 3 and 7):
job_next answers with the command the person runs instead.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import httpx
import yaml

from libs.contracts.pipeline import CREATIVE, PIPELINES
from libs.platform import PROJECT_ROOT
from services.bff import agent_policy

DEFAULT_API = "http://127.0.0.1:8080"
LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
JOB_RE = re.compile(r"^\d{4}$")
MAX_ARTIFACT = 256 * 1024
# text artifacts of projects/<job>/ an agent may read (no pictures / audio / video, nothing outside the job folder)
ARTIFACTS = (
    "brief.json", "research_brief.json", "proposal.json", "script.json", "scene_plan.json", "animation_plan.json",
    "asset_manifest.json", "render_report.json", "character.json", "captions.md", "outline.md", "illustrations.json",
    "qa/script_review.json", "qa/captions_review.json",
)
EVENTS = 15                       # newest events of a job in job_get


class StudioError(RuntimeError):
    """A tool call that could not be done: the message says why, in Vietnamese, for the agent to relay."""


@dataclass(frozen=True)
class Tool:
    name: str
    group: str                                  # "read" | "write"
    calls: tuple[tuple[str, str], ...]          # (method, route under /api): each must be on agent_policy.ROUTES
    description: str


TOOLS: tuple[Tool, ...] = (
    Tool("studio_status", "read", (("GET", "/status"), ("GET", "/capabilities")),
         "Trạng thái studio: engine, hàng đợi, profile và capability đang bật."),
    Tool("jobs_list", "read", (("GET", "/jobs"),),
         "Danh sách job (phân trang như API). view: all | một tab của app; query: lọc theo chủ đề / số job."),
    Tool("job_get", "read", (("GET", "/jobs/{job_id}"),),
         "Một job: các stage (trạng thái, ai làm, cổng duyệt, skill), runner, tác vụ đang chạy, lỗi, file, sự kiện gần nhất "
         "và artifact nào đã có (đọc bằng job_artifact)."),
    Tool("job_artifact", "read", (("GET", "/jobs/{job_id}/file/{path:path}"),),
         "Đọc một artifact chữ của job (JSON / Markdown, ≤ 256 KB). name: một trong " + ", ".join(ARTIFACTS) + "."),
    Tool("job_next", "read", (("GET", "/jobs/{job_id}"),),
         "Stage tiếp theo của job: skill director phải đọc TRƯỚC, đầu vào / đầu ra, tiêu chí review, và ai làm — "
         "agent, người dùng chạy lệnh (lệnh lâu), hay chờ người duyệt."),
    Tool("job_trace", "read", (("GET", "/jobs/{job_id}/trace"),),
         "Thời gian, số lần gọi model, token, chi phí theo từng stage (trace ADR-0031). days: chỉ N ngày gần nhất."),
    Tool("script_qa", "read", (("GET", "/jobs/{job_id}"),),
         "Kết quả chấm script (≥ 85, 0 lỗi chặn) và chấm caption đã lưu của job."),
    Tool("job_create", "write", (("POST", "/jobs"),),
         "Tạo job video mới (không bao giờ bật tự duyệt / tự đăng). mode: facts | story; language: vi | en (en chỉ cho story); "
         "duration_s: 15–180 (story tới 720)."),
    Tool("job_feedback", "write", (("POST", "/jobs/{job_id}/action"),),
         "Gửi góp ý cho job để làm lại bước đang chờ — không duyệt."),
    Tool("job_pause", "write", (("POST", "/jobs/{job_id}/action"),), "Tạm dừng job."),
    Tool("job_resume", "write", (("POST", "/jobs/{job_id}/action"),), "Cho job chạy tiếp (hoặc giao job làm trên máy cho runner)."),
    Tool("job_cancel", "write", (("POST", "/jobs/{job_id}/action"),), "Huỷ job (không xoá dữ liệu)."),
    Tool("stage_run", "write", (("POST", "/tasks"),),
         "Chạy một bước sáng tạo bằng model local (tác vụ stage_run, giữ GPU như khi bấm trên app). stage: một trong "
         + ", ".join(sorted(CREATIVE)) + " (trống = bước tiếp theo). Theo dõi bằng job_get (mục tasks). Không tự duyệt."),
)


def api_base(environ: dict | None = None) -> str:
    """DUTI_MCP_API (default http://127.0.0.1:8080): the gateway on this machine only — never another host."""
    env = os.environ if environ is None else environ
    raw = (env.get("DUTI_MCP_API") or DEFAULT_API).strip().rstrip("/")
    parts = urlsplit(raw)
    if parts.scheme not in ("http", "https") or (parts.hostname or "") not in LOCAL_HOSTS or parts.path not in ("", "/"):
        raise StudioError(f"DUTI_MCP_API phải là địa chỉ gateway trên máy này (http://127.0.0.1:8080), nhận được {raw!r}")
    return raw


def write_enabled(environ: dict | None = None) -> bool:
    env = os.environ if environ is None else environ
    return (env.get("DUTI_MCP_WRITE") or "").strip() == "1"


def tools_for(write: bool) -> tuple[Tool, ...]:
    return tuple(t for t in TOOLS if t.group == "read" or write)


def _job(job_id: str) -> str:
    job_id = str(job_id).strip().lstrip("#")
    if not JOB_RE.match(job_id):
        raise StudioError(f"Số job dạng 0017, nhận được {job_id!r}")
    return job_id


class Studio:
    """The gateway's /api as this agent: session cookie from GET /api/session (local only), header X-Studio-Client: mcp."""

    def __init__(self, base: str | None = None, client: httpx.Client | None = None):
        self.base = base or api_base()
        self.http = client or httpx.Client(base_url=self.base, timeout=30.0)
        self.http.headers[agent_policy.HEADER] = agent_policy.CLIENT
        self._open = False

    def _session(self) -> None:
        try:
            r = self.http.get("/api/session")
        except httpx.TransportError as exc:
            raise StudioError(f"Studio chưa bật ở {self.base} — chạy ./run.sh hoặc docker compose up rồi gọi lại") from exc
        if r.status_code != 200:
            raise StudioError(f"Không mở được phiên với studio ({r.status_code}): {_detail(r)}")
        self._open = True

    def request(self, method: str, path: str, **kw) -> httpx.Response:
        if not self._open:
            self._session()
        for attempt in (1, 2):
            try:
                r = self.http.request(method, path, **kw)
            except httpx.TransportError as exc:
                raise StudioError(f"Studio không trả lời ở {self.base} — chạy ./run.sh hoặc docker compose up") from exc
            if r.status_code == 401 and attempt == 1:       # the gateway restarted: new token, open the session once more
                self._session()
                continue
            if r.status_code >= 400:
                raise StudioError(f"{method} {path} → {r.status_code}: {_detail(r)}")
            return r
        raise AssertionError("unreachable")

    def json(self, method: str, path: str, **kw) -> Any:
        return self.request(method, path, **kw).json()


def _detail(r: httpx.Response) -> str:
    try:
        body = r.json()
    except ValueError:
        return r.text[:500]
    detail = body.get("detail") if isinstance(body, dict) else body
    return detail if isinstance(detail, str) else json.dumps(detail, ensure_ascii=False)[:500]


def _pipeline_specs(brief: dict) -> dict[str, dict]:
    name = (brief or {}).get("pipeline") or "shorts-viral"
    name = name if name in PIPELINES else "shorts-viral"
    data = yaml.safe_load((PROJECT_ROOT / "pipelines" / f"{name}.yaml").read_text(encoding="utf-8")) or {}
    from libs.contracts import kids
    # a cartoon for children: its kind's variant (ADR-0053 K4) · truyện ngắn lẻ: the stage's story variant (ADR-0043)
    variant = kids.variant_of(brief) if kids.is_cartoon(brief) else ("story" if (brief or {}).get("mode") == "story" else None)
    out = {}
    for st in data.get("stages") or []:
        spec = {k: v for k, v in st.items() if k not in kids.VARIANTS}
        if variant and isinstance(st.get(variant), dict):
            spec.update(st[variant])
        out[st["name"]] = spec
    return out


class Tools:
    """The tool functions (names = TOOLS); the MCP SDK builds each input schema from the signature."""

    def __init__(self, studio: Studio, write: bool = False):
        self.studio = studio
        self.write = write

    def _detail(self, job_id: str) -> dict:
        return self.studio.json("GET", f"/api/jobs/{_job(job_id)}")

    # ---------------------------------------------------------------- read
    def studio_status(self) -> dict[str, Any]:
        status = self.studio.json("GET", "/api/status")
        caps = self.studio.json("GET", "/api/capabilities")
        return {"status": status, "profile": caps.get("profile"),
                "capabilities": {k: v.get("enabled") for k, v in (caps.get("capabilities") or {}).items()},
                "warnings": caps.get("warnings") or [], "mcp_write_tools": self.write}

    def jobs_list(self, view: str = "", query: str = "", page: int = 1, size: int = 20) -> dict[str, Any]:
        params = {"page": max(1, int(page)), "size": max(1, min(int(size), 100))}
        if view:
            params["view"] = view
        if query:
            params["q"] = query
        return self.studio.json("GET", "/api/jobs", params=params)

    def job_get(self, job_id: str) -> dict[str, Any]:
        d = self._detail(job_id)
        keys = {"brief.json": "brief", "research_brief.json": "research", "proposal.json": "proposal", "script.json": "script",
                "scene_plan.json": "scene_plan", "asset_manifest.json": "assets", "render_report.json": "render",
                "character.json": "character", "captions.md": "captions", "outline.md": "outline",
                "qa/script_review.json": "qa_script", "qa/captions_review.json": "qa_captions"}
        return {"job": _job(job_id), "card": d.get("card"), "runner": d.get("store"), "stages": d.get("stages"),
                "queue": d.get("queue"), "tasks": d.get("tasks"), "agent": d.get("agent"), "failure": d.get("failure"),
                "release": d.get("release"), "asset_status": d.get("asset_status"), "files": d.get("files"),
                "events": (d.get("events") or [])[:EVENTS],
                "artifacts": [name for name, key in keys.items() if d.get(key)]}

    def job_artifact(self, job_id: str, name: str) -> dict[str, Any]:
        if name not in ARTIFACTS:
            raise StudioError(f"Không đọc được {name!r} — chỉ: {', '.join(ARTIFACTS)}")
        r = self.studio.request("GET", f"/api/jobs/{_job(job_id)}/file/{name}")
        if len(r.content) > MAX_ARTIFACT:
            raise StudioError(f"{name} dài {len(r.content) // 1024} KB, quá {MAX_ARTIFACT // 1024} KB — xem bằng app")
        text = r.content.decode("utf-8", "replace")
        if name.endswith(".json"):
            try:
                return {"job": job_id, "name": name, "content": json.loads(text)}
            except ValueError:
                pass
        return {"job": job_id, "name": name, "text": text}

    def job_next(self, job_id: str) -> dict[str, Any]:
        job_id = _job(job_id)
        d = self._detail(job_id)
        brief = d.get("brief") or {}
        specs = _pipeline_specs(brief)
        runner = d.get("store") or {}
        for row in d.get("stages") or []:
            if row.get("status") == "completed":
                continue
            st = row["stage"]
            spec = specs.get(st, {})
            command = str(spec.get("command") or "").format(job=job_id) or None
            if row.get("status") == "awaiting_human":
                who, now = "human", ("Chờ NGƯỜI duyệt bước này trên app / LINE. Agent không duyệt (ADR-0051, AGENTS.md quy tắc 7) "
                                     "— có thể góp ý bằng job_feedback nếu được bật.")
            elif row.get("by") == "user":
                who, now = "user", (f"Lệnh chạy lâu — NGƯỜI DÙNG chạy (AGENTS.md quy tắc 3): {command}" if command
                                    else "Bước này người dùng chạy (AGENTS.md quy tắc 3).")
            else:
                who, now = "agent", (f"Đọc skill {spec.get('skill') or row.get('skill')} TRƯỚC, rồi làm bước {st} "
                                     f"(stage_run nếu bật nhóm ghi, hoặc ./scripts/stage.sh run {job_id}).")
            return {"job": job_id, "done": False, "stage": st, "status": row.get("status") or "pending", "who": who,
                    "what_now": now, "skill": spec.get("skill") or row.get("skill"), "inputs": spec.get("inputs") or [],
                    "outputs": spec.get("outputs") or [], "gate": bool(spec.get("gate", row.get("gate"))),
                    "command": command, "review": spec.get("review") or [], "rules": spec.get("rules") or [],
                    "runner_state": runner.get("state"), "feedback": runner.get("feedback")}
        return {"job": job_id, "done": True, "stage": None, "files": d.get("files") or {},
                "what_now": "Job đã xong mọi stage. Phát hành / đăng là việc của người trên app."}

    def job_trace(self, job_id: str, days: int = 0) -> dict[str, Any]:
        params = {"days": int(days)} if days and int(days) > 0 else None
        return self.studio.json("GET", f"/api/jobs/{_job(job_id)}/trace", params=params)

    def script_qa(self, job_id: str) -> dict[str, Any]:
        job_id = _job(job_id)
        d = self._detail(job_id)
        out = {"job": job_id, "script": d.get("qa_script"), "captions": d.get("qa_captions"), "min_score": 85}
        if not d.get("qa_script"):
            out["hint"] = f"Chưa chấm script — chạy ./scripts/job.sh qa {job_id} (lệnh nhanh)"
        return out

    # ---------------------------------------------------------------- write (DUTI_MCP_WRITE=1)
    def job_create(self, topic: str, audience: str = "", duration_s: int = 0, mode: str = "facts", language: str = "vi",
                   outline: str = "", channel: str = "") -> dict[str, Any]:
        body: dict[str, Any] = {"topic": topic, "mode": mode}
        if audience:
            body["audience"] = audience
        if duration_s:
            body["duration"] = int(duration_s)
        if language and language != "vi":
            body["language"] = language
        if outline:
            body["outline"] = outline
        if channel:
            body["channel"] = channel
        return self.studio.json("POST", "/api/jobs", json=body)       # never auto_approve / publish_auto (agent_policy)

    def _action(self, job_id: str, action: str, **extra) -> dict[str, Any]:
        return self.studio.json("POST", f"/api/jobs/{_job(job_id)}/action", json={"action": action, **extra})

    def job_feedback(self, job_id: str, text: str) -> dict[str, Any]:
        if not text.strip():
            raise StudioError("Thiếu nội dung góp ý")
        return self._action(job_id, "feedback", text=text.strip())

    def job_pause(self, job_id: str) -> dict[str, Any]:
        return self._action(job_id, "pause")

    def job_resume(self, job_id: str) -> dict[str, Any]:
        return self._action(job_id, "resume")

    def job_cancel(self, job_id: str) -> dict[str, Any]:
        return self._action(job_id, "cancel")

    def stage_run(self, job_id: str, stage: str = "", feedback: str = "", model: str = "") -> dict[str, Any]:
        params: dict[str, Any] = {"job": _job(job_id)}
        if stage:
            params["stage"] = stage
        if feedback:
            params["feedback"] = feedback
        if model:
            params["model"] = model
        return self.studio.json("POST", "/api/tasks", json={"kind": "stage_run", "params": params})
