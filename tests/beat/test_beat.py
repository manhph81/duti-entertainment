"""Tách beat (services/beat/beat.py + beat_worker.py): folders, YouTube items, separation with a fake separator."""
import json
import shutil
import subprocess
import sys
import types
from pathlib import Path

import pytest

from libs.contracts import schemas
from services.beat import beat as B
from services.beat import beat_worker as W

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg")
VID = "dQw4w9WgXcQ"
URL = f"https://www.youtube.com/watch?v={VID}"      # what fetch() is given: YouTube or a Facebook Reel (ADR-0068)


def tone(path: Path, seconds: float = 3, freq: int = 440) -> Path:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=f={freq}:d={seconds}", "-ac", "2", str(path)], check=True)
    return path


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("STUDIO_MUSIC_DIR", str(tmp_path / "music"))
    return tmp_path


def test_add_file_checks_and_lists(data):
    it = B.add_file("Ngã 3 Nghị Lực.mp3", tone(data / "a.mp3").read_bytes())
    assert B.ID_RE.match(it["id"]) and it["title"] == "Ngã 3 Nghị Lực" and it["has_source"] and not it["has_beat"]
    assert 2.5 < it["source"]["duration_s"] < 3.5 and it["source"]["file"] == "source.mp3"
    schemas.validate("beat", B.read(it["id"]))
    assert [x["id"] for x in B.items()] == [it["id"]]
    with pytest.raises(B.BeatError, match="Chỉ nhận file nhạc"):
        B.add_file("x.exe", b"zz")
    with pytest.raises(B.BeatError, match="không phải nhạc"):
        B.add_file("x.mp3", b"not audio")
    assert len(B.items()) == 1                                         # refused uploads leave no folder behind
    for bad in ("../x", "2026", "20261130-145501-zzzz", ""):
        with pytest.raises(B.BeatError):
            B.folder(bad)


def test_too_long_is_refused(data, monkeypatch):
    monkeypatch.setattr(B, "MAX_S", 2)
    with pytest.raises(B.BeatError, match="tối đa"):
        B.add_file("long.wav", tone(data / "l.wav", 3).read_bytes())
    assert B.items() == []


def test_youtube_item_fetch_once_and_same_video_reused(data, monkeypatch):
    it = B.add_link(f"https://youtu.be/{VID}?si=x")
    assert it["source"] == {"kind": "youtube", "video_id": VID, "url": f"https://www.youtube.com/watch?v={VID}"}
    assert not it["has_source"] and B.add_link(VID)["id"] == it["id"]   # same video → same folder
    with pytest.raises(B.BeatError, match="playlist"):
        B.add_link("https://www.youtube.com/playlist?list=PL1")
    calls = []

    def fake_fetch(link, out, video=False):
        calls.append(link)
        out.mkdir(parents=True, exist_ok=True)
        return tone(out / f"Ngã 3 Nghị Lực - 7dnight [{VID}].mp3")
    from services.beat import beat_fetch
    monkeypatch.setattr(beat_fetch, "fetch", fake_fetch)
    got = B.fetch(it["id"])
    assert got["title"] == "Ngã 3 Nghị Lực - 7dnight" and got["has_source"] and got["source"]["file"] == "source.mp3"
    assert not (B.folder(it["id"]) / "_dl").exists()
    B.fetch(it["id"])
    assert calls == [URL]                                              # downloaded once


