"""Cabin lining: carpet, sills, kick panels, rear bulkhead, B-pillar / shoulder trim, headliner, A-pillar trim, sun
visors, rear-view mirror, seat belts.
Everything is in whole-car coordinates. Symmetric parts are written for the left side (+x) only and copied to the right
with mirror=True. All faces point into the cabin.
"""

import math
import numpy as np
from mathutils import Vector
from mathutils.geometry import tessellate_polygon
from .revuelto_text import OUTLINES

TEXT_W, TEXT_H = 0.208, 0.0225  # Illuminated sill lettering: total width, letter height
import common as C
from . import kit as K
from .kit import A
from .seat import belt_path

# ================= Parameters (from the cabin space in CONTRACT) =================
# Floor
FLOOR_Y = 0.15
Z_REAR, Z_FRONT = -0.45, 1.35
SILL_X, SILL_Y = 0.66, 0.33  # Inner face of the sill, top of the sill
ROOF_C, ROOF_E, ROOF_HW = 1.115, 1.075, 0.50  # Headliner: height at the center, height at the edges, half-width
Z_ROOF_F = 0.28  # Front edge of the headliner (at the center)
Z_JAMB = -0.236  # Rear edge of the door opening (the B-pillar trim starts here and runs rearward)
WIN = dict(y0=0.875, y1=1.045, hw0=0.40, hw1=0.365)  # Rear window opening (in the rear bulkhead)
MIRROR = (0, 1.06, 0.36)  # Center of the rear-view mirror
# Inner surface of the side wall, x(y)
Xs = lambda y: np.interp(y, [SILL_Y, 0.82, 0.87, 1.0, ROOF_E], [0.735, 0.735, 0.745, 0.585, ROOF_HW])


def zr(y):
    """Rear wall z(y): bulkhead -0.45 (y 0.2) → -0.58 (y 0.95), above it the rear window plane up to -0.70 (y 1.06)"""
    y = A(y)
    return np.where(
        y <= 0.86,
        -0.45 - (np.clip(y, 0.2, None) - 0.2) * 0.1733,
        -0.5644 - 0.016 * np.clip((y - 0.86) / 0.015, 0, 1) - (np.clip(y, 0.875, None) - 0.875) * 0.6486,
    )


QW = 0.07  # How far the shoulder trim has moved inward by the time it meets the rear wall


class RearSurf(K.Surf):
    def P(self, s, t):
        s = A(s)
        t = A(t)
        return np.stack([s, t, zr(t)], -1)


