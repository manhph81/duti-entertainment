"""ADR-0056: a long story (📖 > 180 s) scores short sentences by share (3 points per long sentence in each 20); the
threshold (25 syllables) and every other video keep the source's rule (3 points per long sentence)."""
from __future__ import annotations

from services.qa import qa_script

SHORT = "Vy mở cửa bước vào nhà."                                     # 6 syllables
LONG = " ".join(["mưa"] * 27) + "."                                    # 27 > 25


def _script(dur: float, long_ids: set[int]) -> dict:
    secs = []
    for i in range(20):                                               # 20 sections × 2 sentences = 40 sentences
        kind = "hook" if i == 0 else ("cta" if i == 19 else "value")
        secs.append({"id": f"s{i:02d}", "kind": kind, "start_s": i * 4.0, "end_s": i * 4.0 + 4.0, "curiosity_beat": True,
                     "narration": f"{LONG if i in long_ids else SHORT} {SHORT}", "subtitle_text": SHORT})
    return {"title": "T", "duration_s": dur, "sections": secs}


def _points(dur: int, long_ids: set[int], **brief) -> tuple[int, list[str]]:
    b = {"topic": "Bánh cưới", "audience": "Gen Z", "duration_s": dur, "language": "vi", "mode": "story", **brief}
    r = qa_script.review(_script(dur, long_ids), b, None)
    return r["score"], [i["message"] for i in r["issues"] if i["rule"] == "sentence"]


def test_only_a_single_story_over_180_s_is_long():
    assert qa_script.is_long_story({"mode": "story", "duration_s": 720})
    assert not qa_script.is_long_story({"mode": "story", "duration_s": 180})
    assert not qa_script.is_long_story({"mode": "facts", "duration_s": 600})
    assert not qa_script.is_long_story({"mode": "story", "duration_s": 600, "pipeline": "animation"})
    assert not qa_script.is_long_story({"mode": "story", "duration_s": "x"})


def test_a_long_story_loses_points_by_share_of_long_sentences():
    """2 long of 40 sentences: a Short loses 6 (3 each), a long story 3 (= 2 × 3 × 20 / 40). Same warnings."""
    short_none, _ = _points(180, set())
    short_two, warn_short = _points(180, {3, 7})
    long_none, _ = _points(720, set())
    long_two, warn_long = _points(720, {3, 7})
    assert short_none - short_two == 6
    assert long_none - long_two == 3
    assert warn_short == warn_long and len(warn_long) == 2 and "s03: câu 27 âm tiết (nên ≤ 25)" in warn_long


def test_a_half_point_is_rounded_up():
    """1 long of 40: 10 − 1,5 = 8,5 → 9 (Python's round() would give 8, and 3 long: 5,5 → 6 — not one way)."""
    none, _ = _points(720, set())
    one, _ = _points(720, {3})
    three, _ = _points(720, {3, 7, 11})
    assert none - one == 1 and none - three == 4                                    # 9 and 6 of 10 (5,5 → 6)


def test_many_long_sentences_still_lose_every_point():
    """Job 0061, first try: ~30 % long sentences — still 0 of 10."""
    none, _ = _points(720, set())
    many, warns = _points(720, set(range(1, 14)))                     # 13 of 40 = 32 %
    assert none - many == 10 and len(warns) == 13
