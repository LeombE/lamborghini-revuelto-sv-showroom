"""Side mirrors and the shield badge on the hood. Called by blender/details.py; to change a shape, edit only this file,
then run blender/details.py to regenerate assets/details.glb.
References: photos 09 (close-up), 25, 41, 46 for the side mirrors; photos 25, 41, 23 for the shield badge.
"""

from mathutils import Vector
import common as C
from geo import *
from project import Stat, draped

EYE = (0.37, 0.94, 0.02)  # Driver's eye position
MIRROR_C = (1.035, 0.870, 0.715)  # Origin of the left side mirror node (near the center of the mirror glass)
# z of the shield badge center (measured: lower tip bdg_b = (0, .4435, 2.5122), upper corner bdg_r = (.0305, .4817,
# 2.4615))
BADGE_Z = 2.484
BADGE_S = (1.173, 1.065)  # Shield badge scale factors (61 mm wide, 63 mm from lower tip to upper corner)

# ---- Side mirror ----
# Corner points of the left one, triangulated from photos 41, 31, 25, 26, 06, 33, 45, 18 (error of a few mm)
# Upper edge of the mirror frame: inner tip → upper inner corner → upper outer corner → outer tip
RIM_T = dict(
    i=(0.9195, 0.8800, 0.7360), t1=(0.9420, 0.9255, 0.7550), t2=(1.0700, 0.9300, 0.7260), o=(1.1370, 0.8890, 0.6980)
)
# Lower edge of the mirror frame: inner tip → lower inner corner → lower outer corner → outer tip
RIM_B = dict(
    i=(0.9200, 0.8750, 0.7360), t1=(0.9760, 0.8330, 0.7180), t2=(1.1060, 0.8340, 0.6960), o=(1.1365, 0.8820, 0.6970)
)
# Outer edge of the red band: inner tip → front tip → front outer corner → outer tip
BAND = dict(
    i=(0.9185, 0.8785, 0.7420),
    h=(0.9370, 0.8690, 0.8420),
    b=(0.9655, 0.8572, 0.9360),
    c=(1.0757, 0.8623, 0.8662),
    d=(1.1200, 0.8755, 0.7950),
    o=(1.1395, 0.8870, 0.7000),
)
# Front edge of the lower housing
PLATE = dict(
    i=(0.9250, 0.8640, 0.7450),
    h=(0.9430, 0.8330, 0.8170),
    b=(0.9620, 0.8080, 0.8800),
    c=(1.0720, 0.8040, 0.8120),
    d=(1.1120, 0.8130, 0.7600),
    o=(1.1340, 0.8700, 0.7000),
)
# Rear edge of the lower housing
HEEL = dict(
    i=(0.9240, 0.8640, 0.7370),
    h=(0.9420, 0.8330, 0.7400),
    b=(0.9660, 0.8110, 0.7400),
    c=(1.0900, 0.8080, 0.7160),
    d=(1.1130, 0.8170, 0.7080),
    o=(1.1340, 0.8700, 0.6980),
)
STATION = (
    ('i', 'i', 0, 'i', 'i', 0),
    ('i', 't1', 0.10, 'i', 'h', 0.20),
    ('i', 't1', 0.50, 'h', 'h', 0),
    ('i', 't1', 0.88, 'h', 'b', 0.80),
    ('i', 't1', 1, 'b', 'b', 0),
    ('t1', 't2', 0.06, 'b', 'c', 0.07),
    ('t1', 't2', 0.30, 'b', 'c', 0.33),
    # Each cross-section: position on the mirror frame, position on the red band
    ('t1', 't2', 0.65, 'b', 'c', 0.67),
    ('t1', 't2', 0.94, 'b', 'c', 0.94),
    ('t1', 't2', 1, 'c', 'c', 0),
    ('t2', 'o', 0.25, 'c', 'd', 0.5),
    ('t2', 'o', 0.50, 'd', 'd', 0),
    ('t2', 'o', 0.80, 'd', 'o', 0.55),
    ('t2', 'o', 0.97, 'd', 'o', 0.94),
    ('o', 'o', 0, 'o', 'o', 0),
)
# How far the upper housing bulges outward
SWELL = (0, 0.002, 0.006, 0.010, 0.012, 0.015, 0.019, 0.019, 0.016, 0.014, 0.010, 0.007, 0.003, 0.001, 0)
# Width of the red band
RED = (0.004, 0.005, 0.006, 0.009, 0.011, 0.012, 0.012, 0.012, 0.012, 0.012, 0.011, 0.010, 0.008, 0.006, 0.004)
# Root of the mirror arm (a triangle sunk slightly into the door, just covering the V-shaped notch): upper front, lower,
# upper rear
ARM_BASE = ((0.858, 0.763, 0.892), (0.892, 0.7035, 0.833), (0.866, 0.756, 0.752))
# Top end of the mirror arm (sunk into the lower housing)
ARM_TIP = ((0.971, 0.830, 0.874), (1.014, 0.810, 0.828), (0.990, 0.830, 0.765))
GLASS_DEPTH = 0.026  # Maximum depth the inner side of the mirror glass may be recessed

