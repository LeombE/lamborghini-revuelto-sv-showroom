"""SV carbon fiber bucket seat. Built in seat-local coordinates (x=0 is the seat centerline, y/z match the whole car) as
the driver's seat; the passenger seat is mirrored.
Method: side profile (centerline) + width and bolster height along it → one-piece solid shell; the padding outlines are
drawn on the unrolled surface (s, t) and then mapped onto it.
The outlines and borders of the backrest, shoulder pads and headrest are all measured: official press photos 31 and 23
(passenger seat seen through the windshield) and 10 (looking in through the driver's door). The two views agree to
within about half a centimeter.
"""

import math
import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import gaussian_filter1d
import common as C
from . import kit as K
from .kit import A

# ================= Parameters =================
# Shell centerline (side view, z forward / y up): comes up from below the front lip of the seat cushion, then runs over
# the cushion and lumbar area to the top of the headrest
PROFILE = [
    (0.423, 0.246),
    (0.437, 0.272),
    (0.427, 0.297),
    (0.395, 0.306),
    (0.31, 0.295),
    (0.19, 0.260),
    (0.07, 0.232),
    (-0.02, 0.224),
    (-0.075, 0.242),
    (-0.105, 0.29),
    (-0.13, 0.38),
    (-0.165, 0.54),
    (-0.195, 0.70),
    (-0.208, 0.80),
    (-0.212, 0.87),
    (-0.204, 0.95),
    (-0.200, 1.062),
]
# Scales design heights from the backrest up (hard-point table v2: headrest top 1.06, bottom 0.87). TY(y) below takes y
# as the "design height" before scaling
KY = 1.142
RC = 0.008  # Radius of the rolled shell edge
INB = -1  # Inboard side of the driver's seat (next to the center tunnel) is -x
PAD_STEP = 0.010  # Mesh density of the padding


