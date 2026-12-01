"""Lồng tiếng truyện D5 (ADR-0059): POST /api/jobs with pipeline story-dub, the refusals before a job exists, and a
private source never posted (publish-auto, preflight)."""
import json

from tests.bff.test_api import authed, env  # noqa: F401  (the gateway + 2 jobs fixture)

STORY = "Lâm Duệ và An Nhiên đã từng yêu nhau ba năm đắm say.\n\nNăm đó cô thức đến 2 giờ sáng."
LINK = "https://youtu.be/dQw4w9WgXcQ"


def _job(**over):
    body = {"topic": "Người vợ bị phụ bạc", "pipeline": "story-dub", "story": STORY, "aspect": "16:9", "voice": "Mai Anh",
            "dub": {"link": LINK, "licence": "mine", "fit_mode": "crop", "music_db": -15, "subtitles": True}}
    body.update(over)
    return body


def test_a_story_dub_job_gets_its_story_and_brief(env):  # noqa: F811
    c = authed(env)
    r = c.post("/api/jobs", json=_job())
    assert r.status_code == 200, r.text
    d = r.json()
    jid = d["job"]
    brief = json.loads((env.root / jid / "brief.json").read_text(encoding="utf-8"))
    assert brief["pipeline"] == "story-dub" and brief["aspect"] == "16:9"
    assert brief["dub"] == {"licence": "mine", "video_id": "dQw4w9WgXcQ", "fit_mode": "crop", "music_db": -15.0, "subtitles": True}
    assert 15 <= brief["duration_s"] <= 30 and "Đọc nguyên văn" in brief["constraints"][0]
    assert (env.root / jid / "story.md").read_text(encoding="utf-8") == STORY + "\n"
    assert json.loads((env.root / jid / "voice.json").read_text(encoding="utf-8"))["voice"] == "Mai Anh"
    assert any("lồng tiếng truyện" in n and "video của tôi" in n for n in d["notes"])


def test_a_bad_story_dub_is_refused_before_a_job_exists(env):  # noqa: F811
    c = authed(env)
    before = sorted(p.name for p in env.root.iterdir())
    bad = [
        _job(story="   "),                                                         # empty story
        _job(story="x" * 20001),                                                   # too long once cleaned
        _job(dub={"link": "https://vimeo.com/1", "licence": "mine"}),              # not YouTube
        _job(dub={"link": LINK, "beat_id": "20261209-101500-ab12", "licence": "mine"}),   # two sources
        _job(dub={"beat_id": "20261209-101500-ab12", "licence": "mine"}),          # no such song
        _job(dub={"link": LINK, "licence": "private"}, publish_auto={"platforms": ["youtube"]}),   # private + tự đăng
        _job(dub={"link": LINK, "licence": "mine", "start_s": 30, "end_s": 10}),
        _job(dub=None),
        _job(music="ai"),
        _job(language="en"),
        {"topic": "Video thường", "story": STORY},                                  # a story without story-dub
    ]
    for body in bad:
        r = c.post("/api/jobs", json=body)
        assert r.status_code == 400, (body, r.text)
    assert c.post("/api/jobs", json=_job(dub={"link": LINK, "licence": "stolen"})).status_code == 422
    assert sorted(p.name for p in env.root.iterdir()) == before


def test_a_song_of_the_beat_tab_without_video_is_refused(env):  # noqa: F811
    c = authed(env)
    bid = "20261209-101500-ab12"
    d = env.root / "_beat" / bid
    d.mkdir(parents=True)
    (d / "beat.json").write_text(json.dumps({"id": bid, "title": "t", "created_at": "x", "source": {"kind": "file", "file": "a.mp3"}}),
                                 encoding="utf-8")
    r = c.post("/api/jobs", json=_job(dub={"beat_id": bid, "licence": "mine"}))
    assert r.status_code == 400 and "không có video" in r.json()["detail"]
    (d / "video.mp4").write_bytes(b"mp4")
    assert c.post("/api/jobs", json=_job(dub={"beat_id": bid, "licence": "mine"})).status_code == 200


