"""Series S1 (docs/SERIES-PLAN.md): create, plan by a model (fake), QA of the plan, edit, approve, task, API."""

import json

import pytest

from services.creative import series_plan
from services.creative import series


def _fact(i):
    return {"id": f"f{i:02d}", "claim_vi": f"Fact số {i} về giấc ngủ",
            "source": {"citation": "WHO (2023)", "url": f"https://who.int/x{i}", "status": "UNVERIFIED"},
            "evidence": "review", "caveats": "chưa mở lại nguồn"}


def good_plan(n=3):
    qs = ["Thức trắng 1 đêm não mất gì?", "Ngủ bù cuối tuần có cứu được não?", "Ngủ trưa bao lâu là vừa đủ?",
          "Cà phê buổi chiều phá giấc ngủ ra sao?", "Điện thoại trước khi ngủ hại não thế nào?"]
    nxt = ["ngủ bù cuối tuần có cứu được não", "ngủ trưa bao lâu là vừa đủ", "cà phê buổi chiều phá giấc ngủ", "điện thoại trước khi ngủ hại não"]
    eps = [{"n": i + 1, "title": f"Tập {i + 1}: {qs[i][:-1]}", "question": qs[i], "angle": "bóc mẽ huyền thoại",
            "fact_ids": [f"f{3 * i + 1:02d}", f"f{3 * i + 2:02d}", f"f{3 * i + 3:02d}"],
            "recap": "" if i == 0 else "Tập trước: thiếu ngủ làm não chậm.", "open_loop": "" if i == n - 1 else f"Vậy {nxt[i]}?"}
           for i in range(n)]
    return {"title": "Giấc ngủ và não", "hashtag": "#giacngucungnao",
            "research": {"topic": "Giấc ngủ", "researched_at": "2026-11-23", "facts": [_fact(i) for i in range(1, 3 * n + 1)],
                         "avoid": [{"claim": "Ngủ 4 tiếng là đủ", "reason": "sai"}]},
            "episodes": eps}


def _series(tmp_path, monkeypatch, **kw):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    return series.create("Giấc ngủ và bộ não Gen Z", series.check_settings({"episodes": 3, **kw}))


def test_create_ids_and_settings(tmp_path, monkeypatch):
    a = _series(tmp_path, monkeypatch)
    b = series.create("Chủ đề khác", series.check_settings({"episodes": 5}))
    assert (a["id"], b["id"], a["state"]) == ("S01", "S02", "draft")
    assert (tmp_path / "_series" / "S01" / "series.json").is_file() and [x["id"] for x in series.list_all()] == ["S02", "S01"]
    assert a["settings"]["auto_approve"] and a["settings"]["review_plan"] and a["settings"]["duration_s"] == 60
    for bad in ({"episodes": 2}, {"episodes": 11}, {"duration_s": 5}):
        with pytest.raises(ValueError):
            series.check_settings(bad)
    with pytest.raises(ValueError):
        series.sdir("../x")
    from services.orchestrator import job as jobcli
    assert jobcli.next_job_id() == "0001"                                         # _series is not a job folder


def test_review_catches_bad_plans():
    assert series.review(good_plan(), 3)["passed"], series.review(good_plan(), 3)
    p = good_plan()
    p["episodes"][1]["question"] = p["episodes"][0]["question"]                    # same question
    p["episodes"][2]["fact_ids"] = ["f01", "f99"]                                  # reused + unknown fact
    p["episodes"][0]["open_loop"] = "Đón xem nhé?"                                 # does not name the next question
    p["episodes"][2]["open_loop"] = "Còn gì nữa?"                                  # last episode: must be empty
    p["episodes"][1]["title"] = "x" * 70
    p["hashtag"] = "#Giấc Ngủ"
    text = "\n".join(series.review(p, 3)["issues"])
    for want in ("câu hỏi trùng tập 1", "fact f01 đã dùng ở tập 1", "fact f99 không có", "Tập 1: open loop", "tập cuối", "tối đa 60",
                 "“hashtag”"):
        assert want in text, (want, text)
    assert "Cần đúng 4 tập, đang có 3" in series.review(good_plan(), 4)["issues"]
    few = good_plan()
    few["research"]["facts"] = few["research"]["facts"][:5]
    assert any("cần ≥ 9 fact" in i for i in series.review(few, 3)["issues"])          # 3 / episode
    bad_pool = good_plan()
    del bad_pool["research"]["facts"][0]["source"]
    assert any(i.startswith("research: facts/0") for i in series.review(bad_pool, 3)["issues"])


def test_series_source_validation_metadata_and_prompt(tmp_path, monkeypatch):
    s = _series(tmp_path, monkeypatch)
    prompt = series.prompt(s["id"])
    assert "SOURCE VALIDATION & ANTI-403 POLICY" in prompt
    assert "ACCESS_RESTRICTED" in prompt and "Không bịa" in prompt

    research = good_plan()["research"]
    source = research["facts"][0]["source"]
    source.update({"title": "Study title", "authors": "Author et al.", "year": 2024,
                   "doi": "10.1234/example", "pmid": "12345678", "status": "ACCESS_RESTRICTED"})
    assert not series.pool_issues(research)
    source["status"] = "HTTP_403"
    assert any("status" in issue for issue in series.pool_issues(research))
    plan = good_plan()
    del plan["research"]["facts"][0]["source"]["status"]
    qa = series.checked_review(plan, 3)
    assert not qa["passed"] and any("facts/0/source/status" in issue for issue in qa["issues"])


def test_parse_answers():
    plan = good_plan()
    assert series.parse(f"<think>…</think>\n<<<FILE series_plan.json>>>\n{json.dumps(plan)}\n<<<END>>>")[0] == plan
    assert series.parse("Đây: " + json.dumps(plan))[0] == plan                    # lone JSON object
    assert series.parse("xin lỗi")[1] and "không phải JSON" in series.parse("<<<FILE series_plan.json>>>\n{oops\n<<<END>>>")[1][0]


def test_plan_retries_until_qa_passes_then_waits_for_review(tmp_path, monkeypatch):
    s = _series(tmp_path, monkeypatch)
    bad = good_plan()
    bad["episodes"] = bad["episodes"][:2]
    prompts = []

    def model(prompt, _t):
        prompts.append(prompt)
        return True, f"<<<FILE series_plan.json>>>\n{json.dumps(bad if len(prompts) == 1 else good_plan())}\n<<<END>>>"
    assert series_plan.plan(s["id"], call=model) == 0
    assert len(prompts) == 2 and "Cần đúng 3 tập, đang có 2" in prompts[1] and "BẢN TRƯỚC" in prompts[1]
    assert "Số tập: 3" in prompts[0] and "skills/directors/series_plan.md" in prompts[0]
    out = series.load(s["id"])
    assert out["state"] == "review" and out["title"] == "Giấc ngủ và não" and len(out["episodes"]) == 3
    assert out["episodes"][0]["status"] == "planned" and out["episodes"][0]["job"] is None
    assert len(series.pool(s["id"])["facts"]) == 9
    assert series.approve(s["id"])["state"] == "approved"


def test_plan_without_review_is_approved_and_failures_are_kept(tmp_path, monkeypatch):
    s = _series(tmp_path, monkeypatch, review_plan=False)
    assert series_plan.plan(s["id"], call=lambda p, t: (True, json.dumps(good_plan()))) == 0
    out = series.load(s["id"])
    assert out["state"] == "approved" and "tự duyệt" in out["approved_by"]
    s2 = series.create("Chủ đề hai", series.check_settings({"episodes": 3}))
    assert series_plan.plan(s2["id"], call=lambda p, t: (True, "không có gì"), retries=1) == 1
    f = series.load(s2["id"])
    assert f["state"] == "plan_failed" and f["plan_issues"]
    assert series_plan.plan(s2["id"], call=lambda p, t: (False, "[quota_day] hết quota")) == 1
    assert "hết quota" in series.load(s2["id"])["plan_issues"][0]


def test_edit_plan_reorders_rechecks_and_blocks_approval(tmp_path, monkeypatch):
    s = _series(tmp_path, monkeypatch)
    series_plan.plan(s["id"], call=lambda p, t: (True, json.dumps(good_plan())))
    eps = series.load(s["id"])["episodes"]
    swapped = [eps[1], eps[0], eps[2]]                                              # open loops no longer match
    out = series.edit_plan(s["id"], None, None, swapped)
    assert [e["n"] for e in out["episodes"]] == [1, 2, 3] and out["state"] == "review" and out["plan_issues"]
    with pytest.raises(ValueError, match="chưa đạt"):
        series.approve(s["id"])
    out = series.edit_plan(s["id"], "Tên mới", None, eps)
    assert out["title"] == "Tên mới" and not out["plan_issues"] and series.approve(s["id"])["approved_by"] == "chủ studio (UI)"


