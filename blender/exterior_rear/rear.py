"""Rear end and engine cover: rear deck, engine cover and louvers, taillights, exhaust surround, rear bumper, diffuser.
Called by blender/exterior.py.
The functions in PANELS return control meshes (for the format, see part in exterior_body/sub.py); build() runs after all
panels have been generated and adds small parts such as light strips, fins and inner walls.
The edges shared with the roof and rear fender are in exterior_body/lines.py (read-only): PB CREST CR_END PB_END SL_END
TL_FRONT RS_TOP ROOF_CORNER.
The rear-end points were triangulated from photos 30, 53, 38. They are all in the "measured points" section, the only
place to edit when changing the shape. The rear wing, the exhaust pipes and the engine itself are in details.glb.
"""

import bpy
import lines
from lines import *
import kit
from kit import *

# The engine cover and engine bay have a file of their own
from bay import engine_cover, build_cover, ec_lines, STEPS, BAY_DOUBLE


def deck_strip():
    """Black band between the red roof line and the inner edge of the paint (wider toward the rear)"""
    o = np.vstack([S(*PB), [REC_F[2]], [REC_F[0]]])
    c = np.vstack([row(S(*CREST), 11), [CR_END]])
    return dict(mat='M_gloss', group='body', patches=[dict(G=[c, o])])


# ============================== Rear end: measured points ==============================
# Triangulated from the photo pairs 53+48, 53+30 and 38+51, then projected onto several other photos as a check; error
# about 2–8 mm (left side, x>0).
# All rows of the rear deck lid share one set of columns: 0..KB is the main deck between the two wing struts (columns
# 1..4 are the notch between the two exhaust tips), KB..last is the painted strip above the taillight, outboard of the
# strut
KB = 8
# Middle of the main deck (columns 0..KB); its outer end = inner side of the strut foot
DECK_TOP = [
    (0, 0.950, -2.10),
    (0.028, 0.950, -2.10),
    (0.050, 0.950, -2.10),
    (0.082, 0.950, -2.10),
    (0.108, 0.950, -2.10),
    (0.220, 0.941, -2.10),
    (0.270, 0.931, -2.10),
    (0.325, 0.910, -2.10),
    (0.372, 0.886, -2.097),
]
DECK_IN = (0.243, 0.905, -1.992)  # Front outer corner of the main deck's paint (photo 45)
# Rear edge of the black recess outboard of the strut = inner edge of the painted strip (columns KB..last, photo 48)
REC = [
    (0.404, 0.8635, -2.1735),
    (0.500, 0.857, -2.148),
    (0.600, 0.856, -2.116),
    (0.655, 0.858, -2.085),
    (0.703, 0.867, -2.026),
    (0.740, 0.878, -1.975),
    PB_END,
]
# Front edge of the recess = rear edge of the black roof band
REC_F = [
    (0.430, 0.884, -2.030),
    (0.497, 0.884, -1.991),
    (0.563, 0.885, -1.951),
    (0.631, 0.886, -1.908),
    (0.700, 0.887, -1.862),
    (0.712, 0.888, -1.872),
    PB_END,
]
LIP = [
    (0, 0.9255, -2.223),
    (0.028, 0.9255, -2.2245),
    (0.050, 0.926, -2.238),
    (0.082, 0.927, -2.275),
    (0.108, 0.928, -2.2915),
    (0.236, 0.925, -2.291),
    (0.291, 0.896, -2.272),
    (0.371, 0.842, -2.245),
    (0.42, 0.8405, -2.2285),
    (0.51, 0.838, -2.199),
    # Lower edge of the rear deck lid: set back in the middle to clear the exhaust tips, then sweeps up at an angle past
    # the taillight junction
    (0.627, 0.839, -2.161),
    (0.672, 0.8405, -2.138),
    (0.73, 0.856, -2.059),
    (0.79, 0.8765, -1.972),
    SL_END,
]
# How far the trailing-edge crease is above the lower edge: middle, outboard of the strut (and 1.2 cm farther forward)
LIP_UP = (0.018, 0.014)
LIP_IN = 0.014  # Width of the overhang from the lower edge in to the black lamp face
# Taillight face, columns running outward from the center of the car: T under the overhang, U above the light bar, D
# below the light bar, B the ridge below the lamp, F the lower crease; the outermost column = rear edge of the fender
# (measured lamp_out)
# Ridge below the lamp (B)
LAMP_LOW = [
    (0.345, 0.763, -2.260),
    (0.385, 0.784, -2.255),
    (0.499, 0.781, -2.213),
    (0.587, 0.776, -2.178),
    (0.676, 0.771, -2.144),
    (0.745, 0.750, -2.101),
    (0.811, 0.727, -2.060),
    (0.850, 0.727, -2.035),
    (0.886, 0.776, -1.990),
]
# Lower crease of the tail (F): runs across the whole rear end
FOLD = [
    (0, 0.7275, -2.262),
    (0.244, 0.7265, -2.262),
    (0.262, 0.724, -2.262),
    (0.345, 0.721, -2.250),
    (0.409, 0.717, -2.238),
    (0.47, 0.716, -2.220),
    (0.567, 0.714, -2.186),
    (0.66, 0.711, -2.151),
    (0.754, 0.710, -2.117),
    (0.80, 0.7105, -2.095),
    (0.848, 0.727, -2.045),
    RS_TOP,
]
# Lower edge of the face that slopes down and forward from the lower crease; farther in is the black air duct
E1 = [
    (0, 0.690, -2.205),
    (0.262, 0.690, -2.205),
    (0.345, 0.688, -2.197),
    (0.42, 0.685, -2.180),
    (0.508, 0.681, -2.150),
    (0.582, 0.674, -2.116),
    (0.672, 0.661, -2.062),
    (0.76, 0.650, -2.018),
    (0.83, 0.645, -1.985),
]
# Y-shaped light bar: inner end, junction, upper arm tip, lower arm tip (measured tl_in/tl_y/tl_up/tl_lo)
BAR_IN, BAR_Y, BAR_UP, BAR_DN = (
    (0.394, 0.814, -2.226),
    (0.711, 0.811, -2.095),
    (0.844, 0.848, -1.901),
    (0.847, 0.751, -2.012),
)
BAR_W = dict(bar=0.0155, up=0.0155, dn=0.0145)  # Width of the light strips
LENS_W, LENS_T = 0.042, 0.004  # Width and thickness of the dark red lens behind the light strips
# Hexagonal exhaust tips: center, half-width, half-height (measured exh_*)
HEX_C, HEX_W, HEX_H = (0.172, 0.816), 0.142, 0.057
# Outline of the gloss black housing that joins the two exhaust tips like a pair of glasses (seen face-on, left half)
HOUS = [
    (0, 0.857),
    (0.033, 0.857),
    (0.096, 0.895),
    (0.235, 0.895),
    (0.262, 0.880),
    (0.336, 0.824),
    (0.336, 0.806),
    (0.316, 0.781),
    (0.262, 0.731),
    (0.244, 0.727),
    (0, 0.7275),
]


