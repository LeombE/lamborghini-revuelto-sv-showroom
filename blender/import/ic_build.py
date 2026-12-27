"""Split and export: following map.json, separate the parts, cut the doors, put the wheels and steering wheel in place,
add missing nodes, swap materials, reduce faces and write the five GLBs; then validate them, check for clipping and
render images.
"""

import json, os, re
import numpy as np
import check_glb
import ic_check, ic_core, ic_doors, ic_draw as D, ic_guess as G, ic_map, ic_out as O, ic_spec as S
from ic_geom import face_pairs, resmooth, unit, weld
from ic_guess import FILE, PID, PLIST, W4

LIB_GLASS = ('M_glass', 'M_glass_tint')
V = lambda *a: np.array(a, float)


# ---------- Rotation ----------
def qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return V(
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    )


def qmat(q):
    x, y, z, w = q
    return np.array(
        [
            [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
        ]
    )


def matq(R):
    """Rotation matrix -> quaternion xyzw"""
    t = (
        np.array(
            [
                [R[0, 0] - R[1, 1] - R[2, 2], 0, 0, 0],
                [R[0, 1] + R[1, 0], R[1, 1] - R[0, 0] - R[2, 2], 0, 0],
                [R[0, 2] + R[2, 0], R[1, 2] + R[2, 1], R[2, 2] - R[0, 0] - R[1, 1], 0],
                [R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1], R[0, 0] + R[1, 1] + R[2, 2]],
            ]
        )
        / 3
    )
    w, v = np.linalg.eigh(t, 'L')
    q = v[:, -1]
    return q if q[3] >= 0 else -q


def frame(n):
    """Frame with local Y along n and local X as close as possible to the car's left. The columns are X Y Z."""
    y = unit(np.asarray(n, float))
    x = unit(V(1, 0, 0) - y * y[0]) if abs(y[0]) < 0.97 else unit(V(0, 0, -1) + y * y[2])
    return np.stack([x, y, np.cross(x, y)], 1)


# Upward normal rotated about X by the angle a (negative = tilted toward the rear)
def tilted(a):
    return V(0, np.cos(a), np.sin(a))


def screen_quat(tilt, yaw=0.0):
    """Screen plane: local X = the viewer's right, local Y up, local Z toward the viewer (the rear of the car). tilt<0 =
    top edge leaning forward.
    """
    q = qmul(V(0, 1, 0, 0), V(np.sin(tilt / 2), 0, 0, np.cos(tilt / 2)))
    return qmul(V(0, np.sin(-yaw / 2), 0, np.cos(yaw / 2)), q) if yaw else q


# ---------- Material registry ----------
def setup(c, m):
    """Apply the material and part settings from map.json to the faces; adds use_id / final_use / glass_faces / names to
    c
    """
    s = c.s
    lib = O.lib_mats()
    c.names = c.isl_names()
    c.use_names = []
    c.matcfg = []

    def use_id(n):
        if n not in lib and n != 'keep':
            raise SystemExit(f'There is no material called {n}. Choose keep or ' + ' '.join(lib))
        if n not in c.use_names:
            c.use_names.append(n)
        return c.use_names.index(n)

    c.use_id = use_id
    use_id('keep')
    for i, x in enumerate(c.mats):
        v = (m.get('materials') or {}).get(f'm{i}', {})
        u = v.get('use', 'keep')
        u = 'keep' if u == 'split' else u
        use_id(u)
        c.matcfg.append(dict(use=u, two=v.get('two_sided', False), smooth=v.get('smooth')))
        x.double = x.double or bool(v.get('two_sided'))
        if v.get('name') not in (None, x.name):
            print(
                f'  Note: map.json calls m{i} "{v["name"]}", but the file calls it "{x.name}". Was the file replaced?'
            )
    c.mat_use = np.array([c.use_names.index(v['use']) for v in c.matcfg] or [0])
    g0 = np.array([G.is_glass(x) for x in c.mats] or [False])

    def final():
        return np.where(s.use >= 0, s.use, c.mat_use[s.mat])

    def glass():
        u = final()
        return np.array([n in LIB_GLASS for n in c.use_names])[u] | (u == 0) & g0[s.mat]

    c.final_use, c.glass_faces = final, glass
    for k, v in (m.get('objects') or {}).items():
        if v.get('part', 'auto') != 'auto':
            s.part[s.obj == int(k[1:])] = PID[v['part']]
    for k, p in (m.get('pieces') or {}).items():
        if k in c.names:
            s.part[s.isl == c.names.index(k)] = PID[p]
        else:
            print(f'  Note: {k} in pieces does not exist')