def test_series_plan_task_argv(tmp_path, monkeypatch):
    from services.orchestrator import tasks as T
    s = _series(tmp_path, monkeypatch, engine="local", model="api:a:gemini")
    spec = T.KINDS["series_plan"].build({"series": s["id"], "feedback": "thêm tập về cà phê"})
    assert spec.argv == ["uv", "run", "python", "-m", "services.creative.series_plan", "S01", "--feedback=thêm tập về cà phê"]   # "=": a note "-…" stays a value
    assert spec.gpu is False                                                        # API model: no local GPU
    for bad in ({"series": "../x"}, {"series": "S99"}):
        with pytest.raises(T.TaskError):
            T.KINDS["series_plan"].build(bad)


def test_chat_engine_is_refused_before_planning(tmp_path, monkeypatch):
    """S03 / S04: no engine chosen + machine in chat mode → the series was made, then plan_failed. Now refused up front."""
    from services.notify import line_api
    from services.orchestrator import tasks as T
    from services.orchestrator.runner import Runner, config
    from services.orchestrator.store import Store
    monkeypatch.setenv("STUDIO_CREATIVE_MODE", "chat")
    s = _series(tmp_path, monkeypatch)                                              # no engine → the machine's (chat)
    assert series.plan_engine(s["settings"], config())["engine"] == "chat"
    assert series.plan_engine({**s["settings"], "engine": "local", "model": "api:a:gemini"}, config())["engine"] == "local"
    with pytest.raises(T.TaskError, match="Agent chat"):
        T.KINDS["series_plan"].build({"series": s["id"]})
    assert series_plan.plan(s["id"], call=lambda p, t: (True, "không gọi tới")) == 1
    assert series.load(s["id"])["plan_issues"] == [series.CHAT_BLOCK]
    r = Runner(Store(tmp_path / "studio.db"), line_api.LineClient(None), "https://x", "k", script=lambda a, l: 0)
    from services.notify.commands import parse_text
    reply = r.handle(parse_text("series Quản lý tiền cho Gen Z | 3"), "Uline")
    assert reply.startswith("✘") and "Agent chat" in reply and [x["id"] for x in series.list_all()] == [s["id"]]   # nothing made


def _episode_job(tmp_path, monkeypatch, n=2):
    """Series S01 approved + job 0007 = its episode n (as services.orchestrator.series_run.start_next writes it)."""
    s = _series(tmp_path, monkeypatch)
    out = series.apply(s["id"], good_plan(), approve=True)
    (tmp_path / "0007").mkdir()
    ep = out["episodes"][n - 1]
    return series.write_episode("0007", out, ep), out


def test_episode_research_and_prompt_block(tmp_path, monkeypatch):
    info, data = _episode_job(tmp_path, monkeypatch, 2)
    rb = series.episode_research(data, data["episodes"][1])
    assert [f["id"] for f in rb["facts"]] == ["f04", "f05", "f06"] and [a["id"] for a in rb["angles"]] == ["a1", "a2", "a3"]
    assert (info["n"], info["total"], info["next"]["question"], info["prev"]["title"]) == (2, 3, data["episodes"][2]["question"], data["episodes"][0]["title"])
    sc = series.prompt_block("0007", "script")
    assert "PHẦN 2/3" in sc and data["episodes"][2]["question"] in sc and "không nói “ở phần trước”" in sc
    assert 'selected_concept = "a1"' in series.prompt_block("0007", "proposal")
    pk = series.prompt_block("0007", "package")
    assert "Phần 2/3: " in pk and "#giacngucungnao" in pk and series.prompt_block("0007", "assets") == ""
    assert series.prompt_block("0099", "script") == ""                                # not a series episode


def test_script_and_caption_series_checks(tmp_path, monkeypatch):
    info, data = _episode_job(tmp_path, monkeypatch, 2)
    loop_ok = {"sections": [{"id": "open_loop", "kind": "open_loop", "narration": "Vậy ngủ trưa bao lâu là vừa đủ?"}]}
    loop_bad = {"sections": [{"id": "open_loop", "kind": "open_loop", "narration": "Đón xem video sau nhé!"}]}
    assert series.script_issues("0007", loop_ok) == []
    assert "phải hỏi câu hỏi của phần 3" in series.script_issues("0007", loop_bad)[0]
    assert "thiếu đoạn open_loop" in series.script_issues("0007", {"sections": []})[0]
    tags = {"TikTok": {"giacngucungnao", "x"}, "Facebook Reels": {"y"}}
    issues = series.caption_issues("0007", "Thức trắng 1 đêm", tags)
    assert any("Phần 2/3" in i for i in issues) and any("Facebook Reels thiếu hashtag series" in i for i in issues)
    assert series.caption_issues("0007", "Phần 2/3: Ngủ bù", {"TikTok": {"giacngucungnao"}}) == []
    info3, _ = _episode_job(tmp_path / "b", monkeypatch, 3)                              # last episode: no open loop to check
    assert info3["next"] is None and series.script_issues("0007", loop_bad) == []
    assert "TẬP CUỐI" in series.prompt_block("0007", "script")


# ---------------------------------------------------------------- S4
def _running(tmp_path, monkeypatch, made=1):
    """Series S01 running: the first `made` episodes have jobs 0005, 0006… (done)."""
    s = _series(tmp_path, monkeypatch)
    data = series.apply(s["id"], good_plan(), approve=True)
    for k in range(made):
        jid = f"{5 + k:04d}"
        (tmp_path / jid).mkdir()
        series.write_episode(jid, series.load(s["id"]), data["episodes"][k])
        d = series.load(s["id"])
        d["episodes"][k].update(job=jid, status="done")
        d["state"] = "running"
        series.save(d)
    return s["id"]


def test_edit_while_running_keeps_made_episodes(tmp_path, monkeypatch):
    sid = _running(tmp_path, monkeypatch, made=1)
    eps = series.load(sid)["episodes"]
    planned = [{k: e[k] for k in ("title", "question", "angle", "fact_ids", "recap", "open_loop")} for e in eps[1:]]
    extra = {"title": "Tập thêm: cà phê", "question": "Cà phê buổi chiều phá giấc ngủ ra sao?", "angle": "thí nghiệm",
             "fact_ids": ["f99"], "recap": "r", "open_loop": ""}
    with pytest.raises(ValueError, match="f99 không có"):                           # QA still blocks the new episodes
        series.edit_plan(sid, None, None, [*planned, extra])
    planned[-1]["open_loop"] = "Vậy cà phê buổi chiều phá giấc ngủ ra sao?"
    extra["fact_ids"] = []                                                          # pool has only 9 facts: reuse is refused
    with pytest.raises(ValueError, match="cần ≥ 3 fact"):
        series.edit_plan(sid, None, None, [*planned, extra])
    swapped = [planned[1], planned[0]]                                              # the made episode's open loop now misses
    with pytest.raises(ValueError):                                                 # planned ones must still chain
        series.edit_plan(sid, None, None, swapped)
    planned[0]["title"] = "Ngủ bù: tiêu đề mới"
    planned[-1]["open_loop"] = ""                                                  # last episode again
    out = series.edit_plan(sid, None, None, planned)
    assert out["state"] == "running" and out["episodes"][0]["job"] == "0005" and out["episodes"][1]["title"] == "Ngủ bù: tiêu đề mới"
    assert [e["n"] for e in out["episodes"]] == [1, 2, 3] and out["episodes"][1]["status"] == "planned"
    with pytest.raises(ValueError, match="3–10 tập"):
        series.edit_plan(sid, None, None, planned[:1])


def test_link_warnings_when_a_made_episode_changes(tmp_path, monkeypatch):
    sid = _running(tmp_path, monkeypatch, made=2)
    import json as _j
    d = series.load(sid)
    sc = {"title": "Tập 1 viết lại", "sections": [{"id": "open_loop", "kind": "open_loop", "narration": "Hẹn gặp lại nhé!"}]}
    (tmp_path / "0005" / "script.json").write_text(_j.dumps(sc, ensure_ascii=False), encoding="utf-8")
    w = series.link_warnings(sid)
    assert any(x["job"] == "0005" and "không còn hỏi câu hỏi tập 2" in x["text"] for x in w)
    assert any(x["job"] == "0006" and "câu nhắc tập trước của tập 2 có thể lệch" in x["text"] for x in w)
    assert d["episodes"][1]["job"] == "0006"


