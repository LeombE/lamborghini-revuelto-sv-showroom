"""Separate detail parts of the Revuelto SV -> assets/details.glb
Nodes: wing (rear wing, can be raised and lowered), mirror_L / mirror_R, exhaust, engine, trim (front and rear license
plates, shield badge on the hood, rear lettering, SV badges on both sides).

Rebuild (from the project root):
    python blender/details.py                       # fits assets/exterior.glb by default
    python blender/details.py --body another_body.glb
Options: --out path; --no-fit does not read the body and places everything by the hard-point table

License plates, badges, rear lettering and SV side badges are all "projected" onto the body (see details/project.py), so
using another body only takes a different --body.
The fore-aft position of the exhaust and the license plates is also found automatically from the body surface; to set it
by hand, change the parameters below (None = automatic).
"""

import sys, os, math, argparse, statistics

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, 'details')]
import bpy  # noqa: F401 (mathutils can only be imported after bpy)
from mathutils import Vector
import common as C
from geo import *
from project import Body, Stat, planar, draped, cam_ray
from engine import build_engine  # The engine itself is in its own file

# Outlines of the REVUELTO lettering
sys.path.append(os.path.join(HERE, 'cabin'))
from revuelto_text import OUTLINES
from mathutils.geometry import tessellate_polygon

# The side mirrors and the shield badge are in exterior_front/mirror.py
sys.path.append(os.path.join(HERE, 'exterior_front'))
from mirror import build_mirror, build_badge