def smooth_materials(c):
    """Recompute normals where material.smooth sets an angle; smooth materials that are clearly flat-shaded, one plane
    per face (paint, glass), are recomputed at 35 degrees automatically
    """
    s = c.s
    nf = s.normals()
    flat = (s.N * nf[:, None]).sum(2).min(1) > 0.99999
    A = s.area()
    out = []
    for i, cfg in enumerate(c.matcfg):
        g = (s.mat == i) & (s.use < 0)
        if not g.any():
            continue
        if cfg['smooth']:
            resmooth(s, g, float(cfg['smooth']))
            out.append(f'm{i} recomputed at {cfg["smooth"]} degrees')
        elif (
            cfg['use'] in ('M_paint', *LIB_GLASS, 'M_gloss', 'M_carbon')
            and g.sum() > 400
            and (A[g] * flat[g]).sum() > 0.97 * A[g].sum()
        ):
            pr, _, _ = face_pairs(s.edges(np.where(g)[0]), s.isl[g])
            n = nf[g]
            bend = np.degrees(np.arccos(np.clip((n[pr[:, 0]] * n[pr[:, 1]]).sum(1), -1, 1))) if len(pr) else np.zeros(1)
            if 0.3 < np.median(bend) < 20:
                resmooth(s, g, 35.0)
                out.append(f'm{i} was faceted, smoothed again at 35 degrees')
    return out


def backs(c, sv):
    """Fix places where back faces are visible. Original materials that are kept become double-sided. Our own materials
    already are, but the inside of a painted panel should not be paint-colored, so it gets a layer of matte black.
    Returns (materials made double-sided, number of faces added).
    """
    s = c.s
    seen = sv.back_out + sv.back_in
    use = c.final_use()
    dbl = []
    for i, x in enumerate(c.mats):
        g = (s.mat == i) & (use == 0)
        if not x.double and g.any() and seen[g].sum() > 40:
            x.double = True
            dbl.append(f'm{i}')
    paint = np.isin(use, [i for i, n in enumerate(c.use_names) if n in ('M_paint', 'M_accent')]) & np.isin(
        s.part, [PID[p] for p in ('body', 'door_L', 'door_R')]
    )
    k = (seen >= 1) & paint
    # Grow outward by three rings to pick up small faces that were not sampled
    for _ in range(3 if k.any() else 0):
        v = np.zeros(len(s.P), bool)
        v[s.F[k]] = True
        k |= v[s.F].any(1) & paint
    ids = np.where(k)[0]
    if len(ids):
        n = s.N[ids]
        T = s.tri(ids) - n * 0.0015
        s.add(
            T[:, ::-1],
            -n[:, ::-1],
            s.UV[ids][:, ::-1],
            mat=s.mat[ids],
            use=c.use_id('M_black'),
            part=s.part[ids],
            obj=s.obj[ids],
        )
    return dbl, len(ids)


# ---------- Face reduction ----------
def plan(n, names, budget):
    """How many faces each group keeps. Small parts are left alone; paint and glass are reduced less."""
    n = np.asarray(n, float)
    if n.sum() <= budget:
        return n.astype(int)
    w = np.array([1.3 if x in ('M_paint', *LIB_GLASS) else 1.0 for x in names])
    w[n < 600] = 1e9
    lo, hi = 0.0, 1.0
    for _ in range(50):
        r = (lo + hi) / 2
        lo, hi = (r, hi) if np.minimum(n, n * w * r).sum() < budget else (lo, r)
    return np.minimum(n, n * w * lo).astype(int)


def weld_normals(T, N, deg=14.0):
    """Merge normals at the same point that face nearly the same way, so that vertices can be shared (much smaller files
    and no tiny shading seams)
    """
    w, _ = weld(T.reshape(-1, 3), 1e-6)
    n = N.reshape(-1, 3).copy()
    todo = np.ones(len(n), bool)
    k = w.max() + 1
    # Each pass: at every point, average the first remaining normal with those at a small angle to it
    for _ in range(4):
        i = np.where(todo)[0]
        if not len(i):
            break
        first = np.full(k, -1)
        first[w[i[::-1]]] = i[::-1]
        g = (n[i] * n[first[w[i]]]).sum(1) > np.cos(np.radians(deg))
        j = i[g]
        m = np.stack([np.bincount(w[j], n[j, a], k) for a in range(3)], 1)
        n[j] = unit(m[w[j]])
        todo[j] = False
    return n.reshape(N.shape)


