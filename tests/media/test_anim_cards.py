"""ADR-0053 K2 (the part left over, 2026-12-09): the person checks the cards at the scene plan and changes / removes a picture
on the app before the video is built (services/media/anim_edit.edit_card, PUT /api/anim/jobs/<id>/card). K4: a video for
children is read slower (services/media/anim_job, libs/contracts/kids.tempo)."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from libs.contracts import schemas
from libs.contracts.animation import EditError
from services.media import anim_edit as E
from services.media import commons as C
from services.orchestrator import checkpoint
from tests.bff.test_api import env  # noqa: F401  (fixture)
from tests.media.test_commons import JPEG, page
from tests.qa.test_qa_animation import SCRIPT, plan

ITEM = {"section": "l02", "subject": "chim trĩ", "query": "pheasant", "file": "media/illustrations/l02.jpg", "caption": "Chim trĩ",
        "credit": "Ảnh: A · CC0 · Wikimedia Commons", "license": "CC0", "title": "File:A.jpg",
        "source_url": "https://commons.wikimedia.org/wiki/File:A.jpg"}


@pytest.fixture
def cartoon(tmp_path, monkeypatch, puppet_lib):
    """A cartoon job at its scene plan: l02 shows a pheasant (a Commons picture card in scene 1) + a note card."""
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    d = tmp_path / "0049"
    (d / "media" / "illustrations").mkdir(parents=True)
    (d / ITEM["file"]).write_bytes(JPEG)
    script = json.loads(json.dumps(SCRIPT))
    script["sections"][1]["show"] = {"subject": "chim trĩ", "query": "pheasant"}
    anim = plan(script)
    anim["scenes"][0]["cards"] = [{"image": ITEM["file"], "caption": "Chim trĩ", "credit": ITEM["credit"],
                                   "source_url": ITEM["source_url"], "license": "CC0", "at": 1.0},
                                  {"kind": "note", "text": "Đuôi dài 50 cm"}]
    files = {"brief.json": {"topic": "Chim trĩ", "audience": "bé", "duration_s": 10, "language": "vi", "platforms": ["shorts"],
                            "goal": "x", "pipeline": "animation", "cast": ["niblet", "biscuit"]},
             "script.json": script, "animation.json": anim,
             "illustrations.json": {"source": "wikimedia_commons", "items": [ITEM], "missing": []}}
    for name, data in files.items():
        (d / name).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    for stage in ("intake", "research", "proposal", "script"):
        checkpoint.write("0049", stage, "completed")
    checkpoint.write("0049", "animation_plan", "awaiting_human", artifacts={"animation": "animation.json"}, gated=True)
    return d


def _read(d: Path, name: str) -> dict:
    return json.loads((d / name).read_text(encoding="utf-8"))


def test_the_app_lists_every_card_and_which_picture_can_change(cartoon):
    ep = E.episode("0049")
    photo, note = ep["cards"]
    assert (photo["scene"], photo["index"], photo["kind"], photo["subject"], photo["commons"]) == (0, 0, "photo", "chim trĩ", True)
    assert photo["credit"] == ITEM["credit"] and photo["image"] == ITEM["file"]
    assert (note["kind"], note["text"], note["commons"]) == ("note", "Đuôi dài 50 cm", False)
    assert ep["missing_pictures"] == []


def test_another_picture_is_a_new_free_file_and_the_old_one_is_never_picked_again(cartoon, monkeypatch):
    calls = []

    def get_json(params):
        calls.append(params["gsrsearch"])
        return {"query": {"pages": [page(1, "A.jpg"), page(2, "B.jpg"), page(3, "C.jpg")]}}
    monkeypatch.setattr(C, "_get_json", get_json)
    monkeypatch.setattr(C, "_get_bytes", lambda url: JPEG)
    r = E.edit_card("0049", {"scene": 0, "index": 0, "action": "other"})
    card = _read(cartoon, "animation.json")["scenes"][0]["cards"][0]
    assert card["image"] == "media/illustrations/l02-2.jpg" and (cartoon / card["image"]).read_bytes() == JPEG
    assert card["source_url"].endswith("File:B.jpg") and card["caption"] == "Chim trĩ" and card["at"] == 1.0   # its place kept
    ill = _read(cartoon, "illustrations.json")
    schemas.validate("illustrations", ill)
    assert ill["items"][0]["skipped"] == ["File:A.jpg"] and ill["items"][0]["by"] == "UI" and calls == ["pheasant filetype:bitmap"]
    assert (cartoon / ITEM["file"]).is_file()                                  # the old scene plan in versions/ still opens it
    # the scene plan: approved by the person who edited it; the steps after it wait
    cp = checkpoint.read("0049", "animation_plan")
    assert cp["status"] == "completed" and cp["human_approved"] is True and "đổi ảnh “chim trĩ”" in r["changed"]
    assert any((cartoon / "versions").rglob("animation.json"))
    # again with the person's own words: neither A nor B
    E.edit_card("0049", {"scene": 0, "index": 0, "action": "other", "query": "chim trĩ đỏ"})
    item = _read(cartoon, "illustrations.json")["items"][0]
    assert item["title"] == "File:C.jpg" and item["query"] == "chim trĩ đỏ" and item["skipped"] == ["File:A.jpg", "File:B.jpg"]
    assert item["file"] == "media/illustrations/l02-3.jpg"
    with pytest.raises(EditError, match="không còn ảnh"):
        E.edit_card("0049", {"scene": 0, "index": 0, "action": "other"})
    # a redo of the picture step keeps what the person chose (C.fetch would have searched "pheasant" again)
    calls.clear()
    assert C.fetch("0049")["kept"] == 1 and calls == []
    assert _read(cartoon, "illustrations.json")["items"][0]["title"] == "File:C.jpg"


def test_remove_or_a_text_card_and_the_subject_is_not_fetched_again(cartoon, monkeypatch):
    calls = []
    monkeypatch.setattr(C, "_get_json", lambda p: calls.append(p) or {})
    E.edit_card("0049", {"scene": 0, "index": 1, "action": "note", "text": "Đuôi dài nửa mét"})
    assert _read(cartoon, "animation.json")["scenes"][0]["cards"][1] == {"kind": "note", "text": "Đuôi dài nửa mét"}
    r = E.edit_card("0049", {"scene": 0, "index": 0, "action": "remove"})
    cards = _read(cartoon, "animation.json")["scenes"][0]["cards"]
    assert cards == [{"kind": "note", "text": "Đuôi dài nửa mét"}] and r["cards"][0]["kind"] == "note"
    ill = _read(cartoon, "illustrations.json")
    assert ill["items"] == [] and ill["missing"][0]["by"] == "UI" and "bỏ ảnh" in ill["missing"][0]["reason"]
    assert any("chim trĩ" in w for w in r["warnings"])                         # QA: no picture → a warning, not a block
    assert C.fetch("0049")["missing"] == 1 and calls == []                      # the person's choice stays
    E.edit_card("0049", {"scene": 0, "index": 0, "action": "remove"})
    assert "cards" not in _read(cartoon, "animation.json")["scenes"][0]


def test_a_picture_turned_into_text_names_its_subject_and_bad_edits_are_refused(cartoon):
    E.edit_card("0049", {"scene": 0, "index": 0, "action": "note"})
    assert _read(cartoon, "animation.json")["scenes"][0]["cards"][0] == {"kind": "note", "text": "chim trĩ", "at": 1.0}
    for edit, msg in (({"scene": 0, "index": 0, "action": "other"}, "Thẻ chữ"), ({"scene": 1, "index": 0, "action": "remove"}, "Không có thẻ"),
                      ({"scene": 0, "index": 0, "action": "burn"}, "Thao tác"), ({"scene": 0, "index": 0, "action": "note", "text": "x" * 81}, "1–80")):
        with pytest.raises(EditError, match=msg):
            E.edit_card("0049", edit)


def test_the_card_route_refuses_a_busy_job_and_bad_bodies(env, cartoon, monkeypatch):
    from tests.bff.test_api import authed
    c = authed(env)
    assert c.put("/api/anim/jobs/0049/card", json={"scene": 0, "index": 0, "action": "burn"}).status_code == 422
    assert c.put("/api/anim/jobs/0049/card", json={"scene": 0, "index": 9, "action": "remove"}).status_code == 400
    r = c.put("/api/anim/jobs/0049/card", json={"scene": 0, "index": 1, "action": "note", "text": "Đuôi dài"})
    assert r.status_code == 200, r.text
    assert r.json()["cards"][1]["text"] == "Đuôi dài"
    assert [x["text"] for x in c.get("/api/anim/jobs/0049").json()["cards"] if x["kind"] == "note"] == ["Đuôi dài"]


# ---------------------------------------------------------------- K4: read slower for children
@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg")
def test_a_video_for_children_is_read_slower_and_its_length_estimated_so(cartoon):
    from libs.contracts import kids
    from services.media import anim_job
    from services.orchestrator import job as jobcli

    def speak(text, voice, out):                                               # 1 s of tone at 48 kHz
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=1", "-ar", "48000", str(out)],
                       check=True)
    plain = anim_job.voices("0049", speak=speak, log=lambda *_: None)
    assert plain["total_voice_s"] == pytest.approx(4.0, abs=0.1)              # Giải mã: as before
    hashes = {x["id"]: x["hash"] for x in anim_job.plan_voices(cartoon, "vieneu")}
    brief = _read(cartoon, "brief.json")
    (cartoon / "brief.json").write_text(json.dumps({**brief, "mode": "values"}, ensure_ascii=False), encoding="utf-8")
    assert {x["state"] for x in anim_job.plan_voices(cartoon, "vieneu")} == {"stale"}   # another tempo: read again
    slow = anim_job.voices("0049", speak=speak, log=lambda *_: None)
    assert slow["read"] == 4 and slow["total_voice_s"] == pytest.approx(4 / kids.TEMPO, abs=0.15)
    assert hashes != {x["id"]: x["hash"] for x in anim_job.plan_voices(cartoon, "vieneu")}
    script = _read(cartoon, "script.json")
    fast = jobcli.compute_fill(script, None)[0]["duration_s"]
    assert jobcli.job_tempo("0049") == kids.TEMPO
    assert jobcli.compute_fill(script, None, tempo=jobcli.job_tempo("0049"))[0]["duration_s"] > fast
