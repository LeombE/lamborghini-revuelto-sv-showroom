"""Stand-in cars for testing:
- make_block: blockout car with the same layout as js/car/blockout.js, exported as five GLBs per the contract (used when
  the real GLBs are missing).
- make_smooth: smoother stand-in; each side is one continuous skin (as in models whose doors are not separate), the
  tires have tread blocks, the steering wheel is a ring and the interior has seats.
- scramble: turns the five GLBs into something that looks downloaded: merged into one or two big meshes, names shuffled,
  units in cm, rotated 90°, Z up, materials renamed, then saved in four formats.
- like_sketchfab: further turns a GLB into what the Sketchfab site delivers: big meshes cut into chunks, material names
  that mean something but are easy to misread, and low-detail copies and collision meshes stacked on top.
"""

import json, math, os, re, struct, sys
import numpy as np
import bpy
from mathutils import Matrix

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import common as C

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ic_spec as S

WH, PIVOT = S.WHEELS, S.PIVOT
DOOR = S.SKIN
CUBE = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]


def rot(rx, ry=0, rz=0):
    a, b, c = [
        np.array(m, float)
        for m in (
            [[1, 0, 0], [0, math.cos(rx), -math.sin(rx)], [0, math.sin(rx), math.cos(rx)]],
            [[math.cos(ry), 0, math.sin(ry)], [0, 1, 0], [-math.sin(ry), 0, math.cos(ry)]],
            [[math.cos(rz), -math.sin(rz), 0], [math.sin(rz), math.cos(rz), 0], [0, 0, 1]],
        )
    ]
    return a @ b @ c


def box(p, name, mat, size, at, rx=0, rz=0, R=None):
    v = (
        np.array([(x, y, z) for z in (-0.5, 0.5) for x, y in ((-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5))])
        * size
    )
    R = rot(rx, 0, rz) if R is None else R
    return C.mesh(name, (v @ R.T + at).tolist(), CUBE, mat, p, smooth=False)


def bar(p, name, mat, a, b, t):
    a, b = np.array(a, float), np.array(b, float)
    d = (b - a) / np.linalg.norm(b - a)
    u = np.cross([0, 1, 0], d)
    u /= np.linalg.norm(u)
    return box(p, name, mat, (t, t, np.linalg.norm(b - a)), (a + b) / 2, R=np.stack([u, np.cross(d, u), d], 1))


def lathe(p, name, mat, prof, n=40, axis='x', at=(0, 0, 0), closed=False, R=None):
    """A part turned around an axis. prof = [(axial position, radius)...]"""
    v, f, k = [], [], len(prof)
    for i in range(n):
        a = 2 * math.pi * i / n
        c, s = math.cos(a), math.sin(a)
        for h, r in prof:
            q = np.array((h, r * s, r * c) if axis == 'x' else (r * c, h, -r * s))
            q = R @ q if R is not None else q
            v.append(tuple(q + at))
    for i in range(n):
        j = (i + 1) % n
        for m in range(k if closed else k - 1):
            m2 = (m + 1) % k
            f.append((i * k + m, i * k + m2, j * k + m2, j * k + m))
    if not closed:
        f += [tuple(i * k for i in range(n)), tuple(i * k + k - 1 for i in range(n))[::-1]]
    o = C.mesh(name, v, f, mat, p)
    C.fix_normals(o)
    C.sharp(o, 35)
    return o


def save(out, part):
    C.export(os.path.join(out, part + '.glb'))


def wheels_block():
    for k, (x, y, z, r, w) in WH.items():
        hub = C.empty('hub_' + k, (x, y, z))
        wh = C.empty('wheel_' + k, (0, 0, 0), hub)
        s = 1 if x > 0 else -1
        lathe(wh, 'tyre', 'M_rubber', [(-w / 2, r * 0.7), (-w / 2, r), (w / 2, r), (w / 2, r * 0.7)], 40)
        lathe(wh, 'rim', 'M_rim', [(-w / 2 - 0.002, r * 0.74), (w / 2 + 0.002, r * 0.74)], 40)
        for i in range(5):
            a = i / 5 * 2 * math.pi
            box(
                wh,
                'spoke',
                'M_metal',
                (0.01, 0.05, 0.2),
                (s * (w / 2 + 0.006), math.sin(a) * 0.13, math.cos(a) * 0.13),
                -a,
            )
        cal = C.empty('caliper_' + k, (0, 0, 0), hub)
        box(cal, 'cal', 'M_caliper', (0.06, 0.12, 0.08), (0, 0.02, -0.17))


