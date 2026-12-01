"""Tests for music-lyric contract, ASS lyric presets, and LRC parsing (ADR-0065)."""

from __future__ import annotations

import pytest

from libs.contracts import music_lyric as ml
from libs.contracts import schemas
from services.media import lyric_styles, music_lyric


def test_strip_vi_accents():
    assert ml.strip_vi_accents("Màn đêm đến cùng bầu trời, đã che lấp") == "Man dem den cung bau troi, da che lap"
    assert ml.strip_vi_accents("Đêm mưa") == "Dem mua"


def test_music_lyric_block_and_brief_schema():
    block = ml.music_lyric_block(
        bg_kind="upload_image",
        bg_file="bg.jpg",
        audio_kind="upload",
        audio_file="song.mp3",
        lyric_style="typewriter_left",
        strip_accents=True,
        overlay_dim=0.35,
        ken_burns=True,
        licence="mine",
    )
    fields = ml.brief_fields(block, "9:16")
    brief = {
        "topic": "Dem mua lofi",
        "audience": "Nguoi nghe nhac",
        "platforms": ["tiktok"],
        "goal": "Chill",
        **fields,
    }
    schemas.validate("brief", brief)
    assert ml.may_post(brief) is True


def test_image_cannot_use_video_audio():
    with pytest.raises(ml.MusicLyricError):
        ml.music_lyric_block(
            bg_kind="upload_image",
            bg_file="bg.png",
            audio_kind="video",
            licence="mine",
        )


def test_private_cannot_post():
    block = ml.music_lyric_block(
        bg_kind="youtube",
        link="https://youtu.be/dQw4w9WgXcQ",
        audio_kind="video",
        licence="private",
    )
    assert ml.may_post({"pipeline": ml.PIPELINE, "music_lyric": block}) is False


@pytest.mark.parametrize("style_id", ml.LYRIC_STYLES)
def test_build_ass_all_presets(style_id: str):
    lines = [
        {
            "start": 1.0,
            "end": 3.0,
            "text": "Màn đêm đến",
            "words": [
                {"w": "Màn", "start": 1.0, "end": 1.5},
                {"w": "đêm", "start": 1.5, "end": 2.2},
                {"w": "đến", "start": 2.2, "end": 3.0},
            ],
        },
        {
            "start": 3.2,
            "end": 5.0,
            "text": "cùng bầu trời",
            "words": [
                {"w": "cùng", "start": 3.2, "end": 3.8},
                {"w": "bầu", "start": 3.8, "end": 4.4},
                {"w": "trời", "start": 4.4, "end": 5.0},
            ],
        },
    ]
    ass_out = lyric_styles.build_ass(lines, aspect="9:16", style_id=style_id, strip_accents=(style_id == "typewriter_left"))
    assert "[V4+ Styles]" in ass_out
    assert "Dialogue:" in ass_out
    if style_id == "typewriter_left":
        assert "Man" in ass_out
        assert "\\alpha&HFF&" in ass_out
        ass_top = lyric_styles.build_ass(lines, aspect="9:16", style_id=style_id, lyric_pos="top")
        assert ",7,84,180,220,1" in ass_top
    if style_id == "scroll_3line":
        assert "Dialogue: 1," in ass_out


def test_parse_lrc():
    lrc = "[00:01.00]Màn đêm đến\n[00:04.50]cùng bầu trời\n"
    parsed = music_lyric._parse_lrc(lrc, 20.0)
    assert len(parsed) == 2
    assert parsed[0]["start"] == 1.0
    assert parsed[0]["text"] == "Màn đêm đến"
    assert len(parsed[0]["words"]) == 3


def test_group_sentences_splits_on_capitalized_sentence_start():
    heard = [
        {"w": "để", "start": 61.0, "end": 61.2},
        {"w": "cải", "start": 61.2, "end": 61.46},
        {"w": "chính", "start": 61.46, "end": 61.74},
        {"w": "Vì", "start": 61.74, "end": 62.04},
        {"w": "một", "start": 62.04, "end": 62.16},
        {"w": "người", "start": 62.16, "end": 62.4},
    ]
    lines = music_lyric._group_sentences(heard)
    assert len(lines) == 2
    assert lines[0]["text"] == "để cải chính"
    assert lines[1]["text"] == "Vì một người"


def _heard(text: str, start: float, step: float = 0.3) -> list[dict]:
    return [{"w": w, "start": round(start + i * step, 3), "end": round(start + (i + 1) * step, 3)} for i, w in enumerate(text.split())]


def test_what_whisper_invents_over_the_outro_is_dropped():
    """Job 0068: "Hãy subscribe cho kênh Ghiền Mì Gõ…" was burned twice into a song nobody sang it in."""
    song = _heard("Ta từng có một mùa hoa, biết cách giữ hoa", 10)
    outro = "Hãy subscribe cho kênh Ghiền Mì Gõ Để không bỏ lỡ những video hấp dẫn"
    kept, dropped = ml.drop_invented(song + _heard(outro, 165) + _heard("Cảm ơn các bạn đã theo dõi.", 185))
    assert kept == song and len(dropped) == 1 and dropped[0].startswith("Hãy subscribe") and dropped[0].endswith("theo dõi.")
    # words of real songs that only look alike stay
    real = _heard("Cảm ơn em đã đến, hẹn gặp lại các bạn ngày sau, để không bỏ lỡ nhau, phụ đề cuộc đời", 0)
    assert ml.drop_invented(real) == (real, [])
    assert ml.drop_invented([]) == ([], [])


def test_a_phrase_lasting_no_time_was_never_sung():
    flat = [{"w": w, "start": 50.0, "end": 50.0} for w in "một câu lạ không ai hát cả".split()]
    song = _heard("anh nhớ em", 48)
    assert ml.drop_invented(song + flat + _heard("rất nhiều", 51)) == (song + _heard("rất nhiều", 51), ["một câu lạ không ai hát cả"])
    assert ml.drop_invented(song + flat[:3]) == (song + flat[:3], [])            # a few squeezed words: normal in a fast line


def test_align_leaves_the_invented_words_out(tmp_path, monkeypatch, capsys):
    import json
    import subprocess
    from services.media import align as whisper
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    j = tmp_path / "0001"
    j.mkdir()
    (j / "brief.json").write_text(json.dumps({"pipeline": "music-lyric", "language": "vi", "music_lyric": {}}), encoding="utf-8")
    (j / "source.json").write_text(json.dumps({"audio_file": "a.wav", "duration_s": 60}), encoding="utf-8")
    heard = _heard("Ta từng có một mùa hoa", 5) + _heard("Hãy subscribe cho kênh Ghiền Mì Gõ", 50)
    monkeypatch.setattr(whisper, "ready", lambda: True)
    monkeypatch.setattr(music_lyric.subprocess, "run",
                        lambda *a, **k: subprocess.CompletedProcess(a, 0, json.dumps({"song": heard}), ""))
    out = music_lyric.align("0001")
    assert [ln["text"] for ln in out["lines"]] == ["Ta từng có một mùa hoa"]
    assert "Whisper tự bịa" in capsys.readouterr().err
