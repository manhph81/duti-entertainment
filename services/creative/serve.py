"""Creative as its own process (ADR-0027, PLAN G5.5): CreativePort over /rpc, on 127.0.0.1 only.

  python -m services.creative.serve --port <p>        # started by the gateway (services/edge/supervisor.py), not by hand

Each /rpc/<method> calls the in-process CreativeAdapter (services/creative/port.py). The stage's call context (model,
fallbacks, job, stage — libs.contracts.engines) comes with every request and goes back (fallback_from / fallback_note):
libs/common/rpc.py CONTEXT. Local AI (local-ai-agent :8888 / Ollama) is asked from here — capability ai.local
(ADR-0011): only in the `local` profile, as before.
"""

from __future__ import annotations

from libs.common import rpc
from libs.contracts.ports.creative import CreativePort


def store() -> dict:
    return {"jobs": "projects/<job>/ (engine plan, prompts, stage outputs — libs.platform.artifacts.store(), ADR-0021)",
            "series": "projects/_series/<sid>/"}


def _adapter():
    from services.creative.port import CreativeAdapter
    return CreativeAdapter()


def main(argv: list[str] | None = None) -> None:
    rpc.serve("creative", _adapter, CreativePort, argv, store=store)


if __name__ == "__main__":
    main()
