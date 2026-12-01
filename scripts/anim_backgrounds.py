"""Draws the 5 square puppet backgrounds (1920x1920) → library/animation/backgrounds/<id>.svg.

Square so one file serves both formats (CSS object-fit: cover):
  9:16 (1080x1920) shows the centre column x 420..1500, full height;
  16:9 (1920x1080) shows the full width, band y 640..1720 (services/media/puppet.py: object-position 50% 76%).
Main wall decor stays in y 700..1340, x 420..1500; the sides are for 16:9 only.
  python3 scripts/anim_backgrounds.py library/animation/backgrounds
The ground line sits at y ≈ 1400 so characters standing at 80 % of the frame are on the floor in both.
"""
import random
import sys
from pathlib import Path

OUT = Path(sys.argv[1])
HEAD = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1920 1920" preserveAspectRatio="xMidYMax slice">\n'


def save(name, note, body):
    (OUT / f"{name}.svg").write_text(HEAD + f"  <!-- {note} -->\n" + body + "</svg>\n", encoding="utf-8")


def books(x0, x1, y, rnd, colors, hmin=70, hmax=118):
    out, x = [], x0
    while x < x1 - 30:
        w = rnd.randint(22, 38)
        h = rnd.randint(hmin, hmax)
        c = rnd.choice(colors)
        if rnd.random() < 0.08 and x < x1 - 120:      # a leaning book now and then
            out.append(f'<rect x="{x}" y="{y - h}" width="{w}" height="{h}" fill="{c}" transform="rotate(-12 {x} {y})"/>')
            x += w + 26
            continue
        out.append(f'<rect x="{x}" y="{y - h}" width="{w}" height="{h}" fill="{c}"/>')
        out.append(f'<rect x="{x}" y="{y - h + 14}" width="{w}" height="6" fill="#ffffff" opacity=".35"/>')
        x += w + rnd.randint(2, 6)
    return "".join(out)


