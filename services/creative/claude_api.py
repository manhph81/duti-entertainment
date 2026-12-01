"""Engine `claude` through the Claude API (ADR-0013, PLAN G8.6) — only where the studio owner turned it on in the app.

  complete(prompt, timeout_s)   one creative call for the stage being run (libs.contracts.engines.current): checks the
                                budget first, streams the answer, records the real cost → {ok, text, model, error_kind, error, cost_usd}
  status() / save_settings(…)   what the app shows and sets: on / off, daily + monthly budget (USD), spent, key present

The prompt is the self-contained one of the `local` engine (services/creative/local_agent.build_prompt(engine="claude_api")):
the model answers with `<<<FILE …>>>` blocks and the runner writes, validates and QAs them as for `local`. The research
step gets Claude's server-side web search. Aliases → model ids + prices: config/studio.yaml creative.claude_api_models;
budget defaults: creative.claude_api. Money spent: projects/_owner/claude_api_spend.jsonl (reserve before a call,
settle after it) + usage.jsonl of the job. ANTHROPIC_API_KEY is read only through get_secret and never leaves this module.
"""

from __future__ import annotations

import datetime as dt
import fcntl
import json
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from libs.contracts import engines
from libs.contracts.studio_config import config
from libs.platform import capabilities, owner_settings
from libs.platform.env import get_secret

SETTING = "claude_api"
LEDGER = "claude_api_spend.jsonl"
KEY = "ANTHROPIC_API_KEY"
RESERVE_TTL_S = 3 * 3600                 # a reserve never settled (process killed mid-call) stops counting after this
CHARS_PER_TOKEN = 2.0                    # Vietnamese prompt: rough, on the safe side (real tokens settle after the call)
CACHE_WRITE, CACHE_READ = 1.25, 0.1      # price multipliers of prompt-cache writes / reads
FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_PAUSES = 4                           # server tool loop (web search) paused → continue at most this many times
BUDGET_MAX_USD = 10_000.0


def _cfg() -> dict:
    return (config().get("creative") or {}).get("claude_api") or {}


def models() -> dict[str, dict]:
    return (config().get("creative") or {}).get("claude_api_models") or {}


def model_for(alias: str | None) -> tuple[str, dict]:
    """Alias (opus | sonnet | haiku, "" = default_model) or a full model id → (model id, its price row)."""
    table = models()
    name = (alias or "").strip() or str(_cfg().get("default_model") or "opus")
    row = table.get(name) or next((r for r in table.values() if r.get("id") == name), None)
    if row is None:
        raise ValueError(f"Model {name!r} không có trong creative.claude_api_models (config/studio.yaml)")
    return str(row["id"]), row


def price_of(model_id: str) -> tuple[float, float]:
    """USD per million input / output tokens of a model id; a model outside the table (a refusal fallback) → fallback price."""
    row = next((r for r in models().values() if r.get("id") == model_id), None)
    if row:
        return float(row["input_usd_per_mtok"]), float(row["output_usd_per_mtok"])
    fb = _cfg().get("fallback_usd_per_mtok") or {}
    return float(fb.get("input", 5.0)), float(fb.get("output", 25.0))


def cost_usd(model_id: str, usage: dict) -> float:
    pin, pout = price_of(model_id)
    tokens = (int(usage.get("input_tokens") or 0) * pin + int(usage.get("cache_creation_input_tokens") or 0) * pin * CACHE_WRITE
              + int(usage.get("cache_read_input_tokens") or 0) * pin * CACHE_READ + int(usage.get("output_tokens") or 0) * pout)
    searches = int(((usage.get("server_tool_use") or {}).get("web_search_requests")) or 0)
    return tokens / 1_000_000 + searches * float(_cfg().get("web_search_usd_per_call", 0.01))


def estimate_usd(model_id: str, prompt: str, web: bool) -> float:
    pin, pout = price_of(model_id)
    est = (len(prompt) / CHARS_PER_TOKEN * pin + int(_cfg().get("estimate_output_tokens", 12000)) * pout) / 1_000_000
    if web:
        est += int(_cfg().get("web_search_max_uses", 8)) * float(_cfg().get("web_search_usd_per_call", 0.01))
    return est


# ---- owner settings + money spent ---------------------------------------------------------------------------------

def budgets() -> tuple[float, float]:
    s = owner_settings.read(SETTING)
    return (float(s.get("daily_budget_usd") or _cfg().get("daily_budget_usd") or 0),
            float(s.get("monthly_budget_usd") or _cfg().get("monthly_budget_usd") or 0))


def _ledger() -> Path:
    return owner_settings.path(SETTING).with_name(LEDGER)


