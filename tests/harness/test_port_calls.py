"""No function crosses a port that may be another process (ADR-0024 values are data; ADR-0029: job 0005 broke because
the runner handed local_fit_script two callbacks). A call ports.<svc>().<method>(…) passing a lambda, or a function
defined in that module, to a service that can run as its own process fails here.

In-process by construction: calls made inside the gateway process (services/edge, orchestrator, bff) to the services
the gateway itself is (edge, orchestrator, bff)."""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GATEWAY = {"edge", "orchestrator", "bff"}


def _port_calls(tree: ast.AST):
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        inner = node.func.value
        if (isinstance(inner, ast.Call) and isinstance(inner.func, ast.Attribute)
                and isinstance(inner.func.value, ast.Name) and inner.func.value.id == "ports"):
            yield inner.func.attr, node.func.attr, node


def test_no_function_is_passed_to_a_port_that_may_be_remote():
    bad = []
    for f in sorted([*(ROOT / "services").rglob("*.py"), *(ROOT / "libs").rglob("*.py")]):
        rel = f.relative_to(ROOT)
        caller = rel.parts[1] if rel.parts[0] == "services" else "libs"
        tree = ast.parse(f.read_text(encoding="utf-8"))
        funcs = {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
        for svc, method, call in _port_calls(tree):
            if caller in GATEWAY and svc in GATEWAY:
                continue
            for arg in [*call.args, *(k.value for k in call.keywords)]:
                if isinstance(arg, ast.Lambda) or (isinstance(arg, ast.Name) and arg.id in funcs):
                    bad.append(f"{rel}:{call.lineno} ports.{svc}().{method}(… {ast.unparse(arg)[:40]} …)")
    assert not bad, "functions cannot cross RPC — pass data (ADR-0029):\n" + "\n".join(bad)


def test_the_scan_sees_the_call_of_job_0005():
    src = "from libs.common import ports\ndef f(jid, self):\n    ports.creative().local_fit_script(jid, lambda p, t: (True, p), 60)\n"
    hits = [(s, m) for s, m, c in _port_calls(ast.parse(src)) if any(isinstance(a, ast.Lambda) for a in c.args)]
    assert hits == [("creative", "local_fit_script")]


def test_the_studio_never_ticks_by_itself():
    """ADR-0030: Runner.tick / tick_agent are "one tick" for the tests ported from the source and the step-by-step
    golden only — no code of the studio calls them (Temporal runs begin / step + housekeeping), nor starts the old
    background threads (TaskManager.start)."""
    bad = []
    for f in sorted([*(ROOT / "services").rglob("*.py"), *(ROOT / "libs").rglob("*.py")]):
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
                continue
            owner = ast.unparse(node.func.value)
            if (node.func.attr in ("tick", "tick_agent") and owner in ("runner", "r", "self.runner")) or \
                    (node.func.attr == "start" and owner == "tasks"):
                bad.append(f"{f.relative_to(ROOT)}:{node.lineno}: {ast.unparse(node)}")
    assert not bad, bad
