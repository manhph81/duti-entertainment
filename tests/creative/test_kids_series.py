"""A cartoon series for children (ADR-0053 K6): a series takes all 4 kinds — story uses the story bible, lesson is a course of
N lessons in a row (letters A → E), values is a sourced series of safety rules. Each episode runs its kind's steps + QA."""

import json
from pathlib import Path

import pytest

from libs.contracts.schemas import validate
from services.creative import series

CAST = ["niblet", "biscuit"]


def course(n=3):
    items = [["A", "Ă", "Â"], ["B", "C"], ["D", "Đ"], ["E", "Ê"], ["G", "H"]]
    return {"title": "Bé học chữ cái", "hashtag": "#behocchucai",
            "episodes": [{"n": i + 1, "title": f"Bài {i + 1}: chữ {' '.join(items[i])}", "question": f"Bé đọc được chữ {items[i][0]}",
                          "angle": "đi tìm chữ trong vườn", "lesson": {"goal": f"Bé đọc và chỉ được chữ {', '.join(items[i])}",
                                                                       "items": items[i]},
                          "fact_ids": [], "recap": "" if i == 0 else "ôn bài trước",
                          "open_loop": "" if i == n - 1 else f"Bé đọc được chữ {items[i + 1][0]}"}
                         for i in range(n)]}


def _lesson_series(tmp_path, monkeypatch, kind="letters", **kw):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    st = series.check_settings({"episodes": 3, "pipeline": "animation", "cast": CAST, "mode": "lesson", "lesson_kind": kind, **kw})
    return series.create("Bé học chữ cái A đến E", st)


def test_settings_take_the_four_kinds_for_a_cartoon_and_two_for_a_plain_series(tmp_path, monkeypatch, puppet_lib):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    for mode in ("facts", "story", "values"):
        assert series.check_settings({"episodes": 3, "pipeline": "animation", "cast": CAST, "mode": mode})["mode"] == mode
    st = series.check_settings({"episodes": 3, "pipeline": "animation", "cast": CAST, "mode": "lesson", "lesson_kind": "math"})
    assert st["lesson_kind"] == "math" and st["audience"] == "trẻ 3–8 tuổi và bố mẹ"          # for children by default
    typed = series.check_settings({"episodes": 3, "pipeline": "animation", "cast": CAST, "mode": "values", "audience": "bé mẫu giáo"})
    assert typed["audience"] == "bé mẫu giáo" and "lesson_kind" not in typed
    with pytest.raises(ValueError, match="dạy học / đạo đức chỉ có ở hoạt hình"):
        series.check_settings({"episodes": 3, "mode": "lesson", "lesson_kind": "letters"})
    with pytest.raises(ValueError):
        series.check_settings({"episodes": 3, "pipeline": "animation", "cast": CAST, "mode": "lesson"})      # which group?
    assert series.check_settings({"episodes": 3})["mode"] == "facts"                                      # unchanged


def test_a_lesson_course_plan_has_no_pool_and_its_sums_must_be_right(tmp_path, monkeypatch, puppet_lib):
    s = _lesson_series(tmp_path, monkeypatch)
    prompt = series.prompt(s["id"])
    assert "HOẠT HÌNH RỐI 2D CHO TRẺ EM" in prompt and "chữ cái" in prompt and "GIÁO TRÌNH" in prompt
    assert "series_kids.md" in prompt and "Niblet (`niblet`)" in prompt and "research.facts" not in prompt
    ok = series.review(course(), 3, "lesson")
    assert ok["passed"], ok
    bad = course()
    bad["episodes"][1]["lesson"]["items"] = []
    bad["episodes"][2]["fact_ids"] = ["f01"]
    r = series.review(bad, 3, "lesson")
    assert not r["passed"] and any("Tập 2" in i for i in r["issues"]) and any("Tập 3" in i for i in r["issues"])
    sums = course()
    sums["episodes"][0]["lesson"]["items"] = ["2 + 2 = 5"]
    assert any("2 + 2" in i for i in series.review(sums, 3, "lesson")["issues"])
    again = course()
    again["episodes"][2]["lesson"]["items"] = ["A", "D"]                                            # A taught in lesson 1
    assert any("A" in w for w in series.review(again, 3, "lesson")["warnings"])
    # S13 (2026-12-09): an item over the schema's 40 characters was cut silently ("chim cánh cụt hoàng đế (to nhất, sống ở ")
    # and the episode's script had to say the cut words — the plan QA asks for a short name instead
    long = course()
    long["episodes"][1]["lesson"]["items"] = ["chim cánh cụt hoàng đế (to nhất, sống ở Nam Cực)", "chim cánh cụt vua"]
    r = series.review(long, 3, "lesson")
    assert not r["passed"] and any("Tập 2" in i and "≤ 40 ký tự" in i and "(48)" in i for i in r["issues"]), r["issues"]
    long["episodes"][1]["lesson"]["items"][0] = "chim cánh cụt hoàng đế"
    assert series.review(long, 3, "lesson")["passed"]
    out = series.apply(s["id"], course(), approve=True)
    assert out["episodes"][1]["lesson"] == {"goal": "Bé đọc và chỉ được chữ B, C", "items": ["B", "C"]}
    assert not (tmp_path / "_series" / s["id"] / series.POOL).exists()
    validate("series", series.load(s["id"]))