def test_budget_setting():
    assert series.check_settings({"max_tokens": 500000})["max_tokens"] == 500000
    assert series.check_settings({})["max_tokens"] is None
    with pytest.raises(ValueError):
        series.check_settings({"max_tokens": 10})


def test_line_series_command_parsing():
    from services.notify.commands import parse_postback, parse_text
    c = parse_text("series Quản lý tiền cho Gen Z | 5 | Sinh viên | 45")
    assert (c.name, c.args) == ("series", {"topic": "Quản lý tiền cho Gen Z", "episodes": 5, "audience": "Sinh viên", "duration": 45})
    assert parse_text("series").args == {"do": "list"} and parse_text("Series: Tiền | 3").args["episodes"] == 3
    assert parse_text("series Tiền | 20").name == "help"
    p = parse_postback("action=series&series=S01&do=approve")
    assert (p.name, p.args) == ("series", {"series": "S01", "do": "approve"})


def test_no_replan_once_an_episode_has_a_job(tmp_path, monkeypatch):
    """Review r2 🟡R7: a new plan kept the job of episode n but gave it another title / facts."""
    s = _series(tmp_path, monkeypatch)
    data = series.apply(s["id"], good_plan(), approve=True)
    assert series.replan_blocker(data) is None
    data["episodes"][0]["job"] = "0007"
    data["state"] = "paused"
    series.save(data)
    assert "paused" in series.replan_blocker(series.load(s["id"]))
    data["state"] = "review"                                            # even outside running/paused
    series.save(data)
    assert "tập 1" in series.replan_blocker(series.load(s["id"]))
    with pytest.raises(ValueError, match="đã có job"):
        series.apply(s["id"], good_plan())
    assert series_plan.plan(s["id"], call=lambda p, t: (True, "không gọi tới")) == 1


def test_episode_research_comes_back_from_the_pool_after_a_brief_edit(tmp_path, monkeypatch):
    """Review r2 🟡R8: editing the Brief reset Research → the model researched again outside the series pool."""
    from services.orchestrator import checkpoint, invalidate
    from services.orchestrator import job as jobcli
    s = _series(tmp_path, monkeypatch)
    data = series.apply(s["id"], good_plan(), approve=True)
    jobcli.main(["new", "Tập 1", "--audience", "Gen Z", "--id", "0007"])
    data["episodes"][0]["job"] = "0007"
    series.save(data)
    series.write_episode("0007", data, data["episodes"][0])
    rb = tmp_path / "0007" / "research_brief.json"
    rb.write_text(json.dumps(series.episode_research(data, data["episodes"][0]), ensure_ascii=False), encoding="utf-8")
    checkpoint.write("0007", "intake", "completed", artifacts={"brief": "brief.json"})
    checkpoint.write("0007", "research", "completed", artifacts={"research_brief": "research_brief.json"})
    rb.write_text(json.dumps({**json.loads(rb.read_text()), "topic": "đã sửa tay"}, ensure_ascii=False), encoding="utf-8")
    rep = invalidate.after_change("0007", "intake", "structure", by="sửa tay")
    assert rep["research_from_series"] is True
    assert checkpoint.read("0007", "research")["status"] == "completed"
    assert [f["id"] for f in json.loads(rb.read_text())["facts"]] == data["episodes"][0]["fact_ids"]
    from services.orchestrator import versions
    assert versions.list_versions("0007", "research")                   # the hand-edited one is kept


# ---------------------------------------------------------------- S5: series truyện (services/creative/story.py)
def good_story_plan(n=3):
    qs = ["Tùng có qua được bữa cơm ra mắt nhà họ Phạm?", "Bà Phạm có phát hiện Tùng là bạn trai giả?",
          "Vy có dám nói thật với cha mình?", "Tùng có giữ được tiệm bánh mì?", "Hai người có đến được với nhau?"]
    nxt = ["bà Phạm phát hiện Tùng bạn trai giả", "Vy dám nói thật với cha", "Tùng giữ được tiệm bánh mì", "hai người đến được với nhau"]
    eps = [{"n": i + 1, "title": f"Tập {i + 1}: {qs[i][:-1]}"[:60], "question": qs[i], "angle": "hài tình huống, nhịp nhanh",
            "beats": [f"Tùng gặp chuyện {i + 1}", f"Vy kéo Tùng vào rắc rối {i + 1}", f"Bà Phạm nghi ngờ lần {i + 1}"],
            "fact_ids": [], "recap": "" if i == 0 else "Tùng vừa thoát một phen.", "open_loop": "" if i == n - 1 else f"Liệu {nxt[i]}?"}
           for i in range(n)]
    return {"title": "Chàng Khờ và Tiểu Thư", "hashtag": "#changkhovatieuthu",
            "story": {"logline": "Tùng bán bánh mì bị tiểu thư Vy chọn làm bạn trai giả để thoát hôn nhân sắp đặt.",
                      "genre": "ngôn tình hài", "tone": "hài duyên, cảm động", "setting": "Sài Gòn bây giờ, biệt thự nhà họ Phạm và một hẻm nhỏ",
                      "characters": [{"name": "Tùng", "role": "nhân vật chính", "traits": "thật thà, chậm hiểu", "want": "giữ tiệm bánh mì",
                                      "look": "a 24-year-old Vietnamese man, messy short black hair, faded blue polo shirt, clumsy smile"},
                                     {"name": "Vy", "role": "tiểu thư nhà họ Phạm", "traits": "lanh lợi, bướng",
                                      "look": "a 22-year-old Vietnamese woman, long wavy hair, cream silk blouse, sharp confident eyes"}],
                      "ending": "Tùng không giàu lên nhờ nhà họ Phạm mà nhờ chính tiệm bánh mì; Vy chọn anh thật.",
                      "rules": ["Truyện hư cấu, không nhắc người thật"]},
            "episodes": eps}


def _story_series(tmp_path, monkeypatch, n=3):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    return series.create("chàng trai ngu dốt và cơ hội đổi đời vì tiểu thư nhà họ phạm",
                         series.check_settings({"episodes": n, "mode": "story"}))


def test_story_settings_and_review():
    assert series.check_settings({})["mode"] == "facts" and series.check_settings({"mode": "story"})["mode"] == "story"
    with pytest.raises(ValueError):
        series.check_settings({"mode": "poem"})
    r = series.review(good_story_plan(), 3, "story")
    assert r["passed"], r
    assert not series.review(good_story_plan(), 3)["passed"]                         # a story plan is not a facts plan
    p = good_story_plan()
    p["episodes"][0]["beats"] = ["chỉ một beat"]
    p["episodes"][1]["fact_ids"] = ["f01"]
    p["episodes"][1]["open_loop"] = ""
    p["story"]["characters"][1]["look"] = "cô gái tóc dài mặc áo lụa màu kem rất xinh"
    text = "\n".join(series.review(p, 3, "story")["issues"])
    for want in ("Tập 1: cần 3–6 diễn biến", "Tập 2: truyện không có fact", "Tập 2: thiếu “open_loop” (cliffhanger",
                 "nhân vật Vy: “look” phải là mô tả ngoại hình TIẾNG ANH"):
        assert want in text, (want, text)
    # truyện: no question needed, the cliffhanger may be a reveal; one that says nothing of the next episode is only a note
    q = good_story_plan()
    for e in q["episodes"]:
        e["question"] = ""
    q["episodes"][0]["open_loop"] = "Cánh cửa mở ra. Bà Phạm đứng đó, tay cầm tấm ảnh của Tùng."
    q["episodes"][1]["open_loop"] = "Đón xem nhé."
    r = series.review(q, 3, "story")
    assert r["passed"], r["issues"]
    assert any(w.startswith("Tập 2 kết bằng “Đón xem nhé.”, nhưng tập 3") for w in r["warnings"]) and not any(w.startswith("Tập 1 kết bằng") for w in r["warnings"])
    adv = next(a for a in r["advice"] if a["text"].startswith("Tập 2 kết bằng"))      # clear text + a fix the person can agree to
    assert adv["id"].startswith("a") and adv["episode"] == 3 and "người xem mở tập 3" in adv["text"].lower()
    assert "Giữ nguyên cliffhanger tập 2" in adv["fix"] and "thêm 1 beat ĐẦU TIÊN" in adv["instruction"] and "story.characters" in adv["instruction"]
    assert not series.review({**good_plan(), "episodes": [{**e, "question": ""} for e in good_plan()["episodes"]]}, 3)["passed"]   # facts: still required
    del p["story"]
    assert "Thiếu “story”" in series.review(p, 3, "story")["issues"][0]
    w = good_story_plan()
    w["episodes"][2]["beats"] = ["Một người lạ xuất hiện", "Cơn mưa lớn", "Cửa hàng đóng cửa"]
    rw = series.review(w, 3, "story")
    assert any("không có tên nhân vật nào" in x for x in rw["warnings"])
    assert any(a["episode"] == 3 and "Tùng, Vy" in a["fix"] for a in rw["advice"])


