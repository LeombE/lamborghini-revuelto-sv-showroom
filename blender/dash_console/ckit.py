"""Extra geometry tools for the center tunnel (in addition to kit.py): faceted solids with rounded bevels, mirroring,
polylines with rounded corners, sweeps whose cross-section varies from point to point.
"""

import bmesh
from params import *


def mir(pts, faces):
    """Complete a half-written faceted solid by mirroring it in x. pts = {name: (x, y, z)}; mirrored points get '_'
    appended to their name. faces are written with names: faces that cross the centerline are written out in full (using
    names with '_'), faces on one side only get their counterpart added automatically.
    """
    P = dict(pts)
    P.update({k + '_': (-v[0], v[1], v[2]) for k, v in pts.items() if abs(v[0]) > 1e-9})
    out = []
    for f in faces:
        out.append(list(f))
        if not any(n.endswith('_') for n in f):
            out.append([n + '_' if abs(pts[n][0]) > 1e-9 else n for n in f][::-1])
    return P, out


def slab(P, faces, yb):
    """Pull a faceted sheet (faces written with names) down into a solid slab: flat bottom at y = yb, vertical walls
    added automatically around the outline and holes. Returns (points, faces).
    """
    names = sorted({n for f in faces for n in f})
    idx = {n: i for i, n in enumerate(names)}
    N = len(names)
    v = [P[n] for n in names] + [(P[n][0], yb, P[n][2]) for n in names]
    F = [[idx[n] for n in f] for f in faces]
    cnt = {}
    for f in F:
        for a, b in zip(f, f[1:] + f[:1]):
            cnt[(a, b)] = 1
    out = list(F) + [[i + N for i in f[::-1]] for f in F]
    for a, b in cnt:
        if (b, a) not in cnt:
            out.append([b, a, a + N, b + N])
    return v, out


def solid(par, mat, verts, faces, F=None, bevel=0.0, segs=3, ang=14, tri_ngon=True, hint=None):
    """Faceted solid: unify the normals, then round every edge whose face angle exceeds ang degrees (bevel = width) and
    pass the result to kit.emit
    """
    bm = bmesh.new()
    vs = [bm.verts.new(tuple(map(float, q))) for q in verts]
    for f in faces:
        try:
            bm.faces.new([vs[i] for i in f])
        except ValueError:
            pass
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if bevel > 0:
        ed = [e for e in bm.edges if len(e.link_faces) == 2 and e.calc_face_angle(0) > radians(ang)]
        if ed:
            bmesh.ops.bevel(
                bm,
                geom=ed,
                offset=bevel,
                offset_type='OFFSET',
                segments=segs,
                profile=0.5,
                affect='EDGES',
                clamp_overlap=True,
            )
    if tri_ngon:
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    bm.verts.index_update()
    v = [tuple(q.co) for q in bm.verts]
    f = [tuple(q.index for q in fc.verts) for fc in bm.faces]
    bm.free()
    emit(par, mat, v, f, F, hint)


def hull_prism(o_bot, o_top, y0, y1):
    """Join a bottom and a top outline (x,z) with the same number of points into a frustum; y0 / y1 can be one number or
    one per point. Returns (points, faces).
    """
    n = len(o_bot)
    y0 = np.broadcast_to(y0, n)
    y1 = np.broadcast_to(y1, n)
    v = [(p[0], y, p[1]) for p, y in zip(o_bot, y0)] + [(p[0], y, p[1]) for p, y in zip(o_top, y1)]
    return v, [list(range(n))[::-1], list(range(n, 2 * n))] + [
        [i, (i + 1) % n, n + (i + 1) % n, n + i] for i in range(n)
    ]


def bar(stations):
    """Flat bar following a polyline: stations = [(x, y, z, width, height)], one rectangular cross-section per station
    (width along x, height along y). Returns (points, faces).
    """
    v = []
    f = []
    m = len(stations)
    for x, y, z, w, h in stations:
        v += [
            (x - w / 2, y - h / 2, z),
            (x + w / 2, y - h / 2, z),
            (x + w / 2, y + h / 2, z),
            (x - w / 2, y + h / 2, z),
        ]
    for i in range(m - 1):
        f += [[4 * i + k, 4 * i + (k + 1) % 4, 4 * i + 4 + (k + 1) % 4, 4 * i + 4 + k] for k in range(4)]
    return v, f + [[0, 1, 2, 3], [4 * m - 1, 4 * m - 2, 4 * m - 3, 4 * m - 4]]


def round_path(pts, r, segs=4):
    """Open polyline with rounded corners"""
    p = np.asarray(pts, float)
    out = [p[0]]
    for i in range(1, len(p) - 1):
        a, b, c = p[i - 1], p[i], p[i + 1]
        d = min(r, 0.45 * np.linalg.norm(a - b), 0.45 * np.linalg.norm(c - b))
        p1, p2 = b + unit(a - b) * d, b + unit(c - b) * d
        for k in range(segs + 1):
            t = k / segs
            out.append((1 - t) ** 2 * p1 + 2 * t * (1 - t) * b + t * t * p2)
    out.append(p[-1])
    return np.array(out)


def berm(par, mat, path, secf, up=(0, 1, 0), closed=False):
    """Sweep a "berm" along a horizontal path. secf(i, point, outward direction) returns the cross-section at that
    point, [(s outward, n up)], with the same number of points everywhere.
    """
    p = np.asarray(path, float)
    m = len(p)
    rows = []
    up = V(*up)
    for i in range(m):
        t = unit((p[(i + 1) % m] if closed or i < m - 1 else p[i]) - (p[i - 1] if closed or i > 0 else p[i]))
        s = unit(np.cross(t, up))
        rows.append([p[i] + q[0] * s + q[1] * up for q in secf(i, p[i], s)])
    loft(par, mat, rows, ring_closed=False, loop=closed, hint=(0, 1, 0))


def blade(stations, sgn=1):
    """Flat blade along a polyline: stations = [(x, y, z, width, thickness, roll angle)]; the rectangular cross-section
    rolls about the fore-aft axis (outer edge lower). sgn = -1: mirrored blade. Returns (points, faces).
    """
    v = []
    f = []
    m = len(stations)
    for x, y, z, w, h, a in stations:
        for u, t in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)):
            v.append((sgn * (x + u * cos(a) + t * sin(a)), y - u * sin(a) + t * cos(a), z))
    for i in range(m - 1):
        f += [[4 * i + k, 4 * i + (k + 1) % 4, 4 * i + 4 + (k + 1) % 4, 4 * i + 4 + k] for k in range(4)]
    return v, f + [[0, 1, 2, 3], [4 * m - 1, 4 * m - 2, 4 * m - 3, 4 * m - 4]]
