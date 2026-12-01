"""QA as its own process (ADR-0024, PLAN G5.3): QaPort over /rpc, on 127.0.0.1 only.

  python -m services.qa.serve --port <p>        # started by the gateway (services/edge/supervisor.py), not by hand

Each /rpc/<method> calls the in-process QaAdapter (services/qa/port.py): the logic does not change. QA has no store of
its own: it reads / writes the job's files (projects/<job>/, ArtifactStore) on the disk every process shares.
A `fetch` argument (link checks) cannot cross RPC — no caller passes one; the service uses its own.
"""

from __future__ import annotations

from libs.common import rpc
from libs.contracts.ports.qa import QaPort


def store() -> dict:
    return {"jobs": "projects/<job>/ (libs.platform.artifacts.store(), ADR-0021)"}


def _adapter():
    from services.qa.port import QaAdapter
    return QaAdapter()


def main(argv: list[str] | None = None) -> None:
    rpc.serve("qa", _adapter, QaPort, argv, store=store)


if __name__ == "__main__":
    main()
