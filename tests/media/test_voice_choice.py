"""services/media/voice_choice.py: job's own voice > character's voice > config; a real change redoes the voice step."""

import json

from services.orchestrator import checkpoint, releases
from services.media import voice_choice
from services.media.voice_hash import section_states, voice_hash

TTS = {"provider": "vieneu", "voice": "Trúc Ly"}
STAGES = ["intake", "research", "proposal", "script", "scene_plan", "assets", "edit", "compose", "package"]


def _w(f, data):
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data, ensure_ascii=False) if not isinstance(data, str) else data, encoding="utf-8")


def _job(tmp_path, monkeypatch, *, char_voice=None, done=False, voiced=True):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    j = tmp_path / "0042"
    _w(j / "script.json", {"sections": [{"id": "hook", "narration": "Xin chào"}, {"id": "b1", "narration": "Một"}]})
    if char_voice is not None:
        _w(j / "character.json", {"name": "An", "description": "An, a woman", "voice": char_voice})
    if voiced:
        for sid, words in (("hook", "Xin chào"), ("b1", "Một")):
            _w(j / "assets" / "voice" / f"{sid}.wav", "wav")
        _w(j / "assets" / "voice" / "timings.json", {"provider": "vieneu", "voice": "Trúc Ly", "sections": [
            {"section_id": sid, "hash": voice_hash("vieneu", "Trúc Ly", w)} for sid, w in (("hook", "Xin chào"), ("b1", "Một"))]})
    if done:
        for st in STAGES:
            checkpoint.write("0042", st, "completed")
        _w(j / "final.mp4", "mp4")
    return j


def test_order_job_character_config(tmp_path, monkeypatch):
    _job(tmp_path, monkeypatch, voiced=False)
    r = voice_choice.resolve("0042", TTS)
    assert (r["voice"], r["source"], r["character"]) == ("Trúc Ly", "config", None)
    _job(tmp_path, monkeypatch, char_voice="Ngọc", voiced=False)
    r = voice_choice.resolve("0042", TTS)
    assert (r["voice"], r["source"], r["character"]) == ("Ngọc", "character", "An")
    rep = voice_choice.choose("0042", "Mai  Anh", by="test", tts=TTS)
    assert rep["changed"] and rep["draft"] is None and rep["reset"] == []          # nothing read yet: nothing to redo
    assert voice_choice.resolve("0042", TTS)["source"] == "job" and voice_choice.job_voice("0042") == "Mai Anh"
    voice_choice.choose("0042", voice_choice.DEFAULT, tts=TTS)
    assert voice_choice.resolve("0042", TTS)["voice"] == "Ngọc" and not (tmp_path / "0042" / "voice.json").exists()


def test_change_on_a_finished_job_opens_a_draft_and_redoes_later_steps(tmp_path, monkeypatch):
    j = _job(tmp_path, monkeypatch, done=True)
    script = json.loads((j / "script.json").read_text(encoding="utf-8"))
    assert set(section_states(j, script, "vieneu", "Trúc Ly").values()) == {"ok"}
    rep = voice_choice.choose("0042", "Mai Anh", by="test", tts=TTS)
    assert rep["changed"] and rep["draft"]["v"] == 2 and releases.info("0042")["current"] == 1
    assert rep["reset"][:1] == ["assets"] and {"edit", "compose", "package"} <= set(rep["reset"])
    assert checkpoint.read("0042", "assets") is None and checkpoint.read("0042", "script")["status"] == "completed"
    assert not (j / "final.mp4").exists()                                          # moved to versions/, release keeps its copy
    kept = list((j / "versions" / "assets").glob("*/assets/voice/hook.wav"))
    assert kept, "old voice kept as a version of the step"
    assert set(section_states(j, script, "vieneu", "Mai Anh").values()) == {"stale"}   # tts reads every section again


def test_same_voice_changes_nothing(tmp_path, monkeypatch):
    _job(tmp_path, monkeypatch, done=True)
    rep = voice_choice.choose("0042", "Trúc Ly", tts=TTS)                         # = config voice: only recorded
    assert not rep["changed"] and rep["reset"] == [] and checkpoint.read("0042", "edit")["status"] == "completed"


def test_old_timings_without_hash_follow_the_voice(tmp_path, monkeypatch):
    j = _job(tmp_path, monkeypatch)
    _w(j / "assets" / "voice" / "timings.json", {"provider": "vieneu", "voice": "Trúc Ly", "sections": [{"section_id": "hook"}, {"section_id": "b1"}]})
    script = json.loads((j / "script.json").read_text(encoding="utf-8"))
    assert set(section_states(j, script, "vieneu", "Trúc Ly").values()) == {"ok"}
    assert set(section_states(j, script, "vieneu", "Ngọc").values()) == {"stale"}


def test_an_english_job_is_read_by_kokoro_with_a_kokoro_voice(tmp_path, monkeypatch, capsys):
    """ADR-0049: brief.language en → tts.en.provider (kokoro) + the job's own Kokoro voice, else tts.en.voice; the
    character's (Vietnamese) voice is not used; a Vietnamese job is unchanged. tts --provider tells assets.sh."""
    from services.media import tts
    j = _job(tmp_path, monkeypatch, char_voice="Ngọc", voiced=False)
    cfg = {**TTS, "en": {"provider": "kokoro", "voice": "af_heart"}}
    assert voice_choice.resolve("0042", cfg)["provider"] == "vieneu"
    _w(j / "brief.json", {"topic": "The wrong cake", "language": "en", "mode": "story"})
    r = voice_choice.resolve("0042", cfg)
    assert (r["provider"], r["voice"], r["source"], r["character"]) == ("kokoro", "af_heart", "config", None)
    voice_choice.choose("0042", "bm_george", tts=cfg)
    assert voice_choice.resolve("0042", cfg)["voice"] == "bm_george" and voice_choice.resolve("0042", cfg)["source"] == "job"
    voice_choice.choose("0042", "Mai Anh", tts=cfg)                                # a VieNeu voice: not for English
    assert voice_choice.resolve("0042", cfg)["voice"] == "af_heart"
    assert voice_choice.resolve("0042", TTS)["provider"] == "kokoro"             # no tts.en in the config: still Kokoro
    monkeypatch.setattr(tts, "_tts_config", lambda: cfg)
    assert tts.main(["0042", "--provider"]) == 0 and capsys.readouterr().out.strip() == "kokoro"
    monkeypatch.setattr(tts, "_kokoro", lambda: "kokoro engine")                  # the model itself: spike (user runs it)
    assert tts._engine("kokoro") == "kokoro engine"
