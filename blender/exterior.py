"""Lamborghini Revuelto SV exterior → assets/exterior.glb
Run: python blender/exterior.py     (one command regenerates it)
Method: half-car control mesh + creases + subdivision surface, split into body panels, then mirrored. All feature lines
and parameters are in blender/exterior_body/lines.py.
"""

import bpy, sys, os, numpy as np
from mathutils import Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE] + [os.path.join(HERE, d) for d in ('exterior_body', 'exterior_front', 'exterior_rear')]
# front = front end, rear = rear end and engine cover; both register their panels in lines.PANELS
import common as C, sub, lines, kit, front, rear

C.reset()
# A point on the door hinge axis (same as door.pivot in js/config.js; fitted from photos 14, 23, 49)
HINGE = (0.9163, 0.6845, 1.0396)
body = C.empty('body')
door_L = C.empty('door_L', HINGE)
door_R = C.empty('door_R', (-HINGE[0], HINGE[1], HINGE[2]))
kit.setup(body)
from kit import *


def shift(o, h):
    """Move mesh vertices from body coordinates to local coordinates with the hinge at the origin"""
    o.data.transform(__import__('mathutils').Matrix.Translation(-C.B(h)))
    return o


for name, p in lines.panels().items():
    o = sub.part(
        'p_' + name + '_L',
        p['mat'],
        p['patches'],
        sym=p.get('sym', False),
        level=p.get('level', 2),
        gap=p.get('gap', 0.00175),
        depth=p.get('depth', 0.010),
        flip=p.get('flip', False),
    )
    if p.get('group') == 'door':
        shift(o, HINGE)
        o.parent = door_L
        r = C.mirrored(o, 'p_' + name + '_R', door_R)
    else:
        o.parent = body
        if not p.get('sym'):
            C.mirrored(o, 'p_' + name + '_R', body)

P = lines.panels()
DOUBLE = (
    ['intake_wall', 'intake_back', 'intake_vane', 'liner_', 'floor', 'jamb', 'door_band', 'door_edge', 'sill']
    + rear.DOUBLE_PARTS
    + ['p_' + k for k in L.DOUBLE]
)
for nm in L.BACKED:
    o = bpy.data.objects['p_' + nm + '_L']
    b = backing(o, 'bk_' + nm + '_L', o.parent)
    # The strip above the side skirt red line is so narrow that the backing would poke out through the paint: pull it in
    # by 1.4 cm here
    if nm == 'rear_fender':
        _rl = [L.PT('red_r')] + L.PC('red_sill')[:4] + [L.PT('dr_rb')]
        for v in b.data.vertices:
            w = C.T(tuple(v.co))
            if -1.02 < w[2] < -0.16 and w[1] < L.at_z(_rl, w[2])[1] + 0.035:
                v.co = Vector(C.B((w[0] - 0.014, w[1] - 0.010, w[2])))
    if not P[nm].get('sym'):
        C.mirrored(b, 'bk_' + nm + '_R', o.parent)

# ---------------- Red accent lines ----------------
S_, sp, row = L.S, L.sp, L.row
tube('red_hood', 'M_accent', row(L.RED_HOOD, 24), nrm=(0.3, 1, 0.3))
rail = np.vstack([A(L.APIL), A(L.ROOF_RAIL), [L.ROOF_CORNER], row(S_(*L.CREST), 14)[1:], [L.CR_END]])
# Resampled along a smooth spline, not a chain of straight segments
tube(
    'red_rail',
    'M_accent',
    row([L.A_BASE] + [tuple(q) for q in rail if np.linalg.norm(q - A(L.A_BASE)) > 0.01], 90),
    w=0.006,
    nrm=(0.5, 1, 0),
)

front.build()
rear.build()

# ---------------- Side intake: black inner cavity ----------------
INTAKE_DIR = (-0.11, 0.0, -0.30)  # Inward direction and depth of the intake duct
loop = [
    A(q)
    for q in [L.IN_T, L.PT('in_door_02')]
    + L.SHELF_E
    + [(0.964, 0.338, -0.574), (0.984, 0.380, -0.580), L.IN_BL, L.PT('in_front_03'), L.IN_U]
]
loop[1] = loop[1] - (0.006, 0, 0)
# Behind the lower edge of the opening the duct drops 9 cm, so its floor cannot be seen from outside
din = A(INTAKE_DIR)
inner = [q + din - (0, 0.09 * (2 < i < 12), 0) for i, q in enumerate(loop)]
n6 = len(loop)
poly(
    'intake_wall',
    'M_black',
    [[loop[i], loop[(i + 1) % n6], inner[(i + 1) % n6], inner[i]] for i in range(n6)],
    nrm=None,
)
poly('intake_back', 'M_mesh', [inner], nrm=(1, 0, 0.5))
# Black vertical vane at the front edge of the intake: the part below the sharp corner on the door's rear edge (the
# upper half is the door's own black piece, see pocket below)
vn = [A(L.SEAM_B) + (-0.012, 0, -0.02), A(L.SHELF_E[2]) + (-0.010, 0, -0.012)]
vd = [A(d) for d in ((-0.055, 0, -0.055), (-0.02, 0, -0.03))]
poly('intake_vane', 'M_gloss', [[vn[0], vn[1], vn[1] + vd[1], vn[0] + vd[0]]], nrm=(1, 0, -1))

