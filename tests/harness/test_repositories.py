"""ADR-0004 / ADR-0021: each service touches its own store only in services/<svc>/repo.py, and no service names the
store of another. (Read sides other services may use are in libs/contracts — ADR-0018.)"""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# file names of the stores → owner (repo.py of that service is the one place in services/ that may name them)
STORES = {"studio.db": "orchestrator", "pending.json": "publish", "publish.json": "publish", "beat.json": "beat",
          "series.json": "creative",
          "devices.json": "bff", "app_push.json": "notify"}


def _code_strings(tree: ast.AST):
    """String constants that are not docstrings."""
    docs = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.body:
            first = n.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                docs.add(id(first.value))
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs:
            yield n


def _files():
    for f in sorted((ROOT / "services").rglob("*.py")):
        yield f, f.relative_to(ROOT).parts[1], ast.parse(f.read_text(encoding="utf-8"))


def test_only_repo_modules_open_sqlite():
    bad = []
    for f, _, tree in _files():
        for n in ast.walk(tree):
            names = ([a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""] if isinstance(n, ast.ImportFrom) else [])
            if any(x.split(".")[0] == "sqlite3" for x in names) and f.name != "repo.py":
                bad.append(str(f.relative_to(ROOT)))
    assert not bad, f"sqlite3 outside services/<svc>/repo.py: {bad}"


def test_store_files_are_named_only_in_their_repo():
    bad = []
    for f, svc, tree in _files():
        for c in _code_strings(tree):
            for store, owner in STORES.items():
                if c.value.endswith(store) and not (f.name == "repo.py" and svc == owner):
                    bad.append(f"{f.relative_to(ROOT)}:{c.lineno} {c.value!r} (store of {owner})")
    assert not bad, "\n".join(bad)


def test_every_service_with_a_store_has_its_repo():
    for owner in set(STORES.values()):
        assert (ROOT / f"services/{owner}/repo.py").is_file(), owner