def reduce(tri, nrm, uv, target):
    """Reduce faces with Blender's edge collapse, then take the normals back from the original surface. Returns the new
    (tri, nrm, uv).
    """
    import bpy
    from mathutils.bvhtree import BVHTree

    w, P = weld(tri.reshape(-1, 3), 2e-5)
    F = w.reshape(-1, 3)
    ok = (F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2])
    F, tri, nrm, uv = F[ok], tri[ok], nrm[ok], uv[ok]
    me = bpy.data.meshes.new('r')
    me.vertices.add(len(P))
    me.vertices.foreach_set('co', P.astype('f').ravel())
    me.loops.add(len(F) * 3)
    me.loops.foreach_set('vertex_index', F.astype('i').ravel())
    me.polygons.add(len(F))
    me.polygons.foreach_set('loop_start', np.arange(len(F), dtype='i') * 3)
    me.update(calc_edges=True)
    l = me.uv_layers.new(name='u')
    l.uv.foreach_set('vector', uv.reshape(-1, 2).astype('f').ravel())
    ob = bpy.data.objects.new('r', me)
    bpy.context.scene.collection.objects.link(ob)
    md = ob.modifiers.new('d', 'DECIMATE')
    md.ratio = min(1.0, target / len(F))
    md.use_collapse_triangulate = True
    e = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
    e.calc_loop_triangles()
    n = len(e.loop_triangles)
    vi, li = np.empty(n * 3, 'i'), np.empty(n * 3, 'i')
    e.loop_triangles.foreach_get('vertices', vi)
    e.loop_triangles.foreach_get('loops', li)
    co = np.empty(len(e.vertices) * 3, 'f')
    e.vertices.foreach_get('co', co)
    q = np.empty(len(e.loops) * 2, 'f')
    e.uv_layers[0].uv.foreach_get('vector', q)
    T = co.reshape(-1, 3)[vi].reshape(-1, 3, 3).astype(float)
    U = q.reshape(-1, 2)[li].reshape(-1, 3, 2).astype(float)
    bpy.data.objects.remove(ob)
    bpy.data.meshes.remove(me)
    fn = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    k = np.linalg.norm(fn, axis=1) > 1e-12
    T, U, fn = T[k], U[k], unit(fn[k])
    Q = (T * 0.94 + T.mean(1, keepdims=True) * 0.06).reshape(-1, 3)
    near = BVHTree.FromPolygons(P.tolist(), F.tolist()).find_nearest
    hit = np.array([near(p)[2] or 0 for p in Q.tolist()])
    A, B, C = (tri[hit, i] for i in range(3))
    v0, v1, v2 = B - A, C - A, Q - A
    d00, d01, d11, d20, d21 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1), (v2 * v0).sum(1), (v2 * v1).sum(1)
    dn = np.maximum(d00 * d11 - d01**2, 1e-24)
    b, g = np.clip((d11 * d20 - d01 * d21) / dn, 0, 1), np.clip((d00 * d21 - d01 * d20) / dn, 0, 1)
    N = unit(
        nrm[hit, 0] * np.clip(1 - b - g, 0, 1)[:, None] + nrm[hit, 1] * b[:, None] + nrm[hit, 2] * g[:, None]
    ).reshape(-1, 3, 3)
    bad = (N * fn[:, None]).sum(2) < 0.35
    N[bad] = np.repeat(fn[:, None], 3, 1)[bad]
    return T, weld_normals(T, N), U


# ---------- Where the steering wheel, screens and buttons go ----------
def steering_frame(c, m):
    """Steering wheel node: (center, rotation matrix). Local Y = the axis pointing at the driver, local X = the car's
    left.
    """
    v = m.get('steering') or {}
    t = np.radians(S.STEER_TILT)
    ctr = v.get('center') or (c.sw['center'] if c.sw else S.STEER)
    y = unit(np.asarray(v.get('axis') or (c.sw['axis'] if c.sw else (0, np.sin(t), -np.cos(t))), float))
    return np.asarray(ctr, float), frame(y if y[2] < 0 else -y)


