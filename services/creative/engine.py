"""Which engine / model does each creative stage, and which one really did it (docs/ENGINE-PLAN.md).

Choosing (resolve): the first layer that sets a value wins, separately for engine, local-ai model and Claude model:
  1. this run            (UI "Chạy bước bằng …", stage.sh run --model)
  2. job, this stage     projects/<job>/engine_plan.json → stages.<stage>
  3. job                 projects/<job>/engine_plan.json (Tạo video / job panel)
  4. config, this stage  config/studio.yaml → creative.stages.<stage>
  5. config              creative.engine / creative.model / creative.claude_model
  6. what run.sh found   STUDIO_CREATIVE_MODE (claude logged in → claude, else local, else chat); line.local_model
Engines: claude (`claude -p [--model sonnet|opus|haiku]`) · local (local-ai-agent: Ollama "qwen3:8b" or an API provider
"api:<account_id>:<model_id>", via POST :8888/api/complete) · chat (the agent in the chat window).

Recording:

projects/<job>/engines.json = {stage: {"engine": "claude" | "local" | "chat", "model": str | None, "at": ISO time}}
  claude  runner → `claude -p` (Claude CLI logged in)
  local   runner in local mode, or `stage.sh run` / the UI button "Chạy bằng model local" → ~/local-ai-agent/chat.sh (Ollama)
  chat    runner in chat mode: handed to the agent in the chat window ("làm tiếp job <id>")
Non-creative stages (assets, edit, compose) never use a chat model: TTS / image / music models and ffmpeg run locally.
Stages made before this file existed have no entry (the UI says "không ghi nhận").
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re

from libs.platform import capabilities
from libs.platform.env import save_json
from libs.platform.platform import data_dir

ENGINES = ("claude", "local", "chat")
from libs.contracts.engines import CREATIVE  # noqa: F401 (moved, ADR-0018)
CLAUDE_MODELS = ("sonnet", "opus", "haiku")
from libs.contracts.engines import FALLBACK_FIELD, KEYS, MODEL_RE  # noqa: E402,F401  (ADR-0018)
FILE = "engines.json"
PLAN_FILE = "engine_plan.json"
FALLBACK_MAX = 3
# provider hiccups worth waiting for and trying again: overloaded, 5xx, rate limit. NOT a timeout: it already cost the
# whole timeout (30 min on a local model) — waiting + calling again would triple that
TRANSIENT = re.compile(r"\b(429|500|502|503|504)\b|rate.?limit|overload|quá tải|tạm thời", re.I)
# … and those worth another model right away (model dự phòng): the same + timeout + day quota / credit used up on this account
# + an empty answer (a free model answering nothing — job 0064 2026-12-10 stopped there, dự phòng 2 never called)
SWITCH = re.compile(TRANSIENT.pattern + r"|time.?out|quota_day|\bcredit\b|hết quota|hết credit"
                    r"|trả lời rỗng|empty (?:response|answer|reply|completion)", re.I)


def is_transient(text: str | None) -> bool:
    return bool(TRANSIENT.search(text or ""))


def should_switch(text: str | None) -> bool:
    """An error another model may not have (model dự phòng): transient, or this account's quota / credit is used up."""
    return bool(SWITCH.search(text or ""))


def check_fallbacks(value, where: str = "") -> list[str]:
    """Model dự phòng: ≤ 3 local-ai model ids (Ollama tag | api:<account>:<model>), no duplicates."""
    if value in (None, "", []):
        return []
    if not isinstance(value, list):
        raise ValueError(f"{where}{FALLBACK_FIELD} phải là danh sách model")
    out = []
    for v in value:
        v = str(v or "").strip()
        if not v:
            continue
        if not MODEL_RE.match(v):
            raise ValueError(f"{where}model dự phòng không hợp lệ: {v!r}")
        if v not in out:
            out.append(v)
    if len(out) > FALLBACK_MAX:
        raise ValueError(f"{where}tối đa {FALLBACK_MAX} model dự phòng")
    return out

# the call being made right now (set by the runner / stage.sh around a stage) — read by run_claude / local_agent.
# Lives in libs since ADR-0027 (the runner sets it in its own process; libs/common/rpc.py carries it to creative).
from libs.contracts.engines import _CALL, current, using  # noqa: E402,F401


def check_layer(layer: dict | None, where: str = "") -> dict:
    """Clean one {engine, model, claude_model} layer; ValueError with a readable message when a value is wrong."""
    out = {}
    for k in KEYS:
        v = str((layer or {}).get(k) or "").strip()
        if not v:
            continue
        if k == "engine" and v not in ENGINES:
            raise ValueError(f"{where}engine phải là {' | '.join(ENGINES)}")
        if k == "claude_model" and v not in CLAUDE_MODELS:
            raise ValueError(f"{where}claude_model phải là {' | '.join(CLAUDE_MODELS)} (trống = mặc định của Claude CLI)")
        if k == "model" and not MODEL_RE.match(v):
            raise ValueError(f"{where}model không hợp lệ: {v!r}")
        out[k] = v
    return out


def check_plan(plan: dict | None) -> dict:
    """{engine, model, claude_model, stages: {<stage>: {…}}} → cleaned (empty values dropped)."""
    plan = plan or {}
    out = check_layer(plan)
    fb = check_fallbacks(plan.get(FALLBACK_FIELD))
    if fb:
        out[FALLBACK_FIELD] = fb
    stages = {}
    for st, layer in (plan.get("stages") or {}).items():
        if st not in CREATIVE:
            raise ValueError(f"Bước {st!r} không phải bước sáng tạo ({', '.join(CREATIVE)})")
        clean = check_layer(layer, f"{st}: ")
        if clean:
            stages[st] = clean
    if stages:
        out["stages"] = stages
    return out


