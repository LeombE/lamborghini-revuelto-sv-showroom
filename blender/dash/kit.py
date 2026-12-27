"""Geometry tools for dash.py: vertices are computed directly with numpy, collected by "parent node + material", and
turned into meshes in one go at the end.
All coordinates are web coordinates (x left, y up, z forward). A local frame is F = (origin, R); the columns of R are
the local x / y / z axes.
Convention: local y = surface normal (outward), z = "up" within the surface, x = y × z (right-handed), so x points to
the viewer's left when seen from outside.
"""

import bpy, bmesh, math, os, sys, numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import common as cm
from mathutils import Matrix, Vector
from mathutils.geometry import tessellate_polygon

CM = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float)  # Web -> Blender coordinate transform
PARTS, NODES = {}, {'': None}
# Offset of everything under the root node (hard points v2: the whole cabin group moves up and forward)
OFF = np.zeros(3)
SC = {}  # Scale of all geometry under a given node (the steering wheel is enlarged to the new radius)
I3 = np.eye(3)


def V(*a):
    return np.array(a, float)


def unit(v):
    v = np.asarray(v, float)
    n = np.linalg.norm(v)
    return v / n if n > 1e-12 else v


def lerp(a, b, t):
    return a + (b - a) * t


def sstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def frame(o, ey, ez_hint=(0, 0, 1)):
    """Build a local frame from the origin, the normal and the approximate in-plane "up" direction"""
    ey = unit(ey)
    ex = unit(np.cross(ey, ez_hint))
    ez = np.cross(ex, ey)
    return (V(*o), np.stack([ex, ey, ez], 1))


def fpt(F, p):
    return F[0] + F[1] @ V(*p)


def sub(F, o, R=None):
    return (fpt(F, o), F[1] @ (I3 if R is None else R))


def rot(axis, a):
    c, s = math.cos(a), math.sin(a)
    return {
        'x': V([1, 0, 0], [0, c, -s], [0, s, c]),
        'y': V([c, 0, s], [0, 1, 0], [-s, 0, c]),
        'z': V([c, -s, 0], [s, c, 0], [0, 0, 1]),
    }[axis]


def node(name, pos, R=None, parent=''):
    """Empty node (pivot). pos and R are relative to the parent node."""
    pos = V(*pos) * SC.get(parent, 1) + (OFF if parent == '' else 0)
    if parent in SC:
        SC[name] = SC[parent]
    e = cm.empty(name, pos, NODES[parent])
    if R is not None:
        e.rotation_quaternion = Matrix(CM @ np.asarray(R, float) @ CM.T).to_quaternion()
    NODES[name] = e
    return name


def emit(par, mat, verts, faces, F=None, hint=None):
    """Hand a piece of geometry to the collector. Closed solids are oriented outward automatically from their volume;
    open patches use hint (approximate normal direction) to decide which side is the front.
    """
    v = np.asarray(verts, float).reshape(-1, 3)
    if F is not None:
        v = F[0] + v @ F[1].T
    v = v * SC.get(par, 1) + (OFF if par == '' else 0)
    if isinstance(faces, dict):
        groups = faces
    else:
        groups = {mat: faces}
    allf = [f for g in groups.values() for f in g]
    if not allf:
        return
    if hint is None:
        c = v.mean(0)
        vol = 0.0
        for f in allf:
            for k in range(1, len(f) - 1):
                vol += np.dot(v[f[0]] - c, np.cross(v[f[k]] - c, v[f[k + 1]] - c))
        flip = vol < 0
    else:
        n = np.zeros(3)
        for f in allf:
            for k in range(1, len(f) - 1):
                n += np.cross(v[f[k]] - v[f[0]], v[f[k + 1]] - v[f[0]])
        flip = np.dot(n, hint if F is None else F[1] @ V(*hint)) < 0
    for m, fs in groups.items():
        if not fs:
            continue
        d = PARTS.setdefault((par, m), {'v': [], 'f': []})
        used = sorted({i for f in fs for i in f})
        idx = {i: k + len(d['v']) for k, i in enumerate(used)}
        d['v'].extend(v[used].tolist())
        d['f'].extend([tuple(idx[i] for i in (f[::-1] if flip else f)) for f in fs])


