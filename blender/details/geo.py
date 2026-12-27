"""Small geometry tools for the detail parts: mesh accumulator, lofts, tubes, boxes, stroke lettering, polygon patches.
All coordinates are web coordinates (x left, y up, z forward), in meters.
"""

import bpy, bmesh, math
from mathutils import Vector
from mathutils.geometry import tessellate_polygon
import common as C

V3 = lambda p: Vector(p)


def lerp(a, b, t):
    return a + (b - a) * t


def clamp(t, a=0.0, b=1.0):
    return max(a, min(b, t))


def smooth(a, b, x):
    t = clamp((x - a) / (b - a))
    return t * t * (3 - 2 * t)


class Builder:
    """Collects many small parts into one multi-material mesh, so each material under a node costs only one draw call.
    Every part is a closed solid; at the end all normals are recalculated to face outward, so no face is flipped.
    """

    def __init__(s):
        s.v, s.f, s.m, s.fixed = [], [], [], []

    def add(s, verts, faces, mat, fixed=False):
        """fixed=True: outward() has already set the face orientation, so skip the automatic recalculation (which is
        unreliable for thin patches)
        """
        o = len(s.v)
        s.v += [tuple(p) for p in verts]
        for i, fc in enumerate(faces):
            fc = tuple(dict.fromkeys(o + k for k in fc))  # Drop repeated points (cells collapsed into triangles)
            if len(fc) < 3:
                continue
            s.f.append(fc)
            s.m.append(mat if isinstance(mat, str) else mat[i])
            s.fixed.append(fixed)

    def build(s, name, parent, origin=(0, 0, 0), angle=35):
        mats = sorted(set(s.m))
        o3 = V3(origin)
        me = bpy.data.meshes.new(name)
        me.from_pydata([C.B(V3(p) - o3) for p in s.v], [], s.f)
        for m in mats:
            me.materials.append(C.mat(m))
        me.polygons.foreach_set('material_index', [mats.index(m) for m in s.m])
        me.update()
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.faces.ensure_lookup_table()
        bmesh.ops.recalc_face_normals(bm, faces=[f for f, fx in zip(bm.faces, s.fixed) if not fx])
        bm.to_mesh(me)
        bm.free()
        o = bpy.data.objects.new(name, me)
        C.link(o, parent)
        C.sharp(o, angle)
        return o


def outward(verts, faces):
    """Closed solid with consistent winding: check the signed volume and flip the whole solid if it faces inward"""
    # Use one of the solid's own points as the origin and double precision, so rounding errors cannot flip thin sheets
    o = verts[faces[0][0]]
    P = [(float(p[0]) - o[0], float(p[1]) - o[1], float(p[2]) - o[2]) for p in verts]
    vol = 0.0
    for f in faces:
        a = P[f[0]]
        for k in range(1, len(f) - 1):
            b, c = P[f[k]], P[f[k + 1]]
            vol += (
                a[0] * (b[1] * c[2] - b[2] * c[1])
                + a[1] * (b[2] * c[0] - b[0] * c[2])
                + a[2] * (b[0] * c[1] - b[1] * c[0])
            )
    return verts, ([tuple(reversed(f)) for f in faces] if vol < 0 else faces)


def loft(rings, caps=(True, True), mats=None, cap_mats=None, default='M_black'):
    """Join a series of closed rings with equal point counts into a tubular solid. mats: material of each segment (or a
    function (segment, edge)->material); cap_mats: materials of the two end caps.
    """
    n = len(rings[0])
    verts = [p for r in rings for p in r]
    faces = []
    fm = []
    for k in range(len(rings) - 1):
        for i in range(n):
            j = (i + 1) % n
            faces.append((k * n + i, k * n + j, (k + 1) * n + j, (k + 1) * n + i))
            m = mats(k, i) if callable(mats) else (mats[k] if mats else default)
            fm.append(m)
    cm = cap_mats or (default, default)
    if caps[0]:
        faces.append(tuple(range(n)))
        fm.append(cm[0])
    if caps[1]:
        faces.append(tuple((len(rings) - 1) * n + i for i in range(n)))
        fm.append(cm[1])
    return verts, faces, fm


def frames(path):
    """Parallel transport frames along a polyline; returns [(point, normal1, normal2)]"""
    P = [V3(p) for p in path]
    out = []
    t0 = (P[1] - P[0]).normalized()
    a = V3((0, 1, 0)) if abs(t0.y) < 0.9 else V3((1, 0, 0))
    n1 = (a - t0 * a.dot(t0)).normalized()
    for i, p in enumerate(P):
        t = (P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]).normalized()
        n1 = (n1 - t * n1.dot(t)).normalized()
        out.append((p, n1.copy(), t.cross(n1)))
    return out


