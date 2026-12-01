"""Publish as its own process (ADR-0026, PLAN G5.4): PublishPort over /rpc, on 127.0.0.1 only.

  python -m services.publish.serve --port <p>        # started by the gateway (services/edge/supervisor.py), not by hand

Each /rpc/<method> calls the in-process PublishAdapter (services/publish/port.py). The publishing tokens (.env,
services/publish/tokens.py) are read and written here — and by the publish task (publish.sh) — never by the gateway.
Posting itself stays the OpsTask `publish` (rule 7: only after a person confirms). A `client=` argument cannot cross RPC.
"""

from __future__ import annotations

from libs.common import rpc
from libs.contracts.ports.publish import PublishPort


def store() -> dict:
    return {"posts": "projects/<job>/publish.json (libs.platform.artifacts.store(), ADR-0021)",
            "tokens": ".env (services/publish/tokens.py, the only writer)"}


def _adapter():
    from services.publish.port import PublishAdapter
    return PublishAdapter()


def main(argv: list[str] | None = None) -> None:
    rpc.serve("publish", _adapter, PublishPort, argv, store=store)


if __name__ == "__main__":
    main()
