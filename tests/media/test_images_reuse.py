"""Long story (ADR-0050 §6): a scene with same_image_as shows an earlier scene's picture — not drawn, copied
(services/media/images.py) and counted once (services/media/asset_status.py)."""

import json

import pytest

from services.media import asset_status, images

PROMPT = "a quiet village street at dawn, wide shot, soft golden light, mist over the rice fields, cinematic photoreal"


def _w(f, data):
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _scene(sid, **kw):
    return {"id": sid, "section_id": "b1", "start_s": 0, "end_s": 6, "visual_type": "ai_image", "description": "x", **kw}


SCENES = [_scene("s01", prompt=PROMPT + " one", motion="zoom_in"),
          _scene("s02", same_image_as="s01", motion="pan_left"),
          _scene("s03", same_image_as="s01", motion="zoom_out"),
          {"id": "s04", "section_id": "b2", "start_s": 0, "end_s": 3, "visual_type": "text_card", "description": "Chương 2"},
          _scene("s05", prompt=PROMPT + " two"),
          _scene("s06", same_image_as="s05")]


@pytest.fixture
def job(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    j = tmp_path / "0050"
    _w(j / "scene_plan.json", {"scenes": SCENES})
    drawn = []

    def fake_mflux(cmd, out, seed, log=print):
        drawn.append(out.stem)
        out.write_bytes(f"png {out.stem} {len(drawn)}".encode())
        return 0, seed

    monkeypatch.setattr(images, "run_mflux", fake_mflux)
    monkeypatch.setattr(images, "ensure_venv", lambda: None)
    monkeypatch.setattr(images, "setup_hf_cache", lambda: None)
    monkeypatch.setattr(images.character, "refresh", lambda job: None)
    return j, drawn


def test_reuse_sources_follows_only_valid_links():
    assert images.reuse_sources(SCENES) == {"s02": "s01", "s03": "s01", "s06": "s05"}
    broken = [_scene("s01", same_image_as="s02", prompt=PROMPT), _scene("s02", prompt=PROMPT),
              _scene("s03", same_image_as="s04", prompt=PROMPT),
              {"id": "s04", "visual_type": "text_card"}, _scene("s05", same_image_as="s03"), _scene("s06", same_image_as="s05")]
    # later scene / text card: drawn itself · s05 → s03 is valid (s03 has its own picture) · s06 → s05 = a copy of a copy
    assert images.reuse_sources(broken) == {"s05": "s03"}


def test_reused_scenes_are_copied_not_drawn(job, capsys):
    j, drawn = job
    assert images.main(["0050"]) == 0
    assert drawn == ["s01", "s05"]
    d = j / "assets" / "images"
    assert (d / "s02.png").read_bytes() == (d / "s01.png").read_bytes() == (d / "s03.png").read_bytes()
    assert (d / "s06.png").read_bytes() == (d / "s05.png").read_bytes()
    index = json.loads((d / "index.json").read_text(encoding="utf-8"))
    assert index["s02"] == {"hash": index["s01"]["hash"], "copy_of": "s01"}
    assert index["s06"] == {"hash": index["s05"]["hash"], "copy_of": "s05"}
    out = capsys.readouterr().out
    assert "▶ Ảnh AI: 2 cảnh" in out and "2 ảnh AI mới · 3 cảnh dùng lại" in out

    drawn.clear()                                              # nothing changed: nothing drawn, nothing copied
    assert images.main(["0050"]) == 0
    assert drawn == [] and "dùng lại ảnh s01" not in capsys.readouterr().out


def test_redo_on_a_source_refreshes_its_copies(job):
    j, drawn = job
    images.main(["0050"])
    drawn.clear()
    assert images.main(["0050", "--redo", "s01"]) == 0
    d = j / "assets" / "images"
    assert drawn == ["s01"]
    assert (d / "s01.png").read_bytes() == (d / "s02.png").read_bytes() == (d / "s03.png").read_bytes() == b"png s01 1"
    assert (d / "s06.png").read_bytes() == (d / "s05.png").read_bytes() == b"png s05 2"    # untouched


def test_stopped_run_keeps_what_it_made(job, monkeypatch):
    j, drawn = job

    def fail_on_s05(cmd, out, seed, log=print):
        if out.stem == "s05":
            return 1, seed
        out.write_bytes(b"png " + out.stem.encode())
        drawn.append(out.stem)
        return 0, seed

    monkeypatch.setattr(images, "run_mflux", fail_on_s05)
    assert images.main(["0050"]) == 1
    d = j / "assets" / "images"
    assert (d / "s02.png").is_file() and (d / "s03.png").is_file()        # copies of what was drawn
    assert not (d / "s06.png").exists()
    st = asset_status.images("0050")
    assert st["total"] == 2 and st["reused"] == ["s02", "s03", "s06"]
    assert st["ok"] == ["s01", "s02", "s03"] and st["missing"] == ["s05", "s06"] and st["stale"] == []


def test_asset_status_counts_unique_pictures_and_copies_follow_their_source(job):
    j, _drawn = job
    st = asset_status.images("0050")
    assert st["total"] == 2 and st["reused"] == ["s02", "s03", "s06"] and st["ok"] == []
    assert st["missing"] == ["s01", "s02", "s03", "s05", "s06"]
    images.main(["0050"])
    st = asset_status.images("0050")
    assert st["ok"] == ["s01", "s02", "s03", "s05", "s06"] and st["missing"] == st["stale"] == []
    d = j / "assets" / "images"
    index = json.loads((d / "index.json").read_text(encoding="utf-8"))
    index["s01"]["hash"] = "old"                                  # s01's prompt changed: it and its copies are stale
    _w(d / "index.json", index)
    st = asset_status.images("0050")
    assert st["stale"] == ["s01", "s02", "s03"] and st["ok"] == ["s05", "s06"]
    full = asset_status.status("0050", {"tts": {"provider": "vieneu", "voice": "Ngọc"}})
    assert full["todo"]["images"] == ["s01", "s02", "s03"]
    assert full["todo"]["minutes"] == round(full["image_s"] / 60)   # 1 picture to draw, the copies cost nothing
