"""Hoạt hình A3: pipeline per job, dialogue QA (inside qa_script), scene plan QA (services/qa/qa_animation.py)."""
import copy
import json

import pytest

from services.qa import qa_animation as QA


def line(i, who, kind="value", **kw):
    return {"id": f"l{i:02d}", "kind": kind, "start_s": 0, "end_s": 1, "narration": f"câu số {i}", "subtitle_text": f"câu {i}",
            "who": who, "emotion": kw.pop("emotion", "happy"), "pose": kw.pop("pose", "point"), **kw}


SCRIPT = {"title": "t", "duration_s": 10, "cast": [{"puppet": "niblet", "role": "giải thích"}, {"puppet": "biscuit", "role": "hỏi"}],
          "sections": [line(1, "biscuit", "hook", emotion="surprised", pose="shrug"), line(2, "niblet"), line(3, "biscuit"),
                       line(4, "niblet", "cta", pose="wave", action="bounce")]}


def plan(script=SCRIPT, **top):
    lines = [{"section": s["id"], "who": 0 if s["who"] == "niblet" else 1, "audio": f"assets/voice/{s['id']}.wav",
              "text": s["subtitle_text"], "pose": s["pose"], "expression": s["emotion"]} for s in script["sections"]]
    return {"width": 1080, "height": 1920, **top, "scenes": [
        {"background": "burrow", "characters": [{"puppet": "niblet", "x": 0.3}, {"puppet": "biscuit", "x": 0.72, "facing": "left",
                                                                                  "enter": "right", "enter_line": 0}],
         "lines": lines[:2]},
        {"background": "park", "characters": [{"puppet": "niblet", "x": 0.3}, {"puppet": "biscuit", "x": 0.72}], "lines": lines[2:]}]}


def rules(issues, level="BLOCK"):
    return {i["rule"] for i in issues if i["level"] == level}


def test_a_good_dialogue_has_no_blocking_issue_and_narration_scripts_are_untouched():
    assert rules(QA.dialogue_issues(SCRIPT, {"cast": ["niblet", "biscuit"]})) == set()
    assert QA.dialogue_issues({k: v for k, v in SCRIPT.items() if k != "cast"}) == []


def test_dialogue_only_with_real_approved_puppets_and_real_faces(puppet_lib):
    s = copy.deepcopy(SCRIPT)
    s["cast"].append({"puppet": "frost"})                         # a draft (A2), never in a film before approval
    s["sections"][1].update(emotion="smug", pose="dab")
    s["sections"][2]["who"] = "clop"
    msgs = " ".join(i["message"] for i in QA.dialogue_issues(s, {"cast": ["niblet", "biscuit"]}))
    assert "nháp" in msgs and "ngoài dàn nhân vật" in msgs and "'smug'" in msgs and "'dab'" in msgs and "'clop'" in msgs
    assert "không nói câu nào" in msgs                             # frost is in the cast but never speaks
    solo = copy.deepcopy(SCRIPT)
    solo["cast"] = [{"puppet": "niblet"}]
    solo["sections"] = [line(i, "niblet") for i in range(1, 6)]
    issues = QA.dialogue_issues(solo)
    assert "cast" in rules(issues) and "turns" in rules(issues, "WARN")   # 1 puppet; 5 lines in a row


def test_dialogue_checks_run_inside_the_script_qa():
    from services.qa import qa_script
    s = copy.deepcopy(SCRIPT)
    s["sections"][1]["who"] = "nobody"
    res = qa_script.review(s, {"duration_s": 10, "cast": ["niblet", "biscuit"]}, {"facts": [], "avoid": []})
    assert any(i["rule"] == "who" and i["level"] == "BLOCK" for i in res["issues"]) and not res["passed"]


def test_plan_passes_when_every_line_is_said_once_in_order_by_the_right_puppet(tmp_path):
    res = QA.plan_review(plan(), SCRIPT, {"aspect": "9:16", "cast": ["niblet", "biscuit"]}, tmp_path)
    assert res["passed"], res["issues"]
    assert res["metrics"] == {"scenes": 2, "lines": 4, "backgrounds": ["burrow", "park"], "characters": ["biscuit", "niblet"]}


