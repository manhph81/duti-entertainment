"""Write a port's Protocol + in-process adapter from the real signatures of the functions it fronts (ADR-0018 §2).

  python tools/arch/gen_port.py <name> <Class> <module:func[:method]> …
  e.g. python tools/arch/gen_port.py creative Creative services.creative.engine:resolve:engine_resolve …
  python tools/arch/gen_port.py --append <name> <Class> …   add methods to an existing (also hand-written) port

Writes libs/contracts/ports/<name>.py (Protocol <Class>Port) and services/<name>/port.py (<Class>Adapter): each method
has the function's parameters and calls it with them — names, kinds and defaults copied by inspect, nothing else.
Default values that are not literals stop the run (write that method by hand).
"""
from __future__ import annotations

import ast
import importlib
import inspect
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def literal(v) -> str:
    text = repr(v)
    ast.literal_eval(text)                       # raises on a default that is not a literal
    return text


def params(sig: inspect.Signature) -> tuple[str, str]:
    """→ (parameter list after self, call arguments)."""
    out, call, star = [], [], False
    for p in sig.parameters.values():
        d = "" if p.default is inspect.Parameter.empty else f"={literal(p.default)}"
        if p.kind is p.VAR_POSITIONAL:
            out.append(f"*{p.name}"), call.append(f"*{p.name}")
            star = True
        elif p.kind is p.VAR_KEYWORD:
            out.append(f"**{p.name}"), call.append(f"**{p.name}")
        elif p.kind is p.KEYWORD_ONLY:
            if not star:
                out.append("*")
                star = True
            out.append(f"{p.name}{d}"), call.append(f"{p.name}={p.name}")
        else:
            out.append(f"{p.name}{d}"), call.append(p.name)
    return ", ".join(["self", *out]), ", ".join(call)


def append(name: str, proto: list[str], adapter: list[str], mods: set[tuple[str, str]], specs: list[str]) -> None:
    """--append: add the methods at the end of an existing (hand-written) Protocol / adapter — the class is the last
    statement of both files — and the module imports the adapter needs."""
    pf, af = ROOT / f"libs/contracts/ports/{name}.py", ROOT / f"services/{name}/port.py"
    p, a = pf.read_text(encoding="utf-8").rstrip() + "\n", af.read_text(encoding="utf-8").rstrip() + "\n"
    have = {m.group(1) for m in re.finditer(r"^    def (\w+)\(", p, re.M)}
    new_p = [x for x in proto if re.match(r"    def (\w+)\(", x).group(1) not in have]
    new_a = [x for x in adapter if re.match(r"    def (\w+)\(", x).group(1) not in have]
    imports = [f"from {m.rsplit('.', 1)[0]} import {al[1:]} as {al}" for m, al in sorted(mods)]
    missing = [i for i in imports if i not in a]
    if missing:                                   # after the last top-level import line
        lines = a.splitlines(keepends=True)
        last = max(i for i, ln in enumerate(lines) if re.match(r"(from|import) ", ln))
        lines[last + 1:last + 1] = [i + "\n" for i in missing]
        a = "".join(lines)
    gen = re.search(r"^Generated: python tools/arch/gen_port\.py .*$", a, re.M)
    if gen:                                       # keep the command in the docstring complete
        added = [s for s, x in zip(specs, proto) if x in new_p]
        a = a[:gen.end()] + "".join(" " + s for s in added) + a[gen.end():]
    pf.write_text(p + "\n" + "\n".join(new_p), encoding="utf-8")
    af.write_text(a + "\n" + "\n".join(new_a), encoding="utf-8")
    print(f"+{len(new_p)} methods → {pf.relative_to(ROOT)}, {af.relative_to(ROOT)}")


def main(argv: list[str]) -> int:
    add = "--append" in argv
    argv = [x for x in argv if x != "--append"]
    name, cls, specs = argv[0], argv[1], argv[2:]
    proto, adapter, mods = [], [], set()
    for spec in specs:
        module, func, meth = (spec.split(":") + [None])[:3]
        meth = meth or func
        fn = getattr(importlib.import_module(module), func)
        sig = inspect.signature(fn)
        try:
            ps, call = params(sig)
            note = ""
        except (ValueError, SyntaxError):           # a default that is a function (say=lambda…, sleep=time.sleep):
            ps, call = "self, *args, **kwargs", "*args, **kwargs"     # pass through, the function keeps its defaults
            note = f" — pass-through: {sig}"
        alias = "_" + module.rsplit(".", 1)[1]      # never shadowed by a parameter (engine_using(self, engine, …))
        mods.add((module, alias))
        doc = (inspect.getdoc(fn) or "").splitlines()[0] if inspect.getdoc(fn) else ""
        proto.append(f"    def {meth}({ps}):\n        \"\"\"{module}.{func}{(' — ' + doc) if doc else ''}{note}\"\"\"\n        ...\n")
        adapter.append(f"    def {meth}({ps}):\n        return {alias}.{func}({call})\n")
    if add:
        append(name, proto, adapter, mods, specs)
        return 0
    imports = "\n".join(f"from {m.rsplit('.', 1)[0]} import {a[1:]} as {a}" for m, a in sorted(mods))
    (ROOT / f"libs/contracts/ports/{name}.py").write_text(
        f'"""{cls}Port (ADR-0018 §2): generated by tools/arch/gen_port.py from the real signatures — do not edit by hand,\n'
        f'add a function to the command in the module docstring of services/{name}/port.py and run it again."""\n\n'
        f"from __future__ import annotations\n\nfrom typing import Protocol, runtime_checkable\n\n\n"
        f"@runtime_checkable\nclass {cls}Port(Protocol):\n" + "\n".join(proto), encoding="utf-8")
    (ROOT / f"services/{name}/port.py").write_text(
        f'"""{cls}Port adapter, in-process (ADR-0018 §2): each method calls the function it is named after.\n\n'
        f"Generated: python tools/arch/gen_port.py {' '.join(argv)}\n"
        f'Module attributes are looked up at call time, so a test that patches the function still applies."""\n\n'
        f"from __future__ import annotations\n\n{imports}\n\n\nclass {cls}Adapter:\n" + "\n".join(adapter),
        encoding="utf-8")
    print(f"{len(specs)} methods → libs/contracts/ports/{name}.py, services/{name}/port.py")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
