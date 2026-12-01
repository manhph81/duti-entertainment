"""The shared puppet kit (docs/ANIMATION-PLAN.md A1): every puppet gets the SAME eyes, brows, mouths, effects and arm
poses, drawn at the places its rig says — only the character's own art (body, head, ears, muzzle…) is hand-made
(library/puppets/<id>/art.svg) or, from A2, drawn by a model. Add a pose here and every character can do it.

  puppet.json "rig":
    "face": {"eyes": [[lx, ly], [rx, ry]], "eye_r": 25, "lid": "#skin around the eyes", "mouth": [x, y], "mouth_scale": 1,
             "cheeks": [[x, y], [x, y]], "temple": [x, y], "head_top": [x, y], …colors}
    "arms": {"shoulders": [[x, y], [x, y]], "chest": [[x, y], [x, y]], "length": 110, "width": 24,
             "color": "#fur", "paw": "#paw"}
  art.svg: <g id="back">…</g> <g id="body">…</g> <g id="head">…</g>  (viewBox 0 0 400 480, feet at y ≈ 465)

Layer order: shadow · back art · arms behind the body · body · arms in front · head (art + eyes + brows + mouth + fx)
· arms over the face (think, cover). Classes: <g class="part part-state"> (services/media/puppet.py switches them).
"""

from __future__ import annotations

import re

EYES = ["open", "blink", "happy", "wide", "angry", "sleepy", "cry", "side", "laugh"]
BROWS = ["sad", "angry", "raised", "doubt"]
MOUTHS = ["closed", "mid", "open", "o", "smile", "frown", "wide", "flat", "ee", "u", "fv"]   # ee / u / fv: speech (services/media/viseme.py)
FX = ["tears", "sweat", "zzz", "anger", "blush", "sparkle", "stuffed"]
POSES_BACK = ["open"]                                    # arms behind the body
POSES_FRONT = ["down", "wave", "point", "hips", "cheer", "shrug"]   # in front of the body (a round hamster hides arms behind it)
POSES_OVER = ["think", "cover"]                           # over the face
ARMS = POSES_FRONT + POSES_BACK + POSES_OVER

EXPRESSIONS = {
    "neutral": {"eyes": "open"},
    "happy": {"eyes": "happy", "mouth": "smile"},
    "surprised": {"eyes": "wide", "brows": "raised", "mouth": "o"},
    "sad": {"eyes": "open", "brows": "sad", "mouth": "frown"},
    "angry": {"eyes": "angry", "brows": "angry", "mouth": "frown", "fx": "anger"},
    "cry": {"eyes": "cry", "brows": "sad", "mouth": "frown", "fx": "tears"},
    "laugh": {"eyes": "laugh", "mouth": "wide", "fx": "blush"},
    "sleepy": {"eyes": "sleepy", "mouth": "flat", "fx": "zzz"},
    "doubt": {"eyes": "side", "brows": "doubt", "mouth": "flat"},
    "nervous": {"eyes": "wide", "brows": "sad", "mouth": "flat", "fx": "sweat"},
    "proud": {"eyes": "happy", "brows": "raised", "mouth": "smile", "fx": "sparkle"},
    "stuffed": {"eyes": "happy", "mouth": "closed", "fx": "stuffed"},     # cheeks full of food (A4: the hamster hook)
}
POSES = {"rest": "down", "wave": "wave", "point": "point", "open": "open", "cheer": "cheer", "shrug": "shrug",
         "hips": "hips", "think": "think", "cover": "cover"}
DEFAULTS = {"eyes": "open", "mouth": "closed", "arms": "down"}


def layers() -> dict[str, list[str]]:
    return {"eyes": list(EYES), "mouth": list(MOUTHS), "arms": list(ARMS), "brows": list(BROWS), "fx": list(FX)}


def _f(v: float) -> str:
    return f"{v:.1f}".rstrip("0").rstrip(".")


def _g(part: str, state: str, inner: str) -> str:
    return f'<g class="{part} {part}-{state}">{inner}</g>'


