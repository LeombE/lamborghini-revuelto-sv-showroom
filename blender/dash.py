"""Front half of the Revuelto SV cockpit: dashboard, steering wheel, center tunnel, buttons and knobs, three screens,
pedals -> assets/dash.glb
Rebuild: python blender/dash.py
All coordinates are web coordinates (x left = driver's side, y up, z toward the nose). Geometry tools are in
blender/dash/kit.py, shared parameters in blender/dash/params.py, photo cameras in blender/dash/solve.py.
The steering wheel is in blender/dash_steer/steering.py, the center tunnel and start button area in
blender/dash_console/console.py.
"""

import sys, os, math, numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
[sys.path.insert(0, os.path.join(HERE, d)) for d in ('dash', 'dash_steer', 'dash_console')]
import bpy, common as cm
from kit import *
from params import *
from steering import steering
from console import tunnel, console


# ================= Dashboard body =================
def wp(x):
    return float(sstep(-0.225, -0.255, x) * sstep(-0.635, -0.605, x))  # 1 over the passenger display section


# 1 on the "wings" that curl down beside the center console (middle ±0.1 left open for the storage tray)
def cw(x):
    return float(sstep(0.40, 0.105, abs(x)) ** 2.5 * sstep(0.094, 0.104, abs(x)))


def zfront(x):
    return 1.40 - 0.31 * x * x  # The front edge follows the bottom of the windshield


def dash_zones(x):
    """Cross-section of the dashboard at x (points are (z, y)): from the bottom of the windshield over the brow, trim
    band and lower panel, then back underneath. Each segment: (name, material, control points, subdivisions).
    """
    p = wp(x)
    c = cw(x)
    zf = zfront(x)
    L = lambda a, b, t=p: (lerp(a[0], b[0], t), lerp(a[1], b[1], t))
    on = p > 0.5
    hump = 0.009 * math.exp(-(((x - 0.37) / 0.2) ** 2))  # A raised ridge behind the instrument binnacle
    # Black recess between the two blades of the center bridge
    dep = 0.06 * float(sstep(0.100, 0.088, abs(x)))
    mid = abs(x) < 0.097
    dz = lambda q: (q[0], q[1] - dep * float(np.clip((q[1] - 0.746) / 0.043, 0, 1)))
    top = [
        (zf, 0.768 + 0.02 * x * x),
        (zf - 0.07, 0.781 + 0.012 * x * x),
        ((zf + 0.74) / 2, 0.792 + hump * 0.5 - 0.25 * dep),
        (0.80, 0.797 + hump - dep),
        (0.742, 0.7965 + hump - dep),
    ]
    # On the passenger side this is the carbon fiber brow panel
    topr = top[2:]
    top = top[:3]
    brow = [topr[-1]] + [
        dz(q)
        for q in [
            (0.700, 0.789 + hump * 0.6),
            L((0.684, 0.775), (0.682, 0.782)),
            L((0.674, 0.762), (0.668, 0.772)),
            L((0.668, 0.746), (0.660, 0.758)),
        ]
    ]
    # Underside of the brow panel (the overhang above the passenger display)
    rec = [brow[-1], L((0.6665, 0.742), (0.700, 0.750))]
    # Driver's side: dark Alcantara (the air vents sit here) with the trim band below it; passenger side: slanted recess
    # for the display
    scr = [rec[-1], L((0.663, 0.718), (0.672, 0.692))]
    b0 = [
        L(a, b)
        for a, b in zip(
            [(0.663, 0.718), (0.651, 0.713), (0.644, 0.696), (0.643, 0.676), (0.647, 0.656)],
            [(0.672, 0.692), (0.650, 0.683), (0.628, 0.683), (0.612, 0.6855), (0.606, 0.672)],
        )
    ]
    # Beside the center console: light-colored leather curls all the way down to the side rail of the tunnel
    wing = [(0.664, 0.722), (0.622, 0.650), (0.565, 0.570), (0.505, 0.505), (0.447, 0.459)]
    band = [L(a, b, c) for a, b in zip(b0, wing)]
    e = band[-1]
    low = [
        e,
        (e[0] + 0.006, e[1] - 0.004),
        L((0.69, 0.60), (e[0] + 0.02, e[1] - 0.035), c),
        L((0.73, 0.51), (e[0] + 0.08, e[1] - 0.05), c),
        (0.80, 0.45),
    ]
    und = [(0.80, 0.45), (1.0, 0.43), (zf - 0.03, 0.50), (zf, 0.62)]
    return [
        ('top', ALC, top, 5),
        ('topr', BLK if mid else ALC, topr, 5),
        ('brow', CF if on else BLK if mid else ALC, brow, 4),
        ('rec', BLK if on else ALC, rec, 1),
        ('scr', GLS if on else ALC, scr, 1),
        ('band', LL, band, 5),
        ('low', ALC, low, 4),
        ('und', BLK, und, 1),
    ]


