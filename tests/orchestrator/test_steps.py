"""Edit a step → later steps "chưa làm"; bản phát hành / bản nháp; versions (docs/STEP-EDIT-PLAN.md E2)."""
import json
import shutil
from pathlib import Path

import pytest

from services.orchestrator import steps
from libs.platform import PROJECT_ROOT
from services.orchestrator import checkpoint, invalidate, releases, versions

JOB0001 = PROJECT_ROOT / "tests" / "golden" / "0001"
ARTS = {"intake": ("brief", "brief.json"), "research": ("research_brief", "research_brief.json"), "proposal": ("proposal", "proposal.json"),
        "script": ("script", "script.json"), "scene_plan": ("scene_plan", "scene_plan.json"), "assets": ("asset_manifest", "asset_manifest.json"),
        "edit": ("edit_decisions", "edit_decisions.json"), "compose": ("render_report", "render_report.json"), "package": ("captions", "captions.md")}
pytestmark = pytest.mark.skipif(not (JOB0001 / "script.json").is_file(), reason="needs projects/0001 artifacts as fixtures")


@pytest.fixture
def done_job(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    j = tmp_path / "0005"
    j.mkdir()
    for _, rel in ARTS.values():
        if (JOB0001 / rel).is_file():
            shutil.copy(JOB0001 / rel, j / rel)
    (j / "captions.md").write_text("caption v1\n", encoding="utf-8")
    for d, name, data in (("assets/voice", "hook.wav", b"v1"), ("assets/voice", "v1.wav", b"v1"), ("assets/images", "s01.png", b"i1"),
                          (".", "final.mp4", b"video v1")):
        (j / d).mkdir(parents=True, exist_ok=True)
        (j / d / name).write_bytes(data)
    for st, (name, rel) in ARTS.items():
        checkpoint.write("0005", st, "completed", artifacts={name: rel}, gated=True, human_approved=True)
    return j


def _script(j: Path) -> dict:
    return json.loads((j / "script.json").read_text(encoding="utf-8"))


def test_text_edit_of_a_released_job_opens_a_draft_and_resets_what_follows(done_job):
    j = done_job
    s = _script(j)
    s["sections"][0]["narration"] = "Câu mở đầu mới, ngắn gọn hơn."
    pre = steps.preview("0005", "script", s)
    assert pre["impact"]["change"] == "text" and pre["impact"]["draft"] and pre["impact"]["draft_v"] == 2
    assert [x["stage"] for x in pre["impact"]["reset"]] == ["assets", "edit", "compose", "package"]          # scene plan kept
    assert set(pre["impact"]["media"]) == {"assets/voice/hook.wav", "final.mp4"} and pre["qa"]["score"] is not None
    assert pre["impact"]["voice_sections"] == ["hook"]                                                     # only the edited section
    assert (j / "final.mp4").read_bytes() == b"video v1"                                                   # dry run: nothing done
    out = steps.save("0005", "script", s)
    rel = releases.info("0005")
    assert rel["current"] == 1 and rel["draft"]["v"] == 2 and (j / "releases" / "v1" / "final.mp4").read_bytes() == b"video v1"
    assert _script(j)["sections"][0]["narration"].startswith("Câu mở đầu mới")
    assert checkpoint.read("0005", "script")["feedback"] == "sửa tay trên UI" and checkpoint.read("0005", "scene_plan")
    assert all(checkpoint.read("0005", st) is None for st in ("assets", "edit", "compose", "package"))
    assert not (j / "final.mp4").exists() and not (j / "assets" / "voice" / "hook.wav").exists()
    assert (j / "assets" / "voice" / "v1.wav").is_file() and (j / "assets" / "images" / "s01.png").is_file()    # unchanged: kept
    assert versions.list_versions("0005", "script")[0]["note"] == "sửa tay trên UI"
    assert any((j / "versions" / "_stale-script").rglob("hook.wav"))                                      # moved, not deleted
    assert json.loads((j / "engines.json").read_text())["script"]["engine"] == "human"
    assert out["impact"]["reset"] and list((j / "history").glob("assets-*-reset.json"))
    with pytest.raises(releases.ReleaseError, match="chưa xong"):
        releases.publish("0005")


def test_discard_puts_the_release_back_and_publish_makes_v2(done_job):
    j = done_job
    s = _script(j)
    s["sections"][0]["narration"] = "Bản nháp."
    steps.save("0005", "script", s)
    releases.discard("0005")
    assert releases.info("0005")["draft"] is None and releases.all_done("0005")
    assert (j / "final.mp4").read_bytes() == b"video v1" and (j / "assets" / "voice" / "hook.wav").read_bytes() == b"v1"
    assert _script(j)["sections"][0]["narration"] != "Bản nháp."
    steps.save("0005", "package", "caption v2")                                                            # last step: nothing after it
    assert releases.info("0005")["draft"]["v"] == 2 and releases.all_done("0005")
    data = releases.publish("0005", by="test")
    assert data["current"] == 2 and data["draft"] is None and (j / "releases" / "v2" / "captions.md").read_text().startswith("caption v2")
    assert (j / "releases" / "v1" / "captions.md").read_text().startswith("caption v1")


def test_scene_plan_change_redoes_images_not_voice_and_restore(done_job):
    j = done_job
    plan = json.loads((j / "scene_plan.json").read_text(encoding="utf-8"))
    plan["scenes"][0]["prompt"] = "An, standing on a rooftop at dawn, wide shot"
    steps.save("0005", "scene_plan", plan)
    assert plan["scenes"][0]["id"] == "s01"
    assert not (j / "assets" / "images" / "s01.png").exists() and (j / "assets" / "voice" / "hook.wav").is_file()
    assert checkpoint.read("0005", "script") and checkpoint.read("0005", "assets") is None
    vid = versions.list_versions("0005", "scene_plan")[0]["id"]
    steps.restore("0005", "scene_plan", vid)
    assert json.loads((j / "scene_plan.json").read_text())["scenes"][0]["prompt"] != plan["scenes"][0]["prompt"]


def test_structure_change_and_bad_edits(done_job):
    s = _script(done_job)
    s["sections"] = s["sections"][:-1]                                                                     # one section less
    assert invalidate.classify("0005", "script", _script(done_job), s) == "structure"
    assert "scene_plan" in [x["stage"] for x in invalidate.impact("0005", "script", "structure")["reset"]]
    for stage, data in (("script", {"title": "x"}), ("assets", {}), ("package", "  ")):
        with pytest.raises(steps.StepError):
            steps.save("0005", stage, data)


def test_unfinished_job_has_no_release(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    (tmp_path / "0006").mkdir()
    shutil.copy(JOB0001 / "brief.json", tmp_path / "0006" / "brief.json")
    checkpoint.write("0006", "intake", "completed", artifacts={"brief": "brief.json"})
    assert releases.open_draft("0006")["current"] is None and not (tmp_path / "0006" / "releases").exists()
    assert invalidate.impact("0006", "intake")["draft"] is False


def test_redo_by_model_on_stage_sh_keeps_old_and_resets_later_steps(done_job, monkeypatch):
    from services.creative import stage_cli
    j = done_job
    plan = json.loads((j / "scene_plan.json").read_text(encoding="utf-8"))
    plan["scenes"][0]["description"] = "mô tả mới từ model"
    answer = f"<<<FILE scene_plan.json>>>\n{json.dumps(plan, ensure_ascii=False)}\n<<<END>>>"
    monkeypatch.setattr(stage_cli, "config", lambda: {"line": {"local_max_retries": 0, "local_timeout_s": 5}})
    rc = stage_cli.run_stage("0005", "scene_plan", auto=True, call=lambda p, t: (True, answer))
    assert rc == 0, rc
    assert releases.info("0005")["draft"]["v"] == 2 and (j / "releases" / "v1" / "scene_plan.json").is_file()
    assert versions.list_versions("0005", "scene_plan")[0]["note"] == "làm lại bằng model"
    # only a description changed → no image to draw again: assets stay, edit / render / caption are redone
    assert checkpoint.read("0005", "assets") and checkpoint.read("0005", "edit") is None and checkpoint.read("0005", "script")


def test_tts_reads_again_only_changed_sections(tmp_path):
    from services.media import tts
    voice = tmp_path / "assets" / "voice"
    voice.mkdir(parents=True)
    script = {"sections": [{"id": "hook", "narration": "Câu một."}, {"id": "v1", "narration": "Câu hai."}, {"id": "cta", "narration": "Theo dõi nhé."}]}
    for sid in ("hook", "v1"):
        (voice / f"{sid}.wav").write_bytes(b"x")
    rows = [{"section_id": s["id"], "hash": tts.voice_hash("vieneu", "Trúc Ly", s["narration"])} for s in script["sections"][:2]]
    (voice / "timings.json").write_text(json.dumps({"sections": rows}), encoding="utf-8")
    assert tts.stale_sections(tmp_path, script, "vieneu", "Trúc Ly") == ["cta"]                     # missing file only
    script["sections"][1]["narration"] = "Câu hai, đã sửa."
    assert tts.stale_sections(tmp_path, script, "vieneu", "Trúc Ly") == ["v1", "cta"]               # words changed
    assert tts.stale_sections(tmp_path, script, "vieneu", "Hải Đăng") == ["hook", "v1", "cta"]      # another voice
    (voice / "timings.json").write_text(json.dumps({"sections": [{"section_id": "hook"}, {"section_id": "v1"}]}), encoding="utf-8")
    assert tts.stale_sections(tmp_path, script, "vieneu", "Hải Đăng") == ["cta"]                    # no hash yet: reuse as before



def test_scene_edits_redraw_only_what_changed(done_job):
    j = done_job
    plan = json.loads((j / "scene_plan.json").read_text(encoding="utf-8"))
    old = json.loads(json.dumps(plan))
    plan["scenes"][0]["motion"] = "zoom_out"
    assert invalidate.classify("0005", "scene_plan", old, plan) == "motion"
    imp = invalidate.impact("0005", "scene_plan", "motion", old, plan)
    assert [x["stage"] for x in imp["reset"]] == ["edit", "compose", "package"] and imp["image_scenes"] == [] and imp["media"] == ["final.mp4"]
    ai = [x for x in plan["scenes"] if x["visual_type"] == "ai_image"]
    ai[1]["prompt"] += ", rain outside"
    card = next(x for x in plan["scenes"] if x["visual_type"] == "text_card")
    card["visual_type"] = "ai_image"
    card["prompt"] = "An, reading in a library"
    assert invalidate.classify("0005", "scene_plan", old, plan) == "structure"
    assert invalidate.image_changes(old, plan) == sorted([ai[1]["id"], card["id"]], key=[x["id"] for x in plan["scenes"]].index)


def test_images_redrawn_when_the_prompt_hash_changes(tmp_path):
    from services.media import images
    a = images.command("An, in a cafe", 4, str(tmp_path / "s01.png"), macos=False)
    b = images.command("An, in a cafe", 4, str(tmp_path / "other.png"), macos=True, low_ram=True)
    assert images.image_hash(a) == images.image_hash(b)                     # output path / speed flags don't matter
    assert images.image_hash(a) != images.image_hash(images.command("An, in a library", 4, "x.png"))
    assert images.image_hash(a) != images.image_hash(images.command("An, in a cafe", 4, "x.png", lora="/l.safetensors"))


def test_edit_brief_research_proposal_caption(done_job):
    j = done_job
    prop = json.loads((j / "proposal.json").read_text(encoding="utf-8"))
    prop["selected_concept"] = "zz"
    with pytest.raises(steps.StepError, match="không có trong danh sách"):
        steps.save("0005", "proposal", prop)
    prop["selected_concept"] = prop["concept_options"][-1]["id"]
    prop["concept_options"][-1]["hook"] = "Hook viết tay"
    steps.save("0005", "proposal", prop)
    saved = json.loads((j / "proposal.json").read_text(encoding="utf-8"))
    assert saved["approval"]["status"] == "approved" and saved["approval"]["by"] == "chủ studio (UI)"
    assert checkpoint.read("0005", "script") is None and checkpoint.read("0005", "research")       # script → caption open
    res = json.loads((j / "research_brief.json").read_text(encoding="utf-8"))
    res["facts"][0]["claim_vi"] = "Fact sửa tay"
    out = steps.save("0005", "research", res)
    assert checkpoint.read("0005", "proposal") is None and out["release"]["draft"]["v"] == 2       # same draft, not a new one
    brief = json.loads((j / "brief.json").read_text(encoding="utf-8"))
    brief["duration_s"] = 45
    steps.save("0005", "intake", brief)
    assert checkpoint.read("0005", "research") is None and json.loads((j / "brief.json").read_text())["duration_s"] == 45
    assert len(versions.list_versions("0005", "intake")) == 1 and releases.info("0005")["draft"]["v"] == 2


def test_images_only_picked_scenes_and_redo(tmp_path, monkeypatch, capsys):
    """Web UI "Ảnh sẽ vẽ lần này": --only = just these (still skipped while matching), --redo = draw again anyway."""
    from services.media import images
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    j = tmp_path / "0042"
    scenes = [{"id": f"s0{i}", "visual_type": "ai_image", "prompt": f"cảnh {i}", "start_s": 0, "end_s": 3} for i in (1, 2, 3, 4)]
    (j / "assets" / "images").mkdir(parents=True)
    (j / "scene_plan.json").write_text(json.dumps({"scenes": scenes}), encoding="utf-8")
    out = j / "assets" / "images" / "s01.png"
    out.write_bytes(b"png")
    cmd, _seed, _ = images.scene_command("0042", scenes[0], str(out), None, macos=False, low_ram=False)
    (j / "assets" / "images" / "index.json").write_text(json.dumps({"s01": {"hash": images.image_hash(cmd)}}), encoding="utf-8")
    drawn = lambda: [ln.split()[1] for ln in capsys.readouterr().out.splitlines() if ln.strip().startswith("$ ")]   # noqa: E731
    assert images.main(["0042", "--dry-run"]) == 0 and drawn() == ["s02", "s03", "s04"]            # s01 matches: kept
    assert images.main(["0042", "--only", "s03,s01", "--dry-run"]) == 0 and drawn() == ["s03"]
    assert images.main(["0042", "--only", "s03", "--redo", "s01", "--dry-run"]) == 0 and drawn() == ["s01", "s03"]
    assert images.main(["0042", "--redo", "s01", "--dry-run"]) == 0 and drawn() == ["s01"]          # redo alone = only those


# ---------- review r2: 🔴R2 (structure edit left later steps "done") · 🔴R3 (restore deleted the current voices) ----------
def test_removing_a_section_with_scenes_resets_later_steps_and_blocks_publish(done_job):
    j = done_job
    plan_before = (j / "scene_plan.json").read_text(encoding="utf-8")
    s = _script(j)
    s["sections"] = [x for x in s["sections"] if x["id"] != "curiosity"]       # scenes s03, s04 point at it
    pre = steps.preview("0005", "script", s)                                    # dry run says the same thing as save
    assert "scene_plan" in [x["stage"] for x in pre["impact"]["reset"]]
    steps.save("0005", "script", s)
    assert [x["id"] for x in _script(j)["sections"]].count("curiosity") == 0
    assert checkpoint.read("0005", "script")["status"] == "completed"
    assert all(checkpoint.read("0005", st) is None for st in ("scene_plan", "assets", "edit", "compose", "package"))
    assert (j / "scene_plan.json").read_text(encoding="utf-8") == plan_before   # old plan left alone (it is redone)
    with pytest.raises(releases.ReleaseError, match="chưa xong"):
        releases.publish("0005")                                                # a mismatched draft cannot ship


def test_scene_plan_with_an_orphan_scene_is_refused_before_anything_is_written(done_job):
    j = done_job
    plan = json.loads((j / "scene_plan.json").read_text(encoding="utf-8"))
    before = (j / "scene_plan.json").read_text(encoding="utf-8")
    plan["scenes"][0]["section_id"] = "khong-co"
    for fn in (steps.preview, steps.save):
        with pytest.raises(steps.StepError, match="Không lưu"):
            fn("0005", "scene_plan", plan)
    assert (j / "scene_plan.json").read_text(encoding="utf-8") == before
    assert checkpoint.read("0005", "compose")["status"] == "completed"          # nothing reset
    assert versions.list_versions("0005", "scene_plan") == [] and releases.info("0005")["draft"] is None


def test_a_failed_write_puts_the_old_files_back(done_job, monkeypatch):
    j = done_job
    script_before = (j / "script.json").read_text(encoding="utf-8")
    plan_before = (j / "scene_plan.json").read_text(encoding="utf-8")
    s = _script(j)
    s["sections"][0]["narration"] = "Câu mở đầu khác."                           # text edit: script + scene times are written
    real, calls = steps.save_json, []

    def flaky(path, data):                                                       # disk full on the second file
        calls.append(path)
        if len(calls) == 2:
            raise OSError("No space left on device")
        real(path, data)

    monkeypatch.setattr(steps, "save_json", flaky)
    with pytest.raises(OSError):
        steps.save("0005", "script", s)
    assert (j / "script.json").read_text(encoding="utf-8") == script_before
    assert (j / "scene_plan.json").read_text(encoding="utf-8") == plan_before
    assert checkpoint.read("0005", "assets")["status"] == "completed"           # later steps untouched


def test_restoring_an_assets_version_keeps_the_current_voices(done_job):
    j = done_job
    voice = j / "assets" / "voice"
    (j / "voice.json").write_text(json.dumps({"voice": "A"}), encoding="utf-8")
    old = versions.save("0005", "assets", note="giọng A", files=["asset_manifest.json", "assets/voice", "voice.json"])
    for f in voice.glob("*.wav"):                                               # now voice B was generated
        f.write_bytes(b"giong B")
    (j / "voice.json").write_text(json.dumps({"voice": "B"}), encoding="utf-8")
    steps.restore("0005", "assets", old)
    assert (voice / "hook.wav").read_bytes() == b"v1" and json.loads((j / "voice.json").read_text())["voice"] == "A"
    kept = next(v for v in versions.list_versions("0005", "assets") if v["note"].startswith("trước khi khôi phục"))
    assert {"assets/voice", "voice.json"} <= set(kept["files"])
    vdir = versions.path_of("0005", "assets", kept["id"])
    assert (vdir / "assets" / "voice" / "hook.wav").read_bytes() == b"giong B"  # B is a version now, not deleted
    assert not list((j / "assets").glob(".voice.*"))                             # no temp folder left behind
    steps.restore("0005", "assets", kept["id"])                                 # and B can come back
    assert (voice / "hook.wav").read_bytes() == b"giong B"


def test_discard_brings_the_old_voice_back(done_job):
    """Review r2 🟡R6: voice.json was not part of a release → after "huỷ nháp" the draft's voice stayed."""
    j = done_job
    (j / "voice.json").write_text(json.dumps({"voice": "Trúc Ly"}), encoding="utf-8")
    releases.ensure_release("0005")
    (j / "releases" / "v1" / "voice.json").unlink(missing_ok=True)       # a release made before voice.json was kept
    releases.open_draft("0005", by="test")                               # first change: backfills it into v1
    assert json.loads((j / "releases" / "v1" / "voice.json").read_text())["voice"] == "Trúc Ly"
    (j / "voice.json").write_text(json.dumps({"voice": "Giọng B"}), encoding="utf-8")
    (j / "preview.mp4").write_bytes(b"draft preview")
    releases.discard("0005")
    assert json.loads((j / "voice.json").read_text())["voice"] == "Trúc Ly"
    assert not (j / "preview.mp4").exists()                              # the draft's preview went with the draft


def test_a_broken_release_json_never_replaces_v1(done_job):
    j = done_job
    releases.ensure_release("0005")
    v1 = (j / "releases" / "v1" / "final.mp4").read_bytes()
    (j / "release.json").write_text("{ hỏng", encoding="utf-8")
    assert releases.info("0005")["corrupt"]
    with pytest.raises(releases.ReleaseError, match="hỏng"):
        releases.ensure_release("0005")
    with pytest.raises(releases.ReleaseError, match="không ghi đè"):
        releases.snapshot("0005", 1)
    assert (j / "releases" / "v1" / "final.mp4").read_bytes() == v1
