"""Small helpers shared by the three body scripts: flat strips, polygons, prisms, flipped faces. Call setup(body) first
to set the default parent node.
"""

import numpy as np
import common as C, lines
import bmesh
from mathutils import Vector

L = lines
A = np.array
BODY = None


def setup(body):
    global BODY
    BODY = body


def _p(parent):
    return BODY if parent == 0 else parent  # 0 = parent to body by default; None = no parent


def tube(name, mat, pts, w=0.007, h=0.003, nrm=(1, 0, 0), parent=0, lift=0.0006, mirror=True, close=False):
    """Flat strip along a polyline (red accent lines, light strips, seals): width w, thickness h; nrm is the approximate
    surface direction
    """
    parent = _p(parent)
    P = A(pts, float)
    n0 = A(nrm, float)
    V = []
    F = []
    for i in range(len(P)):
        t = P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]
        t /= np.linalg.norm(t) + 1e-9
        nn = n0 if n0.ndim == 1 else n0[i]
        s = np.cross(nn, t)
        s /= np.linalg.norm(s) + 1e-9
        n = np.cross(t, s)
        c = P[i] + n * lift
        V += [
            c - s * w / 2 - n * 0.002,
            c - s * w / 2 + n * h * 0.6,
            c - s * w * 0.25 + n * h,
            c + s * w * 0.25 + n * h,
            c + s * w / 2 + n * h * 0.6,
            c + s * w / 2 - n * 0.002,
        ]
    for i in range(len(P) - 1):
        for k in range(5):
            a = i * 6 + k
            F.append((a, a + 1, a + 7, a + 6))
    o = C.mesh(name, [tuple(v) for v in V], F, mat, parent)
    C.fix_normals(o)
    orient(o, n0 if n0.ndim == 1 else n0.mean(0))
    C.sharp(o, 50)
    if mirror:
        C.mirrored(o, name + '_R', parent)
    return o


def orient(o, n):
    """Make the mesh as a whole face direction n (web coordinates)"""
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.normal_update()
    nb = Vector(C.B(n))
    s = sum(f.normal.dot(nb) * f.calc_area() for f in bm.faces)
    if s < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    bm.to_mesh(o.data)
    bm.free()


def poly(name, mat, loops, nrm=None, parent=0, mirror=True, smooth=False):
    """Planar polygons. nrm = the direction they face"""
    parent = _p(parent)
    V = []
    F = []
    for Lp in loops:
        F.append(tuple(range(len(V), len(V) + len(Lp))))
        V += [tuple(p) for p in Lp]
    o = C.mesh(name, V, F, mat, parent, smooth=smooth)
    if nrm is not None:
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bm.normal_update()
        nb = Vector(C.B(nrm))
        for f in bm.faces:
            if f.normal.dot(nb) < 0:
                f.normal_flip()
        bm.to_mesh(o.data)
        bm.free()
    if mirror:
        C.mirrored(o, name + '_R', parent)
    return o


def prism(name, mat, loop, d, parent=0, mirror=True, cap=True):
    """Extrude a loop of points along vector d into a prism (capped)"""
    parent = _p(parent)
    Lp = A(loop, float)
    n = len(Lp)
    V = [tuple(p) for p in Lp] + [tuple(p + d) for p in Lp]
    F = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    if cap:
        F += [tuple(range(n)), tuple(range(n, 2 * n))]
    o = C.mesh(name, V, F, mat, parent, smooth=False)
    C.fix_normals(o)
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(o.data)
    bm.free()
    if mirror:
        C.mirrored(o, name + '_R', parent)
    return o


def box(name, mat, c, sz, parent=0, mirror=True, rot=None):
    c = A(c, float)
    x, y, z = A(sz, float) / 2
    R_ = np.eye(3) if rot is None else A(rot)
    loop = [c + R_ @ A(v) for v in ((-x, -y, -z), (x, -y, -z), (x, y, -z), (-x, y, -z))]
    return prism(name, mat, loop, R_ @ A((0, 0, 2 * z)), parent, mirror)


def double(o):
    """Add a flipped copy of the mesh so that both sides are visible (for thin sheets such as inner cavities and
    liners)
    """
    bm = bmesh.new()
    bm.from_mesh(o.data)
    r = bmesh.ops.duplicate(bm, geom=bm.faces[:])
    bmesh.ops.reverse_faces(bm, faces=[f for f in r['geom'] if isinstance(f, bmesh.types.BMFace)])
    bm.to_mesh(o.data)
    bm.free()
    return o


def backing(o, name, par, off=0.004):
    """Add a flipped copy as a black backing, so the part is not see-through from the inside"""
    b = o.copy()
    b.data = o.data.copy()
    b.name = name
    b.data.materials.clear()
    b.data.materials.append(C.mat('M_black'))
    C.link(b, par)
    bm = bmesh.new()
    bm.from_mesh(b.data)
    bm.normal_update()
    for v in bm.verts:
        v.co -= v.normal * off
    bmesh.ops.reverse_faces(bm, faces=bm.faces)
    bm.to_mesh(b.data)
    bm.free()
    return b
