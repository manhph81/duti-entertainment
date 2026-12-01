import json
from pathlib import Path

import pytest

from services.creative import local_agent, stage_cli
from services.media import character
from services.media import images
from services.orchestrator import job as jobcli

DESC = "An, a 24-year-old Vietnamese woman with oversized square black glasses and a white shirt"


@pytest.fixture
def job(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path / "data"))
    jobcli.main(["new", "Thức trắng", "--audience", "Gen Z", "--id", "0003"])
    preset = tmp_path / "an"
    preset.mkdir()
    (preset / "ref.png").write_bytes(b"png")
    (preset / "character.json").write_text(json.dumps({"name": "An", "description": DESC, "ref": "ref.png", "seed": 4, "strength": 0.35}))
    assert stage_cli.set_character("0003", str(preset)) == 0
    return tmp_path / "data" / "0003"


def test_uses_and_apply_put_full_description():
    ch = {"name": "An", "description": DESC}
    assert character.uses("An, sitting at a desk at 3 a.m., close-up", ch)
    assert not character.uses("An old alarm clock on a desk, close-up", ch)          # the article "An" is not the character
    assert character.apply("An, sitting at a desk", ch) == DESC + ", sitting at a desk"
    assert character.apply(DESC + ", sitting", ch) == DESC + ", sitting"            # already full: unchanged


def test_scene_command_uses_seed_and_reference(job: Path):
    ch = character.for_job("0003")
    assert ch["ref"].endswith("ref.png") and Path(ch["ref"]).is_absolute()
    cmd, seed, with_char = images.scene_command("0003", {"id": "s01", "prompt": "An, reading in bed"}, "o.png", ch, macos=False, low_ram=False)
    assert with_char and seed == 4 and cmd[cmd.index("--image") + 1] == ch["ref"] and "0.35" in cmd
    pr = cmd[cmd.index("--prompt") + 1]
    assert pr.startswith("Scene: reading in bed") and pr.endswith("Subject: " + DESC)          # scene first, character after
    cmd, seed, with_char = images.scene_command("0003", {"id": "s02", "prompt": "An old clock on a nightstand"}, "o.png", ch, macos=False, low_ram=False)
    assert not with_char and "--image" not in cmd and seed != 4                      # scenes without her: unchanged


def test_scene_plan_forced_and_checked(job: Path):
    long = "sitting on her bed in a dim dorm room at night, phone light on her face, medium shot, warm lamp"
    plan = {"style_bible": {"look": "x", "characters": [{"name": "Linh", "description": "Linh, someone else"}]},
            "scenes": [{"id": f"s0{i}", "section_id": "v1", "start_s": 0, "end_s": 0, "visual_type": "ai_image",
                        "description": "d", "prompt": ("An, " if i <= 1 else "A cup of coffee, ") + long} for i in range(1, 4)]}
    (job / "scene_plan.json").write_text(json.dumps(plan), encoding="utf-8")
    assert local_agent.apply_character("0003") == 1
    saved = json.loads((job / "scene_plan.json").read_text(encoding="utf-8"))
    assert saved["style_bible"]["characters"][0] == {"name": "An", "description": DESC}
    assert saved["scenes"][0]["prompt"].startswith(DESC)
    assert any("có nhân vật An" in i for i in local_agent.scene_plan_issues("0003"))     # 1/3 < 60 %
    p = local_agent.build_prompt("0003", next(s for s in jobcli.pipeline()["stages"] if s["name"] == "scene_plan"))
    assert "NHÂN VẬT CHÍNH (bắt buộc): An" in p and DESC in p
    assert "\"prompt\":\"" + DESC + ", staring at a laptop" in p                    # example scene shows THIS character