def tube_rings(path, r, n=10, sx=1.0, sy=1.0):
    rs = r if isinstance(r, (list, tuple)) else [r] * len(path)
    return [
        [p + (a * math.cos(2 * math.pi * i / n) * sx + b * math.sin(2 * math.pi * i / n) * sy) * rr for i in range(n)]
        for (p, a, b), rr in zip(frames(path), rs)
    ]


def tube(path, r, n=10, mat='M_black', **kw):
    v, f, m = loft(tube_rings(path, r, n, **kw), default=mat)
    return v, f, m


def bezier(p0, p1, p2, n=6):
    p0, p1, p2 = V3(p0), V3(p1), V3(p2)
    return [p0 * (1 - t) ** 2 + p1 * 2 * t * (1 - t) + p2 * t * t for t in [i / n for i in range(n + 1)]]


def box(c, size, mat='M_black', ax=None):
    """Box. ax: three axis vectors (world axes by default)."""
    ax = [V3(a).normalized() for a in ax] if ax else [V3((1, 0, 0)), V3((0, 1, 0)), V3((0, 0, 1))]
    c = V3(c)
    v = [
        c + ax[0] * (sx * size[0] / 2) + ax[1] * (sy * size[1] / 2) + ax[2] * (sz * size[2] / 2)
        for sz in (-1, 1)
        for sy in (-1, 1)
        for sx in (-1, 1)
    ]
    f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    return v, f, [mat] * 6


def frame_solid(outer_a, inner_a, outer_b, inner_b, mat):
    """Plate with a hole: faces a and b each have an outer and an inner ring (same number of points)"""
    n = len(outer_a)
    v = list(outer_a) + list(inner_a) + list(outer_b) + list(inner_b)
    f = []
    for i in range(n):
        j = (i + 1) % n
        f += [
            (i, j, n + j, n + i),
            (2 * n + i, 3 * n + i, 3 * n + j, 2 * n + j),
            (i, 2 * n + i, 2 * n + j, j),
            (n + i, n + j, 3 * n + j, 3 * n + i),
        ]
    return v, f, [mat] * len(f)


# ---------- Stroke lettering ----------
# A custom geometric font, letter width 0.7, letter height 1
_o = [(0.14, 0), (0.56, 0), (0.7, 0.16), (0.7, 0.84), (0.56, 1), (0.14, 1), (0, 0.84), (0, 0.16)]
GLYPH = {
    'R': [[(0, 0), (0, 1), (0.56, 1), (0.7, 0.86), (0.7, 0.62), (0.56, 0.48), (0, 0.48)], [(0.36, 0.48), (0.7, 0)]],
    'E': [[(0.7, 1), (0, 1), (0, 0), (0.7, 0)], [(0, 0.5), (0.56, 0.5)]],
    'V': [[(0, 1), (0.35, 0), (0.7, 1)]],
    'U': [[(0, 1), (0, 0.16), (0.14, 0), (0.56, 0), (0.7, 0.16), (0.7, 1)]],
    'L': [[(0, 1), (0, 0), (0.62, 0)]],
    'T': [[(0.02, 1), (0.68, 1)], [(0.35, 1), (0.35, 0)]],
    'O': [_o + [_o[0]]],
    'S': [
        [
            (0.7, 0.84),
            (0.56, 1),
            (0.14, 1),
            (0, 0.84),
            (0, 0.64),
            (0.14, 0.5),
            (0.56, 0.5),
            (0.7, 0.36),
            (0.7, 0.16),
            (0.56, 0),
            (0.14, 0),
            (0, 0.16),
        ]
    ],
    '1': [[(0.12, 0.78), (0.4, 1), (0.4, 0)]],
    '2': [[(0, 0.84), (0.14, 1), (0.56, 1), (0.7, 0.84), (0.7, 0.6), (0, 0), (0.7, 0)]],
    ' ': [],
}