def test_story_prompt_apply_episode_and_blocks(tmp_path, monkeypatch):
    from services.creative import story
    from libs.contracts.schemas import validate
    s = _story_series(tmp_path, monkeypatch)
    pr = series.prompt(s["id"])
    assert "TRUYỆN HƯ CẤU" in pr and story.SKILL in pr and "\"beats\"" in pr and "research.facts" not in pr
    out = series.apply(s["id"], good_story_plan(), approve=True)
    assert out["state"] == "approved" and story.bible(s["id"])["characters"][0]["name"] == "Tùng"
    assert not (tmp_path / "_series" / s["id"] / "research_pool.json").exists()
    assert out["episodes"][1]["beats"][0] == "Tùng gặp chuyện 2" and out["episodes"][1]["fact_ids"] == []
    rb = series.episode_research(out, out["episodes"][1])
    assert rb["facts"] == [] and rb["story"]["beats"] == out["episodes"][1]["beats"] and "ending" not in rb["story"]
    assert rb["story"]["previously"][0].startswith("Tập 1 — ") and [a["id"] for a in rb["angles"]] == ["a1", "a2", "a3"]
    assert "ending" in series.episode_research(out, out["episodes"][2])["story"]          # only the last episode knows it
    assert series.episode_research(out, {**out["episodes"][1], "question": ""})["angles"][0]["hook"] == "Tùng gặp chuyện 2"
    with pytest.raises(ValueError):                                                     # a normal research_brief still needs 3 facts
        validate("research_brief", {k: v for k, v in rb.items() if k != "story"})
    (tmp_path / "0007").mkdir()
    (tmp_path / "0007" / "research_brief.json").write_text(json.dumps(rb, ensure_ascii=False), encoding="utf-8")
    info = series.write_episode("0007", out, out["episodes"][1])
    assert info["mode"] == "story" and info["episode"]["beats"] and story.is_story_job("0007")
    sc = series.prompt_block("0007", "script")
    assert "TRUYỆN HƯ CẤU" in sc and "CLIFFHANGER" in sc and out["episodes"][2]["question"] in sc and "trả lời đúng 1 câu hỏi" not in sc
    sp = series.prompt_block("0007", "scene_plan")
    assert "messy short black hair" in sp and "style_bible.characters" in sp
    assert "Truyện hư cấu, nhân vật không có thật" in series.prompt_block("0007", "package")
    assert series.script_issues("0007", {"sections": [{"id": "open_loop", "kind": "open_loop",
                                                       "narration": "Người đứng ở cửa là cha của Vy."}]}) == []      # a reveal, not a question
    assert "thiếu đoạn open_loop" in series.script_issues("0007", {"sections": []})[0]
    assert "KHÔNG bắt buộc là câu hỏi" in sc and "KHÔNG kể diễn biến của tập sau (vd “Tùng gặp chuyện 3”)" in sc   # S06: was told it
    brief = story.brief_patch(out, {"topic": "Tập một", "audience": "Gen Z", "duration_s": 60, "platforms": ["tiktok"], "goal": "follow"})
    validate("brief", brief)
    assert "hư cấu" in brief["constraints"][0] and "ngôn tình hài" in brief["tone"]


def test_story_stage_spec_and_script_qa(tmp_path, monkeypatch):
    from services.creative import story
    from services.orchestrator import job as jobcli
    from services.qa.qa_script import review as qa_review
    s = _story_series(tmp_path, monkeypatch)
    out = series.apply(s["id"], good_story_plan(), approve=True)
    (tmp_path / "0007").mkdir()
    series.write_episode("0007", out, out["episodes"][0])
    spec = next(st for st in jobcli.pipeline()["stages"] if st["name"] == "script")
    mine = story.stage_spec("0007", spec)
    assert mine["skill"] == "skills/directors/story_script.md" and "story" not in mine and any("beats" in r for r in mine["rules"])
    assert story.stage_spec("0099", spec) is spec                                       # not a story episode
    secs = [{"id": "s1", "kind": "hook", "start_s": 0, "end_s": 4, "curiosity_beat": True,
             "narration": "Tùng nợ hai mươi lăm phần trăm tiền tiệm.", "subtitle_text": "Tùng nợ 25% tiền tiệm."},
            {"id": "s2", "kind": "value", "start_s": 4, "end_s": 10, "curiosity_beat": True, "sources": ["f01"],
             "narration": "Vy kéo tay anh vào biệt thự.", "subtitle_text": "Vy kéo tay anh vào biệt thự."},
            {"id": "s3", "kind": "cta", "start_s": 10, "end_s": 13, "narration": "Follow nhé.", "subtitle_text": "Follow nhé."}]
    script = {"title": "t", "duration_s": 13, "sections": secs}
    brief = {"duration_s": 13}
    fiction = qa_review(script, brief, series.episode_research(out, out["episodes"][0]), 85)
    assert not [i for i in fiction["issues"] if i["level"] == "BLOCK"], fiction["issues"]
    assert any(i["rule"] == "sources" and i["level"] == "WARN" for i in fiction["issues"])
    facts = qa_review(script, brief, {"facts": [], "angles": [], "avoid": []}, 85)          # a normal job: still blocked
    assert any(i["level"] == "BLOCK" and i["rule"] in ("sources", "numbers") for i in facts["issues"])


def test_story_episode_is_told_not_asked(tmp_path, monkeypatch):
    """S06 (2026-11-25): the hook was the plan's question read out, 6–7 of 9 scenes ended on "Liệu … không?", the
    planned cliffhanger was dropped and the next episode's first beat told instead."""
    from services.creative import local_agent
    from services.qa.qa_script import review as qa_review
    s = _story_series(tmp_path, monkeypatch)
    out = series.apply(s["id"], good_story_plan(), approve=True)
    ep = out["episodes"][1]
    rb = series.episode_research(out, ep)
    assert [a["hook"] for a in rb["angles"]] == ["Tùng gặp chuyện 2", "Tùng gặp chuyện 2", "Bà Phạm nghi ngờ lần 2"]   # moments
    assert rb["story"]["question"] == ep["question"] and rb["story"]["recap"] == ep["recap"]
    (tmp_path / "0007").mkdir()
    (tmp_path / "0007" / "research_brief.json").write_text(json.dumps(rb, ensure_ascii=False), encoding="utf-8")
    series.write_episode("0007", out, ep)
    sc = series.prompt_block("0007", "script")
    assert f"kể đúng cliffhanger của kế hoạch: “{ep['open_loop']}”" in sc and "KỂ, ĐỪNG HỎI" in sc
    assert "KHÔNG đọc nguyên văn" in sc and "không dùng câu này làm hook" in sc and "mở bằng:" not in sc
    story_budget, facts_budget = local_agent.script_budget({"duration_s": 60}, story=True), local_agent.script_budget({"duration_s": 60})
    assert "ĐÚNG 3 câu" not in story_budget and "KHÔNG phải câu hỏi tu từ" in story_budget and "KHÔNG thêm câu hỏi" in story_budget
    assert "ĐÚNG 3 câu" in facts_budget and "câu hỏi tu từ" not in facts_budget                    # a facts video: unchanged

    def sec(i, kind, text):
        return {"id": f"s{i}", "kind": kind, "start_s": i * 5, "end_s": i * 5 + 5, "curiosity_beat": True,
                "narration": text, "subtitle_text": text}
    asked = [sec(0, "hook", ep["question"]), sec(1, "curiosity", "Vy kéo Tùng vào biệt thự. Liệu anh có qua ải không?"),
             *[sec(i, "value", f"Tùng làm đổ ly rượu lần {i}. Liệu anh có thoát không đây?") for i in (2, 3)],
             sec(4, "value", "Bà Phạm hỏi: “Cậu làm nghề gì?” Tùng nuốt nước bọt."), sec(5, "cta", "Follow nhé.")]
    qa = qa_review({"title": "t", "duration_s": 30, "sections": asked}, {"duration_s": 30}, rb, 85)
    rules = {i["rule"]: i for i in qa["issues"]}
    assert rules["story_questions"]["level"] == "BLOCK" and "s1, s2, s3" in rules["story_questions"]["message"]
    assert "s4" not in rules["story_questions"]["message"]                                      # a character's question is the story
    assert rules["story_hook"]["level"] == "WARN" and "câu hỏi của kế hoạch" in rules["story_hook"]["message"]
    told = [sec(0, "hook", "Tùng vừa làm đổ ly rượu lên váy bà Phạm."), sec(1, "curiosity", "Vy kéo Tùng vào biệt thự."),
            sec(2, "value", "Tùng cúi xuống lau váy. Liệu bà có tha?"), sec(3, "cta", "Follow nhé.")]
    qa = qa_review({"title": "t", "duration_s": 20, "sections": told}, {"duration_s": 20}, rb, 85)
    assert not [i for i in qa["issues"] if i["rule"] in ("story_questions", "story_hook", "hook_options")], qa["issues"]
    assert qa["metrics"]["hook_score"] >= 50                                                     # a moment, no “bạn”: not a weak hook


