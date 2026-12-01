"""PLAN G3.3: the /api endpoints live in services/bff/routes/<domain>.py. Splitting them changed the order they are
registered in; that is safe only while no route can answer a URL another route of the same method answers."""
from __future__ import annotations

import re
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from starlette.routing import compile_path  # noqa: E402

from services.bff import api  # noqa: E402


def _sample(path: str) -> str:
    """A URL the route answers: every {param} → x, a {param:path} → x/y."""
    return re.sub(r"\{[^}:]+(:path)?\}", lambda m: "x/y" if m.group(1) else "x", path)


def _routes():
    return [(sorted(rt.methods), rt.path) for rt in api.router(SimpleNamespace(), None, token="t").routes]


def test_no_route_answers_the_url_of_another_one():
    routes = _routes()
    clash = [(m1, p1, p2) for i, (m1, p1) in enumerate(routes) for m2, p2 in routes[i + 1:] + routes[:i]
             if p1 != p2 and set(m1) & set(m2) and compile_path(p1)[0].match(_sample(p2))]
    assert not clash, clash


def test_every_endpoint_is_registered_once():
    routes = _routes()
    assert len(routes) == len(set((tuple(m), p) for m, p in routes))
    assert len(routes) >= 94
