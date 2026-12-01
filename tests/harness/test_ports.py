"""Ports (ADR-0018 §2): every adapter in libs/common/ports.py implements its Protocol, and the table is the only place
that reaches into another service by name."""
from __future__ import annotations

import importlib
import inspect
import re
from pathlib import Path

from libs.common import ports

ROOT = Path(__file__).resolve().parents[2]
PROTOCOLS = {"beat": "libs.contracts.ports.beat:BeatPort", "bff": "libs.contracts.ports.bff:BffPort",
             "catalog": "libs.contracts.ports.catalog:CatalogPort", "creative": "libs.contracts.ports.creative:CreativePort",
             "edge": "libs.contracts.ports.edge:EdgePort", "media": "libs.contracts.ports.media:MediaPort",
             "notify": "libs.contracts.ports.notify:NotifyPort",
             "orchestrator": "libs.contracts.ports.orchestrator:OrchestratorPort",
             "publish": "libs.contracts.ports.publish:PublishPort", "qa": "libs.contracts.ports.qa:QaPort"}


def _load(ref: str):
    module, _, name = ref.partition(":")
    return getattr(importlib.import_module(module), name)


def _public(cls) -> dict[str, inspect.Signature]:
    return {n: inspect.signature(getattr(cls, n)) for n in dir(cls) if not n.startswith("_") and callable(getattr(cls, n))}


def test_every_port_has_a_protocol_and_an_adapter():
    assert set(ports.ADAPTERS) == set(PROTOCOLS)


def test_every_adapter_implements_its_protocol_with_the_same_parameters():
    for name, ref in PROTOCOLS.items():
        proto, adapter = _load(ref), ports.get(name)
        assert isinstance(adapter, proto), name
        want, got = _public(proto), _public(type(adapter))
        assert set(got) == set(want), f"{name}: {set(want) ^ set(got)}"
        for meth, sig in want.items():
            assert list(sig.parameters) == list(got[meth].parameters), f"{name}.{meth}: {sig} ≠ {got[meth]}"


def test_only_the_port_table_reaches_another_service_by_name():
    pat = re.compile(r"import_module\(\s*f?[\"']services\.(\w+)")
    bad = []
    for f in [*(ROOT / "services").rglob("*.py"), *(ROOT / "libs").rglob("*.py")]:
        rel = f.relative_to(ROOT)
        own = rel.parts[1] if rel.parts[0] == "services" else None
        for m in pat.finditer(f.read_text(encoding="utf-8")):
            if m.group(1) != own and rel.as_posix() != "libs/common/ports.py":
                bad.append(f"{rel}: services.{m.group(1)}")
    assert not bad, bad