def test_a_private_source_is_never_set_to_post(env):  # noqa: F811
    c = authed(env)
    jid = c.post("/api/jobs", json=_job(dub={"link": LINK, "licence": "private"})).json()["job"]
    r = c.put(f"/api/jobs/{jid}/publish-auto", json={"platforms": ["youtube"]})
    assert r.status_code == 400 and "chỉ dùng riêng" in r.json()["detail"]
    from services.publish import preflight
    out = preflight.check(jid, ["youtube"])
    assert any("chỉ dùng riêng" in b for b in out["blocks"])


def test_every_job_card_says_its_pipeline(env):  # noqa: F811
    c = authed(env)
    jid = c.post("/api/jobs", json=_job()).json()["job"]
    items = {i["id"]: i["pipeline"] for i in c.get("/api/jobs?size=50").json()["items"]}
    assert items == {"0001": "shorts-viral", "0002": "shorts-viral", jid: "story-dub"}     # ADR-0060
    assert c.get(f"/api/jobs/{jid}").json()["card"]["pipeline"] == "story-dub"


# ---------------------------------------------------------------- ADR-0061: nhạc nền = tiếng video | nhạc thư viện
def _track(env, name="lofi-dem.wav"):
    lib = env.root / "music"
    lib.mkdir(exist_ok=True)
    (lib / name).write_bytes(b"RIFF")
    return name


def test_a_story_dub_with_library_music_says_its_track(env):  # noqa: F811
    c = authed(env)
    name = _track(env)
    r = c.post("/api/jobs", json=_job(dub={"link": LINK, "licence": "mine", "music": "library", "music_track": name}))
    assert r.status_code == 200, r.text
    brief = json.loads((env.root / r.json()["job"] / "brief.json").read_text(encoding="utf-8"))
    assert brief["dub"]["music"] == "library" and brief["dub"]["music_track"] == name
    assert any("nhạc thư viện (lofi-dem.wav)" in n for n in r.json()["notes"])
    for bad in ({"music": "video", "music_track": name}, {"music": "library", "music_track": "khong-co.wav"},
                {"music": "radio"}):
        assert c.post("/api/jobs", json=_job(dub={"link": LINK, "licence": "mine", **bad})).status_code in (400, 404, 422), bad


def test_changing_the_music_redoes_only_the_video_or_the_source_when_its_sound_is_wanted_back(env):  # noqa: F811
    c = authed(env)
    jid = c.post("/api/jobs", json=_job()).json()["job"]
    assert c.put(f"/api/jobs/{jid}/dub/music", json={"music": "library"}).status_code == 409   # the runner has it
    env.store.update(jid, state="waiting_user")                                     # waits for a person (a gate)
    name = _track(env)
    r = c.put(f"/api/jobs/{jid}/dub/music", json={"music": "library", "music_track": name, "music_db": -18})
    assert r.status_code == 200, r.text
    assert r.json()["redo"] == "render" and r.json()["dub"]["music_db"] == -18
    brief = json.loads((env.root / jid / "brief.json").read_text(encoding="utf-8"))
    assert brief["dub"]["music"] == "library" and brief["dub"]["fit_mode"] == "crop"     # the other options stay
    (env.root / jid / "source.json").write_text(json.dumps({"music": "library"}), encoding="utf-8")
    r = c.put(f"/api/jobs/{jid}/dub/music", json={"music": "video"})
    assert r.status_code == 200 and r.json()["redo"] == "source", r.text
    brief = json.loads((env.root / jid / "brief.json").read_text(encoding="utf-8"))
    assert brief["dub"]["music"] == "video" and "music_track" not in brief["dub"]
    assert c.put(f"/api/jobs/{jid}/dub/music", json={"music": "library", "music_track": "khong-co.wav"}).status_code == 404
    assert c.put("/api/jobs/0001/dub/music", json={"music": "library"}).status_code == 400          # not a story-dub