def test_split_writes_beat_and_result(data, monkeypatch):
    it = B.add_file("song.wav", tone(data / "s.wav").read_bytes())
    monkeypatch.setattr(B, "installed", lambda: False)               # this machine may have the real tool
    with pytest.raises(SystemExit, match="Chưa cài"):
        B.split(it["id"])
    seen = {}

    def fake_worker(wav, out, crowd, denoise, model="htdemucs.yaml"):
        seen.update(wav=wav, crowd=crowd, denoise=denoise)
        tone(out / "beat.wav", 3, 220)
        tone(out / "removed.wav", 3, 880)
        return {"ok": True, "model": "htdemucs.yaml", "seconds": 1.5}
    monkeypatch.setattr(B, "installed", lambda: True)
    monkeypatch.setattr(B, "run_worker", fake_worker)
    got = B.split(it["id"], crowd=True)
    d = B.folder(it["id"])
    assert got["has_beat"] and set(got["files"]) == {"beat.mp3", "beat.wav", "removed.mp3", "karaoke.m4a"} and not (d / "_split").exists()
    assert got["has_karaoke_audio"] and not got["has_karaoke"]            # no video: the karaoke is sound only
    assert seen["crowd"] and not seen["denoise"] and seen["wav"].suffix == ".wav"
    r = B.read(it["id"])["result"]
    assert r["model"] == "htdemucs.yaml" and r["crowd"] and not r["denoise"] and r["bass_guard_hz"] == B.BASS_GUARD_HZ
    yt = B.add_link(VID)
    with pytest.raises(B.BeatError, match="lấy nhạc trước"):
        B.split(yt["id"])


def test_to_library_and_delete(data, monkeypatch):
    it = B.add_file("Ngã 3.wav", tone(data / "s.wav").read_bytes())
    with pytest.raises(B.BeatError, match="Tách beat trước"):
        B.to_library(it["id"])
    d = B.folder(it["id"])
    tone(d / "beat.mp3")
    name = B.to_library(it["id"], "dùng riêng")
    lib = data / "music"
    assert name == "nga-3-beat.mp3" and (lib / name).is_file() and B.to_library(it["id"]) == "nga-3-beat-2.mp3"
    note = (lib / name).with_suffix(".txt").read_text(encoding="utf-8")
    assert "Beat tách từ: Ngã 3" in note and "dùng riêng" in note and "giấy phép" in note
    assert not (lib / "nga-3-beat.licence.json").exists()               # never claims a licence by itself
    assert B.read(it["id"])["library"] == "nga-3-beat-2.mp3"
    moved = B.delete(it["id"])
    assert moved.startswith("_trash/beat-") and (data / "data" / moved / "beat.json").is_file() and B.items() == []


# ---------------------------------------------------------------- worker (separator venv), with a fake separator
def fake_separator(monkeypatch, removed_by_crowd: str = "Crowd"):
    """audio_separator stand-in: every model writes its stems with ffmpeg (Demucs 4 stems, the others 2)."""
    mod = types.ModuleType("audio_separator.separator")
    loaded = []

    class Separator:
        def __init__(self, output_dir, **kw):
            self.out = Path(output_dir)
            self.kw = kw

        def load_model(self, model_filename):
            self.model = model_filename
            loaded.append((model_filename, self.kw.get("use_autocast")))

        def separate(self, src):
            stems = {"htdemucs.yaml": ["Vocals", "Drums", "Bass", "Other"], W.CROWD: [removed_by_crowd, "No Crowd"],
                     W.DENOISE: ["Noise", "No Noise"]}[self.model]
            names = []
            for s in stems:
                n = f"{Path(src).stem}_({s})_{Path(self.model).stem}.wav"
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-af", "volume=0.25", str(self.out / n)], check=True)
                names.append(n)
            return names
    mod.Separator = Separator
    monkeypatch.setitem(sys.modules, "audio_separator", types.ModuleType("audio_separator"))
    monkeypatch.setitem(sys.modules, "audio_separator.separator", mod)
    return loaded


def test_worker_demucs_then_crowd_and_denoise(tmp_path, monkeypatch, capsys):
    loaded = fake_separator(monkeypatch)
    src = tone(tmp_path / "in.wav")
    out = tmp_path / "out"
    out.mkdir()
    assert W.main(["--in", str(src), "--out", str(out), "--models-dir", str(tmp_path / "m"), "--crowd", "--denoise"]) == 0
    assert (out / "beat.wav").is_file() and (out / "removed.wav").is_file() and not (out / "_work").exists()
    assert [m for m, _ in loaded] == ["htdemucs.yaml", W.CROWD, W.DENOISE] and all(fp16 for _, fp16 in loaded)
    last = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert last["ok"] and last["crowd"] and last["denoise"] and last["model"] == "htdemucs.yaml"