# ============================ Parameters ============================
# ---- Rear wing ----
# Values from points picked in photo 33 with its side camera (hard-point table v2) + proportions from photo 05, straight
# from behind
WING_ORIGIN = (0, 0.95, -2.10)  # Node origin (set by the contract)
WING_HALF = 0.825  # Half-width of the straight part of the wing; beyond it are the endplates that fold down
# Middle section: z and y of the leading/trailing edge (measured, w_mid)
WING_C = dict(z_le=-1.86, z_te=-2.250, y_le=0.995, y_te=1.062)
# Start of the outer section (after the step up; measured, w_k2)
WING_O = dict(z_le=-1.80, z_te=-2.203, y_le=1.030, y_te=1.098)
# Just before the tip folds down: the trailing edge sweeps forward along the straight line w_te
WING_T = dict(z_le=-1.722, z_te=-1.992, y_le=1.040, y_te=1.067)
# Leading edge (x, y, z) (measured, w_le; wing position as on the silver car)
WING_LE = [
    (0, 1.048, -1.926),
    (0.26, 1.050, -1.930),
    (0.327, 1.053, -1.925),
    (0.395, 1.057, -1.914),
    (0.463, 1.059, -1.897),
    (0.529, 1.060, -1.879),
    (0.596, 1.057, -1.861),
    (0.662, 1.049, -1.841),
    (0.726, 1.045, -1.806),
    (0.789, 1.040, -1.768),
    (0.825, 1.038, -1.746),
]
WING_RISE = (0.413, 0.508)  # Sloped transition from middle section -> outer section (x range; measured, w_k1/w_k2)
# Curve of the tip's trailing edge bending down (measured, w_te_05..07; rounded at the end)
WING_TIP_TE = [
    (0.8080, 1.0615, -1.9986),
    (0.8438, 1.0340, -1.9543),
    (0.8680, 1.0075, -1.9180),
    (0.8765, 0.9970, -1.9030),
    (0.8800, 0.9915, -1.8900),
]
# Leading edge of the tip (measured, w_fr)
WING_TIP_LE = [(0.8200, 1.0375, -1.7480), (0.8400, 1.0330, -1.7360), (0.8507, 1.0270, -1.7320)]
# Lower edge of the tip (measured, w_ep_02..04, w_tip)
WING_TIP_LOW = [
    (0.8507, 1.0270, -1.7320),
    (0.8595, 1.0146, -1.7464),
    (0.8680, 1.0051, -1.7781),
    (0.8760, 0.9961, -1.8145),
    (0.8805, 0.9898, -1.8480),
    (0.8815, 0.9885, -1.8720),
    (0.8800, 0.9915, -1.8900),
]
WING_THICK = 0.085  # Relative thickness of the airfoil
# Long opening in the underside of the outer section: x range, chordwise range (underside only, top surface intact)
WING_SLOT = (0.52, 0.79, 0.50, 0.76)
# Trailing edge of the middle section moves forward near the kink: x range, amount (measured, w_mid / w_k1)
WING_KSWEEP = (0.26, 0.413, 0.030)
WING_LOW = None  # Thin lower plate at the wing tip (unused: in the photos the outer section is a single piece)
# Struts: x at the bottom, x at the top (photo 48: they stand on the inboard side of the black channel)
STRUT_X = (0.408, 0.408)
# z range at the bottom and at the top of the struts (located with photos 53, 38: they lean rearward, the top is 6 cm
# behind the bottom)
STRUT_Z = ((-2.135, -2.030), (-2.200, -2.092))
# Height where the struts emerge from the body; how deep they go below that (ends stay hidden when raised by 0.07)
STRUT_Y0, STRUT_BURY = 0.875, 0.16
STRUT_T = 0.020  # Thickness of the strut plates
# ---- Side mirrors ----
# ---- Exhaust ----
# High-mounted brake light strip below the wing's trailing edge: length, width (semicircular cross-section)
BRAKE_L, BRAKE_W = 0.36, 0.018
# Center of one exhaust tip (measured in photo 30, taken straight from behind; within 3 mm of exh_c)
EXH_X, EXH_Y = 0.1705, 0.8155
EXH_Z = -2.302  # z of the exhaust tip face (measured, exh_*); None = EXH_OUT behind the body surface
EXH_Z_DEFAULT, EXH_OUT, EXH_DEPTH = -2.24, 0.030, 0.30
# Outer contour of the tip: width at the widest point, length of the flat top and bottom edges, height, corner radius
EXH_W, EXH_T, EXH_H, EXH_R = 0.285, 0.162, 0.113, 0.020
# Wall thickness of the tip, length of the shroud, how many times wider the shroud is at its root than the tip
EXH_RIM, EXH_LEN, EXH_FLARE = 0.0145, 0.115, 1.09
# Row of small ribs on top of the shroud: count, width, height, start and end measured inward from the tip
EXH_RIBS = dict(n=8, w=0.010, h=0.0035, z0=0.016, z1=0.066)
# Two round pipes inside: distance from the center, radius, how deep their ends sit inside the tip
EXH_PIPE = dict(dx=0.0475, r=0.040, z=0.125)
# ---- License plates / badges / lettering ----
# Front license plate: white frame centered at (0, 0.270, 2.510) per the final calibration; z = mounting plane (front
# face 12 mm further out); tilt = backward lean angle
PLATE_F = dict(y=0.270, w=0.344, h=0.097, z=2.510 - 0.012, z_default=2.498, tilt=8)
# Rear license plate (measured, rpl_t/rpl_b: the bottom edge is 3 cm further back than the top edge); z = mounting plane
PLATE_R = dict(y=0.4735, w=0.512, h=0.104, z=-2.286, z_default=-2.286, tilt=17)
# Text on the license plates (m, from the plate center; measured in photos 41, 30): REVUELTO left and right ends,
# baseline, letter height; SV left, right, bottom, top; tricolor stripe below: left and right ends, center height,
# thickness
PLATE_TXT = dict(
    front=((-0.1323, 0.0603, -0.0033, 0.0149), (0.0485, 0.1315, -0.0182, 0.0202), (-0.1355, 0.0505, -0.0116, 0.0036)),
    rear=((-0.2316, 0.0321, -0.0021, 0.0201), (0.0337, 0.2348, -0.0127, 0.0180), (-0.2359, 0.0310, -0.0098, 0.0056)),
)
# Script lettering on the small rear plaque: position, lowercase letter height, horizontal stretch, slant, stroke width
SCRIPT_R = dict(text='Lamborghini', y=0.6295, unit=0.0105, wide=1.3, slant=0.35, stroke=0.0022)
# ---- SV side badge: outline in photo 33 (right side view), in pixels of that photo ----
# Camera of photo 33 (cams_v3, version 5)
CAM33 = {"pos": [-10.48964, 0.75674, 0.11104], "at": [-4.48984, 0.70888, 0.10174], "fov": 19.6443, "roll": -0.00567}
SV_CROP = [
    (715, 398),
    (940, 404),
    (1003, 470),
    (1098, 420),
    (1232, 428),
    (1180, 437),
    (1168, 447),
    (1160, 436),
    (1108, 434),
    (1000, 494),
    (912, 414),
    (770, 410),
    (898, 472),
    (896, 482),
    (590, 480),
    (578, 478),
    (648, 466),
    (652, 456),
    (664, 464),
    (840, 464),
]
# Side badge on the body: traced in photo 53, cast onto the body along the view rays, then converted to photo 33 pixels
# (in 33, a straight side view, strokes look too thin)
SV_PX = [
    (416.46, 464.05),
    (479.87, 464.44),
    (512.61, 482.88),
    (548.6, 470.22),
    (595.45, 474.61),
    (569.32, 478.12),
    (565.13, 474.58),
    (549.17, 473.5),
    (510.31, 494.44),
    (477.63, 467.33),
    (436.22, 468.01),
    (480.85, 491.04),
    (463.18, 488.68),
    (441.58, 487.69),
    (408.01, 488.11),
    (373.49, 489.82),
    (398.82, 481.85),
    (400.99, 484.78),
    (428.91, 483.37),
    (453.75, 483.18),
    (433.44, 470.01),
]
SV_THICK = 0.001
# ==============================================================

ap = argparse.ArgumentParser()
ap.add_argument('--body', default=os.path.join(HERE, '..', 'assets', 'exterior.glb'))
ap.add_argument('--out', default=os.path.join(HERE, '..', 'assets', 'details.glb'))
ap.add_argument('--no-fit', action='store_true')
args, _ = ap.parse_known_args([a for a in sys.argv[1:] if a != '--'])
sub = lambda p, o: tuple(a - b for a, b in zip(p, o))


# ------------------------------------------------------------ Rear wing
def wing_station(x):
    k = smooth(*WING_RISE, x)
    t = clamp((x - WING_RISE[1]) / (WING_HALF - WING_RISE[1]))
    d = {n: lerp(WING_C[n], lerp(WING_O[n], WING_T[n], t), k) for n in WING_C}
    i = max(k_ for k_ in range(len(WING_LE) - 1) if WING_LE[k_][0] <= max(x, 0))
    (xa, ya, za), (xb, yb, zb) = WING_LE[i], WING_LE[i + 1]
    u = clamp((x - xa) / (xb - xa))
    d['y_le'], d['z_le'] = lerp(ya, yb, u), lerp(za, zb, u)
    d['z_te'] += WING_KSWEEP[2] * smooth(WING_KSWEEP[0], WING_KSWEEP[1], x) * (1 - k)
    return d