class SeatSurf(K.Surf):
    """Front face of the shell: P(s, t), s = sideways (m), t = arc length along the centerline"""

    def __init__(self):
        p = A(PROFILE)
        ch = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
        q = np.linspace(0, ch[-1], 3000)
        z = PchipInterpolator(ch, p[:, 0])(q)
        y = PchipInterpolator(ch, p[:, 1])(q)
        self.tt = np.r_[0, np.cumsum(np.hypot(np.diff(z), np.diff(y)))]
        self.z, self.y = z, y
        self.L = self.tt[-1]
        # Normal (nz, ny) = (ty, -tz)
        tz, ty = np.gradient(z, self.tt), np.gradient(y, self.tt)
        ang = np.unwrap(np.arctan2(-tz, ty))
        # Smoothed normals; the bolsters rise along them, so nothing folds where cushion and backrest meet
        dt = self.L / 3000
        ang = gaussian_filter1d(ang, 0.085 / dt, mode='nearest')
        self.nz, self.ny = np.cos(ang), np.sin(ang)
        self.i_lip = int(np.argmax(z))
        self.i_bite = int(np.argmin(np.where(z < 0.3, y, 9)))
        # The whole cushion sits 2 cm further forward than in v1
        tz_ = lambda zz: float(np.interp(-(zz + 0.02), -z[self.i_lip : self.i_bite], self.tt[self.i_lip : self.i_bite]))
        ty_ = lambda yy: float(np.interp(0.26 + (yy - 0.26) * KY, y[self.i_bite :], self.tt[self.i_bite :]))
        self.TZ, self.TY = tz_, ty_
        TZ, TY = tz_, ty_
        # Outline half-width w(t): cushion → lumbar bolsters → slight pinch (.63) → shoulder bolsters (widest at .72,
        # top edge slanting inward) → slim neck → headrest
        self.kw = A(
            [
                (0, 0.120),
                (TZ(0.413), 0.150),
                (TZ(0.405), 0.163),
                (TZ(0.385), 0.180),
                (TZ(0.355), 0.193),
                (TZ(0.31), 0.204),
                (TZ(0.25), 0.211),
                (TZ(0.0), 0.213),
                (TY(0.30), 0.213),
                (TY(0.34), 0.222),
                (TY(0.385), 0.239),
                (TY(0.47), 0.245),
                (TY(0.565), 0.246),
                (TY(0.597), 0.236),
                (TY(0.632), 0.211),
                (TY(0.650), 0.219),
                (TY(0.698), 0.268),
                (TY(0.722), 0.273),
                (TY(0.750), 0.268),
                (TY(0.760), 0.254),
                (TY(0.797), 0.162),
                (TY(0.806), 0.139),
                (TY(0.820), 0.125),
                (TY(0.848), 0.128),
                (TY(0.945), 0.070),
                (TY(0.955), 0.058),
                (self.L, 0.046),
            ]
        )
        # Bolster lift height Bh(t) and the reference width wl(t) of that lift. Measured in photo 10: the thigh bolsters
        # peak at z .15 and drop quickly to the front edge; the edge of the lumbar bolsters is a straight line in space
        self.kl = A(
            [
                (0, 0.196),
                (TZ(0.25), 0.211),
                (TY(0.47), 0.214),
                (TY(0.60), 0.235),
                (TY(0.70), 0.250),
                (TY(0.80), 0.250),
                (TY(0.87), 0.125),
                (self.L, 0.115),
            ]
        )
        # Top edge of the thigh bolsters (z, y)
        top = A(
            [
                (-0.10, 0.363),
                (-0.04, 0.363),
                (0.02, 0.358),
                (0.085, 0.373),
                (0.135, 0.381),
                (0.177, 0.383),
                (0.226, 0.373),
                (0.265, 0.344),
                (0.302, 0.318),
                (0.336, 0.304),
                (0.37, 0.300),
                (0.46, 0.296),
            ]
        )
        kb = [(0, 0.0), (TZ(0.385), 0.0)]
        for zc in (0.35, 0.31, 0.27, 0.23, 0.19, 0.15, 0.11, 0.07, 0.03, -0.01):
            cz, cy, nz, ny = self.frame(TZ(zc))
            l = np.linspace(0, 0.2, 400)
            g = np.interp(cz + l * nz, top[:, 0], top[:, 1]) - 0.004 - (cy + l * ny)
            kb.append((TZ(zc), float(l[np.argmax(g < 0)]) if g[0] > 0 else 0.0))
        self.kb = A(
            kb
            + [
                (TY(0.30), 0.118),
                (TY(0.41), 0.116),
                (TY(0.50), 0.110),
                (TY(0.56), 0.097),
                (TY(0.60), 0.084),
                (TY(0.66), 0.074),
                (TY(0.72), 0.080),
                (TY(0.775), 0.070),
                (TY(0.80), 0.045),
                (TY(0.832), 0.0),
                (self.L, 0.0),
            ]
        )
        # Shell thickness D(t)
        self.kd = A(
            [
                (0, 0.010),
                (TZ(0.36), 0.022),
                (TZ(0.22), 0.040),
                (TZ(0.0), 0.040),
                (TY(0.40), 0.036),
                (TY(0.70), 0.032),
                (self.L, 0.028),
            ]
        )

    def w(self, t):
        return np.interp(t, self.kw[:, 0], self.kw[:, 1])

    def Bh(self, t):
        return np.interp(t, self.kb[:, 0], self.kb[:, 1])

    def wl(self, t):
        return np.interp(t, self.kl[:, 0], self.kl[:, 1])

    def D(self, t):
        return np.interp(t, self.kd[:, 0], self.kd[:, 1])

    def frame(self, t):
        t = np.clip(t, 0, self.L)
        return (
            np.interp(t, self.tt, self.z),
            np.interp(t, self.tt, self.y),
            np.interp(t, self.tt, self.nz),
            np.interp(t, self.tt, self.ny),
        )

    def lift(self, s, t):
        # S-curve: steep first, then flat; the edge is level, and the border sits on it
        x = np.clip((np.abs(s) / self.wl(t) - 0.55) / 0.38, 0, 1)
        return self.Bh(t) * x * x * (3 - 2 * x)

    def P(self, s, t):
        s = A(s)
        t = A(t)
        cz, cy, nz, ny = self.frame(t)
        l = self.lift(s, t)
        # Beyond either end, extend along the tangent (for the cutters)
        ext = np.clip(t - self.L, 0, None) + np.clip(t, None, 0)
        return np.stack([s, cy + l * ny + ext * 1.0, cz + l * nz], -1)

    def edge(self, t0, t1, inset, side=1, n=40):
        """Polyline along the shell outline, moved inward by inset (side=1 is the +s side)"""
        t = np.linspace(t0, t1, n)
        return np.c_[side * (self.w(t) - inset), t]

    def body(self):
        """Solid shell: front face + rolled edge + side skirts + back face"""
        # Denser at key positions
        nt = 190
        ts = np.linspace(0, self.L, nt)
        ts = np.unique(np.r_[ts, self.kw[:, 0], np.linspace(self.TY(0.755), self.TY(0.822), 16)])
        ts = ts[np.r_[True, np.diff(ts) > 0.0022]]
        ts[-1] = self.L
        rings = []
        # Slightly denser near the edges
        u = np.sin(np.linspace(-1, 1, 41) * math.pi / 2) * 0.35 + np.linspace(-1, 1, 41) * 0.65
        for t in ts:
            w = float(self.w(t))
            cz, cy, nz, ny = [float(v) for v in self.frame(t)]
            D = float(self.D(t))
            n3 = A([0, ny, nz])
            c = A([0, cy, cz])
            ring = []
            s = u * w
            ring += list(self.P(s, np.full_like(s, t)))
            Le = float(self.lift(w, t))

            def side(sg):
                e = c + A([sg * w, 0, 0]) + Le * n3
                x = A([sg, 0, 0])
                out = []
                for ph in (50, 90, 130, 180):
                    out.append(
                        e + x * RC * (1 - math.cos(math.radians(ph))) + n3 * RC * 0.75 * math.sin(math.radians(ph))
                    )
                bot = c + x * (w + 2 * RC - 0.010) - n3 * D
                out.append(out[-1] * 0.5 + bot * 0.5 + x * 0.002)
                out.append(bot + n3 * 0.006)
                out.append(bot - x * 0.006)
                return out

            R = side(1)
            ring += R
            wb = w + 2 * RC - 0.016
            ub = np.linspace(1, -1, 11)[1:-1]
            ring += [c + A([v * wb, 0, 0]) - n3 * (D + 0.010 * (1 - v * v)) for v in ub]
            ring += side(-1)[::-1]
            rings.append(ring)
        return K.loft(rings)