def dash_block(ring=lambda sw: None):
    n = None
    box(n, 'dash', 'M_int_black', (1.4, 0.22, 0.4), (0, 0.64, 0.97))
    box(n, 'tunnel', 'M_int_carbon', (0.26, 0.26, 0.95), (0, 0.3, 0.15))
    box(n, 'console_slope', 'M_int_gloss', (0.17, 0.03, 0.34), (0, 0.61, 0.62), -0.95)

    def screen(name, w, h, at, rx):
        R = rot(0, math.pi) @ rot(rx)
        v = np.array([(-w / 2, -h / 2, 0), (w / 2, -h / 2, 0), (w / 2, h / 2, 0), (-w / 2, h / 2, 0)]) @ R.T
        o = C.mesh(
            name, v.tolist(), [(0, 1, 2, 3)], 'M_' + name, C.empty('_' + name, at), uvs=[(0, 0), (1, 0), (1, 1), (0, 1)]
        )
        return o

    for k, ((w, h), at, rx) in S.SCREEN.items():
        o = screen('screen_' + k, w, h, at, rx)
        e = o.parent
        o.parent = None
        o.location = e.location
        bpy.data.objects.remove(e)
    # Rotation about X is the same in web and Blender coordinates
    t = math.radians(S.STEER_TILT) - math.pi / 2
    q = Matrix.Rotation(t, 4, 'X').to_quaternion()
    sw = C.empty('steering_wheel', S.STEER, quat=q)
    ring(sw)
    for nm in ('knob_drive', 'knob_ev'):
        k = C.empty(nm, S.ON_WHEEL[nm], sw)
        lathe(k, nm + '_cap', 'M_start_red', [(-0.007, 0.012), (0.012, 0.012)], 20, 'y')
    for side in 'LR':
        e = C.empty('paddle_' + side, S.ON_WHEEL['paddle_' + side], sw)
        box(e, 'pad_' + side, 'M_int_carbon', (0.05, 0.006, 0.11), (0, 0, 0))
    for nm, (at, tilt) in S.SPOTS.items():
        box(
            C.empty(nm, at, quat=Matrix.Rotation(tilt, 4, 'X').to_quaternion()),
            nm + '_cap',
            'M_btn_lit' if nm == 'btn_start' else 'M_btn',
            (0.034, 0.014, 0.034) if nm == 'btn_start' else (0.018, 0.012, 0.022),
            (0, 0, 0),
        )
    h = C.empty(
        'start_hinge',
        S.HINGE[0],
        quat=(Matrix.Rotation(math.pi, 4, 'Z') @ Matrix.Rotation(S.HINGE[1], 4, 'X')).to_quaternion(),
    )
    box(C.empty('cover_start', (0, 0, 0), h), 'cover_cap', 'M_start_red', (0.046, 0.006, 0.055), (0, 0.003, 0.028))
    box(C.empty('pedal_brake', S.PEDALS['pedal_brake']), 'pb', 'M_int_metal', (0.07, 0.09, 0.01), (0, 0.12, 0), -0.4)
    box(C.empty('pedal_gas', S.PEDALS['pedal_gas']), 'pg', 'M_int_metal', (0.05, 0.16, 0.01), (0, 0.10, 0), -0.4)


def cabin_block():
    n = None
    box(n, 'carpet', 'M_carpet', (1.3, 0.01, 1.8), (0, 0.155, 0.4))
    box(n, 'headliner', 'M_headliner', (1.0, 0.01, 0.86), (0, 1.115, -0.2))
    box(n, 'mirror_int', 'M_int_gloss', (0.2, 0.05, 0.02), (0, 1.05, 0.34))
    for side, s in (('L', 1), ('R', -1)):
        st = C.empty('seat_' + side, (S.SEAT_X * s, 0, 0))
        box(st, 'cushion', 'M_alcantara', (0.46, 0.12, 0.5), (0, 0.25, 0.15), -0.12)
        box(st, 'back', 'M_alcantara', (0.46, 0.62, 0.1), (0, 0.58, -0.24), -0.24)
        box(st, 'headrest', 'M_alcantara', (0.22, 0.19, 0.06), (0, 0.96, -0.25), -0.2)
        dc = C.empty('doorcard_' + side, PIVOT[side])
        box(dc, 'card', 'M_int_black', (0.05, 0.42, 1.1), (-0.11 * s, -0.12, -0.72))
        box(
            C.empty('handle_in_' + side, (-0.15 * s, 0.02, -0.6), dc),
            'hin',
            'M_int_metal',
            (0.02, 0.025, 0.1),
            (0, 0, 0),
        )


def details_block():
    for side, s in (('L', 1), ('R', -1)):
        box(C.empty('mirror_' + side, (1.01 * s, 0.80, 0.78)), 'mir', 'M_carbon', (0.19, 0.12, 0.14), (0, 0, 0))
    w = C.empty('wing', S.WING)
    box(w, 'wing_blade', 'M_carbon', (1.72, 0.03, 0.3), (0, 0.14, 0))
    ex = C.empty('exhaust', S.EXHAUST)
    en = C.empty('engine', (0, 0.93, -1.2))
    box(en, 'block', 'M_engine', (0.5, 0.06, 0.6), (0, 0, 0))
    for s in (1, -1):
        box(ex, 'pipe', 'M_exhaust', (0.26, 0.1, 0.06), (0.16 * s, 0, 0))
        box(w, 'strut', 'M_carbon', (0.03, 0.1, 0.1), (0.45 * s, 0.08, 0))


