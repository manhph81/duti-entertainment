"""Owner 2026-12-09 (SPEC nhật ký): a story pasted as prose (docs/prompts/story.md: no “Tên: …” list) keeps its
characters, by the right name, without mixing them up; suicide / self-harm is told only by implication — the studio
tells every story step so, and the script / caption / scene plan QA make the model write it again
(libs/common/sensitive.py, services/creative/story.py)."""

import json
from pathlib import Path

from libs.common import sensitive
from services.creative import local_agent, series, story
from services.qa import captions
from services.qa.qa_script import review as qa_review
from tests.creative.test_series import good_story_plan

STORY_MD = (Path(__file__).resolve().parents[2] / "docs" / "prompts" / "story.md").read_text(encoding="utf-8")


def test_sensitive_names_suicide_and_its_method_not_what_implies_it():
    assert sensitive.hits("Mộng Dao tự tử trong phòng trọ") == ["tự tử"]
    assert sensitive.hits("người ta phát hiện cô đã tự kết liễu đời mình") == ["tự kết liễu"]
    assert sensitive.hits("Anh ta định nhảy lầu, rồi uống thuốc ngủ") == ["nhảy lầu", "uống thuốc ngủ"]
    assert sensitive.hits("she killed herself; a noose") == ["killed herself", "noose"]
    for fine in ("Cô ấy đã ra đi, để lại lá thư “Tôi xin lỗi”.", "Tuấn tự hào về con", "căn phòng trống, đèn tắt",
                 "an empty room, a letter on the desk", "", None):
        assert sensitive.hits(fine) == [], fine
    assert sensitive.hits(STORY_MD) == ["tự kết liễu"]                                   # the owner's story names it once


def test_names_of_a_story_told_as_prose():
    assert story.prose_names(STORY_MD) == ["An Nhiên", "Lâm Duệ", "Lục Cảnh Thâm", "Hạ Hạ", "Thẩm Mộng Dao"]
    # “Còn An Nhiên, cô …” opens a paragraph like a list line — not a character “Còn An Nhiên”; “Duệ” is “Lâm Duệ”
    assert story.story_names(STORY_MD) == ["An Nhiên", "Lâm Duệ", "Lục Cảnh Thâm", "Hạ Hạ", "Thẩm Mộng Dao"]
    one_word = "Hôm đó Nam gặp Lan ở chợ. Nam cười, Lan đỏ mặt. Sau đó Nam về nhà, Lan đi tiếp. Họ gặp lại ở Hà Nội, rồi Hà Nội mưa."
    assert story.prose_names(one_word) == ["Nam", "Lan"]                                 # a place is not a character
    assert story.story_names("Tùng: bán bánh mì\nVy: tiểu thư\nTùng gặp Vy ở hẻm. Vy cười với Tùng. Tùng đỏ mặt, Vy bỏ đi.") == ["Tùng", "Vy"]
    assert story.prose_names("Anh làm ở Tổng Công ty Điện lực. Tổng Công ty có nhiều người.") == []