HULL = {}


def dash_ring(x):
    pts, mats, zi = [], [], {}
    for name, m, cp, n in dash_zones(x):
        sp = cr(cp, n)
        zi[name] = (len(pts), len(pts) + len(sp) - 1)
        pts += [tuple(q) for q in sp[:-1]]
        mats += [m] * (len(sp) - 1)
    pts.append(tuple(sp[-1]))
    mats.append(BLK)
    return np.array(pts), mats, zi


# Widens near the windshield to reach the base of the A-pillars
def xw(x, z):
    return x * (1 + (0.80 / HALF - 1) * sstep(0.78, 1.05, z))


def dash_hull():
    ex = [
        np.linspace(-0.26, -0.22, 7),
        np.linspace(-0.64, -0.60, 7),
        [-0.104, -0.1, -0.094, -0.088, 0.088, 0.094, 0.1, 0.104],
        np.linspace(0.105, 0.40, 40),
        np.linspace(-0.40, -0.105, 40),
    ]
    xs = sorted(set(np.round(np.r_[np.linspace(-HALF, HALF, 121), np.concatenate(ex)], 4)))
    rings, M = [], []
    for x in xs:
        p, m, zi = dash_ring(x)
        rings.append(np.stack([xw(x, p[:, 0]), p[:, 1], p[:, 0]], 1))
    for a, b in zip(xs[:-1], xs[1:]):
        M.append(dash_ring((a + b) / 2)[1])
    HULL.update(xs=np.array(xs), rings=rings, zi=zi)
    loft('', ALC, rings, caps=(ALC, ALC), seg_mat=lambda i, j: M[i][j])
    # Lower edge of the trim band: red stitching + ambient light strip, following the wings all the way down
    # (interrupted in the middle)
    e = zi['band'][1]
    for lo, hi in ((-HALF + 0.01, -0.105), (0.105, HALF - 0.01)):
        k = [i for i, x in enumerate(xs) if lo <= x <= hi]
        edge = np.array([rings[i][e] for i in k])
        up = np.array([rings[i][e - 1] for i in k])
        dn = np.array([rings[i][e + 1] for i in k])
        tx = np.gradient(edge, axis=0)
        nrm = np.array([unit(np.cross(t, u - d)) for t, u, d in zip(tx, up, edge)])
        nrm *= np.sign(-nrm[:, 2:3])
        stitches('', edge + np.array([unit(u - d) for u, d in zip(up, edge)]) * 0.0045 + nrm * 0.0002, nrm, cross=True)
        tube('', AMB, lerp(edge, dn, 0.5) + nrm * 0.0006, 0.0014, 5)
    r0 = zi['rec'][0]  # Dark gap between the top of the trim band and the brow panel
    for lo, hi in ((-HALF, -0.105), (0.105, HALF)):
        tube('', GLS, [rings[i][r0] + V(0, 0, -0.0003) for i, x in enumerate(xs) if lo <= x <= hi], 0.0013, 4)
    # Carbon fiber panel above the passenger display: a gap all around it
    b0_, b1_ = zi['brow']
    kk = [i for i, x in enumerate(xs) if -0.632 <= x <= -0.228]
    tube('', GLS, [rings[i][b0_ + 1] + V(0, 0.0004, 0) for i in kk], 0.0012, 4)
    for i in (kk[0], kk[-1]):
        tube('', GLS, [rings[i][j] + V(0, 0.0003, -0.0003) for j in range(b0_ + 1, b1_ + 1)], 0.0012, 4)
    # Top surface: panel gaps + the defroster slot next to the windshield
    t0 = zi['top'][0]
    for idx, lim in ((t0 + 10, 0.70), (t0 + 15, 0.72)):
        for lo, hi in ((-lim, -0.13), (0.13, lim)):
            tube('', GLS, [rings[i][idx] + V(0, 0.0003, 0) for i, x in enumerate(xs) if lo <= x <= hi], 0.0009, 4)
    sweep(
        '',
        GLS,
        [rings[i][t0 + 3] + V(0, 0.0006, 0) for i, x in enumerate(xs) if abs(x) < 0.62],
        (0, 0, 1),
        rect(0.022, 0.0012),
    )


