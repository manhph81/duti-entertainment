"""Beat as its own process (ADR-0024, PLAN G5.6): BeatPort over /rpc, on 127.0.0.1 only.

  python -m services.beat.serve --port <p>        # started by the gateway (services/edge/supervisor.py), not by hand

Each /rpc/<method> calls the in-process BeatAdapter (services/beat/port.py): the logic does not change. The heavy work
(separating a beat, lyrics, scoring a take — the model venvs) stays the OpsTasks of beat.sh, as before. Uploads cross
as bytes (a song ≤ beats.MAX_MB, a take ≤ beats.MAX_TAKE_MB).
"""

from __future__ import annotations

from libs.common import rpc
from libs.contracts.ports.beat import BeatPort


def store() -> dict:
    return {"songs": "projects/_beat/<id>/ (libs.contracts.beats.root())"}


def _adapter():
    from services.beat.port import BeatAdapter
    return BeatAdapter()


def main(argv: list[str] | None = None) -> None:
    rpc.serve("beat", _adapter, BeatPort, argv, store=store)


if __name__ == "__main__":
    main()