# Black V-shaped notch in the paint below the mirror arm (z, y): upper front corner, lower tip, upper rear corner
# (photos 26, 06, 40)
NOTCH = ((0.912, 0.7425), (0.838, 0.7055), (0.748, 0.7600))


def build_mirror(sx, body):
    name = 'mirror_L' if sx > 0 else 'mirror_R'
    b = Builder()
    G = Vector((sx * MIRROR_C[0], MIRROR_C[1], MIRROR_C[2]))
    M = lambda p: Vector((sx * p[0], p[1], p[2]))
    at = lambda T, a, c, t: Vector(T[a]).lerp(Vector(T[c]), t)
    up = Vector((0, 1, 0))
    # Direction the mirror frame faces (vertical plane through the inner and outer tips)
    ri, ro = Vector(RIM_T['i']), Vector(RIM_T['o'])
    n_h = (ro - ri).cross(up).normalized()
    n_h = n_h if n_h.z < 0 else -n_h
    # Mirror normal: reflects the view straight behind the car into the driver's eyes
    to_eye = (Vector((sx * EYE[0], EYE[1], EYE[2])) - Vector(MIRROR_C)).normalized()
    n_g = (to_eye + Vector((0, 0, -1))).normalized()
    along = (ro - ri).normalized()
    wide = (ro - ri).length
    tilt = lambda n: along.dot(n) / n_h.dot(n)
    # The right mirror has to turn farther; turn it less if it would exceed the depth of the housing
    k = min(1, GLASS_DEPTH / max(1e-6, abs(tilt(n_g)) * wide))
    n_g = n_h.lerp(n_g, k).normalized()
    # Depth of the glass behind the frame plane at p: flush with the frame at the outer side, deepest at the inner side
    depth = lambda p: 0.007 + max(0.0, (p - ro).dot(n_g) / n_h.dot(n_g))
    secs = []
    for q, (r0, r1, rt, f0, f1, ft) in enumerate(STATION):
        T, B = at(RIM_T, r0, r1, rt), at(RIM_B, r0, r1, rt)
        R = at(BAND, f0, f1, ft)
        L, H = at(PLATE, f0, f1, ft), at(HEEL, f0, f1, ft)
        w = RED[q]
        # out: horizontal direction in which the red band faces outward
        out = R - (T + B) / 2
        out.y = 0
        out = out.normalized() if out.length > 1e-4 else Vector((-0.3, 0, 0.95))
        lip = min(0.007, (R - T).length * 0.2)
        e0 = R - out * lip + up * w * 0.35  # Where the carbon fiber cover panel meets the red band
        N = (e0 - T).cross(along)
        N = N if N.y > 0 else -N
        N = N.normalized() if N.length > 1e-6 else up
        curve = lambda t: T.lerp(e0, t) + N * SWELL[q] * 4 * t * (1 - t) * (1.15 - 0.3 * t)
        g = min(0.30, 0.009 / max(0.009, (e0 - T).length))
        top = [T, curve(g)] + [curve(g + (1 - g) * t) for t in (0.25, 0.5, 0.75)] + [e0]
        red = [R - out * lip * 0.25 + up * w * 0.22, R - up * w * 0.12, R - out * lip * 0.35 - up * w * 0.72]
        low = [
            R - out * lip * 0.75 - up * w * 0.74,
            (R - up * w).lerp(L, 0.55) + out * 0.004 * min(1, (L - R).length / 0.04),
            L,
            H,
        ]
        rim = T - B
        h = rim.length
        rim = rim.normalized() if h > 1e-6 else up
        e = min(0.008, h * 0.25)
        mid = (T + B) / 2
        r = min(depth(mid) + 0.008, max(0.0, (R - mid).length - 0.012)) if h > 0.02 else 0.0
        well = [B, B + rim * e, B + rim * e - n_h * r, T - rim * e - n_h * r, T - rim * e]
        secs.append([M(p) for p in top + red + low + well])
    # Material of each edge, same order as above
    seg = (
        ['M_gloss']
        + ['M_carbon'] * 4
        + ['M_accent'] * 3
        + ['M_black']
        + ['M_gloss'] * 5
        + ['M_black'] * 3
        + ['M_gloss']
    )
    b.add(*loft(secs, mats=lambda k_, i: seg[i], cap_mats=('M_accent', 'M_accent')))
    # Mirror glass: a hexagon set slightly inside the frame, facing n_g
    ring = [Vector(RIM_T[k_]) for k_ in ('i', 't1', 't2', 'o')] + [Vector(RIM_B[k_]) for k_ in ('t2', 't1')]
    cen = sum(ring, Vector()) / 6
    gl = []
    for p in ring:
        v = p - cen
        v = v * (1 - 0.012 / v.length)
        p = cen + v
        p = p - n_h * ((p - ro).dot(n_h))
        gl.append(p - n_h * depth(p))
    b.add(
        *loft(
            [[M(p) for p in gl], [M(p - n_h * 0.004) for p in gl]], default='M_black', cap_mats=('M_mirror', 'M_black')
        )
    )
    # Mirror arm: stands on the black triangular panel at the door's front corner and reaches up and outward at an angle
    # to carry the lower housing
    # Triangular cross-section: upper front edge, lower edge, upper rear edge
    base = [Vector(p) for p in ARM_BASE]
    tip_ = [Vector(p) for p in ARM_TIP]
    b.add(*loft([[M(p.lerp(q_, t)) for p, q_ in zip(base, tip_)] for t in (0, 0.35, 0.7, 1)], default='M_gloss'))
    # V-shaped notch: a black triangular plate that follows the door surface, raised 2 mm above it
    n = 7
    idx = {}
    V_ = []
    F_ = []
    for i in range(n + 1):
        for j in range(n + 1 - i):
            t = (1 - (i + j) / n, i / n, j / n)
            z, y = (sum(t[k_] * NOTCH[k_][q_] for k_ in range(3)) for q_ in (0, 1))
            r_ = body.ray((sx * 1.4, y, z), (-sx, 0, 0))
            idx[i, j] = len(V_)
            V_.append(Vector((r_[0].x if r_ else sx * 0.915, y, z)))
    for i in range(n):
        for j in range(n - i):
            F_.append((idx[i, j], idx[i + 1, j], idx[i, j + 1]))
            if j < n - i - 1:
                F_.append((idx[i + 1, j], idx[i + 1, j + 1], idx[i, j + 1]))
    rim_ = [idx[i, 0] for i in range(n)] + [idx[n - j, j] for j in range(n)] + [idx[0, n - j] for j in range(n)]
    m = len(V_)
    verts = [p + Vector((sx * 0.0022, 0, 0)) for p in V_] + [p - Vector((sx * 0.004, 0, 0)) for p in V_]
    b.add(
        *outward(
            verts,
            F_
            + [tuple(m + k_ for k_ in reversed(f_)) for f_ in F_]
            + [
                (rim_[(k_ + 1) % len(rim_)], rim_[k_], m + rim_[k_], m + rim_[(k_ + 1) % len(rim_)])
                for k_ in range(len(rim_))
            ],
        ),
        'M_black',
        fixed=True,
    )
    # Small lamp pod at the outer end of the lower housing (turn signal and side-view camera)
    pod = [
        (1.098, 0.8215, 0.776),
        (1.128, 0.8300, 0.742),
        (1.134, 0.8500, 0.716),
        (1.118, 0.8480, 0.712),
        (1.100, 0.8300, 0.712),
    ]
    b.add(
        *loft([[M(p) for p in pod], [M(Vector(p) + Vector((-0.004, -0.012, -0.002))) for p in pod]], default='M_gloss')
    )
    e = C.empty(name, G)
    b.build(name + '_mesh', e, G, angle=30)
    return e


