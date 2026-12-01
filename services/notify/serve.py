"""Notify as its own process (ADR-0025, PLAN G5.2): NotifyPort over /rpc, on 127.0.0.1 only.

  python -m services.notify.serve --port <p>        # started by the gateway (services/edge/supervisor.py), not by hand

The LINE token (LINE_CHANNEL_ACCESS_TOKEN) is read here only. Its store: none on disk — what it sent lives in memory
(dry run: the record tests and the golden read).
"""

from __future__ import annotations

from libs.common import rpc
from libs.contracts.ports.notify import NotifyPort


def store() -> dict:
    return {}


def _adapter():
    from services.notify.port import NotifyAdapter
    return NotifyAdapter()


def main(argv: list[str] | None = None) -> None:
    rpc.serve("notify", _adapter, NotifyPort, argv, store=store)


if __name__ == "__main__":
    main()