def test_each_lesson_runs_its_kind_with_a_research_brief_from_the_course(tmp_path: Path, monkeypatch, puppet_lib):
    from services.notify import line_api
    from services.creative import story
    from services.orchestrator import checkpoint, series_run
    from services.orchestrator.runner import ClaudeResult, Runner
    from services.orchestrator.store import Store
    s = _lesson_series(tmp_path, monkeypatch)
    series.apply(s["id"], course(), approve=True)
    series.set_state(s["id"], "running")
    r = Runner(Store(tmp_path / "studio.db"), line_api.LineClient(None), "https://x", "k",
               claude=lambda p, t: ClaudeResult(False, "x"), script=lambda a, l: 0)
    jid = series_run.start_next(r, s["id"])
    brief = json.loads((tmp_path / jid / "brief.json").read_text(encoding="utf-8"))
    assert (brief["pipeline"], brief["mode"], brief["lesson_kind"]) == ("animation", "lesson", "letters")
    assert "Comment" not in brief["goal"] and "phần 2" in brief["goal"]                           # no call to comment for kids
    rb = json.loads((tmp_path / jid / "research_brief.json").read_text(encoding="utf-8"))
    assert rb["facts"] == [] and rb["lesson"]["items"] == ["A", "Ă", "Â"] and rb["lesson"]["kind"] == "letters"
    assert checkpoint.read(jid, "research")["status"] == "completed" and "giáo trình" in checkpoint.read(jid, "research")["notes"]
    spec = story.stage_spec(jid, {"name": "script", "skill": "skills/directors/animation_script.md",
                                  "lesson": {"skill_extra": "skills/directors/kids_lesson.md"}})
    assert spec["skill_extra"] == "skills/directors/kids_lesson.md"                               # the lesson steps (K4)
    block = series.prompt_block(jid, "script")
    assert "BÀI 1/3" in block and "A, Ă, Â" in block and "KHÔNG kêu gọi bình luận" in block and "Bé đọc được chữ B" in block
    # lesson 2: said again what lesson 1 taught
    data = series.load(s["id"])
    ep2 = next(e for e in data["episodes"] if e["n"] == 2)
    rb2 = series.episode_research(data, ep2)
    assert rb2["lesson"]["steps"][0] == "Ôn nhanh bài trước: A, Ă, Â"


def test_a_values_series_keeps_its_sources_and_a_story_series_its_bible(tmp_path, monkeypatch, puppet_lib):
    from tests.creative.test_series import good_plan
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    st = series.check_settings({"episodes": 3, "pipeline": "animation", "cast": CAST, "mode": "values"})
    s = series.create("Bé đi đường an toàn", st)
    prompt = series.prompt(s["id"])
    assert "Đạo đức & an toàn" in prompt and "SKILL THEO LOẠI" in prompt and "research.facts" in prompt
    assert series.review(good_plan(), 3, "values")["passed"]                                      # facts + sources as before
    st = series.check_settings({"episodes": 3, "pipeline": "animation", "cast": CAST, "mode": "story"})
    s = series.create("Chuyến phiêu lưu của Niblet", st)
    prompt = series.prompt(s["id"])
    assert "story.characters CHỈ là các nhân vật rối" in prompt and "Kể chuyện" in prompt


def test_a_plain_series_prompt_and_goal_are_unchanged(tmp_path, monkeypatch):
    """golden frozen: a facts / story series (and a Giải mã cartoon series) gets no kids lines."""
    from libs.contracts.series import episode_goal
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    s = series.create("Giấc ngủ và bộ não Gen Z", series.check_settings({"episodes": 3}))
    assert "TRẺ EM" not in series.prompt(s["id"]) and "series_kids" not in series.prompt(s["id"])
    assert episode_goal(1, False) == "Comment và follow để xem phần 2" and episode_goal(3, True) == "Follow để xem trọn bộ series"


def test_a_series_for_children_does_not_take_the_channels_audience(tmp_path, monkeypatch, puppet_lib):
    """S13 (✏️ lesson for children, audience left empty) got the channel's "Gen Z 12–25" audience (2026-12-09)."""
    from libs.contracts import channels
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(channels, "load", lambda cid: {"id": cid, "defaults": {"audience": "Học sinh và Gen Z 12–25 tuổi"}})
    base = {"episodes": 3, "pipeline": "animation", "cast": CAST, "channel": "hoat-hinh"}
    for mode, extra in (("lesson", {"lesson_kind": "recognize"}), ("story", {}), ("values", {})):
        assert series.check_settings({**base, "mode": mode, **extra})["audience"] == "trẻ 3–8 tuổi và bố mẹ", mode
    assert series.check_settings({**base, "mode": "facts"})["audience"] == "Học sinh và Gen Z 12–25 tuổi"   # Giải mã: the channel's
    assert series.check_settings({**base, "mode": "lesson", "lesson_kind": "letters", "audience": "bé 5 tuổi"})["audience"] == "bé 5 tuổi"
