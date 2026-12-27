"""Front end: nose bar, license plate mount, fang blades, upper and lower intakes, front splitter, headlights (lens +
internals + Y-shaped DRL), side markers. Called by blender/exterior.py.
All feature points are in fpts.py (annotated, measured on the photos); this file only connects them into faces.
lines.register registers the body panels that need subdivision and panel gaps; build() makes the small flat parts.
The edges shared with the hood and front fender are in exterior_body/lines.py (read-only): P_TIP P_J P_I P_LOW E_HL
HOOD_C.
"""

import numpy as np
import lines, kit, common as C
import os

# Debugging: FRONT_SKIP=<name prefix>,... temporarily leaves out some of the small parts
SKIP = [x for x in os.environ.get('FRONT_SKIP', '').split(',') if x]


# All small front-end parts get an f_ prefix so their names cannot clash with other parts (a clash would make them
# double-sided)
def _pre(fn):
    return lambda name, *a, **k: None if any(name.startswith(x) for x in SKIP) else fn('f_' + name, *a, **k)


tube, poly = (_pre(getattr(kit, n)) for n in ('tube', 'poly'))


def _bev(fn):
    """Prisms / boxes: add a small 2 mm bevel by default (bv=0 turns it off); edges need it to catch highlights up
    close
    """

    def g(name, mat, *a, bv=0.002, mirror=True, **k):
        if any(name.startswith(x) for x in SKIP):
            return None
        o = fn('f_' + name, mat, *a, mirror=False, **k)
        if bv:
            C.bevel(o, width=bv, segments=1, angle=35)
        if mirror:
            C.mirrored(o, 'f_' + name + '_R', kit.BODY)
        return o

    return g


prism, box = _bev(kit.prism), _bev(kit.box)
from geo import row, lerp
import fpts as F
from fpts import I, J, LOW, TIP, RC, RE, BC, BE, DIN, UP, JC, ZP, FIN_T, FIN_B, LIP, P33, P41, A, PV, LOWC


def unit(v):
    v = A(v, float)
    return v / (np.linalg.norm(v) + 1e-12)


def mid(a, b, t=0.5):
    return A(a, float) * (1 - t) + A(b, float) * t


# Normal of the headlight lens plane (up and outward)
HN = unit(np.cross(J - TIP, I - TIP))
HN *= np.sign(HN[1])
# Normal of the fang's main face (up)
BN = unit(np.cross(RC - I, BC - I))
BN *= np.sign(BN[1])


# ============================== Registered body panels ==============================
def fang():
    """Fang: a straight blade made of two flat faces. Main face = the triangular shelf from the red line's inner corner
    to its front outer corner; wing tip = the narrow strip along the side of the car to the front wheel arch. The middle
    column is a hard crease
    """
    back = [I, mid(I, BC), BC, mid(BC, BE), BE]
    front = [I, mid(I, RC), RC, mid(RC, RE), RE]
    return dict(mat='M_paint', group='body', depth=0.014, patches=[dict(G=[back, front], cc=[2])])


def lip():
    """Front splitter (carbon fiber): the front edge sits low and reaches forward, the top surface rises rearward to the
    bottom of the intake; both ends run along the side of the car to just ahead of the front wheel arch
    """
    # Photos 41, 31: the tray surfaces at the sides reach 13 cm back and 2.6 cm up
    o = np.array(LIP)
    t = o * [0.93, 1, 1] + [0, 0.006, -0.07]
    back = np.array(
        [(0.97, 0.010, -0.10)] * 3 + [(0.98, 0.020, -0.12)] + [(1.01, 0.026, -0.135)] * 4 + [(0.99, 0.018, -0.10)]
    )
    t[:9] = o[:9] * np.c_[back[:, :1], np.ones((9, 2))] + np.c_[np.zeros(9), back[:, 1:]]
    # The top surface tapers back and inward (no normal offset, so it does not fold over at the bends); the front face
    # is 1.3 cm high
    b = o * [0.92, 1, 1] + [0, -0.016, -0.09]
    e = o + [0, -0.013, 0]
    t[0, 0] = b[0, 0] = 0
    return dict(
        mat='M_carbon_deep',
        group='body',
        sym=True,
        depth=0,
        gap=0,
        patches=[dict(G=[t, o, e, b], cr=[1, 2], cc=F.LIP_KNEE)],
    )