def make_block(out):
    os.makedirs(out, exist_ok=True)
    n = None
    LR = (('L', 1), ('R', -1))
    C.reset()
    box(n, 'nose', 'M_paint', (1.9, 0.44, 0.95), (0, 0.44, 2.11))
    box(n, 'tail', 'M_paint', (1.9, 0.62, 1.6), (0, 0.6, -1.51))
    box(n, 'floor', 'M_black', (1.7, 0.03, 3.9), (0, 0.125, 0))
    box(n, 'roof', 'M_gloss', (1.16, 0.03, 1.0), (0, 1.145, -0.22))
    box(n, 'windshield', 'M_glass', (1.36, 0.012, 1.2), (0, 0.963, 0.865), 0.271)
    box(n, 'bulkhead', 'M_black', (1.5, 0.86, 0.05), (0, 0.6, -0.66))
    for _, s in LR:
        box(n, 'sill', 'M_carbon', (0.28, 0.14, 1.5), (0.83 * s, 0.2, 0.32))
        bar(n, 'pillarA', 'M_black', (0.854 * s, 0.79, 0.95), (0.6 * s, 1.08, 0.2), 0.05)
        bar(n, 'rail', 'M_black', (0.6 * s, 1.08, 0.2), (0.6 * s, 1.08, -0.7), 0.05)
        box(n, 'quarter', 'M_paint', (0.3, 0.5, 0.45), (0.86 * s, 0.6, -0.5))
    for _, s in LR:
        box(n, 'light_drl', 'M_light_drl', (0.3, 0.02, 0.04), (0.68 * s, 0.52, 2.59))
        box(n, 'light_low', 'M_light_low', (0.1, 0.05, 0.03), (0.78 * s, 0.6, 2.59))
        box(n, 'light_tail', 'M_light_tail', (0.5, 0.025, 0.03), (0.62 * s, 0.76, -2.32))
    for side, s in LR:
        d = C.empty('door_' + side, PIVOT[side])
        box(d, 'skin', 'M_paint', (0.06, 0.5, 1.2), (0.06 * s, -0.13, -0.68))
        box(d, 'glass', 'M_glass', (0.012, 0.3, 0.8), (-0.17 * s, 0.26, -0.82), 0, 0.62 * s)
        box(C.empty('handle_' + side, (0.1 * s, 0.1, -1.18), d), 'hd', 'M_gloss', (0.02, 0.03, 0.16), (0, 0, 0))
    save(out, 'exterior')
    C.reset()
    details_block()
    save(out, 'details')
    C.reset()
    wheels_block()
    save(out, 'wheels')

    def ring(sw):
        lathe(
            sw,
            'rim',
            'M_alcantara',
            [(0.016 * math.sin(a), 0.176 + 0.016 * math.cos(a)) for a in np.arange(14) * 2 * math.pi / 14],
            48,
            'y',
            closed=True,
        )
        box(sw, 'spokes', 'M_int_carbon', (0.32, 0.02, 0.05), (0, 0, 0))

    C.reset()
    dash_block(ring)
    save(out, 'dash')
    C.reset()
    cabin_block()
    save(out, 'cabin')


# ---------- Smooth stand-in ----------
def halfwidth(z, t):
    """Half-width of the side: t=0 at the bottom edge, t=1 at the beltline"""
    e = np.interp(
        z, [-2.45, -2.2, -1.4, -0.6, 0.4, 1.2, 1.9, 2.3, 2.47], [0.80, 0.93, 1.01, 0.985, 0.965, 0.99, 0.98, 0.86, 0.66]
    )
    return e * (1 - 0.06 * (1 - t) ** 2 - 0.10 * np.maximum(t - 0.55, 0) ** 1.6)


def belt(z):
    return np.interp(
        z,
        [-2.45, -2.1, -1.4, -0.57, -0.27, -0.12, 0.67, 0.95, 1.4, 1.9, 2.3, 2.47],
        [0.80, 0.88, 0.92, 0.93, 0.882, 0.85, 0.757, 0.748, 0.78, 0.70, 0.58, 0.50],
    )


def sill(z):
    return np.interp(z, [-2.45, -2.0, -1.0, 0.72, 1.0, 1.9, 2.47], [0.42, 0.30, 0.2, 0.17, 0.17, 0.2, 0.24])


def side_mesh(s, step=0.012, groove=False):
    """One continuous side skin with the wheel arches cut out. groove=True presses a groove along the shut line, 12 mm
    deep in the middle and 20 mm wide.
    """
    zs = np.arange(-2.45, 2.4701, step)
    ts = np.linspace(0, 1, 56)
    Z, Tt = np.meshgrid(zs, ts, indexing='ij')
    Y = sill(Z) + (belt(Z) - sill(Z)) * Tt
    X = halfwidth(Z, Tt)
    if groove:
        import ic_geom as G

        d = G.poly_dist(DOOR, np.stack([Z.ravel(), Y.ravel()], 1)).reshape(Z.shape)
        X = X - 0.012 * np.clip(1 - d / 0.010, 0, 1)
    v = np.stack([X * s, Y, Z], -1).reshape(-1, 3)
    a, b = Z.shape
    i = (np.arange(a - 1)[:, None] * b + np.arange(b - 1)).ravel()
    q = np.stack([i, i + b, i + b + 1, i + 1], 1)
    c = v[q].mean(1)
    hole = np.zeros(len(q), bool)
    for x, y, z, r, w in list(WH.values())[::2]:
        hole |= np.hypot(c[:, 2] - z, c[:, 1] - y) < r + 0.045
    q = q[~hole]
    return v, (q if s < 0 else q[:, ::-1])