_up = [A(L.IN_U), A(L.PT('in_up_05')), A(L.PT('in_up_03')), A(L.PT('in_up_02')), A(L.PT('in_up_01')), A(L.SAIL_B)]
_sl = [A(q) for q in row(list(map(tuple, L.BAND_LO)), 6)]
_d = A((-0.05, -0.03, 0))
# Slot floor (5 cm deeper than both sides)
_fl = [[_sl[i] + _d, _up[i] + _d, _up[i + 1] + _d, _sl[i + 1] + _d] for i in range(5)]
_wa = (
    [[_sl[i], _sl[i + 1], _sl[i + 1] + _d, _sl[i] + _d] for i in range(5)]
    + [[_up[i], _up[i + 1], _up[i + 1] + _d, _up[i] + _d] for i in range(5)]
    + [[_sl[k], _up[k], _up[k] + _d, _sl[k] + _d] for k in (0, 5)]
)
# Black slot between the sloped ledge and the fender's upper edge (leads to the intake; its rear end tucks under the
# sail panel's front edge)
poly('sail_slot', 'M_black', _fl + _wa, nrm=None)
DOUBLE.append('sail_slot')
# Black air duct under the sail panel's front edge (photos 28, 25): it runs from the rear edge of the sloped ledge to
# underneath the sail panel; its floor is gloss black and catches a little light
_o = [A(q) - (0.004, 0.003, 0) for q in (L.SAIL_T, L.BAND_B, L.BAND_C, L.SAIL_B)]
_i = [
    q + A(d)
    for q, d in zip(
        _o, ((-0.030, -0.050, -0.160), (-0.010, -0.030, -0.170), (-0.010, -0.040, -0.170), (-0.035, -0.045, -0.160))
    )
]
poly('duct_floor', 'M_gloss', [[_o[1], _o[2], _i[2], _i[1]]], nrm=(0.5, 1, 0))
poly(
    'duct_wall',
    'M_black',
    [[_o[0], _o[1], _i[1], _i[0]], [_o[2], _o[3], _i[3], _i[2]], [_o[3], _o[0], _i[0], _i[3]], _i],
    nrm=None,
)
DOUBLE += ['duct_wall', 'duct_floor']

# Thin panel gap on the rear fender (measured seam_q): runs from the sail panel's lower front corner diagonally back and
# down to the wheel arch, 3 mm wide and dark
tube('seam_q', 'M_black', [L.PT('q_j')] + L.PC('seam_q'), w=0.003, h=0.0015, nrm=(1, 0.3, 0))


# Fuel filler door (left side only): a thin gap around it and two raised ribs, on the sloped ledge below the window
# (photo 28 projected onto the surface)
def on_fender(pts):
    return [C.T(tuple(v)) for v in snap_raw('p_rear_fender_L', pts)]


FLAP = [
    (0.7857, 0.8990, -0.4205),
    (0.7713, 0.9180, -0.4827),
    (0.7608, 0.9368, -0.5454),
    (0.7634, 0.9385, -0.5575),
    (0.7712, 0.9347, -0.5640),
    (0.7948, 0.9226, -0.5861),
    (0.8157, 0.9105, -0.6057),
    (0.8267, 0.9020, -0.6099),
    (0.8427, 0.8877, -0.6091),
    (0.8575, 0.8743, -0.6076),
    (0.8620, 0.8675, -0.5967),
    (0.8660, 0.8497, -0.5372),
    (0.8707, 0.8321, -0.4780),
    (0.8699, 0.8301, -0.4651),
    (0.8623, 0.8355, -0.4538),
    (0.8476, 0.8457, -0.4308),
    (0.8328, 0.8569, -0.4140),
    (0.8141, 0.8730, -0.4080),
    (0.7967, 0.8885, -0.4106),
]


def snap_raw(obj, pts):
    o = bpy.data.objects[obj]
    return [o.closest_point_on_mesh(Vector(C.B(tuple(p))))[1] for p in pts]