# z of the housing's front face: the upper half leans slightly rearward
def hous_z(y):
    return -2.259 - max(y - 0.82, 0) * 0.28


# Size of the housing's hole relative to the exhaust tip, how far the hole is recessed from the outer edge
HOUS_HOLE, HOUS_DEEP = 1.13, 0.040
EXH_WALL = -2.195  # z of the back panel behind the exhaust pipes
# Rear edge of the horizontal carbon fiber blade: high in the middle, low at the sides, sweeping forward all the way out
BLADE = [
    (0, 0.604, -2.362),
    (0.108, 0.604, -2.361),
    (0.199, 0.602, -2.355),
    (0.278, 0.601, -2.345),
    (0.330, 0.591, -2.338),
    (0.372, 0.575, -2.331),
    (0.42, 0.559, -2.322),
    (0.509, 0.554, -2.264),
    (0.598, 0.549, -2.204),
    (0.685, 0.544, -2.144),
    (0.771, 0.538, -2.083),
    (0.870, 0.528, -2.026),
]
BLADE_IN = 0.10  # Width of the blade's top surface
# Lower edge (x, y) of the carbon fiber face below the blade's rear edge: the stretch above the license plate
FACE_C = [(0, 0.535), (0.108, 0.535), (0.199, 0.535), (0.278, 0.533), (0.330, 0.528), (0.372, 0.525), (0.42, 0.522)]
# The stretch outboard of the fin (including the red reflector)
FACE_S = [(0.42, 0.457), (0.509, 0.455), (0.598, 0.452), (0.685, 0.443), (0.771, 0.435), (0.858, 0.424)]
FACE_LEAN = 0.30  # How far the face moves forward per meter going down
# License plate mesh panel below the middle of the blade; tilt = rearward shift per 1 m going down (measured: the
# plate's lower edge is 3 cm farther back than its upper edge)
PLATE_PANEL = dict(x=0.42, y0=0.40, ym=0.530, y1=0.596, z=-2.243, tilt=0.306)
# Fins: x, side profile (z, y); points 1..4 are the rear edge with the red trim (measured fiu_t/fi_t/fi_b/fi_lo)
FINS = [
    dict(
        x=0.430,
        prof=[
            (-2.10, 0.672),
            (-2.180, 0.662),
            (-2.32, 0.542),
            (-2.356, 0.492),
            (-2.20, 0.259),
            (-1.62, 0.122),
            (-1.62, 0.25),
            (-1.95, 0.50),
        ],
    ),
    # Measured fou_t/fo_t/fo_b/fo_lo; both fins extend forward to the underbody, and the outer one is the side wall of
    # the diffuser
    dict(
        x=0.655,
        prof=[
            (-1.99, 0.660),
            (-2.070, 0.650),
            (-2.196, 0.536),
            (-2.227, 0.483),
            (-2.085, 0.269),
            (-1.62, 0.122),
            (-1.62, 0.30),
            (-1.85, 0.50),
        ],
    ),
]
# Small base where the rear wing strut stands (the strut itself is in details.glb)
STRUT_BASE = dict(c=(0.408, 0.868, -2.080), size=(0.040, 0.030, 0.120))
FIN_T, FIN_LEAN = 0.014, 0.0  # Fin thickness, outward flare per meter going down
# Dark red reflector on the carbon fiber face between the two fins: left/right, top/bottom
VANE = dict(x0=0.438, x1=0.648, y0=0.493, y1=0.459)
# Carbon fiber corner panel behind the rear wheel: upper corner, middle of the crease, lower corner, lower arch point,
# upper arch point (measured fang_*)
CORNER = [
    (0.870, 0.528, -2.026),
    (0.858, 0.424, -1.963),
    (0.879, 0.285, -1.880),
    (0.908, 0.260, -1.790),
    (0.960, 0.484, -1.790),
]
# Small trapezoidal plaque above the blade for the rear lettering: y, half-width and z of the lower and upper edges
TAB = dict(y0=0.607, x0=0.131, z0=-2.338, y1=0.652, x1=0.093, z1=-2.300)
TUN_Y, TUN_Z = 0.123, -1.62  # Height and position of the innermost end of the diffuser tunnel