def lower_z(x, y):
    """z of the lower panel surface at (x, y)"""
    i = int(np.argmin(abs(HULL['xs'] - x)))
    a, b = HULL['zi']['low']
    r = HULL['rings'][i][a : b + 1]
    return float(np.interp(-y, -r[:, 1], r[:, 2]))


def bezel_ring(par, mat, o, w, y0, y1, F):
    loft(par, mat, [o3(o, y0), o3(o, y1), o3(inset(o, w), y1), o3(inset(o, w), y0)], loop=True, F=F)


# ================= Instrument binnacle =================
def binnacle():
    Fb = scr_frame(SCR_D['c'], SCR_D['tilt'])

    def ring(a, bt, bb, y, sh=0.08, c=(0.105, 0.05, 0.05, 0.05), r=0.016):
        cx1, cy1, cx2, cy2 = c
        o = round_poly(
            V(
                [-a + cx1, bt],
                [a - cx1, bt],
                [a, bt - cy1],
                [a, -bb + cy2],
                [a - cx2, -bb],
                [-a + cx2, -bb],
                [-a, -bb + cy2],
                [-a, bt - cy1],
            ),
            r,
            4,
        )
        return o3(o, y + sh * o[:, 1])

    # Flattened polygonal hood: the top edge is flat in the middle and folds down on both sides, and the two lower
    # corners are pulled in. From outside to inside: Alcantara shell → carbon fiber outer rim 1.6 cm wide → a dark facet
    # → carbon fiber side panels slanting in toward the display → display (recessed about 4.5 cm)
    ci = (0.03, 0.027, 0.022, 0.024)
    rings = [
        ring(0.234, 0.081, 0.106, -0.11, 0),
        ring(0.228, 0.080, 0.102, -0.01),
        ring(0.2245, 0.0785, 0.099, 0.034),
        ring(0.222, 0.0775, 0.0975, 0.0435),
        ring(0.218, 0.076, 0.095, 0.047),
        ring(0.205, 0.0725, 0.087, 0.047),
        ring(0.202, 0.0712, 0.085, 0.043),
        ring(0.199, 0.070, 0.083, 0.030, 0.03),
        ring(0.181, 0.0612, 0.0645, 0.002, 0, ci, 0.010),
        ring(0.176, 0.0600, 0.0630, 0, 0, ci, 0.010),
    ]
    loft('', [ALC, ALC, CF, CF, CF, CF, BLK, CF, GLS], rings, caps=(BLK, GLS), F=Fb)
    for sx in (-1, 1):
        for sz in (-1, 1):  # Hex socket screws on the side panels (two per side)
            F = sub(Fb, (sx * 0.190, 0.0165, sz * 0.030 - 0.003), rot('z', -sx * 0.99))
            # Small recessed seat around each screw
            lathe('', CF, [(0.0118, -0.001), (0.0108, 0.0026), (0.0086, 0.0026), (0.0080, 0.0002)], 18, F)
            lathe('', GLS, [(0.0080, 0.0001), (0.0080, 0.0003)], 18, F, cap_top=GLS)
            lathe('', MET, [(0.0062, -0.003), (0.0062, 0.0010), (0.0052, 0.0019)], 18, F)
            lathe('', BLK, [(0.0034, 0.0008), (0.0034, 0.0021)], 6, F, cap_top=GLS)
    screen('screen_driver', fpt(Fb, (0, 0, 0)), SCR_D['tilt'], SCR_D['w'], SCR_D['h'], lift=0.0006)