# ---------------------------------------------------------------- eyes
def eyes(face: dict) -> str:
    (lx, ly), (rx, ry) = face["eyes"]
    r = float(face.get("eye_r", 25))
    c, lid, hi = face.get("eye_color", "#241C18"), face["lid"], face.get("highlight", "#ffffff")
    w = _f(r * 0.3)

    def each(fn) -> str:
        return fn(lx, ly, 1) + fn(rx, ry, -1)            # s: +1 left eye (inner side = +x), −1 right eye

    def ball(x, y, k=1.0, dx=0.0):
        rr = r * k
        return (f'<circle cx="{_f(x)}" cy="{_f(y)}" r="{_f(rr)}" fill="{c}"/>'
                f'<circle cx="{_f(x + rr * 0.36 + dx)}" cy="{_f(y - rr * 0.4)}" r="{_f(rr * 0.32)}" fill="{hi}"/>'
                f'<circle cx="{_f(x - rr * 0.3 + dx)}" cy="{_f(y + rr * 0.4)}" r="{_f(rr * 0.14)}" fill="{hi}" opacity=".8"/>')

    def arc(x, y, up=True, k=1.0):
        a = -0.9 if up else 0.8
        y0 = y + r * (0.25 if up else -0.1)
        return (f'<path d="M{_f(x - r * k)} {_f(y0)} Q{_f(x)} {_f(y + r * a)} {_f(x + r * k)} {_f(y0)}" stroke="{c}" '
                f'stroke-width="{_f(r * (0.34 if k > 1 else 0.3))}" fill="none" stroke-linecap="round"/>')

    def angry(x, y, s):
        inner = x + s * r * 1.45
        outer = x - s * r * 1.45
        return (ball(x, y) + f'<path d="M{_f(outer)} {_f(y - r * 1.6)} L{_f(inner)} {_f(y - r * 1.6)} L{_f(inner)} {_f(y - r * 0.05)} '
                f'L{_f(outer)} {_f(y - r * 0.8)} Z" fill="{lid}"/>'
                f'<path d="M{_f(outer)} {_f(y - r * 0.8)} L{_f(inner)} {_f(y - r * 0.05)}" stroke="{c}" stroke-width="{w}" stroke-linecap="round"/>')

    def sleepy(x, y, s):
        return (f'<path d="M{_f(x - r)} {_f(y)} A{_f(r)} {_f(r)} 0 0 0 {_f(x + r)} {_f(y)} Z" fill="{c}"/>'
                f'<path d="M{_f(x - r * 1.15)} {_f(y)} L{_f(x + r * 1.15)} {_f(y)}" stroke="{c}" stroke-width="{w}" stroke-linecap="round"/>')

    def side(x, y, s):
        return (f'<circle cx="{_f(x)}" cy="{_f(y)}" r="{_f(r)}" fill="{c}"/>'
                f'<circle cx="{_f(x + r * 0.45)}" cy="{_f(y - r * 0.15)}" r="{_f(r * 0.3)}" fill="{hi}"/>'
                f'<rect x="{_f(x - r * 1.3)}" y="{_f(y - r * 1.4)}" width="{_f(r * 2.6)}" height="{_f(r * 0.95)}" fill="{lid}"/>'
                f'<path d="M{_f(x - r * 1.05)} {_f(y - r * 0.45)} L{_f(x + r * 1.05)} {_f(y - r * 0.45)}" stroke="{c}" stroke-width="{w}" stroke-linecap="round"/>')

    def blink(x, y, s):
        return (f'<ellipse cx="{_f(x)}" cy="{_f(y - r * 0.1)}" rx="{_f(r * 1.42)}" ry="{_f(r * 1.38)}" fill="{lid}"/>'
                f'<path d="M{_f(x - r)} {_f(y + r * 0.1)} Q{_f(x)} {_f(y + r * 0.55)} {_f(x + r)} {_f(y + r * 0.1)}" stroke="{c}" '
                f'stroke-width="{w}" fill="none" stroke-linecap="round"/>')

    out = [
        _g("eyes", "open", each(lambda x, y, s: ball(x, y))),
        _g("eyes", "wide", each(lambda x, y, s: ball(x, y, 1.25))),
        _g("eyes", "happy", each(lambda x, y, s: arc(x, y, True))),
        _g("eyes", "laugh", each(lambda x, y, s: arc(x, y + r * 0.1, True, 1.15))),
        _g("eyes", "cry", each(lambda x, y, s: arc(x, y, False))),
        _g("eyes", "angry", each(angry)),
        _g("eyes", "sleepy", each(sleepy)),
        _g("eyes", "side", each(side)),
        _g("eyes", "blink", each(blink)),                 # last: the eyelids cover whatever eyes are shown
    ]
    return "".join(out)