def test_scene_strength_zero_means_no_reference(job: Path):
    """Real job 0001: one selfie as image-to-image reference turned all 9 scenes into copies of it."""
    ch = dict(character.for_job("0003"), strength=0)
    cmd, seed, with_char = images.scene_command("0003", {"id": "s01", "prompt": DESC + ", writing on a whiteboard"}, "o.png", ch, macos=False, low_ram=False)
    assert with_char and seed == 4 and "--image" not in cmd
    assert cmd[cmd.index("--prompt") + 1] == "Scene: writing on a whiteboard. Subject: " + DESC


def test_lora_prepare_export_and_scene_use(tmp_path: Path, job: Path):
    import zipfile
    from services.media import character_lora as cl
    preset = tmp_path / "an"                                                     # made by the `job` fixture
    (preset / "dataset").mkdir()
    for i in range(3):
        (preset / "dataset" / f"img{i}.png").write_bytes(b"png")
    (preset / "dataset" / "img0.txt").write_text("sitting in a cafe", encoding="utf-8")   # user caption kept, trigger added
    r = cl.prepare(preset)
    assert r["trigger"] == "anvn" and r["images"] == 3
    assert (preset / "dataset" / "img0.txt").read_text(encoding="utf-8") == "photo of anvn woman, sitting in a cafe"
    assert (preset / "dataset" / "img1.txt").read_text(encoding="utf-8") == "photo of anvn woman"
    cfg = json.loads((preset / "lora" / "train.json").read_text(encoding="utf-8"))
    assert cfg["model"] == "z-image-turbo" and cfg["model_path"] == images.MODEL      # repo id in "model" → "Flux1 not supported"
    assert cfg["low_ram"] and cfg["data"] == str(preset / "dataset")
    with pytest.raises(SystemExit):
        cl.train(preset, dry_run=True)                                           # 3 images < 10: refuse to train
    assert cfg["checkpoint"]["save_frequency"] == 25 and cfg["max_resolution"] == 384   # 6 GB: lost 18 h with saves every 250
    run = preset / "lora" / "training_20261118_120156" / "checkpoints"                   # the folder mflux really writes
    run.mkdir(parents=True)
    for step, payload in ((0, b"untrained"), (25, b"old"), (50, b"weights")):
        with zipfile.ZipFile(run / f"{step:07d}_checkpoint.zip", "w") as z:
            z.writestr(f"{step:07d}_adapter.safetensors", payload)
            z.writestr(f"{step:07d}_optimizer.safetensors", b"x")
    assert cl.latest_checkpoint(preset)[0] == 50                                        # step 0 never counts
    out = cl.export(preset)
    assert out.read_bytes() == b"weights"
    assert stage_cli.set_character("0003", str(preset)) == 0                     # re-attach: job copy now has the LoRA
    ch = character.for_job("0003")
    cmd, _, _ = images.scene_command("0003", {"id": "s01", "prompt": "An, reading in bed"}, "o.png", ch, macos=False, low_ram=False)
    assert cmd[cmd.index("--lora") + 1] == str(out.resolve())
    assert "Subject: anvn woman, " + DESC in cmd[cmd.index("--prompt") + 1]


def test_dataset_builds_varied_edit_commands(tmp_path: Path, job: Path, monkeypatch):
    from services.media import character_dataset as cd
    preset = tmp_path / "an"
    calls = []

    from PIL import Image

    def fake_run(cmd, *a, **k):
        calls.append(cmd)
        Image.new("RGB", (8, 8), (120, 100, 90)).save(cmd[cmd.index("--output") + 1])
        return type("R", (), {"returncode": 0})()

    monkeypatch.setattr(cd.subprocess, "run", fake_run)
    monkeypatch.setattr(cd, "ensure_venv", lambda: None)
    made = cd.build(preset, n=3)
    assert [p.name for p in made] == ["shot_01.png", "shot_02.png", "shot_03.png"]
    c = calls[0]
    assert c[0].endswith("mflux-generate-flux2-edit") and c[c.index("--image-paths") + 1].endswith("ref_01.png")
    pr = c[c.index("--prompt") + 1]
    assert "a 24-year-old Vietnamese woman" in pr and "Do not change her ethnicity" in pr       # shot_01 turned Western without it
    assert len({x[x.index("--seed") + 1] for x in calls}) == 3
    assert (preset / "dataset" / "shot_01.txt").read_text(encoding="utf-8").startswith("photo of anvn woman, close-up")
    assert (preset / "dataset" / "ref_01.png").is_file()                                   # the reference itself is data
    assert cd.build(preset, n=3) == []                                                       # re-run: finished shots skipped