def stroke_solid(pts, w, place, h, b=0.0, maxseg=None):
    """One polyline stroke -> a solid with thickness. place(u, v, height) maps plane coordinates into 3D. A stroke whose
    first and last points are the same is closed.
    """
    P = [Vector(p) for p in pts]
    closed = (P[0] - P[-1]).length < 1e-9
    if closed:
        P = P[:-1]
    if maxseg:  # Subdivide long segments, or they cannot follow a curved surface
        Q = []
        m = len(P)
        for i in range(m if closed else m - 1):
            a, c = P[i], P[(i + 1) % m]
            k = max(1, math.ceil((c - a).length / maxseg))
            Q += [a.lerp(c, t / k) for t in range(k)]
        if not closed:
            Q.append(P[-1])
        P = Q
    n = len(P)
    L, R = [], []
    for i in range(n):
        d0 = (P[i] - P[i - 1]) if (closed or i > 0) else None
        d1 = (P[(i + 1) % n] - P[i]) if (closed or i < n - 1) else None
        if d0 is not None and d0.length < 1e-9:
            d0 = None
        if d1 is not None and d1.length < 1e-9:
            d1 = None
        d0 = d0.normalized() if d0 is not None else d1.normalized()
        d1 = d1.normalized() if d1 is not None else d0
        n0, n1 = Vector((-d0.y, d0.x)), Vector((-d1.y, d1.x))
        mdir = n0 + n1
        mdir = mdir.normalized() if mdir.length > 1e-6 else n0
        k = min(1 / max(mdir.dot(n0), 0.2), 2.2) * w / 2
        L.append(P[i] + mdir * k)
        R.append(P[i] - mdir * k)
    v = []
    for i in range(n):
        v += [place(L[i].x, L[i].y, -b), place(R[i].x, R[i].y, -b), place(L[i].x, L[i].y, h), place(R[i].x, R[i].y, h)]
    f = []
    for i in range(n if closed else n - 1):
        a, c = 4 * i, 4 * ((i + 1) % n)
        f += [(a + 2, a + 3, c + 3, c + 2), (a, c, c + 1, a + 1), (a, a + 2, c + 2, c), (a + 1, c + 1, c + 3, a + 3)]
    if not closed:
        f += [(0, 1, 3, 2), (4 * n - 4, 4 * n - 2, 4 * n - 1, 4 * n - 3)]
    return outward(v, f)


def text_width(s, height, gap=0.24):
    return sum(0.45 if ch == ' ' else 0.7 + gap - (0.13 if ch == 'L' else 0) for ch in s) * height - gap * height


def text_solid(s, height, place, h, b=0.0, stroke=0.15, slant=0.0, gap=0.24, maxseg=None, u0=None):
    """One line of text, centered on u=0 by default; v=0 is the middle of the letters. Returns (points, faces)."""
    u = -text_width(s, height, gap) / 2 if u0 is None else u0
    V, F = [], []
    for ch in s:
        for st in GLYPH[ch]:
            pts = [(u + (x + slant * (y - 0.5)) * height, (y - 0.5) * height) for x, y in st]
            v, f = stroke_solid(pts, stroke * height, place, h, b, maxseg)
            o = len(V)
            V += v
            F += [tuple(o + k for k in fc) for fc in f]
        # L is empty at the upper right, so the next letter moves a little closer
        u += (0.45 if ch == ' ' else 0.7 + gap - (0.13 if ch == 'L' else 0)) * height
    return V, F


def poly_solid(outline, place, h, b=0.0, max_edge=None):
    """Any polygon (concave allowed) -> solid patch. max_edge: subdivide the triangles until every edge is within this
    length, for patches on curved surfaces.
    """
    bm = bmesh.new()
    vs = [bm.verts.new((x, y, 0)) for x, y in outline]
    # Ear clipping for concave polygons; works with either winding
    for t in tessellate_polygon([[Vector((x, y, 0)) for x, y in outline]]):
        bm.faces.new([vs[i] for i in t])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    if max_edge:
        for _ in range(8):
            long = [e for e in bm.edges if e.calc_length() > max_edge]
            if not long:
                break
            bmesh.ops.subdivide_edges(bm, edges=long, cuts=1)
            bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.verts.index_update()
    n = len(bm.verts)
    P = [(v.co.x, v.co.y) for v in bm.verts]
    V = [place(x, y, h) for x, y in P] + [place(x, y, -b) for x, y in P]
    F = []
    for f in bm.faces:
        i = [v.index for v in f.verts]
        F += [tuple(i), tuple(n + k for k in reversed(i))]
    for e in bm.edges:
        if len(e.link_faces) == 1:  # Add side walls along the boundary, with winding that matches the top face
            l = e.link_loops[0]
            a, c = l.vert.index, l.link_loop_next.vert.index
            F.append((c, a, n + a, n + c))
    bm.free()
    return outward(V, F)
