"""Hoạt hình rối 2D (services/media/puppet.py): puppets, mouth from the voice, subtitles, the HyperFrames page."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from libs.platform.platform import local_path
from services.media import puppet as P


def tone(path: Path, seconds: float = 1.5, volume: str = "1") -> Path:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=f=220:d={seconds}", "-af", f"volume={volume}",
                    "-ac", "1", str(path)], check=True)
    return path


def test_niblet_puppet_has_every_layer():
    meta, svg = P.load_puppet("niblet")
    assert meta["defaults"] == {"eyes": "open", "mouth": "closed", "arms": "down"}
    for part, names in meta["layers"].items():
        for n in names:
            assert f'class="{part} {part}-{n}"' in svg
    assert svg.index('class="eyes eyes-wide"') < svg.index('class="eyes eyes-blink"')    # eyelids drawn over the eyes
    with pytest.raises(P.AnimError, match="Không thấy"):
        P.load_puppet("../x")


def test_missing_layer_is_reported(tmp_path, monkeypatch):
    meta, svg = P.load_puppet("niblet")                 # a hand-made puppet (no rig) with one layer gone
    d = tmp_path / "puppets" / "bad"
    d.mkdir(parents=True)
    (d / "puppet.svg").write_text(svg.replace('class="mouth mouth-open"', 'class="mouth"'))
    hand = {k: meta[k] for k in ("name", "view_box", "layers", "defaults", "expressions", "poses")}
    (d / "puppet.json").write_text(json.dumps({**hand, "id": "bad", "svg": "puppet.svg"}))
    monkeypatch.setattr(P, "PUPPETS", tmp_path / "puppets")
    with pytest.raises(P.AnimError, match="mouth-open"):
        P.load_puppet("bad")


def test_every_puppet_is_built_from_the_kit_with_all_layers():
    from services.media import puppet_kit as K
    assert {"niblet", "clop", "noodle", "summit", "biscuit"} <= set(P.puppets())
    for pid in P.puppets():
        meta, svg = P.load_puppet(pid)
        assert meta.get("rig") and (P.PUPPETS / pid / "preview.png").is_file(), pid
        assert set(meta["poses"]) >= set(K.POSES) and set(meta["expressions"]) >= set(K.EXPRESSIONS)
        for ex in meta["expressions"].values():          # every expression points at layers that exist
            for part, name in ex.items():
                assert f'class="{part} {part}-{name}"' in svg, (pid, part, name)
        assert svg.index('class="eyes eyes-open"') < svg.index('class="eyes eyes-blink"')


def test_unsafe_art_is_refused(tmp_path, monkeypatch):
    d = tmp_path / "puppets" / "evil"
    shutil.copytree(P.PUPPETS / "biscuit", d)
    art = (d / "art.svg").read_text().replace('<g id="body">', '<g id="body"><circle r="9" onclick="alert(1)"/>')
    (d / "art.svg").write_text(art)
    meta = json.loads((d / "puppet.json").read_text())
    (d / "puppet.json").write_text(json.dumps({**meta, "id": "evil"}))
    monkeypatch.setattr(P, "PUPPETS", tmp_path / "puppets")
    with pytest.raises(P.AnimError, match="không cho phép"):
        P.load_puppet("evil")


def test_mouth_follows_loudness_without_flicker():
    rms = [0.0] * 5 + [0.5] * 10 + [0.1] * 6 + [0.0] * 3 + [0.5, 0.0, 0.5, 0.0]
    track = P.mouth_track(rms, fps=30)
    shapes = [s for _, s in track]
    assert shapes[0] == "closed" and "open" in shapes and "mid" in shapes and shapes[-1] == "closed"
    frames = [round(t * 30) for t, _ in track]
    assert all(b - a >= 2 for a, b in zip(frames, frames[1:-1]))                  # every shape held ≥ 2 frames
    assert P.mouth_track([]) == [(0.0, "closed")]


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg")
def test_loudness_per_frame(tmp_path):
    r = P.loudness_per_frame(tone(tmp_path / "a.wav", 1.0), fps=30)
    assert 29 <= len(r) <= 31 and min(r[2:-2]) > 0.05


def test_subtitles_cut_at_clauses_never_one_word_alone():
    assert P.chunks("Chào cả nhà! Mình là Niblet, chú hamster mê ăn vặt nhất khu vườn.") == [
        "Chào cả nhà! Mình là Niblet,", "chú hamster mê ăn vặt nhất khu vườn."]
    long = P.chunks(" ".join(f"w{i}" for i in range(16)))
    assert len(long) == 3 and all(4 <= len(c.split()) <= 7 for c in long)


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg")
def test_page_for_hyperframes(tmp_path):
    tone(tmp_path / "l0.wav", 1.2)
    tone(tmp_path / "l1.wav", 0.8)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=orange:s=64x48", "-frames:v", "1",
                    str(tmp_path / "img.png")], check=True)
    anim = {"title": "Thử <b>", "width": 1080, "height": 1920, "scenes": [{
        "background": "room", "label": "Sussex, nước Anh",
        "characters": [{"puppet": "niblet", "x": 0.4}, {"puppet": "niblet", "x": 0.75, "facing": "left", "scale": 0.8}],
        "lines": [{"who": 0, "audio": "l0.wav", "text": "Xin chào <script>alert(1)</script>", "pose": "wave", "expression": "happy"},
                  {"who": 1, "audio": "l1.wav", "text": "Chào bạn!", "pose": "point", "expression": "sad"}],
        "cards": [{"image": "img.png", "caption": "Ảnh & nguồn", "credit": "Wikimedia", "at": 0.5, "until": 2}]}]}
    out = tmp_path / "out"
    s = P.build(anim, out, base=tmp_path)
    page = (out / "index.html").read_text(encoding="utf-8")
    assert s["lines"] == 2 and 2.5 < s["duration_s"] < 4.5 and (out / "media" / P.GSAP.name).is_file()
    assert 'data-composition-id="anim"' in page and 'data-width="1080"' in page and 'data-height="1920"' in page
    assert "window.__timelines[\"anim\"] = tl" in page and page.count("<audio ") == 2 and 'data-track-index="1"' in page
    # HyperFrames lint: media needs an id (else silent), clip visibility is the framework's, fonts need @font-face
    assert '<audio id="s0a0"' in page and '<audio id="s0a1"' in page
    assert "tl.set('#s0'" not in page and "visibility: 'visible'" not in page
    assert "@font-face{font-family:'Be Vietnam Pro'" in page and "unicode-range:U+0102-0103" in page
    assert len(list((out / "media" / "fonts").glob("*.woff2"))) == 9
    assert "&lt;script&gt;" in page and "<script>alert" not in page and "Thử &lt;b&gt;" in page    # text escaped
    assert page.count('data-puppet="niblet"') == 2 and 'class="char left"' in page
    assert "#s0c1 .brows-sad" in page and "#s0c0 .eyes-happy" in page and "#s0c0 .arms-wave" in page
    assert re.search(r"#s0c0 \.mouth-(mid|open)", page) and "#s0card0" in page and (out / "media" / "s0-card0.png").is_file()
    for bad, msg in (({**anim, "scenes": [{**anim["scenes"][0], "background": "space"}]}, "phông"),
                     ({**anim, "scenes": [{**anim["scenes"][0], "lines": [{"who": 5, "audio": "l0.wav"}]}]}, "nhân vật số 5"),
                     ({**anim, "scenes": [{**anim["scenes"][0], "lines": [{"audio": "none.wav"}]}]}, "giọng")):
        with pytest.raises(P.AnimError, match=msg):
            P.build(bad, tmp_path / "x", base=tmp_path)
    from libs.contracts import schemas
    with pytest.raises(schemas.ArtifactInvalid):
        P.build({"scenes": []}, tmp_path / "y")


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg")
def test_two_characters_talk_react_enter_and_leave(tmp_path):
    tone(tmp_path / "a.wav", 1.0)
    tone(tmp_path / "b.wav", 0.8)
    anim = {"width": 1920, "height": 1080, "scenes": [{
        "background": "park",
        "characters": [{"puppet": "clop", "x": 0.3, "expression": "sleepy"},
                       {"puppet": "summit", "x": 0.7, "facing": "left", "enter": "right", "enter_at": 0.2, "exit": "left"}],
        "lines": [{"who": 1, "audio": "a.wav", "text": "Dậy đi!", "pose": "cheer", "expression": "happy", "action": "hop",
                   "reactions": [{"who": 0, "expression": "surprised", "action": "shake", "at": 0.4}]},
                  {"who": 0, "audio": "b.wav", "text": "Gì thế?", "pose": "shrug", "expression": "doubt", "action": "nod"}]}]}
    out = tmp_path / "out"
    s = P.build(anim, out, base=tmp_path)
    page = (out / "index.html").read_text(encoding="utf-8")
    assert s["width"] == 1920 and 'data-width="1920"' in page and 'data-height="1080"' in page
    assert "tl.set('#s0c0 .eyes-sleepy'" in page and "tl.fromTo('#s0c0 .fx-zzz'" in page       # starting mood + its effect
    assert "tl.fromTo('#s0c1', {x: " in page and "tl.to('#s0c1', {x: -" in page                 # walks in from the right, out left
    assert "#s0c1 > .act', {y: -" in page and "#s0c0 > .act', {x: " in page and "tl.to('#s0c0 .head', {y: " in page
    assert "#s0c0 .eyes-wide" in page and "#s0c0 .brows-raised" in page                            # the reaction
    # Summit smiles while talking: the "closed" frames of the mouth track show the smile, never the plain closed mouth
    talk = page[page.index("#s0c1 .arms-cheer"):page.index("#s0c0 .arms-shrug")]
    assert "#s0c1 .mouth-smile" in talk and "#s0c1 .mouth-closed" not in talk
    for line, msg in (({"who": 0, "audio": "a.wav", "pose": "dab"}, "tư thế 'dab'"),
                      ({"who": 0, "audio": "a.wav", "expression": "smug"}, "biểu cảm 'smug'"),
                      ({"who": 0, "audio": "a.wav", "reactions": [{"who": 4}]}, "nhân vật số 4")):
        with pytest.raises(P.AnimError, match=msg):
            P.build({**anim, "scenes": [{**anim["scenes"][0], "lines": [line]}]}, tmp_path / "x", base=tmp_path)
    from libs.contracts import schemas
    with pytest.raises(schemas.ArtifactInvalid):
        P.build({**anim, "scenes": [{**anim["scenes"][0], "lines": [{"audio": "a.wav", "action": "moonwalk"}]}]}, tmp_path / "y")


def test_windows_paths_on_wsl():
    assert str(local_path("C:/Users/A/AI/goc.jpg", "wsl")) == "/mnt/c/Users/A/AI/goc.jpg"
    assert str(local_path("D:\\x\\y.png", "wsl")) == "/mnt/d/x/y.png"
    assert str(local_path("C:/x", "macos")) == "C:/x" and str(local_path("/home/x", "wsl")) == "/home/x"


def test_moves_on_one_body_part_wait_for_each_other():
    busy = {}
    first = P._action("#c", "shake", 1.0, 400, busy)
    second = P._action("#c", "hop", 1.2, 400, busy)            # same .act wrapper → starts when the shake ends
    nod = P._action("#c", "nod", 1.2, 400, busy)               # the head is free
    assert first[0].endswith(", 1.000);") and second[0].endswith(", 1.500);") and nod[0].endswith(", 1.200);")
    assert P._action("#c", None, 2.0, 400, busy) == [] and set(P.ACTIONS) == {"bounce", "hop", "shake", "nod", "lean", "tremble"}


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg")
def test_voices_are_levelled_to_the_same_loudness(tmp_path):
    from libs.platform.env import loudness
    def beep(name, vol):                                  # 1 kHz: what loudness meters weigh flat
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=1000:d=2", "-af", f"volume={vol}",
                        "-ac", "1", str(tmp_path / name)], check=True)
        return tmp_path / name
    quiet, loud = beep("q.wav", "1.5"), beep("l.wav", "4")   # ≈ −17.6 and −9 LUFS (lavfi sine is at 1/8)
    assert P.level_voice(quiet, tmp_path / "q2.wav") > 0 > P.level_voice(loud, tmp_path / "l2.wav")
    for f in ("q2.wav", "l2.wav"):
        assert abs(loudness(tmp_path / f) - P.VOICE_LUFS) < 1.5


def test_the_page_has_no_wall_clock_code_the_preview_is_its_own_file(tmp_path):
    """HyperFrames lint (jobs 0056–0059: 2 errors in every render): no performance.now / requestAnimationFrame in the
    page — the studio preview's playback is media/preview.js, which the page adds only with ?preview."""
    tone(tmp_path / "l0.wav", 1.0)
    anim = {"width": 1080, "height": 1920, "scenes": [{"background": "room", "characters": [{"puppet": "niblet", "x": 0.5}],
                                                        "lines": [{"who": 0, "audio": "l0.wav", "text": "Chào!"}]}]}
    out = tmp_path / "out"
    P.build(anim, out, base=tmp_path)
    page = (out / "index.html").read_text(encoding="utf-8")
    for bad in ("performance.now", "requestAnimationFrame", "Date.now", "Math.random", "setInterval", "setTimeout"):
        assert bad not in page, bad
    # named only inside the ?preview branch (HyperFrames lints the scripts a page names in <script src>, too)
    assert f"<script src=\"media/{P.PREVIEW_JS}\"" not in page and f"s.src = 'media/{P.PREVIEW_JS}'" in page
    assert page.index("has('preview')") < page.index(f"s.src = 'media/{P.PREVIEW_JS}'")
    js = (out / "media" / P.PREVIEW_JS).read_text(encoding="utf-8")
    assert "window.__preview" in js and "has('preview')" in js and "dataset.compositionId" in js
    if shutil.which("node"):
        r = subprocess.run(["node", "--check", str(out / "media" / P.PREVIEW_JS)], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
