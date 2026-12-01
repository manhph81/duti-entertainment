import copy
import json
from pathlib import Path

import pytest

from libs.platform import PROJECT_ROOT
from services.orchestrator import job as jobcli
from services.qa.qa_script import review

JOB0001 = PROJECT_ROOT / "tests" / "golden" / "0001"
# the P0 reference job is finished (has render_report.json); a work-in-progress job 0001 made locally must not fail this test
needs_0001 = pytest.mark.skipif(not (JOB0001 / "render_report.json").is_file(), reason="reference job 0001 not present (gitignored)")


def _secs():
    return [
        {"id": "hook", "kind": "hook", "start_s": 0, "end_s": 4.5, "narration": "Câu mở đầu gây sốc.", "subtitle_text": "Câu mở đầu gây sốc.", "curiosity_beat": False},
        {"id": "v1", "kind": "value", "start_s": 4.75, "end_s": 11, "narration": "Ngủ sáu tiếng dễ cảm hơn bốn lần.", "subtitle_text": "Ngủ 6 tiếng dễ cảm hơn 4 lần.", "curiosity_beat": True, "sources": ["f01"]},
        {"id": "cta", "kind": "cta", "start_s": 11.25, "end_s": 14, "narration": "Comment nhé!", "subtitle_text": "Comment nhé!", "curiosity_beat": False},
    ]


BRIEF = {"duration_s": 14}
RESEARCH = {"facts": [{"id": "f01", "claim_vi": "ngủ ≤6 tiếng dễ cảm hơn 4 lần", "numbers": ["6", "4"]}],
            "avoid": [{"claim": "Thiếu ngủ làm giảm 40% trí nhớ", "reason": "không xác minh"}]}


def _script(secs):
    return {"title": "t", "duration_s": secs[-1]["end_s"], "sections": secs}


def test_good_script_passes():
    r = review(_script(_secs()), BRIEF, RESEARCH)
    assert r["passed"] and r["blocking"] == 0


def test_long_hook_blocks():
    s = _secs(); s[0]["end_s"] = 7
    assert any(i["rule"] == "hook" and i["level"] == "BLOCK" for i in review(_script(s), BRIEF, RESEARCH)["issues"])


def test_unknown_source_blocks():
    s = _secs(); s[1]["sources"] = ["f99"]
    r = review(_script(s), BRIEF, RESEARCH)
    assert not r["passed"] and any(i["rule"] == "sources" for i in r["issues"])


def test_avoid_number_blocks_but_sourced_number_does_not():
    s = _secs(); s[1]["subtitle_text"] = "Thiếu ngủ làm mất 40% trí nhớ."
    assert any(i["rule"] == "avoid" for i in review(_script(s), BRIEF, RESEARCH)["issues"])
    assert not any(i["rule"] == "avoid" for i in review(_script(_secs()), BRIEF, RESEARCH)["issues"])


def test_missing_cta_blocks():
    s = _secs()[:2]
    assert not review(_script(s), BRIEF, RESEARCH)["passed"]


@needs_0001
def test_job_0001_script_passes_rubric():
    load = lambda n: json.loads((JOB0001 / n).read_text(encoding="utf-8"))
    assert review(load("script.json"), load("brief.json"), load("research_brief.json"))["passed"]


def test_next_job_id(tmp_path: Path):
    assert jobcli.next_job_id(tmp_path) == "0001"
    for n in ("0001", "0007", "_smoke"):
        (tmp_path / n).mkdir()
    assert jobcli.next_job_id(tmp_path) == "0008"


