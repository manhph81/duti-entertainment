"""Vocabulary of a step's engine plan (ADR-0018): which keys a plan has, what a model name may look like.
Moved word for word from services/creative/engine.py (AI-film-studio studio/engine.py), which re-exports them.

Also the call context of a creative stage (ADR-0027): `using` / `current` — the runner sets it around a stage in its
own process; libs/common/rpc.py CONTEXT carries it to the creative process and back (fallback_from / fallback_note)."""

from __future__ import annotations

import contextlib
from dataclasses import dataclass
import re
from contextvars import ContextVar

MODEL_RE = re.compile(r"^(api:[A-Za-z0-9_-]{1,80}:[^\s]{1,200}|[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,119})\Z")   # Ollama tag | api:<acc>:<model>; never "-…" (an option)
KEYS = ("engine", "model", "claude_model")
FALLBACK_FIELD = "fallback_models"     # local-ai models tried in order when the chosen one fails for a while (503, quota…)


# moved from services.creative.engine (ADR-0018)
CREATIVE = ("intake", "research", "proposal", "script", "scene_plan", "package", "animation_plan")   # last: cartoons


# moved from services.creative.model_fit (ADR-0018)
STAGE_NEED = {"intake": "fast", "research": "strong", "proposal": "strong", "script": "strong", "scene_plan": "strong", "package": "fast"}


# moved from services.creative.lab (ADR-0018)
class LabError(ValueError):
    """Bad request (job / stage / model) or busy — shown as-is."""


# moved from services.creative.engine (ADR-0027): the call being made right now — set by the runner / stage.sh around a
# stage, read by run_claude / local_agent (over RPC: libs/common/rpc.py CONTEXT)
_CALL: ContextVar[dict] = ContextVar("creative_call", default={})


@contextlib.contextmanager
def using(engine: str, model: str = "", job: str | None = None, stage: str | None = None, fallbacks: list[str] | None = None):
    """Around one stage: tells run_claude / local_agent which model to use and how to tag the call. fallbacks = model
    dự phòng tried by local_agent.complete when the model fails for a while; ctx["fallback_from"] says it happened."""
    token = _CALL.set({"engine": engine, "model": model or "", "job": job, "stage": stage, "fallbacks": list(fallbacks or [])})
    try:
        yield _CALL.get()
    finally:
        _CALL.reset(token)


def current() -> dict:
    return _CALL.get()


# moved from services.orchestrator.runner (ADR-0028): the answer of a creative call, crosses the RPC
@dataclass
class ClaudeResult:
    ok: bool
    text: str = ""
    quota: bool = False
    auth: bool = False
    kind: str = ""          # local-ai: error_kind of /api/complete (auth, credit, quota_day…)