def belt_path():
    """Seat belt of the driver's seat: comes out from under the belt guide and runs down against the shoulder pad and
    the outer side bolster. Returns (points in seat-local coordinates, belt width direction at each point).
    """
    S = SeatSurf()
    k = A(
        [
            (0.170, 0.826, -0.050),
            (0.172, 0.806, -0.008),
            (0.175, 0.786, 0.018),
            (0.178, 0.745, 0.027),
            (0.180, 0.705, 0.027),
            (0.182, 0.655, 0.030),
            (0.188, 0.585, 0.030),
            (0.196, 0.500, 0.028),
            (0.206, 0.410, 0.028),
            (0.214, 0.340, 0.030),
        ]
    )
    t = A([S.TY(y) for y in k[:, 1]])
    return S.at(k[:, 0], t, k[:, 2]), S.P(k[:, 0] + 0.004, t) - S.P(k[:, 0] - 0.004, t)


def build(parent, name='seat_L'):
    S = SeatSurf()
    TZ, TY = S.TZ, S.TY
    part = K.Part(name)
    # ---------- Shell (carbon fiber solid) + cutouts ----------
    P, F = S.body()
    shell = C.mesh(name + '_shell', P.tolist(), F, 'M_int_carbon', parent)
    cuts = []
    # (s, design height) → (s, t); right half (top to bottom) → full loop
    Y = lambda pts: A([(a, TY(b)) for a, b in pts])
    flip = A([-1, 1])
    both = lambda h: np.vstack([h, (A(h) * flip)[::-1]])
    # Slot below the neck: its upper edge is the carbon fiber crossbar under the headrest, and both ends bend down along
    # the slanted edges of the backrest
    slot = K.rounded(
        both(
            Y(
                [
                    (0.074, 0.7535),
                    (0.092, 0.7625),
                    (0.118, 0.757),
                    (0.1285, 0.742),
                    (0.1285, 0.684),
                    (0.120, 0.664),
                    (0.1135, 0.670),
                    (0.078, 0.7265),
                ]
            )
        ),
        0.006,
        2,
    )
    # The cutter must share the shell's parent node, otherwise it is off by the seat offset
    cp, cf = K.extrude(S, slot, -0.10, 0.05)
    cuts.append(C.mesh('cut', cp.tolist(), cf, 'M_int_black', parent))
    # Elongated holes in the thigh bolsters
    hole = K.rounded([(0.150, TZ(0.232)), (0.172, TZ(0.206)), (0.172, TZ(0.128)), (0.150, TZ(0.110))], 0.009)
    for sg in (1, -1):
        # Bolster hole: straight through sideways, from the inner face to the outer skirt
        pp = K.ccw(A(hole) * A([sg, 1]))
        n = len(pp)
        r0 = S.at(pp[:, 0], pp[:, 1], np.full(n, 0.04))
        r1 = S.at(pp[:, 0], pp[:, 1], np.full(n, -0.004))
        r2 = r1 + A([sg * 0.12, 0.006, 0])
        cp, cf = K.loft([r0, r1, r2], flip=True)
        cuts.append(C.mesh('cut', cp.tolist(), cf, 'M_int_black', parent))
    C.bpy.context.view_layer.update()
    # The slot walls keep the cutter's black
    for c in cuts:
        C.fix_normals(c)
        C.modifier(shell, 'BOOLEAN', operation='DIFFERENCE', object=c, solver='EXACT', material_mode='TRANSFER')
        C.bpy.data.objects.remove(c, do_unlink=True)
    C.sharp(shell, 38)

    AL, LL, RED, ST = 'M_alcantara', 'M_leather_light', 'M_int_accent', 'M_stitch'

    def sym(mat, fn, *a, **k):
        """Build one copy per side: fn(side) returns the geometry"""
        for sg in (1, -1):
            part.add(mat, fn(sg))

    mir = lambda p, sg: A(p) * A([sg, 1])

    # ---------- Seat cushion ----------
    t_f, t_r = TZ(0.413) - 0.012, TZ(-0.045)  # Front edge of the padding (wrapped over the front lip) to its rear edge
    oR = S.edge(t_f, t_r, 0.004, 1)
    oL = S.edge(t_r, t_f, 0.004, -1)
    cush_o = K.rounded(np.vstack([oR[::3], oL[::3]]), 0.012, closed=True)
    cen = [(0.070, TZ(0.335)), (0.112, TZ(0.24)), (0.116, TZ(0.02)), (0.088, TZ(-0.03))]
    cen_o = K.rounded(cen + [(-s, t) for s, t in cen[::-1]], 0.02)
    rib = (0.272, 0.222, 0.172, 0.122)
    seams = (
        [np.vstack([cen_o, cen_o[:1]])]
        + [
            K.rounded([(sg * 0.047, TZ(0.322)), (sg * 0.045, TZ(0.09)), (sg * 0.092, TZ(-0.022))], 0.02, closed=False)
            for sg in (1, -1)
        ]
        + [A([(-0.043, TZ(z)), (0.043, TZ(z))]) for z in rib]
    )
    cush = K.Pad(
        S,
        cush_o,
        H=0.015,
        R=0.016,
        holes=[hole * A([1, 1]), mir(hole, -1)[::-1]],
        seams=seams,
        groove=(0.004, 0.0032),
        step=PAD_STEP,
    )
    part.add(AL, cush.build())
    hc = cush.height
    # Light-colored border: along the tops of both side bolsters + around the front edge (U-shaped)
    tt_ = np.linspace(TZ(-0.012), t_f, 34)
    uo = np.c_[S.w(tt_) - 0.004, tt_]
    wd = np.interp(np.arange(34), [0, 3, 24, 33], [0.014, 0.020, 0.020, 0.024])
    ui = np.c_[uo[:, 0] - wd, np.maximum(tt_, t_f + 0.024)]
    # Round the front corners
    rc = np.r_[np.zeros(29), 0.030]
    uo, ui = np.vstack([uo[:29], uo[-1:]]), np.vstack([ui[:29], ui[-1:]])
    lo, li = [K.rounded(np.vstack([h, (h * flip)[::-1]]), np.r_[rc, rc[::-1]], 6, closed=False) for h in (uo, ui)]
    part.add(LL, K.strip(S, lo, li, 0.0040, base=hc))
    part.add(RED, K.cord(S, lo * 1.10 - li * 0.10, 0.0024, lift=0.0042))
    part.add(ST, K.stitches(S, lo * 0.14 + li * 0.86, base=lambda s, t: hc(s, t) + 0.0034))
    # Center strip: four rows of red stitching across it; its rear end continues the two red trim strips of the backrest
    for zz in rib:
        part.add(
            ST,
            K.stitches(
                S,
                [(-0.042, TZ(zz)), (0.042, TZ(zz))],
                base=lambda s, t: hc(s, t) + 0.0008,
                length=0.0046,
                gap=0.0024,
                w=0.0016,
            ),
        )
    sym(
        RED,
        lambda sg: K.band(
            S,
            [(sg * 0.036, TZ(-0.036)), (sg * 0.040, TZ(-0.01)), (sg * 0.046, TZ(0.035))],
            0.018,
            0.0032,
            base=hc,
            embed=0.003,
        ),
    )
    # Alcantara trim ring around the holes
    sym(AL, lambda sg: K.band(S, mir(hole, sg), 0.012, 0.004, base=hc, closed=True, n=5, power=2, embed=0.004))

    # ---------- Backrest ----------
    # One center pad + one pad on each side bolster, with a black gap between them
    ribs = (0.573, 0.546, 0.519, 0.492, 0.465, 0.438, 0.411)  # Horizontal seams between the two red trim strips
    mid = K.Pad(
        S,
        K.rounded(
            both(
                Y(
                    [
                        (0.066, 0.7145),
                        (0.1115, 0.6535),
                        (0.104, 0.615),
                        (0.101, 0.575),
                        (0.079, 0.540),
                        (0.074, 0.420),
                        (0.055, 0.396),
                    ]
                )
            ),
            0.018,
        ),
        H=0.018,
        R=0.014,
        seams=[A([(-0.031, TY(y)), (0.031, TY(y))]) for y in ribs],
        groove=(0.004, 0.0026),
        step=PAD_STEP,
    )
    wing = K.rounded(
        Y(
            [
                (0.1145, 0.6505),
                (0.2115, 0.5965),
                (0.2235, 0.568),
                (0.2215, 0.385),
                (0.1875, 0.3245),
                (0.122, 0.384),
                (0.093, 0.408),
                (0.100, 0.440),
                (0.089, 0.525),
                (0.1055, 0.580),
                (0.1085, 0.620),
            ]
        ),
        [0.006, 0.018, 0.018, 0.018, 0.012, 0.02, 0.016, 0.03, 0.03, 0.03, 0.01],
    )
    side = K.Pad(S, wing, H=0.018, R=0.014, step=PAD_STEP)
    part.add(AL, mid.build())
    part.add(AL, side.build())
    q, f = side.build()
    part.add(AL, (q * A([-1, 1, 1]), [g[::-1] for g in f]))
    hb = lambda s, t: np.maximum(mid.height(s, t), side.height(np.abs(s), t))
    sym(
        'M_int_black',
        lambda sg: K.plate(
            S,
            mir(Y([(0.066, 0.556), (0.098, 0.556), (0.110, 0.440), (0.100, 0.390), (0.050, 0.390), (0.066, 0.43)]), sg),
            0.0012,
        ),
    )
    # Wide light-colored border: from the lower left up the outer side, around the top edge and down to the lower right;
    # red piping along the outer edge, a row of red stitching along the inner edge
    half_o, half_i = (
        Y([(0.066, 0.715), (0.113, 0.652), (0.212, 0.597), (0.224, 0.568), (0.222, 0.385), (0.188, 0.325)]),
        Y([(0.055, 0.697), (0.100, 0.641), (0.196, 0.585), (0.205, 0.560), (0.203, 0.392), (0.172, 0.336)]),
    )
    rr = [0.016, 0.010, 0.022, 0.022, 0.03, 0]
    over = lambda h: K.rounded(np.vstack([(h * flip)[::-1], h]), rr[::-1] + rr, 5, closed=False)
    lo, li = over(half_o), over(half_i)
    part.add(LL, K.strip(S, lo, li, 0.0042, base=hb))
    part.add(RED, K.cord(S, lo * 1.10 - li * 0.10, 0.0024, lift=0.0042))
    part.add(ST, K.stitches(S, lo * 0.12 + li * 0.88, base=lambda s, t: hb(s, t) + 0.0036))
    # V-shaped red trim strips: slant inward from the corners of the border, then run straight down
    for sg in (1, -1):
        part.add(
            RED,
            K.band(
                S,
                K.rounded(
                    mir(Y([(0.106, 0.648), (0.042, 0.577), (0.040, 0.490), (0.038, 0.425), (0.031, 0.402)]), sg),
                    [0, 0.03, 0.02, 0.02, 0],
                    closed=False,
                ),
                0.019,
                0.0036,
                base=hb,
                embed=0.003,
            ),
        )
    for y in ribs:
        part.add(
            ST,
            K.stitches(
                S,
                [(-0.029, TY(y)), (0.029, TY(y))],
                base=lambda s, t: hb(s, t) + 0.0008,
                length=0.0046,
                gap=0.0024,
                w=0.0016,
            ),
        )
    # Small pad between backrest and cushion; the red trim strips continue down over it
    low = K.Pad(
        S,
        K.rounded(
            both(
                np.vstack([Y([(0.050, 0.388), (0.116, 0.378), (0.172, 0.324), (0.176, 0.280)]), [(0.160, t_r + 0.006)]])
            ),
            0.014,
        ),
        H=0.012,
        R=0.012,
        step=PAD_STEP * 1.2,
    )
    part.add(AL, low.build())
    sym(
        RED,
        lambda sg: K.band(
            S,
            np.vstack([Y([(sg * 0.036, 0.387), (sg * 0.036, 0.266)]), [(sg * 0.036, t_r + 0.012)]]),
            0.018,
            0.0032,
            base=low.height,
            embed=0.003,
        ),
    )

    # ---------- Shoulder pads ----------
    # Hexagonal, red border all around, wider on the outer and lower sides
    so, si = (
        Y(
            [
                (0.140, 0.790),
                (0.180, 0.790),
                (0.255, 0.746),
                (0.261, 0.722),
                (0.250, 0.695),
                (0.205, 0.643),
                (0.190, 0.641),
                (0.140, 0.678),
                (0.135, 0.712),
            ]
        ),
        Y(
            [
                (0.148, 0.781),
                (0.178, 0.781),
                (0.240, 0.741),
                (0.244, 0.722),
                (0.236, 0.703),
                (0.200, 0.658),
                (0.191, 0.656),
                (0.150, 0.686),
                (0.145, 0.713),
            ]
        ),
    )
    rs = [0.008, 0.012, 0.014, 0.012, 0.012, 0.012, 0.012, 0.014, 0.02]
    so, si = K.rounded(so, rs), K.rounded(si, rs)
    for sg in (1, -1):
        pd = K.Pad(S, K.offset(K.ccw(so * A([sg, 1])), 0.0005, True), H=0.013, R=0.011, step=PAD_STEP * 0.9)
        part.add(AL, pd.build())
        part.add(
            RED,
            K.strip(
                S,
                so * A([sg, 1]),
                si * A([sg, 1]),
                0.0036,
                base=pd.height,
                closed=True,
                embed=0.003,
                us=(0, 0.03, 0.12, 0.3, 0.5, 0.7, 0.88, 1),
            ),
        )
    # Carbon fiber belt guide above the shoulder bolster: reaches from the upper outer corner of the bolster toward the
    # headrest, leaving a gap for the seat belt to pass through
    c0 = K.smooth_path(
        np.vstack(
            [
                S.at(A([a]), A([TY(b)]), A([h]))
                for a, b, h in (
                    (0.262, 0.735, -0.003),
                    (0.260, 0.757, 0.003),
                    (0.232, 0.784, 0.012),
                    (0.192, 0.811, 0.020),
                    (0.157, 0.833, 0.024),
                )
            ]
        ),
        5,
    )
    m = len(c0)
    d0 = np.gradient(c0, axis=0)
    d0 /= np.linalg.norm(d0, axis=1)[:, None]
    n0 = np.tile(S.N(A([0.0]), A([TY(0.79)])), (m, 1))
    n0 -= d0 * (n0 * d0).sum(1)[:, None]
    n0 /= np.linalg.norm(n0, axis=1)[:, None]
    b0 = np.cross(d0, n0)
    kf = np.interp(np.linspace(0, 1, m), [0, 0.3, 0.9, 0.97, 1], [1.1, 1, 0.80, 0.58, 0.28])
    th = np.linspace(0, 2 * math.pi, 13)[:-1]
    sq = lambda v: np.sign(v) * np.abs(v) ** 0.6
    horn = K.loft(
        [
            [c0[i] + (n0[i] * sq(math.cos(a)) * 0.017 + b0[i] * sq(math.sin(a)) * 0.0052) * kf[i] for a in th]
            for i in range(m)
        ]
    )
    part.add('M_int_carbon', horn)
    part.add('M_int_carbon', (horn[0] * A([-1, 1, 1]), [f[::-1] for f in horn[1]]))

    # ---------- Headrest ----------
    # Widest at its lower third, border wide at the sides and narrow at top and bottom
    rh = [0.014, 0.022, 0.016]
    full = lambda h: K.rounded(both(Y(h)), rh + rh[::-1], 5)
    ho, hi = (
        full([(0.058, 0.947), (0.116, 0.848), (0.073, 0.786)]),
        full([(0.047, 0.938), (0.083, 0.846), (0.060, 0.802)]),
    )
    head = K.Pad(S, K.offset(K.ccw(ho), 0.0005, True), H=0.036, R=0.022, step=PAD_STEP * 0.8, dome=0.004)
    part.add(AL, head.build())
    hh = head.height
    part.add(LL, K.strip(S, ho, hi, 0.0042, base=hh, closed=True, step=0.006))
    part.add(RED, K.cord(S, K.offset(K.ccw(ho), -0.0022, True), 0.0024, lift=0.0050, closed=True))
    part.add(ST, K.stitches(S, ho * 0.11 + hi * 0.89, base=lambda s, t: hh(s, t) + 0.0036, closed=True))
    # Embossed shield (outline only, no bull)
    c0 = TY(0.880)

    def shield(k):
        pts = [
            (-0.027, 0.034),
            (0, 0.038),
            (0.027, 0.034),
            (0.030, 0.002),
            (0.021, -0.024),
            (0, -0.040),
            (-0.021, -0.024),
            (-0.030, 0.002),
        ]
        return K.rounded([(x * k, c0 + y * k) for x, y in pts], [0.004, 0.03, 0.004, 0.02, 0.02, 0.003, 0.02, 0.02])

    part.add(ST, K.band(S, shield(1.0), 0.0026, 0.0014, base=hh, closed=True, n=3, embed=0.0003, step=0.004))
    part.add(ST, K.band(S, shield(0.84), 0.0016, 0.0011, base=hh, closed=True, n=3, embed=0.0003, step=0.004))
    part.add(
        ST,
        K.band(S, [(-0.017, c0 + 0.019), (0.017, c0 + 0.019)], 0.0016, 0.0011, base=hh, n=3, embed=0.0003, step=0.004),
    )
    part.add(
        ST,
        K.band(
            S,
            [(-0.012, c0 + 0.004), (0, c0 - 0.016), (0.012, c0 + 0.004)],
            0.0022,
            0.0012,
            base=hh,
            n=3,
            embed=0.0003,
            step=0.004,
        ),
    )

    # ---------- Base, slide rails ----------
    for sx in (-0.15, 0.15):
        part.add('M_int_black', K.box((sx, 0.172, 0.16), (0.05, 0.045, 0.46)))
    part.add('M_int_black', K.box((0, 0.19, 0.14), (0.30, 0.03, 0.30)))
    # ---------- Seat belt buckle (red) ----------
    bx = INB * 0.176
    r = K.rot_x(-0.5) @ K.rot_z(INB * -0.25)
    part.add('M_int_black', K.box((bx, 0.285, -0.020), (0.022, 0.11, 0.034), r))
    part.add(RED, K.box(A((bx, 0.285, -0.020)) + r @ A((0, 0.07, 0)), (0.03, 0.05, 0.046), r))
    part.add('M_int_black', K.box(A((bx, 0.285, -0.020)) + r @ A((0, 0.0955, 0)), (0.006, 0.002, 0.03), r))

    objs = part.finish(
        C, parent, per_mat_angle={'M_alcantara': 50, 'M_leather_light': 50, 'M_int_accent': 50, 'M_stitch': 60}
    )
    return [shell] + objs