def test_story_hook_score_counts_a_moment_and_drops_the_viewer_address():
    from services.qa import hookscore
    moment = "Tùng vừa làm đổ ly rượu lên váy bà Phạm."
    plain, story = hookscore.score(moment), hookscore.score(moment, story=True)
    assert "nói với bạn" in plain["properties"] and "nói với bạn" not in story["properties"]
    assert story["properties"]["tò mò"] > plain["properties"]["tò mò"] and story["score"] > plain["score"]


def test_story_edit_plan_keeps_beats(tmp_path, monkeypatch):
    s = _story_series(tmp_path, monkeypatch)
    series.apply(s["id"], good_story_plan())
    eps = series.load(s["id"])["episodes"]
    eps[0]["beats"] = ["Tùng làm đổ ly nước", "Vy cười phá lên", "Bà Phạm nhíu mày"]
    out = series.edit_plan(s["id"], None, None, eps)
    assert out["state"] == "review" and not out["plan_issues"] and out["episodes"][0]["beats"][0] == "Tùng làm đổ ly nước"
    assert series.approve(s["id"])["state"] == "approved"
    eps[1]["beats"] = []
    assert any("Tập 2: cần 3–6 diễn biến" in i for i in series.edit_plan(s["id"], None, None, eps)["plan_issues"])


def test_story_plan_without_question_is_applied(tmp_path, monkeypatch):
    """`question` is optional for a story episode (QA skips it): a plan without it (or null) must be written, not crash."""
    s = _story_series(tmp_path, monkeypatch)
    p = good_story_plan()
    del p["episodes"][0]["question"]
    p["episodes"][1]["question"] = None
    assert series.review(p, 3, "story")["passed"]
    out = series.apply(s["id"], p, approve=False)
    assert out["state"] == "review" and not out["plan_issues"]
    assert [e["question"] for e in out["episodes"][:2]] == ["", ""]
    ep = series.episode_research(out, out["episodes"][0])                     # the angle hook falls back to the first beat
    assert ep["angles"][0]["hook"] == out["episodes"][0]["beats"][0]
    # the same through the planning task: model answer without question → plan written (state review), 0 exit
    s2 = series.create("chuyện khác", series.check_settings({"episodes": 3, "mode": "story"}))
    answer = f"<<<FILE series_plan.json>>>\n{json.dumps(p)}\n<<<END>>>"
    assert series_plan.plan(s2["id"], call=lambda _p, _t: (True, answer)) == 0
    assert series.load(s2["id"])["state"] == "review"


def test_plan_never_leaves_the_series_planning(tmp_path, monkeypatch):
    """Whatever goes wrong once the series is “planning” — a bug (KeyError) or a plan QA let through that series.json refuses
    (ArtifactInvalid, a ValueError) — the series ends plan_failed with the reason, not “planning” with no task."""
    from libs.contracts.schemas import ArtifactInvalid
    s = _story_series(tmp_path, monkeypatch)
    answer = lambda _p, _t: (True, f"<<<FILE series_plan.json>>>\n{json.dumps(good_story_plan())}\n<<<END>>>")
    for exc in (KeyError("question"), ArtifactInvalid("series is invalid:\n  - episodes/0/angle: too long")):
        def boom(*_a, exc=exc, **_k):
            raise exc
        monkeypatch.setattr(series, "apply", boom)
        assert series_plan.plan(s["id"], call=answer) == 1
        out = series.load(s["id"])
        assert out["state"] == "plan_failed" and type(exc).__name__ in out["plan_issues"][0], out["plan_issues"]
    assert series_plan.main([s["id"]]) == 1                                        # the CLI: same, exit 1


def test_fix_that_crashes_keeps_the_plan_as_it_was(tmp_path, monkeypatch):
    """Sửa theo đề xuất + an unexpected error: the plan shown before stays (state, advice) — like a fix the model failed."""
    from libs.contracts.schemas import ArtifactInvalid
    s = _story_series(tmp_path, monkeypatch)
    bad = good_story_plan()
    bad["episodes"][1]["open_loop"] = "Điện thoại rung lên."
    before = series.apply(s["id"], bad, approve=False)
    assert before["plan_advice"]
    answer = lambda _p, _t: (True, f"<<<FILE series_plan.json>>>\n{json.dumps(good_story_plan())}\n<<<END>>>")

    def boom(*_a, **_k):
        raise ArtifactInvalid("series is invalid")
    monkeypatch.setattr(series, "apply", boom)
    assert series_plan.plan(s["id"], call=answer, fix=[]) == 1
    d = series.load(s["id"])
    assert d["state"] == "review" and d["plan_advice"] == before["plan_advice"] and "ArtifactInvalid" in d["plan_warnings"][0]


def test_apply_cuts_fields_to_the_schema_and_writes_nothing_when_refused(tmp_path, monkeypatch):
    """QA does not check lengths: a long question / angle / title is cut to series.schema.json (no ArtifactInvalid);
    a plan series.json still refuses leaves story_bible.json as it was."""
    from services.creative import story
    from libs.contracts.schemas import ArtifactInvalid
    s = _story_series(tmp_path, monkeypatch)
    p = good_story_plan()
    p["episodes"][0].update(question="Tùng " * 80, angle="hài " * 200, title="Tập dài " * 30)
    out = series.apply(s["id"], p, approve=False)
    e = out["episodes"][0]
    assert (len(e["question"]), len(e["angle"]), len(e["title"])) == (300, 500, 120)
    first = story.bible(s["id"])
    q = good_story_plan()
    q["story"]["logline"] = "Một logline khác hẳn"
    q["hashtag"] = "#Không Hợp Lệ"                                               # schema pattern ^#[a-z0-9]{3,40}$ → refused
    with pytest.raises(ArtifactInvalid):
        series.apply(s["id"], q, approve=False)
    assert story.bible(s["id"]) == first                                          # nothing written