# ---------------------------------------------------------------- room
def room():
    b = ['<rect width="1920" height="1920" fill="#F4EADA"/>',
         '<rect width="1920" height="70" fill="#E7D8C0"/>',
         '<g fill="#EFE2CC">' + "".join(f'<rect x="{x}" y="70" width="44" height="1290"/>' for x in range(150, 1920, 330)) + '</g>',
         '<g transform="translate(0 240)">',          # wall decor in y 600..1100: seen by both 9:16 and 16:9
         # window (centre right)
         '<rect x="1040" y="380" width="400" height="460" rx="16" fill="#8B6A4E"/>',
         '<rect x="1062" y="402" width="356" height="416" rx="8" fill="#BFE3F0"/>',
         '<circle cx="1330" cy="490" r="44" fill="#FFF3C4"/>',
         '<path d="M1062 740 Q1160 670 1250 730 Q1340 670 1418 730 L1418 818 L1062 818 Z" fill="#9CCB8A"/>',
         '<rect x="1235" y="402" width="12" height="416" fill="#8B6A4E"/><rect x="1062" y="604" width="356" height="12" fill="#8B6A4E"/>',
         '<path d="M1020 360 L1460 360" stroke="#6E4326" stroke-width="10" stroke-linecap="round"/>',
         '<path d="M1030 366 Q1000 600 1040 860 L1080 860 Q1060 600 1090 366 Z M1450 366 Q1480 600 1440 860 L1400 860 Q1420 600 1390 366 Z" fill="#E36B4F"/>',
         # shelf with books (centre left)
         '<rect x="480" y="640" width="440" height="20" rx="5" fill="#8B6A4E"/>',
         books(500, 760, 640, random.Random(1), ["#D9604C", "#F2B640", "#5B8DB8", "#7CB37A", "#B07AA1"]),
         '<circle cx="840" cy="606" r="34" fill="#F2B640"/><circle cx="840" cy="606" r="14" fill="#6E4326"/>',
         # picture frames (seen only in 16:9 and the top of 9:16)
         '<rect x="160" y="520" width="220" height="170" rx="10" fill="#8B6A4E"/><rect x="176" y="536" width="188" height="138" fill="#FCE3B0"/>',
         '<path d="M176 674 L250 590 L300 640 L330 610 L364 674 Z" fill="#7CB37A"/>',
         '<rect x="1580" y="500" width="190" height="230" rx="10" fill="#8B6A4E"/><rect x="1596" y="516" width="158" height="198" fill="#D8E9F2"/>',
         '<circle cx="1675" cy="600" r="44" fill="#F2B640"/>',
         '</g>',
         # hanging lamp
         '<path d="M700 70 L700 420" stroke="#6E4326" stroke-width="6"/>',
         '<path d="M620 510 Q700 390 780 510 Z" fill="#E36B4F"/><ellipse cx="700" cy="512" rx="28" ry="10" fill="#FFE9A8"/>',
         # bunting along the ceiling (the top of 9:16)
         '<path d="M0 150 Q480 260 960 150 Q1440 260 1920 150" stroke="#8B6A4E" stroke-width="4" fill="none"/>',
         '<g>' + "".join(f'<path d="M{x} {150 + 110 * (1 - ((x % 960) / 480 - 1) ** 2):.0f} l28 0 l-14 44 Z" fill="{c}"/>'
                         for x, c in zip(range(60, 1900, 120), ["#D9604C", "#F2B640", "#5B8DB8", "#7CB37A"] * 4)) + '</g>',
         # skirting + floor
         '<rect y="1360" width="1920" height="44" fill="#D7C2A2"/>',
         '<rect y="1404" width="1920" height="516" fill="#C9A27A"/>',
         '<g stroke="#B38B62" stroke-width="6">' + "".join(f'<path d="M0 {y} L1920 {y}"/>' for y in (1500, 1620, 1770)) +
         '<path d="M300 1404 L280 1500 M900 1404 L880 1500 M1500 1404 L1480 1500 M620 1500 L600 1620 M1240 1500 L1220 1620 '
         'M1780 1500 L1760 1620 M380 1620 L350 1770 M1000 1620 L970 1770 M1620 1620 L1590 1770 M760 1770 L730 1920 M1380 1770 L1350 1920"/></g>',
         '<ellipse cx="960" cy="1620" rx="640" ry="120" fill="#E9B96E" opacity=".75"/>',
         '<ellipse cx="960" cy="1620" rx="540" ry="84" fill="none" stroke="#F6D79B" stroke-width="12" opacity=".9"/>',
         # sofa (left, 16:9 only) and plant (right edge of 9:16 column)
         '<rect x="60" y="1150" width="330" height="200" rx="40" fill="#5B8DB8"/><rect x="40" y="1230" width="370" height="150" rx="40" fill="#4A79A3"/>',
         '<rect x="70" y="1370" width="24" height="40" fill="#6E4326"/><rect x="356" y="1370" width="24" height="40" fill="#6E4326"/>',
         '<rect x="1360" y="1230" width="120" height="140" rx="18" fill="#D9604C"/>',
         '<path d="M1420 1230 Q1360 1100 1380 990 Q1435 1100 1420 1230 M1420 1230 Q1490 1120 1525 1040 Q1500 1150 1420 1230 '
         'M1420 1230 Q1405 1130 1450 1030" fill="#7CB37A"/>',
         '<rect x="1600" y="1180" width="230" height="22" rx="6" fill="#8B6A4E"/><rect x="1620" y="1200" width="20" height="200" fill="#8B6A4E"/>'
         '<rect x="1790" y="1200" width="20" height="200" fill="#8B6A4E"/><rect x="1650" y="1110" width="60" height="70" rx="8" fill="#F2B640"/>']
    save("room", "căn phòng ấm — tường kem, cửa sổ, kệ sách, đèn treo, sàn gỗ, thảm", "\n".join("  " + x for x in b) + "\n")


