"""Door cards (driver's side; the passenger side is mirrored). Drawn in the panel's unrolled coordinates (s=z forward,
t=y up), then mapped onto the trim surface at x≈0.74.
The nodes doorcard_L/R have their origin on the door hinge axis and zero rest rotation; the child nodes handle_in_L/R
are the door release handles.
"""

import math
import numpy as np
import common as C
from . import kit as K
from .kit import A

# ================= Parameters =================
X_IN = 0.742  # Trim surface (the side facing the cabin)
X_TOP, X_BOT = 0.797, 0.878  # Outer side of the panel (against the door's inner frame): at the beltline, at the bottom
Y_BOT = 0.345  # Bottom of the panel (above the sill)
WAIST = lambda z: 0.757 - 0.143 * (z - 0.66)  # Beltline height (lower edge of the side window)
# Panel outline; points with y=0 mean "use the beltline height"
OUTLINE = [(-0.215, 0), (0.95, 0), (1.04, 0.60), (0.74, Y_BOT), (-0.125, Y_BOT), (-0.21, 0.60)]
# Large recessed Alcantara panel in the center
PANEL = [(0.62, 0.575), (0.48, 0.705), (-0.06, 0.790), (-0.175, 0.668), (-0.085, 0.566), (0.42, 0.549)]
RECESS = 0.011  # Recess depth of the large panel
ARM = dict(z0=-0.185, z1=0.445, y0=0.553, y1=0.536, out0=0.056, out1=0.03, th=0.06)  # Sloping armrest
SPK = [(0.52, 0.40), (0.70, 0.385), (0.835, 0.47), (0.80, 0.56), (0.56, 0.55)]  # Woofer grille
TWEET = [(0.665, 0.705), (0.86, 0.678), (0.75, 0.630)]  # Tweeter grille
HANDLE = (0.655, 0.602)  # Position of the door release handle (z, y)
POCKET = dict(z0=-0.03, z1=0.47, y0=0.362, y1=0.445, out=0.034)  # Door pocket


class DoorSurf(K.Surf):
    """Trim surface of the door card: s = z, t = y; the normal points into the car (-x)"""

    def __init__(self):
        self.panel = K.rounded(PANEL, 0.018)

    def x0(self, z, y, recess=True):
        z = A(z)
        y = A(y)
        x = X_IN + 0.035 * np.clip((z - 0.5) / 0.5, 0, 1.2)
        # Curls outward at the beltline
        u = np.clip((y - (WAIST(z) - 0.055)) / 0.055, 0, 1.3)
        x = x + 0.030 * u * u
        if recess:
            pts = np.c_[z.ravel(), y.ravel()]
            d = K.dist_poly(pts, self.panel)
            ins = K.inside(pts, self.panel)
            k = np.where(ins, np.clip(d / 0.012, 0, 1), 0.0)
            k = k * k * (3 - 2 * k)
            x = x + (RECESS * k).reshape(x.shape)
        return x

    def P(self, s, t):
        s = A(s)
        t = A(t)
        return np.stack([self.x0(s, t), t, s], -1)