def _inward(P, d, taper=None):
    """Push a row of points into the car by d along its normal in the horizontal plane (toward +z in the middle,
    gradually turning toward -x farther out)
    """
    P = A(P, float)
    out = P.copy()
    for i in range(len(P)):
        t = P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]
        t = A((t[0], t[2]))
        t /= np.linalg.norm(t) + 1e-9
        k = d * (1 if taper is None else taper[i])
        out[i, 0] -= t[1] * k
        out[i, 2] += t[0] * k
    return out


def grid(name, mat, rows, nrm, mirror=True, sharp=35, parent=0):
    """Connect a few rows of points directly into a quad mesh (same number of points in every row), facing nrm as a
    whole
    """
    R = [A(r, float) for r in rows]
    n = len(R[0])
    V = [tuple(p) for r in R for p in r]
    F = [
        (i * n + j, i * n + j + 1, (i + 1) * n + j + 1, (i + 1) * n + j)
        for i in range(len(R) - 1)
        for j in range(n - 1)
    ]
    o = C.mesh(name, V, F, mat, kit._p(parent))
    orient(o, nrm)
    C.sharp(o, sharp)
    if mirror:
        C.mirrored(o, name + '_R', kit._p(parent))
    return o


def bar(name, mat, P, nrm, hs, d, off=0, mirror=True):
    """Bar with a rectangular cross-section along a polyline: P points, nrm outward direction at each point, hs
    half-height at each point, d inward thickness, off outward shift of the whole bar
    """
    P = A(P, float)
    N_ = A(nrm, float)
    V = []
    F = []
    m = len(P)
    for i in range(m):
        t = P[min(i + 1, m - 1)] - P[max(i - 1, 0)]
        t /= np.linalg.norm(t)
        n = N_[i] / np.linalg.norm(N_[i])
        up = np.cross(t, n)
        up = up / np.linalg.norm(up) * (1 if np.cross(t, n)[1] > 0 else -1)
        c = P[i] + n * off
        V += [c + up * hs[i], c - up * hs[i], c - up * hs[i] - n * d, c + up * hs[i] - n * d]
    for i in range(m - 1):
        for k in range(4):
            F.append((i * 4 + k, i * 4 + (k + 1) % 4, (i + 1) * 4 + (k + 1) % 4, (i + 1) * 4 + k))
    F += [(0, 1, 2, 3), tuple((m - 1) * 4 + k for k in (3, 2, 1, 0))]
    o = C.mesh(name, [tuple(v) for v in V], F, mat, kit._p(0), smooth=False)
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(o.data)
    bm.free()
    if mirror:
        C.mirrored(o, name + '_R', kit._p(0))
    return o


def halfround(name, mat, P, nrm, hw, off=0, seg=6, cap=3, mirror=True):
    """Light strip with a half-round cross-section along a polyline (smooth normals, rounded ends): P points, nrm
    outward direction at each point, hw half-width at each point, off outward shift of the whole strip
    """
    P = A(P, float)
    N_ = A(nrm, float)
    m = len(P)
    R = []
    fr = lambda i: (lambda t, n: (t, n, np.cross(t, n) / np.linalg.norm(np.cross(t, n))))(
        (P[min(i + 1, m - 1)] - P[max(i - 1, 0)]) / np.linalg.norm(P[min(i + 1, m - 1)] - P[max(i - 1, 0)]),
        N_[i] / np.linalg.norm(N_[i]),
    )
    ring = lambda c, n, u, r: [c + u * r * np.cos(a_) + n * r * np.sin(a_) for a_ in np.linspace(0, np.pi, seg + 1)]
    # Rounded start
    t, n, u = fr(0)
    R += [
        ring(P[0] + n * off - t * hw[0] * np.sin(b_), n, u, hw[0] * np.cos(b_))
        for b_ in np.linspace(np.pi / 2 * 0.96, 0, cap + 1)[:-1]
    ]
    for i in range(m):
        t, n, u = fr(i)
        R.append(ring(P[i] + n * off, n, u, hw[i]))
    # Rounded end
    R += [
        ring(P[-1] + n * off + t * hw[-1] * np.sin(b_), n, u, hw[-1] * np.cos(b_))
        for b_ in np.linspace(0, np.pi / 2 * 0.96, cap + 1)[1:]
    ]
    k = seg + 1
    V = [tuple(q) for r in R for q in r]
    F = [
        (i * k + j, i * k + j + 1, (i + 1) * k + j + 1, (i + 1) * k + j) for i in range(len(R) - 1) for j in range(seg)
    ]
    o = C.mesh(name, V, F, mat, kit._p(0), smooth=True)
    orient(o, N_.mean(0))
    if mirror:
        C.mirrored(o, name + '_R', kit._p(0))
    return o


