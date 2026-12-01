"""Beat as its own process (ADR-0024 §7, PLAN G5.6): what the sing page / Tách beat tab ask goes over RPC with the same
answers — an upload (bytes in), the song's folder (a Path in), its takes and lyrics, the errors the bff turns into
4xx (BeatError, from libs) — and what the service writes is what this process reads."""
from __future__ import annotations

import io
import math
import shutil
import struct
import sys
import wave
from pathlib import Path

import pytest

from libs.common import rpc
from libs.contracts import beats
from libs.contracts.ports.beat import BeatPort
from services.beat.port import BeatAdapter
from services.edge.supervisor import Supervisor

pytestmark = [pytest.mark.skipif(sys.platform == "win32", reason="POSIX processes (macOS / WSL2)"),
              pytest.mark.skipif(not shutil.which("ffprobe"), reason="needs ffprobe")]


def _wav(seconds: float = 2.0, rate: int = 8000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * i / rate)))
                               for i in range(int(seconds * rate))))
    return buf.getvalue()


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("STUDIO_MUSIC_DIR", str(tmp_path / "music"))
    (tmp_path / "data").mkdir()
    monkeypatch.setattr("libs.platform.env.read_dotenv", lambda *a, **k: {})
    sup = Supervisor(["beat"], log=lambda job, msg: None)              # the real `python -m services.beat.serve`
    assert sup.start() == []
    yield rpc.remote_adapter("beat", BeatPort)
    sup.stop()


def _outcome(fn, *a, **kw):
    try:
        return "ok", fn(*a, **kw)
    except Exception as exc:
        return type(exc).__name__, str(exc)


def test_beat_contract_in_process_and_over_rpc_are_the_same(world):
    remote, local = world, BeatAdapter()
    for name, a in [("beat_status", ()), ("beat_items", ()), ("beat_history", ()),
                    ("beat_add_file", ("x.txt", b"not audio")), ("beat_add_file", ("x.mp3", b"ID3 but no audio")),
                    ("beat_set_singer", ("nope", 1, "An")), ("beat_delete", ("nope",)),
                    ("lyrics_to_lrc", ([{"t": 1.5, "text": "la la"}, {"t": 3.0, "text": "lá"}], "Bài"))]:
        assert _outcome(getattr(remote, name), *a) == _outcome(getattr(local, name), *a), name

    it = remote.beat_add_file("hát thử.wav", _wav())                   # bytes in, the service writes the folder
    d = beats.folder(it["id"])
    assert d.is_dir()
    for name, a in [("beat_item", (d,)), ("beat_takes", (d,)), ("beat_lyrics", (d,)), ("beat_lyrics_text", (d,)),
                    ("beat_items", ()), ("beat_status", ())]:
        assert _outcome(getattr(remote, name), *a) == _outcome(getattr(local, name), *a), name
    assert isinstance(remote.beat_lyrics_text(d), tuple)                 # (lines, from) comes back a tuple

    remote.beat_save_lyrics(it["id"], text="dòng một\ndòng hai")
    assert local.beat_lyrics_text(d) == remote.beat_lyrics_text(d)
    with pytest.raises(beats.BeatError):                                 # the bff's except still catches it
        remote.beat_add_take(it["id"], "take.txt", b"x")
    assert _outcome(remote.beat_to_library, it["id"], "thử") == _outcome(local.beat_to_library, it["id"], "thử") \
        == ("BeatError", "Chưa có beat — bấm Tách beat trước")             # not separated yet: the same refusal
    trashed = remote.beat_delete(it["id"])
    assert not d.exists() and local.beat_items() == [] and trashed.startswith("_trash/")