# Horizontal panel gap on the rear fender (measured seam_tail): upper outer corner of the taillight → kink above the
# wheel arch → wheel arch edge
tube(
    'seam_tail',
    'M_black',
    on_fender(
        row([(0.8766, 0.8548, -1.9022), (0.9062, 0.838, -1.748), (0.962, 0.822, -1.642), (1.004, 0.798, -1.547)], 22)[
            1:
        ]
        + [(1.0055, 0.7655, -1.5010)]
    ),
    w=0.003,
    h=0.0015,
    nrm=(1, 0.3, 0),
)
tube('fuel_flap', 'M_black', on_fender(FLAP + FLAP[:1]), w=0.0028, h=0.0010, nrm=(0.8, 0.6, 0), mirror=False)
for _k, _r in enumerate(
    (
        [(0.8232, 0.8740, -0.4595), (0.8164, 0.8866, -0.4998), (0.8096, 0.8992, -0.5393), (0.8055, 0.9036, -0.5456)],
        [(0.8264, 0.8744, -0.4781), (0.8217, 0.8839, -0.5104), (0.8188, 0.8921, -0.5413)],
    )
):
    tube(f'fuel_rib{_k}', 'M_paint', on_fender(row(_r, 8)), w=0.009, h=0.0022, nrm=(0.8, 0.6, 0), mirror=False)


# Vertical fender gap: the black gap between the outer fender and the silver triangle that lies between the red line and
# the headlight. It runs from the hood's rear outer corner (measured hs_e, hs_c) down to the headlight's upper outer
# corner; the points are snapped to the fender surface
def snap(obj, pts):
    o = bpy.data.objects[obj]
    return [C.T(tuple(o.closest_point_on_mesh(Vector(C.B(tuple(p))))[1])) for p in pts]


_hc = A(L.PT('hs_c'))
_pt = A(L.P_TIP)
tube(
    'seam_fender',
    'M_black',
    snap('p_front_fender_L', [A(L.PT('hs_e'))] + [_hc + (_pt - _hc) * k for k in np.linspace(0, 1, 7)]),
    w=0.004,
    h=0.0015,
    nrm=(0.5, 1, 0),
)

# Panel gap from the headlight's rear tip back to the wheel arch (the two panels are already welded, so this only draws
# an even 3.5 mm gap)
tube(
    'seam_cheek',
    'M_black',
    snap('p_front_fender_L', [A(L.ARCH_J) + (A(L.P_TIP) - A(L.ARCH_J)) * k for k in np.linspace(0.3, 1, 6)]),
    w=0.0035,
    h=0.0015,
    nrm=(1, 0.6, 0),
)


# ---------------- Side marker ----------------
# A lens reaching about 18 cm forward from the wheel arch edge, following the fender surface (photos 01, 06, 21, 33)
def on_skin(name, mat, top, bot, n=10, m=4, lift=0.0015, skin='p_front_fender_L'):
    """Span a mesh between the top and bottom polylines, snap every point to the body surface, then raise it along the
    normal by lift
    """
    sk = bpy.data.objects[skin]
    t, b = row(top, n), row(bot, n)
    V = []
    for i in range(n):
        for j in range(m):
            q = t[i] + (b[i] - t[i]) * j / (m - 1)
            _, loc, nr, _ = sk.closest_point_on_mesh(Vector(C.B(tuple(q))))
            nr = nr if nr.x > 0 else -nr
            V.append(tuple(A(C.T(tuple(loc + nr * lift)))))
    F = [(i * m + j, i * m + j + 1, (i + 1) * m + j + 1, (i + 1) * m + j) for i in range(n - 1) for j in range(m - 1)]
    a_, b_, c_ = (A(V[k]) for k in F[0][:3])
    F = F if np.cross(b_ - a_, c_ - a_)[0] > 0 else [f[::-1] for f in F]
    o = C.mesh(name, V, F, mat, body)
    C.sharp(o, 40)
    C.mirrored(o, name + '_R', body)
    return o


mf, mt, mb = (A(q) for q in front.PV['mk'])
_mr = A((0.990, mt[1] + 0.010, 1.7475))
_md = A((0, -0.041, 0))
_mt = [_mr, mt, mf]
_mb = [_mr + _md, mb, mf + (0, -0.003, 0)]
on_skin('marker_L', 'M_gloss', _mt, _mb)


def _band(k0, k1, a0, a1):
    t, b = row(_mt[:2], 51), row(_mb[:2], 51)
    r = slice(int(round(k0 * 50)), int(round(k1 * 50)) + 1)
    return list((t + (b - t) * a0)[r]), list((t + (b - t) * a1)[r])