def wing_mid(x, c):
    """Wing camber line: chordwise position c (0 leading edge .. 1 trailing edge) -> (y, z). The rear part curves up."""
    s = wing_station(x)
    return lerp(s['y_le'], s['y_te'], 0.3 * c + 0.7 * c * c), lerp(s['z_le'], s['z_te'], c)


def along(P, t):
    """Point on polyline P at length fraction t"""
    P = [Vector(p) for p in P]
    L = [0]
    for a, b in zip(P, P[1:]):
        L.append(L[-1] + (b - a).length)
    d = t * L[-1]
    i = max(k for k in range(len(P) - 1) if L[k] <= d + 1e-12)
    return P[i].lerp(P[i + 1], (d - L[i]) / (L[i + 1] - L[i]))


def build_wing():
    b = Builder()
    NC = 28
    cs = [(1 - math.cos(math.pi * j / NC)) / 2 for j in range(NC + 1)]
    j1 = min(range(NC + 1), key=lambda j: abs(cs[j] - WING_SLOT[2]))
    j2 = min(range(NC + 1), key=lambda j: abs(cs[j] - WING_SLOT[3]))
    # fmt: off
    xs = sorted({
        0, 0.08, 0.16, 0.24, 0.32, 0.38, 0.42, 0.44, 0.46, 0.48, 0.50, 0.52, 0.54, 0.56, 0.58, WING_SLOT[0],
        0.66, 0.72, 0.76, WING_SLOT[1],
    })
    # fmt: on
    rows = []  # Each row: (mid-surface points, how far it has turned into the endplate, 0..1)
    for x in xs:
        rows.append(([Vector((x, *wing_mid(x, c))) for c in cs], 0.0))
    # Wing tip: all four edges are measured curves and the inside is interpolated from them, so it bends down smoothly
    tip = rows[-1][0]
    TE, LE = [tip[-1]] + WING_TIP_TE, [tip[0]] + WING_TIP_LE
    for f in (0.10, 0.20, 0.30, 0.40, 0.50, 0.60, 0.70, 0.79, 0.87, 0.94, 1):
        l_, t_ = along(LE, f), along(TE, f)
        rows.append(
            (
                [
                    l_ * (1 - c)
                    + t_ * c
                    + p * (1 - f)
                    + along(WING_TIP_LOW, c) * f
                    - (
                        tip[0] * ((1 - f) * (1 - c))
                        + tip[-1] * ((1 - f) * c)
                        + Vector(WING_TIP_LOW[0]) * (f * (1 - c))
                        + Vector(WING_TIP_LOW[-1]) * (f * c)
                    )
                    for p, c in zip(tip, cs)
                ],
                f,
            )
        )

    def thick(x, c, kf):
        s = wing_station(x)
        ch = abs(s['z_te'] - s['z_le'])
        air = (
            5 * WING_THICK * ch * (0.2969 * math.sqrt(c) - 0.126 * c - 0.3516 * c * c + 0.2843 * c**3 - 0.1036 * c**4)
            + 0.005 * c
        )
        return lerp(air, 0.008 * min(1, math.sqrt(c / 0.04)), kf)

    NR = len(rows)
    top, bot = [], []
    for r, (M, kf) in enumerate(rows):
        T_, B_ = [], []
        for j, c in enumerate(cs):
            dr = M and rows[min(r + 1, NR - 1)][0][j] - rows[max(r - 1, 0)][0][j]
            dc = M[min(j + 1, NC)] - M[max(j - 1, 0)]
            n = dr.cross(dc)
            n = n.normalized() if n.length > 1e-12 else Vector((0, 1, 0))
            if n.y < 0 and kf < 0.5:
                n = -n
            if kf >= 0.5 and n.x < 0:
                n = -n
            t = thick(min(xs[min(r, len(xs) - 1)], WING_HALF), c, kf)
            T_.append(M[j] + n * t * 0.4)
            B_.append(M[j] - n * t * 0.6)
        top.append(T_)
        bot.append(B_)
    mx = lambda p: Vector((-p.x, p.y, p.z))
    top = [[mx(p) for p in r] for r in reversed(top[1:])] + top
    bot = [[mx(p) for p in r] for r in reversed(bot[1:])] + bot
    # Row index in the full wing = off ± row index in one half
    NR2 = len(top)
    off = NR - 1
    V = []
    ti = [[0] * (NC + 1) for _ in range(NR2)]
    bi = [[0] * (NC + 1) for _ in range(NR2)]
    for r in range(NR2):
        for j in range(NC + 1):
            ti[r][j] = len(V)
            V.append(top[r][j])
        bi[r][0] = ti[r][0]
        for j in range(1, NC + 1):
            bi[r][j] = len(V)
            V.append(bot[r][j])
    r1, r2 = xs.index(WING_SLOT[0]), xs.index(WING_SLOT[1])
    F, FM = [], []
    cei = {}

    def ce(r, j):  # Point on the ceiling of the opening: just inside the top surface
        if (r, j) not in cei:
            cei[(r, j)] = len(V)
            V.append(
                V[ti[r][j]] * 0.25
                + V[bi[r][j]] * 0.75
                + (V[ti[r][j]] - V[bi[r][j]]).normalized() * 0.0
                + Vector((0, 0.0, 0))
                if (V[ti[r][j]] - V[bi[r][j]]).length < 0.008
                else V[ti[r][j]] - (V[ti[r][j]] - V[bi[r][j]]).normalized() * 0.004
            )
        return cei[(r, j)]

    def in_slot(r, j):
        h = r - off if r >= off else off - r - 1
        return r1 <= h < r2 and j1 <= j < j2

    for r in range(NR2 - 1):
        for j in range(NC):
            # Opening: the top surface stays as is, the underside becomes a recessed black ceiling and four walls
            if in_slot(r, j):
                F.append((ti[r][j], ti[r][j + 1], ti[r + 1][j + 1], ti[r + 1][j]))
                FM.append('M_carbon')
                F.append((ce(r, j), ce(r + 1, j), ce(r + 1, j + 1), ce(r, j + 1)))
                FM.append('M_black')
                for rr, jj, kind in ((r - 1, j, 'r'), (r + 1, j, 'r'), (r, j - 1, 'j'), (r, j + 1, 'j')):
                    if in_slot(rr, jj):
                        continue
                    if kind == 'r':
                        q = r if rr < r else r + 1
                        F.append((ce(q, j), ce(q, j + 1), bi[q][j + 1], bi[q][j]))
                    else:
                        q = j if jj < j else j + 1
                        F.append((ce(r, q), ce(r + 1, q), bi[r + 1][q], bi[r][q]))
                    FM.append('M_black')
                continue
            F.append((ti[r][j], ti[r][j + 1], ti[r + 1][j + 1], ti[r + 1][j]))
            FM.append('M_accent' if j == 0 or r < 1 or r >= NR2 - 2 else 'M_carbon')
            F.append((bi[r][j], bi[r + 1][j], bi[r + 1][j + 1], bi[r][j + 1]))
            FM.append('M_accent' if (j == 0 or r < 1 or r >= NR2 - 2) else 'M_carbon_matte')
        # Red line on the trailing edge
        F.append((ti[r][NC], bi[r][NC], bi[r + 1][NC], ti[r + 1][NC]))
        FM.append('M_accent')
    for r in (0, NR2 - 1):
        for j in range(NC):
            F.append((ti[r][j], ti[r][j + 1], bi[r][j + 1], bi[r][j]))
            FM.append('M_accent')
    b.add(V, F, FM)
    # Lower layer at the wing tip: another thin plate hangs below the outer section, with one long continuous opening
    # between the two (two layers when seen from behind the car)
    for sx in (1, -1) if WING_LOW else ():
        rings = []
        for x in (WING_LOW[0], 0.60, 0.70, 0.78, WING_HALF + 0.004):
            (y0, z0), (y1, z1) = wing_mid(x, WING_LOW[1]), wing_mid(x, 1)
            gap = WING_LOW[2] * min(1, (x - WING_LOW[0]) / 0.08 + 0.25) * (1 if x < WING_HALF else 1)
            t = 0.008
            rings.append(
                [
                    Vector((sx * x, y0 - gap, z0)),
                    Vector((sx * x, y1 - gap, z1)),
                    Vector((sx * x, y1 - gap - t, z1)),
                    Vector((sx * x, y0 - gap - t, z0)),
                ]
            )
        b.add(*loft(rings, mats=lambda k, i: 'M_accent' if i == 1 else 'M_carbon', cap_mats=('M_carbon', 'M_carbon')))
    # High-mounted brake light: attached below the trailing edge of the middle section
    yt, zt = wing_mid(0, 1)
    r_ = BRAKE_W / 2
    xs = [-BRAKE_L / 2 + r_ * (1 - math.cos(a)) for a in (0, 0.5, 1.0, math.pi / 2)]
    xs = xs + [-x for x in xs[::-1]]
    ks = [max(math.sin(a), 0.05) for a in (0, 0.5, 1.0, math.pi / 2)]
    ks = ks + ks[::-1]
    # High-mounted brake light: semicircular cross-section (6 segments across), rounded at both ends
    b.add(
        *loft(
            [
                [
                    Vector((x, yt - 0.012 - r_ * k * math.sin(a) * 0.3, zt + 0.004 - r_ * k * math.sin(a)))
                    + Vector((0, r_ * k * math.cos(a), 0))
                    for a in [math.pi * i / 6 for i in range(7)]
                ]
                for x, k in zip(xs, ks)
            ],
            default='M_light_brake',
        )
    )
    # Two struts: carbon fiber plates with an elongated hole, their lower ends buried in the body
    for sx in (1, -1):

        def X(y):
            return sx * lerp(STRUT_X[0], STRUT_X[1], (y - STRUT_Y0) / 0.15)

        (zb0, zb1), (zt0, zt1) = STRUT_Z

        def top_y(z):
            return wing_mid(abs(X(1.05)), (z - WING_C['z_le']) / (WING_C['z_te'] - WING_C['z_le']))[0] - 0.001

        ya, yb = top_y(zt0), top_y(zt1)
        # Below the body surface they go straight down instead of leaning rearward, so they do not poke out of the tail
        outer = [
            (zb0 + 0.035, STRUT_Y0 - STRUT_BURY),
            (zb1 + 0.01, STRUT_Y0 - STRUT_BURY),
            (zb1, STRUT_Y0),
            (zt1, yb),
            (zt0, ya),
            (zb0, STRUT_Y0),
        ]

        def at(u, v):
            return (lerp(lerp(zb0, zb1, u), lerp(zt0, zt1, u), v), lerp(STRUT_Y0, lerp(ya, yb, u), v))

        # A solid thin plate with just one elongated, rounded window
        inner = [at(0.40, 0.30), at(0.60, 0.28), at(0.66, 0.50), at(0.62, 0.80), at(0.42, 0.82), at(0.36, 0.55)]
        mk = lambda loop, dx: [(X(y) + dx, y, z) for z, y in loop]
        b.add(
            *frame_solid(
                mk(outer, STRUT_T / 2),
                mk(inner, STRUT_T / 2),
                mk(outer, -STRUT_T / 2),
                mk(inner, -STRUT_T / 2),
                'M_carbon',
            )
        )
        for (hz, hy), hr in (
            (at(0.5, 0.93), 0.013),
            (at(0.5, 0.07), 0.016),
        ):  # Small round pivots at the top and bottom
            b.add(*tube([(X(hy) - STRUT_T * 0.9, hy, hz), (X(hy) + STRUT_T * 0.9, hy, hz)], hr, 10, 'M_gloss'))
        # Small mount at the top of the strut, spreading out toward the wing
        zc = (zt0 + zt1) / 2
        yc = (ya + yb) / 2
        b.add(
            *box(
                (X(yc), yc - 0.012, zc),
                (0.05, 0.016, abs(zt1 - zt0) * 1.08),
                'M_carbon',
                ax=[(1, 0, 0), (0, 1, (yb - ya) / (zt1 - zt0)), (0, -(yb - ya) / (zt1 - zt0), 1)],
            )
        )
    e = C.empty('wing', WING_ORIGIN)
    b.build('wing_mesh', e, WING_ORIGIN, angle=40)
    return e


