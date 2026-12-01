"""Deploy profiles and capability checks (ADR-0011, PLAN G8.1–8.2).

Single source of truth: config/capabilities.yaml.
Profile: env DUTI_PROFILE=local|hosted (default: local).
"""
from __future__ import annotations

import functools
import os
from pathlib import Path

import yaml

from libs.platform import PROJECT_ROOT

CONFIG = PROJECT_ROOT / "config" / "capabilities.yaml"
PROFILES = ("local", "hosted")
ENGINE_CAPS = {"local": "ai.local", "chat": "ai.chat"}


class CapabilityDisabled(RuntimeError):
    """Raised when a capability is disabled in the active deploy profile (API → 409 feature_disabled)."""

    def __init__(self, capability: str, reason: str, code: str = "feature_disabled"):
        super().__init__(reason)
        self.capability = capability
        self.reason = reason
        self.code = code


@functools.lru_cache(maxsize=1)
def _spec(path: Path = CONFIG) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def profile() -> str:
    raw = (os.environ.get("DUTI_PROFILE") or "local").strip().lower()
    if raw not in PROFILES:
        raise ValueError(f"DUTI_PROFILE phải là {' | '.join(PROFILES)}, nhận được {raw!r}")
    return raw


def known_capabilities() -> set[str]:
    return set((_spec().get("capabilities") or {}).keys())


def all_capabilities(prof: str | None = None) -> dict[str, dict]:
    p = prof or profile()
    caps = _spec().get("capabilities") or {}
    out: dict[str, dict] = {}
    for cid, meta in caps.items():
        on = bool((meta.get("profiles") or {}).get(p, False))
        out[cid] = {
            "enabled": on,
            "label": str(meta.get("label") or cid),
            "description": str(meta.get("description") or ""),
            "reason": "" if on else str(meta.get("disabled_reason") or f"Tính năng {cid} đang tắt ở profile {p}."),
        }
    return out


def enabled(cap: str, prof: str | None = None) -> bool:
    caps = _spec().get("capabilities") or {}
    if cap not in caps:
        raise KeyError(f"Unknown capability: {cap!r}")
    p = prof or profile()
    return bool((caps[cap].get("profiles") or {}).get(p, False))


def reason(cap: str, prof: str | None = None) -> str:
    caps = _spec().get("capabilities") or {}
    if cap not in caps:
        return f"Tính năng {cap} không tồn tại."
    return str(caps[cap].get("disabled_reason") or f"Tính năng {cap} đang tắt ở profile {prof or profile()}.")


def require(cap: str, prof: str | None = None) -> None:
    if not enabled(cap, prof):
        raise CapabilityDisabled(cap, reason(cap, prof))


def engine_capability(engine_name: str, prof: str | None = None) -> str:
    if engine_name in ENGINE_CAPS:
        return ENGINE_CAPS[engine_name]
    if engine_name == "claude":
        # local uses Claude Code CLI by default; hosted uses Claude API (off by default until G8.6)
        p = prof or profile()
        return "ai.claude_cli" if p == "local" else "ai.claude_api"
    raise ValueError(f"Unknown engine: {engine_name!r}")


def engine_enabled(engine_name: str, prof: str | None = None) -> bool:
    return enabled(engine_capability(engine_name, prof), prof)


def engine_disabled_reason(engine_name: str, prof: str | None = None) -> str:
    return reason(engine_capability(engine_name, prof), prof)


def task_capability(kind: str) -> str:
    tasks = _spec().get("tasks") or {}
    return str(tasks.get(kind) or "core.studio")


def startup_warnings(cfg: dict | None = None, prof: str | None = None) -> list[str]:
    """Layer 5 (ADR-0011): warn at startup when config or env selects a disabled engine — never crash."""
    p = prof or profile()
    cfg = cfg or {}
    warns: list[str] = []
    creative = cfg.get("creative") or {}
    eng = str(creative.get("engine") or "").strip()
    if eng and not engine_enabled(eng, p):
        warns.append(f"Cấu hình creative.engine={eng!r} đang tắt ở profile {p} — sẽ bỏ qua ({engine_disabled_reason(eng, p)})")
    for st, layer in (creative.get("stages") or {}).items():
        st_eng = str((layer or {}).get("engine") or "").strip()
        if st_eng and not engine_enabled(st_eng, p):
            warns.append(f"Cấu hình creative.stages.{st}.engine={st_eng!r} đang tắt ở profile {p} — sẽ bỏ qua.")
    env_mode = (os.environ.get("STUDIO_CREATIVE_MODE") or "").strip()
    if env_mode and not engine_enabled(env_mode, p):
        warns.append(f"STUDIO_CREATIVE_MODE={env_mode!r} đang tắt ở profile {p} — bỏ qua.")
    return warns
