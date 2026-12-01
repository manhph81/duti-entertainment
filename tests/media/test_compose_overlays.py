"""compose.final_pass draws subtitles / headlines through a few overlay layers, not one ffmpeg input per line
(job 0054, 2026-12-08: 702 subtitles + 26 headlines = 728 full-frame PNG inputs → > 11 GB of RAM, WSL froze)."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from services.media import compose, overlays

needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
P = Path


def test_overlay_layers_keep_the_stacking_and_never_show_two_items_of_a_layer_at_once():
    items = [(P("h0"), 0.0, 3.0), (P("h1"), 5.0, 8.0),                         # headlines first (below)
             (P("s0"), 0.5, 1.5), (P("s1"), 1.5, 2.5), (P("s2"), 2.8, 4.0), (P("s3"), 4.0, 6.0),
             (P("s4"), 9.0, 9.0)]                                               # empty → dropped
    layers = compose.overlay_layers(items)
    where = {png.name: n for n, layer in enumerate(layers) for png, _, _ in layer}
    assert where == {"h0": 0, "h1": 0, "s0": 1, "s1": 1, "s2": 1, "s3": 1}
    for layer in layers:
        assert all(b1 <= a2 for (_, _, b1), (_, a2, _) in zip(layer, layer[1:]))
    # an item lands above every earlier one it overlaps, even when that one sits on a higher layer
    deep = compose.overlay_layers([(P("a"), 0, 4), (P("b"), 1, 3), (P("c"), 2, 5)])
    assert [[p.name for p, _, _ in layer] for layer in deep] == [["a"], ["b"], ["c"]]


def test_layer_list_fills_gaps_with_a_transparent_frame_and_holds_the_last(tmp_path):
    blank, s0, s1 = tmp_path / "blank.png", tmp_path / "s0.png", tmp_path / "s1.png"
    out = compose.layer_list([(s0, 0.5, 1.5), (s1, 1.5, 2.0)], blank, tmp_path / "layer0.ffconcat")
    lines = out.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "ffconcat version 1.0"
    files = [ln.split("'")[1].rsplit("/", 1)[1] for ln in lines if ln.startswith("file ")]
    durations = [float(ln.split()[1]) for ln in lines if ln.startswith("duration ")]
    assert files == ["blank.png", "s0.png", "s1.png", "blank.png"]
    assert durations == pytest.approx([0.5, 1.0, 0.5 + compose.OVERLAY_HOLD_S])     # touching: s1 takes over at 1.5


def _edit(subtitles: int) -> dict:
    return {"fps": 30, "duration_s": subtitles * 1.0, "music": None, "sfx": [], "clips": [],
            "headlines": [{"text": f"H{k}", "start_s": k * 10.0, "end_s": k * 10.0 + 4.0} for k in range(subtitles // 10)],
            "subtitles": [{"text": f"S{k}", "start_s": k * 1.0, "end_s": k * 1.0 + 0.9, "highlight": []} for k in range(subtitles)],
            "voice": [{"file": "assets/voice/hook.wav", "start_s": 0.0}]}


def test_final_pass_inputs_do_not_grow_with_the_number_of_subtitles(tmp_path, monkeypatch):
    seen: list[list[str]] = []
    monkeypatch.setattr(compose, "ff", lambda: "ffmpeg")
    monkeypatch.setattr(compose, "ffmpeg_major", lambda: 7)
    monkeypatch.setattr(compose, "run", seen.append)
    touch = lambda out: (out.write_bytes(b""), out)[1]                      # noqa: E731 — no Pillow work: only the argv
    monkeypatch.setattr(overlays, "subtitle_png", lambda text, hl, out, size=68: touch(out))
    monkeypatch.setattr(overlays, "headline_png", lambda text, out, size=58: touch(out))
    monkeypatch.setattr(overlays, "blank_png", touch)
    counts = []
    for n in (10, 700):
        build = tmp_path / f"b{n}"
        build.mkdir()
        compose.final_pass(tmp_path, _edit(n), build / "base.mp4", build, float(n), build / "final.mp4")
        cmd = seen[-1]
        counts.append(cmd.count("-i"))
        assert not any(a.endswith(".png") for a in cmd)                        # pictures only via the layer lists
    assert counts == [1 + 2 + 1, 1 + 2 + 1]                                    # base + 2 layers + 1 voice, whatever the length


def _reference(base: Path, items: list[tuple[Path, float, float]], limit: float, out: Path) -> None:
    """The graph before 2026-12-08: one input + overlay=…:enable='between(t,a,b)' per picture."""
    inputs, graph, last = ["-i", str(base)], [], "[0:v]"
    for n, (png, a, b) in enumerate(items):
        inputs += ["-i", str(png)]
        graph.append(f"{last}[{n + 1}:v]overlay=0:0:enable='between(t,{a:.3f},{b:.3f})'[v{n}]")
        last = f"[v{n}]"
    graph.append(f"{last}format=yuv420p[vout]")
    subprocess.run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(graph), "-map", "[vout]",
                    "-t", f"{limit:.3f}", *compose.X264, "-crf", "20", "-r", "30", str(out)], check=True)


def _gray(video: Path, t: float) -> bytes:
    return subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1",
                           "-vf", "scale=270:480", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                          capture_output=True, check=True).stdout


@needs_ffmpeg
def test_layers_draw_the_same_picture_as_one_overlay_per_item(tmp_path):
    """Real ffmpeg: a headline over two subtitles (one touching the next) — the frames match the old graph."""
    job = tmp_path / "0010"
    (job / "assets" / "voice").mkdir(parents=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=330:d=2:r=24000",
                    str(job / "assets/voice/hook.wav")], check=True)
    build = job / "build"
    build.mkdir()
    base = build / "base.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x224466:s=1080x1920:d=2:r=30",
                    *compose.X264, "-crf", "18", str(base)], check=True)
    edit = {"fps": 30, "duration_s": 2.0, "music": None, "sfx": [], "clips": [],
            "headlines": [{"text": "Tiêu đề", "start_s": 0.5, "end_s": 1.5}],
            "subtitles": [{"text": "Xin chào", "start_s": 0.1, "end_s": 1.0, "highlight": ["chào"]},
                          {"text": "Tạm biệt", "start_s": 1.0, "end_s": 1.8, "highlight": []}],
            "voice": [{"file": "assets/voice/hook.wav", "start_s": 0.0}]}
    out = job / "final.mp4"
    compose.final_pass(job, edit, base, build, 2.0, out)
    ov = build / "overlays"
    ref = build / "ref.mp4"
    _reference(base, [(ov / "h00.png", 0.5, 1.5), (ov / "s000.png", 0.1, 1.0), (ov / "s001.png", 1.0, 1.8)], 2.0, ref)
    for t in (0.05, 0.3, 0.7, 1.2, 1.6, 1.9):
        new, old = _gray(out, t), _gray(ref, t)
        assert len(new) == len(old) == 270 * 480
        diff = sum(abs(x - y) for x, y in zip(new, old)) / len(new)
        assert diff < 1.0, (t, diff)                                             # x264 noise only
    assert _gray(out, 0.05) != _gray(out, 0.7) != _gray(out, 1.2)               # the overlays really show
