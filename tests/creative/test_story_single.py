"""📖 Truyện ngắn hư cấu as a single video (brief.mode story, ADR-0043): research writes the story, the later stages tell
it like a story episode — but whole, no earlier episodes, no cliffhanger."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from libs.contracts import series as contract
from libs.contracts.schemas import validate
from services.creative import series, story

ROOT = Path(__file__).resolve().parents[2]


def _stage(name: str) -> dict:
    stages = yaml.safe_load((ROOT / "pipelines" / "shorts-viral.yaml").read_text(encoding="utf-8"))["stages"]
    return next(s for s in stages if s["name"] == name)


@pytest.fixture
def jobs(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    for jid, extra in (("0001", {"mode": "story"}), ("0002", {}), ("0003", {"mode": "story"})):
        (tmp_path / jid).mkdir()
        (tmp_path / jid / "brief.json").write_text(json.dumps({"topic": "Chàng shipper giao nhầm bánh cưới", **extra}), encoding="utf-8")
    # 0003: an episode of a story series — the series decides, its research is written by the studio
    (tmp_path / "0003" / "series_episode.json").write_text(json.dumps({"mode": "story", "n": 1, "total": 3}), encoding="utf-8")
    return tmp_path


def test_a_single_story_video_is_a_story_job(jobs):
    assert contract.is_story_job("0001") and contract.is_single_story("0001")
    assert not contract.is_story_job("0002") and not contract.is_single_story("0002")
    assert contract.is_story_job("0003") and not contract.is_single_story("0003")


def test_research_writes_the_story_only_for_a_single_story_video(jobs):
    research, script = _stage("research"), _stage("script")
    assert story.stage_spec("0001", research)["skill"] == "skills/directors/story_single.md"
    assert story.stage_spec("0002", research)["skill"] == "skills/directors/research.md"
    assert story.stage_spec("0003", research)["skill"] == "skills/directors/research.md"      # episode: from the series plan
    assert story.stage_spec("0001", script)["skill"] == "skills/directors/story_script.md"
    assert story.stage_spec("0002", script)["skill"] == "skills/directors/script.md"
    assert (ROOT / "skills" / "directors" / "story_single.md").is_file()


def test_prompt_block_of_a_single_story_tells_it_whole(jobs):
    sc = series.prompt_block("0001", "script")
    assert sc.startswith("# TRUYỆN NGẮN") and "Video lẻ: kể tới kết truyện" in sc and "KHÔNG cliffhanger" in sc
    assert "previously" not in sc and "TẬP CUỐI" not in sc and "PHẦN" not in sc
    assert "KHÔNG tìm nguồn" in series.prompt_block("0001", "research")
    assert "fact_ids = []" in series.prompt_block("0001", "proposal")
    assert "Truyện hư cấu, nhân vật không có thật." in series.prompt_block("0001", "package")
    assert series.prompt_block("0001", "assets") == ""
    assert series.prompt_block("0002", "script") == ""                                       # a knowledge video


def test_the_research_brief_of_a_single_story_is_valid():
    validate("research_brief", {
        "topic": "Chàng shipper giao nhầm bánh cưới", "researched_at": "2026-12-07", "facts": [], "avoid": [],
        "angles": [{"id": f"a{i}", "title": "Cách kể", "hook": "Chiếc bánh cưới rơi xuống bậc thềm.", "fact_ids": []} for i in (1, 2, 3)],
        "story": {"series": "Bánh cưới giao nhầm", "logline": "Tùng giao nhầm bánh cưới…", "ending": "Hai người thành bạn.",
                  "characters": [{"name": "Tùng", "role": "shipper", "look": "a 24-year-old Vietnamese man, round face, messy short black hair"},
                                 {"name": "Vy", "role": "tiểu thư", "look": "a 23-year-old Vietnamese woman, oval face, long straight black hair"}],
                  "beats": ["Tùng giao bánh", "Bánh bị nhầm", "Vy phát hiện", "Hai người chữa cháy"]}})


def test_the_example_of_the_skill_is_a_valid_story_research_brief():
    """skills/directors/story_single.md shows a small model the exact format: its example must pass the schema, keep the
    beat rules it teaches (beat 1 happening, a clue before the twist, the last beat = the ending) and the outline check."""
    import re
    text = (ROOT / "skills" / "directors" / "story_single.md").read_text(encoding="utf-8")
    raw = re.search(r"```json\n(.*?)\n```", text, re.S).group(1).replace("<ngày hôm nay>", "2026-12-07")
    data = json.loads(raw)
    validate("research_brief", data)
    s = data["story"]
    assert 4 <= len(s["beats"]) <= 7 and len(s["characters"]) >= 2 and s["ending"]
    assert all(len(c["look"].split()) >= 12 and "muốn" in c["want"] and "sợ" in c["want"] for c in s["characters"])
    assert "nhẫn" in s["beats"][2] and "nhẫn" in s["beats"][-2]           # the clue comes back in the twist
    assert [a["id"] for a in data["angles"]] == ["a1", "a2", "a3"] and all(a["title"] and a["hook"] for a in data["angles"])
    assert story.outline_advice("Nhân vật:\n- Tùng: shipper\n- Vy: cô dâu", s) == []


def test_the_example_of_the_series_skill_passes_the_plan_review():
    """skills/directors/series_story.md (STATIC_OWN): its 3-episode example must pass the studio's own plan review (story
    bible schema, beats, cliffhangers, last episode open) with no blocking issue, and keep the clue → twist it teaches."""
    import re
    text = (ROOT / "skills" / "directors" / "series_story.md").read_text(encoding="utf-8")
    plan = json.loads(re.search(r"```json\n(.*?)\n```", text, re.S).group(1))
    qa = series.review(plan, 3, "story", "Nhân vật:\n- Tùng: bán bánh mì\n- Vy: tiểu thư\n- Bà Phạm: mẹ Vy")
    assert qa["issues"] == [] and qa["passed"], qa
    eps = plan["episodes"]
    assert "nhẫn" in eps[0]["beats"][2] and "nhẫn" in eps[1]["beats"][-1] and eps[-1]["open_loop"] == ""
    assert "làm lành" in eps[-1]["beats"][-1] and "làm lành" in plan["story"]["ending"]   # the last episode tells the ending
    assert all("sợ" in c["want"] for c in plan["story"]["characters"])
    assert {e["angle"].split(",")[0] for e in eps} == {"hook cảm xúc", "hook xung đột", "hook bí ẩn"}


def test_both_story_skills_tell_the_whole_story_with_an_ending():
    """Owner 2026-12-07: the single story and the story series both tell a whole story and end it — no part 2, no
    'the rest in the comments' (docs/prompts/story_en.md ends on a cliffhanger; the studio does not)."""
    for name in ("story_single.md", "series_story.md"):
        text = (ROOT / "skills" / "directors" / name).read_text(encoding="utf-8")
        assert "**Kể trọn và có kết — bắt buộc:**" in text and "- [ ] **Kể trọn:**" in text, name
        assert "không \"phần 2\"" in text and "xem tiếp ở bình luận" in text, name
