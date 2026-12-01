"""Long single story (ADR-0050 §6): at most min(40, ceil(duration / 18)) new AI pictures; other scenes show an earlier
picture again with same_image_as (scene_plan QA in services/creative/local_agent.py, prompt lines in story.py)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from services.creative import local_agent, story

PROMPT = "a young courier in a yellow raincoat running through a flooded alley at night, low angle, neon reflections, cinematic"


def _ai(sid: str, **kw) -> dict:
    return {"id": sid, "section_id": "b1", "start_s": 0, "end_s": 6, "visual_type": "ai_image", "description": "x", **kw}


def _card(sid: str) -> dict:
    return {"id": sid, "section_id": "b1", "start_s": 0, "end_s": 3, "visual_type": "text_card", "description": "Chương"}


@pytest.fixture
def make(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))

    def _make(jid: str, brief: dict, scenes: list[dict] | None = None) -> str:
        (tmp_path / jid).mkdir()
        (tmp_path / jid / "brief.json").write_text(json.dumps({"topic": "Người giao hàng lúc nửa đêm", **brief}), encoding="utf-8")
        if scenes is not None:
            (tmp_path / jid / "scene_plan.json").write_text(json.dumps({"scenes": scenes}), encoding="utf-8")
        return jid
    return _make


def test_long_image_cap():
    assert story.long_image_cap(181) == 11
    assert story.long_image_cap(200) == 12
    assert story.long_image_cap(600) == 34
    assert story.long_image_cap(720) == 40 and story.long_image_cap(2000) == 40


def test_only_a_single_story_over_180_s_is_long(make):
    assert story.is_long_story(make("0001", {"mode": "story", "duration_s": 600}))
    assert not story.is_long_story(make("0002", {"mode": "story", "duration_s": 180}))
    assert not story.is_long_story(make("0003", {"duration_s": 600}))
    assert story.long_scene_lines("0002") == [] and story.long_scene_lines("0003") == []
    text = "\n".join(story.long_scene_lines("0001"))
    assert "tối đa 34 ảnh AI" in text and "same_image_as" in text and "zoom_in" in text


def test_too_many_new_pictures_is_blocked(make):
    jid = make("0001", {"mode": "story", "duration_s": 200}, [_ai(f"s{i:02d}", prompt=PROMPT) for i in range(1, 14)])
    issues = local_agent.scene_plan_issues(jid)
    assert "Truyện dài: tối đa 12 ảnh AI mới (đang có 13) — cảnh khác dùng lại ảnh bằng same_image_as" in issues


def test_reused_pictures_pass_and_count_as_ai_image(make):
    scenes = [_card("s01")]
    for i in range(2, 26):                                   # 8 pictures, each shown in 3 scenes (no prompt needed)
        scenes.append(_ai(f"s{i:02d}", prompt=PROMPT) if i % 3 == 2 else _ai(f"s{i:02d}", same_image_as=f"s{i - (i + 1) % 3:02d}"))
    jid = make("0001", {"mode": "story", "duration_s": 200}, scenes)
    assert local_agent.reused_images(scenes)[1] == []
    assert local_agent.scene_plan_issues(jid) == []


def test_same_image_as_must_point_to_an_earlier_picture_of_its_own(make):
    scenes = [_ai("s01", prompt=PROMPT, same_image_as="s02"),    # later scene
              _ai("s02", prompt=PROMPT),
              _ai("s03", same_image_as="s02"),
              _ai("s04", same_image_as="s03"),                   # a copy of a copy
              _card("s05"),
              _ai("s06", prompt=PROMPT, same_image_as="s05")]    # a text card
    jid = make("0001", {"mode": "story", "duration_s": 200}, scenes)
    ok, bad = local_agent.reused_images(scenes)
    assert ok == {"s03"} and bad == ["s01 → s02", "s04 → s03", "s06 → s05"]
    issues = local_agent.scene_plan_issues(jid)
    assert any(x.startswith("same_image_as phải trỏ tới") and "s04 → s03" in x for x in issues)
    assert any("s04" in x for x in issues if x.startswith("Cảnh ai_image thiếu prompt"))   # broken link: drawn → needs a prompt


def test_a_short_video_has_no_cap(make):
    jid = make("0001", {"mode": "story", "duration_s": 60}, [_ai(f"s{i:02d}", prompt=PROMPT) for i in range(1, 16)])
    assert not any(x.startswith("Truyện dài") for x in local_agent.scene_plan_issues(jid))