def test_black_output_is_retried_with_new_seed_and_never_duplicated(tmp_path: Path, monkeypatch):
    """Real An dataset: shot_04/13 came out black (NaN); and mflux wrote shot_01_1.png instead of replacing shot_01.png."""
    from PIL import Image
    out = tmp_path / "s.png"
    Image.new("RGB", (8, 8), (200, 200, 200)).save(out)                       # old picture that must be replaced
    seeds = []

    def fake_run(cmd, *a, **k):
        seed = int(cmd[cmd.index("--seed") + 1])
        seeds.append(seed)
        target = Path(cmd[cmd.index("--output") + 1])
        assert not target.exists()                                              # removed first → mflux won't write s_1.png
        Image.new("RGB", (8, 8), (0, 0, 0) if len(seeds) == 1 else (150, 120, 100)).save(target)
        return type("R", (), {"returncode": 0})()

    monkeypatch.setattr(images.subprocess, "run", fake_run)
    rc, used = images.run_mflux(["mflux", "--seed", "5", "--output", str(out)], out, 5, log=lambda m: None)
    assert rc == 0 and len(seeds) == 2 and used != 5 and not images.is_blank(out)
    assert not list(tmp_path.glob("s_1.png"))


def test_train_resumes_from_latest_checkpoint(tmp_path: Path, job: Path, monkeypatch):
    import zipfile
    from services.media import character_lora as cl
    preset = tmp_path / "an"
    (preset / "dataset").mkdir()
    for i in range(10):
        (preset / "dataset" / f"img{i}.png").write_bytes(b"png")
    cl.prepare(preset)
    run = preset / "lora" / "training_x" / "checkpoints"
    run.mkdir(parents=True)
    with zipfile.ZipFile(run / "0000075_checkpoint.zip", "w") as z:
        z.writestr("0000075_adapter.safetensors", b"w")
    cmds = []
    monkeypatch.setattr(cl, "ensure_venv", lambda: None)
    monkeypatch.setattr(cl.subprocess, "run", lambda cmd, *a, **k: cmds.append(cmd) or type("R", (), {"returncode": 0})())
    cl.train(preset)
    assert cmds[-1][1:3] == ["--resume", str(run / "0000075_checkpoint.zip")]
    cl.train(preset, fresh=True)
    assert cmds[-1][1] == "--config"


def test_job_reads_the_library_preset_not_a_stale_copy(job: Path, tmp_path: Path):
    preset = tmp_path / "an"
    old = character.for_job("0003")
    assert old["strength"] == 0.35 and not old["refreshed"]
    new_desc = DESC.replace("white shirt", "beige cardigan")
    (preset / "lora").mkdir()
    (preset / "lora" / "anvn.safetensors").write_bytes(b"x")
    (preset / "character.json").write_text(json.dumps({"name": "An", "description": new_desc, "ref": "ref.png", "seed": 4,
                                                       "strength": 0, "lora": "lora/anvn.safetensors", "trigger": "anvn"}))
    ch = character.for_job("0003")
    assert ch["strength"] == 0 and ch["lora"].endswith("anvn.safetensors") and {"description", "strength", "lora"} <= set(ch["refreshed"])
    assert character.for_job("0003", fresh=False)["strength"] == 0.35                  # the job copy itself is untouched
    # a plan written with the OLD description still features her, and the old text is not repeated in the prompt
    cmd, seed, with_char = images.scene_command("0003", {"id": "s01", "prompt": DESC + ", reading in bed"}, "o.png", ch, macos=False, low_ram=False)
    pr = cmd[cmd.index("--prompt") + 1]
    assert with_char and "--image" not in cmd and "--lora" in " ".join(cmd)
    assert pr == "Scene: reading in bed. Subject: anvn woman, " + new_desc
    character.refresh("0003")                                                          # images.py: job records what was used
    saved = json.loads((job / "character.json").read_text(encoding="utf-8"))
    assert saved["strength"] == 0 and "refreshed" not in saved and saved["previous_descriptions"] == [DESC]
    # renamed or broken preset → the job copy
    (preset / "character.json").write_text(json.dumps({"name": "Mai", "description": "Mai, x y z"}))
    assert character.for_job("0003")["name"] == "An"
    (preset / "character.json").write_text(json.dumps({"name": "An", "description": DESC, "lora": "lora/missing.safetensors"}))
    assert character.for_job("0003")["strength"] == 0                                  # last saved copy, with a warning