class Look:
    """Look at the interior from the driver's position: where the visible surface near a contract position is and which
    way it faces
    """

    EYE = V(0.20, 0.92, 0)

    def __init__(l, s, sel):
        l.s, l.g, l.c = s, D.Scene(s, sel) if sel.any() else None, {}

    def cam(l, name, pos, at):
        if name not in l.c:
            l.c[name] = l.g.shoot(dict(pos=pos, at=at, fov=78), (1000, 800))
        return l.c[name]

    def at(l, p, cam, r=6):
        """Project contract point p into the image and take the surface within r px of it. Returns (point, normal) or
        None.
        """
        c, idx = cam
        q, z = c.project(np.asarray(p, float)[None])
        x, y = q[0].astype(int)
        if z[0] <= 0 or not (r <= x < c.w - r and r <= y < c.h - r):
            return None
        m = np.full(idx.shape, -1)
        m[y - r : y + r + 1, x - r : x + r + 1] = idx[y - r : y + r + 1, x - r : x + r + 1]
        _, _, f, h, _, d = D.hits(l.s, c, m)
        if len(h) < r:
            return None
        n = l.s.normals(f)
        n = n * np.where((n * d).sum(1, keepdims=True) > 0, -1, 1)
        k = np.argmin(np.linalg.norm(h - h.mean(0), axis=1))
        near = np.linalg.norm(h - h[k], axis=1) < 0.03
        return h[k], unit(n[near].mean(0))

    def close(l):
        l.g and l.g.close()