def lens():
    """Headlight lens (clear): the triangle between the rear tip TIP, the Y junction J and the red line's inner corner
    I
    """
    a = row(F.E_HL, 7)
    b = np.array([TIP, mid(TIP, J), J, mid(J, I, 0.25), mid(J, I, 0.5), mid(J, I, 0.75), I])
    m = lerp(a, b, 0.5) + HN * 0.006
    return dict(mat='M_lens', group='body', gap=0, depth=0, patches=[dict(G=[a, m, b])])


lines.register(dict(fang=fang, lip=lip, lens=lens), backed=['fang', 'lip'])


# ============================== Small parts ==============================
def bar(name, mat, p0, p1, w, th, n, cut0=None, cut1=None, lift=0.0, mirror=True):
    """Light bar: a flat prism from p0→p1, width w, thickness th, top face toward n. cut0/cut1 = direction of the angled
    cut at each end (square cut by default)
    """
    p0, p1 = A(p0, float), A(p1, float)
    t = unit(p1 - p0)
    s = unit(np.cross(n, t))
    n = np.cross(t, s)

    def corner(q, c, sg):
        c = s if c is None else unit(c)
        mu = (sg - (q - p0) @ s) / (c @ s)
        return p0 + s * sg + t * ((q - p0) @ t + (c @ t) * mu)

    loop = [corner(p0, cut0, -w / 2), corner(p1, cut1, -w / 2), corner(p1, cut1, w / 2), corner(p0, cut0, w / 2)]
    return prism(name, mat, [q + n * (lift - th) for q in loop], n * th, mirror=mirror)


def rod(name, mat, p0, p1, w, h, n, end0='round', end1='round', lift=0.0, seg=6, taper=1.0):
    """Light guide with a half-round cross-section: p0→p1, width w, height h, crown toward n, smooth normals. end =
    'round' (rounded end) or a direction vector (angled cut along that direction)
    """
    p0, p1 = A(p0, float), A(p1, float)
    t = unit(p1 - p0)
    s_ = unit(np.cross(n, t))
    n = np.cross(t, s_)
    L = np.linalg.norm(p1 - p0)
    r = w / 2
    prof = [(-np.cos(a) * r, np.sin(a) * h) for a in np.linspace(0, np.pi, seg + 1)]  # Cross-section: half an ellipse

    # taper: end width as a multiple of the starting width
    def ring(x, k=1.0, skew=0.0):
        k = k * (1 + (taper - 1) * min(1, max(0, x / L)))
        return [p0 + t * (x + skew * a * k) + s_ * a * k + n * (b * k + lift) for a, b in prof]

    rings = []
    for end, x0, sg in ((end0, 0.0, -1), (end1, L, 1)):
        if isinstance(end, str):
            rr = [ring(x0 + sg * r * np.sin(ph), max(np.cos(ph), 0.02)) for ph in np.linspace(0, np.pi / 2, 5)[::sg]]
        else:
            c = unit(end)
            rr = [ring(x0, 1.0, (c @ t) / (c @ s_))]
        rings += rr if sg < 0 else rr
    q = [
        [rings[i][k], rings[i][k + 1], rings[i + 1][k + 1], rings[i + 1][k]]
        for i in range(len(rings) - 1)
        for k in range(seg)
    ]
    o = poly(name, mat, q, nrm=n, smooth=True)
    for i, end in ((0, end0), (-1, end1)):
        # Angled end face
        if not isinstance(end, str):
            poly(name + f'_c{i + 1}', mat, [rings[i]], nrm=t * (1 if i else -1))
    return o


def bowl(name, c, ax, a1, r1, r2, depth, n=32):
    """Elliptical reflector bowl: two gloss black frames stepping inward + a concave chrome bowl + a small lens in the
    center. a1 = direction of the long axis, r1/r2 = long/short semi-axis
    """
    c = A(c, float)
    ax = unit(ax)
    u = unit(a1 - (a1 @ ax) * ax)
    v = np.cross(ax, u)

    def el(k, z):
        return [
            c + (u * np.cos(a) * r1 + v * np.sin(a) * r2) * k + ax * z
            for a in np.linspace(0, 2 * np.pi, n, endpoint=False)
        ]

    def band(nm, mat, k0, z0, k1, z1, sm=True):
        a, b = el(k0, z0), el(k1, z1)
        poly(name + nm, mat, [[a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]] for i in range(n)], nrm=ax, smooth=sm)

    # Two steps of the outer frame
    band('_sk', 'M_gloss', 1.42, -depth - 0.01, 1.42, 0.012)
    band('_f0', 'M_gloss', 1.42, 0.012, 1.30, 0.012)
    band('_f1', 'M_black', 1.30, 0.012, 1.26, 0.004)
    band('_f2', 'M_gloss', 1.26, 0.004, 1.12, 0.004)
    band('_f3', 'M_black', 1.12, 0.004, 1.08, -0.003)
    band('_r', 'M_chrome', 1.08, -0.003, 1.0, -0.003)
    # Paraboloid
    ks = [1.0, 0.86, 0.68, 0.48, 0.30]
    zs = [-0.003 - depth * (1 - k * k) for k in ks]
    for i in range(4):
        band(f'_b{i}', 'M_chrome', ks[i], zs[i], ks[i + 1], zs[i + 1])
    # Small lens in the center
    band('_l0', 'M_gloss', 0.30, zs[-1], 0.24, zs[-1] + 0.004)
    poly(name + '_l', 'M_light_low', [el(0.24, zs[-1] + 0.004)], nrm=ax)