def _ray_poly(c, a, loop):
    """Intersection of the ray from c at angle a with the polygon loop (2D)"""
    d = A((np.cos(a), np.sin(a)))
    best = None
    for i in range(len(loop)):
        p, q = A(loop[i], float), A(loop[(i + 1) % len(loop)], float)
        e = q - p
        den = d[0] * e[1] - d[1] * e[0]
        if abs(den) < 1e-12:
            continue
        w = p - c
        t = (w[0] * e[1] - w[1] * e[0]) / den
        u = (w[0] * d[1] - w[1] * d[0]) / den
        if t > 0 and -1e-9 <= u <= 1 + 1e-9 and (best is None or t < best):
            best = t
    return A(c) + d * best


def hex_loop(s=1.0):
    cx, cy = HEX_C
    w, h = HEX_W * s, HEX_H * s
    return [
        (cx + w, cy),
        (cx + w * 0.68, cy + h),
        (cx - w * 0.68, cy + h),
        (cx - w, cy),
        (cx - w * 0.68, cy - h),
        (cx + w * 0.68, cy - h),
    ]


REC_Y = 0.800  # Height of the floor of the black recess outboard of the strut
# Tilted hexagonal plate in the recess (photo 48)
REC_HEX = [
    (0.421, 0.845, -2.106),
    (0.417, 0.840, -2.058),
    (0.452, 0.815, -1.993),
    (0.498, 0.800, -1.979),
    (0.503, 0.800, -2.021),
    (0.447, 0.835, -2.098),
]


# Trailing-edge crease; its outermost point lies on the seam between the rear deck lid and the sail panel
def _lip_up():
    u = A(LIP, float)
    u[:, 1] += np.interp(u[:, 0], [0, 0.25, 0.40], [LIP_UP[0], LIP_UP[0], LIP_UP[1]])
    u[:, 2] += 0.012
    u[-1] = lines.LID_M
    u[-2] = lerp(u[-2], LIP[-2], 0.3)
    return u


def tail_band():
    """Painted rear deck (between the two wing struts): from the rear edge of the stepped louvers, under the rear wing,
    to the trailing edge, with a notch in line with the gap between the two exhaust tips
    """
    dk = A(DECK_TOP, float)[: KB + 1]
    c, e, t, cr_ = ec_lines()
    k = STEPS['rows'][1]
    # The outer edge runs diagonally from DECK_IN to the inner side of the strut foot
    front = np.vstack([[c[k]], [e[k] + (0, 0.006, 0)], [DECK_IN]])
    front = row(front, 1, sharp=True, at=dk[:, 0] / dk[-1, 0])
    return dict(
        mat='M_paint',
        group='body',
        sym=True,
        gap=0,
        depth=0,
        patches=[dict(G=[front, dk, _lip_up()[: KB + 1], A(LIP, float)[: KB + 1]], cr=[2], crv=0.6)],
    )


def tail_strip():
    """Painted strip above the taillight, outboard of the strut: rear edge of the black recess → trailing-edge crease →
    lower edge; the outer end is a small triangular face, separated from the sail panel by a gap
    """
    u, lp, rc = _lip_up()[KB:], A(LIP, float)[KB:], A(REC, float)
    return dict(
        mat='M_paint',
        group='body',
        gap=0,
        depth=0,
        patches=[
            dict(
                G=[
                    rc,
                    lerp(rc, u, 0.55) + A([0.001, 0.001, 0.001, 0.002, 0.003, 0.004, 0])[:, None] * (0, 1, 0),
                    u,
                    lp,
                ],
                cr=[2],
                crv=0.6,
            )
        ],
    )


# Rear bumper red line (measured red_rr), also the upper edge of the black side panel
SIDE_RED = [lines.PT('red_rr_05'), lines.PT('red_rr_03'), lines.PT('red_rr_01'), RS_TOP]
# Upper edge of the side panel: red line → lower outer corner of the taillight → joins the lower crease of the tail
SIDE_TOP = [SIDE_RED[0], lerp(SIDE_RED[0], SIDE_RED[1], 0.5), SIDE_RED[1], SIDE_RED[2], RS_TOP, FOLD[-2], FOLD[-3]]
# Lower edge of the side panel (photos 53+38, checked against side photo 33): runs diagonally forward and down; below it
# is an air duct that opens to the side
SIDE_LOW = [
    (1.013, 0.515, -1.772),
    (1.012, 0.527, -1.832),
    (0.975, 0.570, -1.908),
    (0.930, 0.612, -1.971),
    (0.895, 0.646, -2.020),
    (0.850, 0.690, -2.078),
    (0.812, 0.702, -2.092),
]
# The edge of the horizontal carbon fiber blade wraps around the corner of the car, all the way to the rear wheel arch
SIDE_EDGE = [(0.960, 0.484, -1.790), (0.931, 0.498, -1.870), (0.900, 0.513, -1.950), BLADE[-1]]


