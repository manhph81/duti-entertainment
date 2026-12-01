"""services/media/asset_status.py: what the voice / images / music of a job are now (bước Giọng · ảnh · nhạc on the web UI)."""

import json

from services.media import asset_status
from services.media.images import image_hash, scene_command
from services.media.voice_hash import voice_hash

CFG = {"tts": {"provider": "vieneu", "voice": "Ngọc"}, "music": {"default_source": "file"}}


def _w(f, data):
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _job(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    j = tmp_path / "0042"
    _w(j / "script.json", {"sections": [{"id": "hook", "narration": "Xin chào"}, {"id": "b1", "narration": "Một"},
                                        {"id": "b2", "narration": "Hai"}]})
    scenes = [{"id": f"s0{i}", "visual_type": "ai_image", "prompt": f"cảnh {i}", "start_s": 0, "end_s": 3} for i in (1, 2, 3)]
    _w(j / "scene_plan.json", {"scenes": [*scenes, {"id": "s04", "visual_type": "text_card", "text": "x"}]})
    return j, scenes


def test_nothing_made_yet(tmp_path, monkeypatch):
    _job(tmp_path, monkeypatch)
    st = asset_status.status("0042", CFG)
    assert st["voice"]["missing"] == ["hook", "b1", "b2"] and st["voice"]["ok"] == [] and st["voice"]["voice"] == "Ngọc"
    assert st["images"]["missing"] == ["s01", "s02", "s03"] and st["images"]["text_cards"] == 1
    assert st["music"]["file"] is False and st["music"]["default_source"] == "file"
    assert st["todo"]["minutes"] == 15 and st["todo"]["music"] is True and st["contact_sheet"] is False


def test_ok_missing_and_stale(tmp_path, monkeypatch):
    j, scenes = _job(tmp_path, monkeypatch)
    v = j / "assets" / "voice"
    for sid in ("hook", "b1"):
        _w(v / f"{sid}.wav", {})
    _w(v / "timings.json", {"provider": "vieneu", "voice": "Ngọc", "total_voice_s": 4.2, "sections": [
        {"section_id": "hook", "hash": voice_hash("vieneu", "Ngọc", "Xin chào")},
        {"section_id": "b1", "hash": voice_hash("vieneu", "Ngọc", "Một từ khác")}]})       # words changed since
    imgs = j / "assets" / "images"
    index = {}
    for sc in scenes[:2]:
        out = imgs / f"{sc['id']}.png"
        _w(out, {})
        cmd, _seed, _uses = scene_command("0042", sc, str(out), None, macos=False, low_ram=False)
        index[sc["id"]] = {"hash": image_hash(cmd)}
    index["s02"]["hash"] = "old"                                                            # prompt changed since
    _w(imgs / "index.json", index)
    m = j / "assets" / "music"
    _w(m / "music.wav", {})
    _w(m / "music.json", {"duration_s": 58.0, "tool": "file"})
    _w(m / "choice.json", {"source": "file", "name": "Chill.mp3", "from_s": 12.0, "length_s": 58.0})
    st = asset_status.status("0042", CFG)
    assert (st["voice"]["ok"], st["voice"]["stale"], st["voice"]["missing"]) == (["hook"], ["b1"], ["b2"])
    assert st["voice"]["seconds"] == 4.2
    assert (st["images"]["ok"], st["images"]["stale"], st["images"]["missing"]) == (["s01"], ["s02"], ["s03"])
    assert st["music"] == st["music"] | {"file": True, "source": "file", "label": "Chill.mp3", "cut": {"from_s": 12.0, "length_s": 58.0}}
    assert st["todo"] == {"voice": ["b2", "b1"], "images": ["s03", "s02"], "music": False, "minutes": 10}


def test_job_without_script_or_plan(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    (tmp_path / "0043").mkdir()
    st = asset_status.status("0043", CFG)
    assert st["voice"] is None and st["images"] is None and st["todo"]["voice"] == [] and st["todo"]["minutes"] == 0
