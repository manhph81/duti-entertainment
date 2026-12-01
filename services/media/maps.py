"""The "map" background of a cartoon scene (ADR-0053 K3): a flat map that zooms from the whole country (or the world) to
the places a line talks about, pins that drop on them, a route drawn between them.

  uv run python -m services.media.maps ensure          # ./run.sh and `docker compose up` (init) run it: fetched once
  uv run python -m services.media.maps status | fetch-build
  uv run python -m services.media.maps build <ne_50m_admin_0_countries.geojson>   # from a file you already have

Data: Natural Earth 1:50m admin-0 countries (public domain, naturalearthdata.com), pinned to one release, turned into
two small JSON files — vn (Việt Nam and its neighbours, Biển Đông) and world — simplified, coordinates rounded. Nothing
is downloaded while a video is made. No province borders (Việt Nam's provinces were merged in 2025; old borders would
teach a child the wrong map): places are named by their pins.

Sovereignty (Việt Nam's law on maps, the audience is Vietnamese): the Hoàng Sa and Trường Sa archipelagos are drawn by
the studio as Việt Nam's, labelled so; any piece of another country's land inside their area in the source data is
left out; the sea is labelled "Biển Đông". No other claim line is ever drawn.
"""

from __future__ import annotations

import argparse
import json
import math
import tempfile
import urllib.request
from pathlib import Path

from libs.contracts.animation import MAP_VIEWS, MAPS, AnimError

NE_URL = ("https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/"
          "ne_50m_admin_0_countries.geojson")
SOURCE = "Natural Earth 1:50m admin-0 countries v5.1.2 (public domain) — ADR-0053"
UA = "DutiStudio/1.0 (map data)"

# lon / lat window of each view, its projection's reference latitude, Douglas–Peucker tolerance (degrees), decimals
VIEWS = {
    "vn": {"lon": (99.5, 118.5), "lat": (5.5, 24.0), "lat0": 15.0, "tol": 0.02, "dp": 2},
    # down to the pole: Antarctica (penguins, S13 2026-12-09) — at -58 a pin there was "outside the world map"
    "world": {"lon": (-180.0, 180.0), "lat": (-90.0, 84.0), "lat0": 0.0, "tol": 0.18, "dp": 1},
}
MIN_SPAN = {"vn": 3.0, "world": 20.0}                   # the closest a zoom goes (degrees): the world data is coarser
VN = "VNM"
VN_LAT, VN_LON = (8.4, 23.4), 106.0                      # mainland Việt Nam's latitudes, a longitude through it
# the two archipelagos, as the studio draws them: their area (lon0, lat0, lon1, lat1) and their main islands
ARCHIPELAGOS = [
    {"name": "Quần đảo Hoàng Sa (Việt Nam)", "short": "Hoàng Sa", "box": (110.9, 15.5, 113.0, 17.3), "label": (111.95, 17.25),
     "points": [(112.34, 16.83), (111.61, 16.53), (111.20, 15.78), (112.73, 16.67), (111.70, 16.45), (112.26, 16.98),
                (111.75, 16.58), (112.52, 16.05)]},
    {"name": "Quần đảo Trường Sa (Việt Nam)", "short": "Trường Sa", "box": (111.3, 7.4, 116.2, 11.7), "label": (113.6, 12.0),
     "points": [(111.92, 8.64), (114.33, 11.43), (114.36, 10.18), (114.33, 9.88), (114.48, 10.38), (112.92, 7.87),
                (114.36, 10.38), (113.95, 9.70), (115.53, 10.17), (112.30, 8.97)]},
]
SEAS = [{"name": "Biển Đông", "lon": 114.6, "lat": 14.2}]   # on every view (the audience is Vietnamese)
MAX_ISLAND_AREA = 1.5                                   # deg²: only small islands are taken out of the archipelagos' area