def make_smooth(out, groove=False):
    """Stand-in car with a continuous side skin. In the five exported GLBs the doors have no skin of their own (it is
    part of body), so this car only serves as input to be split; the correct answer comes from the geometric rules.
    """
    os.makedirs(out, exist_ok=True)
    C.reset()
    n = None

    def grid(name, mat, f, nu, nv, flip=False):
        v = [f(u, w) for u in np.linspace(0, 1, nu) for w in np.linspace(0, 1, nv)]
        q = [
            (i * nv + j, (i + 1) * nv + j, (i + 1) * nv + j + 1, i * nv + j + 1)
            for i in range(nu - 1)
            for j in range(nv - 1)
        ]
        return C.mesh(name, v, [x[::-1] for x in q] if flip else q, mat, n)

    for s in (1, -1):
        v, q = side_mesh(s, groove=groove)
        C.mesh('side', v.tolist(), q.tolist(), 'M_paint', n)
    top = lambda z: np.interp(
        z,
        [-2.45, -2.1, -1.5, -0.7, -0.3, 0.06, 0.28, 1.45, 1.9, 2.3, 2.47],
        [0.82, 0.92, 0.98, 1.10, 1.15, 1.16, 1.135, 0.80, 0.74, 0.62, 0.5],
    )

    def deck(z0, z1):
        return lambda u, w: (
            lambda z, k: (k * halfwidth(z, 1.0), belt(z) + (top(z) - belt(z)) * (1 - abs(k) ** 2.5), z)
        )(z0 + (z1 - z0) * u, 2 * w - 1)

    grid('hood', 'M_paint', deck(1.45, 2.47), 50, 60)
    grid('tail', 'M_gloss', deck(-2.45, -0.70), 80, 60)

    def house(z0, z1, k0, k1):  # Upper half of the cabin: k runs from -1 (right beltline) to 1 (left beltline)
        def f(u, w):
            z = z0 + (z1 - z0) * u
            k = k0 + (k1 - k0) * w
            a = abs(k)
            xb, yb, xt, yt = halfwidth(z, 1.0) - 0.06, belt(z), 0.60, top(z) - 0.06
            if a > 0.62:
                q = (1 - a) / 0.38
                x, y = xb + (xt - xb) * q, yb + (yt - yb) * q
            else:
                x = xt * a / 0.62
                y = yt + (top(z) - yt) * (1 - (a / 0.62) ** 2)
            return (math.copysign(x, k), y, z)

        return f

    grid('roof', 'M_gloss', house(-0.70, 0.24, -0.62, 0.62), 40, 40)
    grid('windshield', 'M_glass', house(0.24, 1.45, -0.62, 0.62), 60, 40)
    for s in (1, -1):
        grid('sideglass', 'M_glass', house(-0.16, 0.70, 0.64 * s, 0.97 * s), 40, 14, s < 0)
        grid('pillarB', 'M_gloss', house(-0.70, -0.16, 0.62 * s, s), 24, 14, s < 0)
        grid('pillarA', 'M_black', house(0.70, 1.45, 0.62 * s, s), 34, 14, s < 0)
    box(n, 'floor', 'M_black', (1.6, 0.02, 4.6), (0, 0.13, 0))
    box(n, 'bulkhead', 'M_black', (1.4, 0.8, 0.03), (0, 0.55, -0.66))
    box(n, 'nosepanel', 'M_black', (1.3, 0.28, 0.02), (0, 0.36, 2.46))
    box(n, 'tailpanel', 'M_black', (1.6, 0.4, 0.02), (0, 0.6, -2.44))
    for s in (1, -1):
        box(n, 'drl', 'M_light_drl', (0.3, 0.02, 0.04), (0.60 * s, 0.52, 2.44))
        box(n, 'tl', 'M_light_tail', (0.4, 0.025, 0.03), (0.55 * s, 0.78, -2.45))
    # Stretch the front overhang and shorten the rear one to reach the contract's front and rear ends
    for o in bpy.data.objects:
        for v in o.data.vertices:
            z = -v.co.y - o.location.y
            v.co.y = (
                -(
                    z
                    if abs(z) < 1.75
                    else 1.75 + (z - 1.75) * (S.ZF - 0.01 - 1.75) / 0.72
                    if z > 0
                    else -1.75 + (z + 1.75) * (-S.ZR - 0.015 - 1.75) / 0.70
                )
                - o.location.y
            )
    for side, s in (('L', 1), ('R', -1)):
        C.empty('door_' + side, PIVOT[side])
        C.empty('handle_' + side, (0, 0, 0))
    save(out, 'exterior')
    C.reset()
    details_block()
    save(out, 'details')
    C.reset()
    for k, (x, y, z, r, w) in WH.items():
        s = 1 if x > 0 else -1
        hub = C.empty('hub_' + k, (x, y, z))
        wh = C.empty('wheel_' + k, (0, 0, 0), hub)
        cal = C.empty('caliper_' + k, (0, 0, 0), hub)
        lathe(
            wh,
            'tyre',
            'M_rubber',
            [
                (-w * 0.42, r * 0.70),
                (-w * 0.5, r * 0.82),
                (-w * 0.47, r * 0.96),
                (-w * 0.38, r * 0.985),
                (w * 0.38, r * 0.985),
                (w * 0.47, r * 0.96),
                (w * 0.5, r * 0.82),
                (w * 0.42, r * 0.70),
            ],
            72,
        )
        for i in range(48):
            a = 2 * math.pi * i / 48
            for j in (-1, 0, 1):
                R = rot(-a)
                box(
                    wh,
                    'tread',
                    'M_rubber',
                    (w * 0.22, r * 0.02, r * 0.09),
                    R @ np.array((j * w * 0.25, r * 0.99, 0)),
                    R=R,
                )
        lathe(
            wh,
            'barrel',
            'M_rim',
            [(-w * 0.42, r * 0.70), (-w * 0.40, r * 0.66), (w * 0.40, r * 0.66), (w * 0.42, r * 0.70)],
            64,
        )
        lathe(wh, 'disc', 'M_disc', [(-0.016, r * 0.5), (0.016, r * 0.5)], 48)
        lathe(wh, 'cap', 'M_accent', [(s * w * 0.3, 0.03), (s * w * 0.42, 0.03)], 24)
        for i in range(10):
            a = 2 * math.pi * i / 10
            R = rot(-a)
            box(wh, 'spoke', 'M_rim', (0.02, r * 0.52, 0.022), R @ np.array((s * w * 0.36, r * 0.4, 0)), R=R)
        for a in (math.radians(155), math.radians(175), math.radians(195)):
            R = rot(-a)
            box(cal, 'cal', 'M_caliper', (0.09, 0.05, 0.075), R @ np.array((0, r * 0.46, 0)), R=R)
    save(out, 'wheels')

    def ring(sw):
        pr = [(0.015 * math.sin(a), 0.176 + 0.015 * math.cos(a)) for a in np.arange(14) * 2 * math.pi / 14]
        lathe(sw, 'rim', 'M_alcantara', pr, 72, 'y', closed=True)
        box(sw, 'hub', 'M_int_black', (0.13, 0.035, 0.10), (0, -0.012, 0))
        for s in (1, -1):
            box(sw, 'arm', 'M_int_carbon', (0.10, 0.015, 0.035), (0.115 * s, -0.005, 0.01))
        box(sw, 'arm', 'M_int_carbon', (0.035, 0.015, 0.11), (0, -0.005, -0.11))
        lathe(
            None,
            'column',
            'M_int_black',
            [(-0.32, 0.035), (-0.05, 0.035)],
            20,
            'y',
            at=S.STEER,
            R=rot(math.radians(S.STEER_TILT) - math.pi / 2),
        )

    C.reset()
    dash_block(ring)
    save(out, 'dash')
    C.reset()
    cabin_block()
    save(out, 'cabin')