def test_worker_refuses_when_no_voice_stem(tmp_path, monkeypatch):
    fake_separator(monkeypatch)
    mod = sys.modules["audio_separator.separator"]
    orig = mod.Separator.separate
    mod.Separator.separate = lambda self, src: [n for n in orig(self, src) if "Vocals" not in n]
    out = tmp_path / "out"
    out.mkdir()
    with pytest.raises(SystemExit, match="không tách được"):
        W.main(["--in", str(tone(tmp_path / "in.wav")), "--out", str(out), "--models-dir", str(tmp_path / "m")])


def test_bass_guard_gives_the_bass_back(tmp_path):
    """What a crowd / noise model took below 150 Hz goes back into the beat: a 60 Hz 'bass' wrongly removed returns."""
    keep = tone(tmp_path / "k.wav", 2, 1000)
    gone = tone(tmp_path / "g.wav", 2, 60)
    W.mix_guarded([keep], [gone], tmp_path / "b.wav", tmp_path / "r.wav", 150)

    def rms(f):
        out = subprocess.run(["ffmpeg", "-nostats", "-i", str(f), "-af", "astats=measure_perchannel=none", "-f", "null", "-"],
                             capture_output=True, text=True).stderr
        return float([ln for ln in out.splitlines() if "RMS level dB" in ln][-1].split()[-1])
    assert rms(tmp_path / "r.wav") < rms(gone) - 20                    # the 60 Hz tone is (almost) not removed any more
    assert W.split_keep([Path("x_(Vocals)_m.wav"), Path("x_(No Crowd)_m.wav")]) == ([Path("x_(No Crowd)_m.wav")], [Path("x_(Vocals)_m.wav")])


def test_beat_tasks_build_checked_argv(data):
    from services.orchestrator import tasks as T
    it = B.add_file("song.wav", tone(data / "s.wav").read_bytes())
    yt = B.add_link(VID)
    s = T.KINDS["beat_split"].build({"id": it["id"], "crowd": "1"})
    assert s.argv == ["./scripts/beat.sh", "split", it["id"], "--crowd"] and s.gpu and s.key() == f"beat:{it['id']}"
    f = T.KINDS["beat_fetch"].build({"id": yt["id"], "split": "1", "denoise": "1"})
    assert f.argv == ["./scripts/beat.sh", "fetch", yt["id"], "--split", "--denoise"] and f.gpu
    assert not T.KINDS["beat_fetch"].build({"id": yt["id"]}).gpu                  # download only: no GPU lock
    assert T.KINDS["beat_install"].build({}).argv == ["./scripts/beat.sh", "install"]
    for kind, params, msg in (("beat_split", {"id": yt["id"]}, "Lấy nhạc trước"), ("beat_fetch", {"id": it["id"]}, "không phải link"),
                              ("beat_split", {"id": "../../etc"}, "Không thấy"), ("beat_split", {"id": f"{it['id']}; rm -rf /"}, "Không thấy")):
        with pytest.raises(T.TaskError, match=msg):
            T.KINDS[kind].build(params)


def clip(path: Path, seconds: float = 3) -> Path:
    """A tiny H.264 + AAC mp4 like the ones yt-dlp gives."""
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc=size=160x90:rate=10:duration={seconds}",
                    "-f", "lavfi", "-i", f"sine=f=330:d={seconds}", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                    "-shortest", str(path)], check=True)
    return path