def test_plan_problems_block():
    p = plan()
    p["scenes"][0]["lines"][1]["who"] = 1                          # biscuit says niblet's line
    mismatch = QA.plan_review(p, SCRIPT, {"aspect": "9:16"})
    issue = next(i["message"] for i in mismatch["issues"] if i["rule"] == "lines" and "l02" in i["message"])
    assert "`who` = 0" in issue and "không sửa script.json" in issue
    p["scenes"][0]["lines"][0]["audio"] = "voice/x.wav"
    p["scenes"][1]["lines"] = p["scenes"][1]["lines"][::-1]        # out of order
    p["scenes"][1]["background"] = "moon"
    p["scenes"][1]["cards"] = [{"image": "../secret.png"}]
    p["scenes"][1]["characters"][1]["x"] = 0.35                    # too close
    res = QA.plan_review(p, SCRIPT, {"aspect": "9:16"})
    assert {"lines", "audio", "order", "background", "cards"} <= rules(res["issues"]) and "layout" in rules(res["issues"], "WARN")
    missing = plan()
    del missing["scenes"][1]["lines"][1]
    missing["scenes"][0]["lines"].append(dict(missing["scenes"][0]["lines"][0]))
    r = QA.plan_review(missing, SCRIPT, {})
    assert "coverage" in rules(r["issues"]) and any("l04" in i["message"] for i in r["issues"]) and any("l01" in i["message"] for i in r["issues"])
    assert "format" in rules(QA.plan_review(plan(width=1920, height=1080), SCRIPT, {"aspect": "9:16"})["issues"])
    assert "schema" in rules(QA.plan_review({"scenes": []}, SCRIPT, {})["issues"])
    cards = plan()
    cards["scenes"][0]["cards"] = [{"image": "pics/a.jpg", "source_url": "javascript:alert(1)"}]
    assert "schema" in rules(QA.plan_review(cards, SCRIPT, {})["issues"])     # only http(s) sources