# ---------- Make it look downloaded ----------
LICENSE = """Model Information:
* title:\tTest Supercar
* source:\thttps://sketchfab.com/3d-models/test-supercar-0123456789abcdef
* author:\tSomeone (https://sketchfab.com/someone)

Model License:
* license type:\tCC-BY-4.0 (http://creativecommons.org/licenses/by/4.0/)
* requirements:\tAuthor must be credited. Commercial use is allowed.
"""
PARTS = ['exterior', 'wheels', 'details', 'dash', 'cabin']


def scramble(
    src,
    out,
    name,
    merge='two',
    seed=7,
    textured=True,
    ground=True,
    formats=('glb', 'fbx', 'obj', 'blend'),
    scale=100.0,
    yaw=90.0,
    roll=0.0,
    steer=0.0,
    flip_some=0,
    dup=False,
    nested=False,
    dull=(),
    opaque=(),
    atlas=False,
    dense=0,
    parts=PARTS,
):
    """Write the scrambled files and return their paths. merge: one = everything in one mesh / two = one for the
    exterior, one for the interior / material = one per material / none = one per part, but with meaningless names.
    roll: body tilt in degrees; steer: steering angle of the front wheels in degrees; dup: every object gets its own
    copy of each material, with random names throughout; nested: objects sit in a messy hierarchy with rotations and
    non-uniform and negative scales; dull: these lights become ordinary non-emissive materials; opaque: these materials
    become opaque black; atlas: the whole car except the glass shares one color-swatch texture (lights are drawn in the
    emissive map); dense: how many times each face is subdivided, to inflate the face count.
    """
    rng = np.random.default_rng(seed)
    os.makedirs(out, exist_ok=True)
    C.reset()
    groups = {}
    for p in parts:
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(
            filepath=os.path.join(src, p + '.glb'),
            disable_bone_shape=True,
            import_scene_as_collection=False,
            loglevel=50,
        )
        for o in set(bpy.data.objects) - before:
            if o.type == 'MESH':
                groups.setdefault(
                    {
                        'one': 'all',
                        'two': 'in' if p in ('dash', 'cabin') else 'out',
                        'material': o.data.materials[0].name if o.data.materials else '-',
                        'none': o.name,
                    }[merge],
                    [],
                ).append(o)
    bpy.context.view_layer.update()
    M = (
        Matrix.Translation((37.0, -12.0, 4.0))
        @ Matrix.Rotation(math.radians(yaw), 4, 'Z')
        @ Matrix.Rotation(math.radians(roll), 4, 'Y')
        @ Matrix.Scale(scale, 4)
    )
    turn = {}
    for k, (x, y, z, *_) in WH.items():
        if steer and k[0] == 'F':
            c = Matrix.Translation((x, -z, y))
            turn[k] = c @ Matrix.Rotation(math.radians(steer), 4, 'Z') @ c.inverted()
    mats = [m for m in bpy.data.materials]
    base = {}
    for m in mats:
        n = m.name.split('.')[0]
        base.setdefault(n, m)
    for o in bpy.data.objects:  # Merge materials of the same name across the five files
        if o.type == 'MESH':
            o.data = o.data.copy()
            for i, m in enumerate(o.data.materials):
                o.data.materials[i] = base[m.name.split('.')[0]] if m else None
    for m in mats:
        if m not in base.values():
            bpy.data.materials.remove(m)
    for n in dull:
        if n in base:
            b = next(z for z in base[n].node_tree.nodes if z.bl_idname == 'ShaderNodeBsdfPrincipled')
            b.inputs['Emission Strength'].default_value = 0
            b.inputs['Base Color'].default_value = (0.16, 0.02, 0.02, 1)
    for n in opaque:
        if n in base:
            m = base[n]
            b = next(z for z in m.node_tree.nodes if z.bl_idname == 'ShaderNodeBsdfPrincipled')
            [m.node_tree.links.remove(l) for l in list(b.inputs['Alpha'].links)]
            b.inputs['Alpha'].default_value = 1.0
            b.inputs['Transmission Weight'].default_value = 0.0
            b.inputs['Base Color'].default_value = (0.004, 0.004, 0.005, 1)
            b.inputs['Roughness'].default_value = 0.08
    if atlas:
        make_atlas(out, base)
    if textured:
        add_textures(out, base, name)
    order = list(base)
    rng.shuffle(order)
    truth = {}
    for i, n in enumerate(order):
        base[n].name = f'Material.{i + 1:03d}'
        truth[base[n].name] = n
    done = []
    for g in sorted(groups):
        ob = groups[g]
        for o in ob:
            up = [o.name]
            q = o.parent
            while q:
                up.append(q.name)
                q = q.parent
            T = next(
                (
                    v
                    for k, v in turn.items()
                    if any(u.split('.')[0] in (f'hub_{k}', f'wheel_{k}', f'caliper_{k}') for u in up)
                ),
                Matrix.Identity(4),
            )
            o.data.transform(M @ T @ o.matrix_world)
            o.parent = None
            o.matrix_world = Matrix.Identity(4)
        o = C.join(ob, 'tmp') if len(ob) > 1 or merge != 'none' else ob[0]
        done.append(o)
    for o in [o for o in bpy.data.objects if o not in done]:
        bpy.data.objects.remove(o)
    rng.shuffle(done)
    word = ['mat', 'Material #', 'lambert', 'phong', 'blinn', 'M', 'default', 'wire_', 'Mtl', 'Surface']
    if dup:
        back = {m: k for k, m in base.items()}
        n = 0
        for o in done:
            for i, m in enumerate(o.data.materials):
                c = m.copy()
                n += 1
                c.name = f'{word[rng.integers(len(word))]}{rng.integers(10, 9999)}_{n}'
                truth[c.name] = back[m]
                o.data.materials[i] = c
        for k, m in base.items():
            truth.pop(m.name, None)
            bpy.data.materials.remove(m)
    for i, o in enumerate(done):
        o.name = o.data.name = f'tmp{i}'
    for i, o in enumerate(done):
        o.name = o.data.name = f'Object_{2 * i + 3}'
    if dense:
        import bmesh

        for o in done:
            bm = bmesh.new()
            bm.from_mesh(o.data)
            [bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=1, use_grid_fill=True) for _ in range(dense)]
            bm.to_mesh(o.data)
            bm.free()
    if flip_some:  # Turn some of the objects inside out on purpose, to test the normal repair
        for o in done:
            o.data.flip_normals() if rng.random() < flip_some else None
    if nested:
        tops = [bpy.data.objects.new(f'Group{i}', None) for i in range(8)]
        for i, e in enumerate(tops):
            bpy.context.scene.collection.objects.link(e)
            e.parent = tops[i - 1] if i % 3 else None
            e.location = rng.uniform(-50, 50, 3)
            e.rotation_euler = rng.uniform(-3, 3, 3)
            e.scale = [float(rng.uniform(0.5, 2))] * 3
        bpy.context.view_layer.update()
        for o in done:
            p = tops[rng.integers(8)]
            s = float(rng.uniform(0.01, 3))
            L = Matrix.LocRotScale(
                rng.uniform(-40, 40, 3).tolist(),
                Matrix.Rotation(float(rng.uniform(-3, 3)), 3, 'XYZ'[rng.integers(3)]),
                (s, s * float(rng.uniform(0.6, 1.6)), s * (-1 if rng.random() < 0.35 else 1)),
            )
            o.data.transform((p.matrix_world @ L).inverted())
            L.determinant() < 0 and o.data.flip_normals()
            o.parent = p
            o.matrix_basis = L
        bpy.context.view_layer.update()
    if ground:
        me = bpy.data.meshes.new('Plane')
        k = 9 * scale
        me.from_pydata(
            [(-k + 37, -k - 12, 4.0), (k + 37, -k - 12, 4.0), (k + 37, k - 12, 4.0), (-k + 37, k - 12, 4.0)],
            [],
            [(0, 1, 2, 3)],
        )
        me.materials.append(bpy.data.materials.new('Material'))
        bpy.context.scene.collection.objects.link(bpy.data.objects.new('Plane', me))
    files = {}
    for f in formats:
        p = files[f] = os.path.join(out, f'{name}.{f}')
        if f == 'glb':
            bpy.ops.export_scene.gltf(filepath=p, export_format='GLB', export_yup=False, export_animations=False)
        elif f == 'fbx':
            bpy.ops.export_scene.fbx(
                filepath=p,
                axis_forward='Y',
                axis_up='Z',
                path_mode='COPY',
                embed_textures=True,
                bake_anim=False,
                mesh_smooth_type='OFF',
            )
        elif f == 'obj':
            bpy.ops.wm.obj_export(filepath=p, forward_axis='Y', up_axis='Z', path_mode='COPY')
        elif f == 'zip':  # Like a glTF archive downloaded from Sketchfab: scene.gltf, scene.bin, textures/, license.txt
            import shutil, zipfile

            d = os.path.join(out, name + '_zip')
            shutil.rmtree(d, ignore_errors=True)
            os.makedirs(d)
            bpy.ops.export_scene.gltf(
                filepath=os.path.join(d, 'scene.gltf'),
                export_format='GLTF_SEPARATE',
                export_texture_dir='textures',
                export_animations=False,
            )
            open(os.path.join(d, 'license.txt'), 'w').write(LICENSE)
            with zipfile.ZipFile(p, 'w', zipfile.ZIP_DEFLATED) as z:
                [
                    z.write(os.path.join(a, n), os.path.relpath(os.path.join(a, n), d))
                    for a, _, fs in os.walk(d)
                    for n in fs
                ]
        elif f == 'blend':
            for im in bpy.data.images:
                if im.filepath and not im.packed_file:
                    im.pack()
            bpy.ops.wm.save_as_mainfile(filepath=p, compress=True)
    json.dump(
        dict(materials=truth, M=[list(r) for r in M]),
        open(os.path.join(out, name + '_truth.json'), 'w'),
        ensure_ascii=False,
        indent=1,
    )
    return files