# ---------------------------------------------------------------- build (Natural Earth → library/animation/maps/*.json)
def _dp(pts: list, tol: float) -> list:
    """Douglas–Peucker, iterative."""
    if len(pts) < 4:
        return pts
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        (x0, y0), (x1, y1) = pts[a], pts[b]
        dx, dy = x1 - x0, y1 - y0
        norm = math.hypot(dx, dy) or 1e-12
        best, idx = 0.0, None
        for i in range(a + 1, b):
            x, y = pts[i]
            d = abs(dy * (x - x0) - dx * (y - y0)) / norm if (dx or dy) else math.hypot(x - x0, y - y0)
            if d > best:
                best, idx = d, i
        if idx is not None and best > tol:
            keep[idx] = True
            stack += [(a, idx), (idx, b)]
    return [p for p, k in zip(pts, keep) if k]


def _area(ring: list) -> float:
    return abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]))) / 2


def _centroid(ring: list) -> tuple[float, float]:
    return sum(p[0] for p in ring) / len(ring), sum(p[1] for p in ring) / len(ring)


def _in_box(pt, box) -> bool:
    return box[0] <= pt[0] <= box[2] and box[1] <= pt[1] <= box[3]


def _rings(geom: dict) -> list:
    if geom["type"] == "Polygon":
        return [geom["coordinates"][0]]
    if geom["type"] == "MultiPolygon":
        return [poly[0] for poly in geom["coordinates"]]
    return []


def build(geojson: dict) -> dict:
    """Natural Earth countries → {view: map dict} (what library/animation/maps/<view>.json holds)."""
    out = {}
    for view, v in VIEWS.items():
        countries = []
        for f in geojson["features"]:
            p = {k.lower(): val for k, val in (f.get("properties") or {}).items()}
            iso = p.get("adm0_a3") or p.get("iso_a3") or ""
            rings = []
            for ring in _rings(f.get("geometry") or {}):
                ring = [(float(x), float(y)) for x, y in ring[:-1] if not (view == "world" and abs(float(x)) > 180)]
                if len(ring) < 3:
                    continue
                c = _centroid(ring)
                if not (v["lon"][0] - 5 <= c[0] <= v["lon"][1] + 5 and v["lat"][0] - 5 <= c[1] <= v["lat"][1] + 5):
                    if view != "world":
                        continue
                if iso != VN and _foreign_in_archipelago(ring):
                    continue                            # another country's piece inside Hoàng Sa / Trường Sa: not drawn
                simple = _dp(ring, v["tol"])
                if len(simple) < 3 or (_area(simple) < v["tol"] ** 2 * 2 and view == "world"):
                    continue
                rings.append([[round(x, v["dp"]), round(y, v["dp"])] for x, y in simple])
            if rings:
                countries.append({"iso": iso, "name": p.get("name_vi") or p.get("name") or iso, "rings": rings})
        # the archipelagos and the sea's name are not in the file: scene() draws them from ARCHIPELAGOS / SEAS on every
        # view, so no data file can leave them out
        out[view] = {"view": view, "source": SOURCE, "lon": list(v["lon"]), "lat": list(v["lat"]), "lat0": v["lat0"],
                     "countries": countries}
    return out