def place(c, m):
    """Place the controls and screens. Returns ({control: (position, rotation matrix, whether the original mesh
    exists)}, {screen: (size, center, tilt, yaw)}, notes, names of what is missing).
    """
    s = c.s
    P = lambda p: np.where(s.part == PID[p])[0]
    solid = np.isin(
        s.part,
        [
            i
            for i, p in enumerate(PLIST)
            if FILE[p] in ('dash', 'cabin') and not p.startswith(('steering', 'paddle', 'knob', 'screen', 'seat'))
        ],
    )
    look = Look(s, solid)
    keys, scr, notes, lost = {}, {}, [], []
    eye = look.EYE
    low = look.cam('low', eye, (0, 0.47, 0.34)) if look.g else None
    front = look.cam('front', eye, (0, 0.72, 0.75)) if look.g else None

    def facing(f, to):
        n, A = s.normals(f), s.area(f)
        d = unit(to - s.centers(f))
        k = (n * d).sum(1)
        g = np.abs(k) > 0.5
        return unit((n[g] * (A[g] * np.sign(k[g]))[:, None]).sum(0)) if g.any() else unit(to - s.centers(f).mean(0))

    for k, (at, tilt) in {**S.SPOTS, 'cover_start': S.HINGE}.items():
        f = P(k)
        cover = k == 'cover_start'
        tilt = -tilt if cover else tilt
        if len(f):
            R = frame(facing(f, eye))
            T = s.tri(f).reshape(-1, 3) @ R
            mid = (T.min(0) + T.max(0)) / 2
            if cover:
                mid = V(mid[0], T[:, 1].min(), T[:, 2].max())  # Hinge at the front edge, level with the bottom
            keys[k] = (R @ mid, R, True)
            continue
        h = look.at(at, front if at[2] > 0.6 else low) if look.g else None
        if h is not None and np.linalg.norm(h[0] - at) < 0.14:
            keys[k] = (h[0] + h[1] * 0.003, frame(h[1]), False)
        else:
            keys[k] = (V(*at), frame(tilted(tilt)), False)
            lost.append(k)
    for k, at in S.PEDALS.items():
        f = P(k)
        if len(f):
            T = s.tri(f).reshape(-1, 3)
            i = T[:, 1].argmin()
            keys[k] = (V(T[:, 0].mean(), T[i, 1], T[i, 2]), np.eye(3), True)
        else:
            keys[k] = (V(*at), np.eye(3), False)
    for sd, sg in (('L', 1), ('R', -1)):  # Inner door handles: seen from the opposite seat
        k = f'handle_in_{sd}'
        at = V(*S.OTHER[k])
        h = look.at(at, look.cam(k, (-0.25 * sg, 0.95, 0.15), at)) if look.g and not len(P(k)) else None
        keys[k] = (h[0] if h is not None and np.linalg.norm(h[0] - at) < 0.16 else at, None, False)
    for n, ((w, h), at, tilt) in S.SCREEN.items():
        cfg = (m.get('screens') or {}).get(n, 'auto')
        f = P(f'screen_{n}')
        if isinstance(cfg, dict):
            scr[n] = (
                tuple(cfg.get('size', (w, h))),
                np.asarray(cfg['center'], float),
                cfg.get('tilt', tilt),
                cfg.get('yaw', 0.0),
            )
            continue
        # Recognized screen: lay a plane over it in the same place, keeping the aspect ratio of our screen content
        if len(f):
            nn = facing(f, eye)
            T = s.tri(f)
            T = T[np.abs(s.normals(f) @ nn) > 0.8]
            tl, yaw = -np.arcsin(np.clip(nn[1], -1, 1)), np.arctan2(nn[0], -nn[2])
            yaw = 0.0 if abs(yaw) < 0.03 else yaw
            R = qmat(screen_quat(tl, yaw))
            if len(T):
                q = T.reshape(-1, 3) @ R
                lo, hi = q.min(0), q.max(0)
                sw, sh = hi[0] - lo[0], hi[1] - lo[1]
                if 0.04 < sw < 0.8 and 0.03 < sh < 0.5:
                    k = min(sw / w, sh / h)
                    fit = (sw, sh) if abs(np.log(sw / sh * h / w)) < 0.12 else (w * k, h * k)
                    scr[n] = (
                        fit,
                        R @ V((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, np.quantile(q[:, 2], 0.98) + 0.0012),
                        tl,
                        yaw,
                    )
                    if fit != (sw, sh):
                        notes.append(
                            f'{n} screen: was {sw * 100:.0f}×{sh * 100:.0f} cm, not the shape of our picture, so the picture is scaled to fit inside'
                        )
                    continue
        ctr, tl, ok = V(*at), tilt, False
        if front:  # Not recognized: fit a plane to the surface around the contract position and put the screen there
            cam, idx = front
            R = qmat(screen_quat(tl))
            gx, gy = np.meshgrid(np.linspace(-0.46, 0.46, 15) * w, np.linspace(-0.46, 0.46, 11) * h)
            q, _ = cam.project(ctr + gx.reshape(-1, 1) * R[:, 0] + gy.reshape(-1, 1) * R[:, 1])
            q = q.astype(int)
            q = q[(q[:, 0] >= 0) & (q[:, 0] < cam.w) & (q[:, 1] >= 0) & (q[:, 1] < cam.h)]
            mk = np.full(idx.shape, -1)
            mk[q[:, 1], q[:, 0]] = idx[q[:, 1], q[:, 0]]
            H = D.hits(s, cam, mk)[3]
            if len(H) > 60 and np.linalg.norm(np.median(H, 0) - ctr) < 0.16:
                nn = np.linalg.svd(H - H.mean(0))[2][2]
                nn = nn if nn @ (eye - ctr) > 0 else -nn
                t2 = -np.arcsin(np.clip(nn[1], -1, 1))
                tl = t2 if abs(t2 - tilt) < 0.35 and abs(nn[0]) < 0.3 else tilt
                q = H @ qmat(screen_quat(tl))
                a, b = np.quantile(q[:, 2], [0.03, 0.97])
                ctr = qmat(screen_quat(tl)) @ V(
                    (q[:, 0].min() + q[:, 0].max()) / 2, (q[:, 1].min() + q[:, 1].max()) / 2, b + 0.003
                )
                ok = True
                if b - a > 0.02:
                    notes.append(
                        f'{n} screen: the surface there is not flat (uneven by {(b - a) * 100:.0f} cm), the new screen floats in front of its highest point'
                    )
        scr[n] = ((w, h), ctr, tl, 0.0)
        notes.append(
            f'{n} screen: not recognized, a new one of the standard size is added'
            + (' on the surface of the dashboard' if ok else ' in the standard position')
        )
    look.close()
    return keys, scr, notes, lost


def fewer(jobs, c, limit):
    """When there are too many draw calls, merge the material with the smallest area into the one closest in color
    within the same part. Returns the number of merges.
    """
    s = c.s
    A = s.area()
    lib = O.lib_mats()
    n = 0

    def look(j):
        v = lib[j['mat']] if j['own'] else None
        x = None if j['own'] else c.mats[j['k']]
        return np.array(
            [
                *np.sqrt(np.clip(v[0] if j['own'] else x.mean(), 0, 1)),
                0.5 * (v[1] if j['own'] else x.metal),
                0.4 * (v[2] if j['own'] else x.rough),
                3.0 * (v[4] < 0.9 if j['own'] else G.is_glass(x)),
                2.0 * (v[5] > 0 if j['own'] else max(x.emit) > 0.05),
            ]
        )

    for j in jobs:
        j['a'], j['look'] = float(A[j['f']].sum()), look(j)
    while len(jobs) > limit:
        for j in sorted(jobs, key=lambda j: j['a'] * (30 if j['mat'].startswith('M_light') else 1)):
            to = [
                q
                for q in jobs
                if q is not j and q['node'] == j['node'] and (q['own'] or c.mats[q['k']].base_tex is None)
            ]
            if to:
                q = min(to, key=lambda q: np.linalg.norm(q['look'] - j['look']))
                q['f'] = np.concatenate([q['f'], j['f']])
                q['a'] += j['a']
                jobs.remove(j)
                n += 1
                break
        else:
            break
    return n


# ---------- Assembly ----------
def assemble(c, m, parts, out, log):
    """Write the GLBs with the contract's node tree. Returns (info for each file, notes, where the controls, screens and
    steering wheel ended up).
    """
    s = c.s
    use = c.final_use()
    cfg = m.get('output') or {}
    budget = {**check_glb.TRIS, **(cfg.get('budget') or {})}
    lic = c.info.get('license') or {}
    extras = {k: lic[k] for k in ('title', 'author', 'license', 'source') if lic.get(k)}
    info, names = {}, {}
    keys, scr, notes, lost = place(c, m) if {'dash', 'cabin'} & set(parts) else ({}, {}, [], [])
    sw_c, sw_R = steering_frame(c, m)
    piv = {
        q: np.asarray((m.get('doors') or {}).get('pivot', S.PIVOT['L']), float) * (sg, 1, 1)
        for q, sg in (('L', 1), ('R', -1))
    }
    O3 = np.zeros(3)
    # The original screen faces stay as a black backing plate
    use[np.isin(s.part, [PID[f'screen_{k}'] for k in S.SCREEN]) & (use > 0)] = c.use_id('M_int_gloss')

    def matname(i, inside):
        if (i, inside) not in names:
            b = re.sub(r'\W+', '_', c.mats[i].name).strip('_') or 'x'
            n = f'M_src_{"int_" if inside else ""}{b}'
            names[i, inside] = n + f'_{i}' if n in names.values() else n
        return names[i, inside]

    def middle(p):
        T = s.tri(s.part == PID[p]).reshape(-1, 3)
        return (T.min(0) + T.max(0)) / 2 if len(T) else None

    for file in parts:
        g = O.Glb()
        im = O.Images(cfg.get('texture_max', 2048))
        inside = file in ('dash', 'cabin')
        jobs = []
        pid = lambda p: np.where(s.part == PID[p])[0]

        def put(part, node, origin=O3, R=None, name=None):
            f0 = pid(part)
            u = use[f0]
            key = np.where(u > 0, u + 100000, s.mat[f0])
            for k in np.unique(key):
                own = k >= 100000
                jobs.append(
                    dict(
                        node=node,
                        f=f0[key == k],
                        o=origin,
                        R=R,
                        own=own,
                        k=int(k) - 100000 * own,
                        mat=c.use_names[k - 100000] if own else matname(int(k), inside),
                        part=name or part,
                    )
                )

        def spot(part, parent=None, off=O3, at=None):
            v = middle(part)
            v = v if v is not None else V(*S.OTHER[part]) if at is None else at
            k = g.node(part, parent, v - off)
            put(part, k, v)
            return k

        if file == 'exterior':
            put('body', g.node('body'))
            for q in 'LR':
                k = g.node(f'door_{q}', None, piv[q])
                put(f'door_{q}', k, piv[q])
                spot(f'handle_{q}', k, piv[q])
        elif file == 'wheels':
            for q in W4:
                C = c.wheels[q][0]
                h = g.node(f'hub_{q}', None, C)
                [put(f'{a}_{q}', g.node(f'{a}_{q}', h), C) for a in ('wheel', 'caliper')]
        elif file == 'details':
            put('wing', g.node('wing', None, S.WING), V(*S.WING))
            [spot(p) for p in ('mirror_L', 'mirror_R', 'exhaust', 'engine')]
            if len(pid('details')):
                put('details', g.node('details'))
        elif file == 'dash':
            put('dash', g.node('dash'))
            k = g.node('steering_wheel', None, sw_c, matq(sw_R))
            put('steering_wheel', k, sw_c, sw_R)
            for p, v in S.ON_WHEEL.items():
                ctr = middle(p)
                v = V(*v) if ctr is None else (ctr - sw_c) @ sw_R
                put(p, g.node(p, k, v), sw_c + sw_R @ v, sw_R)
            for p, (v, R, _) in keys.items():
                # The cover is on the local +Z side; turning the hinge by -1.9 flips it open
                if p == 'cover_start':
                    R = R @ np.diag([-1.0, 1, -1])
                    put(p, g.node(p, g.node('start_hinge', None, v, matq(R))), v, R)
                elif not p.startswith('handle'):
                    put(p, g.node(p, None, v, None if np.allclose(R, np.eye(3)) else matq(R)), v, R)
            for p, ((w, h), ctr, tl, yaw) in scr.items():
                q = g.node(f'screen_{p}', None, ctr, screen_quat(tl, yaw))
                T = np.array([(-w / 2, -h / 2, 0), (w / 2, -h / 2, 0), (w / 2, h / 2, 0), (-w / 2, h / 2, 0)], float)
                U = np.array([(0, 0), (1, 0), (1, 1), (0, 1)], float)
                ix = np.array([(0, 1, 2), (0, 2, 3)])
                g.mesh(
                    q,
                    T[ix],
                    np.broadcast_to(V(0, 0, 1), (2, 3, 3)),
                    U[ix],
                    g.material(f'M_screen_{p}', lambda: O.lib_material(f'M_screen_{p}')),
                    own=True,
                )
                if len(pid(f'screen_{p}')):
                    put(f'screen_{p}', g.node(f'screen_{p}_back'), name=f'screen_{p}_back')
        else:
            put('cabin', g.node('cabin'))
            [put(p, g.node(p)) for p in ('headliner', 'carpet')]
            spot('mirror_int')
            for q, sg in (('L', 1), ('R', -1)):
                o = V(S.SEAT_X * sg, 0, 0)
                put(f'seat_{q}', g.node(f'seat_{q}', None, o), o)
                k = g.node(f'doorcard_{q}', None, piv[q])
                put(f'doorcard_{q}', k, piv[q])
                spot(f'handle_in_{q}', k, piv[q], keys[f'handle_in_{q}'][0])
        merged = fewer(jobs, c, 84 - 3 * (file == 'dash'))
        merged and notes.append(
            f'{file} has too many materials, the {merged} smallest patches were merged into the material with the closest color (at most 90 draw calls per file)'
        )
        n0 = [len(j['f']) for j in jobs]
        keep = plan(n0, [j['mat'] for j in jobs], budget[file] * 0.985 - g.tris)
        red = 0
        for j, a, b in zip(jobs, n0, keep):
            tri, nrm, uv = s.tri(j['f']), s.N[j['f']], s.UV[j['f']]
            if b < a * 0.97:
                tri, nrm, uv = reduce(tri, nrm, uv, b)
                red += a - len(tri)
            if j['own']:
                uv = O.box_uv(tri)
            tri = tri - j['o']
            tri, nrm = (tri @ j['R'], nrm @ j['R']) if j['R'] is not None else (tri, nrm)
            mt = g.material(
                j['mat'],
                lambda: O.lib_material(j['mat']) if j['own'] else im.material(c.mats[j['k']], j['mat'], inside),
            )
            g.mesh(j['node'], tri, nrm, uv, mt, name=f'{j["part"]}_{j["mat"][2:]}')
        if not g.meshes:
            g.mesh(
                0,
                V(0, 0.2, 0) + np.array([[(0, 0, 0), (1e-3, 0, 0), (0, 0, 1e-3)]]),
                np.broadcast_to(V(0, 1, 0), (1, 3, 3)),
                np.zeros((1, 3, 2)),
                g.material('M_black', lambda: O.lib_material('M_black')),
                name='empty',
            )
        mb, k, _ = g.write(os.path.join(out, file + '.glb'), im, extras)
        info[file] = dict(
            tris=g.tris,
            before=int(sum(n0)),
            mb=round(mb / 1e6, 2),
            draws=len(g.meshes),
            textures=len(im.pool),
            texture_scale=k,
            materials=sorted(g.matkey),
        )
        notes += im.notes
        log(
            f'  {file}.glb: {g.tris} faces'
            + (f' ({red} removed)' if red else '')
            + f', {mb / 1e6:.2f} MB, draw calls {len(g.meshes)}, textures {len(im.pool)}'
            + (f' (the file would have been too big, textures scaled down to {k:.0%})' if k < 1 else '')
        )
    return (
        info,
        notes,
        dict(
            lost=lost,
            keys={k: np.round(v[0], 4).tolist() for k, v in keys.items()},
            screens={
                k: dict(
                    size=np.round(v[0], 4).tolist(),
                    center=np.round(v[1], 4).tolist(),
                    tilt=round(float(v[2]), 3),
                    yaw=round(float(v[3]), 3),
                )
                for k, v in scr.items()
            },
            steering=dict(
                center=np.round(sw_c, 4).tolist(),
                axis=np.round(sw_R[:, 1], 5).tolist(),
                found=bool(c.sw or m.get('steering')),
            ),
        ),
    )


# ---------- Main flow ----------
def wanted(o, m, log=print):
    """Which files to write"""
    want = [
        p.strip()
        for p in (o.parts.split(',') if o.parts else (m.get('output') or {}).get('parts', list(S.BUDGET)))
        if p.strip()
    ]
    bad = [p for p in want if p not in S.BUDGET]
    keep = [k for k in (o.keep or '').split(',') if k]
    if bad:
        raise SystemExit(f'--parts contains unknown names {bad}, choose from {list(S.BUDGET)}')
    if 'exterior' in want and 'details' not in want + keep:
        want.append('details')
        log(
            'The exterior is replaced, so the rear wing, side mirrors and exhaust are replaced too (details.glb). To keep your own, add --keep details'
        )
    want = [p for p in S.BUDGET if p in want and p not in keep]
    log('Parts to write: ' + ', '.join(want))
    return want


def run(o):
    m = ic_map.read(o.map)
    fix = ic_map.load_fix(getattr(o, 'fix', None))
    m = ic_map.deep(m, fix)
    rep = o.report or os.path.join(os.path.dirname(o.out.rstrip('/')), 'import_report')
    want = wanted(o, m)
    os.makedirs(rep, exist_ok=True)
    c = ic_core.prepare(o.file, os.path.join(rep, 'work'), m, o.inner, o.subsurf, o.hidden)
    if (m.get('source') or {}).get('sha1') not in (None, c.info['sha1']):
        print('Note: map.json was written for another file, the IDs may not match')
    return build(c, m, want, o.out, rep, o.interior or o.out, o.quick)[0]


def build(c, m, want, out, rep_dir, interior, quick=False, pictures=True, log=print):
    """Run the whole build. c: result of prepare; m: contents of map.json. Returns (exit code, report, finished
    scene).
    """
    [os.makedirs(d, exist_ok=True) for d in (out, rep_dir)]
    s = c.s
    cfg = m.get('output') or {}
    rep = dict(file=c.info['model'], parts=want, table=c.table)
    setup(c, m)
    ic_map.apply_rules(c, m.get('rules'), log)
    own_in = not {'dash', 'cabin'} & set(want)
    s.keep(
        ~np.isin(
            s.part,
            [
                PID[p]
                for p in PLIST
                if FILE[p] is None or FILE[p] not in want and (own_in or FILE[p] not in ('dash', 'cabin'))
            ],
        )
    )
    if own_in:  # Using our own interior: also remove source body faces that reach into the cabin space
        t = (s.part == PID['body']) & ~c.glass_faces() & G.cabin_volume(s.centers(), -0.015)
        s.keep(~t)
        rep['cleared'] = int(t.sum())
        t.any() and log(f'  Removed {int(t.sum())} body faces that reached into the cabin space')
    if 'exterior' in want:
        rep['doors'] = ic_doors.run(c, m.get('doors') or {}, log)
    rep['smooth'] = smooth_materials(c)
    [log('  Normals: ' + x) for x in rep['smooth']]
    if cfg.get('backing', True):
        inner = ic_check.own_interior(interior, log) if own_in else None
        full = ic_check.concat(s, inner) if inner is not None else s
        sv = G.Survey(full, c.mats, glass=np.r_[c.glass_faces(), np.zeros(len(full) - len(s), bool)], six=False)
        [setattr(sv, k, getattr(sv, k)[: len(s)]) for k in ('back_out', 'back_in')]
        sv.close()
        dbl, n = backs(c, sv)
        rep['backs'] = dict(double=dbl, black=n)
        if dbl or n:
            log(
                f'  Visible back faces: original materials set to double-sided: {len(dbl)}, black faces added behind the paint: {n}'
            )
    rep['clean'] = s.clean()
    rep['files'], notes, rep['nodes'] = assemble(c, m, want, out, log)
    rep['notes'] = notes = list(dict.fromkeys(notes))
    [log('  ' + x) for x in notes]
    if 'dash' in want and not rep['nodes']['steering']['found']:
        log(
            '  Note: no steering wheel found, its node is at the standard position and has no shape. Better not to replace the dashboard (--parts exterior,wheels)'
        )
    r, scene = ic_check.run(c, m, want, out, interior, rep_dir if pictures else None, quick, log)
    rep |= r
    rep['credits'] = ic_check.credits(c, m, out, want, log)
    json.dump(
        rep,
        open(os.path.join(rep_dir, 'build.json'), 'w'),
        ensure_ascii=False,
        indent=1,
        default=lambda v: v.tolist() if hasattr(v, 'tolist') else str(v),
    )
    log(f'  Report in {rep_dir}')
    return (1 if rep['failed'] else 0), rep, scene