# ------------------------------------------------------------ Side mirrors
# ------------------------------------------------------------ Exhaust
def hexagon(cx, cy, z, inset=0.0, s=1.0, seg=4):
    """Flat hexagon with rounded corners (the tip's outer contour, moved in by inset and scaled by s), with a fixed
    number of points so that the rings can be joined into a tube
    """
    w, t, h = EXH_W / 2 * s - inset * 1.12, EXH_T / 2 * s - inset * 0.45, EXH_H / 2 * s - inset
    r = max(EXH_R - inset * 0.6, 0.006)
    out = []
    P = [(w, 0), (t, h), (-t, h), (-w, 0), (-t, -h), (t, -h)]
    for i in range(6):
        p, a_, b_ = (
            Vector(P[i]),
            (Vector(P[i - 1]) - Vector(P[i])).normalized(),
            (Vector(P[(i + 1) % 6]) - Vector(P[i])).normalized(),
        )
        half = a_.angle(b_) / 2
        c = p + (a_ + b_).normalized() * r / math.sin(half)
        a0 = math.atan2(*(p + a_ * r / math.tan(half) - c).yx)
        a1 = math.atan2(*(p + b_ * r / math.tan(half) - c).yx)
        d = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
        out += [
            Vector((cx + c.x + r * math.cos(a0 + d * k / seg), cy + c.y + r * math.sin(a0 + d * k / seg), z))
            for k in range(seg + 1)
        ]
    return out