# ================= Air vents =================
def vent(F, a, b, c1, c2, sd, nv=6, back=-0.09, lip=0.046):
    """Side air vent: a flat carbon fiber tube reaching rearward out of the dashboard, with a smooth skin and only a
    thin lip around the end. The end face is a flat hexagon with wavy horizontal slats inside and three small red dots
    on the outboard side.
    """
    o = round_poly(hexo(a, b, c1, c2), 0.011, 5)
    I = lambda d, y: o3(inset(o, d), y)
    loft(
        '',
        [CF, CF, CF, CF, BLK, BLK],
        [
            I(-0.006, back),
            I(-0.001, lip - 0.03),
            I(0, lip - 0.003),
            I(0.0015, lip),
            I(0.004, lip),
            I(0.005, lip - 0.005),
            I(0.007, 0.020),
        ],
        caps=(BLK, BLK),
        F=F,
    )
    for k in range(nv):
        z = (k + 0.5) / nv * 2 * (b - 0.009) - (b - 0.009)
        hw = a - 0.012 - max(0, (abs(z) - (b - c1 * 0.8)) * 0.9 if z > 0 else 0) - (c2 * (0.5 - z / b / 2) * 0.6)
        sweep(
            '',
            GLS,
            [(x, lip - 0.014, z + 0.0022 * sin(x * 150)) for x in np.linspace(-hw, hw, 15)],
            (0, 1, 0),
            rect(0.014, 0.0022),
            F=F,
        )
    for z in (-0.007, 0, 0.007):
        box('', RED, (sd * (a - 0.0105), lip - 0.006, z), (0.003, 0.002, 0.003), F)


def vents():
    # Set into both ends of the trim band
    for s in (1, -1):
        vent(frame((s * 0.676, 0.750, 0.676), (-s * 0.30, 0.12, -1), (0, 1, 0)), 0.054, 0.036, 0.021, 0.013, s)


