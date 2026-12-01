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


def _runner(job: Path, local):
    from services.notify import line_api
    from services.orchestrator.runner import Runner
    from services.orchestrator.store import Store
    return Runner(Store(job / "studio.db"), line_api.LineClient(None), "https://x", "k",
                  claude=lambda p, t: pytest.fail("claude -p must not be called"), script=lambda a, l: 0, local=local)


def _chapter_model(prompts: list[str], quota_at: int = 0):
    def model(prompt: str, _t: int) -> ClaudeResult:
        prompts.append(prompt)
        i = int(prompt.split("# VIẾT CHƯƠNG ")[1].split("/")[0])
        if i == quota_at:
            return ClaudeResult(False, "429 hết quota ngày", quota=True)
        return ClaudeResult(True, f"<<<FILE script.json>>>\n{json.dumps(_part(i, 3), ensure_ascii=False)}\n<<<END>>>")
    return model


def test_a_resume_takes_the_chapters_already_written(job):
    """Job 0061: 6 chapters written, a 429 in the length fix, "Tiếp tục" with another model wrote all 6 again (~20 min).
    The same chapter prompt now takes the part kept in the step's cache; the script on disk (with its length fixes)
    is answered as it is."""
    from services.creative import local_agent
    prompts: list[str] = []
    r = _runner(job, _chapter_model(prompts, quota_at=3))
    assert r._script_by_chapter("0001", _stage("script"), None, None, api=False).quota     # chapter 3: out of quota
    assert len(prompts) == 3

    again: list[str] = []
    r.local = _chapter_model(again)                                                    # another model, "Tiếp tục"
    out = r._script_by_chapter("0001", _stage("script"), None, None, api=False)
    assert out.ok and len(again) == 1 and "# VIẾT CHƯƠNG 3/3" in again[0]               # chapters 1–2 not asked again
    local_agent.write_outputs("0001", _stage("script"), out.text)
    script = json.loads((job / "0001" / "script.json").read_text(encoding="utf-8"))
    r.local = lambda p, t: pytest.fail("every chapter is kept: no model call")
    other = json.loads(json.dumps(script))
    other["sections"][1]["narration"] = "Một kịch bản khác cùng id."                    # script.json is never trusted:
    (job / "0001" / "script.json").write_text(json.dumps(other, ensure_ascii=False), encoding="utf-8")  # same ids c1-01…
    out = r._script_by_chapter("0001", _stage("script"), None, None, api=False)
    assert out.ok and "Một kịch bản khác cùng id." not in out.text

    script["sections"][1]["narration"] = "Đoạn đã chỉnh độ dài."                         # a fix made before the next pause
    chapters.fit_progress("0001", script)                                               # (kept by the length fix)
    out = r._script_by_chapter("0001", _stage("script"), None, None, api=False)        # the script on disk does not
    assert out.ok and "Đoạn đã chỉnh độ dài." in out.text                               # change the prompts (_CURRENT_RE)

    issues = ["[WARN] Thời lượng lệch 10%"]                                             # QA issues: a new prompt → the model
    asked: list[str] = []
    r.local = _chapter_model(asked)
    r._script_by_chapter("0001", _stage("script"), None, issues, api=False)
    assert len(asked) == 3

    chapters.forget("0001")                                                            # the step is over: a redo is new
    fresh: list[str] = []
    r.local = _chapter_model(fresh)
    r._script_by_chapter("0001", _stage("script"), None, None, api=False)
    assert len(fresh) == 3


def test_a_resume_goes_on_with_the_attempt_the_pause_stopped(job):
    """A 429 in the second attempt (with QA issues): the resume writes that attempt again, not the first one — its
    chapters are in the cache, the first one's fix is not on disk any more."""
    issues = ["[WARN] Thời lượng lệch 10%", "Điểm 82/100, cần ≥ 85"]
    r = _runner(job, _chapter_model([], quota_at=2))
    assert r._script_by_chapter("0001", _stage("script"), "ngắn hơn", issues, api=False).quota
    assert chapters.resumed_issues("0001", "ngắn hơn") == issues
    assert chapters.resumed_issues("0001", "khác") is None                            # new feedback: a new start
    asked: list[str] = []
    r.local = _chapter_model(asked)
    assert r._script_by_chapter("0001", _stage("script"), "ngắn hơn", chapters.resumed_issues("0001", "ngắn hơn"),
                                api=False).ok
    assert len(asked) == 2 and "# VIẾT CHƯƠNG 2/3" in asked[0]                          # chapter 1 kept
    chapters.forget("0001")
    assert chapters.resumed_issues("0001", "ngắn hơn") is None


