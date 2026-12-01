"""ADR-0049: the "NGÔN NGỮ ĐẦU RA: ENGLISH" prompt block of an English story video, and the script budget / QA hints
in English words (tts.en.words_per_s) — a Vietnamese job's prompts are unchanged."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from libs.common.script_timing import count_words
from services.creative import language, local_agent, series


@pytest.fixture
def jobs(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    for jid, extra in (("0001", {"mode": "story", "language": "en"}), ("0002", {"mode": "story"}), ("0003", {"language": "xx"})):
        (tmp_path / jid).mkdir()
        (tmp_path / jid / "brief.json").write_text(json.dumps({"topic": "The wrong wedding cake", "duration_s": 60, **extra}),
                                                   encoding="utf-8")
    return tmp_path


def test_language_of_a_job(jobs):
    assert language.of("0001") == "en"
    assert language.of("0002") == language.of("0003") == language.of("0404") == "vi"     # none / unknown / no brief


def test_english_block_on_every_creative_step_of_an_english_job(jobs):
    for stage in language.STAGES:
        lines = language.prompt_lines("0001", stage)
        assert lines[0] == "# NGÔN NGỮ ĐẦU RA: ENGLISH", stage
        text = "\n".join(lines)
        assert "tiếng Anh tự nhiên" in text and "Tên nhân vật giữ đúng" in text and "line/<stage>.txt" in text
    assert "TỪ tiếng Anh" in "\n".join(language.prompt_lines("0001", "script"))
    package = "\n".join(language.prompt_lines("0001", "package"))
    assert language.EN_FICTION_LINE in package and "#shortstory" in package
    assert language.prompt_lines("0001", "assets") == [] and language.prompt_lines("0001", "compose") == []
    for stage in language.STAGES:                                    # a Vietnamese job: nothing added
        assert language.prompt_lines("0002", stage) == [] and language.prompt_lines("0003", stage) == []


def test_series_prompt_block_carries_the_english_block_for_a_single_story(jobs):
    assert "NGÔN NGỮ ĐẦU RA: ENGLISH" in series.prompt_block("0001", "script")
    assert "NGÔN NGỮ ĐẦU RA" not in series.prompt_block("0002", "script")


def test_script_budget_and_hints_in_english_words():
    vi = {"duration_s": 60, "mode": "story"}
    en = {**vi, "language": "en"}
    b = local_agent.script_budget(en, story=True)
    assert b.startswith("NGÂN SÁCH TỪ (video tiếng Anh") and "2.5 từ/giây" in b and "âm tiết" not in b
    assert "TỔNG narration phải 130–160 từ (mục tiêu 145)" in b                       # (60 s ± 10 % − 8 gaps × 0.25 s) × 2.5
    assert local_agent.script_budget(vi, story=True).startswith("NGÂN SÁCH ÂM TIẾT (1 âm tiết = 1 từ")
    secs = [{"id": "hook", "kind": "hook", "narration": "Đức stared at the cake. It wasn't his."},
            {"id": "v1", "kind": "value", "narration": "The bride's mother smiled.", "curiosity_beat": True},
            {"id": "cta", "kind": "cta", "narration": "Follow for more."}]
    hints = local_agent.script_hints({"sections": secs}, {**en, "duration_s": 20}, story=True)
    total = sum(count_words(s["narration"]) for s in secs)
    assert hints[0] == f"Đếm từ: hook=8, v1=4, cta=3 → TỔNG {total} (cần 44–54)"
    assert hints[1].startswith("THIẾU ~34 từ:")
    assert local_agent.script_hints({"sections": secs}, {**vi, "duration_s": 20}, story=True)[0].startswith("Đếm âm tiết:")


def test_an_english_cartoon_and_its_lesson_get_english_prompts(tmp_path: Path, monkeypatch):
    """ADR-0062: an English cartoon — the block on animation_plan too (words drawn on cards), a lesson teaches English
    letters / counting, and the dialogue budget is in English words."""
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    for jid, extra in (("0010", {"language": "en", "mode": "lesson", "lesson_kind": "letters"}),
                       ("0011", {"mode": "lesson", "lesson_kind": "letters"})):
        (tmp_path / jid).mkdir()
        (tmp_path / jid / "brief.json").write_text(json.dumps({"topic": "ABC", "duration_s": 60, "pipeline": "animation",
                                                               "cast": ["niblet", "biscuit"], **extra}), encoding="utf-8")
    plan = "\n".join(language.prompt_lines("0010", "animation_plan"))
    assert "thẻ chữ" in plan and "subtitle_text tiếng Anh" in plan
    script = "\n".join(language.prompt_lines("0010", "script"))
    assert "CHỮ CÁI TIẾNG ANH" in script and "A is for apple" in script
    assert "CHỮ CÁI TIẾNG ANH" not in "\n".join(language.prompt_lines("0010", "package"))
    assert language.prompt_lines("0011", "animation_plan") == [] and language.prompt_lines("0011", "script") == []
    brief = {"duration_s": 60, "pipeline": "animation", "cast": ["niblet", "biscuit"], "mode": "facts"}
    en = local_agent.dialogue_budget({**brief, "language": "en"})
    assert en.startswith("NGÂN SÁCH TỪ (hoạt hình hội thoại tiếng Anh") and "âm tiết" not in en and "Really?!" in en
    assert local_agent.dialogue_budget(brief).startswith("NGÂN SÁCH ÂM TIẾT (hoạt hình hội thoại")
