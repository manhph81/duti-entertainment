"""ADR-0053 K2 (2026-12-09): real pictures for a cartoon's cards — Wikimedia Commons, free licences only
(services/media/commons.py), the cards of the scene plan (services/qa/qa_animation.py), note cards (services/media/puppet.py)."""
import json
import subprocess
from pathlib import Path

import pytest

from libs.contracts import schemas
from services.media import commons as C

JPEG = b"\xff\xd8\xff\xe0" + b"\0" * 64
PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 64


def page(i, title, *, lic="cc-by-sa-4.0", name="CC BY-SA 4.0", artist="<a href='x'>Dave&nbsp;Bunnell</a>", mime="image/jpeg",
         w=1280, h=960, nonfree=None, host="upload.wikimedia.org"):
    meta = {"License": {"value": lic}, "LicenseShortName": {"value": name}, "Artist": {"value": artist},
            "LicenseUrl": {"value": "https://creativecommons.org/licenses/by-sa/4.0"}}
    if nonfree:
        meta["NonFree"] = {"value": nonfree}
    return {"index": i, "title": f"File:{title}", "imageinfo": [{
        "mime": mime, "thumburl": f"https://{host}/thumb/{i}.jpg", "thumbwidth": w, "thumbheight": h,
        "descriptionurl": f"https://commons.wikimedia.org/wiki/File:{title}", "extmetadata": meta}]}


@pytest.mark.parametrize("lic,name,ok", [
    ("cc-by-sa-4.0", "CC BY-SA 4.0", True), ("cc-by-2.0", "CC BY 2.0", True), ("cc0", "CC0", True), ("pd", "Public domain", True),
    ("cc-by-sa-3.0-de", "CC BY-SA 3.0 de", True),
    ("cc-by-nc-sa-2.0", "CC BY-NC-SA 2.0", False), ("cc-by-nd-4.0", "CC BY-ND 4.0", False), ("gfdl", "GFDL", False), ("", "", False)])
def test_only_free_licences(lic, name, ok):
    info = page(1, "x.jpg", lic=lic, name=name)["imageinfo"][0]
    assert (C.licence(info) is not None) is ok
    assert C.licence(page(1, "x.jpg", nonfree="true")["imageinfo"][0]) is None        # Commons says non-free: never


def test_the_first_good_result_in_search_order():
    pages = [page(3, "c.jpg"),
             page(1, "map.svg", mime="image/svg+xml"),                                   # a drawing format the card cannot show
             page(2, "tiny.jpg", w=320, h=240),                                          # blurred on the frame
             page(4, "tall.jpg", w=700, h=1400),                                         # crops badly in a 4:3 card
             page(0, "nc.jpg", lic="cc-by-nc-2.0", name="CC BY-NC 2.0"),
             page(5, "noname.jpg", artist="")]                                           # CC BY with nobody to credit
    pick = C.choose(pages)
    assert pick["title"] == "File:c.jpg" and pick["license"] == "CC BY-SA 4.0" and pick["author"] == "Dave Bunnell"
    assert C.choose([page(1, "pd.jpg", lic="pd", name="Public domain", artist="")])["author"] == "không rõ tác giả"
    assert C.choose(pages[1:]) is None


def test_pictures_come_only_from_wikimedia(job, monkeypatch):
    assert C.check_url("https://upload.wikimedia.org/a.jpg")
    assert C.check_url("https://thumb.wikimedia.org/wikipedia/commons/thumb/8/8c/P.jpg/1280px-P.jpg")   # Commons' thumbnails (2026-12-09)
    assert C._plain("<a>Dave Bunnell</a> , edited by Cart", 60) == "Dave Bunnell, edited by Cart"
    for bad in ("https://evil.example/x.jpg", "http://upload.wikimedia.org/x.jpg", "https://upload.wikimedia.org.evil.io/x.jpg", ""):
        with pytest.raises(C.CommonsError, match="ngoài Wikimedia"):
            C.check_url(bad)
    got: list = []
    monkeypatch.setattr(C, "_get_json", lambda params: {"query": {"pages": [page(1, "x.jpg", host="evil.example")]}})
    monkeypatch.setattr(C, "_get_bytes", lambda url: got.append(url) or JPEG)
    assert C.fetch("0049")["found"] == 0 and got == []                                   # never even asked


