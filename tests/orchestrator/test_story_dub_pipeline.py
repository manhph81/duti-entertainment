"""Pipeline story-dub (ADR-0059, PLAN U1g D1): brief + story.md, the yaml's `tool:` steps the runner runs itself, the
pipeline's own gates (source, lines), what a change makes stale — and the cartoon still runs from its yaml as before."""
import json
from pathlib import Path

import pytest

from libs.contracts import dub, pipeline
from libs.contracts.schemas import validate
from services.notify import line_api
from services.orchestrator import auto_approve, checkpoint, invalidate, job as jobcli, runner as R
from services.orchestrator.store import Store

ROOT = Path(__file__).resolve().parents[2]
STORY = ROOT / "docs" / "prompts" / "story.md"
BRIEF = {"topic": "Người vợ bị phụ bạc", "audience": "Người nghe truyện", "duration_s": 540, "language": "vi",
         "platforms": ["tiktok", "reels", "shorts"], "goal": "Nghe trọn truyện", "pipeline": "story-dub", "aspect": "16:9",
         "dub": {"video_id": "dQw4w9WgXcQ", "licence": "mine"}}


# ---------- brief + story ----------

def test_a_story_dub_brief_is_valid_up_to_720_s_without_mode():
    validate("brief", {**BRIEF, "duration_s": 720})
    validate("brief", {**BRIEF, "dub": {"beat_id": "20261130-101500-ab12", "licence": "private", "fit_mode": "crop",
                                        "music_db": -18, "subtitles": False, "start_s": 3, "end_s": 400}})


@pytest.mark.parametrize("bad", [
    {"dub": None},                                                           # story-dub needs dub
    {"dub": {"video_id": "dQw4w9WgXcQ", "beat_id": "20261130-101500-ab12", "licence": "mine"}},   # one source only
    {"dub": {"video_id": "dQw4w9WgXcQ"}},                                    # licence required
    {"dub": {"video_id": "dQw4w9WgXcQ", "licence": "stolen"}},
    {"mode": "story"},                                                       # not a 📖 story job
    {"duration_s": 721},
])
def test_a_bad_story_dub_brief_is_refused(bad):
    brief = {k: v for k, v in {**BRIEF, **bad}.items() if v is not None}
    with pytest.raises(ValueError):
        validate("brief", brief)


def test_dub_is_refused_on_other_pipelines_and_short_videos_keep_180_s():
    other = {k: v for k, v in BRIEF.items() if k not in ("pipeline", "dub")}
    with pytest.raises(ValueError):
        validate("brief", {**other, "dub": BRIEF["dub"]})
    with pytest.raises(ValueError):
        validate("brief", {**other, "duration_s": 540})                      # a shorts job stays ≤ 180 s
    validate("brief", {**other, "duration_s": 180})


def test_the_owners_story_cleans_and_reads_about_nine_minutes():
    story = dub.clean_story(STORY.read_text(encoding="utf-8"))
    assert story.startswith("Lâm Duệ và An Nhiên") and len(story) <= dub.STORY_MAX
    assert len(dub.paragraphs(story)) == 33
    assert 480 <= dub.estimate_s(story) <= 660                               # ≈ 2 400 syllables ÷ 4.75 + pauses
    assert dub.brief_duration(story) == round(dub.estimate_s(story))