def build(angle=38):
    """Turn the collected geometry into meshes: one mesh per (parent node, material)"""
    out = []
    for (par, m), d in PARTS.items():
        if m not in cm.MATS and not bpy.data.materials.get(m):
            raise ValueError(m)
        o = cm.mesh(f'{par or "dash"}_{m[2:]}', d['v'], d['f'], m, NODES[par])
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=2e-5)
        bm.to_mesh(o.data)
        bm.free()
        cm.sharp(o, angle)
        out.append(o)
    return out


# ---------- Curves / outlines ----------
def cr(pts, n=4, closed=False):
    """Refine with a Catmull-Rom spline: n steps per segment, passing through every control point"""
    p = np.asarray(pts, float)
    m = len(p)
    out = []
    if n <= 1:
        return p.copy()
    g = (lambda i: p[i % m]) if closed else (lambda i: p[min(max(i, 0), m - 1)])
    for i in range(m if closed else m - 1):
        a, b, c, d = g(i - 1), g(i), g(i + 1), g(i + 2)
        for k in range(n):
            t = k / n
            out.append(
                0.5 * ((2 * b) + (-a + c) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (-a + 3 * b - 3 * c + d) * t**3)
            )
    if not closed:
        out.append(p[-1])
    return np.array(out)


def resample(p, n, closed=False):
    """Resample to n points evenly spaced by arc length"""
    p = np.asarray(p, float)
    q = np.vstack([p, p[:1]]) if closed else p
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]
    t = np.linspace(0, s[-1], n, endpoint=not closed)
    return np.stack([np.interp(t, s, q[:, k]) for k in range(q.shape[1])], 1)


def round_poly(pts, r, segs=3):
    """Round the corners of a polygon. r can be one number or one number per vertex."""
    p = np.asarray(pts, float)
    m = len(p)
    rr = np.full(m, r, float) if np.isscalar(r) else np.asarray(r, float)
    out = []
    for i in range(m):
        a, b, c = p[i - 1], p[i], p[(i + 1) % m]
        d = min(rr[i], 0.45 * np.linalg.norm(a - b), 0.45 * np.linalg.norm(c - b))
        if d <= 1e-9:
            out.append(b)
            continue
        p1, p2 = b + unit(a - b) * d, b + unit(c - b) * d
        for k in range(segs + 1):
            t = k / segs
            out.append((1 - t) ** 2 * p1 + 2 * t * (1 - t) * b + t * t * p2)
    return np.array(out)


def inset(p, d):
    """Move a 2D outline inward by d (negative = outward)"""
    p = np.asarray(p, float)
    m = len(p)
    area = 0.5 * np.sum(p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1])
    sg = 1 if area > 0 else -1
    out = np.empty_like(p)
    for i in range(m):
        e1, e2 = unit(p[i] - p[i - 1]), unit(p[(i + 1) % m] - p[i])
        n1, n2 = sg * V(-e1[1], e1[0]), sg * V(-e2[1], e2[0])
        mm = unit(n1 + n2)
        out[i] = p[i] + mm * d / max(np.dot(mm, n1), 0.35)
    return out


def hexo(a, b, c1, c2, k=0.8):
    """Lamborghini-style flat hexagon: long top edge, chamfered shoulders, slightly narrower bottom edge. a and b are
    the half-width and half-height.
    """
    return V([-a + c1, b], [a - c1, b], [a, b - c1 * k], [a - c2, -b], [-a + c2, -b], [-a, b - c1 * k])


def rect(w, h, cx=0, cz=0):
    return V([cx - w / 2, cz + h / 2], [cx + w / 2, cz + h / 2], [cx + w / 2, cz - h / 2], [cx - w / 2, cz - h / 2])