@contextmanager
def _locked():
    f = _ledger()
    f.parent.mkdir(parents=True, exist_ok=True)
    with open(f.with_name(f".{f.name}.lock"), "w", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield f


def _rows(f: Path) -> list[dict]:
    out = []
    for ln in (f.read_text(encoding="utf-8").splitlines() if f.is_file() else []):
        try:
            out.append(json.loads(ln))
        except ValueError:
            continue
    return out


def _tz():
    from zoneinfo import ZoneInfo
    return ZoneInfo(str((config().get("limits") or {}).get("timezone") or "UTC"))


def spent(now: dt.datetime | None = None) -> tuple[float, float]:
    """(today, this month) in USD, days of the studio's timezone (limits.timezone, as the daily job limit) — settled
    calls + reserves of calls still running."""
    with _locked() as f:
        return _spent(_rows(f), now)


def _spent(rows: list[dict], now: dt.datetime | None = None) -> tuple[float, float]:
    now = (now or dt.datetime.now(dt.timezone.utc)).astimezone(_tz())
    settled = {r["id"] for r in rows if r.get("kind") == "settle"}
    day = month = 0.0
    for r in rows:
        try:
            at = dt.datetime.fromisoformat(r["at"]).astimezone(now.tzinfo)
        except (KeyError, ValueError, TypeError):
            continue
        if r.get("kind") == "reserve" and (r["id"] in settled or (now - at).total_seconds() > RESERVE_TTL_S):
            continue
        usd = float(r.get("usd") or 0)
        if (at.year, at.month) == (now.year, now.month):
            month += usd
            if at.date() == now.date():
                day += usd
    return round(day, 4), round(month, 4)


def _append(f: Path, row: dict) -> None:
    with f.open("a", encoding="utf-8") as out:
        out.write(json.dumps(row, ensure_ascii=False) + "\n")


def reserve(usd: float, job: str | None, stage: str | None, model_id: str, now: dt.datetime | None = None) -> tuple[str | None, str]:
    """Hold `usd` of the budget for one call. → (reserve id, "") or (None, why it would go over)."""
    daily, monthly = budgets()
    now = now or dt.datetime.now(dt.timezone.utc)
    with _locked() as f:
        day, month = _spent(_rows(f), now)
        if day + usd > daily or month + usd > monthly:
            which = (f"ngày: đã dùng ${day:.2f} / trần ${daily:.2f}" if day + usd > daily
                     else f"tháng: đã dùng ${month:.2f} / trần ${monthly:.2f}")
            return None, f"Claude API sắp vượt trần ngân sách {which} (lần gọi này ước tính ${usd:.2f})."
        rid = uuid.uuid4().hex
        _append(f, {"id": rid, "kind": "reserve", "at": now.isoformat(timespec="seconds"), "usd": round(usd, 4),
                    "job": job, "stage": stage, "model": model_id})
        return rid, ""


def settle(rid: str, usd: float, job: str | None, stage: str | None, model_id: str) -> None:
    with _locked() as f:
        _append(f, {"id": rid, "kind": "settle", "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                    "usd": round(usd, 6), "job": job, "stage": stage, "model": model_id})


def status() -> dict:
    """What the app shows (never the key itself)."""
    s = owner_settings.read(SETTING)
    daily, monthly = budgets()
    day, month = spent()
    try:
        import anthropic  # noqa: F401
        sdk = True
    except ImportError:
        sdk = False
    return {"enabled": s.get("enabled") is True, "key_set": bool(get_secret(KEY)), "sdk": sdk,
            "daily_budget_usd": daily, "monthly_budget_usd": monthly, "spent_today_usd": day, "spent_month_usd": month,
            "left_today_usd": round(max(0.0, daily - day), 4), "left_month_usd": round(max(0.0, monthly - month), 4),
            "default_model": str(_cfg().get("default_model") or "opus"),
            "models": {alias: str(r.get("id")) for alias, r in models().items()},
            "cli_first": capabilities.enabled("ai.claude_cli"),        # the machine's Claude CLI wins: the API is not used here
            "set_by": s.get("set_by"), "set_at": s.get("set_at")}


def save_settings(enabled: bool, daily_budget_usd: float, monthly_budget_usd: float, by: str) -> dict:
    daily, monthly = float(daily_budget_usd), float(monthly_budget_usd)
    if not (0 < daily <= BUDGET_MAX_USD and 0 < monthly <= BUDGET_MAX_USD):
        raise ValueError(f"Trần ngân sách phải lớn hơn 0 và không quá ${BUDGET_MAX_USD:,.0f}")
    if daily > monthly:
        raise ValueError("Trần ngày không được lớn hơn trần tháng")
    owner_settings.write(SETTING, {"enabled": bool(enabled), "daily_budget_usd": daily, "monthly_budget_usd": monthly}, by)
    return status()


# ---- the call ------------------------------------------------------------------------------------------------------

def _client(timeout_s: int):
    """The SDK client (tests replace this). None when the SDK or the key is missing."""
    try:
        import anthropic
    except ImportError:
        return None
    key = get_secret(KEY)
    return anthropic.Anthropic(api_key=key, timeout=float(timeout_s), max_retries=2) if key else None


def _usage_dict(usage) -> dict:
    if usage is None:
        return {}
    if isinstance(usage, dict):
        return usage
    dump = getattr(usage, "model_dump", None)
    return dump() if callable(dump) else dict(vars(usage))


def _add_usage(total: dict, u: dict) -> dict:
    for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"):
        total[k] = int(total.get(k) or 0) + int(u.get(k) or 0)
    ws = int(((u.get("server_tool_use") or {}).get("web_search_requests")) or 0)
    total["server_tool_use"] = {"web_search_requests": int((total.get("server_tool_use") or {}).get("web_search_requests") or 0) + ws}
    return total


def _error_kind(exc: Exception) -> str:
    import anthropic
    if isinstance(exc, (anthropic.AuthenticationError, anthropic.PermissionDeniedError)):
        return "auth"
    if isinstance(exc, anthropic.BadRequestError) and "credit balance" in str(exc).lower():
        return "credit"
    if isinstance(exc, anthropic.RateLimitError):
        return "rate_limit"
    if isinstance(exc, anthropic.APITimeoutError):
        return "timeout"
    return "error"


def complete(prompt: str, timeout_s: int) -> dict:
    """One creative call for the stage being run. Never raises: {ok, text, model, error_kind, error, cost_usd}."""
    call = engines.current()
    job, stage = call.get("job"), call.get("stage")
    if not capabilities.enabled("ai.claude_api"):
        return {"ok": False, "text": "", "model": None, "error_kind": "disabled", "error": capabilities.reason("ai.claude_api")}
    try:
        model_id, _row = model_for(call.get("model"))
    except ValueError as exc:
        return {"ok": False, "text": "", "model": None, "error_kind": "error", "error": str(exc)}
    client = _client(timeout_s)
    if client is None:
        why = "Chưa có ANTHROPIC_API_KEY (.env / secret store)" if not get_secret(KEY) else "Thiếu thư viện anthropic (uv sync)"
        return {"ok": False, "text": "", "model": model_id, "error_kind": "auth" if not get_secret(KEY) else "error", "error": why}
    web = stage == "research"
    rid, why = reserve(estimate_usd(model_id, prompt, web), job, stage, model_id)
    if rid is None:
        return {"ok": False, "text": "", "model": model_id, "error_kind": "budget_exceeded", "error": why}

    c = _cfg()
    kwargs: dict = {"model": model_id, "max_tokens": int(c.get("max_tokens", 32000)), "thinking": {"type": "adaptive"},
                    "output_config": {"effort": str(c.get("effort") or "high")}}
    if web:
        kwargs["tools"] = [{"type": "web_search_20260209", "name": "web_search", "max_uses": int(c.get("web_search_max_uses", 8))}]
    fallback = bool(c.get("refusal_fallback", True)) and "haiku" not in model_id     # Haiku has no server-side fallback
    messages: list[dict] = [{"role": "user", "content": prompt}]
    total: dict = {}
    served = model_id
    start = time.monotonic()
    texts: list[str] = []
    result: dict
    try:
        for _ in range(MAX_PAUSES + 1):
            if fallback:
                stream = client.beta.messages.stream(messages=messages, betas=[FALLBACK_BETA], fallbacks="default", **kwargs)
            else:
                stream = client.messages.stream(messages=messages, **kwargs)
            with stream as s:
                msg = s.get_final_message()
            served = getattr(msg, "model", None) or served
            _add_usage(total, _usage_dict(getattr(msg, "usage", None)))
            texts += [b.text for b in msg.content if getattr(b, "type", "") == "text"]
            if msg.stop_reason != "pause_turn":                 # web search paused a long turn: send it back to go on
                break
            messages = [messages[0], {"role": "assistant", "content": msg.content}]
        text = "".join(texts)
        if msg.stop_reason == "refusal":
            result = {"ok": False, "text": text, "error_kind": "refusal", "error": "Claude từ chối trả lời yêu cầu này (refusal)."}
        elif msg.stop_reason == "max_tokens":
            result = {"ok": False, "text": text, "error_kind": "error",
                      "error": f"Câu trả lời bị cắt ở {kwargs['max_tokens']} token (creative.claude_api.max_tokens)."}
        elif msg.stop_reason == "pause_turn":
            result = {"ok": False, "text": text, "error_kind": "error", "error": "Web search chưa xong sau nhiều lượt — thử lại."}
        else:
            result = {"ok": True, "text": text, "error_kind": "", "error": ""}
    except Exception as exc:                                    # noqa: BLE001 — SDK errors, network: never crash the runner
        try:
            kind = _error_kind(exc)
        except ImportError:
            kind = "error"
        result = {"ok": False, "text": "", "error_kind": kind, "error": f"{type(exc).__name__}: {str(exc)[:300]}"}
    usd = cost_usd(served, total) if total else 0.0
    settle(rid, usd, job, stage, served)
    from services.creative import usage as usage_mod
    usage_mod.record(job, stage, "claude", served, total or None, time.monotonic() - start, result["ok"], usd or None)
    return {**result, "model": served, "cost_usd": round(usd, 6)}
