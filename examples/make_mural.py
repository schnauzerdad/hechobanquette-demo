"""Draws mural.svg, an original spray-paint wall for the sample website.  python3 examples/make_mural.py"""
import math
import random
from pathlib import Path

rnd = random.Random(21)
PINK, TEAL, BLUE, ORANGE, YELLOW, RED, CREAM, INK = "#E5177B", "#12A5A0", "#1C4FB4", "#F0731F", "#F3E461", "#D3202F", "#F7E9D2", "#0B0B12"
out = []


def stroke(d, color, w, edge=14, shine=True):
    """One fat marker line: dark outline, colour, then a highlight."""
    base = 'fill="none" stroke-linecap="round" stroke-linejoin="round"'
    out.append('<path d="%s" %s stroke="%s" stroke-width="%d"/>' % (d, base, INK, w + edge * 2))
    out.append('<path d="%s" %s stroke="%s" stroke-width="%d"/>' % (d, base, color, w))
    if shine:
        out.append('<path d="%s" %s stroke="#fff" stroke-opacity=".55" stroke-width="7" stroke-dasharray="70 46 18 400" transform="translate(-%d -%d)"/>' % (d, base, w // 4, w // 4))


def blob(x, y, r, color):
    out.append('<circle cx="%d" cy="%d" r="%d" fill="%s" filter="url(#spray)"/>' % (x, y, r, color))


for x, y, r, c in [(120, 140, 330, PINK), (520, 60, 300, ORANGE), (900, 180, 330, TEAL), (1330, 90, 330, PINK), (1580, 420, 300, ORANGE),
                   (180, 640, 340, TEAL), (620, 760, 340, PINK), (1040, 720, 330, BLUE), (1440, 820, 320, YELLOW), (760, 420, 240, YELLOW)]:
    blob(x, y, r, c)
stroke("M-60 330C120 90 330 110 300 300S40 520 190 640 470 560 470 400", BLUE, 78)
stroke("M330 -40C420 140 620 60 640 210S470 380 600 450", YELLOW, 66)
stroke("M1660 180C1500 20 1290 60 1310 240S1560 430 1430 560 1180 520 1200 390", TEAL, 80)
stroke("M1280 -50C1180 110 1010 40 980 190S1130 330 1040 440", RED, 62)
stroke("M-40 800C140 700 250 900 420 780S560 560 720 700 640 940 860 860", ORANGE, 74)
stroke("M1660 740C1500 640 1390 860 1230 760S1060 600 930 720", PINK, 72)
stroke("M690 -30C760 70 880 40 870 150", CREAM, 44)
stroke("M60 -30C70 60 170 60 200 -30", CREAM, 40)
for d, c in [("M470 400l-70 22 96 92 62-118z", BLUE), ("M1200 390l-72-6 60 118 96-82z", TEAL)]:  # arrowheads
    out.append('<path d="%s" fill="%s" stroke="%s" stroke-width="14" stroke-linejoin="round"/>' % (d, c, INK))
for cx, cy, s, c in [(800, 560, 92, RED), (250, 250, 46, YELLOW), (1420, 300, 46, YELLOW), (1110, 110, 40, CREAM), (560, 640, 40, CREAM)]:
    pts = " ".join("%d,%d" % (cx + math.cos(a * math.pi / 8) * (s if a % 2 else s * .52), cy + math.sin(a * math.pi / 8) * (s if a % 2 else s * .52)) for a in range(16))
    out.append('<polygon points="%s" fill="%s" stroke="%s" stroke-width="12" stroke-linejoin="round"/>' % (pts, c, INK))
for _ in range(34):  # drips
    x, y = rnd.randrange(1600), rnd.randrange(80, 800)
    out.append('<path d="M%d %dv%d" stroke="%s" stroke-width="%d" stroke-linecap="round"/>' % (x, y, rnd.randrange(50, 170), rnd.choice([PINK, TEAL, BLUE, ORANGE, YELLOW, INK]), rnd.choice([5, 7, 9])))
for _ in range(170):  # splatter
    out.append('<circle cx="%d" cy="%d" r="%.1f" fill="%s"/>' % (rnd.randrange(1600), rnd.randrange(900), rnd.uniform(1.5, 8), rnd.choice([CREAM, YELLOW, INK, PINK, TEAL])))
Path(__file__).with_name("mural.svg").write_text("""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1600 900" preserveAspectRatio="xMidYMid slice"><defs>
<filter id="spray" x="-20%%" y="-20%%" width="140%%" height="140%%"><feGaussianBlur stdDeviation="26"/></filter>
<pattern id="brick" width="92" height="56" patternUnits="userSpaceOnUse"><path d="M0 1.5H92M0 29.5H92M2 1V29M48 29V57" stroke="#000" stroke-opacity=".42" stroke-width="3" fill="none"/><path d="M0 4.5H92M0 32.5H92" stroke="#fff" stroke-opacity=".14" stroke-width="2"/></pattern>
</defs><rect width="1600" height="900" fill="#C9B79C"/>%s<rect width="1600" height="900" fill="url(#brick)"/></svg>""" % "".join(out))