def rear_side():
    """Black side panel behind the rear wheel (satin in the photos, no reflections): its upper edge is the red line
    below the fender, its lower edge runs diagonally forward and down
    """
    r0, r1 = A(SIDE_TOP, float), A(SIDE_LOW, float)
    out = A((0.55, 0, -0.45))
    k = A([0.2, 0.6, 1, 1, 0.8, 0.3, 0])[:, None]
    m1, m2 = lerp(r0, r1, 0.4) + out * 0.010 * k, lerp(r0, r1, 0.75) + out * 0.009 * k
    r2 = r1 - out * 0.045 * A([1, 1, 1, 1, 0.9, 0.5, 0.2])[:, None] + (0, 0.006, 0)
    return dict(mat='M_black', group='body', level=1, gap=0, depth=0, patches=[dict(G=[r0, m1, m2, r1, r2], cr=[3])])


lines.register(
    dict(
        deck_strip=deck_strip,
        engine_cover=engine_cover,
        tail_band=tail_band,
        tail_strip=tail_strip,
        rear_side=rear_side,
    ),
    backed=['engine_cover', 'deck_strip'],
    level3=['engine_cover'],
)
DOUBLE_PARTS = BAY_DOUBLE + ['side_slot', 'side_post', 'end_panel']  # Thin sheets made in build() that need both sides


def _at_x(L, xs):
    """Points on polyline L at the given x values (x is monotonic along L)"""
    L = A(L, float)
    o = np.argsort(L[:, 0])
    L = L[o]
    return np.stack([np.asarray(xs, float), np.interp(xs, L[:, 0], L[:, 1]), np.interp(xs, L[:, 0], L[:, 2])], 1)


def _arms(x):
    """Upper and lower points of the light bar centerline at x: inboard of the junction both lie on the single
    horizontal bar, outboard the bar splits into an upper and a lower arm (extrapolated in a straight line beyond the
    tips)
    """
    i, y, u, d = (A(q, float) for q in (BAR_IN, BAR_Y, BAR_UP, BAR_DN))
    if x <= y[0]:
        p = i + (y - i) * (x - i[0]) / (y[0] - i[0])
        return p, p
    return y + (u - y) * (x - y[0]) / (u[0] - y[0]), y + (d - y) * (x - y[0]) / (d[0] - y[0])