REAL = {
    'M_paint': 'LAMBORGHINI_Revuelto_2023Paint_Material',
    'M_glass': 'Window_Material',
    'M_black': 'Base_Material',
    'M_gloss': 'Black_Gloss',
    'M_rubber': 'Tyre_Material',
    'M_rim': 'Wheel1A_Material',
    'M_disc': 'BrakeDisc_Material',
    'M_caliper': 'CallipersCalliperA_Material1',
    'M_light_drl': 'LightA_Material',
    'M_light_tail': 'Light_Red',
    # Modeled on names commonly found in car models
    'M_accent': 'Coloured_Material',
    'M_int_black': 'InteriorTillingColourZone_Material',
    'M_alcantara': 'Interior_Material',
    'M_carpet': 'Floor_Mat',
    'M_engine': 'EngineA_Material',
    'M_exhaust': 'Exhaust_Tip',
    'M_int_metal': 'INT_Alloy',
}


def like_sketchfab(src, dst, names, most=65535):
    """Rewrite a GLB the way Sketchfab delivers it. src is a GLB with a single mesh object. Points are not shared, each
    chunk has at most `most` points, every name is Object_<number>, and everything is wrapped in three levels of nodes;
    an LOD1 copy and a collision mesh are stacked next to it; author and license are written to asset.extras. names:
    {original material name: new name}
    """
    b = open(src, 'rb').read()
    n = struct.unpack('<I', b[12:16])[0]
    j = json.loads(b[20 : 20 + n])
    B = b[28 + n :]
    buf = bytearray()
    V, A, ME = [], [], []
    most = most // 3 * 3

    def acc(i):
        a = j['accessors'][i]
        k = dict(SCALAR=1, VEC2=2, VEC3=3, VEC4=4)[a['type']]
        return np.frombuffer(
            B,
            {5126: 'f4', 5125: 'u4', 5123: 'u2', 5121: 'u1'}[a['componentType']],
            a['count'] * k,
            j['bufferViews'][a['bufferView']].get('byteOffset', 0) + a.get('byteOffset', 0),
        ).reshape(-1, k)

    def view(raw):
        buf.extend(b'\0' * (-len(buf) % 4))
        V.append(dict(buffer=0, byteOffset=len(buf), byteLength=len(raw)))
        buf.extend(raw)
        return len(V) - 1

    def put(a):
        A.append(
            dict(
                bufferView=view(a.tobytes()),
                componentType=5126 if a.dtype.kind == 'f' else 5125,
                count=len(a),
                type={1: 'SCALAR', 2: 'VEC2', 3: 'VEC3'}[a.shape[1]],
                **(dict(min=a.min(0).tolist(), max=a.max(0).tolist()) if a.shape[1] == 3 else {}),
            )
        )
        return len(A) - 1

    (q,) = [x for x in j['nodes'] if 'mesh' in x]
    at = {k: q[k] for k in ('translation', 'rotation', 'scale', 'matrix') if k in q}
    for pr in j['meshes'][q['mesh']]['primitives']:
        P = {k: acc(v) for k, v in pr['attributes'].items() if k in ('POSITION', 'NORMAL', 'TEXCOORD_0')}
        ix = acc(pr['indices']).ravel()
        for s in range(0, len(ix), most):
            e = ix[s : s + most]
            ME.append(
                dict(
                    name=f'Object_{len(ME)}',
                    primitives=[
                        dict(
                            attributes={k: put(v[e]) for k, v in P.items()},
                            indices=put(np.arange(len(e), dtype='u4')[:, None]),
                            material=pr['material'],
                        )
                    ],
                )
            )
    for im in j.get('images', []):
        v = j['bufferViews'][im['bufferView']]
        o = v.get('byteOffset', 0)
        im['bufferView'] = view(B[o : o + v['byteLength']])
    for m in j['materials']:
        m['name'] = names.get(m['name'], m['name'])
    N = [
        dict(name='Sketchfab_model', children=[1]),
        dict(name='revuelto.fbx', children=[2]),
        dict(name='RootNode', children=[]),
    ]
    for t in ('Car_Geo_LOD0', 'Car_Geo_LOD1', 'UCX_Car_01'):
        g = dict(name=t, children=[], **at)
        N[2]['children'].append(len(N))
        N.append(g)
        for k in range(len(ME)):
            g['children'].append(len(N))
            N.append(dict(name=f'Object_{len(N)}', mesh=k))
    j = dict(
        asset=dict(
            version='2.0',
            generator='Sketchfab-12.68.0',
            extras=dict(
                title='Test Car',
                author='Someone (https://example.com/someone)',
                source='https://example.com/model',
                license='CC-BY-4.0 (http://creativecommons.org/licenses/by/4.0/)',
            ),
        ),
        scene=0,
        scenes=[dict(nodes=[0])],
        nodes=N,
        meshes=ME,
        accessors=A,
        bufferViews=V,
        buffers=[dict(byteLength=len(buf) + -len(buf) % 4)],
        **{k: j[k] for k in ('materials', 'textures', 'images', 'samplers', 'extensionsUsed') if k in j},
    )
    J = json.dumps(j).encode()
    J += b' ' * (-len(J) % 4)
    buf.extend(b'\0' * (-len(buf) % 4))
    open(dst, 'wb').write(
        struct.pack('<III', 0x46546C67, 2, 28 + len(J) + len(buf))
        + struct.pack('<II', len(J), 0x4E4F534A)
        + J
        + struct.pack('<II', len(buf), 0x4E4942)
        + buf
    )
    return len(ME)