def test_clean_story_drops_markdown_and_refuses_empty_or_too_long():
    assert dub.clean_story("# Tựa\n\n**Anh** nói: _thôi_.\r\n\n\n\n- Cô cười.  ") == "Tựa\n\nAnh nói: thôi.\n\nCô cười."
    with pytest.raises(dub.StoryError):
        dub.clean_story(" \n\n ")
    with pytest.raises(dub.StoryError):
        dub.clean_story("a " * (dub.STORY_MAX // 2 + 1))


def test_dub_block_keeps_only_the_video_id_and_checks_every_option():
    assert dub.dub_block("https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=PL1", licence="mine") == \
        {"licence": "mine", "video_id": "dQw4w9WgXcQ"}
    assert dub.dub_block(link="https://www.facebook.com/reel/1096002183437375?foo=1", licence="mine") == \
        {"licence": "mine", "url": "https://www.facebook.com/reel/1096002183437375"}
    for kw in ({"link": "https://vimeo.com/1", "licence": "mine"}, {"link": None, "licence": "mine"},
               {"link": "dQw4w9WgXcQ", "beat_id": "x", "licence": "mine"}, {"link": "dQw4w9WgXcQ", "licence": ""},
               {"link": "dQw4w9WgXcQ", "licence": "mine", "music_db": 3}, {"link": "dQw4w9WgXcQ", "licence": "mine", "fit_mode": "zoom"},
               {"link": "dQw4w9WgXcQ", "licence": "mine", "start_s": 10, "end_s": 5}):
        with pytest.raises(dub.StoryError):
            dub.dub_block(**kw)
    assert not dub.may_post(BRIEF | {"dub": {"video_id": "dQw4w9WgXcQ", "licence": "private"}})
    assert dub.may_post(BRIEF) and dub.may_post({"topic": "shorts"})


def test_job_new_makes_the_brief_and_story_md(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    assert jobcli.main(["new", "Người vợ bị phụ bạc", "--audience", "Người nghe truyện", "--pipeline", "story-dub",
                        "--story", str(STORY), "--link", "https://youtu.be/dQw4w9WgXcQ", "--licence", "mine",
                        "--start", "4", "--fit", "crop", "--id", "0007"]) == 0
    brief = json.loads((tmp_path / "0007" / "brief.json").read_text(encoding="utf-8"))
    assert brief["pipeline"] == "story-dub" and brief["aspect"] == "9:16" and "mode" not in brief
    assert brief["dub"] == {"licence": "mine", "video_id": "dQw4w9WgXcQ", "start_s": 4.0, "fit_mode": "crop"}
    assert 480 <= brief["duration_s"] <= 660
    assert (tmp_path / "0007" / "story.md").read_text(encoding="utf-8").startswith("Lâm Duệ và An Nhiên")
    assert pipeline.pipeline_name("0007") == "story-dub"


@pytest.mark.parametrize("extra", [["--link", "https://vimeo.com/1", "--licence", "mine"], ["--licence", "mine"],
                                   ["--link", "dQw4w9WgXcQ"]])
def test_job_new_with_a_bad_source_makes_nothing(tmp_path, monkeypatch, extra):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    with pytest.raises(SystemExit):
        jobcli.main(["new", "Truyện", "--audience", "Người nghe", "--pipeline", "story-dub", "--story", str(STORY),
                     "--id", "0008", *extra])
    assert not (tmp_path / "0008").exists()


# ---------- the manifest ----------

def test_story_dub_runs_its_steps_itself_and_asks_a_person_at_source_and_lines():
    spec = pipeline.load("story-dub")
    assert [s["name"] for s in spec["stages"]] == ["source", "lines", "voices", "align", "render", "package"]
    tools = {s["name"]: pipeline.stage_tool(spec, s["name"]) for s in spec["stages"]}
    assert tools["package"] is None                                           # the caption is the only model step
    assert all(tools[s] and tools[s]["argv"] for s in ("source", "lines", "voices", "align", "render"))
    assert tools["render"]["video"] and not tools["source"].get("video")
    assert set(spec["gates"]) == {"source", "lines"}
    for st in spec["stages"]:                                                 # every skill it names exists
        assert (ROOT / st["skill"]).is_file(), st["skill"]


def test_the_cartoon_steps_come_from_its_yaml_with_the_argv_of_before():
    spec = pipeline.load("animation")
    assert pipeline.stage_tool(spec, "voices") == {"argv": ["./scripts/anim.sh", "voices"], "gpu": True,
                                                   "native": {"task": "anim_voices", "program": "uv", "made": "voices"},
                                                   "artifacts": {"voice": "assets/voice/timings.json"}}
    assert pipeline.stage_tool(spec, "compose")["argv"] == ["uv", "run", "python", "-m", "services.media.anim_job", "compose"]
    assert pipeline.stage_tool(spec, "render") == {"argv": ["./scripts/anim.sh", "job-render"], "video": True,
                                                   "native": {"task": "anim_render", "program": "npx", "made": "video"}}
    assert pipeline.stage_tool(spec, "script") is None and "gates" not in spec


# ---------- the runner ----------

def _job(tmp_path, monkeypatch, brief=BRIEF, enabled=True):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    job = tmp_path / "0001"
    job.mkdir()
    (job / "brief.json").write_text(json.dumps(brief, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(R.capabilities, "enabled", lambda cap, prof=None: enabled)
    store = Store(tmp_path / "s.db")
    store.add("0001", "U1")
    ran = []

    def fake(args, _log):
        ran.append(args)
        if args[-2:] == ["source", "0001"]:
            (job / "assets" / "source").mkdir(parents=True)
            for f in ("video.mp4", "bed.wav"):
                (job / "assets" / "source" / f).write_bytes(b"x")
            (job / "source.json").write_text(json.dumps({
                "beat_id": "20261209-101500-ab12", "title": "t", "separator": {"key": "demucs"}, "made_at": "x",
                "video": {"file": "assets/source/video.mp4", "duration_s": 60.0},
                "bed": {"file": "assets/source/bed.wav", "duration_s": 60.0}}), encoding="utf-8")
        if args[-2:] == ["voices", "0001"]:
            (job / "assets" / "voice").mkdir(parents=True, exist_ok=True)
            (job / "assets" / "voice" / "timings.json").write_text("{}", encoding="utf-8")
        if args[-2:] == ["render", "0001"]:
            (job / "final.mp4").write_bytes(b"mp4")
            (job / "render_report.json").write_text(json.dumps({"file": "final.mp4", "paths": [], "frames": [], "passed": True,
                                                                "checks": [], "duration_s": 541.2, "integrated_lufs": -14.1}))
        return 0

    r = R.Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: None, script=fake)
    r._can_run_here = lambda stage, native=None: enabled     # the capability decides (no program lookup in a test)
    r._run = lambda argv, log: (fake(argv, log), [])
    return r, store, job, ran


def test_source_and_lines_wait_for_a_person_then_voices_go_on(tmp_path, monkeypatch):
    r, store, job, ran = _job(tmp_path, monkeypatch)
    assert r._gates("0001") >= {"source", "lines"}
    spec = pipeline.load("story-dub")
    assert r._anim_step({"job_id": "0001"}, "source", pipeline.stage_tool(spec, "source")) is False
    assert ran[-1] == ["./scripts/dub.sh", "source", "0001"]
    cp = checkpoint.read("0001", "source")
    assert (cp["status"], cp["artifacts"]) == ("awaiting_human", {"source": "source.json"})
    assert store.get("0001")["state"] == "waiting_user"
    assert r._anim_step({"job_id": "0001"}, "voices", pipeline.stage_tool(spec, "voices")) is True
    assert checkpoint.read("0001", "voices")["status"] == "completed"


def test_in_auto_approve_source_completes_approved_by_auto_never_human(tmp_path, monkeypatch):
    r, store, job, ran = _job(tmp_path, monkeypatch)
    auto_approve.set_mode("0001", True, by="test")
    assert r._anim_step({"job_id": "0001"}, "source", pipeline.tool("0001", "source")) is True
    cp = checkpoint.read("0001", "source")
    assert (cp["status"], cp["approved_by"], cp["human_approved"]) == ("completed", "auto", False)


def test_the_render_of_a_story_dub_is_checked_like_a_cartoon_and_its_gpu_is_the_yamls(tmp_path, monkeypatch):
    r, store, job, ran = _job(tmp_path, monkeypatch)
    assert r._anim_step({"job_id": "0001"}, "render", pipeline.tool("0001", "render")) is True
    cp = checkpoint.read("0001", "render")
    assert (cp["status"], cp["approved_by"], cp["artifacts"]) == ("completed", "auto", {"render_report": "render_report.json"})
    assert pipeline.video_stage("0001") == "render"
    assert r._stage_needs_gpu("0001", "source") and r._stage_needs_gpu("0001", "voices")
    assert not r._stage_needs_gpu("0001", "lines") and not r._stage_needs_gpu("0001", "render")
    monkeypatch.setattr(R.ports, "media", lambda: type("M", (), {"align_uses_gpu": staticmethod(lambda: True)})())
    assert r._stage_needs_gpu("0001", "align")


def test_source_waits_for_the_native_machine_where_demucs_cannot_run(tmp_path, monkeypatch):
    r, store, job, ran = _job(tmp_path, monkeypatch, enabled=False)
    assert r._anim_step({"job_id": "0001"}, "source", pipeline.tool("0001", "source")) is False
    row = store.get("0001")
    assert (row["state"], row["reason"], ran) == ("waiting_user", "native_step", [])
    assert any("./scripts/dub.sh source 0001" in json.dumps(e, ensure_ascii=False) for e in store.events(job_id="0001"))


def test_a_new_source_video_keeps_the_lines_and_the_voice(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    (tmp_path / "0001").mkdir()
    (tmp_path / "0001" / "brief.json").write_text(json.dumps(BRIEF), encoding="utf-8")
    assert invalidate.downstream("source", job="0001") == ["render", "package"]
    assert invalidate.downstream("lines", job="0001") == ["voices", "align", "render", "package"]
    assert "assets/voice" not in invalidate.stale_media("source", job="0001")
    assert "assets/voice" in invalidate.stale_media("lines", job="0001")
    assert invalidate.stale_media("compose", job="0001") == []                  # not a story-dub step: nothing


def test_shorts_and_cartoons_keep_their_gates_and_stale_tables(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    for jid, brief in (("0002", {k: v for k, v in BRIEF.items() if k not in ("pipeline", "dub")} | {"duration_s": 60}),
                       ("0003", {k: v for k, v in BRIEF.items() if k != "dub"} | {"pipeline": "animation", "cast": ["niblet"], "duration_s": 60})):
        (tmp_path / jid).mkdir()
        (tmp_path / jid / "brief.json").write_text(json.dumps(brief), encoding="utf-8")
    assert pipeline.own_gates("0002") == set() and pipeline.own_gates("0003") == set()
    assert pipeline.video_stage("0002") == "compose" and pipeline.video_stage("0003") == "render"
    assert invalidate.stale_media("voices", job="0003") == invalidate.STALE_ANIM["voices"]
    assert invalidate.stale_media("assets", job="0002") == invalidate.STALE["assets"]


# ---------------------------------------------------------------- D4: background tasks · editing the lines
def test_the_three_tasks_of_a_story_dub_build_checked_argv(tmp_path, monkeypatch):
    from services.orchestrator import tasks as T
    from libs.platform import capabilities
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    for jid, brief in (("0001", BRIEF), ("0002", {**BRIEF, "pipeline": "animation", "cast": ["niblet"]})):
        (tmp_path / jid).mkdir()
        (tmp_path / jid / "brief.json").write_text(json.dumps({k: v for k, v in brief.items() if not (jid == "0002" and k == "dub")}),
                                                   encoding="utf-8")
    src = T.KINDS["dub_source"].build({"job": "0001", "model": "demucs_ft"})
    assert src.argv == ["./scripts/dub.sh", "source", "0001", "--model", "demucs_ft"] and src.gpu and src.job_id == "0001"
    assert T.KINDS["dub_voices"].build({"job": "0001", "force": True}).argv == ["./scripts/dub.sh", "voices", "0001", "--force"]
    assert T.KINDS["dub_voices"].build({"job": "0001"}).gpu
    ren = T.KINDS["dub_render"].build({"job": "0001"})
    assert ren.argv == ["./scripts/dub.sh", "render", "0001"] and not ren.gpu
    for bad in ({"job": "0001", "model": "--x"}, {"job": "0002"}, {"job": "../x"}):
        with pytest.raises(T.TaskError):
            T.KINDS["dub_source"].build(bad)
    tc = capabilities.task_capability
    assert tc("dub_source") == tc("dub_voices") == "media.local_models" and tc("dub_render") == "media.cpu"


def test_a_person_edits_what_the_voice_reads_and_only_later_steps_redo(tmp_path, monkeypatch):
    from services.orchestrator import steps
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    job = tmp_path / "0001"
    job.mkdir()
    (job / "brief.json").write_text(json.dumps(BRIEF), encoding="utf-8")
    (job / "source.json").write_text("{}", encoding="utf-8")
    script = {"title": "t", "duration_s": 6, "sections": [
        {"id": "p01-01", "kind": "hook", "start_s": 0, "end_s": 3, "narration": "Năm hai nghìn.", "subtitle_text": "Năm 2000."},
        {"id": "p01-02", "kind": "value", "start_s": 3, "end_s": 6, "narration": "Hết.", "subtitle_text": "Hết."}]}
    (job / "script.json").write_text(json.dumps(script), encoding="utf-8")
    for st in ("source", "lines", "voices", "align"):
        checkpoint.write("0001", st, "completed")
    edited = json.loads(json.dumps(script))
    edited["sections"][0]["narration"] = "Năm hai nghìn chẵn."
    out = steps.save("0001", "lines", edited)
    assert out["saved"] and out["impact"]["change"] == "text"
    cp = checkpoint.read("0001", "lines")
    assert cp["status"] == "completed" and cp["human_approved"] is True
    assert checkpoint.read("0001", "source")["status"] == "completed"           # the video stays
    assert (checkpoint.read("0001", "voices") or {}).get("status") != "completed"
    assert json.loads((job / "script.json").read_text(encoding="utf-8"))["sections"][0]["narration"] == "Năm hai nghìn chẵn."
    with pytest.raises(Exception):
        steps.save("0001", "source", {})                                          # the video is made by its tool, not typed