def build_tail():
    """Taillight face, exhaust housing, lower crease face, horizontal blade, license plate mesh panel"""
    tube('red_rear', 'M_accent', row(SIDE_RED, 8), nrm=(1, 0, -0.6))
    lip = A(LIP, float)
    under_lip = _inward(lip, LIP_IN) + (0, 0.003, 0)
    under_lip[-1] = lip[-1]
    grid('lip_under', 'M_gloss', [lip, under_lip], (0, -1, 0))  # Underside of the trailing edge
    # ---- Small black platform under the strut foot, black recess outboard of the strut ----
    # The recess has four walls, a carbon fiber floor and a tilted hexagonal plate
    c_, e_, t_, cr_ = ec_lines()
    k = STEPS['rows'][1]
    m_, fw = A(REC, float), A(REC_F, float)
    dn = A((0, 0.002, 0))
    i0, i1 = A(DECK_IN), A(DECK_TOP[-1])
    poly(
        'deck_fill',
        'M_gloss',
        [
            [i0 - dn, t_[k] - dn, t_[k + 1] - dn, i1 - dn],
            [i1 - dn, t_[k + 1] - dn, cr_[k + 1] - dn, fw[0]],
            [i1 - dn, fw[0], m_[0] - dn],
        ],
        nrm=(0, 1, 0),
    )
    low = lambda q, f=1.0: np.stack(
        [q[:, 0], np.minimum(REC_Y + np.r_[np.zeros(len(q) - 2), 0.02, 0.05], q[:, 1] - 0.01), q[:, 2]], 1
    )
    grid('deck_rec', 'M_black', [m_ - (0, 0.001, 0), low(m_)], (0, 0, 1), sharp=30)
    grid('deck_rec_f', 'M_carbon', [low(m_), low(fw)], (0, 1, 0), sharp=30)
    grid('deck_rec_w', 'M_black', [low(fw), fw - (0, 0.001, 0)], (0, 0, -1), sharp=30)
    poly('deck_rec_e', 'M_black', [[m_[0] - (0, 0.001, 0), low(m_)[0], low(fw)[0], fw[0]]], nrm=(1, 0, 0))
    hx = A(REC_HEX, float)
    hc = hx.mean(0)
    prism('deck_hex', 'M_carbon', lerp(hc, hx, 1.16) - (0, 0.004, 0), A((0, -0.03, 0)))
    poly('deck_hex_p', 'M_gloss', [lerp(hc, hx, 0.97)], nrm=(0, 1, 0))
    # ---- Taillight face ----
    # One continuous gloss black surface with the light bar set flush into it; below the lamp is a protruding ridge,
    # then the surface continues down to the lower crease
    xs = [0.345, 0.385, 0.44, 0.50, 0.565, 0.627, 0.672, 0.70, 0.73, 0.765, 0.80, 0.835]
    T = _at_x(under_lip, xs)
    B = _at_x(LAMP_LOW, xs)
    F = _at_x(FOLD, xs)
    U = []
    D = []
    for i, x in enumerate(xs):
        u, d = _arms(x)
        ax = u - d
        ax = ax / np.linalg.norm(ax) if np.linalg.norm(ax) > 1e-6 else A((0, 1.0, 0))
        ax = lerp((0, 1, 0), ax, np.clip((x - 0.70) / 0.05, 0, 1))
        g_ = LENS_W / 2 + 0.004
        U.append(u + ax * min(g_, max((T[i, 1] - u[1]) * 0.7, 0.004)) + (0, 0, 0.0045))
        D.append(d - ax * g_ + (0, 0, 0.0045))
    end = A([SL_END, (0.880, 0.852, -1.921), (0.8895, 0.795, -1.972), LAMP_LOW[-1], RS_TOP], float)
    R_ = [np.vstack([r, [e_]]) for r, e_ in zip((T, U, D, B, F), end)]
    # Lens: dark red for 2 cm on each side of the light bar (tail_lens_*, glows red with the taillights), then one
    # smooth black cover farther out; below the lens the face is gloss black, and the outer end is matte black (so it
    # does not reflect the white walls) (photos 53, 48)
    grid('lamp_lens', 'M_black', R_[:4], (0, 0, -1), sharp=70)
    grid('lamp_face', 'M_gloss', [r[:10] for r in R_[3:]], (0, 0, -1), sharp=22)
    grid('lamp_end', 'M_black', [r[9:] for r in R_[3:]], (0, 0, -1), sharp=70)
    for nm, pts in (('bar', [BAR_IN, BAR_Y]), ('up', [BAR_Y, BAR_UP]), ('dn', [BAR_Y, BAR_DN])):
        P = row(pts, 6 if nm == 'bar' else 4)
        n_ = P - _inward(P, 1.0)
        n_[:, 1] = 0
        if nm != 'bar':
            n_[:] = n_.mean(0)
        # Half-round light strips (the material uses the normal: bright middle, dark edges); at the junction all three
        # have rounded ends that sink into one another
        halfround('tail_' + nm, 'M_light_tail', P, n_, BAR_W[nm] / 2 * np.ones(len(P)), off=0.0005)
        L_ = P.copy()
        t_ = (P[-1] - P[0]) / np.linalg.norm(P[-1] - P[0])
        L_[-1] += t_ * (0.012 if nm != 'bar' else 0)
        L_[0] -= t_ * (0.010 if nm == 'bar' else 0)
        # Dark red lens showing on both sides of the light strip
        bar(
            'tail_lens_' + nm,
            'M_reflector',
            L_,
            n_,
            LENS_W / 2 * np.ones(len(P)),
            0.02,
            off=0.0008 - (0 if nm == 'bar' else 0.0004 if nm == 'up' else 0.0002),
        )
    b_ = STRUT_BASE
    box('strut_base', 'M_gloss', b_['c'], b_['size'])
    # ---- Exhaust housing ----
    # A gloss black face shaped like a pair of glasses, with two recessed holes; a small bevel around the outside meets
    # the black face behind it
    cx, cy = HEX_C
    loop = [(x, y) for x, y in HOUS]
    hl = hex_loop(HOUS_HOLE)
    an = sorted({round(float(np.arctan2(y - cy, x - cx)), 5) for x, y in loop + hl})
    ro = A([_ray_poly((cx, cy), a_, loop) for a_ in an])
    ri = A([_ray_poly((cx, cy), a_, hl) for a_ in an])
    n = len(an)
    b3 = lambda q, dz=0, s_=0: [(x + (cx - x) * s_ * (abs(x) > 1e-4), y + (cy - y) * s_, hous_z(y) + dz) for x, y in q]
    rings = [
        b3(ro, 0.040),
        b3(ro, 0.003),
        b3(ro, 0, 0.035),
        b3(lerp(ro, ri, 0.45), 0.004),
        b3(ri, HOUS_DEEP),
        b3(ri, HOUS_DEEP + 0.05),
    ]
    V = [q for r in rings for q in r]
    for nm, ks, mt in (('hous', (0, 1, 2), 'M_gloss'), ('hous_in', (3, 4), 'M_black')):
        F_ = [
            (k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i)
            for k in ks
            for i in range(n)
            if k > 1 or abs(ro[i][0]) > 1e-4 or abs(ro[(i + 1) % n][0]) > 1e-4
        ]
        us = sorted({q for f in F_ for q in f})
        ix = {q: i for i, q in enumerate(us)}
        o = C.mesh(nm, [V[q] for q in us], [tuple(ix[q] for q in f) for f in F_], mt, kit._p(0))
        orient(o, (0, 0, -1))
        C.sharp(o, 24)
        C.mirrored(o, nm + '_R', kit._p(0))
    poly(
        'hous_back',
        'M_black',
        [
            [
                (0, 0.70, EXH_WALL),
                (0.34, 0.70, EXH_WALL),
                (0.34, 0.82, EXH_WALL),
                (0.26, 0.87, EXH_WALL),
                (0.22, 0.895, EXH_WALL),
                (0, 0.895, EXH_WALL),
            ]
        ],
        nrm=(0, 0, -1),
    )
    xt = [0, 0.028, 0.050, 0.082, 0.108, 0.170, 0.236, 0.262, 0.291, 0.336, 0.345]
    top = _at_x(under_lip, xt)
    yc = np.interp(xt, [0, 0.033, 0.096, 0.235, 0.262, 0.336, 0.345], [0.857, 0.857, 0.895, 0.895, 0.880, 0.824, 0.820])
    # From the underside of the trailing edge to the upper edge of the housing
    grid('hous_top', 'M_black', [top, [(x, y, hous_z(y) + 0.006) for x, y in zip(xt, yc)]], (0, 0, -1), sharp=30)
    lo = [(0.336, 0.806), (0.316, 0.781), (0.262, 0.731), (0.244, 0.727)]
    grid(
        'hous_low',
        'M_gloss',
        [
            [(x, y, hous_z(y) + 0.004) for x, y in lo],
            [(0.345, 0.763, -2.260), (0.335, 0.757, -2.261), (0.275, 0.728, -2.262), (0.250, 0.7265, -2.262)],
            [(0.345, 0.721, -2.250), (0.335, 0.7215, -2.251), (0.275, 0.7235, -2.260), (0.250, 0.7255, -2.262)],
        ],
        (0, 0, -1),
        sharp=22,
    )
    poly(
        'hous_low_e',
        'M_gloss',
        [[(0.336, 0.824, -2.256), (0.345, 0.820, -2.247), (0.345, 0.763, -2.260), (0.336, 0.806, -2.255)]],
        nrm=(0, 0, -1),
    )
    # ---- Below the lower crease ----
    # First a face sloping forward, then the black air duct farther in, with the horizontal carbon fiber blade at the
    # bottom
    bl = A(BLADE, float)
    xb = bl[:, 0]
    tp = [1, 1, 1, 1, 1, 1, 1, 1, 1, 0.9, 0.7, 0.3]
    e2 = _inward(bl, BLADE_IN, tp) + (0, 0.004, 0)
    fx = [q[0] for q in FOLD[:-2]] + [0.83]
    fo = _at_x(FOLD[:-1], fx)
    e1 = _at_x(E1, fx)
    deep = e1 + (0, -0.012, 0.055)
    ch = e1 + (0, -0.10, 0.13)
    grid('tail_lower', 'M_gloss', [fo, e1, deep], (0, -0.5, -1), sharp=22)
    grid('tail_chan', 'M_black', [deep, ch], (0, 0, -1), sharp=30)
    # Top surface of the blade, reaching all the way into the air duct
    ci = _at_x(ch, np.clip(e2[:, 0], 0, 0.83))
    ci[:, 1] = np.minimum(ci[:, 1], e2[:, 1] - 0.01)
    grid('blade', 'M_carbon', [ci, e2, bl], (0, 1, -0.2), sharp=30)
    # ---- Carbon fiber face below the blade's rear edge ----
    # The middle stretch is above the license plate, the stretch outboard of the fin holds the red reflector
    fc = _at_x([(x, y, 0) for x, y in FACE_C], xb[:7])
    fc[:, 2] = bl[:7, 2] + (bl[:7, 1] - fc[:, 1]) * FACE_LEAN
    pp = PLATE_PANEL
    zp = lambda x, y: pp['z'] + 0.012 * x - (pp['y1'] - y) * pp['tilt']
    grid('face_c', 'M_carbon', [bl[:7], fc, [(q[0], q[1] + 0.003, zp(q[0], q[1])) for q in fc]], (0, 0, -1), sharp=30)
    fs = _at_x([(x, y, 0) for x, y in FACE_S], xb[6:])
    fs[:, 0] = [q[0] for q in FACE_S]
    fs[:, 2] = bl[6:, 2] + (bl[6:, 1] - fs[:, 1]) * FACE_LEAN
    fs[-1] = CORNER[1]
    grid('face_s', 'M_carbon', [bl[6:], fs], (0, 0, -1), sharp=30)
    # Honeycomb mesh behind the license plate, visible only on either side of the plate
    xs = np.linspace(0, pp['x'], 5)
    ym = pp['ym']
    grid(
        'plate_panel',
        'M_honeycomb',
        [[(x, ym, zp(x, ym)) for x in xs], [(x, pp['y0'], zp(x, pp['y0'])) for x in xs]],
        (0, 0, -1),
    )

    def on_face(x, y, off):  # Point on the face at (x, y), raised outward by off
        q = _at_x(bl, [x])[0]
        return A((x, y, q[2] + (q[1] - y) * FACE_LEAN - off))

    for i_, (x, y, r_) in enumerate(((0.322, 0.570, 0.009), (0.78, 0.515, 0.010))):  # Round parking sensors on the face
        poly(
            f'sensor{i_}',
            'M_black',
            [
                [
                    on_face(x + r_ * np.cos(a_), y + r_ * np.sin(a_), 0.0012)
                    for a_ in np.linspace(0, 2 * np.pi, 12, endpoint=False)
                ]
            ],
            nrm=(0, 0, -1),
        )
    poly(
        'face_slot',
        'M_black',
        [
            [
                on_face(0.190, 0.592, 0.001),
                on_face(0.232, 0.592, 0.001),
                on_face(0.226, 0.584, 0.001),
                on_face(0.196, 0.584, 0.001),
            ]
        ],
        nrm=(0, 0, -1),
    )
    # Small trapezoidal plaque above the blade for the rear lettering (one flat piece, not mirrored)
    tb = TAB
    tab = [
        (-tb['x0'], tb['y0'], tb['z0']),
        (tb['x0'], tb['y0'], tb['z0']),
        (tb['x1'], tb['y1'], tb['z1']),
        (-tb['x1'], tb['y1'], tb['z1']),
    ]
    poly('script_tab', 'M_carbon', [tab], nrm=(0, 0, -1), mirror=False)
    # The back slopes down onto the blade
    bk = [(tb['x0'], tb['y0'], tb['z1'] + 0.045), (-tb['x0'], tb['y0'], tb['z1'] + 0.045)]
    poly(
        'script_tab_s',
        'M_gloss',
        [[tab[1], bk[0], tab[2]], [tab[0], tab[3], bk[1]], [tab[2], bk[0], bk[1], tab[3]]],
        nrm=None,
        mirror=False,
    )
    C.fix_normals(bpy.data.objects['script_tab_s'])
    return bl, fs