def pocket(name, loop, d, shrink=0.25, wall='M_black', back='M_black', skin=False):
    """Recessed cavity: loop is the ring of points around the opening, set back along d; the walls face the inside of
    the cavity, the floor faces the opening. Returns the inner ring
    """
    loop = [A(p, float) for p in loop]
    c = sum(loop) / len(loop)
    inner = [p + (c - p) * shrink + d for p in loop]
    n = len(loop)
    for i in range(n):
        q = [loop[i], loop[(i + 1) % n], inner[(i + 1) % n], inner[i]]
        tc = (sum(loop) + sum(inner)) / (2 * n) - sum(q) / 4
        # Split each wall into two triangles: wall and outer skin stay strictly parallel, so even twisted quads do not
        # poke through each other
        for j, tr in enumerate(([q[0], q[1], q[2]], [q[0], q[2], q[3]])):
            nn = unit(np.cross(tr[1] - tr[0], tr[2] - tr[0]))
            nn *= np.sign(nn @ tc) or 1
            poly(f'{name}_w{i}{j}', wall, [tr], nrm=nn)
            # Outer skin: the cavity must not be see-through from the outside
            if skin is True or (isinstance(skin, dict) and i in skin):
                poly(f'{name}_s{i}{j}', 'M_black', [[p - nn * 0.002 for p in tr]], nrm=-nn)
    if skin is True:
        poly(name + '_sb', 'M_black', [[p + unit(d) * 0.002 for p in inner]], nrm=A(d))
    poly(name + '_b', back, [[inner[0], inner[i], inner[i + 1]] for i in range(1, n - 1)], nrm=-A(d))
    return inner


def hexmesh(name, quad, cell=0.022, w=0.003, nrm=(0, 0, 1)):
    """Hexagonal honeycomb mesh: fills the quadrilateral quad (four corner points) with honeycomb, each edge being a
    thin strip that faces outward; the caller adds a black backing behind it
    """
    q = [A(p, float) for p in quad]
    e1 = unit(q[1] - q[0])
    n = unit(np.cross(e1, q[3] - q[0]))
    n *= np.sign(n @ A(nrm, float)) or 1
    e2 = np.cross(n, e1)
    P2 = [((p - q[0]) @ e1, (p - q[0]) @ e2) for p in q]

    def inside(x, y):
        s0 = 0
        for i in range(4):
            (x0, y0), (x1, y1) = P2[i], P2[(i + 1) % 4]
            c = (x1 - x0) * (y - y0) - (y1 - y0) * (x - x0)
            if abs(c) < 1e-9:
                continue
            if s0 == 0:
                s0 = np.sign(c)
            elif np.sign(c) != s0:
                return False
        return True

    r = cell / np.sqrt(3)
    xs = [p[0] for p in P2]
    ys = [p[1] for p in P2]
    loops = []
    ang = [np.pi / 6 + k * np.pi / 3 for k in range(7)]
    for j in range(int((max(ys) - min(ys)) / (1.5 * r)) + 2):
        for i in range(int((max(xs) - min(xs)) / cell) + 2):
            cx = min(xs) + i * cell + (cell / 2 if j % 2 else 0)
            cy = min(ys) + j * 1.5 * r
            if not inside(cx, cy):
                continue
            for k in range(3):
                a = A([cx + r * np.cos(ang[k]), cy + r * np.sin(ang[k])])
                b = A([cx + r * np.cos(ang[k + 1]), cy + r * np.sin(ang[k + 1])])
                t = (b - a) / np.linalg.norm(b - a)
                s_ = A([-t[1], t[0]]) * w / 2
                loops.append(
                    [
                        q[0] + e1 * p[0] + e2 * p[1]
                        for p in (
                            a - s_ - t * w * 0.3,
                            b - s_ + t * w * 0.3,
                            b + s_ + t * w * 0.3,
                            a + s_ - t * w * 0.3,
                        )
                    ]
                )
    return poly(name, 'M_mesh', loops, nrm=n) if loops else None