# ================= Center "floating bridge" =================
def bridge():
    """Center bridge: two long, slender carbon fiber blades, left and right. They continue the frame of the screen: past
    the top of the screen they sweep in an arc to the base of the windshield, getting thinner toward the front. Between
    them is a deep black recess (dash_zones cuts a channel into the dashboard here) that holds, from bottom to top:
    gloss black lettering strip → thin carbon fiber step → large curved gloss black air-guide vane → inner Y-shaped
    blades → honeycomb mesh and air slot.
    """
    c, t = SCR_C['c'], SCR_C['tilt']
    Fc = scr_frame(c, t)
    u, n = Fc[1][:, 2], Fc[1][:, 1]
    ss = [-0.151, -0.146, -0.134, -0.115, -0.07, 0, 0.07, 0.145]
    sw_ = [0.050, 0.100, 0.134, 0.150, 0.156, 0.160, 0.164, 0.166]
    sp = [c + u * q for q in ss] + [
        V(0, 0.781, 0.608),
        V(0, 0.801, 0.665),
        V(0, 0.8065, 0.74),
        V(0, 0.806, 0.84),
        V(0, 0.800, 0.96),
        V(0, 0.789, 1.05),
    ]
    P = cr(sp, 5)
    T = np.gradient(P, axis=0)
    Nn = np.array([unit(np.cross(V(1, 0, 0), q)) for q in T])
    Nn *= np.sign(np.sum(Nn * (n + V(0, 0.8, 0)), 1))[:, None]
    N = len(P)
    Wd = cr(np.array(sw_ + [0.166] * 6)[:, None], 5)[:, 0]
    # Shell behind the screen (reaches only to its top edge); the lower end is a tongue hanging over the storage tray
    loft(
        '',
        CF,
        [
            [p + V(q[0], 0, 0) + nn * (q[1] - 0.019) for q in round_poly(rect(w, 0.034), 0.009, 3)]
            for p, w, nn in zip(P[:36], Wd[:36], Nn[:36])
        ],
        caps=(CF, CF),
    )
    # Frame: 2.3 cm at the sides, 3 cm at the bottom, chamfered corners; the screen is recessed into it
    out = match(
        round_poly(
            V(
                [-0.086, 0.128],
                [-0.074, 0.140],
                [0.074, 0.140],
                [0.086, 0.128],
                [0.082, -0.118],
                [0.058, -0.142],
                [-0.058, -0.142],
                [-0.082, -0.118],
            ),
            0.006,
            3,
        ),
        64,
    )
    inn = match(round_poly(V([-0.0625, 0.129], [0.0625, 0.129], [0.0625, -0.110], [-0.0625, -0.110]), 0.009, 3), 64)
    loft(
        '',
        CF,
        [
            o3(out, -0.004),
            o3(out, 0.0035),
            o3(inset(out, 0.003), 0.006),
            o3(inset(inn, -0.004), 0.006),
            o3(inn, 0.0035),
            o3(inn, 0.0003),
        ],
        loop=True,
        F=Fc,
    )
    prism('', GLS, inn, -0.003, 0.0008, Fc)
    text('', LIT, 'LAMBORGHINI', 0.0062, Fc, y=0.0011, at=(0, 0.110), spacing=1.25)
    screen('screen_center', c, t, SCR_C['w'], SCR_C['h'], lift=0.0013)
    # The two outer blades
    k0 = 32
    tt = lambda i: (i - k0) / (N - 1 - k0)
    bx = lambda i: 0.0745 + 0.0175 * float(sstep(0.08, 0.5, tt(i)))
    bw = lambda i: lerp(0.0235, 0.012, tt(i))
    bd = lambda i: lerp(0.030, 0.016, tt(i))
    for sd in (1, -1):
        loft(
            '',
            CF,
            [
                [
                    P[i] + V(sd * (bx(i) + a * bw(i)), 0, 0) + Nn[i] * (0.006 + b)
                    for a, b in ((-0.5, -0.003), (-0.36, 0), (0.36, 0), (0.5, -0.003), (0.5, -bd(i)), (-0.5, -bd(i)))
                ]
                for i in range(k0, N)
            ],
            caps=(CF, CF),
        )

    def Fz(z, lift=0.0):
        i = k0 + int(np.argmin(abs(P[k0:, 2] - z)))
        return (P[i] + Nn[i] * lift, np.stack([V(1, 0, 0), Nn[i], np.cross(V(1, 0, 0), Nn[i])], 1))

    iz = lambda z: k0 + int(np.argmin(abs(P[k0:, 2] - z)))
    # Throat of the recess: black floor from the top of the screen to the channel in the dashboard
    loft(
        '',
        BLK,
        [
            [q + V(a, 0, 0) for a in (-0.082, 0.082)] + [q + V(a, -0.012, 0) for a in (0.082, -0.082)]
            for q in cr(
                [
                    fpt(Fc, (0, -0.05, 0.11)),
                    fpt(Fc, (0, -0.055, 0.15)),
                    V(0, 0.722, 0.62),
                    V(0, 0.733, 0.70),
                    V(0, 0.736, 0.76),
                ],
                4,
            )
        ],
        caps=(BLK, BLK),
    )
    # Thin carbon fiber step
    F = Fz(0.580, -0.002)
    box('', CF, (0, 0, 0), (0.128, 0.006, 0.012), F, bevel=0.001)
    a, b = iz(0.592), iz(0.662)  # Large curved gloss black air-guide vane + the vertical tab in the middle
    loft(
        '',
        GLS,
        [
            [P[i] + V(q[0], 0, 0) + Nn[i] * (q[1] - 0.014 - 0.006 * (i - a) / (b - a)) for q in rect(0.126, 0.004)]
            for i in range(a, b + 1)
        ],
        caps=(GLS, GLS),
    )
    F = Fz(0.627, -0.011)
    box('', MET, (0, 0, 0), (0.007, 0.010, 0.022), F, bevel=0.001)
    # Inner Y-shaped blades: their near ends merge into a pointed chin hanging above the air-guide vane; from there they
    # split and run forward and up onto the dashboard, leaving a black gap to the outer blades
    a, b = iz(0.612), iz(0.99)
    for sd in (1, -1):
        loft(
            '',
            CF,
            [
                [
                    P[i]
                    + V(
                        sd
                        * (
                            0.005
                            + 0.050 * float(sstep(0, 0.45, (i - a) / (b - a)))
                            + q0 * lerp(0.020, 0.010, (i - a) / (b - a))
                        ),
                        0,
                        0,
                    )
                    + Nn[i] * (q1 - 0.001 - 0.004 * float(sstep(0.5, 1, (i - a) / (b - a))))
                    for q0, q1 in ((-0.5, -0.002), (-0.3, 0), (0.3, 0), (0.5, -0.002), (0.5, -0.013), (-0.5, -0.013))
                ]
                for i in range(a, b + 1)
            ],
            caps=(CF, CF),
        )
    # Between the inner blades: hexagonal honeycomb speaker grille on top of the dashboard + a long, narrow air slot
    F = Fz(0.815, -0.006)
    prism('', MET, round_poly(rect(0.074, 0.085), 0.010, 3), -0.004, 0.0006, F)
    pt = 0.0075
    for r in range(-5, 6):
        for q in range(-5, 6):
            x, z = (q + 0.5 * (r % 2)) * pt, r * pt * 0.866
            if abs(x) < 0.032:
                flat('', BLK, ngon(pt * 0.5, 6, pi / 6) + V(x, z), F, y=0.0009)
    F = Fz(0.905, -0.008)
    box('', MET, (0, 0, 0), (0.080, 0.003, 0.016), F, r=0.004)
    box('', GLS, (0, 0.0018, 0), (0.066, 0.001, 0.006), F)
    # Support at the back (dark, hidden behind the screen, reaching down to the far wall of the storage tray)
    sweep(
        '',
        BLK,
        cr([fpt(Fc, (0, -0.03, 0.03)), fpt(Fc, (0, -0.06, -0.02)), V(0, 0.55, 0.60), V(0, 0.49, 0.64)], 5),
        (1, 0, 0),
        rect(0.07, 0.04),
    )