def build_diffuser(bl, fs):
    """Diffuser: tunnel roof, fins, red reflector, carbon fiber corner panels, side air ducts"""
    pp = PLATE_PANEL
    zf, yf = TUN_Z, TUN_Y
    xi, xo = FINS[0]['x'], FINS[1]['x'] + 0.012
    # Roof of the center tunnel: from the lower edge of the license plate mesh panel forward and down to the underbody
    xs = np.linspace(0, xi, 4)
    z0 = pp['z'] - (pp['y1'] - pp['y0']) * pp['tilt']
    arc = [
        (pp['y0'], z0 - 0.004),
        (0.386, z0 - 0.010),
        (0.345, -2.275),
        (0.300, -2.215),
        (0.262, -2.130),
        (0.232, -2.030),
        (0.205, -1.920),
        (0.172, -1.780),
        (yf, zf),
    ]
    grid('tun_c', 'M_gloss', [[(x, y, z + 0.012 * x) for x in xs] for y, z in arc], (0, -1, -0.3), sharp=40)
    # Between the two fins: from the lower edge of the carbon fiber face forward and down
    xs = np.linspace(xi, xo, 3)
    w1 = _at_x(fs, xs) + (0, 0.002, 0.004)
    grid('tun_s', 'M_carbon_matte', [w1, w1 + (0, -0.095, 0.10)], (0, -0.4, -1))
    grid(
        'tun_r',
        'M_black',
        [w1 + (0, -0.095, 0.10), [(x, 0.21, -1.80) for x in xs], [(x, yf, zf) for x in xs]],
        (0, -1, -0.3),
    )
    # Outer fin to the corner of the car: a thin gap below the face, then a panel sloping forward
    xs = np.linspace(xo, 0.858, 4)
    w2 = _at_x(fs, xs) + (0, -0.004, 0.004)
    grid(
        'tun_o',
        'M_carbon_matte',
        [w2 + (0, 0.010, 0.012), w2, w2 + (0, -0.080, 0.055), w2 + (0, -0.075, 0.20)],
        (0, -0.3, -1),
        sharp=30,
    )
    for i_, f in enumerate(FINS):
        loop = [(f['x'] - FIN_T / 2 + (0.65 - y) * FIN_LEAN, y, z) for z, y in f['prof']]
        prism(f'fin{i_}', 'M_carbon', loop, A((FIN_T, 0, 0)))
        ctr = [(q[0] + FIN_T / 2, q[1], q[2]) for q in loop[1:5]]
        tube(f'fin_red{i_}', 'M_accent', row(ctr, 10, sharp=True), w=FIN_T + 0.004, h=0.003, nrm=(0, 0, -1), lift=0.001)
    v = VANE
    q = _at_x(bl, np.linspace(v['x0'], v['x1'], 4))
    zz = lambda k, y: q[k, 2] + (q[k, 1] - y) * FACE_LEAN - 0.0025
    grid(
        'vane_red',
        'M_reflector',
        [
            [(q[k, 0], v['y0'], zz(k, v['y0'])) for k in range(4)],
            [(q[k, 0], v['y1'], zz(k, v['y1'])) for k in range(4)],
        ],
        (0, 0, -1),
    )
    # Carbon fiber corner panel; the lower half of the space between it and the outer fin is open (the rear tire is
    # visible from directly behind)
    cr_ = A(CORNER, float)
    se = A(SIDE_EDGE, float)
    poly('end_panel', 'M_carbon_deep', [[cr_[1], *se[::-1], cr_[3], cr_[2]]], nrm=(1, 0, -1))
    tube('end_edge', 'M_carbon', [cr_[0], cr_[1], cr_[2]], w=0.010, h=0.002, nrm=(0.4, 0, -1))
    # Duct opening between the lower edge of the side panel and the horizontal blade: all black inside, with a divider
    # standing at the inner end
    r1 = A(SIDE_LOW, float)
    r2 = r1 - A((0.55, 0, -0.45)) * 0.045 * A([1, 1, 1, 1, 0.9, 0.5, 0.2])[:, None] + (0, 0.006, 0)
    a_ = row(r2[:6], 6, sharp=True)
    b_ = row(se, 6, sharp=True)
    inn = A((-0.075, 0, 0.02))
    grid('side_top', 'M_carbon', [b_, b_ + inn], (0, 1, 0), sharp=30)
    grid('side_slot', 'M_black', [a_, a_ + inn * 0.8 + (0, -0.01, 0), b_ + inn], (1, 0, -1), sharp=60)
    poly(
        'side_post',
        'M_gloss',
        [[(0.838, 0.694, -2.084), (0.888, 0.532, -1.985), (0.868, 0.532, -1.86), (0.815, 0.665, -1.93)]],
        nrm=(1, 0, -0.4),
    )


def build():
    build_diffuser(*build_tail())
    build_cover()
