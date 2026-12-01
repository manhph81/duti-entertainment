"""ADR-0020: every event kind the code writes has a message type (libs/contracts/events.py), and the contract tests
list it — a new store.log("<kind>") without a schema fails here, not at run time."""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from libs.contracts import events  # noqa: E402


def kinds_in_code() -> set[str]:
    """Second argument of every `<x>.log(job, "<kind>", …)` call in services/: literals, and f-strings as patterns."""
    out = set()
    for f in (ROOT / "services").rglob("*.py"):
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "log"
                    and len(n.args) >= 2 and isinstance(n.func.value, (ast.Name, ast.Attribute))
                    and getattr(n.func.value, "id", getattr(n.func.value, "attr", "")) in ("store", "self")):
                k = n.args[1]
                if isinstance(k, ast.Constant) and isinstance(k.value, str):
                    out.add(k.value)
                elif isinstance(k, ast.JoinedStr):
                    out.add("".join(v.value if isinstance(v, ast.Constant) else "{}" for v in k.values))
    return out


def test_every_kind_the_code_writes_has_a_message_type():
    found = kinds_in_code()
    assert {"created", "failed", "state:{}", "{}_tick_error", "public_url"} <= found     # the scan sees them
    for k in found:
        sample = k.replace("state:{}", "state:queued").replace("{}_tick_error", "publish_tick_error")
        events.from_log(sample, None, "", 0, "x")                                    # KeyError = no type


def test_every_kind_is_in_the_producer_contract_test():
    text = (ROOT / "tests/contracts/test_events.py").read_text(encoding="utf-8")
    for k in kinds_in_code():
        probe = {"state:{}": "state:", "{}_tick_error": "_tick_error"}.get(k, k)
        assert re.search(rf'\("[^"]*{re.escape(probe)}[^"]*",', text), f"tests/contracts/test_events.py WRITTEN lacks {k!r}"
