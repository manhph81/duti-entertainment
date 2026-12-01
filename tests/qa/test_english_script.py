"""ADR-0049: an English story video — its length counted in words (tts.en.words_per_s), QA blocks Vietnamese words in
what the viewer hears / reads, the hook score only warns. Vietnamese scripts are unchanged."""

from services.qa import qa_script
from services.qa import script_timing as st

EN_BRIEF = {"duration_s": 20, "language": "en", "mode": "story"}
STORY = {"story": {"logline": "A wrong cake", "characters": [{"name": "Đức", "role": "courier"}]}, "facts": [], "avoid": []}


def _script(lines: list[str]) -> dict:
    kinds = ["hook"] + ["value"] * (len(lines) - 2) + ["cta"]
    secs = [{"id": f"s{i}", "kind": k, "narration": t, "subtitle_text": t, "curiosity_beat": k != "cta"}
            for i, (k, t) in enumerate(zip(kinds, lines))]
    total = st.assign_timings(secs, st.speaking_rate(language="en"), language="en")
    return {"sections": secs, "duration_s": total}


def test_words_not_syllables_for_english():
    assert st.count_words("[laughs] I don't know, Mai — it's twenty past nine!") == 8     # don't / it's = one word
    assert st.count_units("I don't know", "en") == 3 and st.count_units("I don't know", "vi") == 4
    assert st.brief_language({"language": "en"}) == "en"
    assert st.brief_language({"language": "fr"}) == st.brief_language({}) == st.brief_language(None) == "vi"
    assert st.speaking_rate(language="en") == 2.5 and st.speaking_rate() == st.speaking_rate(language="vi") > 4
    secs = [{"kind": "hook", "narration": "one two three four five"}]
    assert st.assign_timings(secs, rate=2.5, gap_s=0.0, language="en") == 2.0


def test_english_script_blocks_vietnamese_words_but_keeps_character_names():
    clean = _script(["Đức stared at the cake. It was not his.",
                     "The bride's mother was already at the door, smiling at him.",
                     "He had one minute to swap it back before anyone noticed.",
                     "Follow for the ending tomorrow."])
    r = qa_script.review(clean, {**EN_BRIEF, "duration_s": clean["duration_s"]}, STORY)
    assert not [i for i in r["issues"] if i["rule"] == "language"], r["issues"]
    assert r["metrics"]["unit"] == "words" and r["metrics"]["syllables"] == sum(st.count_words(s["narration"]) for s in clean["sections"])
    mixed = _script(["Đức stared at the cake. It was not his.",
                     "Cô dâu bước vào, mọi người im lặng nhìn anh.",
                     "He had one minute to swap it back before anyone noticed.",
                     "Follow for the ending tomorrow."])
    r = qa_script.review(mixed, {**EN_BRIEF, "duration_s": mixed["duration_s"]}, STORY)
    block = [i for i in r["issues"] if i["rule"] == "language"]
    assert len(block) == 1 and block[0]["level"] == "BLOCK" and block[0]["message"].startswith("s1:") and not r["passed"]
    assert qa_script.vietnamese_words("Hằng said hello to the café owner") == []      # a name, an English é
    assert qa_script.vietnamese_words("she said cảm ơn") == ["cảm", "ơn"]


def test_english_sentences_and_hook_score_only_warn():
    long = " ".join(["word"] * 22) + "."
    s = _script(["Đức stared at the cake.", long, "He ran.", "Follow for more."])
    r = qa_script.review(s, {**EN_BRIEF, "duration_s": s["duration_s"]}, STORY)
    sentence = [i for i in r["issues"] if i["rule"] == "sentence"]
    assert sentence and sentence[0]["message"].endswith("câu 22 từ (nên ≤ 20)") and sentence[0]["level"] == "WARN"
    assert all(i["level"] == "WARN" for i in r["issues"] if i["rule"] == "hook_score")


def test_vietnamese_script_review_is_unchanged():
    secs = [{"id": "hook", "kind": "hook", "narration": "Cô dâu bước vào.", "subtitle_text": "Cô dâu bước vào.", "start_s": 0, "end_s": 1}]
    secs.append({"id": "cta", "kind": "cta", "narration": "Theo dõi nhé.", "subtitle_text": "Theo dõi nhé.", "start_s": 1.2, "end_s": 2})
    r = qa_script.review({"sections": secs, "duration_s": 2}, {"duration_s": 2, "mode": "story"}, STORY)
    assert "unit" not in r["metrics"] and not [i for i in r["issues"] if i["rule"] == "language"]