def build_exhaust(body):
    b = Builder()
    zf = EXH_Z
    if zf is None:
        zf = EXH_Z_DEFAULT
        if body.path:  # Find the body surface around the exhaust tips; the tip face sticks out slightly behind it
            hits = [
                r[0].z
                for r in (
                    body.ray((sx * (EXH_X + dx), EXH_Y + dy, -3.2), (0, 0, 1))
                    for sx in (1, -1)
                    for dx, dy in ((0, 0.085), (0, -0.085), (0.17, 0), (-0.13, 0.08))
                )
                if r and r[0].z < -1.9
            ]
            if hits:
                zf = max(min(statistics.median(hits) - EXH_OUT, -2.12), -2.34)
    print(f'exhaust tip face at z = {zf:.3f}')
    L, k, m = EXH_LEN, EXH_FLARE, EXH_RIM
    for sx in (1, -1):
        cx = sx * EXH_X
        H = lambda dz, inset=0.0, s_=1.0: hexagon(cx, EXH_Y, zf + dz, inset, s_)
        # Thick-walled flat hexagonal tailpipe: dark satin shroud (wider toward the inside of the car) → smooth, thick
        # tip → a thin bright line on the inner edge → all black inside
        rings = [
            H(L + 0.02, 0, k),
            H(L * 0.5, 0, 1 + (k - 1) * 0.5),
            H(0.014),
            H(0.0045, 0.0022),
            H(0.0008, 0.0060),
            H(0, 0.0095),
            H(0.0016, m - 0.0014),
            H(0.0045, m),
            H(0.060, m + 0.002),
            H(0.21, m + 0.004),
        ]
        b.add(
            *loft(rings, mats=['M_exhaust'] * 6 + ['M_chrome', 'M_black', 'M_black'], cap_mats=('M_black', 'M_black'))
        )
        q = EXH_RIBS
        hw, ht, hh = EXH_W / 2, EXH_T / 2, EXH_H / 2
        # Small ribs on top: several on the flat top edge and on the slopes at both sides, running fore-aft
        for i in range(q['n']):
            x = lerp(-hw * 0.84, hw * 0.84, i / (q['n'] - 1))
            flat = abs(x) <= ht
            nx, ny = (
                (0, 1)
                if flat
                else (math.copysign(hh, x) / math.hypot(hh, hw - ht), (hw - ht) / math.hypot(hh, hw - ht))
            )
            y = hh if flat else hh * (hw - abs(x)) / (hw - ht)
            f = lambda dz: 1 + (k - 1) * min(max(dz - 0.014, 0) / (L * 0.5 - 0.014), 1) * 0.5
            ring = lambda dz, up, wd: [
                Vector((cx + x * f(dz) + nx * u + ny * v, EXH_Y + y * f(dz) + ny * u - nx * v, zf + dz))
                for u, v in ((-0.004, -wd), (up, -wd * 0.62), (up, wd * 0.62), (-0.004, wd))
            ]
            b.add(
                *loft(
                    [
                        ring(q['z0'], -0.001, q['w'] / 2),
                        ring(q['z0'] + 0.007, q['h'], q['w'] / 2),
                        ring(q['z1'] - 0.010, q['h'], q['w'] / 2),
                        ring(q['z1'], -0.001, q['w'] / 2),
                    ],
                    default='M_exhaust',
                )
            )
        q = EXH_PIPE
        for dx in (-q['dx'], q['dx']):  # Ends of the two round pipes inside
            pr = lambda dz, r: [
                Vector((cx + dx + r * math.cos(t), EXH_Y - 0.003 + r * math.sin(t), zf + dz))
                for t in [2 * math.pi * i / 20 for i in range(20)]
            ]
            b.add(
                *loft(
                    [
                        pr(q['z'] + 0.07, q['r']),
                        pr(q['z'], q['r']),
                        pr(q['z'], q['r'] - 0.003),
                        pr(q['z'] + 0.06, q['r'] - 0.004),
                    ],
                    mats=['M_exhaust', 'M_metal', 'M_black'],
                    cap_mats=('M_black', 'M_black'),
                )
            )
    o = (0, EXH_Y, zf)
    e = C.empty('exhaust', o)
    b.build('exhaust_mesh', e, o, angle=35)
    return e