# ================= Light control panel, glove box =================
def panels():
    Fl = frame((0.60, 0.550, lower_z(0.60, 0.550) - 0.003), (0, -0.3, -1), (0, 1, 0))
    # Long, narrow gloss black glass strip: from the left, a green AUTO + three gray icons (the whole strip is one node,
    # btn_lights)
    prism('', BLK, round_poly(rect(0.116, 0.038), 0.006, 3), -0.02, 0.003, Fl, bevel=0.002)
    node('btn_lights', fpt(Fl, (0, 0.003, 0)), Fl[1])
    Bn = 'btn_lights'
    prism(Bn, GLS, round_poly(rect(0.108, 0.030), 0.004, 3), -0.002, 0.003, bevel=0.0008)
    text(Bn, GREEN, 'AUTO', 0.0058, (V(0.039, 0.003, 0), I3), y=0.0003, bold=0.008)
    # Low beam
    F = (V(0.013, 0.003, 0), I3)
    stroke(
        Bn,
        MET,
        [(0.001, 0.0045), (0.005, 0.003), (0.0065, 0), (0.005, -0.003), (0.001, -0.0045)],
        0.001,
        F,
        closed=True,
    )
    for q in (-0.003, 0, 0.003):
        stroke(Bn, MET, [(-0.007, q - 0.0012), (-0.001, q)], 0.0009, F)
    # Fog light
    F = (V(-0.013, 0.003, 0), I3)
    stroke(
        Bn,
        MET,
        [(-0.001, 0.0045), (-0.005, 0.003), (-0.0065, 0), (-0.005, -0.003), (-0.001, -0.0045)],
        0.001,
        F,
        closed=True,
    )
    for q in (-0.003, 0, 0.003):
        stroke(Bn, MET, [(0.001, q), (0.007, q)], 0.0009, F)
    stroke(Bn, MET, [(0.004, 0.005), (0.003, 0.002), (0.005, -0.002), (0.004, -0.005)], 0.0008, F)
    # Parking light
    F = (V(-0.039, 0.003, 0), I3)
    stroke(Bn, MET, ring2d(0.0048, 16), 0.0009, F, closed=True)
    stroke(
        Bn,
        MET,
        [(0.0015, -0.0028), (0.0015, 0.0028), (-0.001, 0.0028), (-0.002, 0.0015), (-0.001, 0.0002), (0.0015, 0.0002)],
        0.0009,
        F,
    )
    for u in (0.026, 0, -0.026):
        stroke(Bn, BLK, [(u, -0.011), (u, 0.011)], 0.0006, (V(0, 0.003, 0), I3))
    # Small switch below it (front axle lift)
    Fs = frame((0.60, 0.492, lower_z(0.60, 0.492) - 0.001), (0, -0.45, -1), (0, 1, 0))
    prism('', BLK, round_poly(rect(0.05, 0.03), 0.005, 3), -0.01, 0.003, Fs, bevel=0.0015)
    prism('', GLS, round_poly(rect(0.03, 0.018), 0.003, 2), 0, 0.0045, Fs, bevel=0.0008)
    flat('', RED, [(-0.004, 0.001), (0.004, 0.001), (0.004, -0.001), (-0.004, -0.001)], sub(Fs, (0, 0.0045, -0.004)))
    stroke('', LIT, [(-0.005, 0.002), (0, 0.006), (0.005, 0.002)], 0.0009, sub(Fs, (0, 0.0045, 0)))
    # Glove box: gap lines + handle
    xa, xb, ya, yb = -0.415, -0.675, 0.630, 0.50

    def line(p):
        tube('', GLS, [(x, y, lower_z(x, y) - 0.0004) for x, y in p], 0.0009, 4)

    line([(x, ya) for x in np.linspace(xa, xb, 24)])
    line([(x, yb) for x in np.linspace(xa, xb, 24)])
    line([(xa, y) for y in np.linspace(ya, yb, 10)])
    line([(xb, y) for y in np.linspace(ya, yb, 10)])
    for x in (-0.50, -0.59):
        line([(x, y) for y in np.linspace(ya, yb, 10)])  # Vertical seams in the Alcantara surface
    Fg = frame((-0.455, 0.60, lower_z(-0.455, 0.60)), (0, -0.3, -1), (0, 1, 0))
    prism('', BLK, round_poly(rect(0.07, 0.02), 0.006, 3), -0.006, 0.001, Fg)
    prism('', MET, round_poly(rect(0.058, 0.008, 0, 0.002), 0.003, 2), -0.002, 0.0045, Fg, bevel=0.001)
    # Front wall of the footwells
    sheet('', BLK, [[(-HALF, FLOOR, 1.28), (HALF, FLOOR, 1.28)], [(-HALF, 0.53, 1.28), (HALF, 0.53, 1.28)]], (0, 0, -1))


