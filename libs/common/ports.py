"""The one table that wires ports to adapters (ADR-0018 §2).

A service that needs another one calls `ports.qa().script_review(…)`: it imports only libs. The adapter is loaded by
name on first use — the deliberate inversion import-linter does not see. G4 / G5 change a line here (a Temporal
activity, a REST client) and no caller changes. tests/harness/test_ports.py checks every adapter implements its
Protocol and that nothing else reaches into another service through importlib.

G5 (ADR-0024): a port listed as remote (config/services.yaml, env DUTI_SERVICES_REMOTE) whose process the gateway
started (env DUTI_SVC_<NAME>_URL) is a libs/common/rpc.py RemoteAdapter of the same Protocol. Without that URL — a CLI
run by hand, not under the gateway — the port stays in-process, not cached, so it turns remote once the URL is set.
"""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from libs.contracts.ports.beat import BeatPort
    from libs.contracts.ports.bff import BffPort
    from libs.contracts.ports.catalog import CatalogPort
    from libs.contracts.ports.creative import CreativePort
    from libs.contracts.ports.edge import EdgePort
    from libs.contracts.ports.media import MediaPort
    from libs.contracts.ports.notify import NotifyPort
    from libs.contracts.ports.orchestrator import OrchestratorPort
    from libs.contracts.ports.publish import PublishPort
    from libs.contracts.ports.qa import QaPort

ADAPTERS: dict[str, str] = {
    "beat": "services.beat.port:BeatAdapter",
    "bff": "services.bff.port:BffAdapter",
    "catalog": "services.catalog.port:CatalogAdapter",
    "creative": "services.creative.port:CreativeAdapter",
    "edge": "services.edge.port:EdgeAdapter",
    "media": "services.media.port:MediaAdapter",
    "notify": "services.notify.port:NotifyAdapter",
    "orchestrator": "services.orchestrator.port:OrchestratorAdapter",
    "publish": "services.publish.port:PublishAdapter",
    "qa": "services.qa.port:QaAdapter",
}
PROTOCOLS: dict[str, str] = {
    "beat": "libs.contracts.ports.beat:BeatPort",
    "bff": "libs.contracts.ports.bff:BffPort",
    "catalog": "libs.contracts.ports.catalog:CatalogPort",
    "creative": "libs.contracts.ports.creative:CreativePort",
    "edge": "libs.contracts.ports.edge:EdgePort",
    "media": "libs.contracts.ports.media:MediaPort",
    "notify": "libs.contracts.ports.notify:NotifyPort",
    "orchestrator": "libs.contracts.ports.orchestrator:OrchestratorPort",
    "publish": "libs.contracts.ports.publish:PublishPort",
    "qa": "libs.contracts.ports.qa:QaPort",
}
_made: dict[str, object] = {}


def _load(ref: str):
    module, _, attr = ref.partition(":")
    return getattr(importlib.import_module(module), attr)


def get(name: str):
    """The adapter of a port (made once per process): remote when the gateway runs that service as a process."""
    from libs.common import rpc
    if name in rpc.remote_services() and rpc.address(name):
        key = f"rpc:{name}"
        if key not in _made:
            _made[key] = rpc.remote_adapter(name, _load(PROTOCOLS[name]))
        return _made[key]
    if name not in _made:
        module, _, cls = ADAPTERS[name].partition(":")
        _made[name] = getattr(importlib.import_module(module), cls)()
    return _made[name]


def beat() -> "BeatPort":
    return get("beat")


def bff() -> "BffPort":
    return get("bff")


def catalog() -> "CatalogPort":
    return get("catalog")


def creative() -> "CreativePort":
    return get("creative")


def edge() -> "EdgePort":
    return get("edge")


def media() -> "MediaPort":
    return get("media")


def notify() -> "NotifyPort":
    return get("notify")


def orchestrator() -> "OrchestratorPort":
    return get("orchestrator")


def publish() -> "PublishPort":
    return get("publish")


def qa() -> "QaPort":
    return get("qa")