def write(maps: dict, folder: Path | None = None) -> list[Path]:
    folder = folder or MAPS
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for view, m in maps.items():
        f = folder / f"{view}.json"
        f.write_text(json.dumps(m, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
        out.append(f)
    return out


def load(view: str, folder: Path | None = None) -> dict:
    if view not in MAP_VIEWS:
        raise AnimError(f"Bản đồ {view!r} không có (có: {', '.join(MAP_VIEWS)})")
    f = (folder or MAPS) / f"{view}.json"
    if not f.is_file():
        raise AnimError(f"Chưa có dữ liệu bản đồ {f.name} — ./run.sh / docker compose up tự tải; hoặc chạy: "
                        "uv run python -m services.media.maps ensure")
    return json.loads(f.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- page (the scene's background)
def _xy(m: dict, lon: float, lat: float) -> tuple[float, float]:
    return lon * math.cos(math.radians(m["lat0"])), -lat


KM_PER_DEG = 111.32


def _radii(m: dict, p: dict) -> tuple[float, float]:
    """(rx, ry) in map units of a place's area ("Tây Nhật Bản" = a centre + area_km); (0, 0) for a point."""
    km = float(p.get("area_km") or 0)
    if not km:
        return 0.0, 0.0
    deg_lat = km / KM_PER_DEG
    deg_lon = km / (KM_PER_DEG * max(math.cos(math.radians(p["lat"])), 0.2))
    return deg_lon * math.cos(math.radians(m["lat0"])), deg_lat


def _fit(box: tuple, W: int, H: int, pad: float = 0.0) -> tuple[float, float, float, float]:
    """(x, y, w, h) around box (x0, y0, x1, y1) with the frame's aspect, `pad` of the size added on each side."""
    x0, y0, x1, y1 = box
    w, h = (x1 - x0) * (1 + 2 * pad), (y1 - y0) * (1 + 2 * pad)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    if w / h < W / H:
        w = h * W / H
    else:
        h = w * H / W
    return cx - w / 2, cy - h / 2, w, h


TOP = 0.62              # the places stay in this top part of the frame: the characters stand in the lower third


def views(m: dict, places: list[dict], W: int, H: int, min_span: float | None = None) -> tuple[tuple, tuple]:
    """(from, to) viewBoxes: the whole map, then the places (at least min_span degrees wide) — held in the top TOP of
    the frame — kept inside the map."""
    (lo0, lo1), (la0, la1) = m["lon"], m["lat"]
    a, b = _xy(m, lo0, la1), _xy(m, lo1, la0)
    full = _fit((a[0], a[1], b[0], b[1]), W, H)
    pts = []
    for p in places:                                    # a place with an area: its whole ellipse is in view
        (cx, cy), (rx, ry) = _xy(m, p["lon"], p["lat"]), _radii(m, p)
        pts += [(cx - rx, cy - ry), (cx + rx, cy + ry)]
    span = (min_span or MIN_SPAN.get(m["view"], 3.0)) * math.cos(math.radians(m["lat0"]))
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    if x1 - x0 < span:
        x0, x1 = (x0 + x1) / 2 - span / 2, (x0 + x1) / 2 + span / 2
    if y1 - y0 < span:
        y0, y1 = (y0 + y1) / 2 - span / 2, (y0 + y1) / 2 + span / 2
    if (y1 - y0) >= 0.7 * (VN_LAT[1] - VN_LAT[0]) and x0 <= _xy(m, VN_LON, 0)[0] <= x1:
        # a view of (nearly) the whole country is a map of Việt Nam's territory: the archipelagos are always in it
        for a in ARCHIPELAGOS:
            (bx0, by0), (bx1, by1) = _xy(m, a["box"][0], a["box"][3]), _xy(m, a["box"][2], a["box"][1])
            x0, y0, x1, y1 = min(x0, bx0), min(y0, by0), max(x1, bx1), max(y1, by1)
    top = _fit((x0, y0, x1, y1), W, H * TOP, pad=0.18)   # the places fit in the top part, the view goes on below
    to = (top[0], top[1], top[2], top[2] * H / W)
    if to[2] >= full[2] * 0.8:                          # the places cover most of the map: no zoom
        return full, full
    x = min(max(to[0], full[0]), full[0] + full[2] - to[2])     # slid back inside the map
    y = min(max(to[1], full[1]), full[1] + full[3] - to[3])
    return full, (x, y, to[2], to[3])


def inside(m: dict, lon: float, lat: float) -> bool:
    return m["lon"][0] <= lon <= m["lon"][1] and m["lat"][0] <= lat <= m["lat"][1]


def _contains(ring: list, lon: float, lat: float) -> bool:
    hit = False
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        if (y0 > lat) != (y1 > lat) and lon < (x1 - x0) * (lat - y0) / ((y1 - y0) or 1e-12) + x0:
            hit = not hit
    return hit


def _archipelago_at(lon: float, lat: float) -> dict | None:
    for a in ARCHIPELAGOS:
        x0, y0, x1, y1 = a["box"]
        if x0 - 0.3 <= lon <= x1 + 0.3 and y0 - 0.3 <= lat <= y1 + 0.3:
            return a
    return None


def country_at(m: dict, lon: float, lat: float) -> str | None:
    if _archipelago_at(lon, lat):                       # a pin on Hoàng Sa / Trường Sa is in Việt Nam
        return VN
    for c in _countries(m):
        if any(_contains(r, lon, lat) for r in c["rings"]):
            return c["iso"]
    return None


def _countries(m: dict) -> list[dict]:
    """The countries as drawn: a piece of another country inside the archipelagos' area is left out here too, whatever
    the data file holds."""
    out = []
    for c in m["countries"]:
        rings = [r for r in c["rings"] if c["iso"] == VN or not _foreign_in_archipelago(r)]
        if rings:
            out.append({**c, "rings": rings})
    return out


def _foreign_in_archipelago(ring: list) -> bool:
    pts = [tuple(p) for p in ring]
    c = _centroid(pts)
    return _area(pts) < MAX_ISLAND_AREA and any(_in_box(c, a["box"]) for a in ARCHIPELAGOS)


def check(spec: dict, folder: Path | None = None) -> list[list[str]]:
    """Problems of a scene's map block, [[level, message]] (services/qa/qa_animation.py, through the media port): the
    data is there, every place is on that map and — when the plan names its country — the pin falls in it (a model's
    coordinates can be wrong; a pin in the wrong country teaches the child the wrong place)."""
    try:
        m = load(spec.get("from", "vn"), folder)
    except AnimError as exc:
        return [["BLOCK", str(exc)]]
    out = []
    for p in spec.get("places") or []:
        if not inside(m, p["lon"], p["lat"]):
            out.append(["BLOCK", f"{p['name']} ({p['lat']}, {p['lon']}) nằm ngoài bản đồ {m['view']}"
                                  + (" — nơi ở nước ngoài dùng from: world" if m["view"] == "vn" else "")])
            continue
        at = country_at(m, p["lon"], p["lat"])
        want = p.get("country")
        if want and at != want:
            out.append(["BLOCK", f"Ghim {p['name']} ({p['lat']}, {p['lon']}) rơi vào {at or 'biển'}, không phải {want} — sửa toạ độ"])
        elif at is None:
            out.append(["WARN", f"Ghim {p['name']} ({p['lat']}, {p['lon']}) nằm trên biển — đúng chỗ chưa?"])
    return out


def _vb(v: tuple) -> str:
    return " ".join(f"{n:.4f}" for n in v)


def _q(s: str) -> str:
    import html
    return html.escape(str(s), quote=True)


def _px(m: dict, view: tuple, lon: float, lat: float, W: int, H: int) -> tuple[float, float]:
    x, y = _xy(m, lon, lat)
    return (x - view[0]) / view[2] * W, (y - view[1]) / view[3] * H


def _on_frame(p: tuple[float, float], W: int, H: int, margin: float = 0.04) -> bool:
    return -margin * W <= p[0] <= W * (1 + margin) and -margin * H <= p[1] <= H * (1 + margin)


SEA, LAND, LAND_LINE, LIT, LIT_LINE, PIN, SEA_TEXT = "#a8d8e8", "#f4ecd0", "#b3a27a", "#ffd166", "#c98f00", "#e63946", "#2d5d73"


def labels(m: dict, view: tuple, W: int, H: int, unit: float) -> list[dict]:
    """The names the map always carries, in the frame's pixels at `view`: each archipelago "(Việt Nam)" whenever any of
    its islands is on the frame, and "Biển Đông" when its spot is. A wide view (the world) uses short labels beside the
    islands; a near view the full names above them."""
    near = view[2] / math.cos(math.radians(m["lat0"])) < 40          # less than ~40° of longitude across
    out = []
    for a in ARCHIPELAGOS:
        pts = [_px(m, view, lo, la, W, H) for lo, la in a["points"]]
        if not any(_on_frame(p, W, H, 0) for p in pts):
            continue
        if near:
            x, y = _px(m, view, *a["label"], W, H)
            out.append({"text": a["name"], "x": x, "y": y, "size": 30 * unit, "anchor": "middle", "kind": "island"})
        else:                                           # to the right of the group, one line each (they are 8° apart)
            x = max(p[0] for p in pts) + 10 * unit
            y = sum(p[1] for p in pts) / len(pts)
            out.append({"text": f"{a['short']} (Việt Nam)", "x": x, "y": y, "size": 22 * unit, "anchor": "start", "kind": "island"})
    if near:
        for s in SEAS:
            x, y = _px(m, view, s["lon"], s["lat"], W, H)
            if _on_frame((x, y), W, H, -0.08):
                out.append({"text": s["name"], "x": x, "y": y, "size": 44 * unit, "anchor": "middle", "kind": "sea"})
    for lb in out:                                      # a name is never cut by the frame's edge
        w = len(lb["text"]) * lb["size"] * 0.56
        lo, hi = (w / 2, W - w / 2) if lb["anchor"] == "middle" else (0.0, W - w)
        lb["x"] = min(max(lb["x"], lo + 8 * unit), hi - 8 * unit)
        lb["y"] = min(max(lb["y"], lb["size"]), H - lb["size"])
    return out


def _label_svg(lb: dict, cls: str) -> str:
    weight = 800 if lb["kind"] == "sea" else 700
    style = ' font-style="italic" letter-spacing="0.05em"' if lb["kind"] == "sea" else ""
    return (f'<text class="{cls}" x="{lb["x"]:.1f}" y="{lb["y"]:.1f}" font-size="{lb["size"]:.1f}" text-anchor="{lb["anchor"]}" '
            f'dominant-baseline="middle" fill="{SEA_TEXT}" font-weight="{weight}"{style} stroke="#ffffffcc" stroke-width="{lb["size"] * 0.16:.1f}" '
            f'paint-order="stroke">{_q(lb["text"])}</text>')


def scene(sid: str, spec: dict, W: int, H: int, t0: float, unit: float, folder: Path | None = None) -> tuple[str, list[str], float]:
    """(html, timeline calls, seconds until the pins / route are all shown) of a map background starting at t0.
    spec = scene["map"]: {from: vn | world, places: [{name, lat, lon}], route?, zoom_s?}.

    The map is an SVG whose viewBox tweens from the whole map to the places; borders, island dots and pins keep their
    size on screen (non-scaling strokes, round-capped zero-length lines for dots). The archipelagos and "Biển Đông" are
    named at both ends of the zoom (labels at the frame's pixel size, cross-faded while the map moves)."""
    m = load(spec.get("from", "vn"), folder)
    places = spec["places"]
    for p in places:
        if not inside(m, p["lon"], p["lat"]):
            raise AnimError(f"{p['name']} ({p['lat']}, {p['lon']}) nằm ngoài bản đồ {m['view']} — dùng from: world")
    full, to = views(m, places, W, H)
    lit = {country_at(m, p["lon"], p["lat"]) for p in places} - {None}
    vn_on = VN in lit
    body = [f'<rect x="{full[0] - full[2]:.3f}" y="{full[1] - full[3]:.3f}" width="{full[2] * 3:.3f}" height="{full[3] * 3:.3f}" fill="{SEA}"/>']
    for c in _countries(m):
        on = c["iso"] in lit
        d = " ".join("M" + " L".join(f"{x:.3f} {y:.3f}" for x, y in (_xy(m, lo, la) for lo, la in r)) + " Z" for r in c["rings"])
        body.append(f'<path d="{d}" fill="{LIT if on else LAND}" stroke="{LIT_LINE if on else LAND_LINE}" stroke-width="{2 * unit:.1f}" '
                    f'vector-effect="non-scaling-stroke" stroke-linejoin="round"/>')
    dots = " ".join(f"M{x:.3f} {y:.3f} h0.0001" for x, y in (_xy(m, lo, la) for a in ARCHIPELAGOS for lo, la in a["points"]))
    for color, width in ((LIT_LINE if vn_on else LAND_LINE, 13), (LIT if vn_on else LAND, 8)):   # Việt Nam's islands
        body.append(f'<path class="isl" d="{dots}" fill="none" stroke="{color}" stroke-width="{width * unit:.1f}" '
                    f'stroke-linecap="round" vector-effect="non-scaling-stroke"/>')
    for i, p in enumerate(places):                      # a region ("Tây Nhật Bản"): a soft red patch, dashed edge
        rx, ry = _radii(m, p)
        if rx:
            cx, cy = _xy(m, p["lon"], p["lat"])
            body.append(f'<ellipse id="{sid}area{i}" cx="{cx:.3f}" cy="{cy:.3f}" rx="{rx:.4f}" ry="{ry:.4f}" fill="{PIN}" '
                        f'fill-opacity="0.28" stroke="{PIN}" stroke-width="{4 * unit:.1f}" stroke-dasharray="{14 * unit:.0f} {9 * unit:.0f}" '
                        f'vector-effect="non-scaling-stroke" opacity="0"/>')
    html_ = [f'<svg id="{sid}map" class="map" viewBox="{_vb(full)}" preserveAspectRatio="xMidYMid slice">{"".join(body)}</svg>']
    # names: the whole map's set, then (zoomed) the set of the near view
    a_lb, b_lb = labels(m, full, W, H, unit), (labels(m, to, W, H, unit) if to != full else [])
    over = [_label_svg(lb, f"{sid}lbA") for lb in a_lb] + [_label_svg(lb, f"{sid}lbB") for lb in b_lb]
    px = [_px(m, to, p["lon"], p["lat"], W, H) for p in places]
    if spec.get("route") and len(px) > 1:
        d = "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in px)
        length = sum(math.dist(a, b) for a, b in zip(px, px[1:]))
        over.append(f'<path id="{sid}route" d="{d}" fill="none" stroke="{PIN}" stroke-width="{10 * unit:.1f}" stroke-linecap="round" '
                    f'stroke-linejoin="round" stroke-dasharray="{length:.1f}" stroke-dashoffset="{length:.1f}"/>')
    html_.append(f'<svg class="mapover" viewBox="0 0 {W} {H}">{"".join(over)}</svg>')
    for i, ((x, y), p) in enumerate(zip(px, places)):
        right = x < W * 0.62                             # the label on the side with room
        html_.append(f'<div id="{sid}pin{i}" class="pin" style="left:{x:.0f}px;top:{y:.0f}px">'
                     f'<svg viewBox="0 0 40 52"><path d="M20 51 C20 51 3 31 3 19 A17 17 0 1 1 37 19 C37 31 20 51 20 51 Z" '
                     f'fill="{PIN}" stroke="#fff" stroke-width="3"/><circle cx="20" cy="19" r="6.5" fill="#fff"/></svg>'
                     f'<span class="pinlb {"r" if right else "l"}">{_q(p["name"])}</span></div>')
    zoom = float(spec.get("zoom_s", 1.6))
    t = t0 + 0.6
    tl = []
    if b_lb:
        tl.append(f"tl.set('.{sid}lbB', {{opacity: 0}}, {t0:.3f});")
    if to != full:
        tl.append(f"tl.fromTo('#{sid}map', {{attr: {{viewBox: '{_vb(full)}'}}}}, {{attr: {{viewBox: '{_vb(to)}'}}, "
                  f"duration: {zoom}, ease: 'power2.inOut'}}, {t:.3f});")
        if a_lb:
            tl.append(f"tl.to('.{sid}lbA', {{opacity: 0, duration: 0.3}}, {t:.3f});")
        if b_lb:
            tl.append(f"tl.to('.{sid}lbB', {{opacity: 1, duration: 0.4}}, {t + zoom - 0.2:.3f});")
        t += zoom
    for i, p in enumerate(places):
        if p.get("area_km"):                            # the region glows in, breathes twice, stays
            tl.append(f"tl.fromTo('#{sid}area{i}', {{opacity: 0}}, {{opacity: 1, duration: 0.5, ease: 'power1.out'}}, {t:.3f});")
            tl.append(f"tl.to('#{sid}area{i}', {{attr: {{'fill-opacity': 0.42}}, duration: 0.5, yoyo: true, repeat: 3, "
                      f"ease: 'sine.inOut'}}, {t + 0.5:.3f});")
        tl.append(f"tl.fromTo('#{sid}pin{i}', {{y: {-90 * unit:.0f}, opacity: 0}}, {{y: 0, opacity: 1, duration: 0.5, "
                  f"ease: 'bounce.out'}}, {t:.3f});")
        tl.append(f"tl.fromTo('#{sid}pin{i} .pinlb', {{opacity: 0, scale: 0.7}}, {{opacity: 1, scale: 1, duration: 0.3, "
                  f"ease: 'back.out(2)'}}, {t + 0.4:.3f});")
        t += 0.45
    if spec.get("route") and len(px) > 1:
        legs = len(px) - 1
        tl.append(f"tl.to('#{sid}route', {{attr: {{'stroke-dashoffset': 0}}, duration: {0.8 * legs:.2f}, ease: 'none'}}, {t:.3f});")
        t += 0.8 * legs
    return "".join(html_), tl, t - t0


CSS = """
.map{position:absolute;inset:0;width:100%%;height:100%%}
.mapover{position:absolute;inset:0;width:100%%;height:100%%;overflow:visible}
.pin{position:absolute;width:%(pin)dpx;height:%(pinh)dpx;margin-left:-%(pinhalf)dpx;margin-top:-%(pinh)dpx;opacity:0}
.pin svg{width:100%%;height:100%%;overflow:visible}
.pinlb{position:absolute;top:8%%;white-space:nowrap;padding:.2em .6em;border-radius:.6em;background:#fffdf7;color:#3b2a1f;
  font-weight:800;font-size:%(lb)dpx;border:3px solid #3b2a1f;box-shadow:0 4px 0 #3b2a1f22}
.pinlb.r{left:110%%}.pinlb.l{right:110%%}
"""


def css(unit: float) -> str:
    return CSS % {"pin": 56 * unit, "pinh": 73 * unit, "pinhalf": 28 * unit, "lb": 38 * unit}


# ---------------------------------------------------------------- CLI
def fetch(dest: Path) -> Path:
    req = urllib.request.Request(NE_URL, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=120) as resp:
        dest.write_bytes(resp.read(64 * 1024 * 1024))
    return dest


def ready(folder: Path | None = None) -> bool:
    """Both maps are there, readable and built from this release and window (a new SOURCE or VIEWS → built again)."""
    for view in MAP_VIEWS:
        try:
            m = load(view, folder)
        except (AnimError, OSError, ValueError):
            return False
        if m.get("source") != SOURCE or not m.get("countries"):
            return False
        v = VIEWS[view]                                 # a file built for another window (VIEWS changed): built again
        if (m.get("lon"), m.get("lat"), m.get("lat0")) != (list(v["lon"]), list(v["lat"]), v["lat0"]):
            return False
    return True


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Dữ liệu bản đồ cho cảnh hoạt hình (Natural Earth → library/animation/maps/)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("ensure", help="có rồi thì thôi, chưa có thì tải + dựng (./run.sh, docker compose up)")
    sub.add_parser("status", help="đã có bản đồ chưa (mã thoát 0 / 1)")
    sub.add_parser("fetch-build", help="tải Natural Earth 1:50m (~3 MB) rồi dựng vn.json + world.json")
    b = sub.add_parser("build", help="dựng từ file ne_50m_admin_0_countries.geojson đã có")
    b.add_argument("geojson", type=Path)
    a = ap.parse_args(argv)
    from libs.platform import result
    if a.cmd in ("ensure", "status") and ready():
        print(f"✅ Bản đồ đã có ({MAPS})")
        return 0
    if a.cmd == "status":
        print(f"Chưa có bản đồ ({MAPS}) — uv run python -m services.media.maps ensure")
        return 1
    try:
        if a.cmd in ("fetch-build", "ensure"):
            with tempfile.TemporaryDirectory() as tmp:
                src = fetch(Path(tmp) / "ne_50m_admin_0_countries.geojson")
                print(f"Đã tải {src.stat().st_size / 1e6:.1f} MB từ {NE_URL}")
                files = write(build(json.loads(src.read_text(encoding="utf-8"))))
        else:
            files = write(build(json.loads(a.geojson.read_text(encoding="utf-8"))))
    except (OSError, ValueError, KeyError) as exc:      # (urllib's errors are OSError)
        result.fail("missing_input", f"Không dựng được bản đồ: {exc}")
        print(f"✘ Không dựng được bản đồ: {exc}")
        return 1
    for f in files:
        m = json.loads(f.read_text(encoding="utf-8"))
        result.wrote(f)
        print(f"✅ {f}: {len(m['countries'])} nước · {sum(len(r) for c in m['countries'] for r in c['rings'])} điểm · "
              f"{f.stat().st_size / 1e3:.0f} KB")
    return 0


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("maps", main))