on_skin(
    'marker_lens_L', 'M_metal', *_band(0.06, 0.78, 0.30, 0.72), n=8, m=3, lift=0.0026
)  # Reflector strip inside the lens
# Two thin bright edges, top and bottom
for k_, (u_, w_) in enumerate(((0.06, 0.10), (0.90, 0.94))):
    on_skin(f'marker_edge{k_}_L', 'M_chrome', *_band(0.02, 0.98, u_, w_), n=10, m=2, lift=0.0024)

# ---------------- Upswept black flick at the rear of the side skirt ----------------
# An SV feature, with a long, narrow framed slot in it
_rl = [L.PT('dr_rb')] + L.PC('red_sill')[::-1][5:] + [L.PT('red_r')]
_f = lambda z, dy: L.at_z(_rl, z) + (0.012, dy, 0)
# The top edge follows the side skirt red line (measured red_sill), 3–6 cm below it
FL = [
    A(q) for q in ((1.004, 0.175, -0.45), (1.018, 0.185, -0.98), _f(-0.965, -0.03), _f(-0.72, -0.035), _f(-0.50, -0.06))
]
poly('skirt_flick', 'M_carbon', [FL], nrm=(1, 0, 0))
DOUBLE.append('skirt_flick')
sl0 = A((1.016, 0.222, -0.70))
sl1 = A((1.022, 0.243, -0.93))
hh = A((0, 0.014, 0))
ox = A((0.003, 0, 0))
poly('flick_slot', 'M_black', [[sl0 - hh + ox, sl1 - hh + ox, sl1 + hh + ox, sl0 + hh + ox]], nrm=(1, 0, 0))
tube(
    'flick_frame',
    'M_gloss',
    [sl0 - hh + ox, sl1 - hh + ox, sl1 + hh + ox, sl0 + hh + ox, sl0 - hh + ox],
    w=0.005,
    h=0.003,
    nrm=(1, 0, 0),
)


# ---------------- Wheel arch liners, underbody ----------------
def liner(name, c, r, x0, x1, a0, a1):
    cy, cz = c
    ang = np.radians(np.linspace(a0, a1, 25))
    V = []
    F = []
    for a in ang:
        V += [(x0, cy + r * np.sin(a), cz + r * np.cos(a)), (x1, cy + r * np.sin(a), cz + r * np.cos(a))]
    F = [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(24)]
    n = len(V)
    V.append((x1, cy, cz))
    F += [(2 * i + 1, n, 2 * i + 3) for i in range(24)]
    o = C.mesh(name, V, F, 'M_black', body)
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.normal_update()
    cb = Vector(C.B((x0, cy, cz)))
    for f in bm.faces:
        if f.normal.dot(cb - f.calc_center_median()) < 0:
            f.normal_flip()
    bm.to_mesh(o.data)
    bm.free()
    C.sharp(o, 40)
    C.mirrored(o, name + '_R', body)


liner('liner_F', (0.347, 1.3895), 0.378, 0.976, 0.58, -38, 205)
liner('liner_R', (0.370, -1.3895), 0.410, 0.992, 0.52, -22, 163)
# Closing panels behind the front wheel: rear edge of the liner → front end of the side skirt → floor panel, so the
# cabin carpet cannot be seen from outside. The side panel must stay outside the footwell wall (x≈.66) and not reach
# into the cabin
# Shortened at both ends, so no black panel is seen hanging down from a low viewpoint at the rear
poly(
    'wheel_seal',
    'M_black',
    [
        [(0.58, 0.12, 1.03), (0.955, 0.12, 1.03), (0.955, 0.52, 1.03), (0.58, 0.52, 1.03)],
        [(0.58, 0.12, 1.03), (0.955, 0.12, 1.03), (0.955, 0.12, 0.66), (0.58, 0.12, 0.66)],
        [(0.70, 0.12, 0.66), (0.70, 0.52, 0.66), (0.70, 0.52, 1.03), (0.70, 0.12, 1.03)],
    ],
    nrm=None,
)
DOUBLE.append('wheel_seal')
poly(
    'floor',
    'M_black',
    [
        [(-0.95, 0.122, -0.97), (0.95, 0.122, -0.97), (0.95, 0.122, 0.98), (-0.95, 0.122, 0.98)],
        [(-0.56, 0.124, 0.98), (0.56, 0.124, 0.98), (0.5, 0.124, 2.28), (-0.5, 0.124, 2.28)],
        [(-0.5, 0.124, -1.62), (0.5, 0.124, -1.62), (0.5, 0.124, -0.97), (-0.5, 0.124, -0.97)],
    ],
    nrm=(0, -1, 0),
    mirror=False,
)

