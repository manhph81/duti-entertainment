"""ADR-0053 K4 (2026-12-09): the 4 kinds of a cartoon for children — the brief (libs/contracts/kids.py), the stage
variants of pipelines/animation.yaml (services/creative/story.stage_spec), the script / scene plan QA per kind."""
import copy
import json

import pytest

from libs.contracts import kids, schemas
from services.qa import qa_animation as QA
from tests.qa.test_qa_animation import SCRIPT, plan, rules

CAST = ["niblet", "biscuit"]


def brief(mode=None, **kw):
    b = {"topic": "Bé học chữ", "audience": kids.DEFAULT_AUDIENCE, "duration_s": 60, "platforms": ["tiktok"], "goal": "g",
         "pipeline": "animation", "cast": CAST, **kw}
    return {**b, "mode": mode} if mode else b


# ---------------------------------------------------------------- the brief
def test_the_kind_of_a_cartoon():
    assert kids.kind_of(brief()) == "facts" and kids.variant_of(brief()) is None          # no mode: Giải mã, as before
    assert kids.kind_of({"mode": "story"}) is None                                         # 📖 short story of shorts-viral
    assert [kids.variant_of(brief(m)) for m in kids.KINDS] == [None, "story", "lesson", "values"]
    assert kids.unsourced(brief("lesson")) and kids.unsourced(brief("story")) and not kids.unsourced(brief("values"))
    assert kids.check("lesson", "math", True) is None and kids.check(None, None, False) is None
    assert "Hoạt hình" in kids.check("values", None, False)
    assert kids.check("lesson", None, True) and kids.check("story", "letters", True) and kids.check("poem", None, True)


def test_the_brief_schema_knows_the_kinds():
    schemas.validate("brief", brief())
    schemas.validate("brief", brief("lesson", lesson_kind="numbers"))
    schemas.validate("brief", brief("values"))
    for bad in (brief("lesson"), brief("values", lesson_kind="math"), {**brief("values"), "pipeline": "shorts-viral"}):
        with pytest.raises(schemas.ArtifactInvalid):
            schemas.validate("brief", bad)


def test_a_lesson_has_a_plan_not_facts():
    rb = {"topic": "Đếm 1–3", "researched_at": "2026-12-09", "facts": [], "avoid": [],
          "angles": [{"id": f"a{i}", "title": "t", "hook": "h", "fact_ids": []} for i in (1, 2, 3)],
          "lesson": {"kind": "numbers", "goal": "Bé đếm được 1–3", "items": ["1", "2", "3"], "steps": ["xem", "đếm", "hỏi"]}}
    schemas.validate("research_brief", rb)
    with pytest.raises(schemas.ArtifactInvalid):
        schemas.validate("research_brief", {k: v for k, v in rb.items() if k != "lesson"})