def brows(face: dict) -> str:
    (lx, ly), (rx, ry) = face["eyes"]
    r = float(face.get("eye_r", 25))
    c = face.get("brow_color", "#5E3820")
    by = float(face.get("brow_y", min(ly, ry) - r * 1.55))
    w = _f(max(4.0, r * 0.24))

    def line(x1, y1, x2, y2):
        return f'<path d="M{_f(x1)} {_f(y1)} L{_f(x2)} {_f(y2)}" stroke="{c}" stroke-width="{w}" stroke-linecap="round"/>'

    def curve(x, y, up):
        return (f'<path d="M{_f(x - r * 0.9)} {_f(y)} Q{_f(x)} {_f(y - r * (0.7 if up else 0))} {_f(x + r * 0.9)} {_f(y)}" '
                f'stroke="{c}" stroke-width="{w}" fill="none" stroke-linecap="round"/>')
    sad = line(lx - r * 0.9, by + r * 0.15, lx + r * 0.9, by - r * 0.35) + line(rx + r * 0.9, by + r * 0.15, rx - r * 0.9, by - r * 0.35)
    angry = line(lx - r * 0.9, by - r * 0.3, lx + r * 0.9, by + r * 0.35) + line(rx + r * 0.9, by - r * 0.3, rx - r * 0.9, by + r * 0.35)
    raised = curve(lx, by - r * 0.35, True) + curve(rx, by - r * 0.35, True)
    doubt = curve(lx, by - r * 0.45, True) + line(rx - r * 0.9, by + r * 0.05, rx + r * 0.9, by + r * 0.05)
    return _g("brows", "sad", sad) + _g("brows", "angry", angry) + _g("brows", "raised", raised) + _g("brows", "doubt", doubt)