def _merged(job: Path) -> None:
    """The chapters cache of a long story whose merged script is being fitted (chapters.answer)."""
    (job / "0001" / "line").mkdir(exist_ok=True)
    (job / "0001" / "line" / "script_chapters.json").write_text(json.dumps({"parts": {"p": {"sections": [{}]}},
                                                                            "merged": "m"}), encoding="utf-8")


def _kept(job: Path) -> list[bool]:
    return [s["narration"].startswith("nắng") for s in chapters._cache("0001")["fit"]["doc"]["sections"]]


def _on_disk(job: Path) -> list[bool]:
    d = json.loads((job / "0001" / "script.json").read_text(encoding="utf-8"))
    return [s["narration"].startswith("nắng") for s in d["sections"]]


def _long_script(job: Path) -> None:
    """2 chapters × 2 sections of 50 syllables (a section may be ~33): every section is in the length fix."""
    words = " ".join(["mưa"] * 50)
    secs = []
    for c in (1, 2):
        for j in (1, 2):
            secs.append({"id": f"c{c}-0{j}", "chapter": c, "kind": "hook" if (c, j) == (1, 1) else "value",
                         "start_s": 0, "end_s": 1, "narration": f"{words} {c}{j}.", "subtitle_text": "x"})
    (job / "0001" / "script.json").write_text(json.dumps({"title": "T", "duration_s": 600, "sections": secs},
                                                         ensure_ascii=False), encoding="utf-8")


def _batch_answer(prompt: str) -> str:
    """Each section asked, as long as asked (the top of its range less one)."""
    import re
    out = []
    for ln in prompt.split("# CẦN VIẾT LẠI")[1].splitlines():
        m = re.match(r"\[(c\d-\d\d)\].*?(\d+)–(\d+) từ", ln)
        if m:
            words = " ".join(["nắng"] * (int(m.group(3)) - 1))
            out += [f"[{m.group(1)}] NARRATION: {words}", f"[{m.group(1)}] SUBTITLE: {words}"]
    return "\n".join(out)


def test_the_length_fix_of_a_long_story_is_one_call_per_chapter(job):
    """Job 0061: 55 sections, one call each, ~1 h. Now one call per chapter, with the chapter as it stands."""
    from services.creative import local_agent as la
    _long_script(job)
    prompts: list[str] = []
    said: list[str] = []
    la.fit_script("0001", lambda p, t: (prompts.append(p), (True, _batch_answer(p)))[1], 60, say=said.append)
    assert len(prompts) == 2                                                          # 2 chapters, 4 sections
    assert "# CHƯƠNG 1 HIỆN TẠI" in prompts[0] and "[c1-02]" in prompts[0].split("# CẦN VIẾT LẠI")[1]
    assert "[c2-01]" not in prompts[0] and "Đoạn ngay trước chương này" in prompts[1]
    assert "hook: giữ ý gây sốc" in prompts[0]
    assert any("2 lần gọi, mỗi chương 1 lần" in m for m in said) and sum("✔" in m for m in said) == 4
    d = json.loads((job / "0001" / "script.json").read_text(encoding="utf-8"))
    assert all(s["narration"].startswith("nắng") and s["curiosity_beat"] for s in d["sections"])