def test_check_music_and_label(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_MUSIC_DIR", str(tmp_path / "lib"))
    (tmp_path / "lib").mkdir()
    (tmp_path / "lib" / "a.mp3").write_bytes(b"x")
    assert series.check_music("") is None and series.check_music("ai") == "ai" and series.check_music("library") == "library"
    assert series.check_music("a.mp3") == "a.mp3"
    for bad in ("b.mp3", "../a.mp3", "a.txt"):
        with pytest.raises(ValueError):
            series.check_music(bad)
    assert series.music_label({"music": None}) == "Theo config: AI tạo (ACE-Step)"
    assert series.music_label({"music": None}, "file").startswith("Theo config: thư viện")
    assert series.music_label({"music": "a.mp3"}) == "Thư viện: a.mp3"


def test_set_mode_switches_kind_and_keeps_the_old_plan(tmp_path, monkeypatch):
    """S06: made as facts by an old server, the person wants a story — switch while no episode is made."""
    from services.creative import story
    from services.orchestrator import versions
    s = _series(tmp_path, monkeypatch, engine="local", model="api:a:gemini", voice="Mai Anh")
    series.apply(s["id"], good_plan())
    d = series.set_mode(s["id"], "story")
    assert (d["state"], d["settings"]["mode"], d["episodes"], "title" in d) == ("draft", "story", [], False)
    assert (d["settings"]["voice"], d["settings"]["model"], d["settings"]["episodes"]) == ("Mai Anh", "api:a:gemini", 3)   # settings stay
    assert series.pool(s["id"]) is None and story.bible(s["id"]) is None
    kept = versions.list_versions(f"{series.DIR}/{s['id']}", "plan")
    assert kept and "research_pool.json" in kept[0]["files"] and "kiến thức có nguồn → truyện nhiều tập" in kept[0]["note"]
    assert "TRUYỆN HƯ CẤU" in series.prompt(s["id"])                                 # the next plan is a story
    with pytest.raises(ValueError, match="đã là series truyện"):
        series.set_mode(s["id"], "story")
    with pytest.raises(ValueError):
        series.set_mode(s["id"], "poem")
    series.apply(s["id"], good_story_plan(), approve=True)
    d = series.load(s["id"])
    d["episodes"][0]["job"] = "0007"                                                  # an episode is made: no switch any more
    series.save(d)
    with pytest.raises(ValueError, match="không đổi loại series"):
        series.set_mode(s["id"], "facts")


def test_plan_waits_out_a_provider_hiccup(tmp_path, monkeypatch):
    """S06: “[error] … 503 — provider đang lỗi” failed the plan at once. Now: wait 30 s, 90 s, call again."""
    s = _series(tmp_path, monkeypatch, engine="local", model="api:a:gemini")
    answers = iter([(False, "[error] OpenAIAPIError: Error code: 503 — provider đang lỗi (503)"), (False, "[error] 429 rate limit"),
                    (True, f"<<<FILE series_plan.json>>>\n{json.dumps(good_plan())}\n<<<END>>>")])
    waits = []
    assert series_plan.plan(s["id"], call=lambda p, t: next(answers), sleep=waits.append) == 0
    assert waits == [30, 90] and series.load(s["id"])["state"] == "review"
    waits.clear()
    assert series_plan.plan(s["id"], call=lambda p, t: (False, "[error] 503 provider đang lỗi"), retries=0, sleep=waits.append) == 1
    d = series.load(s["id"])
    assert waits == [30, 90] and d["state"] == "plan_failed" and "Engine & model" in d["plan_issues"][0]
    waits.clear()
    assert series_plan.plan(s["id"], call=lambda p, t: (False, "[auth] sai key"), retries=0, sleep=waits.append) == 1
    assert waits == [] and "Engine & model" not in series.load(s["id"])["plan_issues"][0]       # not transient: no wait
    waits.clear()                                                                          # a timeout already cost its whole wait: no 2nd call
    calls = []
    assert series_plan.plan(s["id"], call=lambda p, t: calls.append(1) or (False, "[timeout] local-ai-agent không trả lời sau 1800s"),
                            retries=0, sleep=waits.append) == 1
    assert waits == [] and len(calls) == 1 and "Engine & model" in series.load(s["id"])["plan_issues"][0]


def test_set_engine_for_the_plan_and_the_episodes_not_made(tmp_path, monkeypatch):
    from services.notify import line_api
    from services.orchestrator import series_run
    from services.orchestrator.runner import Runner
    from services.orchestrator.store import Store
    from services.creative import engine
    s = _series(tmp_path, monkeypatch, engine="local", model="api:a:gemini")
    data = series.apply(s["id"], good_plan(), approve=True)
    store = Store(tmp_path / "studio.db")
    r = Runner(store, line_api.LineClient(None), "https://x", "k", script=lambda a, l: 0)
    for jid, st in (("0005", "done"), ("0006", "failed")):
        (tmp_path / jid).mkdir()
        store.add(jid, "ui")
        store.update(jid, state=st)
    data["episodes"][0].update(job="0005", status="done")
    data["episodes"][1].update(job="0006", status="failed")
    series.save(data)
    out, jobs = series_run.set_engine(r, s["id"], {"engine": "local", "model": "api:a:x", "fallback_models": ["api:a:y"]})
    assert engine.job_plan("0006") == {"engine": "local", "model": "api:a:x", "fallback_models": ["api:a:y"]} and out["settings"]["fallback_models"] == ["api:a:y"]
    out, jobs = series_run.set_engine(r, s["id"], {"engine": "claude", "claude_model": "sonnet"})
    assert (out["settings"]["engine"], out["settings"]["claude_model"], out["settings"]["model"]) == ("claude", "sonnet", None)
    assert jobs == ["0006"] and engine.job_plan("0006") == {"engine": "claude", "claude_model": "sonnet"} and engine.job_plan("0005") == {}
    engine.save_job_plan("0006", {"engine": "claude", "stages": {"script": {"engine": "local", "model": "api:a:z"}}})
    series_run.set_engine(r, s["id"], {"engine": "local", "model": "api:a:x"})            # the job's own per-step override stays
    assert engine.job_plan("0006") == {"engine": "local", "model": "api:a:x", "stages": {"script": {"engine": "local", "model": "api:a:z"}}}
    out, _ = series_run.set_engine(r, s["id"], {})                                       # back to config / machine
    assert out["settings"]["engine"] is None and engine.job_plan("0006") == {"stages": {"script": {"engine": "local", "model": "api:a:z"}}}
    engine.save_job_plan("0006", {})
    series.set_state(s["id"], "done")
    with pytest.raises(ValueError, match="không đổi engine"):
        series_run.set_engine(r, s["id"], {})


def test_fix_by_advice_edits_only_what_was_agreed(tmp_path, monkeypatch):
    """S06: “Tập 2 kết bằng … hôn phu” → đề xuất → the person agrees → the model edits that, the plan comes back for review."""
    from services.orchestrator import tasks as T
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    s = series.create("Chàng khờ", series.check_settings({"episodes": 3, "mode": "story", "engine": "local", "model": "api:a:g",
                                                         "review_plan": False}))
    bad = good_story_plan()
    bad["episodes"][1]["open_loop"] = "Điện thoại rung, màn hình hiện tên 'Hôn phu tương lai'."
    out = series.apply(s["id"], bad, approve=False)
    adv = out["plan_advice"]
    assert len(adv) == 1 and adv[0]["episode"] == 3 and adv[0]["id"] == "a1"
    spec = T.KINDS["series_plan"].build({"series": s["id"], "fix": ["a1"]})
    assert spec.argv[-1] == "--fix=a1" and spec.title.startswith("Sửa kế hoạch")
    assert T.KINDS["series_plan"].build({"series": s["id"], "fix": []}).argv[-1] == "--fix=all"
    for wrong in (["a9"], ["x; rm"], "a1"):
        with pytest.raises(T.TaskError):
            T.KINDS["series_plan"].build({"series": s["id"], "fix": wrong})
    fixed = good_story_plan()
    fixed["episodes"][1]["open_loop"] = bad["episodes"][1]["open_loop"]
    fixed["episodes"][2]["beats"] = ["Vy tắt máy: Hôn phu tương lai là Khôi, tối nay đến", *fixed["episodes"][2]["beats"][:2]]
    seen = []
    answer = lambda p, t: seen.append(p) or (True, f"<<<FILE series_plan.json>>>\n{json.dumps(fixed)}\n<<<END>>>")
    assert series_plan.plan(s["id"], call=answer, fix=["a1"]) == 0
    assert "SỬA THEO ĐỀ XUẤT" in seen[0] and "thêm 1 beat ĐẦU TIÊN" in seen[0] and "Hôn phu tương lai" in seen[0]   # current plan sent
    d = series.load(s["id"])
    assert d["state"] == "review" and d["plan_advice"] == [] and d["episodes"][2]["beats"][0].startswith("Vy tắt máy")   # review, even w/o review_plan
    # a fix that fails keeps the plan as it was (still approvable)
    series.apply(s["id"], bad, approve=False)
    assert series_plan.plan(s["id"], call=lambda p, t: (False, "[auth] sai key"), fix=[]) == 1
    d = series.load(s["id"])
    assert d["state"] == "review" and not d["plan_issues"] and d["plan_warnings"][0].startswith("Chưa sửa được theo đề xuất")
    assert d["episodes"][1]["open_loop"] == bad["episodes"][1]["open_loop"] and d["plan_advice"]
    assert series_plan.plan(s["id"], call=answer, fix=["a7"]) == 1                     # advice gone / unknown


def test_plan_switches_to_a_fallback_model(tmp_path, monkeypatch):
    """S06: gemini-3.1-flash-lite 503 → the series' model dự phòng writes the plan at once (no 30 s / 90 s wait)."""
    from services.creative import local_agent
    s = _series(tmp_path, monkeypatch, engine="local", model="api:a:gemini-3.1-flash-lite", fallback_models=["api:a:gemini-2.5-flash"])
    assert s["settings"]["fallback_models"] == ["api:a:gemini-2.5-flash"]
    assert series.plan_engine(s["settings"], {})["fallbacks"] == ["api:a:gemini-2.5-flash"]
    used = []

    def http(prompt, timeout_s, model, job, stage):
        used.append(model)
        if model.endswith("lite"):
            return {"ok": False, "model": model, "error_kind": "error", "error": "OpenAIAPIError: Error code: 503 — provider đang lỗi"}
        return {"ok": True, "model": model, "text": f"<<<FILE series_plan.json>>>\n{json.dumps(good_plan())}\n<<<END>>>"}
    monkeypatch.setattr(local_agent, "_complete_http", http)
    waits = []
    assert series_plan.plan(s["id"], sleep=waits.append) == 0
    d = series.load(s["id"])
    assert used == ["api:a:gemini-3.1-flash-lite", "api:a:gemini-2.5-flash"] and waits == []
    assert d["state"] == "review" and d["plan_warnings"][0].startswith("Lập bằng model dự phòng — model chính gemini-3.1-flash-lite lỗi")
    with pytest.raises(ValueError):
        series.check_settings({"fallback_models": ["a", "b", "c", "d"]})



OUTLINE = """Nhân vật:
- Tùng (24 tuổi): bán bánh mì đầu hẻm, thật thà. Tóc rối, áo polo xanh bạc màu.
- Vy – tiểu thư nhà họ Phạm, lanh lợi.
Tên: Khôi, hôn phu sắp đặt của Vy
Bối cảnh: Sài Gòn bây giờ
Tập 1: Vy chọn Tùng làm bạn trai giả.
Kết: Vy chọn Tùng thật."""


def test_outline_is_the_main_source_of_a_story_plan(tmp_path, monkeypatch):
    """Nhân vật & phác thảo: kept on the series, in the planning prompt as the source to follow, checked by QA."""
    from services.creative import story
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    s = series.create("Chàng khờ và tiểu thư", series.check_settings({"episodes": 3, "mode": "story"}), OUTLINE + "\n\n\n\n  ")
    assert s["outline"] == OUTLINE                                                    # cleaned, line breaks kept
    pr = series.prompt(s["id"])
    assert "# PHÁC THẢO CỦA TÁC GIẢ — BÁM SÁT" in pr and "Giữ ĐÚNG tên, vai, tính cách" in pr and "Tóc rối, áo polo xanh" in pr
    assert pr.index("PHÁC THẢO CỦA TÁC GIẢ") < pr.index("# SKILL")
    with pytest.raises(ValueError):
        series.clean_outline("x" * 12001)
    assert story.outline_names(OUTLINE) == ["Tùng", "Vy", "Khôi"]                    # not “Nhân vật”, “Bối cảnh”, “Tập 1”, “Kết”
    r = series.review(good_story_plan(), 3, "story", OUTLINE)                          # the plan has Tùng + Vy, not Khôi
    adv = [a for a in r["advice"] if "Khôi" in a["text"]]
    assert r["passed"] and len(adv) == 1 and "story.characters phải có nhân vật “Khôi”" in adv[0]["instruction"]
    assert not [a for a in series.review(good_story_plan(), 3, "story")["advice"] if "Khôi" in a["text"]]   # no outline: no check
    out = series.apply(s["id"], good_story_plan())
    assert any("Khôi" in a["text"] for a in out["plan_advice"])
    assert series.set_outline(s["id"], "")["outline"] is None and "# PHÁC THẢO CỦA TÁC GIẢ — BÁM SÁT" not in series.prompt(s["id"])
    f = series.create("Giấc ngủ", series.check_settings({"episodes": 3}), "Tập 1 về cà phê")
    assert "dàn ý / ghi chú của tác giả" in series.prompt(f["id"])


def _docx(body: str) -> bytes:
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", '<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w='
                   '"http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>' + body + "</w:body></w:document>")
    return buf.getvalue()


