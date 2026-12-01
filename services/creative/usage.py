"""Model calls of a job: tokens, cost, seconds per call (danh sách video: "🔤 52k token · $0.12").

  record(job, stage, engine, model, …)  one line per call → projects/<job>/usage.jsonl
  summary(job)                          totals + per step; calls whose provider gave no token count are counted apart

Written by the two callers that talk to a model: services/creative/local_agent.complete (local-ai-agent /api/complete: Ollama or
API models, `usage` from the provider) and services/orchestrator/runner.run_claude (`claude -p --output-format json`: usage +
total_cost_usd). Model-lab tries (stage "lab:…") are not part of the video and are not recorded here.
"""

from __future__ import annotations

import datetime as dt
import json
import time

from libs.platform.platform import data_dir

FILE = "usage.jsonl"


def record(job: str | None, stage: str | None, engine: str, model: str | None, usage: dict | None = None,
           elapsed_s: float | None = None, ok: bool = True, cost_usd: float | None = None) -> None:
    if not job or not stage or str(stage).startswith("lab:"):
        return
    jdir = data_dir() / job
    if not jdir.is_dir():
        return
    u = usage or {}
    inp = int(u.get("input_tokens") or 0) + int(u.get("cache_read_input_tokens") or 0) + int(u.get("cache_creation_input_tokens") or 0)
    out = int(u.get("output_tokens") or 0)
    total = int(u.get("total_tokens") or 0) or (inp + out)
    row = {"at": dt.datetime.now().isoformat(timespec="seconds"), "stage": stage, "engine": engine, "model": model or None,
           "ok": bool(ok), "input_tokens": inp or None, "output_tokens": out or None, "total_tokens": total or None,
           "cost_usd": round(float(cost_usd), 4) if cost_usd else None, "elapsed_s": round(float(elapsed_s), 1) if elapsed_s else None}
    try:
        with (jdir / FILE).open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError:
        pass
    from libs.platform import trace                     # the same call as a span of the job (ADR-0031)
    end = time.time()
    trace.record("model call", end - float(elapsed_s or 0), end, job=job, stage=stage, engine=engine, model=model,
                 ok=bool(ok), tokens_in=inp or None, tokens_out=out or None, tokens=total or None,
                 cost_usd=round(float(cost_usd), 4) if cost_usd else None,
                 elapsed_s=round(float(elapsed_s), 1) if elapsed_s else None)


def rows(job: str) -> list[dict]:
    f = data_dir() / job / FILE
    out = []
    for ln in (f.read_text(encoding="utf-8").splitlines() if f.is_file() else []):
        try:
            out.append(json.loads(ln))
        except ValueError:
            continue
    return out


def from_agent_log(lines: list[dict]) -> list[dict]:
    """Rows of local-ai-agent's .logs/complete-calls.jsonl (client ai-film) in our shape — jobs made before usage.jsonl."""
    out = []
    for r in lines:
        if str(r.get("stage") or "").startswith("lab:"):
            continue
        u = r.get("usage") or {}
        out.append({"at": r.get("at"), "stage": r.get("stage") or "?", "engine": "local", "model": r.get("model"), "ok": bool(r.get("ok")),
                    "input_tokens": u.get("input_tokens"), "output_tokens": u.get("output_tokens"), "total_tokens": u.get("total_tokens"),
                    "cost_usd": None, "elapsed_s": r.get("elapsed_s")})
    return out


def summary(job: str, fallback: list[dict] | None = None) -> dict | None:
    """{calls, tokens, input_tokens, output_tokens, cost_usd, seconds, no_count, by_stage: {stage: {calls, tokens}}, models}
    or None when the job has no recorded call (made by the chat agent…). fallback: rows to use when usage.jsonl is empty."""
    rs = rows(job) or (fallback or [])
    if not rs:
        return None
    by: dict[str, dict] = {}
    for r in rs:
        b = by.setdefault(r["stage"], {"calls": 0, "tokens": 0})
        b["calls"] += 1
        b["tokens"] += r.get("total_tokens") or 0
    cost = sum(r.get("cost_usd") or 0 for r in rs)
    return {"calls": len(rs), "tokens": sum(r.get("total_tokens") or 0 for r in rs),
            "input_tokens": sum(r.get("input_tokens") or 0 for r in rs), "output_tokens": sum(r.get("output_tokens") or 0 for r in rs),
            "cost_usd": round(cost, 4) if cost else None, "seconds": round(sum(r.get("elapsed_s") or 0 for r in rs)),
            "no_count": sum(1 for r in rs if not r.get("total_tokens")), "by_stage": by,
            "models": sorted({r["model"] for r in rs if r.get("model")})}