# ---------------- Three small raised ribs on the cover panel behind the hood ----------------
# Photos 23, 31, 34, 41: x = 0 and ±.31, from the seam 4.5 cm back, rising toward the rear
for k, (x, y0, z0, y1, z1) in enumerate(
    ((0, 0.7755, 1.742, 0.7870, 1.697), (0.311, 0.7825, 1.722, 0.7935, 1.678), (-0.311, 0.7825, 1.722, 0.7935, 1.678))
):
    prism(
        f'cowl_rib{k}',
        'M_gloss',
        [
            (x - 0.0025, y0 - 0.004, z0),
            (x - 0.0025, y0 + 0.0025, z0 - 0.004),
            (x - 0.0025, y1 + 0.0105, z1 + 0.010),
            (x - 0.0025, y1 + 0.0085, z1),
            (x - 0.0025, y1 - 0.004, z1),
        ],
        A((0.005, 0, 0)),
        mirror=False,
    )
# ---------------- Wipers ----------------
for k, (x0, x1) in enumerate(((0.05, 0.60), (-0.55, 0.0))):
    tube(
        f'wiper{k}',
        'M_black',
        [(x0, 0.812, 1.635 - abs(x0) ** 2 * 0.45), (x1, 0.815, 1.635 - abs(x1) ** 2 * 0.45)],
        w=0.022,
        h=0.012,
        nrm=(0, 1, 0.3),
        mirror=False,
    )


# ---------------- Door: inner panel, flange, seal, latch; body: door opening, sill ----------------
# x of the door's black inner panel (varies with height; about 1 cm outside the doorcard in cabin.glb, door 6–12 cm
# thick)
DOOR_IN_Y = [0.20, 0.50, 0.65, 0.76, 0.90]
DOOR_IN_X = [0.880, 0.872, 0.845, 0.826, 0.814]
JAMB_IN = 0.765  # Inner x limit of the door opening frame (outside the cabin space)
# Door skin outline (rear edge → beltline → front edge → lower edge)
DG = A(L.door()['patches'][0]['G'])
loop = np.vstack([DG[:, 0], DG[-1, 1:], DG[-2::-1, -1], DG[0, -2:0:-1]])
cen = loop.mean(0)
n_ = len(loop)
H = A(HINGE)


def to_door(o, par):
    o.data.transform(Matrix.Translation(-C.B(HINGE)))
    o.parent = par
    return o


def ring(name, mat, a, b, parent, face_to=None, away=None, skip=()):
    """Ring of quads between two loops of points; face_to/away: turn the faces toward/away from a given point"""
    n = len(a)
    o = C.mesh(
        name,
        [tuple(p) for p in a] + [tuple(p) for p in b],
        [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n) if i not in skip],
        mat,
        parent,
    )
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.normal_update()
    cb = Vector(C.B(face_to if face_to is not None else away))
    sg = 1 if face_to is not None else -1
    for f in bm.faces:
        if sg * f.normal.dot(cb - f.calc_center_median()) < 0:
            f.normal_flip()
    bm.to_mesh(o.data)
    bm.free()
    C.sharp(o, 40)
    return o


# The skin has its own 1 cm painted flange (made by sub.part); the black lining starts 3 cm behind it, far enough from
# the skin not to show where the door tucks in
e1 = loop - (0.030, 0, 0)
e1[:, 1:] = cen[1:] + (e1[:, 1:] - cen[1:]) * 0.975
# Outline of the black inner panel
inn = loop.copy()
inn[:, 1:] = cen[1:] + (inn[:, 1:] - cen[1:]) * 0.95
inn[:, 0] = np.minimum(np.interp(inn[:, 1], DOOR_IN_Y, DOOR_IN_X), loop[:, 0] - 0.045)
cin = cen.copy()
cin[0] = 0.90


def strip(name, mat, a, b, ks, away):
    """Quads between two loops of points, only for segments ks, facing outward"""
    o = poly(name, mat, [[a[i], a[(i + 1) % len(a)], b[(i + 1) % len(a)], b[i]] for i in ks], parent=None, mirror=False)
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.normal_update()
    cb = Vector(C.B(away))
    for f in bm.faces:
        if f.normal.dot(cb - f.calc_center_median()) > 0:
            f.normal_flip()
    bm.to_mesh(o.data)
    bm.free()
    return o


# Faces across the door's thickness: painted bodywork at the rear edge (photo 49), black trim elsewhere
for nm, mat, ks in (('door_edge', 'M_paint', range(7)), ('door_band', 'M_black', range(7, n_))):
    o = strip(nm + '_L', mat, e1, inn, ks, cin)
    to_door(o, door_L)
    C.mirrored(o, nm + '_R', door_R)