# ---------------------------------------------------------------- mouth
def mouths(face: dict) -> str:
    mx, my = face["mouth"]
    s = float(face.get("mouth_scale", 1))
    dark, line, tongue = face.get("mouth_color", "#5A2A22"), face.get("line_color", "#6B3B2A"), face.get("tongue", "#F08A94")
    w = _f(4.5 * s)

    def P(*pts) -> str:
        return " ".join(_f(v) for v in pts)
    closed = (f'<path d="M{P(mx - 17 * s, my)} Q{P(mx - 8.5 * s, my + 9 * s, mx, my)} Q{P(mx + 8.5 * s, my + 9 * s, mx + 17 * s, my)}" '
              f'stroke="{line}" stroke-width="{w}" fill="none" stroke-linecap="round"/>')
    mid = f'<ellipse cx="{_f(mx)}" cy="{_f(my + 7 * s)}" rx="{_f(11 * s)}" ry="{_f(7 * s)}" fill="{dark}"/>'
    opn = (f'<ellipse cx="{_f(mx)}" cy="{_f(my + 12 * s)}" rx="{_f(17 * s)}" ry="{_f(15 * s)}" fill="{dark}"/>'
           f'<rect x="{_f(mx - 7 * s)}" y="{_f(my - 3 * s)}" width="{_f(14 * s)}" height="{_f(8 * s)}" rx="{_f(2 * s)}" fill="#fff"/>'
           f'<ellipse cx="{_f(mx)}" cy="{_f(my + 21 * s)}" rx="{_f(10 * s)}" ry="{_f(5 * s)}" fill="{tongue}"/>')
    o = f'<ellipse cx="{_f(mx)}" cy="{_f(my + 8 * s)}" rx="{_f(9 * s)}" ry="{_f(11 * s)}" fill="{dark}"/>'
    smile = (f'<path d="M{P(mx - 21 * s, my)} Q{P(mx, my + 24 * s, mx + 21 * s, my)}" stroke="{line}" stroke-width="{w}" '
             f'fill="none" stroke-linecap="round"/>')
    frown = (f'<path d="M{P(mx - 15 * s, my + 13 * s)} Q{P(mx, my - 1 * s, mx + 15 * s, my + 13 * s)}" stroke="{line}" '
             f'stroke-width="{w}" fill="none" stroke-linecap="round"/>')
    wide = (f'<path d="M{P(mx - 25 * s, my)} Q{P(mx, my + 44 * s, mx + 25 * s, my)} Z" fill="{dark}"/>'
            f'<ellipse cx="{_f(mx)}" cy="{_f(my + 19 * s)}" rx="{_f(11 * s)}" ry="{_f(6 * s)}" fill="{tongue}"/>')
    flat = f'<path d="M{P(mx - 13 * s, my + 7 * s)} L{P(mx + 13 * s, my + 4 * s)}" stroke="{line}" stroke-width="{w}" stroke-linecap="round"/>'
    # speech shapes (A8, services/media/viseme.py): e/ê/i spread with the top teeth · u pursed · ph/v lower lip under the teeth
    ee = (f'<ellipse cx="{_f(mx)}" cy="{_f(my + 6 * s)}" rx="{_f(16 * s)}" ry="{_f(6.5 * s)}" fill="{dark}"/>'
          f'<rect x="{_f(mx - 11 * s)}" y="{_f(my + 0.5 * s)}" width="{_f(22 * s)}" height="{_f(4.5 * s)}" rx="{_f(2 * s)}" fill="#fff"/>')
    u = (f'<ellipse cx="{_f(mx)}" cy="{_f(my + 7 * s)}" rx="{_f(9 * s)}" ry="{_f(9.5 * s)}" fill="none" stroke="{line}" '
         f'stroke-width="{_f(3.5 * s)}"/><ellipse cx="{_f(mx)}" cy="{_f(my + 7 * s)}" rx="{_f(5 * s)}" ry="{_f(6 * s)}" fill="{dark}"/>')
    fv = (f'<ellipse cx="{_f(mx)}" cy="{_f(my + 5 * s)}" rx="{_f(13 * s)}" ry="{_f(5 * s)}" fill="{dark}"/>'
          f'<rect x="{_f(mx - 9 * s)}" y="{_f(my + 0.5 * s)}" width="{_f(18 * s)}" height="{_f(5 * s)}" rx="{_f(2 * s)}" fill="#fff"/>'
          f'<path d="M{P(mx - 13 * s, my + 8 * s)} Q{P(mx, my + 12 * s, mx + 13 * s, my + 8 * s)}" stroke="{line}" '
          f'stroke-width="{w}" fill="none" stroke-linecap="round"/>')
    return "".join(_g("mouth", k, v) for k, v in
                   (("closed", closed), ("mid", mid), ("open", opn), ("o", o), ("smile", smile), ("frown", frown), ("wide", wide),
                    ("flat", flat), ("ee", ee), ("u", u), ("fv", fv)))


