"""music-lyric (ADR-0065): a file uploaded before the job exists waits in the staging folder, then moves into the job."""
from __future__ import annotations

from services.bff import repo
from tests.bff.test_api import authed, env  # noqa: F401

SONG = {"bg_kind": "upload_image", "audio_kind": "upload", "lyric_style": "typewriter_left", "licence": "mine"}


def _upload(c, kind: str, name: str, data: bytes) -> str:
    r = c.put("/api/music-lyric/upload", params={"kind": kind, "name": name}, content=data)
    assert r.status_code == 200, r.text
    return r.json()["file"]


def test_uploaded_files_wait_in_staging_then_move_into_the_job(env):  # noqa: F811
    c = authed(env)
    bg, song = _upload(c, "bg", "nền.jpg", b"jpg"), _upload(c, "audio", "bài hát.mp3", b"mp3")
    assert repo.staging_dir() == env.root / "_staging" / "music-lyric"
    assert sorted(p.name for p in repo.staging_dir().iterdir()) == sorted([bg, song])
    r = c.post("/api/jobs", json={"topic": "Đêm mưa", "pipeline": "music-lyric", "lyrics": "Màn đêm đến",
                                  "music_lyric": {**SONG, "bg_file": bg, "audio_file": song}})
    assert r.status_code == 200, r.text
    src = env.root / r.json()["job"] / "assets" / "source"
    assert (src / bg).read_bytes() == b"jpg" and (src / song).read_bytes() == b"mp3"
    assert not list(repo.staging_dir().iterdir())


def test_a_file_that_was_never_uploaded_is_refused(env):  # noqa: F811
    c = authed(env)
    r = c.post("/api/jobs", json={"topic": "Đêm mưa", "pipeline": "music-lyric",
                                  "music_lyric": {**SONG, "bg_file": "x.jpg", "audio_file": "y.mp3"}})
    assert r.status_code == 400 and "Chưa thấy file đã tải lên" in r.json()["detail"]
