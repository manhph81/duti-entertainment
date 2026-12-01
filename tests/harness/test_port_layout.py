"""ADR-0016: every source module has one home, and no old module name is left in the ported code."""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from port import layout  # noqa: E402

SOURCE = ROOT.parent / "ai-workspace/projects/AI-film-studio"
# Old names that are file names, not modules: config/studio.yaml, <data>/studio.db, gateway.log
NOT_MODULES = {"studio.yaml", "studio.db", "gateway.log"}
# also the escaped form inside a regex (r"studio\.tools\.…"), allowed only next to the new name it falls back from
OLD_NAME = re.compile(r"(?<![\w./-])(?:studio|gateway)\\?\.[A-Za-z_]\w*")


def test_every_target_module_exists():
    for old, new in layout.MODULES.items():
        assert (ROOT / (new.replace(".", "/") + ".py")).is_file(), f"{old} → {new} (run make port-layout)"


@pytest.mark.skipif(not SOURCE.is_dir() or not shutil.which("git"), reason="AI-film-studio source not next to this repo")
def test_every_baseline_module_is_mapped():
    out = subprocess.run(["git", "ls-tree", "-r", "--name-only", layout.BASELINE, "--", "studio", "gateway"],
                         cwd=SOURCE, check=True, capture_output=True, text=True).stdout.split()
    olds = {p[:-3].replace("/", ".").removesuffix(".__init__") for p in out if p.endswith(".py")}
    assert len(olds) == 96
    assert olds == set(layout.MODULES) | set(layout.PACKAGES)


def test_no_old_import_left_in_scripts():
    """`python -c 'from studio import …'` in shell scripts imports the shim and fails at run time."""
    old = re.compile(r"\b(from|import) (studio|gateway)\b")
    files = [ROOT / "run.sh", *(ROOT / "scripts").rglob("*"), *(ROOT / "skills").rglob("*.md"),
             *(ROOT / ".claude").rglob("*.md"), ROOT / "docs/COMMANDS.md", ROOT / "Makefile"]
    left = [f"{f.relative_to(ROOT)}:{n}" for f in files if f.is_file() and f.suffix in ("", ".sh", ".py", ".md")
            for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1) if old.search(line)]
    assert not left, left


def test_no_old_module_name_left_in_ported_code():
    left = []
    for base in ("services", "libs", "tests"):
        for f in (ROOT / base).rglob("*.py"):
            if "harness" in f.parts or "golden" in f.parts:
                continue
            for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                for m in OLD_NAME.finditer(line):
                    shim_fallback = "\\" in m.group(0) and "services\\." in line
                    if (m.group(0) not in NOT_MODULES and "ADR-0016" not in line and "AI-film-studio" not in line
                            and not shim_fallback):
                        left.append(f"{f.relative_to(ROOT)}:{n}: {m.group(0)}")
    assert not left, left
