"""The runner drives a cartoon job (pipelines/animation.yaml): creative steps by the model, voices / page / video by the tools.

Moved from AI-film-studio tests/test_anim_runner.py (038b4f4, PLAN Δ1.5 (4)); names and asserts kept, module paths per ADR-0016."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from services.notify import line_api
from services.notify.commands import parse_postback, parse_text
from services.orchestrator.runner import ClaudeResult, Runner
from services.orchestrator.store import Store
from services.orchestrator import checkpoint

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg")
# library/music/ is gitignored (licensing): the series test picks the machine's track, skipped on a fresh clone / CI
LIB_TRACK = Path(__file__).resolve().parents[2] / "library" / "music" / "lofi-chillhop-dem-khuya_acestep-ai.wav"
needs_library_music = pytest.mark.skipif(not LIB_TRACK.is_file(), reason="needs the local music library (library/music/)")

BRIEF = {"topic": "Vì sao hamster phồng má", "audience": "Gen Z thích động vật", "duration_s": 15, "language": "vi",
         "platforms": ["tiktok", "reels", "shorts"], "goal": "Comment con vật muốn giải mã", "pipeline": "animation",
         "cast": ["niblet", "biscuit"], "aspect": "9:16"}
RESEARCH = {"topic": "hamster", "researched_at": "2026-12-02", "avoid": [{"claim": "túi má dài tới hông", "reason": "không có nguồn"}],
            "facts": [{"id": f"f0{i}", "claim_vi": f"Điều thứ {i} về túi má", "evidence": "guideline", "caveats": "đúng phạm vi",
                       "source": {"citation": "MSD", "url": f"https://www.msdvetmanual.com/{i}"}} for i in range(1, 6)],
            "angles": [{"id": f"a{i}", "title": "t", "hook": "h", "fact_ids": ["f01", "f02", "f03"]} for i in (1, 2, 3)]}
PROPOSAL = {"concept_options": [{"id": f"a{i}", "title": f"Góc {i}", "hook": "Ê Niblet, sao má bạn to vậy?", "fact_ids": ["f01"]}
                                for i in (1, 2, 3)],
            "selected_concept": "a1", "production_plan": {k: "x" for k in ("voice", "visuals", "music", "subtitles", "compose")},
            "cost_estimate": {"line_items": [], "total_usd": 0}, "approval": {"status": "pending"}}


def sec(i, who, kind, a, b, text, beat=False, **kw):
    return {"id": f"l{i:02d}", "kind": kind, "start_s": a, "end_s": b, "who": who, "narration": text, "subtitle_text": text,
            "emotion": kw.get("emotion", "happy"), "pose": kw.get("pose", "point"), "curiosity_beat": beat, **({"sources": kw["sources"]} if "sources" in kw else {})}


SCRIPT = {"title": "Ba lô trong má", "duration_s": 15.0, "cast": [{"puppet": "niblet"}, {"puppet": "biscuit"}], "sections": [
    sec(1, "biscuit", "hook", 0, 3.6, "Ê Niblet, sao má bạn phồng to vậy?", True, emotion="surprised"),
    sec(2, "niblet", "value", 3.8, 8.0, "Đây là hai cái túi, kéo dài tới gần vai đó!", True, emotion="proud", sources=["f01"]),
    sec(3, "biscuit", "open_loop", 8.2, 11.6, "Túi má còn làm được gì nữa vậy?", True, emotion="doubt", pose="think"),
    sec(4, "niblet", "cta", 11.8, 15.0, "Thôi về hang ăn hạt hướng dương đã!", emotion="happy", pose="wave")]}


def plan():
    lines = [{"section": s["id"], "who": 0 if s["who"] == "niblet" else 1, "audio": f"assets/voice/{s['id']}.wav",
              "text": s["subtitle_text"], "pose": s["pose"], "expression": s["emotion"]} for s in SCRIPT["sections"]]
    return {"width": 1080, "height": 1920, "scenes": [{"background": "burrow", "characters": [
        {"puppet": "niblet", "x": 0.3, "expression": "stuffed"}, {"puppet": "biscuit", "x": 0.72, "facing": "left"}], "lines": lines}]}


def tone(path: Path, seconds: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=f=300:d={seconds}", "-ac", "1", str(path)], check=True)


def test_runner_takes_a_cartoon_from_brief_to_video(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    import services.qa.link_check as lc                  # no network in tests: every link "opens"
    monkeypatch.setattr(lc, "save", lambda job, rb, fetch=None: {"links": []})   # the qa port passes fetch too
    monkeypatch.setattr(lc, "issues_from", lambda rep: ([], []))
    calls, ran = [], []
    files = {"intake": {"brief.json": BRIEF}, "research": {"research_brief.json": RESEARCH}, "proposal": {"proposal.json": PROPOSAL},
             "script": {"script.json": SCRIPT}, "animation_plan": {"animation.json": plan()}}

    def fake_claude(prompt: str, _timeout: int) -> ClaudeResult:
        stage = prompt.split("stage `")[1].split("`")[0]
        calls.append(stage)
        job = tmp_path / "0001"
        for name, data in files.get(stage, {}).items():
            (job / name).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        if stage == "animation_plan":
            assert "qa_animation" in prompt and "skills/directors/animation_plan.md" in prompt
        if stage == "script":
            assert "skills/directors/animation_script.md" in prompt         # the cartoon's own skill, not script.md
        (job / "line").mkdir(exist_ok=True)
        (job / "line" / f"{stage}.txt").write_text(f"tóm tắt {stage}", encoding="utf-8")
        return ClaudeResult(True, "done")

    def fake_script(args, _log) -> int:
        ran.append(args[:2] if args[0].startswith("./") else args[4:6])
        job = tmp_path / "0001"
        if args[:2] == ["./scripts/anim.sh", "voices"]:
            from services.media import anim_job
            anim_job.voices("0001", speak=lambda text, voice, out: tone(Path(out), 1.0), log=lambda m: None)
        elif args[:2] == ["./scripts/anim.sh", "job-render"]:
            (job / "final.mp4").write_bytes(b"mp4")
            (job / "qa").mkdir(exist_ok=True)
            (job / "render_report.json").write_text(json.dumps({"file": "final.mp4", "paths": [], "duration_s": 15.1, "checks": [],
                                                                "passed": True, "frames": [], "integrated_lufs": -14.0}))
        elif "services.media.anim_job" in args:
            from services.media import anim_job
            anim_job.compose("0001")
        return 0

    store = Store(tmp_path / "studio.db")
    line = line_api.LineClient(None)
    r = Runner(store, line, "https://x.ngrok-free.app", "k", claude=fake_claude, script=fake_script)
    r.creative_mode = "claude"
    assert "#0001" in r.handle(parse_text("video Vì sao hamster phồng má"), "Uowner")
    (tmp_path / "0001" / "brief.json").write_text(json.dumps(BRIEF, ensure_ascii=False), encoding="utf-8")
    assert r.tick() and calls == ["intake", "research", "proposal"] and store.get("0001")["state"] == "waiting_user"
    r.handle(parse_postback("action=pick&job=0001&angle=a1"), "Uowner")
    r.tick()
    assert calls[3:6] == ["script", "animation_plan", "package"]        # the fake writes no caption: package fails its QA
    assert store.get("0001")["stage"] == "package"
    assert ran == [["./scripts/anim.sh", "voices"], ["services.media.anim_job", "compose"], ["./scripts/anim.sh", "job-render"]]
    for st in ("script", "animation_plan", "render"):                 # gated, not in line.gates, QA passed → auto
        cp = checkpoint.read("0001", st)
        assert (cp["status"], cp["approved_by"], cp["human_approved"]) == ("completed", "auto", False), st
    assert (tmp_path / "0001" / "build" / "anim" / "index.html").is_file()
    assert json.loads((tmp_path / "0001" / "qa" / "animation_review.json").read_text())["passed"]
    assert checkpoint.read("0001", "voices")["status"] == "completed" and checkpoint.read("0001", "compose")["status"] == "completed"


def test_a_bad_scene_plan_goes_back_to_the_model_with_the_issues(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    from services.orchestrator import job as jobcli
    jobcli.main(["new", "Vì sao hamster phồng má", "--audience", "Gen Z thích động vật", "--id", "0001", "--pipeline", "animation",
                 "--cast", "niblet,biscuit"])
    job = tmp_path / "0001"
    for name, data in (("brief.json", BRIEF), ("research_brief.json", RESEARCH), ("proposal.json", PROPOSAL), ("script.json", SCRIPT)):
        (job / name).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    prompts = []
    bad = plan()
    bad["scenes"][0]["background"] = "moon"
    bad["scenes"][0]["lines"][1]["who"] = 1     # script says niblet; animation plan incorrectly assigns biscuit

    def fake_claude(prompt: str, _t: int) -> ClaudeResult:
        prompts.append(prompt)
        (job / "animation.json").write_text(json.dumps(bad if len(prompts) == 1 else plan(), ensure_ascii=False), encoding="utf-8")
        return ClaudeResult(True, "done")

    r = Runner(Store(tmp_path / "s.db"), line_api.LineClient(None), "https://x", "k", claude=fake_claude, script=lambda a, l: 0)
    r.creative_mode = "claude"
    with __import__("libs.contracts.engines", fromlist=["using"]).using("claude", "", "0001", "animation_plan") as call:
        assert r._creative_run({"job_id": "0001"}, "animation_plan", None, {"engine": "claude", "model": ""}, call)
    assert len(prompts) == 2 and "phông 'moon'" in prompts[1]
    assert "animation.json `who` = 0" in prompts[1] and "không sửa script.json" in prompts[1]


def test_resume_reuses_unresolved_animation_plan_qa_issues(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    from services.orchestrator import job as jobcli
    jobcli.main(["new", "Vì sao hamster phồng má", "--audience", "Gen Z thích động vật", "--id", "0001", "--pipeline", "animation",
                 "--cast", "niblet,biscuit"])
    job = tmp_path / "0001"
    for name, data in (("brief.json", BRIEF), ("research_brief.json", RESEARCH), ("proposal.json", PROPOSAL), ("script.json", SCRIPT)):
        (job / name).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    prompts = []
    bad = plan()
    bad["scenes"][0]["lines"][1]["who"] = 1

    def fake_claude(prompt: str, _t: int) -> ClaudeResult:
        prompts.append(prompt)
        (job / "animation.json").write_text(json.dumps(bad if len(prompts) == 1 else plan(), ensure_ascii=False), encoding="utf-8")
        return ClaudeResult(True, "done")

    r = Runner(Store(tmp_path / "s.db"), line_api.LineClient(None), "https://x", "k", claude=fake_claude, script=lambda a, l: 0)
    r.lcfg["claude_max_retries"] = 0
    with __import__("libs.contracts.engines", fromlist=["using"]).using("claude", "", "0001", "animation_plan") as call:
        assert not r._creative_run({"job_id": "0001"}, "animation_plan", None, {"engine": "claude", "model": ""}, call)
        assert r._creative_run({"job_id": "0001"}, "animation_plan", None, {"engine": "claude", "model": ""}, call)
    assert len(prompts) == 2
    assert "animation.json `who` = 0" in prompts[1] and "không sửa script.json" in prompts[1]


@needs_library_music
def test_a_cartoon_series_makes_every_episode_a_cartoon_job_with_the_same_cast(tmp_path: Path, monkeypatch, puppet_lib):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    from services.orchestrator import series_run
    from services.creative import series
    from tests.creative.test_series import good_plan
    with pytest.raises(ValueError, match="chưa duyệt"):
        series.check_settings({"episodes": 3, "pipeline": "animation", "cast": ["niblet", "frost"]})     # a draft puppet
    with pytest.raises(ValueError, match="2–4"):
        series.check_settings({"episodes": 3, "pipeline": "animation", "cast": ["niblet"]})
    with pytest.raises(ValueError, match="facts"):              # ADR-0053 K6: a cartoon series takes all 4 kinds — not a plain one
        series.check_settings({"episodes": 3, "mode": "values"})
    st = series.check_settings({"episodes": 3, "pipeline": "animation", "cast": ["niblet", "biscuit"], "music": "lofi-chillhop-dem-khuya_acestep-ai.wav"})
    assert st["aspect"] == "9:16" and series.check_settings({"episodes": 3})["cast"] is None
    s = series.create("Những chiếc túi kỳ lạ của động vật", st)
    prompt = series.prompt(s["id"])
    assert "HOẠT HÌNH RỐI 2D" in prompt and "Niblet (`niblet`)" in prompt and "Biscuit (`biscuit`)" in prompt
    series.apply(s["id"], good_plan(), approve=True)
    series.set_state(s["id"], "running")
    store = Store(tmp_path / "studio.db")
    r = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: ClaudeResult(False, "x"), script=lambda a, l: 0)
    jid = series_run.start_next(r, s["id"])
    brief = json.loads((tmp_path / jid / "brief.json").read_text(encoding="utf-8"))
    assert (brief["pipeline"], brief["cast"], brief["aspect"]) == ("animation", ["niblet", "biscuit"], "9:16")
    from services.media import anim_job
    from services.orchestrator import job as jobcli
    assert jobcli.stage_names(jid)[-4:] == ["voices", "compose", "render", "package"]
    assert checkpoint.read(jid, "research")["status"] == "completed"           # facts come from the series pool
    assert anim_job.music_file(jid)["name"] == "lofi-chillhop-dem-khuya_acestep-ai.wav"   # the series' track
    # the model rewrites the brief at intake: the studio's own keys stay (runner BRIEF_FIXED)
    def rewrite(prompt, _t):
        b = json.loads((tmp_path / jid / "brief.json").read_text(encoding="utf-8"))
        b = {k: v for k, v in b.items() if k not in ("pipeline", "cast")}
        (tmp_path / jid / "brief.json").write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
        return ClaudeResult(True, "ok")
    r.claude = rewrite
    with __import__("libs.contracts.engines", fromlist=["using"]).using("claude", "", jid, "intake") as call:
        r._creative_run({"job_id": jid}, "intake", None, {"engine": "claude", "model": ""}, call)
    brief = json.loads((tmp_path / jid / "brief.json").read_text(encoding="utf-8"))
    assert brief["pipeline"] == "animation" and brief["cast"] == ["niblet", "biscuit"]


def test_local_models_on_a_cartoon_short_waits_real_replies_and_the_cast_in_the_prompt(tmp_path: Path, monkeypatch):
    """job 0032: an API call waited 976 s before its 429; a dialogue's short replies must not be padded one call each;
    the model cannot open puppet.json, so the prompt says who the puppets are."""
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    from services.creative import local_agent as la
    seen = []
    monkeypatch.setattr(la, "_complete_http", lambda prompt, t, model, job, stage: seen.append((model, t)) or {"ok": True, "text": "x", "model": model})
    monkeypatch.setattr("services.creative.usage.record", lambda *a, **k: None)
    la._complete_one("p", 1800, "api:acc:gemini-3.5-flash", {})
    la._complete_one("p", 1800, "qwen3:8b", {})
    assert seen == [("api:acc:gemini-3.5-flash", la.api_timeout_s()), ("qwen3:8b", 1800)] and la.api_timeout_s() == 300
    j = tmp_path / "0001"
    j.mkdir()
    (j / "brief.json").write_text(json.dumps({**BRIEF, "duration_s": 60}, ensure_ascii=False), encoding="utf-8")
    (j / "research_brief.json").write_text(json.dumps(RESEARCH, ensure_ascii=False), encoding="utf-8")
    long = " ".join(["từ"] * 40)
    secs = [{"id": f"l{i:02d}", "kind": k, "who": w, "narration": t, "subtitle_text": t, "start_s": 0, "end_s": 0}
            for i, (k, w, t) in enumerate([("hook", "biscuit", "Ê Niblet, má bạn sao thế?"), ("value", "niblet", "Ba lô của tớ đó!"),
                                            ("value", "biscuit", "Ba lô á?"), ("value", "niblet", long), ("cta", "niblet", "Follow nhé!")], 1)]
    (j / "script.json").write_text(json.dumps({"title": "t", "duration_s": 60, "cast": [{"puppet": "niblet"}, {"puppet": "biscuit"}],
                                               "sections": secs}, ensure_ascii=False), encoding="utf-8")
    prompts = []
    la.fit_script("0001", lambda p, t: (prompts.append(p), (True, "NARRATION: Đây là hai cái túi của tớ.\nSUBTITLE: Đây là 2 cái túi của tớ."))[1], 60)
    assert len(prompts) == 1                                          # only the 40-word line; the short replies stay
    assert "nhân vật Niblet" in prompts[0] and "KHÔNG thành lời dẫn chuyện" in prompts[0] and "Câu cuối phải gây tò mò" not in prompts[0]
    out = json.loads((j / "script.json").read_text(encoding="utf-8"))["sections"]
    assert out[2]["narration"] == "Ba lô á?" and out[3]["narration"] == "Đây là hai cái túi của tớ." and not out[3].get("curiosity_beat")
    cb = la.cast_block("0001", "script")
    assert "`niblet` = Niblet" in cb and "Hamster" in cb and "`biscuit` = Biscuit" in cb and "tư thế" not in cb
    plan = la.cast_block("0001", "animation_plan")
    assert "tư thế:" in plan and "stuffed" in plan and "burrow" in plan
    assert "l01` → puppet `biscuit`" in plan and "`lines[].who` là chỉ số 0-based" in plan
    assert "không sửa script.json" in plan and la.cast_block("0001", "research") == ""
    from services.orchestrator import job as jobcli
    spec = next(s for s in jobcli.pipeline("0001")["stages"] if s["name"] == "script")
    assert "# DÀN NHÂN VẬT" in la.build_prompt("0001", spec)
    (j / "brief.json").write_text(json.dumps({k: v for k, v in BRIEF.items() if k not in ("pipeline", "cast")}, ensure_ascii=False), encoding="utf-8")
    assert la.cast_block("0001", "script") == ""                     # a narrated short: nothing