# ---------------------------------------------------------------- burrow (hang)
def burrow():
    rnd = random.Random(2)
    b = ['<rect width="1920" height="1920" fill="#6B4A33"/>',
         # earth layers
         '<path d="M0 0 H1920 V420 Q1500 470 960 430 Q420 390 0 450 Z" fill="#5A3D2A"/>',
         '<g fill="#7A563C" opacity=".55">' + "".join(
             f'<ellipse cx="{rnd.randint(0, 1920)}" cy="{rnd.randint(80, 1300)}" rx="{rnd.randint(14, 40)}" ry="{rnd.randint(8, 22)}"/>'
             for _ in range(70)) + '</g>',
         # the round chamber
         '<ellipse cx="960" cy="1080" rx="1060" ry="760" fill="#C89A6A"/>',
         '<ellipse cx="960" cy="1100" rx="980" ry="690" fill="#D9AE7E"/>',
         # roots hanging from the ceiling
         '<g stroke="#5A3D2A" stroke-width="12" fill="none" stroke-linecap="round">'
         '<path d="M700 330 Q690 420 720 480 Q740 520 726 560"/><path d="M1180 320 Q1200 410 1170 470"/>'
         '<path d="M960 320 Q950 380 980 430 M980 430 Q1000 470 990 510"/><path d="M450 420 Q470 500 440 560"/>'
         '<path d="M1480 400 Q1450 480 1490 540"/></g>',
         # little lamp (a glowing mushroom) and shelf in the wall
         '<path d="M560 860 Q640 760 720 860 Z" fill="#F2B640"/><rect x="626" y="860" width="28" height="70" rx="10" fill="#F4E3C3"/>',
         '<circle cx="640" cy="840" r="160" fill="#FFE9A8" opacity=".18"/>',
         '<path d="M1160 760 Q1300 700 1440 760 L1440 900 L1160 900 Z" fill="#9C7048"/>',
         '<rect x="1160" y="880" width="280" height="20" rx="6" fill="#6E4326"/>',
         '<g fill="#F2B640"><ellipse cx="1210" cy="866" rx="16" ry="12"/><ellipse cx="1244" cy="868" rx="16" ry="12"/>'
         '<ellipse cx="1226" cy="848" rx="16" ry="12"/></g>',
         '<path d="M1300 880 L1300 820 Q1300 800 1320 800 L1380 800 Q1400 800 1400 820 L1400 880 Z" fill="#7A4A2B"/>',
         '<ellipse cx="1350" cy="808" rx="40" ry="10" fill="#5E3820"/>',
         # tunnel opening on the left (16:9) and the right
         '<ellipse cx="160" cy="1220" rx="150" ry="190" fill="#4A3122"/><ellipse cx="170" cy="1240" rx="110" ry="150" fill="#2E1E14"/>',
         '<ellipse cx="1770" cy="1200" rx="140" ry="180" fill="#4A3122"/><ellipse cx="1760" cy="1220" rx="100" ry="140" fill="#2E1E14"/>',
         # floor: packed earth, a bed of straw, seed piles
         '<path d="M0 1400 Q960 1340 1920 1400 V1920 H0 Z" fill="#A87A4E"/>',
         '<path d="M0 1520 Q960 1470 1920 1520" stroke="#946A42" stroke-width="8" fill="none"/>',
         '<path d="M0 1700 Q960 1650 1920 1700" stroke="#946A42" stroke-width="8" fill="none"/>',
         '<ellipse cx="470" cy="1430" rx="230" ry="60" fill="#E8C66A"/>',
         '<g stroke="#C9A443" stroke-width="5" stroke-linecap="round">' + "".join(
             f'<path d="M{x} {1420 + rnd.randint(-20, 20)} l{rnd.randint(-30, 30)} {rnd.randint(-24, -8)}"/>' for x in range(280, 660, 22)) + '</g>',
         '<g fill="#F2B640">' + "".join(f'<ellipse cx="{1380 + dx}" cy="{1440 - dy}" rx="18" ry="13"/>'
                                        for dx, dy in ((0, 0), (36, 0), (72, 0), (18, 22), (54, 22), (36, 44))) + '</g>',
         '<g fill="#8BC34A">' + '<path d="M1500 1430 Q1520 1380 1560 1370 Q1540 1410 1500 1430 Z"/>' + '</g>']
    save("burrow", "hang đất ấm — vòm đất, rễ cây, nấm phát sáng, kệ hạt, đường hầm, ổ rơm", "\n".join("  " + x for x in b) + "\n")