o = poly('door_inner_L', 'M_black', [inn], nrm=(-1, 0, 0), parent=None, mirror=False)
to_door(o, door_L)
C.mirrored(o, 'door_inner_R', door_R)
sl = e1 * 0.5 + inn * 0.5
o = tube(
    'door_seal_L',
    'M_black',
    np.vstack([sl, sl[:1]]),
    w=0.016,
    h=0.010,
    nrm=A([(q - cen) * (0, 1, 1) for q in np.vstack([sl, sl[:1]])]),
    parent=None,
    mirror=False,
)
to_door(o, door_L)
C.mirrored(o, 'door_seal_R', door_R)
# Door latch: a piece of metal in the middle of the rear edge
lk = (DG[3, 0] + DG[4, 0]) / 2
lk = lk - (0.075, 0, -0.012)
o = box('door_latch_L', 'M_chrome', lk, (0.035, 0.055, 0.012), parent=None, mirror=False)
to_door(o, door_L)
C.mirrored(o, 'door_latch_R', door_R)


# Tip at the door's upper rear corner: its back side (a paint-colored inner panel in photo 49) and the black piece at
# the rear end (moves with the door; photos 14, 23, 28, 49)
def on_door_part(name, mat, faces, nrm=None):
    o = poly(name + '_L', mat, faces, nrm=nrm, parent=None, mirror=False)
    to_door(o, door_L)
    C.mirrored(o, name + '_R', door_R)
    return o


_in = A((-0.022, -0.014, 0))
_tp = [A(q) for q in (L.IN_T, DG[6, 0], L.D1, L.SD0, L.SD2, L.SD4)]
_tb = [q + _in for q in _tp]
on_door_part('tip_inner', 'M_paint', [_tb], nrm=(-1, -0.6, 0))
on_door_part(
    'tip_edge',
    'M_black',
    [
        [_tp[k] - (0.006, 0.003, 0), _tp[(k + 1) % 6] - (0.006, 0.003, 0), _tb[(k + 1) % 6], _tb[k]]
        for k in (2, 3, 4, 5)
    ],
)
pk = [A(q) for q in L.POCKET]
pk = [pk[0] + (-0.006, -0.006, -0.004), pk[1] + (-0.006, -0.006, 0.002), pk[2], pk[3], pk[4] + (-0.008, 0.004, -0.004)]
# The long, narrow triangular carbon fiber bevel along the top
on_door_part('pocket_bevel', 'M_carbon', [[pk[0], pk[1], pk[2]]], nrm=(1, 0.4, 0))
# Below the bevel, a flat black floor slopes inward: 4–5 cm deep at the top and front, meeting the outer edge at the
# lower rear
_po = [pk[0], pk[2], pk[3], pk[4]]
_pi = [pk[0] + (-0.042, -0.016, -0.030), pk[2] + (-0.050, -0.012, 0.004)]
on_door_part(
    'pocket_wall',
    'M_black',
    [[_po[0], _po[1], _pi[1], _pi[0]], [_po[1], _po[2], _pi[1]], [_po[3], _po[0], _pi[0]], [pk[1], pk[2], pk[3]]],
)
on_door_part('pocket_floor', 'M_gloss', [[_pi[0], _pi[1], _po[2], _po[3]]], nrm=(1, 0, -0.2))
DOUBLE += ['tip_edge', 'pocket_bevel', 'pocket_wall', 'pocket_floor']
# Black bodywork exposed below the tip once the door is raised: it sits 4 cm inside the door's upper rear corner
_tk = [q + A((-0.040, -0.026, 0)) for q in _tp]
poly(
    'tip_back',
    'M_rubber',
    [_tk]
    + [
        [
            _tp[k] - (0.010, 0.006, 0) + A((0, 0, -0.004)),
            _tp[k + 1] - (0.010, 0.006, 0) + A((0, 0, -0.004)),
            _tk[k + 1],
            _tk[k],
        ]
        for k in (3, 4)
    ],
    nrm=None,
)
DOUBLE.append('tip_back')
# Door opening: on the real car everything from the sill to the roof is open once the door is up, so the top of the
# frame does not follow the beltline. It runs upper corner of the rear edge → lower edge of the interior trim strip (the
# black frame seen through the glass) → A-pillar → back to the front end of the beltline
ap = np.vstack([DG[:, 0], A(L.LW[::-1]), DG[-1:, -1], DG[-2::-1, -1], DG[0, -2:0:-1]])
m_ = len(ap)
ac = ap.mean(0)
j0 = ap - (0.032, 0, 0)
j0[:, 1:] = ac[1:] + (j0[:, 1:] - ac[1:]) * 1.0
j1 = j0.copy()
low = j0[:, 0] > 0.83
j1[:, 0] = np.where(low, np.maximum(j0[:, 0] - 0.15, JAMB_IN), j0[:, 0] - 0.045)
j1[:, 1:] = ac[1:] + (j1[:, 1:] - ac[1:]) * np.where(low, 0.955, 0.975)[:, None]
# Bottom of the door opening (lower front to lower rear corner): the seal follows the sill's inner edge and does not
# cover the sill plate
BOT = list(range(len(DG) + len(L.LW) + 1 + len(DG) - 2, m_))
j1[BOT + [0]] = [(0.770, 0.343, float(np.clip(z, -0.255, 0.69))) for z in j1[BOT + [0], 2]]
o = ring('jamb', 'M_black', j0, j1, body, face_to=ac - (0.08, 0, 0), skip=BOT)
C.mirrored(o, 'jamb_R', body)
tube('jamb_seal', 'M_black', np.vstack([j1, j1[:1]]), w=0.016, h=0.010, nrm=(1, 0, 0))
# Sill (visible only with the door open; photos 07, 10, 14). From outside in: black satin edge on top of the side skirt
# → narrow groove → carbon fiber strip (folded once along its lower edge; the illuminated lettering is in cabin.glb) →
# thin gap → smooth black trim panel → edge of the cabin carpet
# Per edge: material of the face on its inner side, x, height above the sill's outer edge, z of the rear end; all front
# ends are at .70
SILL = [
    ('M_black', 0.9850, 0.0000, -0.150),
    ('M_rubber', 0.9600, 0.0010, -0.188),
    ('M_carbon_deep', 0.9520, -0.0135, -0.192),
    ('M_carbon_deep', 0.9397, 0.0045, -0.196),
    ('M_rubber', 0.8810, 0.0422, -0.222),
    ('M_black', 0.8785, 0.0465, -0.223),
    ('M_black', 0.7750, 0.1130, -0.258),
    (None, 0.7350, 0.1150, -0.258),
]
_sr = [
    [A((x if k else L.red_low(z)[0] - 0.006, L.SILL_Y(z) + dy, z)) for z in np.linspace(z0, 0.70, 10)]
    for k, (_, x, dy, z0) in enumerate(SILL)
]
for _k in range(len(SILL) - 1):
    poly(
        f'sill{_k}',
        SILL[_k][0],
        [[_sr[_k][i], _sr[_k][i + 1], _sr[_k + 1][i + 1], _sr[_k + 1][i]] for i in range(9)],
        nrm=(0.3, 1, 0),
    )