def test_a_cartoon_story_is_not_the_short_story_of_shorts_viral(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    from libs.contracts import series
    for jid, b in (("0301", brief("story")), ("0302", {"topic": "t", "mode": "story"})):
        (tmp_path / jid).mkdir()
        (tmp_path / jid / "brief.json").write_text(json.dumps(b), encoding="utf-8")
    assert not series.is_single_story("0301") and series.is_single_story("0302")


# ---------------------------------------------------------------- the stages of each kind
@pytest.mark.parametrize("mode", ["story", "lesson", "values"])
def test_each_kind_runs_its_own_stage_variant(tmp_path, monkeypatch, mode):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    import yaml
    from libs.platform import PROJECT_ROOT
    from services.bff.mcp import tools
    from services.creative import story
    (tmp_path / "0310").mkdir()
    b = brief(mode, **({"lesson_kind": "letters"} if mode == "lesson" else {}))
    (tmp_path / "0310" / "brief.json").write_text(json.dumps(b), encoding="utf-8")
    stages = {s["name"]: s for s in yaml.safe_load((PROJECT_ROOT / "pipelines" / "animation.yaml").read_text(encoding="utf-8"))["stages"]}
    research = story.stage_spec("0310", stages["research"])
    script = story.stage_spec("0310", stages["script"])
    assert research["skill_extra"] == script["skill_extra"] == f"skills/directors/kids_{mode}.md"
    assert (PROJECT_ROOT / script["skill_extra"]).is_file()
    assert not set(kids.VARIANTS) & set(script) and script["skill"] == "skills/directors/animation_script.md"
    assert script["rules"] != stages["script"]["rules"]
    assert tools._pipeline_specs(b)["script"]["skill_extra"] == script["skill_extra"]
    # Giải mã and other jobs: the stage as before
    (tmp_path / "0311").mkdir()
    (tmp_path / "0311" / "brief.json").write_text(json.dumps(brief()), encoding="utf-8")
    assert story.stage_spec("0311", stages["script"]) is stages["script"]


def test_the_prompt_of_a_lesson_reads_its_kind_skill_and_cast(tmp_path, monkeypatch, puppet_lib):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    from services.creative import local_agent as LA
    from services.orchestrator import job as jobcli
    (tmp_path / "0312").mkdir()
    (tmp_path / "0312" / "brief.json").write_text(json.dumps(brief("lesson", lesson_kind="math"), ensure_ascii=False), encoding="utf-8")
    spec = next(s for s in jobcli.pipeline("0312")["stages"] if s["name"] == "research")
    p = LA.build_prompt("0312", spec)
    assert "kids_lesson.md" in p and "giáo án" in p
    block = LA.cast_block("0312", "research")
    assert "LOẠI VIDEO: ✏️ Dạy học — cộng trừ nhân chia" in block and kids.DEFAULT_AUDIENCE in block
    (tmp_path / "0312" / "brief.json").write_text(json.dumps(brief(), ensure_ascii=False), encoding="utf-8")
    assert LA.cast_block("0312", "research") == ""                                       # Giải mã: as before


# ---------------------------------------------------------------- QA per kind
def test_a_lesson_talks_to_the_child_but_never_asks_for_follows():
    s = copy.deepcopy(SCRIPT)
    s["sections"][0]["narration"] = "Các bạn ơi, bé đếm cùng tớ nhé: một, hai, ba?"
    assert "to_viewer" in rules(QA.dialogue_issues(s, brief()))                           # Giải mã: still a scene
    assert "to_viewer" not in rules(QA.dialogue_issues(s, brief("lesson", lesson_kind="numbers")))
    s["sections"][3]["narration"] = "Nhớ bấm theo dõi kênh nha!"
    blocks = [i for i in QA.dialogue_issues(s, brief("lesson", lesson_kind="numbers")) if i["rule"] == "to_viewer"]
    assert len(blocks) == 1 and "theo dõi" in blocks[0]["message"]


def test_a_lesson_never_teaches_a_wrong_sum_and_repeats_what_it_teaches():
    s = copy.deepcopy(SCRIPT)
    s["sections"][1]["on_screen_text"] = "3 + 2 = 6"
    b = brief("lesson", lesson_kind="math")
    issues = QA.kind_issues(s, b, {"lesson": {"items": ["3 + 2 = 5"]}})
    assert "math" in rules(issues) and {"lesson_ask", "lesson_repeat"} <= rules(issues, "WARN")
    s["sections"][1]["on_screen_text"] = "3 + 2 = 5"
    s["sections"][1]["narration"] = "Ba cộng hai bằng mấy?"
    s["sections"][2]["subtitle_text"] = "3 + 2 = 5"
    issues = QA.kind_issues(s, b, {"lesson": {"items": ["3 + 2 = 5"]}})
    assert not rules(issues) and not rules(issues, "WARN") & {"lesson_ask", "lesson_repeat", "lesson_card"}
    assert QA.wrong_sums("6 : 2 = 3, 4 x 2 = 8, 9 - 3 = 5") == ["9 - 3 = 5"]


def test_values_restate_the_rule_and_nothing_scary():
    s = copy.deepcopy(SCRIPT)
    s["sections"][3]["kind"] = "value"
    s["sections"][2]["narration"] = "Rồi xe đâm vào bạn ấy, máu chảy nhiều lắm."
    warns = rules(QA.kind_issues(s, brief("values")), "WARN")
    assert {"values_end", "kids_safe"} <= warns
    assert QA.kind_issues(s, brief()) == []                                                 # Giải mã: none of these


def test_a_cartoon_story_or_lesson_needs_no_sources():
    from services.qa import qa_script
    research = {"facts": [], "avoid": [], "story": {"series": "", "logline": "l", "characters": [], "beats": ["b"]}}
    res = qa_script.review(copy.deepcopy(SCRIPT), {**brief("story"), "duration_s": 10}, research)
    assert "sources" not in rules(res["issues"]), res["issues"]
    res = qa_script.review(copy.deepcopy(SCRIPT), {**brief("lesson", lesson_kind="letters"), "duration_s": 10},
                           {"facts": [], "avoid": [], "lesson": {"items": []}})
    assert "sources" not in rules(res["issues"]), res["issues"]


def test_what_a_lesson_teaches_is_a_note_card_of_its_scene(tmp_path):
    s = copy.deepcopy(SCRIPT)
    s["sections"][1]["on_screen_text"] = "A"
    b = brief("lesson", lesson_kind="letters")
    warn = [i for i in QA.plan_review(plan(s), s, b, tmp_path)["issues"] if i["rule"] == "lesson_card"]
    assert len(warn) == 1 and "“A”" in warn[0]["message"] and warn[0]["level"] == "WARN"
    p = plan(s)
    p["scenes"][0]["cards"] = [{"kind": "note", "text": "A"}]
    assert QA.plan_review(p, s, b, tmp_path)["passed"]
