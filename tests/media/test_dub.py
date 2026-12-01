"""Lồng tiếng truyện D2 (ADR-0059, docs/STORY-DUB-PLAN.md): source = the Tách beat song's video + separated sound copied
into the job; lines = story.md cut into sections WORD FOR WORD (numbers spelled out only in the narration); align =
Whisper or an empty words.json. No model is downloaded: beat.sh and the BeatPort are fakes."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from libs.common.script_timing import count_syllables
from libs.contracts import dub as contract
from libs.contracts.schemas import validate
from services.media import dub

ROOT = Path(__file__).resolve().parents[2]
STORY = ROOT / "docs" / "prompts" / "story.md"
BID = "20261209-101500-ab12"
BRIEF = {"topic": "Người vợ bị phụ bạc", "audience": "Người nghe truyện", "duration_s": 540, "language": "vi",
         "platforms": ["tiktok", "reels", "shorts"], "goal": "Nghe trọn truyện", "pipeline": "story-dub", "aspect": "9:16",
         "dub": {"video_id": "dQw4w9WgXcQ", "licence": "mine"}}
needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg")


@pytest.fixture
def job(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    j = tmp_path / "0001"
    j.mkdir()
    (j / "brief.json").write_text(json.dumps(BRIEF, ensure_ascii=False), encoding="utf-8")
    (j / "story.md").write_text(contract.clean_story(STORY.read_text(encoding="utf-8")) + "\n", encoding="utf-8")
    return j


# ---------------------------------------------------------------- lines
def test_the_owners_story_is_cut_word_for_word_into_short_pieces():
    story = contract.clean_story(STORY.read_text(encoding="utf-8"))
    pieces = dub.split_story(story)
    assert " ".join(" ".join(x["text"] for x in pieces).split()) == " ".join(" ".join(contract.paragraphs(story)).split())
    assert max(x["syllables"] for x in pieces) <= dub.MAX_SYL
    assert len({x["id"] for x in pieces}) == len(pieces) and pieces[0]["id"] == "p01-01"
    assert {x["para"] for x in pieces} == set(range(1, 34))
    assert pieces[0]["text"] == "Lâm Duệ và An Nhiên đã từng yêu nhau ba năm đắm say."
    ends = [x for x in pieces if x["pause_after_s"] == contract.PARAGRAPH_PAUSE_S]
    assert len(ends) == 32 and pieces[-1]["pause_after_s"] == 0.0          # a long pause after each paragraph but the last


def test_a_short_quote_stays_one_piece_and_a_long_sentence_is_cut_at_commas():
    par = 'Cô ta run rẩy: "Anh Duệ, em sợ quá... chỉ có anh mới bảo vệ được em." Rồi cô khóc.'
    assert dub._sentences(par) == ['Cô ta run rẩy: "Anh Duệ, em sợ quá... chỉ có anh mới bảo vệ được em."', "Rồi cô khóc."]
    long = ", ".join(["một hai ba bốn năm sáu bảy tám chín mười"] * 8) + "."
    parts = dub._pieces(long)
    assert len(parts) > 1 and all(count_syllables(p) <= dub.MAX_SYL for p in parts) and " ".join(parts) == long
    words = " ".join(["chữ"] * 100) + "."                                    # no comma at all: evenly by words
    assert all(count_syllables(p) <= dub.MAX_SYL for p in dub._pieces(words))


def test_numbers_are_spelled_out_only_in_what_the_voice_reads():
    assert dub.spoken_text("thức đến 2 giờ sáng, 3 năm tù") == "thức đến hai giờ sáng, ba năm tù"
    assert dub.spoken_text("tăng 12,5% trong 2026") == "tăng mười hai phẩy năm phần trăm trong hai nghìn không trăm hai mươi sáu"


def test_lines_writes_a_valid_script_and_keeps_a_hand_edit(job):
    script = dub.lines("0001")
    validate("script", script)
    validate("dub_lines", json.loads((job / "lines.json").read_text(encoding="utf-8")))
    sec = next(s for s in script["sections"] if "2 giờ sáng" in s["subtitle_text"])
    assert "hai giờ sáng" in sec["narration"] and "2" not in sec["narration"]
    assert script["sections"][0]["kind"] == "hook" and {s["kind"] for s in script["sections"][1:]} == {"value"}
    assert all(a["end_s"] <= b["start_s"] for a, b in zip(script["sections"], script["sections"][1:]))
    assert 420 <= script["duration_s"] <= 660
    script["sections"][0]["narration"] = "Lâm Duệ và An Nhiên, đã từng yêu nhau ba năm đắm say."       # a person's edit
    (job / "script.json").write_text(json.dumps(script, ensure_ascii=False), encoding="utf-8")
    assert dub.lines("0001")["sections"][0]["narration"].startswith("Lâm Duệ và An Nhiên,")        # same story: kept
    (job / "story.md").write_text("Truyện khác hẳn. Chỉ hai câu.\n", encoding="utf-8")
    again = dub.lines("0001")                                                                        # another story: made again
    assert [s["subtitle_text"] for s in again["sections"]] == ["Truyện khác hẳn.", "Chỉ hai câu."]


def test_lines_refuses_a_job_that_is_not_a_story_dub(job):
    (job / "brief.json").write_text(json.dumps({k: v for k, v in BRIEF.items() if k not in ("pipeline", "dub")}), encoding="utf-8")
    with pytest.raises(dub.DubError):
        dub.lines("0001")


# ---------------------------------------------------------------- source
def _tone(path: Path, seconds: float, video: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    src = ["-f", "lavfi", "-i", f"testsrc=size=320x180:rate=30:d={seconds}", "-f", "lavfi", "-i", f"sine=f=300:d={seconds}",
           "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac"] if video else \
          ["-f", "lavfi", "-i", f"sine=f=300:d={seconds}", "-ac", "2"]
    subprocess.run(["ffmpeg", "-v", "error", "-y", *src, str(path)], check=True)


def _song(tmp_path: Path, video: bool, beat: bool, kind: str = "youtube") -> Path:
    d = tmp_path / "_beat" / BID
    d.mkdir(parents=True)
    src = {"kind": kind, "file": "source.m4a", **({"video_id": "dQw4w9WgXcQ", "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"}
                                                  if kind == "youtube" else {})}
    (d / "beat.json").write_text(json.dumps({"id": BID, "title": "Nhạc nền phim", "created_at": "x", "source": src}), encoding="utf-8")
    if video:
        _tone(d / "video.mp4", 2.0, video=True)
    if beat:
        _beat_files(d, "htdemucs.yaml")
    return d


def _beat_files(d: Path, model: str) -> None:
    _tone(d / "beat.wav", 2.0)
    _tone(d / "removed.mp3", 2.0)
    data = json.loads((d / "beat.json").read_text(encoding="utf-8"))
    data["result"] = {"model": model, "label": "Demucs", "at": "2026-12-09T10:00:00+07:00"}
    (d / "beat.json").write_text(json.dumps(data), encoding="utf-8")


@pytest.fixture
def beat_port(monkeypatch):
    calls = []

    class Fake:
        def beat_add_link(self, link):
            calls.append(link)
            return {"id": BID}

    from libs.common import ports
    monkeypatch.setattr(ports, "beat", lambda: Fake())
    return calls


@needs_ffmpeg
def test_source_downloads_and_separates_what_the_song_lacks_then_copies_it_in(job, tmp_path, beat_port):
    d = _song(tmp_path, video=False, beat=False)
    ran = []

    def fake_beat(argv):
        ran.append(argv)
        if argv[0] == "fetch":
            _tone(d / "video.mp4", 2.0, video=True)
        if argv[0] == "split":
            _beat_files(d, "htdemucs.yaml")

    out = dub.source("0001", run_beat=fake_beat)
    assert beat_port == ["dQw4w9WgXcQ"]                                     # only the id, never the typed link
    assert ran == [["fetch", BID, "--video"], ["split", BID, "--model", "demucs"]]
    validate("source", out)
    assert out["separator"]["key"] == "demucs" and out["licence"] == "mine" and out["video_id"] == "dQw4w9WgXcQ"
    assert abs(out["video"]["duration_s"] - 2.0) < 0.2 and out["video"]["width"] == 320
    for f in ("video.mp4", "bed.wav", "removed.mp3"):
        assert (job / "assets" / "source" / f).is_file()
    ran.clear()
    assert dub.source("0001", run_beat=fake_beat) == out and ran == []      # same song, same separation: nothing again


@needs_ffmpeg
def test_source_with_another_model_separates_again(job, tmp_path, beat_port):
    d = _song(tmp_path, video=True, beat=True)
    ran = []
    dub.source("0001", run_beat=lambda argv: ran.append(argv))
    assert ran == []                                                         # the song had everything
    dub.source("0001", model="demucs_ft", run_beat=lambda argv: ran.append(argv) or _beat_files(d, "htdemucs_ft.yaml"))
    assert ran == [["split", BID, "--model", "demucs_ft"]]
    assert json.loads((job / "source.json").read_text(encoding="utf-8"))["separator"]["key"] == "demucs_ft"


@needs_ffmpeg
def test_a_song_uploaded_as_a_file_has_no_video_to_dub(job, tmp_path, beat_port):
    _song(tmp_path, video=False, beat=True, kind="file")
    (job / "brief.json").write_text(json.dumps({**BRIEF, "dub": {"beat_id": BID, "licence": "private"}}), encoding="utf-8")
    with pytest.raises(dub.DubError, match="không có video"):
        dub.source("0001", run_beat=lambda argv: None)
    assert beat_port == []                                                   # beat_id given: no link to resolve


@needs_ffmpeg
def test_library_music_only_downloads_the_video_and_drops_an_old_separation(job, tmp_path, beat_port):
    d = _song(tmp_path, video=False, beat=False)
    (job / "assets" / "source").mkdir(parents=True, exist_ok=True)
    (job / "assets" / "source" / "bed.wav").write_bytes(b"old")                  # a separation of before (music = video)
    (job / "brief.json").write_text(json.dumps({**BRIEF, "dub": {**BRIEF["dub"], "music": "library"}}), encoding="utf-8")
    ran = []

    def fake_beat(argv):
        ran.append(argv)
        _tone(d / "video.mp4", 2.0, video=True)

    out = dub.source("0001", run_beat=fake_beat)
    assert ran == [["fetch", BID, "--video"]]                                    # no split: the video's sound is not used
    validate("source", out)
    assert out["music"] == "library" and "bed" not in out and "separator" not in out
    assert not (job / "assets" / "source" / "bed.wav").exists()
    ran.clear()
    assert dub.source("0001", run_beat=fake_beat) == out and ran == []
    with pytest.raises(dub.DubError, match="không cần tách"):
        dub.source("0001", model="demucs_ft", run_beat=fake_beat)


def test_the_cli_source_step_with_library_music_has_no_separator(job, monkeypatch, tmp_path):
    """job 0062: `dub.sh source` wrote source.json, then KeyError 'separator' on its one-line result (ADR-0061)."""
    out = {"beat_id": BID, "title": "t", "music": "library", "made_at": "x",
           "video": {"file": "assets/source/video.mp4", "duration_s": 464.5}}
    monkeypatch.setattr(dub, "source", lambda job, model=None: out)
    res = tmp_path / "result.json"
    monkeypatch.setenv("STUDIO_RESULT", str(res))
    assert dub.main(["source", "0001"]) == 0


def test_the_music_block_of_the_brief():
    C = contract
    assert C.music_block(None, None) == {} and C.music_kind({"dub": {}}) == "video"
    assert C.music_block("library", None) == {"music": "library"}
    assert C.music_block(None, "Lofi đêm (v2).mp3") == {"music": "library", "music_track": "Lofi đêm (v2).mp3"}
    for bad in (("video", "a.mp3"), ("radio", None), ("library", "../x.mp3"), ("library", "a.exe")):
        with pytest.raises(C.StoryError):
            C.music_block(*bad)


# ---------------------------------------------------------------- align + CLI
def test_align_without_whisper_writes_an_empty_words_file(job, monkeypatch):
    from services.media import align as A
    monkeypatch.setattr(A, "ready", lambda: False)
    assert dub.align("0001") == {"aligned": [], "estimate": True}
    assert json.loads((job / "assets" / "voice" / "words.json").read_text()) == {"model": "estimate", "sections": {}}


def test_the_cli_runs_a_step_and_says_what_is_missing(job):
    assert dub.main(["lines", "0001"]) == 0 and (job / "script.json").is_file()
    with pytest.raises(SystemExit, match="Chưa có"):                            # render before the steps it needs
        dub.main(["render", "0001"])
    with pytest.raises(SystemExit):                                              # voices: ./scripts/dub.sh voices (tts.py)
        dub.main(["voices", "0001"])