def test_a_prose_outline_gives_the_plan_its_names_and_checks_them(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    s = series.create("Đánh mất em là mất cả cuộc đời", series.check_settings({"episodes": 8, "duration_s": 85, "mode": "story"}), STORY_MD)
    pr = series.prompt(s["id"])
    assert "Nhân vật có tên trong phác thảo (studio đọc được, nhắc nhiều nhất trước): An Nhiên, Lâm Duệ, Lục Cảnh Thâm, Hạ Hạ, Thẩm Mộng Dao" in pr
    assert "Tên gọi tắt / biệt danh là CÙNG một người" in pr and "Mỗi diễn biến nêu TÊN người làm" in pr
    assert sensitive.IMPLY_RULE in pr                                                    # plan_rules
    b = {"characters": [{"name": "An Nhiên"}, {"name": "Lâm Duệ"}, {"name": "Lục Cảnh Thâm"}, {"name": "Mộng Dao"}]}
    adv = story.outline_advice(STORY_MD, b)                                             # “Mộng Dao” = “Thẩm Mộng Dao”
    assert [a["text"].split("“")[1].split("”")[0] for a in adv] == ["Hạ Hạ"]


def test_a_plan_that_names_suicide_gets_a_fix_to_imply_it():
    p = good_story_plan()
    p["episodes"][1]["beats"][2] = "Bà Phạm tự tử trong phòng."
    r = series.review(p, 3, "story")
    assert r["passed"]                                                                  # a note with a fix, not a block
    adv = next(a for a in r["advice"] if "tự tử / tự hại" in a["text"])
    assert adv["episode"] == 2 and "ẩn ý" in adv["fix"] and sensitive.IMPLY_RULE in adv["instruction"]
    assert not any("tự tử / tự hại" in a["text"] for a in series.review(good_story_plan(), 3, "story")["advice"])


def test_story_script_naming_suicide_is_written_again():
    research = {"facts": [], "angles": [], "avoid": [], "story": {"beats": ["Mộng Dao để lại lá thư"]}}

    def sec(i, kind, text, shown=""):
        return {"id": f"s{i}", "kind": kind, "start_s": i * 5, "end_s": i * 5 + 5, "curiosity_beat": True,
                "narration": text, "subtitle_text": text, "on_screen_text": shown}
    told = [sec(0, "hook", "Mộng Dao cầm cây lau nhà, tay run lên."), sec(1, "value", "Tối đó, căn phòng trọ trống trơn."),
            sec(2, "value", "Trên bàn chỉ còn lá thư: “Tôi xin lỗi.”"), sec(3, "cta", "Follow nhé.")]
    ok = qa_review({"title": "Lá thư cuối cùng", "duration_s": 20, "sections": told}, {"duration_s": 20}, research, 85)
    assert not [i for i in ok["issues"] if i["rule"] == "sensitive"]
    said = told[:1] + [sec(1, "value", "Tối đó, Mộng Dao tự tử trong phòng trọ.", "Cô ấy tự sát")] + told[2:]
    bad = qa_review({"title": "Mộng Dao tự vẫn", "duration_s": 20, "sections": said}, {"duration_s": 20}, research, 85)
    found = [i for i in bad["issues"] if i["rule"] == "sensitive"]
    assert [i["level"] for i in found] == ["BLOCK", "BLOCK"] and found[0]["message"].startswith("title:")
    assert "s1:" in found[1]["message"] and "tự tử" in found[1]["message"] and "tự sát" in found[1]["message"]
    facts = qa_review({"title": "t", "duration_s": 20, "sections": said}, {"duration_s": 20}, {**research, "story": None}, 85)
    assert not [i for i in facts["issues"] if i["rule"] == "sensitive"]                  # a knowledge video may say the word


def test_story_steps_are_told_to_imply_it_and_its_caption_and_pictures_are_checked(tmp_path, monkeypatch):
    from tests.qa.test_captions import GOOD, _job, _w
    j = _job(tmp_path, monkeypatch)
    _w(j / "brief.json", {"topic": "Lá thư cuối cùng", "audience": "Gen Z", "duration_s": 60, "mode": "story"})
    assert sensitive.IMPLY_RULE in "\n".join(story.single_prompt_lines("0042", "script"))
    assert sensitive.IMAGE_RULE in "\n".join(story.single_prompt_lines("0042", "scene_plan"))
    assert any("tự tử / tự hại" in x for x in story.single_prompt_lines("0042", "package"))
    md = GOOD.replace("## Tiêu đề\nThức trắng 1 đêm: não bạn mất gì?", "## Tiêu đề\nCô ấy tự tử vì anh")
    assert any(i.startswith("Caption nói thẳng chuyện tự tử / tự hại (tự tử)") for i in captions.review("0042", md)["issues"])
    assert not any("tự hại" in i for i in captions.review("0042", GOOD)["issues"])
    prompt = ("An Nhien, a 28-year-old Vietnamese woman, long black hair, standing in an empty rented room at night, "
              "a folded letter on the wooden desk, soft lamp light, cinematic")
    _w(j / "scene_plan.json", {"scenes": [{"id": "s01", "visual_type": "ai_image", "prompt": prompt},
                                          {"id": "s02", "visual_type": "ai_image", "prompt": prompt.replace("a folded letter", "a noose")}]})
    issues = local_agent.scene_plan_issues("0042")
    assert any(i.startswith("Cảnh s02 vẽ / ghi thẳng chuyện tự tử") for i in issues) and not any("s01 vẽ" in i for i in issues)
    _w(j / "brief.json", {"topic": "Thức trắng", "audience": "Gen Z", "duration_s": 60})   # not a story: not checked here
    assert not any("tự tử" in i for i in local_agent.scene_plan_issues("0042"))
    assert json.loads((j / "brief.json").read_text(encoding="utf-8"))["topic"] == "Thức trắng"


# ---------------------------------------------------------------- a fixed character plays the lead of its gender
DUE = {"name": "Lâm Duệ", "role": "nam chính, chồng cũ của An Nhiên",
       "look": "a 30-year-old Vietnamese man, sharp jaw, short black hair swept back", "traits": "lạnh lùng"}
NHIEN = {"name": "An Nhiên", "role": "nữ chính", "look": "a 27-year-old Vietnamese woman, oval face, long straight black hair",
         "traits": "nhẫn nhịn rồi mạnh mẽ"}
DAO = {"name": "Thẩm Mộng Dao", "role": "thực tập sinh", "look": "a 22-year-old Vietnamese woman, big round eyes, wavy brown hair",
       "traits": "nũng nịu"}


def test_the_fixed_character_plays_the_lead_of_its_gender_not_the_first_character():
    an, manh = story.fixed_character("an-kinh-den"), story.fixed_character("manh")
    assert story.gender_of(an) == "nữ" and story.gender_of(manh) == "nam"             # description / `gender`
    assert story.gender_of(DUE) == "nam" and story.gender_of(NHIEN) == "nữ" and story.gender_of({"role": "nữ chính"}) == "nữ"
    cast = [DUE, DAO, NHIEN]                                                           # the hero first, the heroine last
    assert story.lead_for(cast, an) is NHIEN and story.lead_for(cast, manh) is DUE
    assert story.lead_for(cast, {"name": "Mộng", "description": "Mộng, a young woman"}) is NHIEN   # the lead, not the first woman
    assert story.lead_for([DUE, DAO], an) is DAO and story.lead_for(cast, None) is None
    assert story.fixed_character("../x") is None and story.fixed_character("khong-co") is None
    line = story.fixed_plan_lines(an)[0]
    assert "An (nữ) — đóng vai NỮ CHÍNH" in line and "không đóng vai người khác giới" in line and an["identity"][:60] in line
    assert "NAM CHÍNH" in story.fixed_plan_lines(manh)[0] and story.fixed_plan_lines(None) == []


def test_a_story_series_with_a_fixed_character_is_told_who_it_plays(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    s = series.create("Đánh mất em", series.check_settings({"episodes": 3, "mode": "story", "character": "an-kinh-den"}), STORY_MD)
    assert "Nhân vật cố định của studio: An (nữ) — đóng vai NỮ CHÍNH" in series.prompt(s["id"])


def test_the_scenes_of_the_lead_show_the_fixed_character(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    an = story.fixed_character("an-kinh-den")
    j = tmp_path / "0050"
    j.mkdir()
    (j / "character.json").write_text(json.dumps(an, ensure_ascii=False), encoding="utf-8")
    (j / "research_brief.json").write_text(json.dumps({"story": {"characters": [DUE, NHIEN]}}, ensure_ascii=False), encoding="utf-8")
    hint = "\n".join(story.prompt_lines("0050", {"episode": {"angle": "x", "question": ""}, "next": None, "prev": None}, "scene_plan"))
    assert "Nhân vật cố định của studio An (khối nhân vật ở trên) đóng vai An Nhiên" in hint and "BẮT ĐẦU bằng “An, …”" in hint
    face = story.face_of(NHIEN)
    plan = {"scenes": [
        {"id": "s01", "visual_type": "ai_image", "prompt": f"An Nhiên, {face}, wearing a white suit, on a stage, confident"},
        {"id": "s02", "visual_type": "ai_image", "prompt": f"Lâm Duệ, {story.face_of(DUE)}, drinking alone in a bar"},
        {"id": "s03", "visual_type": "ai_image", "prompt": f"{face}, crying in a hospital bed"}]}
    assert story.cast_fixed(plan, NHIEN, an) == 2
    p = [x["prompt"] for x in plan["scenes"]]
    assert p[0] == "An, wearing a white suit, on a stage, confident" and p[2] == "An, crying in a hospital bed"
    assert p[1].startswith("Lâm Duệ, a 30-year-old")                                    # the others keep their face
    (j / "scene_plan.json").write_text(json.dumps({"scenes": [                        # the whole step: model's plan → apply_character
        {"id": "s01", "visual_type": "ai_image", "prompt": f"An Nhiên, {face}, on a stage"},
        {"id": "s02", "visual_type": "ai_image", "prompt": "Lâm Duệ, drinking alone in a bar"}]}, ensure_ascii=False), encoding="utf-8")
    local_agent.apply_character("0050")
    done = json.loads((j / "scene_plan.json").read_text(encoding="utf-8"))
    assert done["scenes"][0]["prompt"].startswith(an["description"]) and "An Nhiên" not in done["scenes"][0]["prompt"]
    assert story.face_of(DUE) in done["scenes"][1]["prompt"]
    assert [c["name"] for c in done["style_bible"]["characters"]] == ["An", "Lâm Duệ"]