def test_outline_from_a_file():
    """Nhân vật & phác thảo from .txt / .md / .docx — the text only, nothing saved."""
    from services.creative import outline_file as of
    assert of.extract("a.txt", "Tùng: bán bánh mì\r\n\r\n\r\n\r\nVy: tiểu thư  ".encode("utf-8")) == "Tùng: bán bánh mì\n\nVy: tiểu thư"
    assert of.extract("a.md", "\ufeff# Truyện".encode("utf-8")) == "# Truyện"
    assert of.extract("a.TXT", "Tùng".encode("utf-16")) == "Tùng"
    doc = _docx('<w:p><w:r><w:t>Nhân vật:</w:t></w:r></w:p>'
                '<w:p><w:pPr><w:numPr><w:ilvl w:val="0"/></w:numPr></w:pPr><w:r><w:t>Tùng (24 tuổi):</w:t></w:r><w:r><w:t xml:space="preserve"> bán bánh mì</w:t></w:r></w:p>'
                '<w:p><w:r><w:t>Tập 1</w:t><w:tab/><w:t>gặp Vy</w:t><w:br/><w:t>dòng 2</w:t></w:r></w:p>')
    assert of.extract("phac-thao.docx", doc) == "Nhân vật:\n- Tùng (24 tuổi): bán bánh mì\nTập 1\tgặp Vy\ndòng 2"
    bad = _docx("").replace(b"<?xml", b'<!DOCTYPE x [<!ENTITY a "aaaa">]><?xml'[:0] + b"<?xml")
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", '<!DOCTYPE lol [<!ENTITY a "x">]><w:document xmlns:w="w">&a;</w:document>')
    for name, data in (("a.docx", buf.getvalue()), ("a.docx", b"not a zip"), ("a.pdf", b"%PDF"), ("a", b"x"),
                       ("a.txt", b"x" * (of.MAX_FILE_BYTES + 1))):
        with pytest.raises(of.OutlineFileError):
            of.extract(name, data)
    assert bad                                                                       # (a valid empty docx builds)
    # DOCTYPE hidden in a UTF-16 document.xml, and a docx whose data is damaged (CRC): refused, not a crash
    u16 = io.BytesIO()
    with zipfile.ZipFile(u16, "w") as z:
        z.writestr("word/document.xml", '<!DOCTYPE lol [<!ENTITY a "x">]><w:document xmlns:w="w">&a;</w:document>'.encode("utf-16"))
    with pytest.raises(of.OutlineFileError, match="DOCTYPE"):
        of.extract("a.docx", u16.getvalue())
    damaged = bytearray(_docx('<w:p><w:r><w:t>Tùng đây là một đoạn dài để file không bị nén quá nhỏ</w:t></w:r></w:p>'))
    damaged[damaged.index(b"<w:document") + 80] ^= 0xFF                              # flip a byte inside the stored XML
    with pytest.raises(of.OutlineFileError):
        of.extract("a.docx", bytes(damaged))


def test_agent_chat_plans_with_cli(tmp_path, monkeypatch, capsys):
    """Engine Agent chat: the agent runs --print-prompt, writes its answer, --answer → QA → plan (or the errors to fix)."""
    from services.creative import series_plan
    s = _series(tmp_path, monkeypatch)
    sid = s["id"]
    assert series_plan.main([sid, "--print-prompt"]) == 0
    out = capsys.readouterr().out
    assert f"# SERIES {sid}" in out and "<<<FILE series_plan.json>>>" in out and "được tra web" in out
    ans = tmp_path / "answer.md"
    ans.write_text("chưa có kế hoạch", encoding="utf-8")
    assert series_plan.main([sid, "--answer", str(ans)]) == 1
    assert "chưa đạt QA" in capsys.readouterr().out and series.load(sid)["state"] == "plan_failed"
    assert series_plan.main([sid, "--print-prompt"]) == 0
    again = capsys.readouterr().out
    assert "LỖI CẦN SỬA" in again and "chưa có kế hoạch" in again                      # the failed answer + what to fix
    ans.write_text("<<<FILE series_plan.json>>>\n" + json.dumps(good_plan(), ensure_ascii=False) + "\n<<<END>>>", encoding="utf-8")
    assert series_plan.main([sid, "--answer", str(ans)]) == 0
    assert "✔ Kế hoạch" in capsys.readouterr().out
    d = series.load(sid)
    assert d["state"] == "review" and len(d["episodes"]) == 3 and not d["plan_issues"]
    assert series_plan.main([sid, "--answer", str(tmp_path / "missing.md")]) == 1        # no file: an error, not a crash
    assert "--answer projects/_series/" in series_plan.agent_prompt(sid)