def add_textures(out, base, name):
    """Add textures to a few materials: leather color + normal map (deliberately in DirectX orientation) + roughness, to
    test texture transfer and the check of the normal direction
    """
    from PIL import Image

    d = os.path.join(out, 'textures')
    os.makedirs(d, exist_ok=True)
    n = 512
    y, x = np.mgrid[0:n, 0:n] / n
    h = (
        sum(
            np.sin(2 * math.pi * (a * x + b * y) + c) / math.hypot(a, b)
            for a, b, c in ((7, 3, 0.3), (-5, 9, 1.0), (11, 11, 2.0), (3, -13, 0.7), (17, 5, 4.0))
        )
        * 0.9
    )
    gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 6
    gv = (np.roll(h, 1, 0) - np.roll(h, -1, 0)) * 6
    nn = np.stack([-gx, -gv, np.ones_like(h)], -1)
    nn /= np.linalg.norm(nn, axis=-1, keepdims=True)
    dx = nn * (1, -1, 1)
    Image.fromarray(((dx * 0.5 + 0.5) * 255).round().astype(np.uint8)).save(os.path.join(d, 'skin_n.png'))
    c = np.clip(np.stack([0.16 + 0.03 * h, 0.15 + 0.03 * h, 0.15 + 0.03 * h], -1), 0, 1)
    Image.fromarray((c * 255).astype(np.uint8)).resize((3000, 3000), Image.BICUBIC).save(os.path.join(d, 'skin_c.png'))
    Image.fromarray((np.clip(0.6 + 0.1 * h, 0, 1) * 255).astype(np.uint8)).save(os.path.join(d, 'skin_r.png'))
    for k in ('M_alcantara', 'M_leather'):
        m = base.get(k)
        if not m:
            continue
        m.use_nodes = True
        nt = m.node_tree
        b = next(z for z in nt.nodes if z.bl_idname == 'ShaderNodeBsdfPrincipled')

        def img(f, cs):
            t = nt.nodes.new('ShaderNodeTexImage')
            t.image = bpy.data.images.load(os.path.join(d, f), check_existing=True)
            t.image.colorspace_settings.name = cs
            return t

        nt.links.new(img('skin_c.png', 'sRGB').outputs[0], b.inputs['Base Color'])
        nt.links.new(img('skin_r.png', 'Non-Color').outputs[0], b.inputs['Roughness'])
        nm = nt.nodes.new('ShaderNodeNormalMap')
        nt.links.new(img('skin_n.png', 'Non-Color').outputs[0], nm.inputs['Color'])
        nt.links.new(nm.outputs[0], b.inputs['Normal'])