def test_video_fetch_gives_the_song_and_karaoke_after_split(data, monkeypatch):
    from services.beat import beat_fetch
    got = []

    def fake_fetch(vid, out, video=False):
        got.append(video)
        out.mkdir(parents=True, exist_ok=True)
        return clip(out / f"Bài hát [{VID}].mp4") if video else tone(out / f"Bài hát [{VID}].mp3")
    monkeypatch.setattr(beat_fetch, "fetch", fake_fetch)
    it = B.fetch(B.add_link(VID)["id"], video=True)
    d = B.folder(it["id"])
    assert got == [True] and it["has_video"] and it["source"]["file"] == "source.m4a" and it["source"]["video"] == "video.mp4"
    assert not it["has_karaoke"]                                       # no beat yet
    B.fetch(it["id"], video=True)
    assert got == [True]                                               # video once; the song came with it

    def fake_worker(wav, out, crowd, denoise, model="htdemucs.yaml"):
        tone(out / "beat.wav", 3, 220)
        tone(out / "removed.wav", 3, 880)
        return {"ok": True, "model": "htdemucs.yaml", "seconds": 1}
    monkeypatch.setattr(B, "installed", lambda: True)
    monkeypatch.setattr(B, "run_worker", fake_worker)
    (d / B.REF_PITCH).write_text("{}")
    it = B.split(it["id"])
    assert it["has_karaoke"] and not (d / B.REF_PITCH).exists()        # new separation: original voice measured again
    streams = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name", "-of", "csv=p=0",
                              str(d / "karaoke.mp4")], capture_output=True, text=True).stdout.split()
    assert sorted(streams) == ["aac,audio", "h264,video"]               # picture kept as is, sound = beat
    # a song fetched as mp3 first, then the video: karaoke made right away
    up = B.add_link("https://youtu.be/aaaaaaaaaaa")
    B.fetch(up["id"])
    B.split(up["id"])
    assert B.fetch(up["id"], video=True)["has_karaoke"] and got[-2:] == [False, True]


def test_takes_add_score_mix_delete(data, monkeypatch):
    it = B.add_file("song.wav", tone(data / "s.wav", 6).read_bytes())
    d = B.folder(it["id"])
    with pytest.raises(B.BeatError, match="Chưa tách beat"):
        B.add_take(it["id"], "take.webm", b"x")
    tone(d / "beat.wav", 6, 220)
    tone(d / "removed.mp3", 6, 440)
    tone(d / "beat.mp3", 6, 220)
    rec = tone(data / "rec.ogg", 4, 440).read_bytes()
    for name, body, msg in (("x.exe", rec, "Bản thu phải là"), ("short.ogg", tone(data / "sh.ogg", 1).read_bytes(), "quá ngắn")):
        with pytest.raises(B.BeatError, match=msg):
            B.add_take(it["id"], name, body)
    # what Chrome's MediaRecorder sends: a webm written as a stream, without duration (ffprobe: N/A)
    streamed = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=f=440:d=4", "-c:a", "libopus", "-f", "webm", "pipe:1"],
                              capture_output=True, check=True).stdout
    w = B.add_take(it["id"], "take.webm", streamed)
    assert w["file"] == "1.webm" and 3.5 < w["duration_s"] < 4.5
    B.delete_take(it["id"], 1)
    t = B.add_take(it["id"], "take.ogg", rec, start_s=1.5)
    assert t["n"] == 2 and t["file"] == "2.ogg" and t["start_s"] == 1.5 and 3.5 < t["duration_s"] < 4.5
    assert B.add_take(it["id"], "again.ogg", rec)["n"] == 3 and [x["n"] for x in B.takes(d)] == [2, 3]
    calls = []

    def fake_pitch(src, out):
        calls.append(Path(src).name)
        n = 300 if Path(src).name == "removed.mp3" else 200            # sung with pauses (a flat level = noise)
        tr = {"hop_s": 0.02, "f0": [440.0 if i % 50 < 40 else 0.0 for i in range(n)],
              "rms": [0.2 if i % 50 < 40 else 0.0005 for i in range(n)]}
        out.write_text(json.dumps(tr))
        return tr
    monkeypatch.setattr(B, "run_pitch", fake_pitch)
    s = B.score_take(it["id"], 2)
    assert 0 <= s["score"]["total"] <= 100 and s["scored_at"] and (d / "takes" / "2.mix.mp3").is_file()
    assert B.set_pitch_scored(it["id"], False)["karaoke"] == {"pitch": False}
    s2 = B.score_take(it["id"], 3)
    assert calls.count("removed.mp3") == 1                             # the original voice is measured once
    assert s["score"]["pitched"] and not s2["score"]["pitched"] and s2["score"]["pitch"] is None   # rap setting
    schemas.validate("karaoke_take", {k: v for k, v in B.takes(d)[0].items() if k != "has_mix"})
    assert B.item(d)["takes"] == 2 and B.item(d)["best_score"] == s["score"]["total"]
    moved = B.delete_take(it["id"], 2)
    assert moved.startswith("_trash/beat-") and [x["n"] for x in B.takes(d)] == [3]
    assert B.add_take(it["id"], "t.ogg", rec)["n"] == 4                 # numbers are not reused
    with pytest.raises(B.BeatError, match="Không thấy lần hát"):
        B.score_take(it["id"], 9)


