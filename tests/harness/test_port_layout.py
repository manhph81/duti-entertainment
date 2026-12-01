"""ADR-0016: every source module has one home, and no old module name is left in the ported code."""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from port import layout  # noqa: E402

try:                                                        # the baseline snapshot in docs/port/ (ADR-0052)
    SOURCE = layout.open_source()
except layout.SourceNotFound:
    SOURCE = None
# Old names that are file names, not modules: config/studio.yaml, <data>/studio.db, gateway.log
NOT_MODULES = {"studio.yaml", "studio.db", "gateway.log", "studio.local"}   # studio.local.yaml: ADR-0035
# also the escaped form inside a regex (r"studio\.tools\.…"), allowed only next to the new name it falls back from
OLD_NAME = re.compile(r"(?<![\w./-])(?:studio|gateway)\\?\.[A-Za-z_]\w*")


def test_every_target_module_exists():
    for old, new in layout.MODULES.items():
        if old in layout.DELTA_PENDING:                      # a delta module not ported yet (ADR-0033, PLAN Δ1)
            continue
        assert (ROOT / (new.replace(".", "/") + ".py")).is_file(), f"{old} → {new} (run make port-layout)"


@pytest.mark.skipif(SOURCE is None, reason="no baseline snapshot in docs/port/ and no PORT_SOURCE")
def test_every_baseline_module_is_mapped():
    out = [p for p in SOURCE.files(layout.BASELINE) if p.startswith(("studio/", "gateway/"))]
    olds = {p[:-3].replace("/", ".").removesuffix(".__init__") for p in out if p.endswith(".py")}
    assert len(olds) == 103                                  # 96 at aa7dd88 + 7 of ec535f8 (ADR-0033 sync point)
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


def test_delta_modules_are_ported_or_pending():
    """ADR-0033: a module born after the baseline is in DELTA_TABLE with its ADR; once its file exists here it leaves
    DELTA_PENDING (and a pending one has no file yet: the list stays true)."""
    for old in set(layout.MODULES) - set(layout.BASELINE_MODULES):
        exists = (ROOT / (layout.MODULES[old].replace(".", "/") + ".py")).is_file()
        assert exists != (old in layout.DELTA_PENDING), f"{old}: {'ported — drop it from' if exists else 'missing, add to'} DELTA_PENDING"
    assert layout.DELTA_PENDING <= set(layout.MODULES)


def test_delta_pending_rows_are_the_rows_with_no_target():
    """ADR-0033: an EP / TK / UI / CLI row of the inventory with no Đích is a delta row not ported yet — listed in
    DELTA_PENDING_ROWS (the tests walking the inventory skip it); once it has a Đích it leaves the list."""
    sys.path.insert(0, str(ROOT / "tools"))
    from parity import check as parity
    rows = parity.rows((ROOT / "docs/port/BASELINE-INVENTORY.md").read_text(encoding="utf-8"))
    empty = {r["id"] for r in rows if re.match(r"(EP|TK|UI|CLI)-", r["id"]) and not r["target"]}
    assert empty == layout.DELTA_PENDING_ROWS