# ================= Pedals =================
def pedals():
    def pad(par, o, a, w, l, z0, ribs):
        F = (V(*o), np.stack([V(1, 0, 0), V(0, cos(a), -sin(a)), V(0, sin(a), cos(a))], 1))
        prism(par, MET, round_poly(rect(w, l, 0, z0 + l / 2), 0.007, 3), -0.004, 0.004, F, bevel=0.0015)
        for k in range(ribs):
            box(
                par,
                BLK,
                (0, 0.0046, z0 + 0.012 + (l - 0.024) * k / (ribs - 1)),
                (w - 0.012, 0.002, (l - 0.024) / ribs * 0.55),
                F,
            )
        return F

    node('pedal_gas', PEDAL['gas'])
    pad('pedal_gas', (0, 0, 0), radians(52), 0.050, 0.225, 0.008, 17)
    lathe('pedal_gas', BLK, [(0.008, -0.03), (0.008, 0.03)], 10, (V(0, 0, 0), rot('z', pi / 2)))
    node('pedal_brake', PEDAL['brake'])
    pad('pedal_brake', (0, 0.105, -0.105), radians(60), 0.088, 0.062, 0, 6)
    sweep(
        'pedal_brake',
        MET,
        cr([V(0, 0.125, -0.085), V(0, 0.085, -0.035), V(0, 0.01, 0)], 4),
        (1, 0, 0),
        rect(0.016, 0.010),
    )
    pad('', PEDAL['rest'], radians(55), 0.072, 0.30, 0, 22)


def main():
    cm.reset()
    OFF[:] = SHIFT
    SC['steering_wheel'] = SW_SCALE
    g = bpy.data.materials.new(GREEN)
    g.use_nodes = True
    g.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0.0, 0.42, 0.12, 1)
    g.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = 0.5
    dash_hull()
    binnacle()
    vents()
    bridge()
    tunnel()
    console()
    steering()
    panels()
    pedals()
    Fp = scr_frame(SCR_P['c'], SCR_P['tilt'])
    w_, h_ = SCR_P['w'] / 2, SCR_P['h'] / 2
    flat('', GLS, [(w_ + 0.001, -h_ - 0.001), (w_ - 0.026, -h_ - 0.001), (w_ + 0.001, h_ * 0.2)], Fp, y=0.0022)
    flat('', GLS, [(-w_ - 0.001, -h_ - 0.001), (-w_ + 0.020, -h_ - 0.001), (-w_ - 0.001, h_ + 0.001)], Fp, y=0.0022)
    screen('screen_passenger', SCR_P['c'], SCR_P['tilt'], SCR_P['w'], SCR_P['h'], lift=0.0012)
    build()
    cm.export(OUT)


main()
