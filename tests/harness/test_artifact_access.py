"""ADR-0021: projects/<job>/ only through libs/platform/artifacts.py. The places that still build data_dir() paths
themselves (copied 1:1 from AI-film-studio) only go down, per service, to 0 before G8 (hosted)."""
from __future__ import annotations

import ast
import collections
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# data_dir() calls outside repo.py. Lower a number in the PR that moves code to the store; never raise it.
# G3.5a (from 190): libs.contracts read models + orchestrator versions / releases moved. libs.contracts 3 left =
# _beat / _series / _tts_ab, stores of their own (repositories, G3.5c).
# G3.5b (182 → 174): writes of artifacts with a schema (brief, research_brief, proposal, script / scene_plan fill,
# edit_decisions, asset_manifest, render_report) through the store — validated by write_json where the source validated.
# G3.5c (174 → 168): the stores moved into services/<svc>/repo.py (studio.db, _publish/*, publish.json) — repo.py is
# not counted, it is the one place a service touches its store (tests/harness/test_repositories.py).
BASELINE = {"beat": 5, "bff": 24, "creative": 38, "edge": 2, "libs.contracts": 3, "media": 15, "orchestrator": 56,
            "publish": 8, "qa": 13}
# ArtifactStore.local_path(): a real file for ffmpeg / scripts / snapshots of folders. Raise only with a reason here.
# 10 = drafts (upload files), channels (brief + episode of a job), checkpoints.job_dir, orchestrator versions / releases
# 11 (Δ1.5): media puppet.default_out — projects/_anim/<name>, the trial / demo pages (real files for Chrome / ffmpeg)
# 13 (Δ1.5): media anim_job.job_dir (a cartoon job: TTS, Chrome, ffmpeg write the voices / page / video; anim_edit uses
#     it too) · qa qa_animation CLI (picture cards are checked as files of the job)
# 15 (Δ1.5 (4)): orchestrator runner animation_plan (a resumed step compares the mtimes of animation.json / script.json /
#     its QA; qa_animation checks the picture cards as files) · bff GET /api/anim/jobs/{job}/page/… (a real file to serve)
# 16 (ADR-0038): orchestrator runner _made_natively — a cartoon step made by the native command (voices / render) is
#     taken only if its output is newer than what it was made from (mtimes of real files)
# 17 (ADR-0059): media dub.source — the video + separated sound of a story-dub job (hundreds of MB: copied as files,
#     ffprobe reads them)
# 18 (ADR-0059): media dub_render.render — ffmpeg reads the source / voices and writes final.mp4 in the job folder
# 19 (ADR-0065): media music_lyric._job_dir — ffmpeg / Whisper read the background and the song, write final.mp4
# 20 (ADR-0065): bff POST /api/jobs — the uploaded background / song (up to 250 MB) are moved into the job as files
LOCAL_PATH_MAX = 20


def _calls():
    dd, lp = collections.Counter(), collections.Counter()
    for base in ("services", "libs/contracts", "libs/common"):
        for f in (ROOT / base).rglob("*.py"):
            if f.name == "repo.py":
                continue
            area = f.relative_to(ROOT).parts[1] if base == "services" else base.replace("/", ".")
            for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
                if not isinstance(n, ast.Call):
                    continue
                fn = n.func
                if (isinstance(fn, ast.Name) and fn.id == "data_dir") or (isinstance(fn, ast.Attribute) and fn.attr == "data_dir"):
                    dd[area] += 1
                if isinstance(fn, ast.Attribute) and fn.attr == "local_path":
                    lp[area] += 1
    return dd, lp


def test_direct_job_folder_access_only_goes_down():
    dd, _ = _calls()
    grown = {a: (n, BASELINE.get(a, 0)) for a, n in dd.items() if n > BASELINE.get(a, 0)}
    assert not grown, f"new data_dir() paths — go through libs.platform.artifacts.store() (ADR-0021): {grown}"


def test_local_path_escape_is_counted():
    _, lp = _calls()
    assert sum(lp.values()) <= LOCAL_PATH_MAX, dict(lp)


def test_the_store_writes_the_bytes_of_save_json_and_validates_first(tmp_path):
    import pytest

    from libs.contracts.schemas import ArtifactInvalid
    from libs.platform import artifacts
    from libs.platform.env import save_json
    st = artifacts.store(tmp_path)
    st.write_json("0001", "a/x.json", {"b": "ă", "a": [1]})
    save_json(tmp_path / "ref.json", {"b": "ă", "a": [1]})
    assert (tmp_path / "0001/a/x.json").read_bytes() == (tmp_path / "ref.json").read_bytes()
    with pytest.raises(ArtifactInvalid):
        st.write_json("0001", "brief.json", {"nope": 1}, schema="brief")
    assert not st.exists("0001", "brief.json")
    assert st.read_json("0001", "missing.json", default=None) is None and st.list("0001") == ["a/x.json"]
    for bad in (("../x", "a"), ("/tmp", "a"), ("0001", "../a"), ("0001", "/etc/passwd")):
        with pytest.raises(artifacts.ArtifactPathError):
            st.local_path(*bad)
    moved = st.delete("0001", "a/x.json")
    assert moved.parent == tmp_path / "_trash" and not st.exists("0001", "a/x.json")