def test_story_pictures_keep_the_face_and_dress_for_the_scene(tmp_path, monkeypatch):
    """S06 (2026-11-25): one `look` with face + clothes + smile in every picture → the same blue polo at a gala dinner, and
    a new face in every scene (a seed per scene). Now: the face verbatim, clothes per scene, one seed per character."""
    from services.creative import local_agent
    from services.creative import story
    from services.media import images
    old = {"name": "Nam", "look": "a 24-year-old Vietnamese man, messy short black hair, faded blue polo shirt, warm clumsy smile"}
    assert story.face_of(old) == "a 24-year-old Vietnamese man, messy short black hair"
    assert story.outfit_of(old) == "faded blue polo shirt" and story.outfit_of({**old, "outfit": "white apron"}) == "white apron"
    s = _story_series(tmp_path, monkeypatch)
    plan = good_story_plan()
    assert "polo shirt" in plan["story"]["characters"][0]["look"]                                 # an S06-style bible
    out = series.apply(s["id"], plan, approve=True)
    jobs = {}
    for k, jid in ((0, "0007"), (1, "0008")):
        (tmp_path / jid).mkdir()
        rb = series.episode_research(out, out["episodes"][k])
        (tmp_path / jid / "research_brief.json").write_text(json.dumps(rb, ensure_ascii=False), encoding="utf-8")
        series.write_episode(jid, out, out["episodes"][k])
        jobs[jid] = rb
    tung = jobs["0007"]["story"]["characters"][0]
    assert "polo" not in tung["look"] and "smile" not in tung["look"] and tung["outfit"] == "faded blue polo shirt"
    sp = series.prompt_block("0007", "scene_plan")
    assert "MẶT + TÓC" in sp and "wearing <trang phục hợp cảnh>" in sp and "polo shirt, clumsy" not in sp
    # a job made before (its research brief still has face + clothes + smile): the old look becomes the face
    old_p = story.face_prompt(f"Nam, {old['look']}, sweating at a gala dinner table, close-up", old)
    assert old_p == "Nam, a 24-year-old Vietnamese man, messy short black hair, wearing faded blue polo shirt, sweating at a gala dinner table, close-up"
    scenes = [{"id": "s01", "visual_type": "ai_image", "prompt": f"Tùng, {tung['look']}, wearing a black tuxedo, bowing to Vy"},
              {"id": "s02", "visual_type": "ai_image", "prompt": "Tùng, pushing a bread cart down a rainy alley"},
              {"id": "s03", "visual_type": "text_card", "prompt": ""}]
    (tmp_path / "0007" / "scene_plan.json").write_text(json.dumps({"style_bible": {"look": "photoreal"}, "scenes": scenes},
                                                                  ensure_ascii=False), encoding="utf-8")
    assert local_agent.apply_character("0007") == 1
    got = json.loads((tmp_path / "0007" / "scene_plan.json").read_text(encoding="utf-8"))
    p2, p3 = (x["prompt"] for x in got["scenes"][:2])
    assert p2 == scenes[0]["prompt"]                                                               # the scene's clothes are kept
    assert p3.startswith(f"Tùng, {tung['look']}, wearing faded blue polo shirt, pushing")            # nothing said → everyday
    assert got["style_bible"]["characters"][0] == {"name": "Tùng", "description": tung["look"]}
    # one seed per character, the same in every episode; another character, another seed; a normal job: per scene
    _, s7 = story.scene_image("0007", p3)
    _, s8 = story.scene_image("0008", "Tùng, eating bread alone at night")
    _, vy = story.scene_image("0007", "Vy, laughing on a balcony")
    assert s7 == s8 and s7 != vy and story.scene_image("0099", "Tùng, eating") == ("Tùng, eating", None)
    cmd, seed, _ = images.scene_command("0007", got["scenes"][1], "o.png", None, macos=False, low_ram=False)
    assert seed == s7 and tung["look"] in " ".join(cmd)


def test_enforce_faces_leaves_reused_pictures_without_a_prompt():
    """Job 0055 (2026-12-09): a long story reuses pictures (`same_image_as`, no prompt); enforce_faces wrote
    `prompt: null` on 83 of them → scene_plan.json failed its schema, and each one counted as changed."""
    from services.creative import story
    nora = {"name": "Nora", "look": "a 34-year-old woman, grey eyes, long dark hair", "outfit": "navy wool coat"}
    plan = {"scenes": [{"id": "s01", "visual_type": "ai_image", "prompt": "Nora, climbing the lighthouse stairs"},
                       {"id": "s02", "visual_type": "ai_image", "same_image_as": "s01", "motion": "zoom_out"},
                       {"id": "s03", "visual_type": "ai_image", "prompt": ""},
                       {"id": "s04", "visual_type": "text_card", "text": "Footprints"}]}
    assert story.enforce_faces(plan, [nora]) == 1
    s1, s2, s3, s4 = plan["scenes"]
    assert s1["prompt"].startswith("Nora, a 34-year-old woman, grey eyes, long dark hair, wearing navy wool coat, climbing")
    assert "prompt" not in s2 and s3["prompt"] == "" and "prompt" not in s4


def test_a_home_page_is_not_a_source_and_a_cancelled_plan_does_not_stay_planning(tmp_path, monkeypatch):
    from services.qa import link_check
    assert link_check.generic("https://www.jneurosci.org/") == "home" and link_check.generic("https://academic.oup.com/jmammal") == "section"
    assert link_check.generic("https://www.ncbi.nlm.nih.gov/pmc/") == "section" and link_check.generic("https://who.int/x1") is None
    assert link_check.generic("https://en.wikipedia.org/wiki/Cheek_pouch") is None and link_check.generic("https://x.org/?id=3") is None
    ok = {"state": "ok", "note": "", "code": 200}
    issues, warns = link_check.issues_from([{"fact": "f08", "url": "https://www.jneurosci.org/", **ok},
                                            {"fact": "f05", "url": "https://academic.oup.com/jmammal", **ok}])
    assert any("f08" in i and "trang chủ" in i for i in issues) and any("f05" in w and "mục chung" in w for w in warns)
    from services.orchestrator import tasks as T
    s = _series(tmp_path, monkeypatch)
    series.set_state(s["id"], "planning")
    T._after_stop({"kind": "series_plan", "params": {"series": s["id"]}})
    d = series.load(s["id"])
    assert d["state"] == "plan_failed" and "huỷ" in d["plan_issues"][0]
    series.apply(s["id"], good_plan(), approve=False)
    series.set_state(s["id"], "planning")
    T._after_stop({"kind": "series_plan", "params": {"series": s["id"]}})
    assert series.load(s["id"])["state"] == "review"                       # a replan cancelled: the old plan is still there
    T._after_stop({"kind": "beat_split", "params": {}})                    # other kinds: nothing


def test_plan_stopped_midway_is_not_left_planning(tmp_path, monkeypatch):
    """S11 (2026-12-07): Ctrl+C while the model was thinking left the series “planning” for ever."""
    s = _series(tmp_path, monkeypatch)

    def model(_p, _t):
        raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        series_plan.plan(s["id"], call=model)
    out = series.load(s["id"])
    assert out["state"] == "plan_failed" and "dừng giữa chừng" in out["plan_issues"][0]


def test_a_run_keeps_the_model_that_answered():
    """S11: the main model timed out (300 s) every try, the fallback answered — later tries start with the fallback."""
    eng = {"engine": "local", "model": "api:a:gemini", "fallbacks": ["api:b:gemini", "api:c:gpt"]}
    assert series_plan.stick_to(eng, "api:b:gemini") == {"engine": "local", "model": "api:b:gemini",
                                                         "fallbacks": ["api:a:gemini", "api:c:gpt"]}