def ngon(r, n, a0=0.0):
    return np.array(
        [[r * math.cos(a0 + 2 * math.pi * k / n), r * math.sin(a0 + 2 * math.pi * k / n)] for k in range(n)]
    )


def o3(o2, y):
    """Place a 2D outline (x,z) at local height y"""
    o2 = np.asarray(o2, float)
    yy = np.full(len(o2), y) if np.isscalar(y) else np.asarray(y, float)
    return np.stack([o2[:, 0], yy, o2[:, 1]], 1)


# ---------- Primitives ----------
def cap(ring, rev=False):
    """Fill a ring with triangles; the winding follows the order of the ring (rev=True reverses it)"""
    r = np.asarray(ring, float)
    nw = np.sum(np.cross(r, np.roll(r, -1, 0)), 0)
    out = []
    for t in tessellate_polygon([[Vector(q) for q in r]]):
        t = tuple(t)
        if (np.dot(np.cross(r[t[1]] - r[t[0]], r[t[2]] - r[t[0]]), nw) < 0) != rev:
            t = t[::-1]
        out.append(t)
    return out


def loft(par, mats, rings, caps=(None, None), ring_closed=True, loop=False, F=None, hint=None, seg_mat=None):
    """Join a series of cross-section rings into a surface. mats: one material name, or one per pair of neighboring
    rings; seg_mat(i, j) can set the material cell by cell; caps: materials of the two end caps (None = open).
    """
    R = [np.asarray(r, float) for r in rings]
    N = len(R[0])
    M = len(R)
    v = np.vstack(R)
    g = {}
    for i in range(M if loop else M - 1):
        m0 = mats if isinstance(mats, str) else mats[i]
        for j in range(N if ring_closed else N - 1):
            a, b = i * N + j, i * N + (j + 1) % N
            c, d = ((i + 1) % M) * N + (j + 1) % N, ((i + 1) % M) * N + j
            g.setdefault(seg_mat(i, j) if seg_mat else m0, []).append((a, b, c, d))
    for k, (cm_, i) in enumerate(zip(caps, (0, M - 1))):
        if cm_:
            g.setdefault(cm_, []).extend([tuple(i * N + t for t in tri) for tri in cap(R[i], k == 0)])
    emit(par, None, v, g, F, hint)


def prism(par, mat, outline, y0, y1, F=None, bevel=0.0, segs=2, top=None, bottom=True):
    """Extrude outline (x,z) along local y from y0 to y1, top edge rounded. top: separate material for the top face."""
    o = np.asarray(outline, float)
    rings = [o3(o, y0)]
    mats = []
    if bevel > 0:
        for k in range(segs + 1):
            a = k / segs * math.pi / 2
            rings.append(o3(inset(o, bevel * (1 - math.cos(a))), y1 - bevel + bevel * math.sin(a)))
            mats.append(mat)
    else:
        rings.append(o3(o, y1))
        mats.append(mat)
    loft(par, mats, rings, caps=(mat if bottom else None, top or mat), F=F, hint=None if bottom else (0, 1, 0))


def box(par, mat, c, size, F=None, bevel=0.0, r=0.0, top=None):
    """Block with center c and size (x, y, z); r = corner radius in plan view, bevel = rounding of the top edge"""
    o = rect(size[0], size[2])
    o = round_poly(o, r, 3) if r else o
    prism(par, mat, o + V(c[0], c[2]), c[1] - size[1] / 2, c[1] + size[1] / 2, F, bevel, top=top)


def _frames(p, closed=False, up=None):
    p = np.asarray(p, float)
    m = len(p)
    T = np.array(
        [
            unit((p[(i + 1) % m] if closed or i < m - 1 else p[i]) - (p[i - 1] if closed or i > 0 else p[i]))
            for i in range(m)
        ]
    )
    n = unit(np.cross(T[0], up if up is not None else (V(0, 1, 0) if abs(T[0][1]) < 0.9 else V(1, 0, 0))))
    N = []
    for i in range(m):
        if up is not None and i:
            n = np.cross(T[i], up)
        n = unit(n - T[i] * np.dot(n, T[i]))
        N.append(n)
    N = np.array(N)
    return T, N, np.cross(T, N)