def circ(c, ax, r, n=32):
    ax = unit(ax)
    u = unit(np.cross(ax, (0, 1, 0)))
    v = np.cross(u, ax)
    return [A(c, float) + (u * np.cos(a) + v * np.sin(a)) * r for a in np.linspace(0, 2 * np.pi, n, endpoint=False)]


def disc(name, mat, c, ax, r, h, n=32, mirror=True, bv=0.0015):
    return prism(name, mat, circ(c, ax, r, n), unit(ax) * h, mirror=mirror, bv=bv if h > 0.004 else 0)


def funnel(name, mat, c, ax, r0, z0, r1, z1, n=32):
    """Ring surface between two circles (r0@z0 → r1@z1, z along the axis): used for both flat rings and concave cones;
    visible from the front, looking along the axis
    """
    ax = unit(ax)
    a = circ(A(c, float) + ax * z0, ax, r0, n)
    b = circ(A(c, float) + ax * z1, ax, r1, n)
    return poly(name, mat, [[a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]] for i in range(n)], nrm=ax, smooth=True)


def eye(name, c, ax, r, lens='M_glass_tint', depth=0.012):
    """Round sensor / projector lamp: gloss black barrel + chrome ring + concave cone + lens"""
    ax = unit(ax)
    disc(name + '_b', 'M_gloss', A(c, float) - ax * 0.02, ax, r * 1.12, 0.02, bv=0)
    funnel(name + '_r', 'M_chrome', c, ax, r * 1.12, 0.0005, r * 0.9, 0.0005)
    funnel(name + '_c', 'M_gloss', c, ax, r * 0.9, 0.0005, r * 0.62, -depth)
    funnel(name + '_l', lens, c, ax, r * 0.62, -depth, 0.0005, -depth + 0.004)


def hb(u, v, dep=0.0):
    """Oblique coordinates in the headlight lens triangle: u along J→I, v along J→TIP, dep = depth below the lens
    surface
    """
    return J + (I - J) * u + (TIP - J) * v - HN * dep