def build_left():
    S = DoorSurf()
    part = K.Part('doorcard_L', (0, 0, 0))
    CARB, AL, BLK, RED, ST, LL, MET = (
        'M_int_carbon',
        'M_alcantara',
        'M_int_black',
        'M_int_accent',
        'M_stitch',
        'M_leather_light',
        'M_int_metal',
    )
    out = A([(z, y if y else WAIST(z)) for z, y in OUTLINE])
    o = K.resample(K.rounded(out, [0.02, 0.03, 0.05, 0.05, 0.04, 0.05]), 0.02, True)
    # ---------- Base panel (carbon fiber) + side walls all around ----------
    pan = K.resample(S.panel, 0.012, True)
    ex = [pan, K.offset(K.ccw(pan), 0.013, True), K.offset(K.ccw(pan), -0.006, True), K.offset(K.ccw(pan), 0.006, True)]
    spk = K.rounded(SPK, 0.012)
    twe = K.rounded(TWEET, 0.008)
    P, F = K.plate(S, o, 0.0, holes=[spk, twe], step=0.022, extra=ex)
    part.add(CARB, (P, F))
    oc = K.ccw(o)
    n = len(oc)
    a = S.at(oc[:, 0], oc[:, 1], 0.0)
    b = a.copy()
    b[:, 0] = np.maximum(a[:, 0] + 0.012, np.interp(oc[:, 1], [Y_BOT, 0.88], [X_BOT, X_TOP]))
    part.add(BLK, (np.vstack([a, b]), [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]))
    # Flange running outward and down from the bottom of the panel: covers the gap between the door card and the sill
    # (so the outside is not visible from the cabin)
    zz = np.linspace(-0.12, 0.735, 12)
    part.add(
        BLK,
        K.grid(
            lambda u, v: np.stack(
                [S.x0(u, np.full_like(u, Y_BOT), False) + 0.004 + v * 0.105, Y_BOT + 0.004 - v * 0.062, u], -1
            ),
            zz,
            np.array([0.0, 0.5, 1.0]),
        ),
    )
    # ---------- Large center Alcantara panel (recessed) ----------
    pad = K.Pad(S, K.offset(K.ccw(S.panel), 0.010, True), H=0.0045, R=0.008, step=0.02, bury=0.001)
    part.add(AL, pad.build())
    part.add(
        ST, K.stitches(S, K.offset(K.ccw(S.panel), 0.020, True), base=pad.height, closed=True, length=0.005, gap=0.003)
    )
    # Ambient lighting: a thin light strip along the top edge and the rear point of the large panel
    amb = K.rounded([PANEL[0], PANEL[1], PANEL[2], PANEL[3], PANEL[4]], 0.018, closed=False)
    part.add('M_ambient', K.band(S, K.offset(amb, -0.0035), 0.004, 0.0015, base=0.0, n=3, embed=0.0005, step=0.012))
    # ---------- Beltline: top of the window ledge + seal ----------
    zs = np.linspace(-0.215, 0.95, 40)

    def sill(u, v):
        z = zs[0] + (zs[-1] - zs[0]) * u
        y = WAIST(z)
        x1 = S.x0(z, y, False)
        return np.stack([x1 + v * (X_TOP + 0.006 - x1), y + 0.004 * np.sin(v * math.pi) * 0, z], -1)

    part.add(BLK, K.grid(sill, np.linspace(0, 1, 40), np.linspace(0, 1, 3)))
    # Seal on the inside of the glass
    part.add(
        BLK,
        K.sweep(
            [(X_TOP + 0.004, WAIST(z) + 0.004, z) for z in zs],
            [(-0.006, -0.006), (0.004, -0.006), (0.004, 0.006), (-0.006, 0.006)],
        ),
    )
    part.add(ST, K.stitches(S, [(z, WAIST(z) - 0.062) for z in (-0.20, 0.93)], base=0.0003))
    # ---------- Armrest ----------
    a_ = ARM
    zz = np.linspace(a_['z0'], a_['z1'], 34)
    rings = []
    for z in zz:
        # Tapers at both ends
        k = (z - a_['z0']) / (a_['z1'] - a_['z0'])
        y = a_['y0'] + (a_['y1'] - a_['y0']) * k
        e = math.sin(min(k, 1 - k, 0.12) / 0.12 * math.pi / 2) ** 0.6
        p = (a_['out0'] + (a_['out1'] - a_['out0']) * k) * max(e, 0.02)
        xb = float(S.x0(z, y - 0.02, False)) + 0.004
        th = a_['th'] * (0.55 + 0.45 * e)
        prof = [
            (xb, y + 0.004),
            (xb - p * 0.55, y + 0.003),
            (xb - p * 0.9, y - 0.002),
            (xb - p, y - 0.012),
            (xb - p * 0.97, y - 0.024),
            (xb - p * 0.78, y - 0.036),
            (xb - p * 0.4, y - th * 0.82),
            (xb, y - th),
        ]
        rings.append([(x, yy, z) for x, yy in prof])
    part.add(AL, K.loft(rings, flip=False))
    arm_y = lambda z: a_['y0'] + (a_['y1'] - a_['y0']) * (z - a_['z0']) / (a_['z1'] - a_['z0'])
    stp = [
        (
            float(S.x0(z, arm_y(z), False))
            + 0.004
            - (a_['out0'] + (a_['out1'] - a_['out0']) * (z - a_['z0']) / (a_['z1'] - a_['z0'])) * 0.80,
            arm_y(z) + 0.0009,
            z,
        )
        for z in np.linspace(a_['z0'] + 0.07, a_['z1'] - 0.07, 30)
    ]
    # Stitching on top of the armrest

    class Up(K.Surf):
        def P(self, s, t):
            s = A(s)
            t = A(t)
            return np.stack([s, np.interp(t, [p[2] for p in stp], [p[1] for p in stp]), t], -1)

        def N(self, s, t):
            return np.broadcast_to(A([0, 1.0, 0]), np.shape(s) + (3,))

    sp, sf = K.stitches(Up(), [(p[0], p[2]) for p in stp], base=0.0)
    part.add(ST, (sp, [f[::-1] for f in sf]))
    # Light-colored leather trim strip below the armrest
    part.add(
        LL,
        K.band(
            S,
            [(z, arm_y(z) - a_['th'] - 0.012) for z in np.linspace(a_['z0'] + 0.03, a_['z1'] + 0.05, 12)],
            0.016,
            0.004,
            base=0.0,
            embed=0.002,
        ),
    )
    # ---------- Door pull (horizontal bar below the front of the armrest) ----------
    xg = X_IN
    path = [
        (xg + 0.004, 0.487, 0.285),
        (xg - 0.022, 0.485, 0.300),
        (xg - 0.030, 0.482, 0.33),
        (xg - 0.030, 0.479, 0.43),
        (xg - 0.022, 0.477, 0.462),
        (xg + 0.006, 0.476, 0.478),
    ]
    cs = [(0.011 * math.cos(a), 0.0075 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 10, endpoint=False)]
    part.add(MET, K.sweep(path, cs, up=(0, 1, 0)))
    part.add(
        BLK, K.extrude(S, K.rounded([(0.265, 0.460), (0.50, 0.450), (0.50, 0.504), (0.265, 0.514)], 0.012), 0.0, 0.002)
    )
    # ---------- Speaker grilles (polygonal, perforated) ----------
    for poly, pitch, r in ((spk, 0.0145, 0.0048), (twe, 0.0115, 0.0036)):
        lo, hi = poly.min(0), poly.max(0)
        holes = []
        for j, yy in enumerate(np.arange(lo[1], hi[1], pitch * 0.866)):
            for xx in np.arange(lo[0] + (pitch / 2 if j % 2 else 0), hi[0], pitch):
                if K.inside(A([(xx, yy)]), poly)[0] and K.dist_poly(A([(xx, yy)]), poly)[0] > r + 0.006:
                    holes.append(K.ngon((xx, yy), r, 6, math.pi / 6))
        part.add(MET, K.plate(S, K.offset(K.ccw(poly), 0.002, True), -0.003, holes=holes, thick=0.004))
        part.add(BLK, K.plate(S, poly, -0.008))  # Dark backing behind the holes
        part.add(BLK, K.band(S, K.ccw(poly), 0.008, 0.003, base=-0.001, closed=True, n=5, embed=0.003))  # Grille frame
    # ---------- Door pocket ----------
    q = POCKET
    wall = K.rounded(
        [(q['z0'], q['y0']), (q['z1'], q['y0'] + 0.012), (q['z1'] + 0.03, q['y1']), (q['z0'] - 0.02, q['y1'] + 0.012)],
        0.014,
    )
    part.add(CARB, K.extrude(S, wall, q['out'] - 0.005, q['out']))
    part.add(
        BLK,
        K.band(
            S,
            K.rounded(
                [
                    (q['z0'] - 0.02, q['y1'] + 0.006),
                    (q['z0'], q['y0'] + 0.004),
                    (q['z1'], q['y0'] + 0.016),
                    (q['z1'] + 0.03, q['y1'] - 0.004),
                ],
                0.012,
                closed=False,
            ),
            0.008,
            0.0,
            base=0.0,
            n=2,
            embed=0,
            taper=False,
        ),
    )
    # Bottom and both ends of the pocket: from the panel surface out to the outer wall
    rim = K.resample(
        K.rounded(
            [
                (q['z0'] - 0.02, q['y1'] + 0.012),
                (q['z0'], q['y0']),
                (q['z1'], q['y0'] + 0.012),
                (q['z1'] + 0.03, q['y1']),
            ],
            0.014,
            closed=False,
        ),
        0.02,
    )

    def pk(u, v):
        i = np.clip((u * (len(rim) - 1)).astype(int), 0, len(rim) - 1)
        return S.at(rim[i, 0], rim[i, 1], v * q['out'])

    us = np.linspace(0, 1, len(rim))
    gp, gf = K.grid(pk, us, np.linspace(0, 1, 2))
    part.add(CARB, (gp, gf))
    part.add(BLK, (gp, [f[::-1] for f in gf]))
    # Light-colored border along the pocket opening
    part.add(
        LL,
        K.band(
            S,
            [(q['z0'] - 0.018, q['y1'] + 0.010), (q['z1'] + 0.028, q['y1'] - 0.002)],
            0.010,
            0.003,
            base=q['out'] - 0.001,
            n=5,
            embed=0.004,
        ),
    )
    # ---------- Small nameplate ----------
    # Carbon fiber base + thin red and white lines + two screws
    c = A((0.06, 0.665))
    ang = -0.145
    ca, sa = math.cos(ang), math.sin(ang)
    R2 = lambda pts: [(c[0] + x * ca - y * sa, c[1] + x * sa + y * ca) for x, y in pts]
    hp = pad.height
    pl = R2([(-0.046, 0), (-0.038, 0.011), (0.038, 0.011), (0.046, 0), (0.038, -0.011), (-0.038, -0.011)])
    part.add(CARB, K.Pad(S, pl, H=0.0022, R=0.0015, step=0.02, base=lambda s, t: hp(s, t) - 0.0003, bury=0.0).build())
    part.add(
        RED,
        K.band(
            S,
            R2([(-0.006, -0.0045), (0.030, -0.0045)]),
            0.0018,
            0.0006,
            base=lambda s, t: hp(s, t) + 0.0019,
            n=2,
            embed=0,
            taper=False,
        ),
    )
    part.add(
        LL,
        K.band(
            S,
            R2([(-0.030, -0.0045), (-0.008, -0.0045)]),
            0.0018,
            0.0006,
            base=lambda s, t: hp(s, t) + 0.0019,
            n=2,
            embed=0,
            taper=False,
        ),
    )
    # A row of small geometric blocks instead of text
    for k2, wdt in enumerate((0.006, 0.004, 0.006, 0.005, 0.006, 0.004, 0.005, 0.006)):
        part.add(
            RED,
            K.band(
                S,
                R2([(-0.030 + k2 * 0.0078, 0.0025), (-0.030 + k2 * 0.0078 + wdt, 0.0025)]),
                0.0055,
                0.0006,
                base=lambda s, t: hp(s, t) + 0.0019,
                n=2,
                embed=0,
                taper=False,
            ),
        )
    for sx in (-0.040, 0.040):
        part.add(MET, K.extrude(S, K.ngon(R2([(sx, 0)])[0], 0.0022, 8), RECESS * 0 + 0.005, 0.0075, cap0=False))
    # ---------- Red door light on the rear end face + handle base ----------
    part.add(RED, K.box((0.845, 0.50, -0.2125), (0.035, 0.05, 0.012)))
    part.add(BLK, K.Pad(S, K.ngon(HANDLE, 0.030, 6, 0.1), H=0.004, R=0.004, step=0.03, bury=0.0).build())
    # ---------- Door release handle (separate node) ----------
    hx = float(S.x0(HANDLE[0], HANDLE[1])) - 0.004
    hpos = A((hx, HANDLE[1], HANDLE[0]))
    hpart = K.Part('handle_in_L', hpos)
    hpart.add(MET, K.box(hpos + A((-0.008, 0, 0)), (0.012, 0.020, 0.052)))
    hpart.add(RED, K.box(hpos + A((-0.0145, 0, 0)), (0.0016, 0.006, 0.040)))
    return part, hpart, hpos


def build(pivot):
    part, hpart, hpos = build_left()
    piv = A(pivot)
    part.origin = piv
    for m in part.geo:
        part.geo[m][0] = [p - piv for p in part.geo[m][0]]
    for side, sg in (('L', 1), ('R', -1)):
        node = C.empty('doorcard_' + side, (sg * piv[0], piv[1], piv[2]))
        rel = hpos - piv
        hn = C.empty('handle_in_' + side, (sg * rel[0], rel[1], rel[2]), node)
        if sg == 1:
            objs = part.finish(C, node, smooth_angle=35)
            hobjs = hpart.finish(C, hn, smooth_angle=30)
        else:
            L = bpy_objs['L']
            for o in L[0]:
                C.mirrored(o, o.name.replace('_L', '_R'), node)
            for o in L[1]:
                C.mirrored(o, o.name.replace('_L', '_R'), hn)
            continue
        bpy_objs['L'] = (objs, hobjs)


bpy_objs = {}