def tube(par, mat, path, r, n=8, closed=False, F=None, caps=True, up=None):
    """Round tube. r can be one number or one per point."""
    p = np.asarray(path, float)
    T, N, Bn = _frames(p, closed, up)
    rr = np.full(len(p), r) if np.isscalar(r) else np.asarray(r)
    rings = [
        [
            p[i] + rr[i] * (math.cos(a) * N[i] + math.sin(a) * Bn[i])
            for a in np.linspace(0, 2 * math.pi, n, endpoint=False)
        ]
        for i in range(len(p))
    ]
    loft(par, mat, rings, caps=(None, None) if closed or not caps else (mat, mat), loop=closed, F=F)


def sweep(par, mat, path, side, section, F=None, caps=True, scale=None, closed=False):
    """Sweep a 2D cross-section (s, n) along a path. side = approximate direction of the section's s axis (one vector,
    or one per point).
    """
    p = np.asarray(path, float)
    m = len(p)
    S = np.tile(V(*side), (m, 1)) if np.ndim(side) == 1 else np.asarray(side, float)
    sec = np.asarray(section, float)
    rings = []
    for i in range(m):
        t = unit((p[(i + 1) % m] if closed or i < m - 1 else p[i]) - (p[i - 1] if closed or i > 0 else p[i]))
        s = unit(S[i] - t * np.dot(S[i], t))
        nn = np.cross(t, s)
        k = 1 if scale is None else scale[i]
        rings.append([p[i] + k * (q[0] * s + q[1] * nn) for q in sec])
    loft(par, mat, rings, caps=(None, None) if closed or not caps else (mat, mat), loop=closed, F=F)


def lathe(par, mats, prof, n=24, F=None, lobes=0, amp=0.0, knurl=None, cap_top=None, cap_bot=None):
    """Revolve around the local y axis: prof = [(radius, y)]. lobes/amp: knurling (the radius rises and falls with the
    angle), knurl = which cross-sections get it.
    """
    rings = []
    for i, (r, y) in enumerate(prof):
        ring = []
        for k in range(n):
            a = 2 * math.pi * k / n
            rr = r * (1 + (amp * (0.5 + 0.5 * math.cos(lobes * a)) if lobes and (knurl is None or i in knurl) else 0))
            ring.append((rr * math.cos(a), y, rr * math.sin(a)))
        rings.append(ring)
    m = mats if not isinstance(mats, str) else [mats] * (len(prof) - 1)
    loft(par, m, rings, caps=(cap_bot or m[0], cap_top or m[-1]), F=F)


def sheet(par, mat, rows, hint, F=None, seg_mat=None):
    loft(par, mat, rows, ring_closed=False, F=F, hint=hint, seg_mat=seg_mat)


# ---------- Text / icons ----------
_TXT = {}


def text(par, mat, s, size, F, y=0.0003, at=(0, 0), bold=0.0, spacing=1.0):
    """Flat geometric text at local height y, facing +y; in-plane "up" = local z, reads left to right along local -x"""
    key = (s, bold, spacing)
    if key not in _TXT:
        cu = bpy.data.curves.new('t', 'FONT')
        cu.body = s
        cu.size = 1
        cu.align_x = 'CENTER'
        cu.align_y = 'CENTER'
        cu.resolution_u = 2
        cu.offset = bold
        cu.space_character = spacing
        o = bpy.data.objects.new('t', cu)
        bpy.context.scene.collection.objects.link(o)
        me = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        _TXT[key] = (np.array([(v.co.x, v.co.y) for v in me.vertices]), [tuple(p.vertices) for p in me.polygons])
        bpy.data.objects.remove(o)
        bpy.data.meshes.remove(me)
        bpy.data.curves.remove(cu)
    v2, f = _TXT[key]
    if not len(v2):
        return
    emit(
        par,
        mat,
        np.stack([-(v2[:, 0] * size) + at[0], np.full(len(v2), y), v2[:, 1] * size + at[1]], 1),
        f,
        F,
        hint=(0, 1, 0),
    )