# ---------------------------------------------------------------- effects
def effects(face: dict) -> str:
    (lx, ly), (rx, ry) = face["eyes"]
    r = float(face.get("eye_r", 25))
    (cl, cy_l), (cr, cy_r) = face.get("cheeks", [[lx - r * 1.4, ly + r * 1.9], [rx + r * 1.4, ry + r * 1.9]])
    tx, ty = face.get("temple", [rx + r * 2.6, ry - r * 2])
    hx, hy = face.get("head_top", [rx + r * 2, ry - r * 4])

    def drop(x, y, k=1.0, color="#7FC4F0"):
        return (f'<path d="M{_f(x)} {_f(y - 14 * k)} Q{_f(x + 10 * k)} {_f(y + 2 * k)} {_f(x)} {_f(y + 8 * k)} '
                f'Q{_f(x - 10 * k)} {_f(y + 2 * k)} {_f(x)} {_f(y - 14 * k)} Z" fill="{color}" stroke="#4A9BD1" stroke-width="2"/>')
    tears = "".join(drop(x, y + r * 1.5, 1.1) + f'<path d="M{_f(x)} {_f(y + r * 0.6)} L{_f(x)} {_f(y + r * 1.2)}" stroke="#7FC4F0" '
                    f'stroke-width="{_f(r * 0.28)}" stroke-linecap="round" opacity=".9"/>' for x, y in ((lx, ly), (rx, ry)))
    sweat = drop(tx, ty, 1.3)
    zzz = (f'<g fill="#5B8DB8" font-weight="800" font-family="Be Vietnam Pro, sans-serif">'
           f'<text x="{_f(hx)}" y="{_f(hy)}" font-size="34">z</text><text x="{_f(hx + 26)}" y="{_f(hy - 30)}" font-size="46">Z</text>'
           f'<text x="{_f(hx + 64)}" y="{_f(hy - 70)}" font-size="30">z</text></g>')
    anger = (f'<g stroke="#E63946" stroke-width="6" stroke-linecap="round" fill="none">'
             f'<path d="M{_f(tx - 14)} {_f(ty - 4)} Q{_f(tx - 4)} {_f(ty - 4)} {_f(tx - 4)} {_f(ty - 14)}"/>'
             f'<path d="M{_f(tx + 14)} {_f(ty - 4)} Q{_f(tx + 4)} {_f(ty - 4)} {_f(tx + 4)} {_f(ty - 14)}"/>'
             f'<path d="M{_f(tx - 14)} {_f(ty + 6)} Q{_f(tx - 4)} {_f(ty + 6)} {_f(tx - 4)} {_f(ty + 16)}"/>'
             f'<path d="M{_f(tx + 14)} {_f(ty + 6)} Q{_f(tx + 4)} {_f(ty + 6)} {_f(tx + 4)} {_f(ty + 16)}"/></g>')
    blush = "".join(f'<ellipse cx="{_f(x)}" cy="{_f(y)}" rx="{_f(r * 1.05)}" ry="{_f(r * 0.6)}" fill="#F27E8C" opacity=".55"/>'
                    f'<path d="M{_f(x - r * 0.5)} {_f(y - r * 0.15)} l{_f(r * 0.2)} {_f(r * 0.3)} M{_f(x)} {_f(y - r * 0.15)} '
                    f'l{_f(r * 0.2)} {_f(r * 0.3)} M{_f(x + r * 0.5)} {_f(y - r * 0.15)} l{_f(r * 0.2)} {_f(r * 0.3)}" '
                    f'stroke="#E05A6E" stroke-width="3" stroke-linecap="round"/>' for x, y in ((cl, cy_l), (cr, cy_r)))

    def star(x, y, k):
        return (f'<path d="M{_f(x)} {_f(y - 18 * k)} Q{_f(x + 3 * k)} {_f(y - 3 * k)} {_f(x + 18 * k)} {_f(y)} '
                f'Q{_f(x + 3 * k)} {_f(y + 3 * k)} {_f(x)} {_f(y + 18 * k)} Q{_f(x - 3 * k)} {_f(y + 3 * k)} {_f(x - 18 * k)} {_f(y)} '
                f'Q{_f(x - 3 * k)} {_f(y - 3 * k)} {_f(x)} {_f(y - 18 * k)} Z" fill="#F2B640"/>')
    sparkle = star(hx, hy + 20, 1.2) + star(hx + 46, hy - 16, 0.7)
    puff = face.get("cheek_color", face["lid"])            # two full cheek pouches bulging out past the face
    stuffed = "".join(f'<ellipse cx="{_f(x)}" cy="{_f(y + r * 0.2)}" rx="{_f(r * 2.5)}" ry="{_f(r * 1.75)}" fill="{puff}" '
                      f'stroke="#000" stroke-opacity=".14" stroke-width="3"/>'
                      f'<ellipse cx="{_f(x + d * r * 0.5)}" cy="{_f(y - r * 0.35)}" rx="{_f(r * 0.6)}" ry="{_f(r * 0.32)}" fill="#fff" opacity=".45"/>'
                      f'<ellipse cx="{_f(x - d * r * 0.2)}" cy="{_f(y + r * 0.45)}" rx="{_f(r * 0.95)}" ry="{_f(r * 0.5)}" fill="#F27E8C" opacity=".35"/>'
                      for x, y, d in ((cl - r * 0.9, cy_l + r * 0.3, -1), (cr + r * 0.9, cy_r + r * 0.3, 1)))
    return "".join(_g("fx", k, v) for k, v in
                   (("tears", tears), ("sweat", sweat), ("zzz", zzz), ("anger", anger), ("blush", blush), ("sparkle", sparkle),
                    ("stuffed", stuffed)))