# ---------------------------------------------------------------- library (thư viện)
def library():
    rnd = random.Random(3)
    colors = ["#B5473A", "#2F5D7C", "#3E7A55", "#C9952F", "#6B4E8A", "#8A5A3C", "#D07A4A"]
    b = ['<rect width="1920" height="1920" fill="#E9DCC6"/>',
         '<rect width="1920" height="90" fill="#7A5438"/>']
    # tall bookcases covering the wall, with an arched window in the middle
    for x0 in (0, 560, 1360):
        w = 560 if x0 != 560 else 0
        if not w:
            continue
        b.append(f'<rect x="{x0}" y="90" width="{w}" height="1310" fill="#8A5E3C"/>')
        for k, y in enumerate(range(300, 1400, 210)):
            b.append(f'<rect x="{x0 + 24}" y="{y - 186}" width="{w - 48}" height="186" fill="#5E3E27"/>')
            b.append(books(x0 + 36, x0 + w - 36, y, rnd, colors, 110, 170))
            b.append(f'<rect x="{x0}" y="{y}" width="{w}" height="24" fill="#A87449"/>')
    b += ['<rect x="560" y="90" width="800" height="1310" fill="#E2D2B6"/>',
          '<path d="M700 1000 L700 520 Q960 260 1220 520 L1220 1000 Z" fill="#7A5438"/>',
          '<path d="M730 980 L730 530 Q960 300 1190 530 L1190 980 Z" fill="#CFE6EE"/>',
          '<path d="M960 340 V980 M730 640 H1190 M730 810 H1190" stroke="#7A5438" stroke-width="14"/>',
          '<circle cx="1080" cy="470" r="40" fill="#FFF6D6" opacity=".9"/>',
          '<path d="M730 980 L960 1400 L1190 980 Z" fill="#FFF6D6" opacity=".18"/>',
          # reading desk with a lamp and an open book in the centre
          '<rect x="640" y="1160" width="640" height="40" rx="10" fill="#7A5438"/>',
          '<rect x="680" y="1200" width="40" height="210" fill="#5E3E27"/><rect x="1200" y="1200" width="40" height="210" fill="#5E3E27"/>',
          '<path d="M780 1160 Q840 1120 900 1150 Q960 1120 1020 1160 Z" fill="#FBF6EA"/>',
          '<path d="M900 1150 V1160" stroke="#C8B89A" stroke-width="4"/>',
          '<rect x="1110" y="1050" width="12" height="110" fill="#3E5F4A"/>',
          '<path d="M1060 1060 Q1116 990 1172 1060 Z" fill="#3E7A55"/><ellipse cx="1116" cy="1062" rx="56" ry="10" fill="#FFE9A8"/>',
          '<circle cx="1116" cy="1110" r="150" fill="#FFE9A8" opacity=".14"/>',
          '<g fill="#B5473A"><rect x="1150" y="1120" width="80" height="20" rx="3"/><rect x="1158" y="1100" width="66" height="20" rx="3" fill="#2F5D7C"/></g>',
          # ladder leaning on the left case
          '<g stroke="#C98A4B" stroke-width="16" stroke-linecap="round"><path d="M420 1400 L520 300"/><path d="M520 1400 L610 300"/></g>',
          '<g stroke="#C98A4B" stroke-width="10">' + "".join(
              f'<path d="M{420 + (1400 - y) * 100 / 1100:.0f} {y} L{520 + (1400 - y) * 90 / 1100:.0f} {y}"/>' for y in range(1300, 320, -120)) + '</g>',
          # floor: checked tiles + a long rug
          '<rect y="1400" width="1920" height="520" fill="#B98A5E"/>',
          '<g fill="#A97C52">' + "".join(f'<rect x="{x}" y="{y}" width="120" height="104"/>'
                                          for i, y in enumerate(range(1400, 1920, 104)) for x in range((i % 2) * 120, 1920, 240)) + '</g>',
          '<rect x="420" y="1500" width="1080" height="360" rx="20" fill="#A3423A"/>',
          '<rect x="450" y="1526" width="1020" height="308" rx="14" fill="none" stroke="#E2B05A" stroke-width="10"/>']
    save("library", "thư viện — tủ sách cao, cửa sổ vòm, bàn đọc có đèn, thang gỗ, thảm đỏ", "\n".join("  " + x for x in b) + "\n")


# ---------------------------------------------------------------- park (công viên)
def tree(x, y, s, leaf="#6DB36A", leaf2="#57A057"):
    return (f'<rect x="{x - 18 * s:.0f}" y="{y - 260 * s:.0f}" width="{36 * s:.0f}" height="{260 * s:.0f}" rx="{10 * s:.0f}" fill="#8A5E3C"/>'
            f'<circle cx="{x:.0f}" cy="{y - 330 * s:.0f}" r="{150 * s:.0f}" fill="{leaf2}"/>'
            f'<circle cx="{x - 90 * s:.0f}" cy="{y - 270 * s:.0f}" r="{100 * s:.0f}" fill="{leaf}"/>'
            f'<circle cx="{x + 95 * s:.0f}" cy="{y - 280 * s:.0f}" r="{105 * s:.0f}" fill="{leaf}"/>'
            f'<circle cx="{x + 10 * s:.0f}" cy="{y - 410 * s:.0f}" r="{110 * s:.0f}" fill="{leaf}"/>')