def build():
    FW = unit((0.5, -0.1, 0.85))  # Approximate "outward and forward" direction for the left half of the front end
    # ---------------- Red line along the fang's front edge ----------------
    # Inner corner → front outer corner → ahead of the wheel arch
    e = np.vstack([row([I, RC], 12), row([RC, RE], 8)[1:]]) - BN * 0.006
    nr = np.vstack(
        [
            np.repeat([unit(BN * 0.6 + unit((0.57, 0, 0.82)))], 12, 0),
            np.repeat([unit(BN * 0.5 + A((1.0, 0, 0.1)))], 7, 0),
        ]
    )
    tube('red_fang', 'M_accent', e + nr * 0.002, w=0.011, h=0.003, nrm=nr)
    # The red line folds back a short way at the end of the wing tip
    tube(
        'red_fang_tip',
        'M_accent',
        row([RE - BN * 0.006, mid(RE, BE, 0.8)], 4) + [0.002, 0, -0.003],
        w=0.008,
        h=0.003,
        nrm=(0.6, 0, -0.8),
    )
    # Upright panel from the underside of the wing tip to the splitter
    le = A(LIP[-2])
    lr = A(LIP[-1])
    poly(
        'lip_end',
        'M_carbon',
        [
            [
                RC - BN * 0.016 + [-0.012, 0, 0],
                RE - BN * 0.016 + [-0.012, 0, 0],
                lr + [-0.012, 0.02, 0],
                le + [-0.02, 0.02, 0],
            ]
        ],
        nrm=(1, 0, 0.2),
    )
    # Winglet at the splitter's outer end: a thin carbon fiber plate below the red line, reaching slightly past the wing
    # tip and back to just ahead of the tire
    w0, w1 = RC + [0.012, -0.030, 0.012], RE + [0.014, -0.028, -0.035]
    wi = A((-0.07, 0, 0))
    # Small downturned tab at the rear end
    prism('lip_wing', 'M_carbon', [w0, w1, w1 + wi, w0 + wi + [0, 0, -0.03]], A((0, -0.006, 0)), bv=0.001)
    prism(
        'lip_wtab',
        'M_gloss',
        [
            w1 + [-0.004, -0.006, 0.0],
            w1 + [-0.004, -0.006, 0.05],
            w1 + [-0.004, -0.040, 0.04],
            w1 + [-0.004, -0.040, 0.008],
        ],
        A((-0.008, 0, 0)),
        bv=0.001,
    )
    # Thin bright edge along the splitter's front edge
    lo_ = np.array(LIP)
    tube(
        'lip_edge',
        'M_gloss',
        np.vstack([row(lo_[i : i + 2], 3)[:2] for i in range(len(lo_) - 1)] + [lo_[-1:]]) + [0, -0.002, 0],
        w=0.006,
        h=0.003,
        nrm=(0, 0.6, 0.8),
    )
    # Upper carbon fiber panel of the splitter: its front edge is about 12 cm behind and 3.5 cm above the splitter's
    # front edge
    lu = PV['lip_up']
    dbk = A((-0.05, 0.008, -0.09))
    poly(
        'lip_up', 'M_carbon_matte', [[lu[i], lu[i + 1], lu[i + 1] + dbk, lu[i] + dbk] for i in range(4)], nrm=(0, 1, 0)
    )
    poly(
        'lip_up_f',
        'M_carbon',
        [[lu[i], lu[i + 1], lu[i + 1] + [0, -0.012, 0], lu[i] + [0, -0.012, 0]] for i in range(4)],
        nrm=(0.5, 0, 0.8),
    )
    poly(
        'lip_up_u',
        'M_black',
        [
            [
                lu[i] + [0, -0.012, 0],
                lu[i + 1] + [0, -0.012, 0],
                lu[i + 1] + dbk + [0, -0.02, 0],
                lu[i] + dbk + [0, -0.02, 0],
            ]
            for i in range(4)
        ],
        nrm=(0, -1, 0),
    )
    # ---------------- Y-shaped DRL ----------------
    # Three light guides with real thickness, on top of a gloss black lamp housing. The upper arm ends at an angle, the
    # other two are round
    tH, tU, tL = unit(PV['drl_h'][0] - JC), unit(UP - JC), unit(LOWC - JC)
    nL = unit(FW - (FW @ tL) * tL)
    cutU = unit(F.E_HL[1] - TIP)
    for k, (t_, n_, e_, lf, e1) in enumerate(
        ((tH, HN, DIN, -0.010, 'round'), (tU, HN, UP, -0.010, cutU), (tL, nL, LOWC, 0.000, 'round'))
    ):
        # Glowing light guides: half-round cross-section, 2.8 cm wide at the junction and 1.4 cm at the end (photo 36);
        # the three meet at the junction
        rod(f'drl{k}', 'M_light_drl', JC, e_, 0.028, 0.009, n_, end1=e1, lift=lf, taper=0.5)
        # Black channel, 3 cm wide: a hairline is visible beside the light guide at the junction, 8 mm at the end of the
        # arm
        bar(
            f'drlh{k}',
            'M_gloss',
            JC + t_ * 0.017,
            e_ + t_ * 0.006,
            0.030,
            0.008,
            n_,
            cut1=None if isinstance(e1, str) else e1,
            lift=lf,
        )
        s_ = unit(np.cross(n_, t_))
        L_ = np.linalg.norm(e_ - JC)
        # Thin silver lines along the channel edges
        for sg in (-1, 1):
            tube(
                f'drl_e{k}{sg + 1}',
                'M_chrome',
                row([JC + t_ * 0.030 + s_ * sg * 0.0175, JC + t_ * (L_ - 0.004) + s_ * sg * 0.0110], 3)
                + n_ * (lf - 0.001),
                w=0.003,
                h=0.0015,
                nrm=n_,
            )
    # The three black channels start 1.7 cm from the junction; a black disc below the junction keeps their ends from
    # covering the light guides
    disc('drl_hub', 'M_gloss', JC - unit(HN + nL) * 0.021, unit(HN + nL), 0.022, 0.006, bv=0)
    # ---------------- Headlight interior ----------------
    # Black bowl + carbon fiber trim panel + two flat projector modules + the large lens at the upper outer side
    rim = [hb(0, 0), hb(0.5, 0), hb(1, 0), hb(0.5, 0.5), hb(0, 1)]
    pocket('hl', rim, -HN * 0.06, shrink=0.12, wall='M_gloss', skin=True)
    d0 = 0.022
    bz = [hb(0.07, 0.06, d0), hb(0.84, 0.06, d0), hb(0.50, 0.36, d0 + 0.008), hb(0.07, 0.36, d0 + 0.008)]
    # Lower matte carbon fiber trim panel (right against the horizontal arm, photo 36)
    poly('hl_bezel', 'M_carbon_deep', [bz], nrm=HN)
    ax = unit((0.10, 0.06, 1.0))
    la = unit((I - J) * 0.55 + (TIP - J) * 0.75)
    lb = unit(I - J)
    # Two small slanted lens windows in the trim panel: black slot + glowing lens strip + a thin bright edge on one side
    for k, (u, v) in enumerate(((0.27, 0.20), (0.46, 0.17))):
        c = hb(u, v, d0 + 0.003 - 0.0008)
        q4 = lambda a_, b_, h_=0: [
            c + la * a_ + lb * b_ + HN * h_,
            c - la * a_ + lb * (b_ - 0.012) + HN * h_,
            c - la * a_ - lb * (b_ + 0.012) + HN * h_,
            c + la * a_ - lb * b_ + HN * h_,
        ]
        # Small bullet-shaped lens
        poly(f'hl_win{k}', 'M_black', [q4(0.030, 0.009)], nrm=HN)
        rod(f'hl_winl{k}', 'M_light_low', c - la * 0.020, c + la * 0.020, 0.011, 0.006, HN, lift=0.0004)
        e0 = q4(0.030, 0.009, 0.001)
        tube(f'hl_wine{k}', 'M_chrome', row([e0[0], e0[1]], 3), w=0.0025, h=0.0012, nrm=HN)
    vs = (0.36, 0.47, 0.58, 0.70)
    ds = (d0 + 0.008, d0 + 0.022, d0 + 0.036)
    edges = [[bz[3], bz[2]]]
    for k in range(3):  # Three matte carbon fiber steps, each deeper than the one before; gloss black risers
        u1a, u1b = 0.93 - vs[k] * 1.2, 0.93 - vs[k + 1] * 1.2
        q0, q1, q2, q3 = (
            hb(0.07, vs[k], ds[k]),
            hb(u1a, vs[k], ds[k]),
            hb(u1b, vs[k + 1], ds[k]),
            hb(0.07, vs[k + 1], ds[k]),
        )
        poly(f'hl_step{k}', 'M_carbon_deep', [[q0, q1, q2, q3]], nrm=HN)
        if k:
            poly(
                f'hl_rise{k}', 'M_gloss', [[hb(0.07, vs[k], ds[k - 1]), hb(u1a, vs[k], ds[k - 1]), q1, q0]], nrm=J - TIP
            )
            edges.append([hb(0.07, vs[k], ds[k - 1]), hb(u1a, vs[k], ds[k - 1])])
    poly('hl_rise0', 'M_gloss', [[bz[3], bz[2], hb(0.93 - vs[0] * 1.2, vs[0], ds[0]), hb(0.07, vs[0], ds[0])]], nrm=HN)
    # Thin bright lines along the step edges
    for k, e_ in enumerate(edges):
        tube(f'hl_edge{k}', 'M_chrome', row(e_, 3), w=0.0025, h=0.0012, nrm=HN)
    # High beam unit: one large and one small elliptical reflector bowl, with frames stepping inward
    a1 = unit(I - TIP)
    c = hb(0.15, 0.66, 0.026)
    bowl('hl_proj', c, ax, a1, 0.046, 0.034, 0.030)
    c2 = hb(0.37, 0.50, 0.030)
    bowl('hl_proj2', c2, ax, a1, 0.032, 0.024, 0.022)
    # ---------------- Upper intake ----------------
    # Air curtain inlet below the horizontal arm and above the fang
    # Sharp corner cut flat (otherwise the upper and lower walls cross at the tip) and closed with a small black panel;
    # only the floor wall along the blade's rear edge gets a downward-facing outer skin
    d1 = A((-0.10, 0.0, -0.10))
    t0, t1 = mid(I, DIN, 0.75), mid(I, BC, 0.28)
    pocket('duct_u', [t0, DIN, J, LOW, BC, t1], d1, shrink=0.2, wall='M_gloss', skin={4: 1})
    poly('duct_u_tip', 'M_black', [[I, t0, t1]], nrm=FW)
    # Small carbon fiber shelf below the horizontal arm
    prism(
        'duct_u_shelf',
        'M_carbon',
        [
            mid(DIN, J, 0.05) + [0, -0.035, -0.01],
            mid(DIN, J, 0.97) + [0, -0.035, -0.01],
            mid(DIN, J, 0.9) + [-0.02, -0.05, -0.05],
            mid(DIN, J, 0.1) + [-0.02, -0.05, -0.05],
        ],
        A((0, -0.006, 0)),
        bv=0,
    )
    eye('duct_u_sens', P41(1335, 736, JC[2] - 0.02), (0.25, 0.0, 1), 0.016)  # Small round sensor below the Y junction
    # ---------------- Lower intake (the large mouth below the fang) ----------------
    # Honeycomb mesh deep inside, with a trim panel on the inboard side that carries a round fog lamp and horizontal
    # louvers
    FT, FB = FIN_T, FIN_B
    d2 = A((-0.05, 0, -0.12))
    d3 = A((-0.10, 0, -0.05))
    Ib = I - BN * 0.016
    Rb = RC - BN * 0.016 + [0, 0.0, 0]
    poly(
        'duct_l_floor',
        'M_black',
        [[FB + [0, -0.02, -0.05], Rb + [0, -0.03, -0.05], Rb + d3 + [0, 0.0, 0], FB + d2 + [0, 0.0, 0]]],
        nrm=(0, 1, 0),
    )
    # Deep inside: hexagonal mesh (the web material draws the holes)
    mq = [FT + d2, Ib + d2, Rb + d3, FB + d2 + [0, 0.02, 0]]
    poly('duct_l_back', 'M_honeycomb', [mq], nrm=FW)
    # Fog lamp mount on the inboard side (triangulated from photos 41, 31): a "<"-shaped bracket reaches out from below
    # the nose bar and holds a deep round lamp; below it are 5 horizontal slats
    P0, PU, PD, LC = (
        A((0.2892, 0.3633, 2.416)),
        A((0.3700, 0.3455, 2.397)),
        A((0.3850, 0.2540, 2.382)),
        A((0.4158, 0.3272, 2.365)),
    )
    fw = unit((0.12, 0.05, 1))
    ax = unit((0.14, 0.0, 1))
    bar('pod_arm', 'M_carbon_matte', P0 + [-0.004, 0.008, 0.002], PD, 0.017, 0.028, fw)
    bar('pod_arm_u', 'M_gloss', P0 + [0, 0.004, -0.002], PU, 0.006, 0.014, fw)
    disc('fog_b', 'M_black', LC - ax * 0.050, ax, 0.040, 0.050, bv=0)
    funnel('fog_r', 'M_metal', LC, ax, 0.040, 0.0005, 0.0375, 0.0005)
    funnel('fog_c', 'M_black', LC, ax, 0.0375, 0.0005, 0.023, -0.016)
    funnel('fog_c2', 'M_gloss', LC, ax, 0.023, -0.016, 0.0205, -0.013)
    funnel('fog_l', 'M_glass_tint', LC, ax, 0.0205, -0.013, 0.0005, -0.006)
    A0, B0 = A((0.4180, 0.2671, 2.3680)), A((0.5000, 0.2810, 2.3030))
    bkd = A((-0.010, 0.006, -0.034))
    for k in range(5):
        dk = A((0.003, -0.0168, 0.0015)) * k
        prism(f'vane{k}', 'M_black', [A0 + dk, B0 + dk, B0 + dk + bkd, A0 + dk + bkd], A((0, -0.0042, 0)), bv=0.001)
    e1 = unit(B0 - A0)
    q = lambda a, y: A((A0[0], y, A0[2])) + [e1[0] * a, 0, e1[2] * a] + [-0.012, 0, -0.040]
    pan = [q(-0.02, 0.305), q(0.115, 0.318), q(0.125, 0.165), q(-0.02, 0.165)]
    poly('duct_l_panel', 'M_black', [pan], nrm=fw)
    # Small visor above the round lamp
    prism(
        'fog_hood',
        'M_gloss',
        [
            PU + [0, 0.006, 0],
            LC + [0.030, 0.030, 0.004],
            LC + [0.042, 0.006, 0],
            LC + [0.036, 0.010, -0.045],
            PU + [0, 0.006, -0.045],
        ],
        A((0, -0.004, 0)),
        bv=0,
    )
    # ---------------- Fin ----------------
    # A thin blade with a silver front edge and red sides; a black bulkhead fills the space above it, up to the nose bar
    r0, r1 = F.FIN_RED
    ft = r0 + (r0 - r1) * 0.12
    fb = r1 + (r1 - r0) * 0.10
    prism(
        'fin',
        'M_metal',
        [ft + [-0.003, 0, 0], fb + [-0.003, 0, 0], fb + [-0.003, -0.004, -0.060], ft + [-0.003, 0.004, -0.036]],
        A((0.006, 0, 0)),
        bv=0.0015,
    )
    # Both sides are red, only the front edge is silver (photos 00, 06, 25, 31)
    for sg, nm in ((-1, 'fin_side'), (1, 'fin_side_o')):
        poly(
            nm,
            'M_accent',
            [
                [
                    ft + [sg * 0.0036, -0.003, -0.004],
                    fb + [sg * 0.0036, 0.003, -0.004],
                    fb + [sg * 0.0036, 0.002, -0.056],
                    ft + [sg * 0.0036, 0.000, -0.032],
                ]
            ],
            nrm=(sg, 0, 0),
        )
    # Nose bar: the forward-facing carbon fiber facet below the hood's front edge; its upper edge uses the control
    # points of the hood's front edge
    G = lines.hood()['patches'][0]['G']
    top = [A(r[-1], float) + [0, -0.004, 0.002] for r in G]
    B_ = F.BAR_B
    poly('nose', 'M_carbon_matte', [[top[i], top[i + 1], B_[i + 1], B_[i]] for i in range(3)], nrm=(0, 0.3, 1))
    # ---------------- Center ----------------
    # Recess behind the license plate, plate mount (a flat panel wider than the plate), short horizontal bars, sensors
    bt = F.BAR_B
    bk = [p + [0, -0.012, -0.075] for p in bt]
    lo = [A((p[0], LIP[0][1] + 0.03, p[2] - 0.012)) for p in bk]
    lo[-1][0] = FB[0]
    bk[-1][0] = FT[0]
    # Center grille: hexagonal mesh
    poly('grille_c', 'M_black', [[bt[i], bt[i + 1], bk[i + 1], bk[i]] for i in range(3)], nrm=(0, 0.2, 1))
    poly('grille_c_hc', 'M_honeycomb', [[bk[i], bk[i + 1], lo[i + 1], lo[i]] for i in range(3)], nrm=(0, 0.2, 1))
    poly(
        'grille_c_bot',
        'M_black',
        [[lo[i], lo[i + 1], lo[i + 1] + [0, 0, -0.10], lo[i] + [0, 0, -0.10]] for i in range(3)],
        nrm=(0, -1, 0),
    )
    # Bulkhead: closes the gaps between the outer end of the nose bar, the center recess and the fin (visible from both
    # sides)
    wall = [bt[3], bk[3], lo[3], fb + [0, -0.004, -0.02], ft + [0, 0.012, -0.02], FT + [0, 0.02, 0]]
    for sg, nm in ((1, 'pod_wall'), (-1, 'pod_wall_in')):
        poly(nm, 'M_black', [[p + [sg * 0.001, 0, 0] for p in wall]], nrm=(sg, 0, 0))
    poly('pod_top', 'M_black', [[bt[3], I - BN * 0.016, I - BN * 0.016 + d2, FT + [0, 0.02, 0]]], nrm=(0, -1, 0.3))
    # Upward-facing side (visible when looking down from the upper intake)
    poly(
        'pod_top_up',
        'M_black',
        [[p + [0, 0.002, 0] for p in (bt[3], I - BN * 0.016, I - BN * 0.016 + d2, FT + [0, 0.02, 0])]],
        nrm=(0, 1, -0.3),
    )
    # Black license plate backing (measured: half-width 0.258, height 0.113)
    pt, pb_ = PV['pb']
    yc = (pt[1] + pb_[1]) / 2
    hw = pt[0]
    box('plate_mount', 'M_black', (0, yc, ZP - 0.012), (2 * hw, pt[1] - pb_[1], 0.024), mirror=False)
    # Two short horizontal bars at each end of the panel
    for k in range(2):
        box(f'slot{k}', 'M_gloss', A((hw - 0.028, yc + 0.018 - k * 0.034, ZP + 0.003)), (0.034, 0.007, 0.008), bv=0.001)
    # Round sensors at both ends of the nose bar
    eye('bar_sens', A((0.3235, 0.3830, 2.4470)), (0.42, -0.25, 1), 0.0135, depth=0.006)
    # Small camera in the center
    c0 = mid(top[0], bt[0]) * [0, 1, 1]
    box('cam_c', 'M_gloss', c0 + [0, -0.004, 0.001], (0.022, 0.016, 0.008), mirror=False, bv=0.0015)
    disc('cam_cl', 'M_glass_tint', c0 + [0, -0.004, 0.005], (0, 0.15, 1), 0.0045, 0.002, n=16, mirror=False)
    # ---------------- Black air curtain outlet above the wing tip, side marker on the fender ----------------
    # Black base panel between the lower edge of the cheek and the wing tip (air curtain outlet)
    prism(
        'curtain',
        'M_black',
        [P33(1504, 682, RE[0] + 0.001), P33(1560, 681, LOW[0] + 0.012), BC + [0.006, 0.004, 0], BE + [0.003, 0, 0]],
        A((-0.006, 0, 0)),
    )
    # The side marker has to follow the fender surface, so it is made in exterior.py (marker)


def rx(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def ry(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
