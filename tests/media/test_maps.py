"""ADR-0053 K3 (2026-12-09): the map background — zoom to the places, pins, a route — and Việt Nam's sovereignty on every
map: Hoàng Sa and Trường Sa drawn and named as Việt Nam's (also on the world map, for an animal abroad), any other
country's piece of land inside them left out, the sea named "Biển Đông". Synthetic map data: the real files come from
Natural Earth (services.media.maps fetch-build, run by the owner)."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from libs.contracts import schemas
from libs.contracts.animation import AnimError
from services.media import maps as M


def _sq(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]


def _f(iso, *rings, name=None):
    return {"type": "Feature", "properties": {"ADM0_A3": iso, "NAME": name or iso, "NAME_VI": name},
            "geometry": {"type": "MultiPolygon", "coordinates": [[r] for r in rings]}}


GEO = {"type": "FeatureCollection", "features": [
    _f("VNM", _sq(102.5, 8.6, 109.4, 23.3), name="Việt Nam"),
    _f("CHN", _sq(97.5, 21.5, 122.0, 40.0), _sq(112.2, 16.7, 112.4, 16.9), _sq(108.6, 18.2, 111.0, 20.1), name="Trung Quốc"),
    _f("TWN", _sq(120.1, 22.0, 121.9, 25.2), _sq(114.3, 10.3, 114.42, 10.42), name="Đài Loan"),     # + a reef in Trường Sa
    _f("PHL", _sq(117.2, 5.0, 126.5, 18.6), name="Philippines"),
    _f("AUS", _sq(113.0, -39.0, 153.6, -11.0), name="Úc"),
    _f("JPN", _sq(129.5, 31.0, 141.5, 41.5), name="Nhật Bản"),
]}


def test_a_region_is_a_patch_the_zoom_takes_in_whole(data):
    """owner 2026-12-09: "lỡ chỉ nói ở vùng phía Tây Nhật Bản" — a centre + area_km, not a point."""
    west = {"name": "Tây Nhật Bản", "lat": 34.6, "lon": 133.0, "country": "JPN", "area_km": 330}
    spec = {"from": "world", "places": [west]}
    assert M.check(spec) == []
    html, tl, _ = M.scene("s0", spec, 1080, 1920, 0.0, 1.0)
    assert re.search(r'<ellipse id="s0area0"[^>]*fill="#e63946"', html)
    assert "tl.fromTo('#s0area0', {opacity: 0}, {opacity: 1" in "".join(tl)
    m = M.load("world")
    _, to = M.views(m, [west], 1080, 1920)
    rx, ry = M._radii(m, west)
    for dx, dy in ((-rx, 0), (rx, 0), (0, -ry), (0, ry)):              # the whole patch is on the frame, in the top part
        x, y = M._px(m, to, west["lon"], west["lat"], 1080, 1920)
        k = 1080 / to[2]
        assert 0 <= x + dx * k <= 1080 and 0 <= y + dy * k <= 0.62 * 1920 + 1
    point, _, _ = M.scene("s1", {"from": "world", "places": [{**west, "area_km": None}]}, 1080, 1920, 0.0, 1.0)
    assert "<ellipse" not in point
    schemas.validate("animation", {"scenes": [{"background": "map", "map": spec, "characters": [{"puppet": "niblet"}],
                                               "lines": [{"who": 0, "audio": "a.wav"}]}]})


@pytest.fixture
def data(tmp_path, monkeypatch):
    folder = tmp_path / "maps"
    M.write(M.build(GEO), folder)
    monkeypatch.setattr(M, "MAPS", folder)
    return folder


def _isos(m):
    return {c["iso"] for c in m["countries"]}


def test_build_leaves_out_other_countries_pieces_inside_the_archipelagos(data):
    vn, world = M.load("vn"), M.load("world")
    assert "AUS" not in _isos(vn) and "AUS" in _isos(world)            # the vn view keeps its neighbourhood only
    for m in (vn, world):
        rings = {c["iso"]: c["rings"] for c in m["countries"]}
        # the islets in Hoàng Sa / Trường Sa are gone; Hải Nam stays (the mainland: only on the world view)
        assert len(rings["CHN"]) == (1 if m is vn else 2) and len(rings["TWN"]) == 1
        assert all(not M._foreign_in_archipelago(r) for iso, rs in rings.items() if iso != "VNM" for r in rs)
        assert "islands" not in m and "seas" not in m                 # drawn from code, never from a data file


def test_a_data_file_that_still_holds_them_is_drawn_without_them(data):
    m = M.load("vn")
    m["countries"].append({"iso": "CHN", "name": "x", "rings": [_sq(112.2, 16.7, 112.4, 16.9)[:-1]]})
    assert M.country_at(m, 112.3, 16.8) == "VNM"                       # a pin on Hoàng Sa is in Việt Nam
    assert all(len(c["rings"]) <= 2 for c in M._countries(m) if c["iso"] == "CHN")


def test_missing_data_tells_the_command(tmp_path, monkeypatch):
    monkeypatch.setattr(M, "MAPS", tmp_path / "none")
    with pytest.raises(AnimError, match="services.media.maps ensure"):
        M.load("vn")
    assert M.main(["status"]) == 1 and not M.ready()
    assert M.check({"places": [{"name": "Huế", "lat": 16.46, "lon": 107.59}]})[0][0] == "BLOCK"
    with pytest.raises(AnimError, match="không có"):
        M.load("moon")


def test_check_pins_fall_in_the_named_country(data):
    ok = {"places": [{"name": "Quảng Bình", "lat": 17.47, "lon": 106.62, "country": "VNM"}]}
    assert M.check(ok) == []
    wrong = {"places": [{"name": "Quảng Bình", "lat": 23.8, "lon": 106.62, "country": "VNM"}]}
    assert M.check(wrong)[0][0] == "BLOCK" and "không phải VNM" in M.check(wrong)[0][1]
    assert "rơi vào PHL" in M.check({"places": [{"name": "Côn Đảo", "lat": 10.0, "lon": 118.0, "country": "VNM"}]})[0][1]
    sea = {"places": [{"name": "Giữa biển", "lat": 13.0, "lon": 112.0}]}
    assert [lv for lv, _ in M.check(sea)] == ["WARN"]
    abroad = {"places": [{"name": "Sydney", "lat": -33.87, "lon": 151.21, "country": "AUS"}]}
    assert "from: world" in M.check(abroad)[0][1]
    assert M.check({**abroad, "from": "world"}) == []
    assert M.check({"places": [{"name": "Hoàng Sa", "lat": 16.5, "lon": 111.6, "country": "VNM"}]}) == []


def _texts(html):
    return re.findall(r'<text class="([^"]+)"[^>]*>([^<]+)</text>', html)


def test_the_vn_map_names_both_archipelagos_and_bien_dong(data):
    html, tl, _ = M.scene("s0", {"places": [{"name": "Hà Nội", "lat": 21.03, "lon": 105.85}]}, 1080, 1920, 0.0, 1.0)
    whole = {t for c, t in _texts(html) if c == "s0lbA"}
    assert whole == {"Quần đảo Hoàng Sa (Việt Nam)", "Quần đảo Trường Sa (Việt Nam)", "Biển Đông"}
    assert html.count('class="isl"') == 2                              # the island dots (outline + fill)
    assert "tl.fromTo('#s0map', {attr: {viewBox:" in "".join(tl)        # zooms in to Hà Nội


def test_an_animal_abroad_on_the_world_map_still_shows_hoang_sa_truong_sa(data):
    spec = {"from": "world", "places": [{"name": "Úc", "lat": -25.0, "lon": 134.0, "country": "AUS"}]}
    html, tl, _ = M.scene("s1", spec, 1080, 1920, 0.0, 1.0)
    whole = {t for c, t in _texts(html) if c == "s1lbA"}
    assert {"Hoàng Sa (Việt Nam)", "Trường Sa (Việt Nam)"} <= whole    # the whole world: short names beside the dots
    near = {t for c, t in _texts(html) if c == "s1lbB"}
    assert not near                                                     # zoomed on Australia: they are off the frame
    ph = {"from": "world", "places": [{"name": "Philippines", "lat": 12.0, "lon": 122.0, "country": "PHL"}]}
    html2, _, _ = M.scene("s2", ph, 1080, 1920, 0.0, 1.0)
    near2 = {t for c, t in _texts(html2) if c == "s2lbB"}
    assert {"Quần đảo Hoàng Sa (Việt Nam)", "Quần đảo Trường Sa (Việt Nam)", "Biển Đông"} <= near2


def test_a_view_of_the_whole_country_takes_the_archipelagos_in(data):
    m = M.load("vn")
    places = [{"name": "Hà Giang", "lat": 22.8, "lon": 104.98}, {"name": "Cà Mau", "lat": 9.18, "lon": 105.15}]
    _, to = M.views(m, places, 1080, 1920)
    for a in M.ARCHIPELAGOS:
        for lo, la in a["points"]:
            x, y = M._px(m, to, lo, la, 1080, 1920)
            assert 0 <= x <= 1080 and 0 <= y <= 1920, a["short"]


def test_pins_sit_above_the_characters_and_the_route_draws(data):
    spec = {"places": [{"name": "Huế", "lat": 16.46, "lon": 107.59}, {"name": "Đà Nẵng", "lat": 16.05, "lon": 108.2}], "route": True}
    html, tl, took = M.scene("s0", spec, 1080, 1920, 2.0, 1.0)
    ys = [float(y) for y in re.findall(r'class="pin" style="left:\d+px;top:(-?\d+)px', html)]
    assert len(ys) == 2 and all(y < 0.6 * 1920 for y in ys)            # the lower third is the characters'
    assert 'id="s0route"' in html and "'stroke-dashoffset': 0" in "".join(tl)
    assert took > 1.6                                                   # zoom, then pins, then the route


def test_cli_builds_from_a_file_it_is_given(tmp_path, monkeypatch, capsys):
    import json
    src = tmp_path / "ne.geojson"
    src.write_text(json.dumps(GEO), encoding="utf-8")
    monkeypatch.setattr(M, "MAPS", tmp_path / "out")
    assert M.main(["build", str(src)]) == 0
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == ["vn.json", "world.json"]
    assert "✅" in capsys.readouterr().out
    assert M.main(["build", str(tmp_path / "none.geojson")]) == 1
    fetched = []
    monkeypatch.setattr(M, "fetch", lambda dest: fetched.append(dest) or dest)
    assert M.ready() and M.main(["ensure"]) == 0 and M.main(["status"]) == 0 and not fetched   # there: nothing fetched


def test_schema_takes_a_map_scene():
    sc = {"background": "map", "map": {"from": "world", "places": [{"name": "Úc", "lat": -25, "lon": 134, "country": "AUS"}],
                                       "route": False, "at": 0.3},
          "characters": [{"puppet": "niblet"}], "lines": [{"who": 0, "audio": "a.wav", "text": "Ở Úc đó."}]}
    schemas.validate("animation", {"scenes": [sc]})
    with pytest.raises(schemas.ArtifactInvalid):
        schemas.validate("animation", {"scenes": [{**sc, "map": {"places": [{"name": "x", "lat": 100, "lon": 0}]}}]})


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg")
def test_puppet_builds_a_map_scene(data, tmp_path):
    from services.media import puppet as P
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=220:d=0.6", "-ac", "1", str(tmp_path / "a.wav")], check=True)
    sc = {"background": "map", "map": {"places": [{"name": "Phong Nha", "lat": 17.59, "lon": 106.28, "country": "VNM"}]},
          "characters": [{"puppet": "niblet", "x": 0.3}], "lines": [{"who": 0, "audio": "a.wav", "text": "Hang ở Quảng Bình."}]}
    P.build({"width": 1080, "height": 1920, "scenes": [sc]}, tmp_path / "out", base=tmp_path)
    page = (tmp_path / "out" / "index.html").read_text(encoding="utf-8")
    assert 'id="s0map"' in page and ".pinlb" in page and "Quần đảo Trường Sa (Việt Nam)" in page
    assert 'class="bg"' not in page
    with pytest.raises(AnimError, match="khối \"map\""):
        P.build({"scenes": [{**sc, "background": "park"}]}, tmp_path / "bad", base=tmp_path)


def test_qa_checks_the_map_through_the_media_port(data):
    from services.qa import qa_animation as QA
    script = {"cast": [{"puppet": "niblet"}, {"puppet": "biscuit"}],
              "sections": [{"id": "s1", "who": "niblet", "narration": "Hang ở Quảng Bình."}]}
    sc = {"background": "map", "map": {"places": [{"name": "Quảng Bình", "lat": 30.0, "lon": 106.6, "country": "VNM"}]},
          "characters": [{"puppet": "niblet", "x": 0.3}],
          "lines": [{"who": 0, "audio": "voice/s1.wav", "section": "s1", "text": "Hang ở Quảng Bình."}]}
    res = QA.plan_review({"width": 1080, "height": 1920, "scenes": [sc]}, script)
    assert [i for i in res["issues"] if i["rule"] == "map" and i["level"] == "BLOCK"]
    res2 = QA.plan_review({"width": 1080, "height": 1920, "scenes": [{**sc, "background": "park"}]}, script)
    assert any("khối \"map\"" in i["message"] for i in res2["issues"])


def test_the_world_map_goes_down_to_antarctica(tmp_path, monkeypatch):
    """S13 (2026-12-09): the world view stopped at -58°, so a penguin series could not pin Antarctica — only South Georgia
    and Kerguelen. It goes to the pole now, and a map file built for the old window is built again by `ensure`."""
    import json
    geo = {**GEO, "features": [*GEO["features"],
                               _f("ATA", [[-180, -90], [180, -90], [180, -63], [-57, -63], [-57, -62], [-180, -70], [-180, -90]],
                                  name="Châu Nam Cực")]}
    folder = tmp_path / "maps"
    M.write(M.build(geo), folder)
    monkeypatch.setattr(M, "MAPS", folder)
    m = M.load("world")
    pole, peninsula = ({"name": "Nam Cực", "lat": -89.0, "lon": 0.0, "country": "ATA"},
                       {"name": "Bán đảo Nam Cực", "lat": -64.5, "lon": -60.0, "country": "ATA"})
    assert M.inside(m, pole["lon"], pole["lat"]) and M.country_at(m, peninsula["lon"], peninsula["lat"]) == "ATA"
    assert M.check({"from": "world", "places": [pole, peninsula]}) == []
    html, _, _ = M.scene("s0", {"from": "world", "places": [peninsula]}, 1080, 1920, 0.0, 1.0)
    assert 'id="s0pin0"' in html and "Bán đảo Nam Cực" in html
    assert M.ready()
    f = folder / "world.json"
    f.write_text(json.dumps({**m, "lat": [-58.0, 84.0]}, ensure_ascii=False), encoding="utf-8")   # built before 2026-12-09
    assert not M.ready()