# ------------------------------------------------------------ SV lightning badge
def sv_unit():
    """Normalized SV outline: centered on the origin, height = 1, u right, v up"""
    xs = [p[0] for p in SV_CROP]
    ys = [p[1] for p in SV_CROP]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    h = max(ys) - min(ys)
    return [((x - cx) / h, -(y - cy) / h) for x, y in SV_CROP]


def project_sv(body, side, b, mat='M_black', thick=SV_THICK):
    """Project the SV outline measured in photo 33 onto the body along the photo's view rays. side=-1 is the right side,
    as in the photo; for side=+1, the left side, the outline is flipped horizontally and then the view rays are
    mirrored, so the lettering reads correctly from the left as well (S first, as in photo 28). Works with any version
    of the body.
    """
    st = Stat('SV side mark ' + ('left' if side > 0 else 'right'))
    cxp = (min(p[0] for p in SV_PX) + max(p[0] for p in SV_PX)) / 2
    pts = [(2 * cxp - x, y) for x, y in SV_PX] if side > 0 else list(SV_PX)

    def fallback(o, d):  # Ray missed the body: use the sloped fender plane fitted to the hard-point table
        t = (-0.93 * (1 if side > 0 else -1) - o.x) / d.x
        return o + d * t

    ts = []
    for x, y in pts:  # Probe first and take the median hit distance, so single rays that slip through a gap do no harm
        o, d = cam_ray(CAM33, x, y)
        if side > 0:
            o, d = Vector((-o.x, o.y, o.z)), Vector((-d.x, d.y, d.z))
        r = body.ray(o, d)
        ts.append(r[2] if r else None)
    good = [t for t in ts if t]
    med = statistics.median(good) if good else None

    def place(px, py, w=0.0):
        o, d = cam_ray(CAM33, px, py)
        if side > 0:
            o, d = Vector((-o.x, o.y, o.z)), Vector((-d.x, d.y, d.z))
        r = body.ray(o, d)
        if r and (med is None or abs(r[2] - med) < 0.25):
            st.hit += 1
            st.last = r[0]
            return r[0] + r[1].lerp(-d, 0.5).normalized() * w if r[1].dot(d) < 0 else r[0] - d * w
        st.miss += 1
        return (o + d * med if med else fallback(o, d)) - d * w

    v, f = poly_solid(pts, place, thick, 0.006, max_edge=3.4)  # Pixel units: 3.4 px is about 1 cm
    b.add(v, f, mat, fixed=True)
    print(st)
    return st


# ------------------------------------------------------------ License plates, shield badge, rear lettering
def surface_z(body, y, w, h, front, default):
    """z of the body surface at the license plate: the outermost hit within the plate area"""
    if not body.path and args.no_fit:
        return default
    d = (0, 0, -1) if front else (0, 0, 1)
    zs = []
    for x in (-w * 0.45, 0, w * 0.45):
        for yy in (y - h * 0.4, y, y + h * 0.4):
            r = body.ray((x, yy, 3.4 if front else -3.4), d)
            if r:
                zs.append(r[0].z)
    if not zs:
        return default
    z = max(zs) if front else min(zs)
    return z if abs(z - default) < 0.25 else default


