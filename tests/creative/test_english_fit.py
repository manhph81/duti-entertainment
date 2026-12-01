"""ADR-0049: the length fit of an English script counts English words at tts.en.words_per_s, and asks for English."""
from __future__ import annotations

import json
from pathlib import Path

from services.creative import local_agent


def _job(tmp_path: Path, monkeypatch, language: str) -> None:
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    j = tmp_path / "0001"
    j.mkdir(exist_ok=True)
    (j / "brief.json").write_text(json.dumps({"topic": "The wrong wedding cake", "audience": "adults", "duration_s": 60,
                                              "language": language, "mode": "story"}), encoding="utf-8")
    secs = [{"id": "hook", "kind": "hook", "start_s": 0, "end_s": 1, "narration": "The cake fell."},
            *[{"id": f"v{i}", "kind": "value", "start_s": 0, "end_s": 1, "narration": "She looked at me."} for i in range(6)],
            {"id": "cta", "kind": "cta", "start_s": 0, "end_s": 1, "narration": "Follow for more."}]
    (j / "script.json").write_text(json.dumps({"title": "x", "duration_s": 60, "sections": secs}), encoding="utf-8")


def test_an_english_script_is_fitted_in_words(tmp_path, monkeypatch):
    _job(tmp_path, monkeypatch, "en")
    brief, _r, rate, *_ = local_agent._fit_limits("0001")
    assert rate == 2.5
    st = local_agent.fit_start("0001")
    assert not st["done"] and "từ, cần" in st["say"][0] and "âm tiết" not in st["say"][0]
    st = local_agent.fit_next("0001", st)
    assert "TIẾNG ANH" in st["prompt"] and "TikTok tiếng Việt" not in st["prompt"]


def test_a_vietnamese_script_is_still_fitted_in_syllables(tmp_path, monkeypatch):
    _job(tmp_path, monkeypatch, "vi")
    assert local_agent._fit_limits("0001")[2] == 4.75
    st = local_agent.fit_next("0001", local_agent.fit_start("0001"))
    assert "âm tiết" in st["say"][0] and "TikTok tiếng Việt" in st["prompt"]
