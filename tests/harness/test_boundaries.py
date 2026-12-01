"""Service boundaries (AGENTS.md rule 6, PLAN G3.1–3.2): the baseline of cross-service imports only shrinks."""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from arch import boundaries  # noqa: E402

# Cross-service imports copied 1:1 from AI-film-studio in G2. Lower this number in the PR that cuts imports (G3.2);
# never raise it. Target: 0 (then the ignore list is empty and rule 6 holds without exceptions).
# 172 after G2 · 159 G3.2a1 (checkpoint, pipeline, releases, versions, series) · 155 a2 (channels)
# · 145 b1 (shared kernel script_timing + line_messages, contracts commands / studio_config / notify.LineSender)
# · 128 b2 (port qa + contracts captions) · 117 b3 (port catalog, contracts music_library, kernel channel_rules)
# · 103 c1 (port media, kernel timecode, contracts job_media / music_licence / beats / drafts)
# · 89 c2 (port publish for the orchestrator's publish sagas + task whitelist, contracts publishing)
# · 71 d1 (port orchestrator: checkpoint / invalidate / versions / releases writes, GPU lock, Claude CLI; reads in libs)
# · 62 = the same 71 without the 9 of the composition root (ADR-0019), counted apart from now on
# · 43 d2 (ports creative + edge, kernel media_urls, contracts routes / engines / series lock); left: bff (step e)
# · 0 e1 (bff through ports + new ports beat / bff, contracts runtime / tasks / characters, errors in contracts)
BASELINE_MAX = 0


def ignored() -> list[str]:
    text = boundaries.CONFIG.read_text(encoding="utf-8")
    block = text.split("ignore_imports =", 1)[1].split("\n[", 1)[0]
    return [ln.strip() for ln in block.splitlines() if "->" in ln and not ln.strip().startswith("#")]


def baseline() -> list[str]:
    return [p for p in ignored() if not p.startswith(boundaries.COMPOSITION_ROOT + " ")]


def test_baseline_never_grows():
    assert len(baseline()) <= BASELINE_MAX, "a new cross-service import: go through a port (ADR-0018), do not extend the baseline"


def test_config_lists_exactly_the_imports_in_the_code():
    """import-linter fails on stale ignores; this also catches a new cross import hidden by regenerating the file."""
    in_code = {f"{a} -> {b}" for a, b in boundaries.cross_imports()}
    assert set(ignored()) == in_code
    assert len([p for p in in_code if not p.startswith(boundaries.COMPOSITION_ROOT + " ")]) <= BASELINE_MAX


def test_composition_root_wires_only_what_adr_0019_lists():
    """ADR-0019: services/edge/app.py may import several services — only these nine, until G5."""
    root = {b for a, b in boundaries.cross_imports() if a == boundaries.COMPOSITION_ROOT}
    assert root <= boundaries.COMPOSITION_TARGETS, sorted(root - boundaries.COMPOSITION_TARGETS)


def test_every_service_is_in_the_independence_contract():
    mods = re.findall(r"^    (services\.\w+)$", boundaries.CONFIG.read_text(encoding="utf-8"), re.M)
    assert sorted(set(mods)) == boundaries.services() and len(boundaries.services()) == 10