def job_plan(job_id: str) -> dict:
    f = data_dir() / job_id / PLAN_FILE
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    except ValueError:
        return {}


def save_job_plan(job_id: str, plan: dict | None) -> dict:
    clean = check_plan(plan)
    f = data_dir() / job_id / PLAN_FILE
    if clean:
        save_json(f, clean)
    else:
        f.unlink(missing_ok=True)
    return clean


def detected_engine(cfg: dict) -> str:
    """What run.sh / dev.sh found (claude logged in → claude, Ollama → local, else chat), or line.creative_mode."""
    env = os.environ.get("STUDIO_CREATIVE_MODE", "").strip()
    if env in ENGINES and capabilities.engine_enabled(env):
        return env
    mode = str((cfg.get("line") or {}).get("creative_mode") or "claude")
    if mode in ENGINES and capabilities.engine_enabled(mode):
        return mode
    return "chat" if capabilities.engine_enabled("chat") else (mode if mode in ENGINES else "claude")


def default_engine(cfg: dict) -> str:
    eng = (cfg.get("creative") or {}).get("engine") or ""
    if eng and capabilities.engine_enabled(eng):
        return eng
    return detected_engine(cfg)


def resolve(job_id: str | None, stage: str, cfg: dict, override: dict | None = None, base_engine: str | None = None) -> dict:
    """{engine, model, source} for one stage. model = Claude model for claude, local-ai model for local, "" for chat.

    Layer 2 (ADR-0011): an engine whose capability is disabled in the active profile is skipped; if an explicit layer
    asked for a disabled engine (e.g. a local job moved to hosted) and no enabled explicit engine overrides it, or no
    engine is available at all, returns `unavailable=True` (`engine=None`, `reason=...`) → saga `engine_unavailable`.
    """
    c = cfg.get("creative") or {}
    plan = job_plan(job_id) if job_id else {}
    explicit = [("lần chạy", override or {}), ("job · bước", (plan.get("stages") or {}).get(stage) or {}), ("job", plan),
                ("config · bước", (c.get("stages") or {}).get(stage) or {}), ("config", c)]
    machine = ("máy", {"engine": base_engine or detected_engine(cfg), "model": (cfg.get("line") or {}).get("local_model") or ""})
    layers = [*explicit, machine]

    pick: dict[str, tuple[str, str]] = {}
    disabled_explicit: tuple[str, str] | None = None
    for name, layer in explicit:
        v = str(layer.get("engine") or "").strip()
        if not v:
            continue
        if capabilities.engine_enabled(v):
            pick["engine"] = (v, name)
            break
        if disabled_explicit is None:
            disabled_explicit = (v, name)

    if "engine" not in pick:
        if disabled_explicit is not None:
            eng_name, src = disabled_explicit
            return {"engine": None, "model": "", "source": src, "model_source": None, "fallbacks": [],
                    "unavailable": True, "disabled_engine": eng_name,
                    "reason": capabilities.engine_disabled_reason(eng_name)}
        m_eng = str(machine[1].get("engine") or "").strip()
        if m_eng and capabilities.engine_enabled(m_eng):
            pick["engine"] = (m_eng, "máy")
        elif base_engine:
            return {"engine": None, "model": "", "source": "máy", "model_source": None, "fallbacks": [],
                    "unavailable": True, "disabled_engine": base_engine,
                    "reason": capabilities.engine_disabled_reason(base_engine)}
        elif capabilities.engine_enabled("chat"):
            pick["engine"] = ("chat", "máy")
        else:
            return {"engine": None, "model": "", "source": "máy", "model_source": None, "fallbacks": [],
                    "unavailable": True, "disabled_engine": m_eng or "claude",
                    "reason": "Không có engine sáng tạo nào khả dụng ở profile hiện tại."}

    for k in ("model", "claude_model"):
        for name, layer in layers:
            v = str(layer.get(k) or "").strip()
            if v:
                pick[k] = (v, name)
                break
    engine, source = pick["engine"]
    model = (pick.get("claude_model") if engine == "claude" else pick.get("model") if engine == "local" else None) or ("", "")
    # model dự phòng (local only): the first layer that lists some — run > job > config (not per stage)
    fallbacks = next((list(layer[FALLBACK_FIELD]) for _, layer in (layers[0], layers[2], layers[4])
                      if isinstance(layer.get(FALLBACK_FIELD), list) and layer.get(FALLBACK_FIELD)), []) if engine == "local" else []
    out = {"engine": engine, "model": model[0], "source": source, "model_source": model[1] or None,
           "fallbacks": [m for m in fallbacks if m != model[0]]}
    return out


# using / current: the call context of a stage, moved to libs/contracts/engines.py (ADR-0027) — re-exported above


def read(job_id: str) -> dict:
    f = data_dir() / job_id / FILE
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    except ValueError:
        return {}


RECORDED = (*ENGINES, "human")              # engines.json also records "Bạn" (edited by hand on the UI)


def record(job_id: str, stage: str, engine: str, model: str | None = None) -> None:
    if engine not in RECORDED:
        raise ValueError(f"engine phải là {', '.join(ENGINES)}")
    if not (data_dir() / job_id).is_dir():
        return
    data = read(job_id)
    data[stage] = {"engine": engine, "model": model or None, "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    save_json(data_dir() / job_id / FILE, data)