def test_a_male_character_gets_his_own_dataset_and_captions(tmp_path: Path, monkeypatch):
    """Mạnh (2026-11-25): the dataset was written for An — "her", "the same glasses", a white blouse / black skirt, and
    every caption "photo of <trigger> woman". A man without glasses: his pronouns, no glasses, man's captions."""
    from PIL import Image
    from services.media import character_dataset as cd
    from services.media import character_lora as cl
    preset = tmp_path / "manh"
    preset.mkdir()
    Image.new("RGB", (8, 8), (200, 190, 180)).save(preset / "ref.jpg")
    who = "a 23-year-old Vietnamese man with short thick black hair, no glasses"
    (preset / "character.json").write_text(json.dumps({"name": "Mạnh", "description": f"Mạnh, {who}", "identity": who,
                                                       "ref": "ref.jpg", "seed": 7, "gender": "male",
                                                       "ref_caption": "front-facing ID photo"}, ensure_ascii=False))
    assert character.noun({"description": "An, a 24-year-old Vietnamese woman"}) == "woman"          # "woman" ≠ "man"
    assert character.noun({"identity": "a young Vietnamese man"}) == "man" and character.noun({"description": "X, a student"}) == "person"
    assert character.noun({"description": "X, a woman", "gender": "male"}) == "man"                  # gender wins
    calls = []

    def fake_run(cmd, *a, **k):
        calls.append(cmd)
        Image.new("RGB", (8, 8), (120, 100, 90)).save(cmd[cmd.index("--output") + 1])
        return type("R", (), {"returncode": 0})()

    monkeypatch.setattr(cd.subprocess, "run", fake_run)
    monkeypatch.setattr(cd, "ensure_venv", lambda: None)
    monkeypatch.setattr(cd, "setup_hf_cache", lambda: None)
    cd.build(preset, n=len(cd.SHOTS))
    prompts = [c[c.index("--prompt") + 1] for c in calls]
    assert all("Do not change his ethnicity" in p and "no glasses" in p and "the same glasses" not in p for p in prompts)
    assert not any(w in p for p in prompts for w in ("skirt", "blouse", " her ", "{his}"))
    caps = [f.read_text(encoding="utf-8") for f in sorted((preset / "dataset").glob("*.txt"))]
    assert all(c.startswith("photo of mnhvn man, ") for c in caps), caps
    assert not any("woman" in c for c in caps) and any("front-facing ID photo" in c for c in caps)
    cl.prepare(preset)
    assert all(" man" in f.read_text(encoding="utf-8") for f in (preset / "dataset").glob("preview*.txt"))
    ch = {"name": "Mạnh", "description": f"Mạnh, {who}", "lora": "x.safetensors", "trigger": "mnhvn", "gender": "male"}
    assert "Subject: mnhvn man, Mạnh," in character.scene_prompt("Mạnh, reading in a cafe", ch)