def build_plate(b, body, cfg, front):
    w, h, y = cfg['w'], cfg['h'], cfg['y']
    z = cfg['z'] if cfg['z'] is not None else surface_z(body, y, w, h, front, cfg['z_default'])
    s = 1 if front else -1
    print(('front' if front else 'rear') + f' license plate placed at z = {z:.3f}')
    if cfg['z'] is not None:
        zb = surface_z(body, y, w, h, front, z)
        if s * (zb - z) > 0.02:
            print(
                f'  WARN body surface at z = {zb:.3f} hides the license plate, it is {abs(zb - z) * 100:.1f} cm outside'
            )
    T = 0.008
    t_ = math.radians(cfg.get('tilt', 0))
    N = Vector((0, math.sin(t_), s * math.cos(t_)))
    U = Vector((s, 0, 0))
    Vd = Vector((0, math.cos(t_), -s * math.sin(t_)))
    AX = (Vector((1, 0, 0)), Vd, N)
    face = Vector((0, y, z + s * (T + 0.004)))
    pl = planar(face, U, Vd, N)
    b.add(*box(pl(0, 0, -T / 2), (w, h, T), 'M_plate', AX))
    # Plate bracket: reaches into the body so that the plate never floats
    b.add(*box(pl(0, 0, -T - 0.032), (w * 0.9, h * 0.8, 0.064), 'M_black', AX))
    bw = 0.0028
    for dy in (-1, 1):
        b.add(*box(pl(0, dy * (h / 2 - 0.006), 0.0003), (w - 0.012, bw, 0.0008), 'M_white', AX))
    for dx in (-1, 1):
        b.add(*box(pl(dx * (w / 2 - 0.006), 0, 0.0003), (bw, h - 0.012 + bw, 0.0008), 'M_white', AX))
    (x0, x1, base, th), (s0, s1, sb, st), (r0, r1, ry, rt) = PLATE_TXT['front' if front else 'rear']
    # REVUELTO: same outlines as the sill lettering (traced from photo 07), raised 0.6 mm above the plate
    for rings in OUTLINES:
        P_ = [q for r in rings for q in r]
        T_ = tessellate_polygon([[Vector((*q, 0)) for q in r] for r in rings])
        Q_ = [pl(x0 + (x1 - x0) * u, base + th * v_, 0.0006) for u, v_ in P_]
        b.add(
            [tuple(q) for q in Q_],
            [
                t
                if (Vector(Q_[t[1]]) - Vector(Q_[t[0]])).cross(Vector(Q_[t[2]]) - Vector(Q_[t[0]])).dot(N) > 0
                else t[::-1]
                for t in T_
            ],
            'M_white',
            fixed=True,
        )
    sv = sv_unit()
    us = [q[0] for q in sv]
    vs = [q[1] for q in sv]
    v, f = poly_solid(
        [
            (
                s0 + (px - min(us)) / (max(us) - min(us)) * (s1 - s0),
                sb + (py - min(vs)) / (max(vs) - min(vs)) * (st - sb),
            )
            for px, py in sv
        ],
        pl,
        0.0012,
        0.0003,
    )
    b.add(v, f, 'M_white', fixed=True)
    # Thin green-white-red stripe with slanted ends
    L3 = (r1 - r0) / 3
    sk = rt * 0.5
    for k, m in enumerate(('M_flag_green', 'M_white', 'M_accent')):
        a0, a1 = r0 + L3 * k + (0.002 if k else 0), r0 + L3 * (k + 1) - (0.002 if k < 2 else 0)
        v, f = poly_solid(
            [(a0 - sk, ry - rt / 2), (a1 - sk, ry - rt / 2), (a1 + sk, ry + rt / 2), (a0 + sk, ry + rt / 2)],
            pl,
            0.0010,
            0.0002,
        )
        b.add(v, f, m, fixed=True)


# Strokes of the Lamborghini script: each letter is (width, [strokes...]), unit = lowercase letter height; a spline
# joins the points of a stroke into a curve
SCRIPT_GLYPH = {
    'L': (
        1.55,
        [
            [
                (1.5, 1.85),
                (1.05, 2.1),
                (0.78, 1.6),
                (0.58, 0.5),
                (0.32, 0.05),
                (0.02, 0.18),
                (0.3, 0.32),
                (0.9, 0.06),
                (1.6, 0.0),
            ]
        ],
    ),
    'a': (
        1.0,
        [[(0.9, 0.88), (0.5, 1.0), (0.15, 0.58), (0.27, 0.1), (0.6, 0.18), (0.9, 0.9), (0.86, 0.2), (1.1, 0.0)]],
    ),
    'm': (
        1.5,
        [
            [
                (0, 0),
                (0.1, 0.95),
                (0.1, 0.45),
                (0.4, 1.0),
                (0.6, 0.7),
                (0.6, 0.0),
                (0.66, 0.6),
                (0.95, 1.0),
                (1.15, 0.7),
                (1.15, 0.15),
                (1.45, 0.0),
            ]
        ],
    ),
    'b': (
        0.95,
        [
            [
                (0, 0),
                (0.24, 1.2),
                (0.36, 2.0),
                (0.16, 1.9),
                (0.1, 0.3),
                (0.4, 0.0),
                (0.75, 0.4),
                (0.52, 0.95),
                (0.3, 0.7),
                (1.0, 0.85),
            ]
        ],
    ),
    'o': (0.9, [[(0.5, 1.0), (0.15, 0.6), (0.3, 0.05), (0.7, 0.3), (0.7, 0.85), (0.5, 1.0), (0.95, 0.8)]]),
    'r': (0.72, [[(0, 0.1), (0.12, 0.98), (0.12, 0.5), (0.4, 1.0), (0.7, 0.82)]]),
    'g': (
        1.0,
        [
            [
                (0.9, 0.88),
                (0.5, 1.0),
                (0.15, 0.58),
                (0.3, 0.1),
                (0.65, 0.2),
                (0.9, 0.95),
                (0.8, -0.3),
                (0.5, -0.9),
                (0.2, -0.6),
                (0.6, -0.1),
                (1.1, 0.1),
            ]
        ],
    ),
    'h': (
        1.0,
        [
            [
                (0, 0),
                (0.25, 1.3),
                (0.36, 2.0),
                (0.16, 1.9),
                (0.08, 0.0),
                (0.2, 0.6),
                (0.5, 1.0),
                (0.7, 0.7),
                (0.7, 0.15),
                (1.0, 0.0),
            ]
        ],
    ),
    'i': (0.5, [[(0, 0.1), (0.1, 0.95), (0.12, 0.15), (0.45, 0.0)], [(0.16, 1.38), (0.2, 1.52)]]),
    'n': (1.0, [[(0, 0), (0.1, 0.95), (0.1, 0.45), (0.45, 1.0), (0.65, 0.7), (0.65, 0.15), (0.95, 0.0)]]),
}


