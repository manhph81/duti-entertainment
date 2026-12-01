"""ADR-0062: English cartoons and story-dubs — mouths from English words, numbers read in English, a dub story cut by
words, karaoke timed by words, each character's Kokoro voice. Vietnamese stays as it was (tests/media/test_viseme.py,
test_dub.py, test_dub_render.py, test_anim_job.py)."""
import json

import pytest

from libs.common.script_timing import count_units
from libs.contracts import dub as contract
from services.media import align
from services.media import anim_job as J
from services.media import dub
from services.media import dub_render as R
from services.media import viseme as V
from tests.media.test_anim_job import fake_speak, job  # noqa: F401  (a 2-character cartoon job, ffmpeg)

EN_STORY = ("Mia had waited 3 years for this letter. When it came, she didn't open it.\n\n"
            "Her brother laughed, but in 2026 the letter was still there, sealed, on the kitchen table.")


# ---------------------------------------------------------------- viseme
def test_english_is_read_word_by_word_with_its_numbers_in_english():
    assert V.spoken("In 2026, 3.5% of 1,500 kids don’t sleep.", "en") == [
        "in", "two", "thousand", "twenty", "six", "three", "point", "five", "percent", "of",
        "one", "thousand", "five", "hundred", "kids", "don't", "sleep"]
    assert V.spell_en("In 2026, 3.5% of 1,500") == "In two thousand twenty-six, three point five percent of one thousand five hundred"
    assert V.spell_number_en(0) == ["zero"] and V.spell_number_en(115) == ["one", "hundred", "fifteen"]
    assert V.groups("Hi, I am 3.5 years old.", "en") == [1, 7]                 # 3.5 is not a sentence end
    assert V.spoken("năm 2026") == ["năm", "hai", "nghìn", "không", "trăm", "hai", "mươi", "sáu"]   # Vietnamese as before


@pytest.mark.parametrize("word,want", [
    ("boom", ["closed", "u", "closed"]),          # lips meet on b / m
    ("very", ["fv", "ee"]), ("photo", ["fv", "o"]),
    ("make", ["closed", "open", "ee"]),           # a silent e makes the a long
    ("night", ["open", "ee"]), ("my", ["closed", "open", "ee"]),
    ("you", ["u"]), ("I", ["open", "ee"]), ("water", ["u", "open", "ee"]),
])
def test_an_english_words_mouth_shapes_come_from_its_letters(word, want):
    got = V.shapes(word, "en")
    assert [s for s, _ in got] == want and abs(sum(x for _, x in got) - 1) < 1e-9


def test_an_english_line_moves_the_mouth_once_per_word():
    env = [0.0] * 10 + [1.0] * 40 + [0.0] * 10 + [1.0] * 40 + [0.0] * 10      # two voiced stretches
    words = [{"w": "Hello", "start": 0.1, "end": 0.5}, {"w": "Bob", "start": 0.6, "end": 1.0}]
    tr = V.track("Hello Bob", env, fps=30, words=words, language="en")
    shapes = [s for _, s in tr]
    assert shapes[0] == "closed" and shapes[-1] == "closed" and "o" in shapes and "ee" in shapes
    assert [s for _, s in V.track("Hello Bob", env, fps=30, language="en")][-1] == "closed"     # no Whisper: an estimate


def test_whisper_keeps_an_english_contraction_one_word():
    assert align.syllables("I don't know, it’s 10%") == ["i", "don't", "know", "it’s", "10%"]


# ---------------------------------------------------------------- dub: lines, estimate, karaoke
def test_an_english_story_is_cut_by_words_and_its_numbers_read_in_english():
    long = ", ".join(["one two three four five six seven eight nine ten"] * 5) + "."
    parts = dub._pieces(long, "en")
    assert len(parts) > 1 and all(count_units(p, "en") <= dub.MAX_WORDS for p in parts) and " ".join(parts) == long
    assert dub._pieces(long) == dub._pieces(long, "vi")                         # Vietnamese: syllables, as before
    pieces = dub.split_story(contract.clean_story(EN_STORY), "en")
    assert pieces[0] == {"id": "p01-01", "para": 1, "text": "Mia had waited 3 years for this letter.", "syllables": 8,
                         "pause_after_s": contract.SENTENCE_PAUSE_S}
    assert dub.spoken_text("Mia had waited 3 years, 12.5% of 2026", "en") == \
        "Mia had waited three years, twelve point five percent of two thousand twenty-six"


