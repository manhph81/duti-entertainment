"""What the game voice TTS reads (services/media/game_voice.py, 2026-12-08): letters by their sound ("B" → "bờ", not the
letter name "bê"), English words by the English engine (Kokoro, tts.en) instead of VieNeu's Vietnamese sounds."""
import json
import os
import shutil
import wave

import pytest

from services.media import game_voice as gv

REAL = gv.phrases(gv.GAME.read_text(encoding="utf-8"))
EN = gv.english_words(REAL)


def test_single_letters_are_read_by_their_sound_not_their_name():
    assert gv.letter_sounds("Chữ B! Bé hãy đọc theo cô: B!") == "Chữ bờ! Bé hãy đọc theo cô: bờ!"
    assert gv.letter_sounds("Bé hãy nối theo nét đứt để viết Chữ C!") == "Bé hãy nối theo nét đứt để viết Chữ cờ!"
    sounds = {c: gv.letter_sounds(f"Chữ {c}!") for c in "DĐGHKQRYĂÂ"}
    assert sounds == {"D": "Chữ dờ!", "Đ": "Chữ đờ!", "G": "Chữ gờ!", "H": "Chữ hờ!", "K": "Chữ ca!", "Q": "Chữ quờ!",
                      "R": "Chữ rờ!", "Y": "Chữ i dài!", "Ă": "Chữ á!", "Â": "Chữ ớ!"}
    assert gv.letter_sounds("Chữ A!") == "Chữ a!"


def test_letter_sounds_leave_words_alone():
    for text in ["Cái ô! Tiếng Anh là Umbrella!", "Bé hãy đọc theo cô: Số Một!", "Số 10!", "y tá", "Ba tuần trước"]:
        assert gv.letter_sounds(text) == text


def test_every_letter_of_the_game_has_a_sound():
    letters = [t.split("!")[0].split()[-1] for t in REAL if t.startswith("Chữ ")]
    assert len(letters) == 26
    assert all(gv.LETTER_SOUND[c.lower()] != c.lower() or c in "AEIOU" for c in letters)


def test_english_words_come_from_the_game_and_look_like_english():
    assert {"one", "ten", "cat", "tree", "lion", "apple", "ice", "cream"} <= EN
    for w in ["Apple", "Ten", "Cat", "elephant", "ducks", "Two", "It's", "cherry"]:
        assert gv.is_english(w, EN), w
    for w in ["Kem", "que", "Ba", "Quả", "táo", "A", "B", "10", "cô:", "Số"]:
        assert not gv.is_english(w, EN), w


def test_english_parts_are_split_from_the_vietnamese():
    assert gv.spoken_parts("Quả táo! Tiếng Anh là Apple! Bé hãy đọc theo cô: Apple!", EN) == [
        ("vi", "Quả táo! Tiếng Anh là"), ("en", "Apple!"), ("vi", "Bé hãy đọc theo cô:"), ("en", "Apple!")]
    assert gv.spoken_parts("Số Mười! Tiếng Anh là Ten! Bé hãy đọc theo cô: Số Mười!", EN) == [
        ("vi", "Số Mười! Tiếng Anh là"), ("en", "Ten!"), ("vi", "Bé hãy đọc theo cô: Số Mười!")]
    assert gv.spoken_parts("Hai chú vịt bơi hồ! Two ducks! Bé hãy đọc theo cô: Two ducks!", EN) == [
        ("vi", "Hai chú vịt bơi hồ!"), ("en", "Two ducks!"), ("vi", "Bé hãy đọc theo cô:"), ("en", "Two ducks!")]
    assert gv.spoken_parts("Kem que! Tiếng Anh là Ice cream!", EN) == [("vi", "Kem que! Tiếng Anh là"), ("en", "Ice cream!")]
    # letters stay Vietnamese (read by sound), the whole phrase is one part
    assert gv.spoken_parts("Chữ B! Bé hãy đọc theo cô: B!", EN) == [("vi", "Chữ bờ! Bé hãy đọc theo cô: bờ!")]
    # no English engine configured: one Vietnamese part, letters still by sound
    assert gv.spoken_parts("Quả bóng! Tiếng Anh là Ball! Chữ B!", EN, split_english=False) == [
        ("vi", "Quả bóng! Tiếng Anh là Ball! Chữ bờ!")]