# Black baffle behind the door's rear edge: with the door closed, no light leaks between the door edge and the duct when
# looking into the intake
_re = [DG[k, 0] for k in (0, 1, 2, 3, 4, 5)]
poly(
    'intake_jamb',
    'M_black',
    [
        [
            _re[i] + (-0.012, 0, 0.03),
            _re[i + 1] + (-0.012, 0, 0.03),
            _re[i + 1] + (-0.075, 0, -0.10),
            _re[i] + (-0.075, 0, -0.10),
        ]
        for i in range(5)
    ],
    nrm=(1, 0, -1),
)
DOUBLE.append('intake_jamb')
# The side skirt red line is split in two: the stretch under the door moves with the door, the stretch from the door's
# rear edge to the rear wheel arch stays on the body
rs = row(S_(*L.SK_TOP), 30) + [0.001, -0.004, 0]
zc = DG[0, 0][2]
kd = [i for i in range(len(rs)) if rs[i][2] >= zc]
kb = [i for i in range(len(rs)) if rs[i][2] <= zc]
cut = DG[0, 0] + (0.001, -0.004, 0)
o = tube('red_skirt_door_L', 'M_accent', np.vstack([rs[kd], [cut]]), nrm=(1, 0, 0), parent=None, mirror=False)
to_door(o, door_L)
C.mirrored(o, 'red_skirt_door_R', door_R)
tube('red_skirt', 'M_accent', np.vstack([[cut], rs[kb]]), nrm=(1, 0, 0))
# Black structure exposed on the body once the vane has lifted away (behind the wheel arch liner)
# One solid black panel, same shape as the vane, 4 cm farther in
VB = [A(q) - (0.040, 0, 0) for q in L.VANE_R + L.VANE_F[::-1]]
poly('vane_back', 'M_black', [VB], nrm=(1, 0, 0))
DOUBLE.append('vane_back')
# Edge wall behind the vane (the 2–5 cm step between the vane and the door), with two thin slots at the bottom
sk_ = bpy.data.objects['p_door_L']
fr = row(L.VANE_R[:-2], 24)
_s = A([(0.95, y, z) for y, z in L.VANE_S])
_s = np.vstack([[0.965, 0.566, 1.058], _s])
fr = np.vstack([A(L.VANE_F[0]), fr])
sr_ = np.vstack([_s[0], row(_s[1:], 24)])