def test_an_english_dub_brief_is_english_and_timed_in_words():
    story = contract.clean_story(EN_STORY)
    block = contract.dub_block("https://youtu.be/dQw4w9WgXcQ", None, "mine")
    en = contract.brief_fields(story, block, None, 2.5, language="en")
    vi = contract.brief_fields(story, block, None, 2.5)
    assert en["language"] == "en" and vi["language"] == "vi"
    assert en["duration_s"] == contract.brief_duration(story, 2.5, "en")
    assert contract.estimate_s(story, 2.5, "en") < contract.estimate_s(story, 2.5)          # words < syllables


def test_english_karaoke_gives_each_shown_word_the_words_it_is_read_with():
    heard = [(i * 0.2, i * 0.2 + 0.2) for i in range(7)]     # "in two thousand twenty six it rained"
    ws = R.word_times("In 2026 it rained.", "In two thousand twenty-six it rained.", heard, 2.0, "en")
    assert [w["w"] for w in ws] == ["In", "2026", "it", "rained."]
    assert ws[1] == {"w": "2026", "start": 0.2, "end": pytest.approx(1.0)}     # 4 words read
    assert ws[3]["start"] == pytest.approx(1.2)


def test_the_lines_step_of_an_english_dub_writes_english_narration(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    j = tmp_path / "0001"
    j.mkdir()
    brief = {"topic": "The letter", "audience": "a", "duration_s": 60, "language": "en", "platforms": ["tiktok"], "goal": "g",
             "pipeline": "story-dub", "aspect": "9:16", "dub": {"video_id": "dQw4w9WgXcQ", "licence": "mine"}}
    (j / "brief.json").write_text(json.dumps(brief), encoding="utf-8")
    (j / "story.md").write_text(contract.clean_story(EN_STORY) + "\n", encoding="utf-8")
    script = dub.lines("0001")
    first = script["sections"][0]
    assert first["subtitle_text"] == "Mia had waited 3 years for this letter."
    assert first["narration"] == "Mia had waited three years for this letter."
    assert first["end_s"] - first["start_s"] == pytest.approx(8 / 2.5, abs=0.01)     # 8 words at tts.en.words_per_s


# ---------------------------------------------------------------- cartoon voices
def test_an_english_cartoon_is_read_by_each_characters_kokoro_voice(job):  # noqa: F811
    b = json.loads((job / "brief.json").read_text(encoding="utf-8"))
    (job / "brief.json").write_text(json.dumps({**b, "language": "en"}), encoding="utf-8")
    assert J.job_language(job) == "en" and J.provider_for(job) == "kokoro"
    said: list = []
    r = J.voices("0201", speak=fake_speak(said), log=lambda m: None)
    assert r["read"] == 2 and [v for _, v in said] == ["af_bella", "af_nova"]          # biscuit, niblet (voice_en)
    t = json.loads((job / "assets" / "voice" / "timings.json").read_text(encoding="utf-8"))
    assert t["provider"] == "kokoro" and t["voices"] == {"biscuit": "af_bella", "niblet": "af_nova"}


def test_an_english_cartoon_without_a_characters_english_voice_stops(job, monkeypatch):  # noqa: F811
    b = json.loads((job / "brief.json").read_text(encoding="utf-8"))
    (job / "brief.json").write_text(json.dumps({**b, "language": "en"}), encoding="utf-8")
    real = J.P.load_puppet

    def no_en(pid):
        meta, base = real(pid)
        return {k: v for k, v in meta.items() if k != "voice_en"}, base
    monkeypatch.setattr(J.P, "load_puppet", no_en)
    with pytest.raises(J.JobError, match="chưa có giọng tiếng Anh"):
        J.plan_voices(job, "kokoro")
    assert J.plan_voices(job, "vieneu")[0]["voice"] == "Thùy Dung"            # the Vietnamese voice is still there
