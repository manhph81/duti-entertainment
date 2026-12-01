"""Deploy profiles and capability checks (ADR-0011, PLAN G8.1–8.2).

Single source of truth: config/capabilities.yaml.
Profile: env DUTI_PROFILE=local|hosted|compose (default: local).
A profile's value is true / false, or "env:NAME" = on when the environment variable NAME has a value (ADR-0041: AI local
of the machine in Docker, on when STUDIO_LOCAL_AGENT_URL is set).
"""
from __future__ import annotations

import functools
import os
from pathlib import Path

import yaml

from libs.platform import PROJECT_ROOT

CONFIG = PROJECT_ROOT / "config" / "capabilities.yaml"
PROFILES = ("local", "hosted", "compose")   # compose: docker compose up on a studio machine (ADR-0039 / 0040)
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


def _on(value) -> bool:
    """true / false, "env:NAME" → on when $NAME is set and not blank, "owner:NAME" → on when the studio owner turned it on
    in the app (libs/platform/owner_settings.py — ADR-0013: Claude API, off until then), "worker:QUEUE" → on while a
    worker polls that Temporal task queue (libs/platform/presence.py — ADR-0014: the local media worker)."""
    if isinstance(value, str) and value.startswith("env:"):
        return bool((os.environ.get(value[4:].strip()) or "").strip())
    if isinstance(value, str) and value.startswith("owner:"):
        from libs.platform import owner_settings
        return owner_settings.enabled(value[6:].strip())
    if isinstance(value, str) and value.startswith("worker:"):     # a worker online on that task queue (ADR-0014, G8.7)
        from libs.platform import presence
        return bool(presence.online(value[7:].strip()))
    return value is True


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
        on = _on((meta.get("profiles") or {}).get(p, False))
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
    return _on((caps[cap].get("profiles") or {}).get(p, False))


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
        # Claude Code CLI where the profile has it (local, compose — ADR-0039 GĐ4); else Claude API (ADR-0013: the owner
        # turns it on in the app, with a budget). Never switches from the CLI to the paid API on its own.
        return "ai.claude_cli" if enabled("ai.claude_cli", prof) else "ai.claude_api"
    raise ValueError(f"Unknown engine: {engine_name!r}")


def engine_enabled(engine_name: str, prof: str | None = None) -> bool:
    return enabled(engine_capability(engine_name, prof), prof)


def engine_disabled_reason(engine_name: str, prof: str | None = None) -> str:
    return reason(engine_capability(engine_name, prof), prof)


def task_capability(kind: str) -> str:
    tasks = _spec().get("tasks") or {}
    return str(tasks.get(kind) or "core.studio")


def task_capabilities() -> dict[str, str]:
    """Task kind → the capability it needs (kinds not listed need core.studio) — the app hides a task's button when off."""
    return {str(k): str(v) for k, v in (_spec().get("tasks") or {}).items()}


def http_status(url: str, timeout: float = 1.5) -> int | None:
    """HTTP status of a GET to url, None when nothing answers. Startup check only — never on a request path."""
    import urllib.error
    import urllib.request
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return int(r.status)
    except urllib.error.HTTPError as exc:
        return int(exc.code)
    except (OSError, ValueError):
        return None


def local_ai_warnings() -> list[str]:
    """ADR-0041: AI local turned on by STUDIO_LOCAL_AGENT_URL (Docker) but local-ai-agent does not answer → how to fix."""
    from libs.platform.env import http_url
    url = http_url(os.environ.get("STUDIO_LOCAL_AGENT_URL"), 8888)
    if not url or not enabled("ai.local"):
        return []
    code = http_status(f"{url}/")
    if code is None:
        return [f"AI local bật (STUDIO_LOCAL_AGENT_URL={url}) nhưng không gọi được local-ai-agent — chạy ~/local-ai-agent/scripts/run.sh "
                "trên máy; WSL: bật cầu local-ai-bridge (docs/RUNBOOK.md §0.4)."]
    if code == 400:                                    # its Host check (DNS rebinding guard) refuses host.docker.internal
        return [f"local-ai-agent ({url}) từ chối Docker: thêm UI_ALLOWED_HOSTS=host.docker.internal vào env của local-ai-agent "
                "rồi chạy lại scripts/run.sh (docs/RUNBOOK.md §0.4)."]
    return []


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
