"""A long single story (ADR-0050): chapters in research, the script written one chapter at a time, chapter checks."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from libs.contracts.engines import ClaudeResult
from libs.contracts.schemas import validate
from services.creative import chapters, series, story

ROOT = Path(__file__).resolve().parents[2]


def _stage(name: str) -> dict:
    stages = yaml.safe_load((ROOT / "pipelines" / "shorts-viral.yaml").read_text(encoding="utf-8"))["stages"]
    return next(s for s in stages if s["name"] == name)


CHAPTERS = [
    {"title": "Chiếc bánh rơi", "beats": ["Tùng làm rơi bánh cưới", "Vy thấy chiếc nhẫn trong kem", "Bà Phạm tái mặt"],
     "question": "Vì sao bà Phạm giấu chiếc nhẫn?"},
    {"title": "Bí mật", "beats": ["Tùng đi tìm tiệm bánh", "Vy hỏi mẹ", "Bà Phạm im lặng"], "question": "Chủ tiệm bánh là ai?"},
    {"title": "Kết", "beats": ["Chủ tiệm là cha ruột của Vy", "Cả nhà làm lành"], "question": "còn sót"},
]


@pytest.fixture
def job(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    for jid, dur, mode in (("0001", 600, "story"), ("0002", 120, "story"), ("0003", 600, "facts")):
        (tmp_path / jid).mkdir()
        (tmp_path / jid / "brief.json").write_text(json.dumps({
            "topic": "Chàng shipper giao nhầm bánh cưới", "audience": "Gen Z", "duration_s": dur, "language": "vi",
            "platforms": ["shorts"], "goal": "follow", "mode": mode}), encoding="utf-8")
    rb = {"topic": "Chàng shipper giao nhầm bánh cưới", "researched_at": "2026-12-07", "facts": [], "avoid": [],
          "angles": [{"id": f"a{i}", "title": "Góc", "hook": "Chiếc bánh rơi.", "fact_ids": []} for i in (1, 2, 3)],
          "story": {"series": "Bánh cưới giao nhầm", "logline": "Tùng giao nhầm bánh cưới…", "ending": "Cả nhà làm lành.",
                    "characters": [{"name": "Tùng", "role": "shipper", "look": "a 24-year-old Vietnamese man, round face"},
                                   {"name": "Vy", "role": "cô dâu", "look": "a 23-year-old Vietnamese woman, oval face"}],
                    "beats": ["Tùng làm rơi bánh cưới"], "chapters": json.loads(json.dumps(CHAPTERS))}}
    (tmp_path / "0001" / "research_brief.json").write_text(json.dumps(rb, ensure_ascii=False), encoding="utf-8")
    return tmp_path


def test_only_a_single_story_over_three_minutes_is_long(job):
    assert chapters.is_long("0001") and not chapters.is_long("0002") and not chapters.is_long("0003")
    assert [chapters.plan_size(d)[0] for d in (240, 480, 600, 720)] == [3, 4, 5, 6]
    assert chapters.count("0001") == 3 and chapters.count("0002") == 0
    assert chapters.seconds("0001") == [225.0, 225.0, 150.0]                 # by beats: 3 · 3 · 2 of 600 s


def test_research_chapters_are_checked_and_fixed_in_place(job):
    issues = chapters.research_issues("0001")
    assert any("cần 5 chương (đang có 3)" in i for i in issues)               # 600 s wants 5 chapters
    rb = json.loads((job / "0001" / "research_brief.json").read_text(encoding="utf-8"))
    assert rb["story"]["beats"] == [b for c in CHAPTERS for b in c["beats"]]   # beats rebuilt from the chapters
    assert rb["story"]["chapters"][-1]["question"] == ""                      # the last chapter asks nothing
    validate("research_brief", rb)
    assert any("15–20 beat" in i for i in issues)                             # 600 s wants 15–20 beats
    assert series.outline_issues("0001") == issues                            # the runner's research check sees them
    assert chapters.research_issues("0002") == [] and chapters.research_issues("0003") == []
    rb["story"].pop("chapters")
    (job / "0001" / "research_brief.json").write_text(json.dumps(rb, ensure_ascii=False), encoding="utf-8")
    assert "chapters bắt buộc" in chapters.research_issues("0001")[0]


def test_prompts_of_a_long_story_speak_of_chapters(job):
    research = "\n".join(story.single_prompt_lines("0001", "research"))
    assert "TRUYỆN DÀI 600s" in research and "story.chapters" in research and "bỏ qua giới hạn 4–7 beat" in research
    assert "\"chapter\"" in "\n".join(story.single_prompt_lines("0001", "script"))
    assert "text_card" in "\n".join(story.single_prompt_lines("0001", "scene_plan"))
    assert "TRUYỆN DÀI" not in "\n".join(story.single_prompt_lines("0002", "script"))


def _part(i: int, n: int) -> dict:
    secs = [{"id": f"{j:02d}", "kind": "value", "start_s": 0, "end_s": 1, "narration": f"Chương {i} đoạn {j}."} for j in (1, 2)]
    if i == 1:
        secs[0]["kind"] = "hook"
    if i == n:
        secs += [{"id": "ol", "kind": "open_loop", "start_s": 0, "end_s": 1, "narration": "Dư âm."},
                 {"id": "cta", "kind": "cta", "start_s": 0, "end_s": 1, "narration": "Follow kênh."}]
    else:
        secs[-1]["curiosity_beat"] = True
    return {"title": f"Phần {i}", "duration_s": 100, "sections": secs, **({"hook_options": [{"text": "Bánh rơi."}]} if i == 1 else {})}


def test_chapter_prompt_has_its_own_budget_and_what_came_before(job):
    p = chapters.prompt("0001", _stage("script"), 1, [_part(1, 3)])
    assert "# VIẾT CHƯƠNG 2/3" in p and "Chủ tiệm bánh là ai?" in p and "Tùng đi tìm tiệm bánh" in p
    assert "video 225s" in p and "video 600s" not in p                       # the chapter's syllable budget, not the video's
    assert "Đã kể" in p and "Chương 1 đoạn 2." in p                          # the chapter before, to go on from it
    assert "KHÔNG hook" in p and "c2-01" in p
    assert "Cả nhà làm lành." in chapters.prompt("0001", _stage("script"), 2, [_part(1, 3), _part(2, 3)])


def test_chapters_merge_into_one_valid_script(job):
    parts = [_part(i, 3) for i in (1, 2, 3)]
    text = chapters.answer("0001", parts)
    part, problems = chapters.parse("0001", _stage("script"), text)
    assert problems == [] and part is not None
    assert [s["chapter"] for s in part["sections"]] == [1, 1, 2, 2, 3, 3, 3, 3]
    assert [s["id"] for s in part["sections"]][:3] == ["c1-01", "c1-02", "c2-01"]
    assert part["hook_options"] == [{"text": "Bánh rơi."}] and part["duration_s"] == 600
    validate("script", part)
    assert chapters.script_issues("0001", part) == []
    assert series.script_issues("0001", part) == []
    bad = json.loads(json.dumps(part))
    bad["sections"][1]["curiosity_beat"] = False
    bad["sections"][2]["kind"] = "hook"
    issues = chapters.script_issues("0001", bad)
    assert any("chương 1" in i for i in issues) and any("đúng 1 section hook" in i for i in issues)
    assert chapters.parse("0001", _stage("script"), "xin lỗi")[0] is None


def test_runner_writes_a_long_script_one_chapter_at_a_time(job, monkeypatch):
    from services.notify import line_api
    from services.orchestrator.runner import Runner
    from services.orchestrator.store import Store
    prompts: list[str] = []

    def fake_local(prompt: str, _t: int) -> ClaudeResult:
        prompts.append(prompt)
        i = int(prompt.split("# VIẾT CHƯƠNG ")[1].split("/")[0])
        if i == 2 and sum("# VIẾT CHƯƠNG 2/" in p for p in prompts) == 1:
            return ClaudeResult(True, "tôi chưa viết được")                    # unreadable → that chapter is asked again
        return ClaudeResult(True, f"<<<FILE script.json>>>\n{json.dumps(_part(i, 3), ensure_ascii=False)}\n<<<END>>>")

    r = Runner(Store(job / "studio.db"), line_api.LineClient(None), "https://x", "k",
               claude=lambda p, t: pytest.fail("claude -p must not be called"), script=lambda a, l: 0, local=fake_local)
    out = r._script_by_chapter("0001", _stage("script"), None, None, api=False)
    assert out.ok and len(prompts) == 4 and "Thiếu khối <<<FILE script.json>>>" in prompts[2]
    merged, problems = chapters.parse("0001", _stage("script"), out.text)
    assert problems == [] and len(merged["sections"]) == 8
    assert (job / "0001" / "line" / "local_script_ch3.log").is_file()

    def broke(_p: str, _t: int) -> ClaudeResult:
        return ClaudeResult(False, "hết quota", quota=True)
    r.local = broke
    assert r._script_by_chapter("0001", _stage("script"), None, None, api=False).quota


def test_a_long_story_may_have_more_than_100_scenes():
    """Job 0054 (12 minutes, ~111 sections): scene ids run past s99 — s100…s999 are valid, s1000 / s1 are not."""
    import re

    schema = json.loads((Path(__file__).resolve().parents[2] / "schemas" / "scene_plan.schema.json").read_text(encoding="utf-8"))
    sc = schema["properties"]["scenes"]["items"]["properties"]
    assert sc["id"]["pattern"] == sc["same_image_as"]["pattern"] == "^s[0-9]{2,3}$"
    for good in ("s00", "s99", "s100", "s111", "s999"):
        assert re.match(sc["id"]["pattern"], good), good
    for bad in ("s1", "s1000", "S100", "s10a"):
        assert not re.match(sc["id"]["pattern"], bad), bad
