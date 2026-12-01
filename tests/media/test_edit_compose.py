from services.media.overlays import _is_hl, clean
from services.media.compose import zoompan_expr
from services.media.edit import chunk_text, highlights_for, time_chunks


def test_chunk_text_splits_on_punctuation_and_avoids_weak_endings():
    chunks = chunk_text("Còn sự thật thứ năm có thể cứu buổi sáng của bạn. Xem đến cuối nhé.")
    assert chunks[-1] == "Xem đến cuối nhé."
    assert all(not c.split()[-1].lower() in {"có", "của"} for c in chunks)
    assert all(len(c.split()) <= 8 for c in chunks)


def test_time_chunks_covers_span_in_order():
    out = time_chunks(["một hai", "ba bốn năm sáu"], 10.0, 13.0)
    assert out[0][1] == 10.0 and abs(out[-1][2] - 13.0) < 1e-6
    assert out[0][2] == out[1][1] and (out[1][2] - out[1][1]) > (out[0][2] - out[0][1])


def test_highlights_include_numbers_and_scene_words():
    assert highlights_for("ngang người có nồng độ cồn 0,05%.", ["uống rượu"]) == ["0,05%."] or \
        "0,05%" in "".join(highlights_for("ngang người có nồng độ cồn 0,05%.", []))
    assert "uống rượu" in highlights_for("như người đã uống rượu.", ["uống rượu"])


def test_short_highlight_tokens_match_exactly():
    assert _is_hl("2", ["2"]) and not _is_hl("20", ["2"]) and _is_hl("0,05%.", ["0,05%"])


def test_multiword_highlight_matches_phrase_only():
    from services.media.overlays import highlight_mask
    words = "Người ngủ bù chỉ ngủ thêm".split()
    assert highlight_mask(words, ["ngủ bù"]) == {1, 2}
    assert highlight_mask("đã uống rượu.".split(), ["uống rượu"]) == {1, 2}


def test_clean_strips_emoji():
    assert clean("Sự thật #5 cứu buổi sáng 👀") == "Sự thật #5 cứu buổi sáng"
    assert clean("Comment giờ bạn ngủ tối qua ⬇️") == "Comment giờ bạn ngủ tối qua"
    assert clean("A → B ≤ 6") == "A → B ≤ 6"


def test_zoompan_expressions():
    assert "z='1+0.12*(on/89)'" in zoompan_expr("zoom_in", 90)
    assert "(1-(on/89))" in zoompan_expr("pan_left", 90)
    assert zoompan_expr("unknown", 90) == zoompan_expr("none", 90)


def test_duration_window_follows_brief(tmp_path):
    import json
    from services.media.compose import duration_window
    assert duration_window(tmp_path) == (54.0, 66.0)                    # no brief → 60 s default (SPEC P0)
    (tmp_path / "brief.json").write_text(json.dumps({"duration_s": 45}), encoding="utf-8")
    assert duration_window(tmp_path) == (40.5, 49.5)                    # LINE "video … | … | 45"


def test_frame_rate_parsing():
    from libs.platform.env import frame_rate
    assert frame_rate("30/1") == 30.0 and frame_rate("30000/1001") == 29.97
    assert frame_rate("0/0") is None and frame_rate("") is None and frame_rate("abc") is None


def test_pauses_shrink_when_the_real_voice_is_long():
    """job 0009: script estimate 62.3 s, real voice 64.0 s + 8 gaps 0.25 + tail 0.8 = 66.8 s > 66 s (60 s ±10 %)."""
    from services.media import edit
    gap, tail = edit.fit_pauses(64.0, 9, 60)
    assert (gap, tail) == (0.159, 0.531) and round(64.0 + gap * 8 + tail, 2) == 65.8
    assert edit.fit_pauses(55.0, 9, 60) == (edit.GAP_S, edit.TAIL_S)               # fits: normal pauses
    assert edit.fit_pauses(80.0, 9, 60) == (edit.MIN_GAP_S, edit.MIN_TAIL_S)       # too long anyway: shortest pauses (QA says so)
    assert edit.fit_pauses(64.0, 9, None) == (edit.GAP_S, edit.TAIL_S)
    # too short (job 0014: voice 51.04 s, 9 sections → 53.84 s < 54 s): the tail holds longer first
    gap, tail = edit.fit_pauses(51.04, 9, 60)
    assert gap == edit.GAP_S and tail == 1.16 and round(51.04 + gap * 8 + tail, 2) == 54.2
    gap, tail = edit.fit_pauses(45.0, 9, 60)                                         # far too short: tail max, then gaps
    assert tail == edit.MAX_TAIL_S and edit.GAP_S < gap <= edit.MAX_GAP_S



def test_word_timed_subtitles_stay_inside_their_section(tmp_path, monkeypatch):
    """Whisper times put the last line near the section end: it never runs past it (into the pause / next section)."""
    import json
    import shutil
    from libs.platform import PROJECT_ROOT
    from services.media import align, edit
    src = PROJECT_ROOT / "tests" / "golden" / "0001"
    if not (src / "assets" / "voice" / "timings.json").is_file():
        import pytest
        pytest.skip("needs real job 0001 voice")
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    shutil.copytree(src, tmp_path / "0001", ignore=shutil.ignore_patterns("history", "images", "build", "qa", "*.mp4", "versions"))
    script = {s["id"]: s for s in json.loads((tmp_path / "0001" / "script.json").read_text())["sections"]}
    timings = json.loads((tmp_path / "0001" / "assets" / "voice" / "timings.json").read_text())["sections"]
    # every syllable "heard" in the last 5 % of its section → the chunks bunch up at the end
    fake = {t["section_id"]: {"key": align._key(t, tmp_path / "0001" / t["file"]), "matched": 1.0,
                              "words": [{"w": w, "start": t["duration_s"] * 0.95, "end": t["duration_s"]}
                                        for w in align.syllables(script[t["section_id"]]["narration"])]} for t in timings}
    (tmp_path / "0001" / "assets" / "voice" / "words.json").write_text(json.dumps({"sections": fake}), encoding="utf-8")
    e = edit.build("0001")
    for v in e["voice"]:
        a, b = v["start_s"], v["start_s"] + v["duration_s"]
        for s in (x for x in e["subtitles"] if a <= x["start_s"] < b):
            assert s["end_s"] <= b + 1e-6 and s["end_s"] > s["start_s"], (v["section_id"], s)