def on_door(p):
    _, loc, nr, _ = sk_.closest_point_on_mesh(Vector(C.B(tuple(A(p) - H))))
    return A(C.T(tuple(loc))) + H - A(C.T(tuple(nr))) * np.sign(C.T(tuple(nr))[0]) * 0.004


sr_ = A([on_door(p) for p in sr_])
fr = fr - (0.004, 0, 0)
o = poly(
    'vane_edge_L',
    'M_black',
    [[fr[i], fr[i + 1], sr_[i + 1], sr_[i]] for i in range(len(fr) - 1)],
    parent=None,
    mirror=False,
)
DOUBLE.append('vane_edge')
to_door(o, door_L)
C.mirrored(o, 'vane_edge_R', door_R)
for k_, (y_, z_) in enumerate(((0.2225, 0.765), (0.1985, 0.795))):
    sh_ = [(y_, z_), (y_ + 0.005, z_ + 0.035), (y_ + 0.0065, 1.014), (y_ - 0.006, 1.014), (y_ - 0.004, z_ + 0.035)]
    o = poly(
        f'vane_slot{k_}_L',
        'M_black',
        [[(L.vane_x(y, z) + 0.0012, y, z) for y, z in sh_]],
        nrm=(1, 0, 0),
        parent=None,
        mirror=False,
    )
    to_door(o, door_L)
    C.mirrored(o, f'vane_slot{k_}_R', door_R)
    o = tube(
        f'vane_lip{k_}_L',
        'M_gloss',
        [(L.vane_x(y, z) + 0.001, y, z) for y, z in (sh_[0], sh_[4], sh_[3])],
        w=0.004,
        h=0.003,
        parent=None,
        mirror=False,
    )
    to_door(o, door_L)
    C.mirrored(o, f'vane_lip{k_}_R', door_R)
# Below the vane: the side skirt blade continues to just behind the front wheel (stays on the body)
_x = [(0.9116, 0.255), (0.9116, 0.160), (0.9196, 0.152), (0.9196, 0.122), (0.8296, 0.122)]
poly(
    'skirt_front',
    'M_carbon',
    [[(x0, y0, 0.66), (x0, y0, 1.018), (x1, y1, 1.018), (x1, y1, 0.66)] for (x0, y0), (x1, y1) in zip(_x[:-1], _x[1:])]
    + [[(x, y, 1.018) for x, y in _x] + [(0.8296, 0.255, 1.018)]],
    nrm=None,
)
DOUBLE.append('skirt_front')
# Horizontal blade in the intake: reaches from the lower front corner to the fender's lower tip (the thin bright line in
# photos 28, 44)
_a, _b = A((0.8155, 0.4141, -0.4196)), A((0.9624, 0.4316, -0.6325))
prism('intake_blade', 'M_gloss', [_a, _b, _b + (-0.10, 0, -0.06), _a + (-0.05, 0, -0.16)], (0, -0.004, 0))
# Door handles
# Recessed grip: hidden under the carbon fiber bevel; reach in and pull
hp = A(L.POCKET[0]) * 0.45 + A(L.POCKET[2]) * 0.55 + (-0.030, -0.014, 0.004)
o = box('handle_m_L', 'M_black', hp, (0.030, 0.008, 0.070), parent=None, mirror=False)
hl = C.empty('handle_L', tuple(hp - H), door_L)
hr = C.empty('handle_R', (-(hp - H)[0], (hp - H)[1], (hp - H)[2]), door_R)
o.data.transform(Matrix.Translation(-C.B(hp)))
o.parent = hl
C.mirrored(o, 'handle_m_R', hr)
for o_ in bpy.data.objects:
    if o_.type == 'MESH' and (
        o_.name.split('_R')[0].rstrip('_L') in DOUBLE or any(o_.name.startswith(k) for k in DOUBLE)
    ):
        double(o_)
# Merge meshes that share a parent and a material, to reduce draw calls
for par, pre in ((body, 'body'), (door_L, 'doorL'), (door_R, 'doorR')):
    C.merge_by_material(par, pre)
C.export(os.path.join(HERE, '..', 'assets', 'exterior.glb'))