def test_a_job_picks_its_pipeline(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    import shutil
    from libs.contracts import channels as channel
    from libs.platform import PROJECT_ROOT
    shutil.copytree(PROJECT_ROOT / "library" / "channels" / "hoat-hinh", channel.DIR / "hoat-hinh")   # tests use a tmp channel dir
    from services.orchestrator import job
    assert job.main(["new", "Vì sao hamster phồng má", "--audience", "Gen Z", "--id", "0101", "--pipeline", "animation",
                     "--cast", "niblet, biscuit", "--aspect", "16:9", "--channel", "hoat-hinh"]) == 0
    with pytest.raises(SystemExit, match="Không có kênh"):
        job.main(["new", "x", "--audience", "a", "--id", "0103", "--channel", "khong-co"])
    assert job.main(["new", "Giấc ngủ", "--audience", "Gen Z", "--id", "0102"]) == 0
    brief = json.loads((tmp_path / "0101" / "brief.json").read_text(encoding="utf-8"))
    assert brief["pipeline"] == "animation" and brief["cast"] == ["niblet", "biscuit"] and brief["aspect"] == "16:9" and brief["channel"] == "hoat-hinh"
    assert job.pipeline_name("0101") == "animation" and job.pipeline_name("0102") == "shorts-viral"
    assert job.stage_names("0101") == ["intake", "research", "proposal", "script", "animation_plan", "voices", "compose",
                                       "render", "package"]
    assert "assets" in job.stage_names("0102") and job.stage_names() == job.stage_names("0102")
    spec = next(r["spec"] for r in job.rows("0101") if r["stage"] == "script")
    assert spec["skill"] == "skills/directors/animation_script.md"
    from services.orchestrator import releases
    assert releases.stage_names("0101")[-1] == "package"


@pytest.mark.parametrize("name", ["animation_script.md", "animation_plan.md", "animation_voices.md", "puppet_make.md"])
def test_every_skill_of_the_pipeline_exists(name):
    import yaml
    from libs.platform import PROJECT_ROOT
    manifest = yaml.safe_load((PROJECT_ROOT / "pipelines" / "animation.yaml").read_text(encoding="utf-8"))
    for st in manifest["stages"]:
        assert (PROJECT_ROOT / st["skill"]).is_file(), st["skill"]
    assert (PROJECT_ROOT / "skills" / "directors" / name).is_file()


def test_a_cartoon_is_a_scene_nobody_talks_to_the_viewer(tmp_path, monkeypatch):
    """job 0032: “Cùng tớ giải mã nha!” · “Bình luận … Theo dõi ngay để xem tiếp tập sau nha!” — the characters only talk
    to each other; the call to comment / follow belongs to the caption."""
    s = copy.deepcopy(SCRIPT)
    s["sections"][0]["narration"] = "Sao túi má hamster chứa được vô số thức ăn thế? Cùng tớ giải mã nha!"
    s["sections"][3]["narration"] = "Bình luận cho tớ biết ngay dưới video nhé! Theo dõi ngay để xem tiếp tập sau nha!"
    s["sections"][1]["narration"] = "Một. Hai. Ba."
    issues = QA.dialogue_issues(s, {"cast": ["niblet", "biscuit"]})
    blocks = [i["message"] for i in issues if i["rule"] == "to_viewer"]
    assert len(blocks) == 2 and "giải mã" in blocks[0] and "bình luận" in blocks[1] and "tập sau" in blocks[1]
    assert "line_length" in rules(issues, "WARN")
    assert QA.to_viewer("Ê Niblet, má cậu sao thế?") == [] and QA.to_viewer("Thôi về hang ăn hạt đã!") == []
    # a cartoon episode of a series asks the next question inside the scene
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    from services.creative import series
    from tests.creative.test_series import good_plan
    sd = series.create("Thú cưng", series.check_settings({"episodes": 3, "pipeline": "animation", "cast": ["niblet", "biscuit"]}))
    series.apply(sd["id"], good_plan(), approve=True)
    from services.orchestrator import job as jobcli
    jobcli.main(["new", "Tập 1 của series", "--audience", "Gen Z", "--id", "0301", "--pipeline", "animation", "--cast", "niblet,biscuit"])
    data = series.load(sd["id"])
    series.write_episode("0301", data, data["episodes"][0])
    block = series.prompt_block("0301", "script")
    assert "KHÔNG nói “tập sau”" in block and "KHÔNG mời người xem" in block and "PHẢI hỏi đúng câu hỏi của tập sau" not in block


def _timed(script):
    """The script as `job fill` leaves it: real start / end from the syllables, the video length."""
    from services.orchestrator import job as jobcli
    return jobcli.compute_fill(script, None)[0]


def _long_dialogue(n=12):
    secs = [line(1, "biscuit", "hook", emotion="surprised", pose="shrug")]
    secs += [line(i, "niblet" if i % 2 else "biscuit") for i in range(2, n)]
    secs += [line(n, "niblet", "cta", pose="wave", curiosity_beat=True)]   # 2 beats far apart: a Shorts gap, ignored for a cartoon
    for s in secs:
        s["narration"] = s["subtitle_text"] = "Ê cậu nhìn kìa má tớ phồng to như quả bóng luôn đó"   # 12 syllables
    return {"title": "t", "duration_s": 0, "cast": SCRIPT["cast"], "sections": secs}


def test_a_cartoon_is_not_scored_like_a_shorts_narrator():
    """Decision 2026-12-03: no hook → value → cta scaffold, no curiosity beats, no hook score, no 5 hooks for a cartoon —
    and a Shorts script (no cast, no pipeline animation) is scored exactly as before."""
    from services.qa import qa_script
    research = {"facts": [], "avoid": []}
    cartoon = _timed(_long_dialogue())
    res = qa_script.review(cartoon, {"duration_s": cartoon["duration_s"], "pipeline": "animation", "cast": ["niblet", "biscuit"]}, research)
    rules_all = {i["rule"] for i in res["issues"]}
    assert not rules_all & {"beats", "hook_score", "hook_options", "structure"} and res["metrics"]["cartoon"]
    assert res["passed"] and res["score"] == 100 and res["metrics"]["max_beat_gap_s"] is None
    # a cartoon ending without its closing line: only a warning
    no_end = copy.deepcopy(cartoon)
    no_end["sections"][-1]["kind"] = "value"
    r2 = qa_script.review(no_end, {"duration_s": cartoon["duration_s"], "pipeline": "animation", "cast": ["niblet", "biscuit"]}, research)
    assert "structure" in rules(r2["issues"], "WARN") and "structure" not in rules(r2["issues"])
    # the same lines as a Shorts narration: every Shorts rule still there
    shorts = {k: v for k, v in copy.deepcopy(cartoon).items() if k != "cast"}
    for s in shorts["sections"]:
        s.pop("who")
    shorts = _timed(shorts)
    r3 = qa_script.review(shorts, {"duration_s": shorts["duration_s"]}, research)
    assert {"beats", "hook_options"} <= {i["rule"] for i in r3["issues"]} and not r3["metrics"]["cartoon"]
    assert "beats" in rules(r3["issues"]) and r3["metrics"]["hook_score"] is not None and not r3["passed"]


def test_a_cartoon_is_as_long_as_its_scenes():
    from services.media import puppet as P
    from services.qa import script_timing as ST
    assert ST.SCENE_IN_OUT_S == pytest.approx(P.LEAD_IN + P.TAIL)                 # same as the composer
    cartoon = _timed(_long_dialogue(12))
    shorts = {k: v for k, v in copy.deepcopy(_long_dialogue(12)).items() if k != "cast"}
    shorts = _timed(shorts)
    # ADR-0055: + 0.3 s a line (a cartoon's line is read longer than its syllables) — was + scene_overhead(12) alone
    assert cartoon["duration_s"] == pytest.approx(shorts["duration_s"] + ST.cartoon_overhead(12))  # 2 scenes of 6 lines
    assert ST.scene_overhead(12) == pytest.approx(2.6) and ST.scene_overhead(3) == pytest.approx(1.3)
    assert ST.cartoon_overhead(12) == pytest.approx(2.6 + 12 * 0.3) and ST.LINE_EXTRA_S == pytest.approx(0.3)


def test_the_cartoon_script_prompt_asks_for_dialogue_not_beats():
    from services.creative import local_agent as LA
    cartoon = LA.script_budget({"duration_s": 60, "pipeline": "animation", "cast": ["niblet", "biscuit"]})
    shorts = LA.script_budget({"duration_s": 60})
    assert "KHÔNG cần curiosity_beat" in cartoon and "hook_options" in cartoon and "câu thoại" in cartoon
    assert "curiosity_beat=true" in shorts and "KHÔNG cần curiosity_beat" not in shorts
    # hints for a too-short cartoon: more back-and-forth, never "mark a curiosity beat"
    short = _timed(_long_dialogue(6))
    hints = " ".join(LA.script_hints(short, {"duration_s": 60, "pipeline": "animation"}))
    assert "lượt thoại" in hints and "curiosity_beat" not in hints and "hook" not in hints