def test_score_and_video_tasks(data):
    from services.orchestrator import tasks as T
    it = B.add_file("song.wav", tone(data / "s.wav").read_bytes())
    yt = B.add_link(VID)
    v = T.KINDS["beat_fetch"].build({"id": yt["id"], "video": "1", "split": "1"})
    assert v.argv == ["./scripts/beat.sh", "fetch", yt["id"], "--video", "--split"] and v.gpu
    with pytest.raises(T.TaskError, match="lần hát"):
        T.KINDS["beat_score"].build({"id": it["id"], "take": "1"})
    d = B.folder(it["id"])
    tone(d / "removed.mp3")
    B.add_take(it["id"], "t.ogg", tone(data / "r.ogg").read_bytes())
    s = T.KINDS["beat_score"].build({"id": it["id"], "take": "1"})
    assert s.argv == ["./scripts/beat.sh", "score", it["id"], "1"] and not s.gpu and s.key() == f"beat:{it['id']}#take1"
    for bad in ("x", "1; rm -rf /", "-1"):
        with pytest.raises(T.TaskError):
            T.KINDS["beat_score"].build({"id": it["id"], "take": bad})


def test_lyrics_from_youtube_pasted_text_lrc_offset(data, monkeypatch):
    import sys as _s
    _s.path.insert(0, str(Path(__file__).parent))
    from test_lyrics import AUTO, MANUAL
    from services.beat import beat_fetch
    subs = {"manual": MANUAL, "auto": AUTO}
    monkeypatch.setattr(beat_fetch, "fetch_subs", lambda vid, out: dict(subs))
    yt = B.add_link(VID)
    ly = B.make_lyrics(yt["id"])
    assert ly["source"] == "youtube" and ly["lines"][0]["text"] == "Mưa lại rơi" and "người đăng" in ly["note"]
    assert B.item(B.folder(yt["id"]))["has_lyrics"]
    # your pasted lyrics win, matched on the automatic captions
    B.save_lyrics(yt["id"], text="Mưa lại rơi\nRơi vào nơi niềm tin giá băng")
    ly = B.make_lyrics(yt["id"])
    assert ly["source"] == "youtube_align" and [ln["text"] for ln in ly["lines"]] == ["Mưa lại rơi", "Rơi vào nơi niềm tin giá băng"]
    out = B.save_lyrics(yt["id"], offset_s=0.4)
    assert out["lyrics"]["offset_s"] == 0.4 and "Mưa lại rơi" in out["text"]
    assert B.make_lyrics(yt["id"])["offset_s"] == 0                      # rebuilt lyrics: new timing, offset back to 0
    out = B.save_lyrics(yt["id"], lrc="[00:01.00]Một\n[00:03.50]Hai ba")
    assert out["lyrics"]["source"] == "manual" and out["lyrics"]["lines"][1]["start"] == 3.5
    for bad in ({"lrc": "không có giờ"}, {"offset_s": 99}):
        with pytest.raises(B.BeatError):
            B.save_lyrics(yt["id"], **bad)
    subs.update(manual=None, auto=None)
    B.save_lyrics(yt["id"], text="")
    with pytest.raises(B.BeatError, match="không có phụ đề"):
        B.make_lyrics(yt["id"])
    up = B.add_file("song.wav", tone(data / "s.wav").read_bytes())
    with pytest.raises(B.BeatError, match="canh lời bằng tay"):
        B.make_lyrics(up["id"])
    from services.orchestrator import tasks as T
    assert T.KINDS["beat_lyrics"].build({"id": yt["id"]}).argv == ["./scripts/beat.sh", "lyrics", yt["id"]]
    with pytest.raises(T.TaskError):
        T.KINDS["beat_lyrics"].build({"id": up["id"]})