def test_fill_splits_sections_into_scenes(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    job = tmp_path / "0001"; job.mkdir()
    secs = copy.deepcopy(_secs())
    for s in secs:
        s["start_s"] = s["end_s"] = 0
    (job / "script.json").write_text(json.dumps(_script(secs), ensure_ascii=False), encoding="utf-8")
    plan = {"style_bible": {"look": "x"}, "scenes": [
        {"id": "s01", "section_id": "hook", "start_s": 0, "end_s": 0, "visual_type": "ai_image", "description": "a"},
        {"id": "s02", "section_id": "v1", "start_s": 0, "end_s": 0, "visual_type": "ai_image", "description": "b"},
        {"id": "s03", "section_id": "v1", "start_s": 0, "end_s": 0, "visual_type": "text_card", "description": "c"},
        {"id": "s04", "section_id": "cta", "start_s": 0, "end_s": 0, "visual_type": "ai_image", "description": "d"}]}
    (job / "scene_plan.json").write_text(json.dumps(plan), encoding="utf-8")
    r = jobcli.fill("0001")
    out = json.loads((job / "scene_plan.json").read_text())["scenes"]
    assert r["scenes"] == 4 and r["script_duration_s"] > 0
    assert out[1]["end_s"] == out[2]["start_s"] and out[1]["start_s"] < out[2]["start_s"]


def test_pipeline_stages_have_skills_that_exist():
    for st in jobcli.pipeline()["stages"]:
        assert (PROJECT_ROOT / st["skill"]).is_file(), st["skill"]
        if st.get("story"):                                   # story-series variant (services/creative/story.stage_spec)
            assert (PROJECT_ROOT / st["story"]["skill"]).is_file() and set(st["story"]) <= {"skill", "rules", "review"}
        for out in st.get("outputs", []):
            assert out == "captions" or (PROJECT_ROOT / "schemas" / f"{out}.schema.json").is_file(), out


def test_summary_shows_topic_and_current_stage(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    from services.orchestrator import checkpoint as cp
    job = tmp_path / "0002"; job.mkdir()
    (job / "brief.json").write_text(json.dumps({"topic": "Chủ đề thử", "audience": "Gen Z", "duration_s": 60}), encoding="utf-8")
    cp.write("0002", "intake", "completed")
    cp.write("0002", "research", "completed")
    cp.write("0002", "proposal", "awaiting_human", gated=True)
    s = jobcli.summary("0002")
    assert (s["topic"], s["done"], s["now"], s["who"]) == ("Chủ đề thử", 2, "proposal · chờ duyệt", "bạn duyệt")


def test_unsourced_statistic_in_hook_blocks():
    s = _secs(); s[0]["subtitle_text"] = "75% người trẻ ngủ sai cách!"
    r = review(_script(s), BRIEF, RESEARCH)
    assert not r["passed"] and any(i["rule"] == "numbers" and i["level"] == "BLOCK" for i in r["issues"])
    assert any(i["rule"] == "sources" and "hook" in i["message"] for i in r["issues"])


def test_number_formats_match_facts_and_counts_only_warn():
    research = {**RESEARCH, "facts": RESEARCH["facts"] + [{"id": "f02", "claim_vi": "0.05% dân số", "numbers": []}]}
    s = _secs(); s[1]["subtitle_text"] = "Chỉ 0,05% người có gen ngủ ngắn."; s[1]["sources"] = ["f02"]
    assert review(_script(s), BRIEF, research)["passed"]                # 0,05% == 0.05%
    s[0]["subtitle_text"] = "12 sự thật về giấc ngủ"
    r = review(_script(s), BRIEF, research)
    assert [i["level"] for i in r["issues"] if i["rule"] == "numbers"] == ["WARN"]


def test_missing_research_blocks():
    r = review(_script(_secs()), BRIEF, None)
    assert not r["passed"] and any(i["rule"] == "sources" and i["level"] == "BLOCK" for i in r["issues"])


def test_min_score_comes_from_the_pipeline_manifest(monkeypatch):
    from services.qa import qa_script
    assert review(_script(_secs()), BRIEF, RESEARCH)["min_score"] == qa_script.pipeline_min_score()
    monkeypatch.setattr(qa_script, "pipeline_min_score", lambda: 101)    # raise the bar in the manifest
    assert not review(_script(_secs()), BRIEF, RESEARCH)["passed"]


def test_avoid_match_needs_words_that_carry_the_claim():
    """Job 0023: avoid “Trẻ 3 tuổi có thể tự lập hoàn toàn…” blocked every script about “trẻ 3 tuổi có thể …” (topic +
    function words). A match must share ≥ 2 words beyond the topic; a real paraphrase still blocks and says which words."""
    brief = {**BRIEF, "topic": "Tư duy logic: Trẻ 3 tuổi có giải quyết vấn đề không?"}
    research = {**RESEARCH, "avoid": [{"claim": "Trẻ 3 tuổi có thể tự lập hoàn toàn trong mọi tình huống.", "reason": "thiếu bằng chứng"}]}
    s = _secs()
    s[1] = {**s[1], "narration": "Trẻ ba tuổi có thể giải quyết vấn đề đơn giản.", "subtitle_text": "Trẻ 3 tuổi có thể giải quyết vấn đề đơn giản."}
    assert not any(i["rule"] == "avoid" for i in review(_script(s), brief, research)["issues"])
    s[1] = {**s[1], "narration": "Trẻ ba tuổi có thể tự lập hoàn toàn.", "subtitle_text": "Trẻ 3 tuổi có thể tự lập hoàn toàn."}
    hit = [i for i in review(_script(s), brief, research)["issues"] if i["rule"] == "avoid"]
    assert hit and hit[0]["level"] == "BLOCK" and "tự lập hoàn" in hit[0]["message"]


def test_avoid_match_leaves_out_the_words_of_the_chosen_angle():
    """Job 0064 (2026-12-10): avoid “Rút tiền mặt thẻ tín dụng tại ATM miễn phí…”, angle a3 “So sánh chi phí … khi cần tiền
    mặt gấp” — the true line “Rút tiền mặt thẻ tín dụng bị thu phí 3–4%” was blocked 8 scripts in a row. The chosen
    angle's words are the video's subject (libs/contracts/proposal.py); a real copy of the myth still blocks."""
    from libs.contracts.proposal import brief_for_qa, chosen_angle
    proposal = {"selected_concept": "a3", "concept_options": [
        {"id": "a1", "title": "Khác", "hook": "x"},
        {"id": "a3", "title": "So sánh chi phí giữa thẻ tín dụng và thấu chi khi cần tiền mặt gấp", "hook": "Cần gấp 3 triệu?"}]}
    assert chosen_angle(proposal).startswith("So sánh chi phí") and chosen_angle(None) == "" and chosen_angle({}) == ""
    assert brief_for_qa({"topic": "t"}, None) == {"topic": "t"}
    brief = {**BRIEF, "topic": "Nên dùng thấu chi tín chấp hay thẻ tín dụng?"}
    research = {**RESEARCH, "avoid": [{"claim": "Rút tiền mặt thẻ tín dụng tại ATM miễn phí giống như thẻ ATM thông thường",
                                        "reason": "phí 3–4% (f01)"}]}
    s = _secs()
    s[1] = {**s[1], "narration": "Rút tiền mặt thẻ tín dụng bị thu phí và tính lãi ngay.",
            "subtitle_text": "Rút tiền mặt thẻ tín dụng bị thu phí và tính lãi ngay."}
    assert any(i["rule"] == "avoid" for i in review(_script(s), brief, research)["issues"])           # before: blocked
    assert not any(i["rule"] == "avoid" for i in review(_script(s), brief_for_qa(brief, proposal), research)["issues"])
    s[1] = {**s[1], "narration": "Rút tiền mặt tại ATM miễn phí giống như thẻ ATM thông thường.",
            "subtitle_text": "Rút tiền mặt tại ATM miễn phí giống như thẻ ATM thông thường."}
    hit = [i for i in review(_script(s), brief_for_qa(brief, proposal), research)["issues"] if i["rule"] == "avoid"]
    assert hit and hit[0]["level"] == "BLOCK"                                                        # the myth itself