def test_every_real_phrase_keeps_its_words_in_order():
    for t in REAL:
        parts = gv.segments(t, EN)
        assert " ".join(p for _, p in parts) == t
        assert all(a[0] != b[0] for a, b in zip(parts, parts[1:]))


def test_plan_file_keeps_the_old_key_for_vietnamese_only_phrases():
    vi = ("vieneu", "Trúc Ly")
    assert gv.plan_file([("vi", "Chữ bờ!")], vi, ("kokoro", "af_heart")) == gv.file_for("Chữ bờ!", *vi)
    mixed = [("vi", "Tiếng Anh là"), ("en", "Apple!")]
    assert gv.plan_file(mixed, vi, ("kokoro", "af_heart")) != gv.plan_file(mixed, vi, ("kokoro", "bf_emma"))


@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="root writes anywhere")
def test_read_only_voice_folder_stops_before_loading_a_model(tmp_path, monkeypatch):
    """compose stack, 2026-12-08: the image is read-only → 'Read-only file system' after the model had loaded."""
    game = tmp_path / "duti_pain.html"
    game.write_text("<script>{ voiceText1: 'Chữ B! Bé hãy đọc theo cô: B!' }</script>", encoding="utf-8")
    od = gv.out_dir(game)
    od.mkdir(parents=True)
    od.chmod(0o555)
    from services.media import tts
    monkeypatch.setattr(tts, "_engine", lambda provider: pytest.fail("model loaded"))
    monkeypatch.setattr(tts, "_tts_config", lambda: {"provider": "vieneu", "voice": "Trúc Ly"})
    try:
        with pytest.raises(SystemExit, match="Không ghi được"):
            gv.main(["--game", str(game)])
    finally:
        od.chmod(0o755)


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg")
def test_english_parts_go_to_the_english_engine_and_join_into_one_mp3(tmp_path, monkeypatch):
    game = tmp_path / "duti_pain.html"
    game.write_text("""<script>const LEVELS = [
  { shortName: 'Chữ B', voiceText1: 'Chữ B! Bé hãy đọc theo cô: B!', voiceText2: 'Quả bóng! Tiếng Anh là Ball! Bé hãy đọc theo cô: Ball!' },
];</script>""", encoding="utf-8")
    calls = []

    def fake_engine(provider):
        rate = 24000 if provider == "kokoro" else 48000

        def speak(text, voice, out):
            calls.append((provider, voice, text))
            with wave.open(str(out), "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(b"\0\0" * (rate // 10))
        return speak
    from services.media import tts
    monkeypatch.setattr(tts, "_engine", fake_engine)
    monkeypatch.setattr(tts, "_tts_config", lambda: {"provider": "vieneu", "voice": "Trúc Ly",
                                                      "en": {"provider": "kokoro", "voice": "af_heart"}})
    assert gv.main(["--game", str(game)]) == 0
    assert ("vieneu", "Trúc Ly", "Chữ bờ! Bé hãy đọc theo cô: bờ!") in calls
    assert ("vieneu", "Trúc Ly", "Bé hãy nối theo nét đứt để viết Chữ bờ!") in calls
    assert [c for c in calls if c[0] == "kokoro"] == [("kokoro", "af_heart", "Ball!")] * 2
    assert ("vieneu", "Trúc Ly", "Quả bóng! Tiếng Anh là") in calls and ("vieneu", "Trúc Ly", "Bé hãy đọc theo cô:") in calls
    od = gv.out_dir(game)
    js = (od / "manifest.js").read_text(encoding="utf-8")
    files = json.loads(js[js.index("{"):js.rindex("}") + 1])["files"]
    mixed = od / files["Quả bóng! Tiếng Anh là Ball! Bé hãy đọc theo cô: Ball!"]
    assert mixed.is_file() and mixed.stat().st_size > 0
    calls.clear()
    assert gv.main(["--game", str(game)]) == 0 and calls == []                                # nothing changed: nothing read
