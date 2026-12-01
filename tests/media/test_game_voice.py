"""Duti Paint game voice (services/media/game_voice.py): the game's phrases read by the studio TTS → mp3 + manifest.js."""
import json
import shutil
import wave

import pytest

from services.media import game_voice as gv

GAME = """<script>
const LEVELS = [
  { shortName: 'Chữ A', voiceText1: 'Chữ A! Bé hãy đọc theo cô: A!', voiceText2: 'Quả táo! Tiếng Anh là Apple!' },
  { shortName: "Số 10", voiceText1: 'Số Mười! Bé hãy đọc theo cô: Số Mười!', voiceText2: 'It\\'s ten!' },
];
voiceSpeaker.speakVietnamese(`Bé hãy nối theo nét đứt để viết ${level.shortName}!`);
</script>"""


def test_phrases_are_what_the_game_speaks():
    p = gv.phrases(GAME)
    assert p[:4] == ["Chữ A! Bé hãy đọc theo cô: A!", "Số Mười! Bé hãy đọc theo cô: Số Mười!", "Quả táo! Tiếng Anh là Apple!", "It's ten!"]
    assert p[4:] == ["Bé hãy nối theo nét đứt để viết Chữ A!", "Bé hãy nối theo nét đứt để viết Số 10!"]
    real = gv.phrases(gv.GAME.read_text(encoding="utf-8"))
    assert len(real) >= 100 and "Bé hãy nối theo nét đứt để viết Chữ A!" in real          # the real game: 36 levels × 3
    assert gv.file_for("x", "vieneu", "Trúc Ly") == gv.file_for("x", "vieneu", "Trúc Ly") != gv.file_for("x", "vieneu", "Mai Anh")


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg")
def test_voice_files_manifest_say_json_and_stale(tmp_path, monkeypatch):
    game = tmp_path / "duti_pain.html"
    game.write_text(GAME, encoding="utf-8")
    spoken = []

    def fake_engine(provider):
        def speak(text, voice, out):
            spoken.append(text)
            with wave.open(str(out), "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(b"\0\0" * 1600)
        return speak
    from services.media import tts
    monkeypatch.setattr(tts, "_engine", fake_engine)
    monkeypatch.setattr(tts, "_tts_config", lambda: {"provider": "vieneu", "voice": "Trúc Ly"})
    od = gv.out_dir(game)
    od.mkdir(parents=True)
    (od / "say.json").write_text(json.dumps({"Chữ A! Bé hãy đọc theo cô: A!": "Chữ a! Bé hãy đọc theo cô: a!"}, ensure_ascii=False))
    (od / "old.mp3").write_bytes(b"x")
    assert gv.main(["--game", str(game)]) == 0
    assert len(spoken) == 6 and "Chữ a! Bé hãy đọc theo cô: a!" in spoken and "Chữ A! Bé hãy đọc theo cô: A!" not in spoken
    js = (od / "manifest.js").read_text(encoding="utf-8")
    data = json.loads(js[js.index("{"):js.rindex("}") + 1])
    assert data["voice"] == "Trúc Ly" and set(data["files"]) == set(gv.phrases(GAME))      # looked up by the game's own text
    assert all((od / f).is_file() for f in data["files"].values()) and not (od / "old.mp3").exists()
    spoken.clear()
    assert gv.main(["--game", str(game)]) == 0 and spoken == []                               # nothing changed: nothing read
    assert gv.main(["--game", str(game), "--voice", "Mai Anh"]) == 0 and len(spoken) == 6      # other voice: all again


def test_game_voice_task():
    from services.orchestrator import tasks as T
    s = T.KINDS["game_voice"].build({})
    assert s.argv == ["./scripts/game_voice.sh"] and s.gpu and s.key() == "game:duti_pain"
    assert T.KINDS["game_voice"].build({"voice": "Mai Anh", "force": "1"}).argv == ["./scripts/game_voice.sh", "--voice", "Mai Anh", "--force"]
    with pytest.raises(T.TaskError):
        T.KINDS["game_voice"].build({"voice": "x; rm -rf /"})
