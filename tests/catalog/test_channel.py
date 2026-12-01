import json
from pathlib import Path

import pytest

from services.catalog import channel
from libs.contracts.schemas import validate


def _profile(**over) -> dict:
    p = json.loads(json.dumps(channel.TEMPLATE))
    p.pop("draft")                                        # a reviewed profile (the template itself is a draft)
    p.update(over)
    return p


def _write(cid: str, prof: dict) -> None:
    f = channel.path(cid)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(prof, ensure_ascii=False), encoding="utf-8")


def _job(tmp_path: Path, jid: str = "0003", **brief) -> Path:
    j = tmp_path / jid
    j.mkdir(parents=True, exist_ok=True)
    (j / "brief.json").write_text(json.dumps({"topic": "Giấc ngủ", "audience": "Gen Z", "duration_s": 60,
                                              "platforms": ["tiktok"], "goal": "follow", **brief}, ensure_ascii=False))
    return j


def test_template_is_valid_and_init_refuses_to_overwrite(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    validate("channel", channel.TEMPLATE)
    assert channel.main(["init"]) == 0 and channel.load("main")["name"] == "Tên kênh"
    assert channel.load("main")["draft"] is True and channel.load("main")["hashtags"] == []   # no placeholder hashtag
    assert channel.main(["init"]) == 1
    _job(tmp_path, "0003")
    assert channel.for_job("0003") is None and channel.prompt_block("0003", "script") == ""     # a draft applies to nothing
    assert channel.default_for_new_job() is None
    assert channel.main(["ready"]) == 0 and "draft" not in channel.load("main")
    assert channel.for_job("0003")["name"] == "Tên kênh" and channel.default_for_new_job() == "main"
    with pytest.raises(ValueError):
        channel.path("../x")


def test_job_channel_from_brief_else_default_and_prompt_blocks(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    _write("main", _profile(name="Ngủ Ngon"))
    _write("tech", _profile(name="Công Nghệ", hashtags=["#congnghe"]))
    _job(tmp_path, "0003")
    _job(tmp_path, "0004", channel="tech")
    assert channel.id_for_job("0003") == "main" and channel.id_for_job("0004") == "tech"
    script = channel.prompt_block("0003", "script")
    assert "# KÊNH “Ngủ Ngon”" in script and "KHÔNG BAO GIỜ dùng: cực kỳ" in script and "CTA" in script
    assert "style_bible.look" in channel.prompt_block("0003", "scene_plan")
    assert "#congnghe" in channel.prompt_block("0004", "package")
    assert channel.prompt_block("0003", "edit") == ""
    _job(tmp_path, "0005", channel="none")
    assert channel.prompt_block("0005", "script") == ""                 # no profile file → nothing changes


def test_series_episode_uses_series_channel(tmp_path: Path, monkeypatch):
    from services.creative import series
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    _write("tech", _profile(name="Công Nghệ"))
    data = series.create("AI trong đời sống", series.check_settings({"episodes": 3, "channel": "tech"}))
    j = _job(tmp_path, "0006")
    (j / "series_episode.json").write_text(json.dumps({"series": data["id"], "n": 1}), encoding="utf-8")
    assert channel.id_for_job("0006") == "tech"


def test_banned_words_and_brand_hashtags_in_qa(tmp_path: Path, monkeypatch):
    from services.qa.qa_script import review
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    _write("main", _profile(hashtags=["#ngungon"]))
    secs = [{"id": "hook", "kind": "hook", "start_s": 0, "end_s": 4, "narration": "Điều này cực kỳ quan trọng với bạn.", "subtitle_text": "x"},
            {"id": "cta", "kind": "cta", "start_s": 4, "end_s": 8, "narration": "Follow nhé.", "subtitle_text": "x"}]
    r = review({"title": "t", "duration_s": 8, "sections": secs}, {"duration_s": 8}, {"facts": [], "avoid": []})
    hit = [i for i in r["issues"] if i["rule"] == "channel"]
    assert hit and "cực kỳ" in hit[0]["message"] and hit[0]["level"] == "WARN"
    assert channel.banned_hits("Siêu cực kỳ!", channel.load("main")) == ["cực kỳ"]
    assert channel.banned_hits("cực kỳnh", channel.load("main")) == []          # whole words only
    _job(tmp_path, "0003")
    miss = channel.caption_issues("0003", {"TikTok": {"giacngu", "genz"}, "YouTube": {"ngungon"}})
    assert miss == ["TikTok: thiếu hashtag kênh #ngungon (tính trong 10 hashtag)"]


def test_channel_voice_only_for_jobs_made_for_the_channel(tmp_path: Path, monkeypatch):
    from services.media import voice_choice
    from services.orchestrator import job as jobcli
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    _job(tmp_path, "0002")                                   # made before the channel had a profile
    _write("main", _profile(tts_voice="Mai Anh"))
    _job(tmp_path, "0003", channel="main")
    r = voice_choice.resolve("0003", {"voice": "Trúc Ly"})
    assert (r["voice"], r["source"]) == ("Mai Anh", "channel")
    old = voice_choice.resolve("0002", {"voice": "Trúc Ly"})   # old job: not re-voiced by the new channel voice
    assert (old["voice"], old["source"]) == ("Trúc Ly", "config")
    jobcli.main(["new", "Chủ đề mới", "--audience", "Gen Z", "--id", "0004"])   # a new job records the default channel
    assert json.loads((tmp_path / "0004" / "brief.json").read_text())["channel"] == "main"
    assert voice_choice.resolve("0004", {"voice": "Trúc Ly"})["voice"] == "Mai Anh"
    _write("main", _profile(tts_voice=None))
    assert voice_choice.resolve("0003", {"voice": "Trúc Ly"})["source"] == "config"


def test_the_one_ready_channel_is_the_default_and_a_series_keeps_made_episodes(tmp_path: Path, monkeypatch):
    from services.orchestrator import series_run
    from services.creative import series
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    _write("tre-em", _profile(name="Trẻ em"))
    assert channel.configured_default() == "main" and channel.default_id() == "tre-em"          # no "main" profile
    _write("main", {**_profile(name="Main"), "draft": True})
    assert channel.default_id() == "tre-em"                                                      # a draft main: still tre-em
    _write("khac", _profile(name="Khác"))
    assert channel.default_id() == "main"                                                        # two ready: the config says
    s = series.create("Thói quen tốt cho bé", series.check_settings({"episodes": 3, "channel": "tre-em"}))
    data = series.load(s["id"])
    _job(tmp_path, "0003")
    data["episodes"] = [{"n": 1, "title": "Tập một của bé", "question": "Bé ngủ trưa bao lâu?", "angle": "kể nhẹ nhàng", "fact_ids": [], "recap": "", "open_loop": "",
                         "job": "0003", "status": "done"}]
    series.save(data)
    out, pinned = series_run.set_channel(s["id"], "khac")
    assert out["settings"]["channel"] == "khac" and pinned == ["0003"]
    assert json.loads((tmp_path / "0003" / "brief.json").read_text())["channel"] == "tre-em"       # made for tre-em: stays


def test_a_finished_series_can_join_a_channel(tmp_path: Path, monkeypatch):
    from services.orchestrator import series_run
    from services.creative import series
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    _write("tre-em", _profile(name="Trẻ em"))
    s = series.create("Giải mã tuổi lên 3", series.check_settings({"episodes": 3}))
    data = series.load(s["id"])
    _job(tmp_path, "0011")
    data["episodes"] = [{"n": 1, "title": "Tập một của bé", "question": "Bé ngủ trưa bao lâu?", "angle": "kể nhẹ nhàng",
                         "fact_ids": [], "recap": "", "open_loop": "", "job": "0011", "status": "done"}]
    data["state"] = "done"
    series.save(data)
    (tmp_path / "0011" / "series_episode.json").write_text(json.dumps({"series": s["id"], "n": 1}), encoding="utf-8")
    out, pinned = series_run.set_channel(s["id"], "tre-em")
    assert out["state"] == "done" and out["settings"]["channel"] == "tre-em" and pinned == []    # no old channel to keep
    assert channel.explicit_id("0011") == "tre-em"                                              # its episode belongs to it now
    data = series.load(s["id"])
    data["state"] = "cancelled"
    series.save(data)
    assert series_run.set_channel(s["id"], None)[0]["settings"]["channel"] is None      # a cancelled one: a label too
