"""ADR-0053 K2b (2026-12-09): a short clip on a card instead of a picture when the motion is the point — a free Wikimedia
Commons film cut to ≤ 6 s, muted (services/media/commons.py), copied onto its card (QA), played in the card frame as a grid
of its frames stepped by the GSAP timeline (services/media/puppet.py)."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from libs.contracts import schemas
from services.media import commons as C
from tests.media.test_anim_cards import cartoon  # noqa: F401  (fixture)
from tests.media.test_commons import JPEG, page

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg")


def film(i, title, *, secs=9.0, lic="cc-by-sa-4.0", name="CC BY-SA 4.0", artist="Jane Doe", ders=True, mime="video/webm"):
    meta = {"License": {"value": lic}, "LicenseShortName": {"value": name}, "Artist": {"value": artist},
            "LicenseUrl": {"value": "https://creativecommons.org/licenses/by-sa/4.0"}}
    d = [{"src": f"https://upload.wikimedia.org/transcoded/{i}/{title}.{h}p.mp4", "type": "video/mp4", "width": h * 4 // 3, "height": h}
         for h in (240, 480, 1080)] if ders else []
    return {"index": i, "title": f"File:{title}", "videoinfo": [{
        "mime": mime, "duration": secs, "url": f"https://upload.wikimedia.org/{i}/{title}", "size": 90_000_000, "width": 1920,
        "height": 1080, "descriptionurl": f"https://commons.wikimedia.org/wiki/File:{title}", "extmetadata": meta, "derivatives": d}]}


@pytest.fixture(scope="module")
def mp4_bytes(tmp_path_factory) -> bytes:
    """9 s of test picture with a tone (the clip must drop the sound)."""
    f = tmp_path_factory.mktemp("src") / "src.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=duration=9:size=640x480:rate=30", "-f", "lavfi",
                    "-i", "sine=f=440:d=9", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(f)], check=True)
    return f.read_bytes()


@pytest.fixture
def job(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    d = tmp_path / "0049"
    d.mkdir()
    secs = [{"id": "l01", "kind": "hook", "start_s": 0, "end_s": 2, "narration": "Chim trĩ cất cánh nhanh lắm.", "who": "niblet",
             "show": {"subject": "Chim trĩ", "query": "pheasant flying", "video": True}},
            {"id": "l02", "kind": "value", "start_s": 2, "end_s": 4, "narration": "Hang Sơn Đoòng to cỡ nào?", "who": "frost",
             "show": {"subject": "Hang Sơn Đoòng", "query": "Son Doong cave"}}]
    (d / "script.json").write_text(json.dumps({"title": "t", "duration_s": 4, "sections": secs}, ensure_ascii=False), encoding="utf-8")
    return d


def _probe(f: Path, what: str) -> str:
    return subprocess.run(["ffprobe", "-v", "error", "-show_entries", what, "-of", "default=nw=1:nk=1", str(f)],
                          capture_output=True, text=True, check=True).stdout.strip()


def test_the_chosen_film_is_free_long_enough_and_a_small_copy():
    pick = C.choose_video([film(1, "Nc.webm", lic="cc-by-nc-sa-2.0", name="CC BY-NC-SA 2.0"), film(2, "Short.webm", secs=1.2),
                           film(3, "Big.webm", ders=False), film(4, "Good.webm")])
    assert pick["title"] == "File:Good.webm" and pick["src"].endswith("Good.webm.480p.mp4") and pick["duration"] == 9.0
    assert C.choose_video([film(4, "Good.webm")], skip={"File:Good.webm"}) is None
    assert C.choose_video([film(5, "Anon.webm", artist="")]) is None                    # CC BY needs someone to name


def test_a_clip_wanted_is_cut_to_six_seconds_without_sound(job, monkeypatch, mp4_bytes):
    calls = []

    def get_json(params):
        calls.append(params["gsrsearch"])
        if params["gsrsearch"].endswith("filetype:video"):
            return {"query": {"pages": [film(1, "Pheasant.webm")]}}
        return {"query": {"pages": [page(1, "Cave.jpg")]}}
    monkeypatch.setattr(C, "_get_json", get_json)
    monkeypatch.setattr(C, "_get_bytes", lambda url, limit=C.MAX_BYTES: mp4_bytes if ".mp4" in url else JPEG)
    r = C.fetch("0049")
    assert r["found"] == 2 and calls == ["pheasant flying filetype:video", "Son Doong cave filetype:bitmap"]
    data = json.loads((job / "illustrations.json").read_text(encoding="utf-8"))
    schemas.validate("illustrations", data)
    clip, pic = data["items"]
    assert (clip["video"], clip["file"], clip["video_s"]) == ("media/illustrations/l01.mp4", "media/illustrations/l01.jpg", 6.0)
    assert "video" not in pic and pic["file"] == "media/illustrations/l02.jpg"
    assert clip["credit"] == "Ảnh: Jane Doe · CC BY-SA 4.0 · Wikimedia Commons"
    mp4 = job / clip["video"]
    assert _probe(mp4, "stream=codec_type") == "video"                                 # no sound
    assert float(_probe(mp4, "format=duration")) <= 6.05 and int(_probe(mp4, "stream=width")) <= 960
    assert (job / clip["file"]).read_bytes()[:3] == b"\xff\xd8\xff"                     # its last frame
    assert not list((job / "media" / "illustrations").glob("*.source"))                # the download is gone
    calls.clear()
    assert C.fetch("0049")["kept"] == 2 and calls == []                                # a redo keeps both


def test_no_free_clip_shows_a_picture(job, monkeypatch):
    monkeypatch.setattr(C, "_get_json", lambda p: {"query": {"pages": [page(1, "P.jpg")]}} if "bitmap" in p["gsrsearch"] else {})
    monkeypatch.setattr(C, "_get_bytes", lambda url, limit=C.MAX_BYTES: JPEG)
    C.fetch("0049")
    it = json.loads((job / "illustrations.json").read_text(encoding="utf-8"))["items"][0]
    assert it["file"] == "media/illustrations/l01.jpg" and "video" not in it


def test_the_scene_plan_carries_the_clip(job, monkeypatch, puppet_lib):
    from services.qa import qa_animation as QA
    from tests.qa.test_qa_animation import SCRIPT, plan
    script = json.loads(json.dumps(SCRIPT))
    script["sections"][1]["show"] = {"subject": "câu", "query": "sentence", "video": True}
    item = {"section": "l02", "subject": "câu", "query": "sentence", "file": "media/illustrations/l02.jpg", "caption": "Câu",
            "video": "media/illustrations/l02.mp4", "video_s": 5.0, "credit": "Ảnh: A · CC0 · Wikimedia Commons", "license": "CC0",
            "source_url": "https://commons.wikimedia.org/wiki/File:A.webm"}
    (job / "illustrations.json").write_text(json.dumps({"items": [item], "missing": []}, ensure_ascii=False), encoding="utf-8")
    (job / "media" / "illustrations").mkdir(parents=True)
    (job / item["file"]).write_bytes(JPEG)
    anim = plan(script)
    card = {"image": item["file"], "caption": "Câu", "credit": item["credit"], "source_url": item["source_url"]}
    anim["scenes"][0]["cards"] = [card]
    brief = {"cast": ["niblet", "biscuit"]}
    msgs = [i["message"] for i in QA.plan_review(anim, script, brief, job)["issues"] if i["level"] == "BLOCK"]
    assert any("là đoạn phim" in m for m in msgs)                                      # only its last frame
    card["video"] = item["video"]
    msgs = [i["message"] for i in QA.plan_review(anim, script, brief, job)["issues"] if i["level"] == "BLOCK"]
    assert any("chưa có file phim" in m for m in msgs)
    (job / item["video"]).write_bytes(b"mp4")
    assert not [i for i in QA.plan_review(anim, script, brief, job)["issues"] if i["rule"] in ("cards", "illustrations")]
    anim["scenes"][1]["cards"] = [dict(card), dict(card)]
    warn = [i for i in QA.plan_review(anim, script, brief, job)["issues"] if i["rule"] == "cards" and i["level"] == "WARN"]
    assert any("3 thẻ phim" in i["message"] for i in warn)
    schemas.validate("animation", anim)
    with pytest.raises(schemas.ArtifactInvalid):
        schemas.validate("animation", {**anim, "scenes": [{**anim["scenes"][0], "cards": [{**card, "video": "x.webm"}]}]})


def test_a_clip_plays_in_the_card_frame_by_frame(tmp_path, mp4_bytes):
    from services.media import puppet as P
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=220:d=0.6", "-ac", "1", str(tmp_path / "a.wav")], check=True)
    src = tmp_path / "src.mp4"
    src.write_bytes(mp4_bytes)
    C.clip(src, tmp_path / "c.mp4", tmp_path / "c.jpg", 9.0)
    anim = {"width": 1080, "height": 1920, "scenes": [{
        "background": "park", "characters": [{"puppet": "niblet", "x": 0.3}],
        "lines": [{"who": 0, "audio": "a.wav", "text": "Chim trĩ cất cánh"}],
        "cards": [{"image": "c.jpg", "video": "c.mp4", "caption": "Chim trĩ", "credit": "Ảnh: A", "source_url": "https://x", "at": 0.5}]}]}
    P.build(anim, tmp_path / "out", base=tmp_path)
    page_ = (tmp_path / "out" / "index.html").read_text(encoding="utf-8")
    sprite = tmp_path / "out" / "media" / "s0-card0-clip.jpg"
    assert sprite.is_file() and _probe(sprite, "stream=width") == "6400" and _probe(sprite, "stream=height") == "4320"   # 90 frames
    assert 'class="clipf"' in page_ and "background-size:1000% 900%" in page_ and "PHIM THẬT" in page_
    steps = [x for x in page_.splitlines() if x.startswith("tl.set('#s0card0c'")]
    assert len(steps) == 90 and "'0% 0%'}, 0.500)" in steps[0] and "'100% 100%'}, 6.433)" in steps[-1]
    assert "<video" not in page_                                                       # nothing for HyperFrames to keep in time
    with pytest.raises(P.AnimError, match="Không thấy đoạn phim"):
        P.build({**anim, "scenes": [{**anim["scenes"][0], "cards": [{**anim["scenes"][0]["cards"][0], "video": "gone.mp4"}]}]},
                tmp_path / "out2", base=tmp_path)


def test_another_clip_replaces_the_clip_on_the_card(cartoon):
    from services.media import anim_edit as E
    from tests.media.test_anim_cards import ITEM
    ill = json.loads((cartoon / "illustrations.json").read_text(encoding="utf-8"))
    ill["items"][0].update(video="media/illustrations/l02.mp4", video_s=5.0)
    (cartoon / "illustrations.json").write_text(json.dumps(ill, ensure_ascii=False), encoding="utf-8")
    anim = json.loads((cartoon / "animation.json").read_text(encoding="utf-8"))
    anim["scenes"][0]["cards"][0]["video"] = "media/illustrations/l02.mp4"
    (cartoon / "animation.json").write_text(json.dumps(anim, ensure_ascii=False), encoding="utf-8")
    (cartoon / "media" / "illustrations" / "l02.mp4").write_bytes(b"mp4")
    assert E.episode("0049")["cards"][0]["video_s"] == 5.0

    def find(job, item, query, by):
        assert item["video"] == "media/illustrations/l02.mp4"
        for f in ("l02-2.jpg", "l02-2.mp4"):
            (cartoon / "media" / "illustrations" / f).write_bytes(b"x")
        return {**ITEM, "file": "media/illustrations/l02-2.jpg", "video": "media/illustrations/l02-2.mp4", "video_s": 4.0,
                "title": "File:B.webm", "skipped": ["File:A.jpg"], "by": by}
    E.edit_card("0049", {"scene": 0, "index": 0, "action": "other"}, find=find)
    card = json.loads((cartoon / "animation.json").read_text(encoding="utf-8"))["scenes"][0]["cards"][0]
    assert (card["image"], card["video"]) == ("media/illustrations/l02-2.jpg", "media/illustrations/l02-2.mp4")
    E.edit_card("0049", {"scene": 0, "index": 0, "action": "note"})
    assert "video" not in json.loads((cartoon / "animation.json").read_text(encoding="utf-8"))["scenes"][0]["cards"][0]