def test_video_fetch_brings_lyrics_too(data, monkeypatch):
    import sys as _s
    _s.path.insert(0, str(Path(__file__).parent))
    from test_lyrics import AUTO
    from services.beat import beat_fetch
    monkeypatch.setattr(beat_fetch, "fetch", lambda vid, out, video=False: (out.mkdir(parents=True, exist_ok=True), clip(out / f"x [{VID}].mp4"))[1])
    monkeypatch.setattr(beat_fetch, "fetch_subs", lambda vid, out: {"manual": None, "auto": AUTO})
    it = B.fetch(B.add_link(VID)["id"], video=True)
    assert it["has_lyrics"] and B.lyrics(B.folder(it["id"]))["source"] == "youtube_auto"
    monkeypatch.setattr(beat_fetch, "fetch_subs", lambda vid, out: (_ for _ in ()).throw(SystemExit("offline")))
    it2 = B.fetch(B.add_link("https://youtu.be/bbbbbbbbbbb")["id"], video=True)
    assert it2["has_video"] and not it2["has_lyrics"]                     # no subtitles: the video still comes


def test_lyrics_from_the_description_and_pasted_wins(data, monkeypatch):
    import sys as _s
    _s.path.insert(0, str(Path(__file__).parent))
    from test_lyrics import AUTO
    from services.beat import beat_fetch
    desc = "Bài hát hay\nLời bài hát:\n[Verse]\nMưa lại rơi\nRơi vào nơi niềm tin giá băng\nMột hai\nBa bốn\n► Follow us"

    def fake_subs(vid, out):
        out.mkdir(parents=True, exist_ok=True)
        (out / "description.txt").write_text(desc, encoding="utf-8")
        return {"manual": None, "auto": AUTO, "description": desc}
    monkeypatch.setattr(beat_fetch, "fetch_subs", fake_subs)
    yt = B.add_link(VID)
    ly = B.make_lyrics(yt["id"])
    assert ly["source"] == "youtube_align" and "mô tả video" in ly["note"]
    assert [ln["text"] for ln in ly["lines"]][:2] == ["Mưa lại rơi", "Rơi vào nơi niềm tin giá băng"]   # right words, not "lai roi"
    d = B.folder(yt["id"])
    assert B.lyrics_text(d) == (["Mưa lại rơi", "Rơi vào nơi niềm tin giá băng", "Một hai", "Ba bốn"], "description")
    B.save_lyrics(yt["id"], text="Mưa lại rơi")
    assert B.lyrics_text(d) == (["Mưa lại rơi"], "pasted") and "bạn dán" in B.make_lyrics(yt["id"])["note"]