def _spline(P, n=4):
    """Spline through all points (Catmull-Rom), n points per segment"""
    P = [Vector(q) for q in P]
    out = []
    for i in range(len(P) - 1):
        p0, p1, p2, p3 = P[max(i - 1, 0)], P[i], P[i + 1], P[min(i + 2, len(P) - 1)]
        for k in range(n):
            t = k / n
            out.append(
                0.5
                * (
                    (2 * p1)
                    + (-p0 + p2) * t
                    + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                    + (-p0 + 3 * p1 - 3 * p2 + p3) * t**3
                )
            )
    return out + [P[-1]]


def build_script(b, body):
    """Raised Lamborghini script on the small rear plaque: projected onto the plaque surface point by point"""
    q = SCRIPT_R
    u_ = q['unit']
    y = q['y']
    r = body.ray((0, y, -3.4), (0, 0, 1))
    z = r[0].z if r and r[0].z < -2.0 else -2.25
    st = Stat('rear lettering')
    pl = draped(body, (0, y, z), (-1, 0, 0), (0, 1, 0), (0, 0, -1), 0.3, st, 0.05)
    W = sum(SCRIPT_GLYPH[ch][0] + 0.08 for ch in q['text'])
    x = -W / 2
    for ch in q['text']:
        wd, strokes = SCRIPT_GLYPH[ch]
        for sk in strokes:
            pts = [
                ((x + px + q['slant'] * py) * u_ * q['wide'], (py - 0.55) * u_)
                for px, py in ((p_.x, p_.y) for p_ in _spline(sk, 4 if len(sk) > 2 else 1))
            ]
            v, f = stroke_solid(pts, q['stroke'], pl, 0.0022, 0.0008)
            b.add(v, f, 'M_chrome', fixed=True)
        x += wd + 0.08
    print(st)


# Black parallelogram air vent above and behind the rear wheel arch: measured vent_a..d (a, d on the arch edge, b, c
# further out), number of fine louvers inside
ARCH_VENT = dict(
    pts=[(0.990, 0.616, -1.720), (0.990, 0.664, -1.731), (1.005, 0.756, -1.613), (1.006, 0.743, -1.568)], slats=7
)


def build_arch_vent(b, body):
    """Press the four measured points onto the body from the side and apply a black parallelogram with a few fine
    louvers inside; one on each side
    """
    q = ARCH_VENT
    st = Stat('wheel arch vent')
    pa, pb, pc, pd = [Vector(p_) for p_ in q['pts']]
    for side in (-1, 1):

        def P(u, v, w):  # u along the short side (a→b), v along the long side (a→d)
            g = pa.lerp(pb, u).lerp(pd.lerp(pc, u), v)
            r = body.ray((side * 1.6, g.y, g.z), (-side, 0, 0))
            if r and abs(abs(r[0].x) - g.x) < 0.05:
                st.hit += 1
                return r[0] + Vector((side * w, 0, 0))
            st.miss += 1
            return Vector((side * (g.x + w), g.y, g.z))

        # Small mesh that hugs the surface (double-sided, so it stays visible if another body reverses its orientation)
        def patch(u0, u1, v0, v1, w, nu, nv, mat):
            V = [P(lerp(u0, u1, i / nu), lerp(v0, v1, j / nv), w) for j in range(nv + 1) for i in range(nu + 1)]
            k = nu + 1
            F = [(j * k + i, j * k + i + 1, (j + 1) * k + i + 1, (j + 1) * k + i) for j in range(nv) for i in range(nu)]
            b.add(V, F, mat, fixed=True)
            b.add(V, [f_[::-1] for f_ in F], mat, fixed=True)

        patch(0, 1, 0, 1, 0.002, 5, 8, 'M_black')
        for k in range(q['slats']):
            v0 = (k + 0.55) / q['slats']
            patch(0.06, 0.94, v0, v0 + 0.16 / q['slats'], 0.0032, 5, 1, 'M_carbon_matte')
    print(st)


# ============================ Main ============================
C.reset()
body = Body(None if args.no_fit else args.body)
print('body:', body.path or 'no body file, parts placed on stand-in surfaces from the hard points', f'({body.n} faces)')
build_wing()
build_mirror(1, body)
build_mirror(-1, body)
build_exhaust(body)
build_engine()
tb = Builder()
build_plate(tb, body, PLATE_F, True)
build_plate(tb, body, PLATE_R, False)
build_badge(tb, body)
build_script(tb, body)
project_sv(body, 1, tb)
project_sv(body, -1, tb)
build_arch_vent(tb, body)
trim = C.empty('trim', (0, 0, 0))
tb.build('trim_mesh', trim, angle=30)
C.export(args.out)