def test_a_quota_stop_in_the_length_fix_keeps_what_was_fixed(job):
    """Job 0061: a 429 at c1-04 threw away the 2 fixes before it. Each kept rewrite is kept with the chapters at once
    (script.json still only at the end of a round, as in the source); a too long or missing one is asked once more
    with the others of its chapter."""
    from services.creative import local_agent as la
    _long_script(job)
    _merged(job)
    st = la.fit_next("0001", la.fit_start("0001"))
    first = st["prompt"]
    one = _batch_answer(first).split("\n")
    answer = "\n".join([one[0], one[1], "[c1-02] NARRATION: " + " ".join(["nắng"] * 45), one[3]])
    st = la.fit_take("0001", st, True, answer)                                        # c1-01 kept, c1-02 too long
    assert st["attempt"] == 1 and [w[0] for w in st["work"][0]] == [1] and "QUÁ DÀI" in st["note"]
    assert _kept(job)[0] and chapters._cache("0001")["fit"]["mark"] == "m"           # kept already
    st = la.fit_take("0001", la.fit_next("0001", st), True, _batch_answer(la.fit_next("0001", st)["prompt"]))
    st = la.fit_next("0001", st)
    assert "# CHƯƠNG 2" in st["prompt"]
    st = la.fit_take("0001", st, False, "429 hết quota")                               # out of quota in chapter 2
    assert st["done"]
    assert _kept(job) == [True, True, False, False]
    assert _on_disk(job) == [False] * 4                                               # the round never ended


def test_the_length_fix_of_a_story_never_asks_the_viewer(job):
    """Job 0061: the chapter prompt asked for "một câu hỏi cụ thể" at the end of each section (the Short's rule) and the
    length fix turned 9 sections of chapter 2 into "…ra sao?" — QA blocks a story asking its viewer (story_questions).
    The prompt says so now, and a rewrite that asks (when the section did not) is asked once more, then skipped."""
    from services.creative import local_agent as la
    _long_script(job)
    _merged(job)
    st = la.fit_next("0001", la.fit_start("0001"))
    assert "một câu hỏi cụ thể" not in st["prompt"] and "KHÔNG hỏi người xem" in st["prompt"]
    one = _batch_answer(st["prompt"]).split("\n")
    asking = " ".join(["nắng"] * 30) + " rồi cô sẽ làm gì?"
    answer = "\n".join([one[0], one[1], f"[c1-02] NARRATION: {asking}", f"[c1-02] SUBTITLE: {asking}"])
    st = la.fit_take("0001", st, True, answer)                         # c1-01 (hook) kept, c1-02 (value) asks
    assert st["attempt"] == 1 and [w[0] for w in st["work"][0]] == [1] and "HỎI người xem: c1-02" in st["note"]
    assert _kept(job)[:2] == [True, False]
    said = st["say"]
    st = la.fit_take("0001", la.fit_next("0001", st), True, answer.split("\n", 2)[2])   # asks again → skipped
    assert any("c1-02: bỏ qua bản viết lại" in m and "hỏi người xem" in m for m in said + st["say"])
    assert _kept(job)[:2] == [True, False] and "# CHƯƠNG 2" in la.fit_next("0001", st)["prompt"]
    assert la._asks_viewer("Cô hét: “Anh đi đâu?” rồi bỏ chạy.") is False          # a character's line may ask


def test_other_modes_keep_the_length_fix_of_the_source(job):
    """Only a long story (sections with chapters) takes the chapter fix and its "do not ask" rule: a facts video
    (kiến thức có nguồn, job 0003, 10 minutes) is fixed one section at a time, may still end on a concrete question,
    and a rewrite with "?" is kept as before. A cartoon (dialogue) never takes it: tests/orchestrator/test_anim_runner.py."""
    from services.creative import local_agent as la
    words = " ".join(["mưa"] * 50)
    secs = [{"id": f"v{j}", "kind": "hook" if j == 1 else "value", "start_s": 0, "end_s": 1,
             "narration": f"{words} {j}.", "subtitle_text": "x"} for j in (1, 2)]
    (job / "0003" / "script.json").write_text(json.dumps({"title": "T", "duration_s": 600, "sections": secs},
                                                         ensure_ascii=False), encoding="utf-8")
    (job / "0003" / "research_brief.json").write_text(json.dumps({"facts": [], "avoid": []}), encoding="utf-8")
    prompts: list[str] = []
    asking = "NARRATION: " + " ".join(["nắng"] * 30) + " vậy vì sao?\nSUBTITLE: x"
    la.fit_script("0003", lambda p, t: (prompts.append(p), (True, asking))[1], 60, rounds=1)
    assert prompts and not any("# CHƯƠNG" in p or "KHÔNG hỏi người xem" in p for p in prompts)   # one section a call
    assert any("một câu hỏi cụ thể" in p for p in prompts)            # the Short's rule, as in the source
    d = json.loads((job / "0003" / "script.json").read_text(encoding="utf-8"))
    assert d["sections"][1]["narration"].endswith("vậy vì sao?")       # a value section asking: kept, as before
    assert not (job / "0003" / "line" / "script_chapters.json").exists()