def test_singer_names_and_history_with_average_per_singer(data, monkeypatch):
    a = B.add_file("Bài A.wav", tone(data / "a.wav").read_bytes())
    b = B.add_file("Bài B.wav", tone(data / "b.wav").read_bytes())
    for it in (a, b):
        tone(B.folder(it["id"]) / "removed.mp3")
    rec = tone(data / "r.ogg").read_bytes()
    t1 = B.add_take(a["id"], "t.ogg", rec, singer="  Mạnh   Phạm ")
    t2 = B.add_take(a["id"], "t.ogg", rec, singer="")
    t3 = B.add_take(b["id"], "t.ogg", rec, singer="Lan\x00\x07")
    t4 = B.add_take(b["id"], "t.ogg", rec, singer="Mạnh Phạm")
    assert (t1["singer"], t2["singer"], t3["singer"]) == ("Mạnh Phạm", "Khách", "Lan") and len(B.clean_singer("x" * 99)) == 40

    def put_score(it, t, total, day):                                   # pretend: scored, on that day
        d = B.folder(it["id"])
        f = d / "takes" / f"{t['n']}.json"
        j = json.loads(f.read_text())
        j["created_at"] = f"{day}T20:00:00.000"
        if total is not None:
            j["score"] = {"total": total, "pitch": total, "rhythm": total, "completeness": total, "pitched": True, "offset_ms": 0,
                          "from_s": 0, "to_s": 3, "comment": "ok", "worst": [], "chart": {"step_s": 0.1, "from_s": 0, "ref": [], "take": []}}
        schemas.validate("karaoke_take", j)
        f.write_text(json.dumps(j))
    put_score(a, t1, 80, "2026-12-01")
    put_score(a, t2, None, "2026-12-01")
    put_score(b, t3, 70, "2026-11-30")
    put_score(b, t4, 90, "2026-11-29")
    h = B.history()
    assert [r["created_at"][:10] for r in h["rows"]] == ["2026-12-01", "2026-12-01", "2026-11-30", "2026-11-29"]
    assert h["names"] == ["Khách", "Lan", "Mạnh Phạm"]
    st = {s["singer"]: s for s in h["singers"]}
    assert st["Mạnh Phạm"] == {"singer": "Mạnh Phạm", "takes": 2, "scored": 2, "best": 90, "last_at": "2026-12-01T20:00:00.000", "avg": 85.0}
    assert st["Khách"]["avg"] is None and h["singers"][0]["singer"] == "Mạnh Phạm"        # best average first, unscored last
    day = B.history("2026-11-30", "2026-11-30")
    assert [r["singer"] for r in day["rows"]] == ["Lan"] and day["singers"][0]["avg"] == 70.0
    assert [r["title"] for r in B.history(singer="Mạnh Phạm")["rows"]] == ["Bài A", "Bài B"]
    assert B.set_singer(a["id"], t2["n"], "Hoa")["singer"] == "Hoa" and "Hoa" in B.history()["names"]
    with pytest.raises(B.BeatError, match="YYYY-MM-DD"):
        B.history("01/12/2026")