# ---------------------------------------------------------------- arms
def arms(rig: dict, face: dict) -> dict[str, str]:
    """→ {"back": svg, "front": svg, "over": svg}: every arm pose, grouped by where it is drawn."""
    a = rig
    (slx, sly), (srx, sry) = a["shoulders"]
    (clx, cly), (crx, cry) = a.get("chest", [[slx + 30, sly + 14], [srx - 30, sry + 14]])
    L, W = float(a.get("length", 110)), float(a.get("width", 24))
    col, paw, edge = a["color"], a.get("paw", a["color"]), a.get("outline")   # outline: white fur on a white body
    pr = W * 0.66
    mx, my = face["mouth"]
    ms = float(face.get("mouth_scale", 1))

    def limb(x0, y0, x1, y1, x2=None, y2=None):       # shoulder → (elbow →) hand, rounded stroke
        if x2 is None:
            qx, qy = (x0 + x1) / 2, (y0 + y1) / 2 + W * 0.4
            d = f"M{_f(x0)} {_f(y0)} Q{_f(qx)} {_f(qy)} {_f(x1)} {_f(y1)}"
        else:
            d = f"M{_f(x0)} {_f(y0)} Q{_f(x1)} {_f(y1)} {_f(x2)} {_f(y2)}"
        under = (f'<path d="{d}" stroke="{edge}" stroke-width="{_f(W + 6)}" stroke-linecap="round" fill="none"/>' if edge else "")
        return under + f'<path d="{d}" stroke="{col}" stroke-width="{_f(W)}" stroke-linecap="round" fill="none"/>'

    def hand(x, y, k=1.0, fingers=False, up=True):
        out = f'<circle cx="{_f(x)}" cy="{_f(y)}" r="{_f(pr * k)}" fill="{paw}"/>'
        if fingers:
            dy = -1 if up else 1
            out += (f'<path d="M{_f(x - pr * 0.6)} {_f(y + dy * pr * 0.75)} l{_f(-pr * 0.15)} {_f(dy * pr * 0.55)} '
                    f'M{_f(x)} {_f(y + dy * pr * 0.9)} l0 {_f(dy * pr * 0.6)} M{_f(x + pr * 0.6)} {_f(y + dy * pr * 0.75)} '
                    f'l{_f(pr * 0.15)} {_f(dy * pr * 0.55)}" stroke="{paw}" stroke-width="{_f(pr * 0.35)}" stroke-linecap="round"/>')
        return out

    rest_l = limb(slx, sly, clx, cly) + hand(clx, cly)
    rest_r = limb(srx, sry, crx, cry) + hand(crx, cry)
    poses = {
        "down": rest_l + rest_r,
        "wave": rest_l + limb(srx, sry, srx + L * 0.55, sry - L * 0.2, srx + L * 0.42, sry - L * 0.95)
                + hand(srx + L * 0.42, sry - L * 0.95, 1.1, True),
        "point": rest_l + limb(srx, sry, srx + L * 0.95, sry - L * 0.3) + hand(srx + L * 0.95, sry - L * 0.3)
                 + f'<path d="M{_f(srx + L * 0.95)} {_f(sry - L * 0.3)} l{_f(pr * 1.6)} {_f(-pr * 0.6)}" stroke="{paw}" '
                   f'stroke-width="{_f(pr * 0.6)}" stroke-linecap="round"/>',
        "hips": limb(slx, sly, slx - L * 0.55, sly + L * 0.35, slx - L * 0.05, sly + L * 0.75) + hand(slx - L * 0.05, sly + L * 0.75, 0.9)
                + limb(srx, sry, srx + L * 0.55, sry + L * 0.35, srx + L * 0.05, sry + L * 0.75) + hand(srx + L * 0.05, sry + L * 0.75, 0.9),
        "open": limb(slx, sly, slx - L * 0.95, sly - L * 0.35) + hand(slx - L * 0.95, sly - L * 0.35)
                + limb(srx, sry, srx + L * 0.95, sry - L * 0.35) + hand(srx + L * 0.95, sry - L * 0.35),
        "cheer": limb(slx, sly, slx - L * 0.55, sly - L * 0.35, slx - L * 0.42, sly - L * 1.05) + hand(slx - L * 0.42, sly - L * 1.05, 1.1, True)
                 + limb(srx, sry, srx + L * 0.55, sry - L * 0.35, srx + L * 0.42, sry - L * 1.05) + hand(srx + L * 0.42, sry - L * 1.05, 1.1, True),
        "shrug": limb(slx, sly, slx - L * 0.7, sly + L * 0.1, slx - L * 0.85, sly - L * 0.4) + hand(slx - L * 0.85, sly - L * 0.4, 1, True)
                 + limb(srx, sry, srx + L * 0.7, sry + L * 0.1, srx + L * 0.85, sry - L * 0.4) + hand(srx + L * 0.85, sry - L * 0.4, 1, True),
        "think": rest_l + limb(srx, sry, srx - L * 0.05, sry + L * 0.45, mx + 22 * ms, my + 24 * ms) + hand(mx + 22 * ms, my + 24 * ms, 1.05),
        "cover": limb(slx, sly, slx + L * 0.1, sly + L * 0.4, mx - 13 * ms, my + 10 * ms) + hand(mx - 13 * ms, my + 10 * ms, 1.1)
                 + limb(srx, sry, srx - L * 0.1, sry + L * 0.4, mx + 13 * ms, my + 10 * ms) + hand(mx + 13 * ms, my + 10 * ms, 1.1),
    }
    return {
        "back": "".join(_g("arms", k, poses[k]) for k in POSES_BACK),
        "front": "".join(_g("arms", k, poses[k]) for k in POSES_FRONT),
        "over": "".join(_g("arms", k, poses[k]) for k in POSES_OVER),
    }


