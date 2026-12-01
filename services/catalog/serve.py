"""Catalog as its own process (ADR-0024, PLAN G5.1): CatalogPort over /rpc, on 127.0.0.1 only.

  python -m services.catalog.serve --port <p>        # started by the gateway (services/edge/supervisor.py), not by hand

Each /rpc/<method> calls the in-process CatalogAdapter (services/catalog/port.py): the logic does not change.
Its store: library/channels/ (profiles, learnings per channel), the shared learnings file, the music library.
"""

from __future__ import annotations

from libs.common import rpc
from libs.contracts import channels
from libs.contracts.music_library import library_dir
from libs.contracts.ports.catalog import CatalogPort


def store() -> dict:
    from services.catalog import learnings
    return {"channels": channels.DIR, "channel_config": channels.CONFIG, "learnings": learnings.path(),
            "music": library_dir()}


def _adapter():
    from services.catalog.port import CatalogAdapter
    return CatalogAdapter()


def main(argv: list[str] | None = None) -> None:
    rpc.serve("catalog", _adapter, CatalogPort, argv, store=store)


if __name__ == "__main__":
    main()