def build(seat_x):
    AL, CP, HL, BLK, LL, RED, ST, MET = (
        'M_alcantara',
        'M_carpet',
        'M_headliner',
        'M_int_black',
        'M_leather_light',
        'M_int_accent',
        'M_stitch',
        'M_int_metal',
    )
    carpet, head, trim, belts, mir = (
        K.Part('carpet'),
        K.Part('headliner'),
        K.Part('trim'),
        K.Part('belts'),
        K.Part('mirror_int', MIRROR),
    )

    # ---------- Floor, front wall of the footwells, sills ----------
    zs = np.linspace(Z_REAR, 1.22, 14)
    xs = np.linspace(-SILL_X, SILL_X, 8)
    carpet.add(CP, K.grid(lambda u, v: np.stack([v, np.full_like(u, FLOOR_Y), u], -1), zs, xs))
    toe = [(1.22, FLOOR_Y), (Z_FRONT, 0.40), (Z_FRONT, 0.82)]  # Front wall of the footwells (side view z, y)
    carpet.add(
        CP,
        K.grid(
            lambda u, v: np.stack(
                [v, np.interp(u, [0, 1, 2], [p[1] for p in toe]), np.interp(u, [0, 1, 2], [p[0] for p in toe])], -1
            ),
            np.array([0.0, 1, 2]),
            np.linspace(-0.76, 0.76, 6),
        ),
    )
    zl = np.linspace(Z_REAR - 0.03, Z_FRONT, 16)
    # Inner face of the sill
    carpet.add(
        CP,
        K.grid(lambda u, v: np.stack([np.full_like(u, SILL_X), v, u], -1), zl, np.array([FLOOR_Y, SILL_Y])),
        mirror=True,
    )

    def sill_top(u, v):
        x = np.interp(v, [0, 1], [SILL_X, 0.752])
        y = np.interp(v, [0, 1], [SILL_Y, SILL_Y + 0.008])
        return np.stack([x, y, u], -1)

    zt = np.linspace(Z_JAMB, 0.70, 10)
    carpet.add(CP, K.grid(sill_top, zt, np.array([0.0, 1])), mirror=True)
    # Illuminated REVUELTO on the carbon fiber sill strips (photos 07, 14): the strips are in exterior.glb, only the
    # lettering is here; it uses the material for lit icons, and lights.js turns it on when the door opens. One copy per
    # side, both readable from outside the car
    # Letters start one letter height from the crease; strip slope: x from .9397 to .8810, rise .0377; the strip climbs
    # 1.07 cm per meter toward the rear
    for sg in (1, -1):
        vv = np.array([-0.0587, 0.0377])
        vv /= np.linalg.norm(vv)
        o_ = np.array([0.9397, 0.2365 - 0.0107 * 0.236]) + vv * TEXT_H

        def pl(u, v):
            z = 0.236 + sg * (0.104 - TEXT_W * u)
            q = o_ + vv * v * TEXT_H + np.array([0.540, 0.842]) * 0.0012
            return Vector((sg * q[0], q[1] - 0.0107 * (z - 0.236), z))

        for rings in OUTLINES:
            P_ = [p for r in rings for p in r]
            T_ = tessellate_polygon([[Vector((*p, 0)) for p in r] for r in rings])
            Q_ = [pl(*p) for p in P_]
            up = lambda t: (Q_[t[1]] - Q_[t[0]]).cross(Q_[t[2]] - Q_[t[0]]).y > 0
            carpet.add('M_btn_lit', ([tuple(q) for q in Q_], [t if up(t) else t[::-1] for t in T_]))
    # Floor mats (with a light-colored border)
    mat = K.rounded([(0.46, 0.175), (1.06, 0.175), (1.17, 0.30), (1.17, 0.60), (1.06, 0.635), (0.46, 0.635)], 0.03)
    Fl = K.Plane((0, FLOOR_Y, 0), (0, 0, 1), (1, 0, 0))
    pd = K.Pad(Fl, mat, H=0.008, R=0.006, step=0.06, bury=0)
    carpet.add(CP, pd.build(), mirror=True)
    carpet.add(
        LL,
        K.band(
            Fl,
            K.offset(K.ccw(mat), 0.009, True),
            0.012,
            0.0025,
            base=pd.height,
            closed=True,
            n=5,
            embed=0.002,
            step=0.03,
        ),
        mirror=True,
    )
    # Kick panels (ahead of the door, from the sill up to below the dashboard) + the flange along the front edge of the
    # door opening
    kick = [
        (0.70, SILL_Y),
        (Z_FRONT, SILL_Y),
        (Z_FRONT, 0.82),
        (0.93, 0.82),
        (0.965, 0.715),
        (1.055, 0.60),
        (0.752, 0.342),
    ]
    # s = z, t = y; moves outward slightly toward the front
    Kp = K.Plane((0.722, 0, 0), (0, 0, 1), (0, 1, 0), bump=lambda s, t: -(s - 0.70) * 0.03)
    carpet.add(CP, K.plate(Kp, kick, 0.0), mirror=True)
    e = A(kick[3:] + [kick[0]])
    a = Kp.at(e[:, 0], e[:, 1], 0.0)
    b = a.copy()
    b[:, 0] = 0.80
    n = len(e)
    carpet.add(BLK, (np.vstack([a, b]), [(i, n + i, n + i + 1, i + 1) for i in range(n - 1)]), mirror=True)
    carpet.add(
        CP,
        K.grid(
            lambda u, v: np.stack([np.interp(v, [0, 1], [SILL_X, 0.722]), np.full_like(u, SILL_Y), u], -1),
            np.array([0.70, Z_FRONT]),
            np.array([0.0, 1]),
        ),
        mirror=True,
    )

    # Backing panel behind the front of the door: closes the gap between the kick panel and the front edge of the door
    # card (hidden inside the door card when the door is closed)
    c2 = b + A([0, 0.05, -0.055])
    c2[-1] = b[-1] + A([0, 0.012, -0.07])
    carpet.add(BLK, (np.vstack([b, c2]), [(i, n + i, n + i + 1, i + 1) for i in range(n - 1)]), mirror=True)

    # ---------- Rear wall: bulkhead + rear window opening ----------
    R = RearSurf()
    ys = np.r_[np.linspace(FLOOR_Y, 0.86, 10), np.linspace(0.875, ROOF_E, 6)]
    outl = [(float(Xs(y)) - QW, y) for y in ys] + [(-(float(Xs(y)) - QW), y) for y in ys[::-1]]
    win = K.rounded(
        [(-WIN['hw0'], WIN['y0']), (WIN['hw0'], WIN['y0']), (WIN['hw1'], WIN['y1']), (-WIN['hw1'], WIN['y1'])], 0.03
    )
    trim.add(AL, K.plate(R, outl, 0.0, holes=[win], step=0.09))
    # Rear window frame
    trim.add(BLK, K.band(R, K.ccw(win), 0.022, 0.006, base=-0.001, closed=True, n=5, embed=0.004, step=0.03))
    # Inner walls of the window opening (reaching back to the glass)
    wc = K.ccw(win)
    n = len(wc)
    a = R.at(wc[:, 0], wc[:, 1], 0.0)
    b = a + A([0, 0, -0.035])
    trim.add(BLK, (np.vstack([a, b]), [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]))
    # Storage ledge between the two seats (meets the rear end of the center tunnel)

    def boxo(c, s, m):
        trim.add(m, K.box(c, s))

    boxo((0, 0.32, -0.475), (0.264, 0.34, 0.17), AL)
    Sh = K.Plane((0, 0.49, 0), (0, 0, 1), (1, 0, 0))  # Top surface: s = z, t = x
    tray = K.rounded([(-0.545, -0.118), (-0.405, -0.118), (-0.405, 0.118), (-0.545, 0.118)], 0.02)
    tp = K.Pad(Sh, tray, H=0.004, R=0.006, step=0.05, bury=0)
    trim.add(CP, tp.build())
    # Light-colored border around the top
    trim.add(LL, K.band(Sh, K.ccw(tray), 0.010, 0.012, base=0.0, closed=True, n=5, embed=0.001, step=0.02))
    trim.add(ST, K.stitches(Sh, K.offset(K.ccw(tray), -0.0085, True), base=0.0005, closed=True))

    # Shoulder trim / B-pillar (from the rear edge of the door opening to the rear wall)
    def quarter(u, v):
        z1 = zr(v)
        kk = np.clip((Z_JAMB - (Z_JAMB + (z1 - Z_JAMB) * u)) / (Z_JAMB - z1), 0, 1)
        z = Z_JAMB + (z1 - Z_JAMB) * u
        return np.stack([Xs(v) - QW * kk**2, v, z], -1)

    yq = np.r_[np.linspace(FLOOR_Y, 0.80, 8), np.linspace(0.84, ROOF_E, 7)]
    trim.add(AL, K.grid(quarter, np.linspace(1, 0, 9), yq), mirror=True)
    # Flange along the rear edge of the door opening
    trim.add(
        BLK,
        K.grid(lambda u, v: np.stack([Xs(v) + u, v, np.full_like(u, Z_JAMB)], -1), np.array([0.0, 0.045]), yq[1:]),
        mirror=True,
    )
    trim.add(RED, K.stitches(K.Plane((0, 0, 0), (0, 0, 1), (0, 1, 0)), [(0, 0), (0, 0)], base=0.0)) if False else None
    # Seat belt outlet in the B-pillar trim: about as high as the top of the seat's shoulder bolster (photo 10)
    ring_p = A((float(Xs(0.90)) - 0.010, 0.90, -0.345))
    trim.add(BLK, K.box(ring_p, (0.030, 0.030, 0.075)), mirror=True)
    trim.add('M_int_gloss', K.box(ring_p + A((-0.014, 0.0, 0.0)), (0.006, 0.012, 0.058)), mirror=True)

    # ---------- Headliner ----------
    zf = lambda x: Z_ROOF_F - 0.05 * (x / ROOF_HW) ** 2  # Front edge (further back at the sides)

    def roof(u, v):
        z0 = float(zr(ROOF_E))
        z = z0 + (zf(u * ROOF_HW) - z0) * v
        hw = np.where(z >= Z_JAMB, ROOF_HW, ROOF_HW - QW * np.clip((Z_JAMB - z) / (Z_JAMB - z0), 0, 1) ** 2)
        g = np.clip((z - z0) / 0.09, 0, 1)
        g = g * g * (3 - 2 * g)
        f = np.clip((z - (zf(u * ROOF_HW) - 0.12)) / 0.12, 0, 1)
        g = g - 0.42 * f * f
        return np.stack([u * hw, ROOF_E + (ROOF_C - ROOF_E) * (1 - u * u) * g, z], -1)

    vs = np.unique(np.r_[np.linspace(0, 0.12, 6), np.linspace(0.12, 1, 14)])
    head.add(HL, K.grid(roof, np.linspace(-1, 1, 21), vs))

    # Side rails (above the doors): edge of the headliner → inside of the window's upper edge
    def rail(u, v):
        y = ROOF_E - (ROOF_E - 1.0) * u
        return np.stack([Xs(y) - 0.012 * np.sin(u * math.pi), y, Z_JAMB + (zf(ROOF_HW) - Z_JAMB) * v], -1)

    head.add(HL, K.grid(rail, np.linspace(0, 1, 5), np.linspace(0, 1, 6)), mirror=True)
    # Seal under the side rail
    head.add(
        BLK,
        K.grid(
            lambda u, v: np.stack([Xs(1.0) + 0.03 * u, 1.0 + 0.004 * u, Z_JAMB + (zf(ROOF_HW) - Z_JAMB) * v], -1),
            np.array([0.0, 1]),
            np.linspace(0, 1, 6),
        ),
        mirror=True,
    )

    # Front header: the front edge of the headliner runs forward and slightly down to the top edge of the windshield
    def header(u, v):
        p = roof(u, np.ones_like(u))
        p[..., 1] -= 0.004 * v
        p[..., 2] += 0.022 * v
        return p

    head.add(HL, K.grid(header, np.linspace(-1, 1, 21), np.array([0.0, 0.5, 1.0])))
    # Overhead light console in the center + two reading lights
    # Underside of the headliner: s = x, t = z, normal pointing down
    Rf = K.Plane((0, ROOF_C - 0.001, 0), (1, 0, 0), (0, 0, 1))
    pod = K.rounded([(-0.085, -0.02), (0.085, -0.02), (0.065, 0.14), (-0.065, 0.14)], 0.02)
    pp = K.Pad(Rf, pod, H=0.016, R=0.012, step=0.03, bury=0, base=lambda s, t: (ROOF_C - ROOF_E) * (s / ROOF_HW) ** 2)
    head.add(BLK, pp.build())
    for sx in (-0.038, 0.038):
        head.add('M_btn_lit', K.extrude(Rf, K.ngon((sx, 0.05), 0.017, 12), 0.016, 0.0175, cap0=False))
        head.add(
            MET,
            K.band(
                Rf, K.ngon((sx, 0.05), 0.019, 16), 0.004, 0.002, base=0.0165, closed=True, n=3, embed=0.001, step=0.006
            ),
        )
    head.add(
        'M_int_gloss',
        K.extrude(
            Rf,
            K.rounded([(-0.03, 0.095), (0.03, 0.095), (0.03, 0.118), (-0.03, 0.118)], 0.004),
            0.016,
            0.0172,
            cap0=False,
        ),
    )
    # Sun visors
    for sg in (1, -1):
        c = A((sg * 0.30, 1.090, 0.125))
        r = K.rot_x(0.10) @ K.rot_z(sg * -0.19)
        Vs = K.Plane(c + r @ A((0, -0.008, 0)), r @ A((1, 0, 0)), r @ A((0, 0, 1)))
        v_o = K.rounded([(-0.15, -0.055), (0.15, -0.055), (0.15, 0.055), (-0.15, 0.055)], 0.018)
        vp = K.Pad(Vs, v_o, H=0.012, R=0.011, step=0.04, bury=0)
        head.add(AL, vp.build())
        head.add(ST, K.stitches(Vs, K.offset(K.ccw(v_o), 0.012, True), base=vp.height, closed=True))
        head.add(BLK, K.box(c + r @ A((sg * 0.135, 0.004, 0.04)), (0.02, 0.02, 0.02), r))

    # ---------- A-pillar trim ----------
    # Fills the area between the side edge of the windshield and the side window's daylight opening; leaves room for the
    # fixed triangular window near the dashboard
    # W: side edge of the windshield
    W = A(
        [
            (0.598, 1.112, 0.30),
            (0.593, 1.10, 0.415),
            (0.617, 1.07, 0.561),
            (0.649, 1.03, 0.709),
            (0.685, 0.98, 0.86),
            (0.715, 0.93, 1.00),
            (0.747, 0.88, 1.129),
            (0.784, 0.83, 1.243),
        ]
    )
    # Lw: upper edge of the side window, continuing forward as the upper edge of the triangular window
    Lw = A(
        [
            (0.602, 1.004, 0.20),
            (0.605, 1.00, 0.239),
            (0.61, 0.986, 0.345),
            (0.625, 0.964, 0.451),
            (0.65, 0.932, 0.556),
            (0.68, 0.889, 0.66),
            (0.705, 0.868, 0.80),
            (0.74, 0.838, 0.98),
            (0.778, 0.815, 1.19),
        ]
    )

    def along(pts, v):
        d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
        q = v * d[-1]
        return np.stack([np.interp(q, d, pts[:, k]) for k in range(3)], -1)

    def apil(u, v):
        lo, hi = along(Lw, v), along(W, v)
        p = lo + (hi - lo) * u[..., None]
        p[..., 0] -= 0.016 + 0.024 * np.sin(u * math.pi)
        return p

    trim.add(AL, K.grid(apil, np.linspace(0, 1, 7), np.linspace(0, 1, 16), flip=True), mirror=True)
    # Flange on the lower edge (to the glass)
    trim.add(
        BLK,
        K.grid(
            lambda u, v: along(Lw, v) + np.stack([-0.016 * (1 - u), 0 * u, 0 * u], -1),
            np.array([0.0, 1]),
            np.linspace(0, 1, 16),
            flip=True,
        ),
        mirror=True,
    )
    # Flange on the upper edge (to the windshield)
    trim.add(
        BLK,
        K.grid(
            lambda u, v: along(W, v) + np.stack([-0.016 * u, 0 * u, 0 * u], -1),
            np.array([0.0, 1]),
            np.linspace(0, 1, 16),
        ),
        mirror=True,
    )

    # ---------- Rear-view mirror + sensor housing ----------
    # Turned slightly toward the driver
    mc = A(MIRROR)
    rm = K.rot_y(0.14) @ K.rot_x(-0.10)
    Mf = K.Plane(mc + rm @ A((0, 0, -0.014)), rm @ A((-1, 0, 0)), rm @ A((0, 1, 0)))  # The mirror faces rearward (-z)
    m_o = K.rounded([(-0.105, -0.026), (0.105, -0.026), (0.098, 0.028), (-0.098, 0.028)], 0.016)
    mir.add('M_mirror', K.plate(Mf, K.offset(K.ccw(m_o), 0.003, True), 0.0006))
    mir.add(
        BLK,
        K.band(Mf, K.offset(K.ccw(m_o), 0.0, True), 0.008, 0.0025, base=0.0, closed=True, n=5, embed=0.003, step=0.01),
    )
    # The back of the housing faces forward
    Mb = K.Plane(mc + rm @ A((0, 0, -0.014)), rm @ A((1, 0, 0)), rm @ A((0, 1, 0)))
    bk = K.Pad(Mb, K.offset(K.ccw([(-x, y) for x, y in m_o]), -0.004, True), H=0.022, R=0.02, step=0.03, bury=0)
    mir.add(BLK, bk.build())
    oc = K.ccw(m_o)
    n = len(oc)
    a = Mf.at(oc[:, 0], oc[:, 1], 0.0)
    b = Mf.at(oc[:, 0], oc[:, 1], -0.002)
    mir.add(BLK, (np.vstack([a, b]), [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]))
    mir.add(
        BLK,
        K.sweep(
            K.smooth_path([mc + A((0, 0.0, 0.012)), mc + A((0, 0.008, 0.035)), mc + A((0, 0.014, 0.06))], 5),
            [(0.011 * math.cos(a), 0.009 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 8, endpoint=False)],
            up=(1, 0, 0),
        ),
    )
    # Sensor housing (against the inside of the windshield's top edge)
    for c, sz in (
        ((0, mc[1] + 0.014, mc[2] + 0.03), (0.12, 0.028, 0.07)),
        ((0, mc[1] + 0.001, mc[2] + 0.085), (0.085, 0.024, 0.05)),
    ):
        mir.add(BLK, K.box(c, sz, K.rot_x(-0.26)))

    # ---------- Seat belts ----------
    sx = seat_x
    # Pillar outlet → top of the shoulder bolster → along the seat → outer lower anchor
    pb, wb = belt_path()
    off = A([sx, 0, 0])
    ctl = np.vstack(
        [
            [ring_p + A([-0.012, 0, 0]), (sx + 0.214, 0.908, -0.292)],
            pb + off,
            [(sx + 0.256, 0.300, -0.012), (sx + 0.264, 0.215, -0.04)],
        ]
    )
    wb = wb / np.linalg.norm(wb, axis=1)[:, None]
    wc = np.vstack([[(0.55, 0, 0.83), (0.80, 0, 0.60)], wb, [wb[-1], (0.55, 0, -0.8)]])
    bp = K.smooth_path(ctl, 5)
    wd = K.smooth_path(wc, 5)
    belts.add('M_belt', K.ribbon(bp, wd, 0.047), mirror=True)
    # The latch plate rests on the lower half of the shoulder pad: black sleeve + metal tongue hanging down
    i = int(np.argmin(np.abs(bp[:, 1] - 0.775) + (bp[:, 2] < -0.2) * 9))
    c = bp[i]
    d = bp[i + 1] - bp[i - 1]
    d /= np.linalg.norm(d)
    w = wd[i].copy()
    w -= d * (w @ d)
    w /= np.linalg.norm(w)
    nn = np.cross(w, d)
    nn *= np.sign(nn[2])
    rot = np.stack([w, d, nn], 1)
    if np.linalg.det(rot) < 0:
        rot[:, 0] *= -1
    belts.add(BLK, K.box(c + nn * 0.003, (0.058, 0.020, 0.013), rot), mirror=True)
    belts.add(MET, K.box(c + nn * 0.0075 + d * 0.034 - w * 0.011, (0.026, 0.050, 0.003), rot), mirror=True)
    belts.add(BLK, K.box(c + nn * 0.0078 + d * 0.046 - w * 0.011, (0.012, 0.010, 0.0034), rot), mirror=True)
    belts.add(BLK, K.box((sx + 0.262, 0.19, -0.04), (0.03, 0.08, 0.05)), mirror=True)  # Lower anchor

    for part in (carpet, head, trim, belts, mir):
        node = C.empty(part.name, tuple(part.origin))
        part.finish(C, node, smooth_angle=38)