def test_versions_per_model_choose_and_keep_an_old_separation(data, monkeypatch):
    """Each model separated with is kept (versions/<key>/), the one in use is beat.*; an old separation made before
    versions existed is kept as its model's version when a new model runs."""
    it = B.add_file("song.wav", tone(data / "s.wav").read_bytes())
    d = B.folder(it["id"])
    used = []
    freq = {"htdemucs.yaml": 220, "model_bs_roformer_ep_317_sdr_12.9755.ckpt": 330, "UVR-MDX-NET-Inst_HQ_3.onnx": 440}

    def fake_worker(wav, out, crowd, denoise, model="htdemucs.yaml"):
        used.append(model)
        tone(out / "beat.wav", 3, freq[model])
        tone(out / "removed.wav", 3, 880)
        return {"ok": True, "model": model, "seconds": 2}
    monkeypatch.setattr(B, "installed", lambda: True)
    monkeypatch.setattr(B, "run_worker", fake_worker)
    # an old separation: beat.* + result, no versions
    tone(d / "beat.wav", 3, 220)
    tone(d / "beat.mp3", 3, 220)
    tone(d / "removed.mp3", 3, 880)
    data_ = B.read(it["id"])
    data_["result"] = {"model": "htdemucs.yaml", "at": "2026-11-30T10:00:00", "seconds": 14, "crowd": False, "denoise": False}
    B._write(d, data_)
    (d / B.REF_PITCH).write_text("{}")
    got = B.split(it["id"], sep="roformer")
    assert used == ["model_bs_roformer_ep_317_sdr_12.9755.ckpt"] and got["active_version"] == "roformer"
    assert set(B.read(it["id"])["versions"]) == {"demucs", "roformer"} and (d / "versions" / "demucs" / "beat.flac").is_file()
    assert B.read(it["id"])["versions"]["demucs"]["at"] == "2026-11-30T10:00:00"                 # the old one, kept as is
    assert not (d / B.REF_PITCH).exists()                                                     # new original voice: measured again

    def dominant(f):                                                   # which tone the beat in use is
        out = subprocess.run(["ffmpeg", "-nostats", "-i", str(f), "-af", "bandpass=f=330:width_type=h:w=30,volumedetect",
                              "-f", "null", "-"], capture_output=True, text=True).stderr
        return float([ln for ln in out.splitlines() if "mean_volume" in ln][-1].split()[-2])
    assert dominant(d / "beat.wav") > -30                              # roformer's (330 Hz) is in use
    got = B.choose_version(it["id"], "demucs")
    assert got["active_version"] == "demucs" and dominant(d / "beat.wav") < -40 and len(used) == 1   # no new separation
    assert B.read(it["id"])["result"]["key"] == "demucs" and B.read(it["id"])["result"]["label"] == "Demucs"
    with pytest.raises(B.BeatError, match="Chưa có bản tách"):
        B.choose_version(it["id"], "mdx")
    with pytest.raises(B.BeatError, match="không có"):
        B.split(it["id"], sep="spleeter")
    schemas.validate("beat", B.read(it["id"]))
    assert [s["key"] for s in B.separators()] == ["demucs", "demucs_ft", "mdx", "roformer"] and B.sep_key(None) == "demucs"
    from services.orchestrator import tasks as T
    s = T.KINDS["beat_split"].build({"id": it["id"], "model": "mdx", "crowd": "1"})
    assert s.argv == ["./scripts/beat.sh", "split", it["id"], "--model", "mdx", "--crowd"] and "MDX-Net" in s.title
    assert T.KINDS["beat_split"].build({"id": it["id"]}).argv == ["./scripts/beat.sh", "split", it["id"]]
    with pytest.raises(T.TaskError, match="Model tách"):
        T.KINDS["beat_split"].build({"id": it["id"], "model": "x; rm -rf /"})


def test_karaoke_is_as_loud_as_the_original(data):
    """The beat is ~2.5 dB quieter than the song (no voice) and the karaoke played quiet: it is lifted to −12 LUFS."""
    it = B.add_file("song.wav", tone(data / "s.wav").read_bytes())
    d = B.folder(it["id"])
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=220:d=6", "-af", "volume=-20dB", "-ac", "2",
                    "-c:a", "pcm_s24le", str(d / "beat.wav")], check=True)
    before = B.loudness(d / "beat.wav")
    assert before < -20 and B.karaoke_lift(d / "beat.wav") == B.MAX_LIFT_DB                  # very quiet: +6 dB at most
    out = B.make_karaoke(d)
    assert out.name == "karaoke.m4a" and abs(B.loudness(out) - (before + B.MAX_LIFT_DB)) < 1.0
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=220:d=6", "-af", "volume=15dB", "-ac", "2",
                    "-c:a", "pcm_s24le", str(d / "beat.wav")], check=True)
    assert B.karaoke_lift(d / "beat.wav") == 0.0                                              # already loud: never quieter