def build_badge(b, body):
    """Shield badge on the hood: its center is at z = BADGE_Z, and it is laid along the hood's surface"""
    nose = None
    for i in range(60):
        z = 2.66 - i * 0.01
        r = body.ray((0, 2.0, z), (0, -1, 0))
        if r and r[0].y > 0.40:
            nose = z
            break
    zc = BADGE_Z
    r = body.ray((0, 2.0, zc), (0, -1, 0))
    yc = r[0].y if r else 0.55
    r2 = body.ray((0, 2.0, zc - 0.03), (0, -1, 0))
    slope = Vector((0, (r2[0].y - yc) if r2 else 0.009, -0.03)).normalized()
    N = Vector((1, 0, 0)).cross(slope)
    N = N if N.y > 0 else -N
    st = Stat('badge')
    pl = draped(body, (0, yc, zc), (1, 0, 0), slope, N, 0.2, st, 0.04)
    # Shield shape, 52 mm wide and 64 mm high
    shield = [
        (x * BADGE_S[0], y * BADGE_S[1])
        for x, y in [
            (-0.026, 0.0265),
            (-0.013, 0.031),
            (0.013, 0.031),
            (0.026, 0.0265),
            (0.0245, -0.004),
            (0.014, -0.022),
            (0, -0.033),
            (-0.014, -0.022),
            (-0.0245, -0.004),
        ]
    ]
    # Black base
    v, f = poly_solid(shield, pl, 0.0024, 0.001, max_edge=0.012)
    b.add(v, f, 'M_gloss', fixed=True)
    # Gold outer frame: 4.7 mm wide, 1.2 mm higher than the black base
    v, f = stroke_solid(
        [(x * 0.915, y * 0.915 - 0.0002) for x, y in shield + shield[:1]], 0.0047, pl, 0.0036, 0, maxseg=0.012
    )
    b.add(v, f, 'M_badge', fixed=True)
    # Simplified outline of a charging bull in side view (in mm): rump - back - shoulder hump - lowered head
    bull = [
        [(-15, -1), (-14, 5), (-10, 8), (-3, 7), (3, 11), (8, 9.5), (12, 5), (14, -1), (11.5, -3.5), (9, 0)],
        # Horn; raised tail
        [(12, 5), (16.5, 8), (16, 3)],
        [(-14, 5), (-17, 9), (-16, 12.5)],
        # Belly line; two front legs
        [(9, 0), (5.5, -4.5), (-4, -3.5), (-9, -6)],
        [(5.5, -4.5), (8, -9), (6, -13)],
        [(3, -4.2), (3.5, -9), (1, -12)],
        [(-9, -6), (-8, -10), (-11, -14)],
        [(-15, -1), (-12, -6), (-14, -11)],
    ]  # Two hind legs
    for st_ in bull:
        v, f = stroke_solid(
            [((x * 0.00105 + 0.0003) * BADGE_S[0], (y * 0.00105 + 0.002) * BADGE_S[1]) for x, y in st_],
            0.0016,
            pl,
            0.0034,
            0,
            maxseg=0.012,
        )
        b.add(v, f, 'M_badge', fixed=True)
    print(st, f' (hood edge z = {nose})')