def park():
    rnd = random.Random(4)
    b = ['<defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#8FD0F0"/>'
         '<stop offset="1" stop-color="#DDF2FA"/></linearGradient></defs>',
         '<rect width="1920" height="1920" fill="url(#sky)"/>',
         '<circle cx="1320" cy="330" r="110" fill="#FFE27A"/><circle cx="1320" cy="330" r="160" fill="#FFE27A" opacity=".25"/>',
         '<g fill="#ffffff">' + "".join(
             f'<g transform="translate({cx} {cy})"><ellipse rx="120" ry="44"/><ellipse cx="-70" cy="10" rx="70" ry="34"/>'
             f'<ellipse cx="60" cy="-24" rx="74" ry="48"/></g>' for cx, cy in ((640, 300), (1060, 560), (260, 640), (1680, 520))) + '</g>',
         # far hills
         '<path d="M0 1080 Q300 900 640 1020 Q980 880 1300 1010 Q1620 900 1920 1040 V1420 H0 Z" fill="#A8D88E"/>',
         '<path d="M0 1200 Q400 1080 900 1180 Q1400 1080 1920 1200 V1420 H0 Z" fill="#8CC877"/>',
         tree(260, 1230, 0.8, "#7DBE6E", "#68AE5E"), tree(1680, 1220, 0.85, "#7DBE6E", "#68AE5E"),
         # big trees framing the 9:16 column
         tree(520, 1420, 1.25), tree(1430, 1420, 1.1),
         # bench in the middle back
         '<rect x="820" y="1270" width="300" height="22" rx="8" fill="#B5473A"/><rect x="820" y="1220" width="300" height="20" rx="8" fill="#B5473A"/>',
         '<rect x="840" y="1292" width="16" height="80" fill="#4A4A4A"/><rect x="1084" y="1292" width="16" height="80" fill="#4A4A4A"/>',
         # lamp post
         '<rect x="1220" y="1000" width="16" height="380" fill="#3E4A52"/><path d="M1196 1000 L1260 1000 L1244 950 L1212 950 Z" fill="#3E4A52"/>',
         '<ellipse cx="1228" cy="990" rx="24" ry="18" fill="#FFE9A8"/>',
         # grass + path
         '<path d="M0 1380 Q960 1340 1920 1380 V1920 H0 Z" fill="#79BF5E"/>',
         '<path d="M760 1920 Q860 1600 940 1380 L1000 1380 Q1080 1600 1240 1920 Z" fill="#E9D4A8"/>',
         '<g fill="#5FA548">' + "".join(
             f'<path d="M{x} {y} l8 -30 l8 30 Z"/>' for x, y in ((rnd.randint(0, 1900), rnd.randint(1420, 1900)) for _ in range(90))
             if not (700 < x < 1260 and y > 1500)) + '</g>',
         '<g>' + "".join(f'<circle cx="{x}" cy="{y}" r="10" fill="{c}"/><circle cx="{x}" cy="{y}" r="4" fill="#FFE27A"/>'
                         for x, y, c in ((180, 1560, "#F28CA8"), (360, 1720, "#ffffff"), (620, 1640, "#F2B640"), (1420, 1600, "#F28CA8"),
                                         (1560, 1760, "#ffffff"), (1760, 1620, "#F2B640"), (300, 1860, "#F28CA8"), (1660, 1880, "#ffffff"))) + '</g>',
         # bushes at the front corners
         '<g fill="#5FA548"><circle cx="80" cy="1860" r="130"/><circle cx="220" cy="1900" r="110"/>'
         '<circle cx="1840" cy="1860" r="130"/><circle cx="1700" cy="1910" r="100"/></g>']
    save("park", "công viên — trời xanh, mây, đồi, cây to, ghế đá, cột đèn, lối đi, hoa", "\n".join("  " + x for x in b) + "\n")


# ---------------------------------------------------------------- snowfield (đồng tuyết)
def pine(x, y, s, c="#3E7A6A", snow="#FFFFFF"):
    pts = []
    for k, (w, top) in enumerate(((150, 0), (120, 110), (90, 210))):
        yb = y - top * s - 40 * s
        pts.append(f'<path d="M{x - w * s:.0f} {yb:.0f} L{x:.0f} {yb - 190 * s:.0f} L{x + w * s:.0f} {yb:.0f} Z" fill="{c}"/>'
                   f'<path d="M{x - w * 0.45 * s:.0f} {yb - 105 * s:.0f} L{x:.0f} {yb - 190 * s:.0f} L{x + w * 0.45 * s:.0f} {yb - 105 * s:.0f} '
                   f'Q{x:.0f} {yb - 80 * s:.0f} {x - w * 0.45 * s:.0f} {yb - 105 * s:.0f} Z" fill="{snow}"/>')
    return f'<rect x="{x - 14 * s:.0f}" y="{y - 60 * s:.0f}" width="{28 * s:.0f}" height="{60 * s:.0f}" fill="#6E4F3A"/>' + "".join(pts)