def test_the_question_rule_of_the_length_fix_is_the_one_qa_uses():
    """local_agent._asks_viewer copies services.qa.qa_script.asks_viewer (a service imports only libs and itself)."""
    from services.creative import local_agent as la
    from services.qa.qa_script import asks_viewer
    for t in ("Cô làm gì tiếp theo?", "Liệu anh có quay lại", "Cô hét: “Sao vậy?” rồi đi.", "Anh im lặng.",
              "LIỆU cô có tha thứ.", "Cô hỏi \"vì sao?\" và khóc.", "Thanh liệu pháp", ""):
        assert la._asks_viewer(t) == asks_viewer(t), t


def test_a_short_keeps_nothing_mid_round(job):
    """No chapters kept (a Short, stage.sh): the fit writes script.json only at the end of a round, as in the source."""
    from services.creative import local_agent as la
    _long_script(job)
    st = la.fit_next("0001", la.fit_start("0001"))
    st = la.fit_take("0001", st, True, _batch_answer(st["prompt"]))
    assert _on_disk(job) == [False] * 4 and not (job / "0001" / "line" / "script_chapters.json").exists()


def test_the_runner_pauses_on_a_quota_in_the_length_fix(job):
    """The 429 of the length fix stops the fit and comes back to the step (it paused only by luck in job 0061: QA failed,
    the next whole-script call hit the quota too)."""
    _long_script(job)
    _merged(job)
    calls: list[str] = []

    def model(p: str, _t: int) -> ClaudeResult:
        calls.append(p)
        return ClaudeResult(True, _batch_answer(p)) if len(calls) == 1 else ClaudeResult(False, "429", quota=True)
    stop = _runner(job, model)._fit_script("0001", 60)
    assert stop is not None and stop.quota and len(calls) == 2
    assert _kept(job) == [True, True, False, False]
    assert _runner(job, lambda p, t: ClaudeResult(True, _batch_answer(p)))._fit_script("0001", 60) is None
    assert _on_disk(job) == [True] * 4


@pytest.mark.parametrize("n_chapters", [0, 3])
def test_a_quota_in_the_length_fix_pauses_only_a_long_story(job, monkeypatch, n_chapters):
    """A Short goes on to QA as before when its length fix hits a 429 (the fit just ends; a pause would make the resume
    write the whole script again); a long story pauses, its fixes kept with the chapters."""
    from libs.common import ports
    from services.orchestrator import runner as runmod

    class QA(Exception):
        pass

    class Creative:
        def chapters_count(self, _j): return n_chapters
        def chapters_resumed_issues(self, _j, _f): return None
        def local_build_prompt(self, *_a, **_k): return "p"
        def local_write_outputs(self, *_a): return []
        def local_fill_subtitles(self, _j): return None

    class Qa:
        def hook_annotate_file(self, _f): raise QA()

    monkeypatch.setattr(ports, "creative", lambda: Creative())
    monkeypatch.setattr(ports, "qa", lambda: Qa())
    monkeypatch.setattr(runmod.jobcli, "fill", lambda *_a, **_k: None)
    r = _runner(job, lambda p, t: ClaudeResult(True, "x"))
    paused: list[str] = []
    monkeypatch.setattr(r, "_spec", lambda _j, _s: {"outputs": []})
    monkeypatch.setattr(r, "_artifacts", lambda _j, _s: {})
    monkeypatch.setattr(r, "_script_by_chapter", lambda *_a: ClaudeResult(True, "x"))
    monkeypatch.setattr(r, "_fit_script", lambda *_a, **_k: ClaudeResult(False, "429", quota=True))
    monkeypatch.setattr(r, "_pause_quota", lambda _job, stage, *_a, **_k: paused.append(stage))
    run = lambda: r._creative_run({"job_id": "0001"}, "script", None, {"engine": "local", "model": ""}, {})  # noqa: E731
    if n_chapters:
        assert run() is False and paused == ["script"]
    else:
        with pytest.raises(QA):                                                       # QA of the script as it is
            run()
        assert paused == []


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