def make_atlas(out, base):
    """Merge all materials except glass into one: colors go into an 8×8 color-swatch texture, lights into the emissive
    map, and all UVs point to the matching swatch
    """
    from PIL import Image

    d = os.path.join(out, 'textures')
    os.makedirs(d, exist_ok=True)
    names = [n for n in base if not re.match(r'M_(glass|glass_tint|lens)$', n)]
    cell = {n: (i % 8, i // 8) for i, n in enumerate(names)}
    a, e = np.zeros((512, 512, 3), np.uint8), np.zeros((512, 512, 3), np.uint8)
    S8 = lambda c: (
        (
            np.where(
                np.array(c) <= 0.0031308,
                np.array(c) * 12.92,
                1.055 * np.maximum(np.array(c), 1e-9) ** (1 / 2.4) - 0.055,
            )
            * 255
        )
        .clip(0, 255)
        .round()
        .astype(np.uint8)
    )
    rng = np.random.default_rng(1)
    for n, (x, y) in cell.items():
        c, *_, em = C.MATS[n]
        b = np.s_[y * 64 : y * 64 + 64, x * 64 : x * 64 + 64]
        a[b] = np.clip(S8(c)[None, None] + rng.integers(-3, 4, (64, 64, 1)), 0, 255)
        if em:
            e[b] = S8(c)
    Image.fromarray(a).save(os.path.join(d, 'atlas_c.png'))
    Image.fromarray(e).save(os.path.join(d, 'atlas_e.png'))
    m = bpy.data.materials.new('M_atlas')
    m.use_nodes = True
    nt = m.node_tree
    b = next(z for z in nt.nodes if z.bl_idname == 'ShaderNodeBsdfPrincipled')
    b.inputs['Roughness'].default_value = 0.4
    b.inputs['Emission Strength'].default_value = 1.0
    for f, k in (('atlas_c.png', 'Base Color'), ('atlas_e.png', 'Emission Color')):
        t = nt.nodes.new('ShaderNodeTexImage')
        t.image = bpy.data.images.load(os.path.join(d, f))
        nt.links.new(t.outputs[0], b.inputs[k])
    for o in bpy.data.objects:
        if o.type != 'MESH':
            continue
        me = o.data
        uv = me.uv_layers.active or me.uv_layers.new(name='UVMap')
        back = {v: k for k, v in base.items()}
        use = [back.get(x) for x in me.materials]
        for p in me.polygons:
            n = use[p.material_index] if use else None
            if n in cell:
                for l in p.loop_indices:
                    x, y = cell[n]
                    uv.data[l].uv = ((x + 0.3 + 0.4 * rng.random()) / 8, 1 - (y + 0.3 + 0.4 * rng.random()) / 8)
        for i, n in enumerate(use):
            if n in cell:
                me.materials[i] = m
    for n in names:
        bpy.data.materials.remove(base.pop(n))
    base['M_atlas'] = m