def flat(par, mat, poly, F, y=0.0003):
    """Small flat shape (convex or concave polygon); poly is in (u, v): u toward the viewer's right, v up"""
    p = np.asarray(poly, float)
    v = np.stack([-p[:, 0], np.full(len(p), y), p[:, 1]], 1)
    emit(par, mat, v, cap(v), F, hint=(0, 1, 0))


def stroke(par, mat, pts, w, F, y=0.0003, closed=False):
    """Draw a line of constant width along a polyline (for icons)"""
    p = np.asarray(pts, float)
    m = len(p)
    L, Rr = [], []
    for i in range(m):
        a = p[i - 1] if (closed or i > 0) else p[i]
        b = p[(i + 1) % m] if (closed or i < m - 1) else p[i]
        t = unit(b - a)
        nn = V(-t[1], t[0])
        L.append(p[i] + nn * w / 2)
        Rr.append(p[i] - nn * w / 2)
    v = [(-q[0], y, q[1]) for q in L + Rr]
    f = [(i, (i + 1) % m, m + (i + 1) % m, m + i) for i in range(m if closed else m - 1)]
    emit(par, mat, v, f, F, hint=(0, 1, 0))


def ring2d(r, n=20, a0=0, a1=2 * math.pi):
    return np.array([[r * math.cos(a), r * math.sin(a)] for a in np.linspace(a0, a1, n, endpoint=abs(a1 - a0) < 6.28)])


def stitches(
    par, path, normal, pitch=0.0058, L=0.0036, w=0.001, h=0.0006, cross=False, mat='M_stitch', F=None, slant=0.25
):
    """Lay a row of stitches along a path (each stitch is a small triangular prism). normal: surface normal (one, or one
    per point). cross=True makes X-shaped cross stitches.
    """
    p = np.asarray(path, float)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    nn = np.tile(V(*normal), (len(p), 1)) if np.ndim(normal) == 1 else np.asarray(normal, float)
    ts = np.arange(pitch / 2, s[-1], pitch)
    C = np.stack([np.interp(ts, s, p[:, k]) for k in range(3)], 1)
    Nn = np.stack([np.interp(ts, s, nn[:, k]) for k in range(3)], 1)
    C2 = np.stack([np.interp(np.minimum(ts + pitch * 0.3, s[-1]), s, p[:, k]) for k in range(3)], 1)
    C0 = np.stack([np.interp(np.maximum(ts - pitch * 0.3, 0), s, p[:, k]) for k in range(3)], 1)
    verts, faces = [], []
    for c, n, a, b in zip(C, Nn, C0, C2):
        n = unit(n)
        t = unit(b - a)
        t = unit(t - n * np.dot(t, n))
        bb = np.cross(n, t)
        for ang in (0.7, -0.7) if cross else (slant,):
            d = t * math.cos(ang) + bb * math.sin(ang)
            e = np.cross(n, d)
            k = len(verts)
            l2 = L / 2 * (1.25 if cross else 1)
            verts += [
                c - d * l2 + e * w / 2,
                c - d * l2 - e * w / 2,
                c - d * l2 * 0.8 + n * h,
                c + d * l2 + e * w / 2,
                c + d * l2 - e * w / 2,
                c + d * l2 * 0.8 + n * h,
            ]
            faces += [(k, k + 2, k + 5, k + 3), (k + 1, k + 4, k + 5, k + 2), (k, k + 1, k + 2), (k + 3, k + 5, k + 4)]
    if verts:
        v = np.array(verts)
        d = PARTS.setdefault((par, mat), {'v': [], 'f': []})
        n0 = len(d['v'])
        if F is not None:
            v = F[0] + v @ F[1].T
        v = v * SC.get(par, 1) + (OFF if par == '' else 0)
        d['v'].extend(v.tolist())
        d['f'].extend([tuple(i + n0 for i in f) for f in faces])