def snowfield():
    rnd = random.Random(5)
    b = ['<defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#9DB8E0"/>'
         '<stop offset="1" stop-color="#E4EEF8"/></linearGradient></defs>',
         '<rect width="1920" height="1920" fill="url(#sky)"/>',
         '<circle cx="640" cy="380" r="90" fill="#FFF6E0" opacity=".9"/>',
         # mountains with snow caps
         '<path d="M-100 1200 L420 560 L700 880 L1000 460 L1380 900 L1620 640 L2020 1200 Z" fill="#8FA7C8"/>',
         '<path d="M420 560 L520 690 L470 670 L420 720 L370 680 L330 670 Z M1000 460 L1120 600 L1060 580 L1000 640 L940 590 L890 590 Z '
         'M1620 640 L1720 760 L1670 750 L1620 790 L1570 750 L1530 750 Z" fill="#FFFFFF"/>',
         '<path d="M-100 1260 L260 900 L560 1160 L860 820 L1220 1170 L1560 880 L2020 1260 Z" fill="#B3C6E0"/>',
         '<path d="M860 820 L940 900 L900 892 L860 930 L820 895 L780 900 Z M1560 880 L1640 960 L1600 950 L1560 985 L1520 955 L1480 960 Z '
         'M260 900 L330 970 L295 962 L260 995 L225 965 L190 970 Z" fill="#FFFFFF"/>',
         # snow hills and pines
         '<path d="M0 1250 Q480 1140 960 1230 Q1440 1140 1920 1250 V1920 H0 Z" fill="#EEF4FA"/>',
         pine(240, 1300, 0.9), pine(400, 1330, 0.7), pine(1560, 1310, 0.95), pine(1730, 1300, 0.75),
         pine(560, 1420, 1.3), pine(1400, 1420, 1.2),
         # snowman at the right (16:9 only, never behind a character)
         '<g transform="translate(480 40)">',
         '<circle cx="1180" cy="1320" r="70" fill="#FFFFFF" stroke="#D5E0EC" stroke-width="5"/>',
         '<circle cx="1180" cy="1220" r="48" fill="#FFFFFF" stroke="#D5E0EC" stroke-width="5"/>',
         '<circle cx="1164" cy="1210" r="6" fill="#2E2A26"/><circle cx="1196" cy="1210" r="6" fill="#2E2A26"/>',
         '<path d="M1180 1224 L1218 1232 L1180 1236 Z" fill="#E8742A"/>',
         '<path d="M1136 1258 Q1180 1272 1224 1258 L1226 1272 Q1180 1288 1134 1272 Z" fill="#B5473A"/>',
         '<path d="M1140 1170 H1220 L1210 1130 H1150 Z" fill="#2E2A26"/>',
         '</g>',
         # ground snow + soft shadows + footprints
         '<path d="M0 1390 Q960 1350 1920 1390 V1920 H0 Z" fill="#FFFFFF"/>',
         '<g fill="#DCE7F2">' + '<ellipse cx="400" cy="1560" rx="300" ry="34"/><ellipse cx="1500" cy="1640" rx="340" ry="38"/>'
         '<ellipse cx="960" cy="1820" rx="420" ry="44"/>' + '</g>',
         '<g fill="#CBD9E8">' + "".join(f'<ellipse cx="{x}" cy="{y}" rx="12" ry="7"/>'
                                        for x, y in ((700, 1700), (740, 1660), (790, 1630), (840, 1600), (890, 1570))) + '</g>',
         '<g fill="#FFFFFF" opacity=".9">' + "".join(
             f'<circle cx="{rnd.randint(0, 1920)}" cy="{rnd.randint(0, 1400)}" r="{rnd.choice((4, 6, 8, 10))}"/>' for _ in range(120)) + '</g>']
    save("snowfield", "đồng tuyết — núi tuyết, rừng thông, người tuyết, tuyết rơi", "\n".join("  " + x for x in b) + "\n")


room(); burrow(); library(); park(); snowfield()
print("ok")