# ---------------------------------------------------------------- whole puppet
ART_RE = {k: re.compile(rf'<g id="{k}"[^>]*>(.*?)</g>\s*<!--\s*/{k}\s*-->', re.S) for k in ("back", "body", "head")}


def art_parts(art_svg: str) -> dict[str, str]:
    """art.svg → its three groups. Each group ends with an <!-- /back --> / <!-- /body --> / <!-- /head --> marker so
    nested <g> inside the art are fine."""
    out = {}
    for k, rx in ART_RE.items():
        m = rx.search(art_svg)
        out[k] = m.group(1) if m else ""
    if not out["body"] or not out["head"]:
        raise ValueError("art.svg cần <g id=\"body\"> … </g><!-- /body --> và <g id=\"head\"> … </g><!-- /head -->")
    return out


def build_svg(pid: str, meta: dict, art_svg: str) -> str:
    rig = meta["rig"]
    face, arm = rig["face"], rig["arms"]
    art = art_parts(art_svg)
    a = arms(arm, face)
    vb = meta.get("view_box", [400, 480])
    sx, sy = rig.get("shadow", [vb[0] / 2, vb[1] - 10])
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {_f(vb[0])} {_f(vb[1])}" class="puppet" data-puppet="{pid}">'
            f'<ellipse cx="{_f(sx)}" cy="{_f(sy)}" rx="{_f(vb[0] * 0.32)}" ry="9" fill="#3b2a1f" opacity=".16"/>'
            f'<g class="breath">{art["back"]}{a["back"]}{art["body"]}{a["front"]}'
            f'<g class="head">{art["head"]}{eyes(face)}{brows(face)}{mouths(face)}{effects(face)}</g>{a["over"]}</g></svg>')
