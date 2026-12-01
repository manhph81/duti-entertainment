"""ADR-0049: section times of an English video come from words at tts.en.words_per_s (job fill / step edits);
a Vietnamese job keeps syllables at tts.syllables_per_s. job new --language en writes brief.language."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from libs.common.script_timing import count_syllables, count_words
from libs.contracts.studio_config import speaking_rate
from libs.platform import PROJECT_ROOT
from services.orchestrator import job as jobcli

SCRIPT = PROJECT_ROOT / "tests" / "golden" / "0001" / "script.json"


@pytest.mark.skipif(not SCRIPT.is_file(), reason="needs job 0001 (make port-fixtures)")
def test_fill_counts_english_words(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    script = json.loads(SCRIPT.read_text(encoding="utf-8"))
    vi, _, _ = jobcli.compute_fill(script, None)
    en, _, _ = jobcli.compute_fill(script, None, language="en")
    first = script["sections"][0]["narration"]
    assert vi["sections"][0]["end_s"] == round(count_syllables(first) / speaking_rate(), 2)
    assert en["sections"][0]["end_s"] == round(count_words(first) / speaking_rate(language="en"), 2)
    assert en["duration_s"] > vi["duration_s"]
    (tmp_path / "0005").mkdir()
    (tmp_path / "0005" / "brief.json").write_text(json.dumps({"language": "en"}), encoding="utf-8")
    assert jobcli.job_language("0005") == "en" and jobcli.job_language("0006") == "vi"


def test_new_job_writes_the_language(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    base = {"topic": "The wrong cake", "audience": "US adults 18-35", "duration": 60, "goal": None, "mode": "story"}
    for jid, extra, want in (("0001", {"language": "en"}, "en"), ("0002", {}, "vi")):
        jobcli.cmd_new(type("A", (), {"id": jid, **base, **extra})())
        assert json.loads((tmp_path / jid / "brief.json").read_text(encoding="utf-8"))["language"] == want
