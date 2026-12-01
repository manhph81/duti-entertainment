"""ADR-0062: POST /api/jobs takes language en for a 🎭 cartoon (each character needs its Kokoro voice) and a 🎙 story-dub
(an English story read word for word by a Kokoro voice); PUT /api/anim/puppet/{pid} sets / takes away voice_en."""
import json

from tests.bff.test_api import authed, env  # noqa: F401  (the gateway + 2 jobs fixture)
from tests.bff.test_story_dub_api import LINK

EN_STORY = "Mia had waited three years for this letter.\n\nWhen it came, she didn't open it."


def test_an_english_cartoon_needs_each_characters_english_voice(env, puppet_lib):  # noqa: F811
    c = authed(env)
    ov = {p["id"]: p for p in c.get("/api/anim").json()["puppets"]}
    assert ov["niblet"]["voice_en"] == "af_nova" and ov["biscuit"]["voice_en"] == "af_bella"
    body = {"topic": "Why do cats purr?", "pipeline": "animation", "cast": ["niblet", "biscuit"], "language": "en",
            "mode": "lesson", "lesson_kind": "letters"}
    r = c.post("/api/jobs", json=body)
    assert r.status_code == 200, r.text
    brief = json.loads((env.root / r.json()["job"] / "brief.json").read_text(encoding="utf-8"))
    assert (brief["language"], brief["pipeline"], brief["mode"]) == ("en", "animation", "lesson")
    assert any("tiếng Anh" in n for n in r.json()["notes"])
    assert c.post("/api/jobs", json={**body, "voice": "Trúc Ly"}).status_code == 400          # a Vietnamese voice
    # voice_en on Hoạt hình 2D → Nhân vật
    assert c.put("/api/anim/puppet/biscuit", json={"voice_en": "Trúc Ly"}).status_code == 422
    r = c.put("/api/anim/puppet/biscuit", json={"voice_en": "bm_lewis"})
    assert r.status_code == 200 and r.json()["voice_en"] == "bm_lewis" and r.json()["voice"] == "Thùy Dung"
    assert c.put("/api/anim/puppet/biscuit", json={"voice_en": ""}).json()["voice_en"] is None
    n = len(env.store.all())
    r = c.post("/api/jobs", json=body)
    assert r.status_code == 400 and "giọng tiếng Anh" in r.json()["detail"]
    assert len(env.store.all()) == n                                                     # refused before a job exists
    assert c.post("/api/jobs", json={**body, "language": "vi"}).status_code == 200      # Vietnamese needs only `voice`


def test_an_english_story_dub_is_read_by_a_kokoro_voice(env):  # noqa: F811
    c = authed(env)
    body = {"topic": "The letter", "pipeline": "story-dub", "story": EN_STORY, "language": "en", "voice": "af_heart",
            "dub": {"link": LINK, "licence": "mine"}}
    r = c.post("/api/jobs", json=body)
    assert r.status_code == 200, r.text
    jid = r.json()["job"]
    brief = json.loads((env.root / jid / "brief.json").read_text(encoding="utf-8"))
    assert brief["language"] == "en" and brief["pipeline"] == "story-dub"
    assert (env.root / jid / "story.md").read_text(encoding="utf-8") == EN_STORY + "\n"
    assert c.post("/api/jobs", json={**body, "voice": "Mai Anh"}).status_code == 400
    assert c.post("/api/jobs", json={"topic": "Sleep facts", "mode": "facts", "language": "en"}).status_code == 400
