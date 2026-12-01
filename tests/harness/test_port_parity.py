"""G2.3 parity of what a person or a script can reach (SPEC P-1, P-3) against the baseline aa7dd88.

Static files must equal the baseline after the ADR-0016 rewrite of module names; schemas byte for byte; every command
in run.sh / scripts / docs must name a module that exists; the app must expose every endpoint of the inventory.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from parity import check as parity  # noqa: E402
from port import layout  # noqa: E402

SOURCE = Path(os.environ.get("PORT_SOURCE", ROOT.parent / "ai-workspace/projects/AI-film-studio"))
needs_source = pytest.mark.skipif(not SOURCE.is_dir() or not shutil.which("git"),
                                  reason="AI-film-studio source not next to this repo")
INVENTORY = (ROOT / "docs/port/BASELINE-INVENTORY.md").read_text(encoding="utf-8")
ROWS = parity.rows(INVENTORY)
COMMAND_FILES = [ROOT / "run.sh", ROOT / "Makefile", ROOT / "docs/COMMANDS.md", *(ROOT / "scripts").rglob("*"),
                 *(ROOT / "skills").rglob("*.md"), *(ROOT / ".claude").rglob("*.md")]


def module_file(dotted: str) -> Path:
    base = ROOT / dotted.replace(".", "/")
    return base.with_suffix(".py") if base.with_suffix(".py").is_file() else base / "__init__.py"


def module_names(f: Path) -> set[str]:
    """Names a module provides: defined, assigned or re-exported (`from libs… import x` since ADR-0018)."""
    import ast
    names = set()
    for node in ast.parse(f.read_text(encoding="utf-8")).body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            names |= {t.id for t in node.targets if isinstance(t, ast.Name)}
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names |= {(a.asname or a.name).split(".")[0] for a in node.names}
    return names


def command_texts():
    for f in COMMAND_FILES:
        if f.is_file() and f.suffix in ("", ".sh", ".md", ".py"):
            yield f, f.read_text(encoding="utf-8")


@needs_source
def test_static_files_match_baseline():
    files = layout.extract(SOURCE, layout.BASELINE, layout.STATIC_PATHS)
    differ = [rel for rel, data in files.items()
              if not (ROOT / rel).is_file() or (ROOT / rel).read_bytes() != layout.static_content(rel, data)]
    assert len(files) > 150 and not differ, differ[:20]


@needs_source
def test_schemas_are_byte_identical():
    files = layout.extract(SOURCE, layout.BASELINE, ["schemas"])
    assert len(files) == 16
    assert all((ROOT / rel).read_bytes() == data for rel, data in files.items())


@needs_source
def test_env_example_keeps_every_source_name_in_order():
    src = layout.extract(SOURCE, layout.BASELINE, [".env.example"])[".env.example"].decode("utf-8")
    names = lambda text: re.findall(r"^([A-Z0-9_]+)=", text, re.M)   # noqa: E731
    here = names((ROOT / ".env.example").read_text(encoding="utf-8"))
    assert here[:len(names(src))] == names(src)


@pytest.mark.skipif(not shutil.which("bash"), reason="needs bash")
def test_shell_scripts_parse():
    for f in [ROOT / "run.sh", *sorted((ROOT / "scripts").rglob("*.sh"))]:
        r = subprocess.run(["bash", "-n", str(f)], capture_output=True, text=True)
        assert r.returncode == 0, f"{f.relative_to(ROOT)}: {r.stderr}"


def test_module_commands_name_existing_modules():
    missing = []
    for f, text in command_texts():
        for m in re.finditer(r"-m ((?:services|libs)(?:\.\w+)+)", text):
            if not module_file(m.group(1)).is_file():
                missing.append(f"{f.relative_to(ROOT)}: -m {m.group(1)}")
        for m in re.finditer(r"from ((?:services|libs)(?:\.\w+)*) import (\w+)", text):
            sub = module_file(f"{m.group(1)}.{m.group(2)}")
            mod = module_file(m.group(1))
            ok = sub.is_file() or (mod.is_file() and m.group(2) in module_names(mod))
            if not ok:
                missing.append(f"{f.relative_to(ROOT)}: from {m.group(1)} import {m.group(2)}")
    assert not missing, missing


def test_every_cli_entry_point_of_the_inventory_runs_under_its_new_name_and_the_shim():
    clis = [re.fullmatch(r"`python -m ([\w.]+)`", r["item"]) for r in ROWS if r["id"].startswith("CLI-")]
    olds = [m.group(1) for m in clis if m]
    assert len(olds) == 33
    for old in olds:
        new = module_file(layout.resolve(old))
        assert '__name__ == "__main__"' in new.read_text(encoding="utf-8"), f"{old} → {new}"
        assert (ROOT / (old.replace(".", "/") + ".py")).is_file(), f"shim for {old}"


def test_app_exposes_every_endpoint_of_the_inventory(tmp_path):
    """The one app serves both ports (services/bff/serve.py): all 106 source endpoints are routes of it."""
    # FastAPI keeps included routers as _IncludedRouter (original_router + include_context.prefix): walk them
    code = """
import json, services.edge.app as a
def walk(routes, prefix=""):
    for r in routes:
        if hasattr(r, "path"):
            for m in getattr(r, "methods", None) or ["WS"]:
                yield f"{m} {prefix}{r.path}"
        elif hasattr(r, "original_router"):
            yield from walk(r.original_router.routes, prefix + (getattr(r.include_context, "prefix", "") or ""))
print(json.dumps(sorted(set(walk(a.app.routes)))))
"""
    env = {**os.environ, "STUDIO_DATA_DIR": str(tmp_path)}
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-2000:]
    routes = set(json.loads(r.stdout.strip().splitlines()[-1]))
    eps = [re.match(r"`([A-Z]+) (\S+)`", row["item"]).groups() for row in ROWS if row["id"].startswith("EP-")]
    assert len(eps) == 106
    missing = [f"{m} {p}" for m, p in eps if f"{m} {p}" not in routes]
    assert not missing, missing
