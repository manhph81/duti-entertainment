"""Media as its own process (ADR-0028, PLAN G5.7): MediaPort over /rpc, on 127.0.0.1 only.

  python -m services.media.serve --port <p>        # started by the gateway (services/edge/supervisor.py), not by hand

Each /rpc/<method> calls the in-process MediaAdapter (services/media/port.py): characters, voice, asset status, the
render argv, the music licence. The heavy work — assets.sh (images / TTS / music) and render.sh — stays the runner's
child processes inside step_assets / step_compose, holding the gateway's gpu-lock, as before (the media Temporal
worker and a gpu-lock on Temporal: G8, ADR-0028). What media writes to a job's state goes to orchestrator over RPC.
"""

from __future__ import annotations

from libs.common import rpc
from libs.contracts.ports.media import MediaPort


def store() -> dict:
    return {"jobs": "projects/<job>/assets/ (libs.platform.artifacts.store(), ADR-0021)",
            "characters": "library/characters/"}


def _adapter():
    from services.media.port import MediaAdapter
    return MediaAdapter()


def main(argv: list[str] | None = None) -> None:
    rpc.serve("media", _adapter, MediaPort, argv, store=store)


if __name__ == "__main__":
    main()