@pytest.fixture
def job(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    d = tmp_path / "0049"
    d.mkdir()
    secs = [{"id": "l01", "kind": "hook", "start_s": 0, "end_s": 2, "narration": "Chim trĩ có cái đuôi dài lắm.", "who": "niblet",
             "show": {"subject": "Chim trĩ", "query": "Phasianus colchicus male"}},
            {"id": "l02", "kind": "value", "start_s": 2, "end_s": 4, "narration": "Hang Sơn Đoòng to cỡ nào?", "who": "frost",
             "show": {"subject": "Hang Sơn Đoòng", "query": "Son Doong cave"}},
            {"id": "l03", "kind": "cta", "start_s": 4, "end_s": 6, "narration": "Chim trĩ bay giỏi không?", "who": "niblet",
             "show": {"subject": "chim trĩ", "query": "pheasant flying"}}]                # named again: keeps its first picture
    (d / "script.json").write_text(json.dumps({"title": "t", "duration_s": 6, "sections": secs}, ensure_ascii=False), encoding="utf-8")
    return d


def fake_commons(monkeypatch, found: dict, calls: list):
    def get_json(params):
        q = params["gsrsearch"].replace(" filetype:bitmap", "")
        calls.append(q)
        return {"query": {"pages": [page(1, found[q])]}} if q in found else {"batchcomplete": True}
    monkeypatch.setattr(C, "_get_json", get_json)
    monkeypatch.setattr(C, "_get_bytes", lambda url: JPEG)


def test_fetch_writes_the_pictures_and_who_made_them(job, monkeypatch):
    calls: list = []
    fake_commons(monkeypatch, {"Phasianus colchicus male": "Pheasant.jpg"}, calls)
    r = C.fetch("0049")
    assert r == {"subjects": 2, "found": 1, "missing": 1, "kept": 0, "file": "illustrations.json"}
    assert calls == ["Phasianus colchicus male", "Son Doong cave"]                    # "chim trĩ" again: not searched
    data = json.loads((job / "illustrations.json").read_text(encoding="utf-8"))
    schemas.validate("illustrations", data)
    it = data["items"][0]
    assert it["file"] == "media/illustrations/l01.jpg" and (job / it["file"]).read_bytes() == JPEG
    assert it["credit"] == "Ảnh: Dave Bunnell · CC BY-SA 4.0 · Wikimedia Commons" and it["caption"] == "Chim trĩ"
    assert it["source_url"] == "https://commons.wikimedia.org/wiki/File:Pheasant.jpg"
    assert data["missing"][0]["section"] == "l02" and "giấy phép tự do" in data["missing"][0]["reason"]
    calls.clear()                                                                     # a redo keeps what it has
    assert C.fetch("0049")["kept"] == 1 and calls == ["Son Doong cave"]
    assert C.fetch("0049", force=True)["kept"] == 0 and calls[-2:] == ["Phasianus colchicus male", "Son Doong cave"]


def test_a_failed_download_is_missing_not_a_crash(job, monkeypatch):
    fake_commons(monkeypatch, {"Phasianus colchicus male": "P.jpg", "Son Doong cave": "S.jpg"}, [])
    monkeypatch.setattr(C, "_get_bytes", lambda url: b"<html>not a picture</html>")
    r = C.fetch("0049")
    assert r["found"] == 0 and r["missing"] == 2
    assert "không phải ảnh" in json.loads((job / "illustrations.json").read_text(encoding="utf-8"))["missing"][0]["reason"]


def test_nothing_to_show_writes_nothing(job):
    s = json.loads((job / "script.json").read_text(encoding="utf-8"))
    for sec in s["sections"]:
        sec.pop("show")
    (job / "script.json").write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")
    assert C.fetch("0049")["subjects"] == 0 and not (job / "illustrations.json").exists()   # (the conftest has no network)


# ---------------------------------------------------------------- the scene plan's QA
def test_every_fetched_picture_is_a_card_of_its_scene_credited_as_fetched(job, monkeypatch, puppet_lib):
    from services.qa import qa_animation as QA
    from tests.qa.test_qa_animation import SCRIPT, plan
    script = json.loads(json.dumps(SCRIPT))
    script["sections"][1]["show"] = {"subject": "câu", "query": "sentence"}           # l02, said in scene 1
    anim = plan(script)
    assert "illustrations" in {i["rule"] for i in QA.plan_review(anim, script, {"cast": ["niblet", "biscuit"]}, job)["issues"]
                               if i["level"] == "BLOCK"}                              # not fetched yet
    item = {"section": "l02", "subject": "câu", "query": "sentence", "file": "media/illustrations/l02.jpg", "caption": "Câu",
            "credit": "Ảnh: A · CC0 · Wikimedia Commons", "license": "CC0", "source_url": "https://commons.wikimedia.org/wiki/File:A.jpg"}
    (job / "illustrations.json").write_text(json.dumps({"items": [item], "missing": [
        {"section": "l03", "subject": "đá vôi", "query": "limestone", "reason": "không có"}]}, ensure_ascii=False), encoding="utf-8")
    res = QA.plan_review(anim, script, {"cast": ["niblet", "biscuit"]}, job)
    msgs = [i["message"] for i in res["issues"] if i["rule"] == "illustrations"]
    assert not res["passed"] and any("cảnh 1: thiếu thẻ ảnh “câu”" in m for m in msgs)
    assert any("thẻ chữ" in i["message"] for i in res["issues"] if i["level"] == "WARN")
    card = {"image": item["file"], "caption": "Câu", "credit": "Ảnh: ai đó", "source_url": item["source_url"]}
    anim["scenes"][0]["cards"] = [card]
    assert any("đúng credit" in i["message"] for i in QA.plan_review(anim, script, {}, job)["issues"])   # licence dropped
    card["credit"] = item["credit"]
    anim["scenes"][0]["cards"].append({"kind": "note", "text": "Đá vôi tan trong nước mưa"})            # no source needed
    res = QA.plan_review(anim, script, {"cast": ["niblet", "biscuit"]}, job)
    assert "illustrations" not in {i["rule"] for i in res["issues"] if i["level"] == "BLOCK"}
    assert "cards" not in {i["rule"] for i in res["issues"] if i["level"] == "BLOCK"}


def test_the_script_marks_what_to_show():
    from services.qa import qa_animation as QA
    from tests.qa.test_qa_animation import SCRIPT
    assert not [i for i in QA.dialogue_issues(SCRIPT, {"cast": ["niblet", "biscuit"]}) if i["rule"] == "show"]   # no mode: before ADR-0053
    blocks = [i for i in QA.dialogue_issues(SCRIPT, {"cast": ["niblet", "biscuit"], "mode": "facts"}) if i["rule"] == "show"]
    assert [i["level"] for i in blocks] == ["BLOCK"] and "chưa có section nào có `show`" in blocks[0]["message"]
    s = json.loads(json.dumps(SCRIPT))
    s["sections"][0]["show"] = {"subject": "chim trĩ", "query": "pheasant"}            # not in that line's words
    warns = [i for i in QA.dialogue_issues(s, {"cast": ["niblet", "biscuit"]}) if i["rule"] == "show"]
    assert [i["level"] for i in warns] == ["WARN"] and "không có trong lời câu này" in warns[0]["message"]


# ---------------------------------------------------------------- note cards on the page
def test_a_note_card_is_big_text_without_a_picture(tmp_path):
    from services.media import puppet as P
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=220:d=0.6", "-ac", "1", str(tmp_path / "a.wav")], check=True)
    anim = {"width": 1080, "height": 1920, "scenes": [{
        "background": "park", "characters": [{"puppet": "niblet", "x": 0.3}],
        "lines": [{"who": 0, "audio": "a.wav", "text": "Mưa làm đá tan"}],
        "cards": [{"kind": "note", "text": "Nước mưa + đá vôi → tan <dần>", "at": 0.2}]}]}
    P.build(anim, tmp_path / "out", base=tmp_path)
    page_ = (tmp_path / "out" / "index.html").read_text(encoding="utf-8")
    assert '<div id="s0card0" class="note">Nước mưa + đá vôi → tan &lt;dần&gt;</div>' in page_
    assert "tl.fromTo('#s0card0', {scale: 0.6, opacity: 0" in page_ and "ẢNH THẬT" not in page_
    with pytest.raises(schemas.ArtifactInvalid):                                       # a note says something
        schemas.validate("animation", {"scenes": [{**anim["scenes"][0], "cards": [{"kind": "note"}]}]})
    with pytest.raises(schemas.ArtifactInvalid):                                       # a photo shows something
        schemas.validate("animation", {"scenes": [{**anim["scenes"][0], "cards": [{"caption": "x"}]}]})
    assert Path(tmp_path / "out" / "media").is_dir()
