"""Control mesh → creases → subdivision surface → panel gaps. Requires Blender."""

import bpy, bmesh, numpy as np, os, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import common as C
from mathutils import Vector
import geo


def cage(bm, G, crease_r=(), crease_c=(), cr_val=1.0, wrap=False, fade=None):
    """Add an R×C quad control mesh to bm. crease_r / crease_c = rows / columns to turn into creases. Coincident points
    are welded later, all at once
    """
    G = np.asarray(G, float)
    R, Cn = G.shape[:2]
    cl = bm.edges.layers.float.get('crease_edge') or bm.edges.layers.float.new('crease_edge')
    V = [[bm.verts.new(C.B(G[r, c])) for c in range(Cn)] for r in range(R)]
    for r in range(R - 1):
        for c in range(Cn - 1 if not wrap else Cn):
            q = [V[r][c], V[r][(c + 1) % Cn], V[r + 1][(c + 1) % Cn], V[r + 1][c]]
            u = []
            for v in q:
                if all((v.co - w.co).length > 1e-6 for w in u):
                    u.append(v)
            if len(u) >= 3:
                try:
                    bm.faces.new(u)
                except ValueError:
                    pass

    def mark(a, b, k=1.0):
        e = bm.edges.get((a, b))
        # fade: the crease weakens segment by segment along its length (segments with k<1 get no hard-edge normals)
        if e and cr_val * k > 0.02:
            e[cl] = cr_val * k
            e.smooth = k < 0.999

    for r in crease_r:
        for c in range(Cn - 1 if not wrap else Cn):
            mark(V[r % R][c], V[r % R][(c + 1) % Cn], 1.0 if fade is None else fade[c])
    for c in crease_c:
        for r in range(R - 1):
            mark(V[r][c % Cn], V[r + 1][c % Cn])
    return V


def part(
    name,
    mat,
    patches,
    sym=False,
    level=2,
    gap=0.00175,
    depth=0.010,
    chamfer=0.0012,
    flip=False,
    parent=None,
    weld=1e-5,
    corners=True,
    auto_orient=True,
    open_ends=None,
    thick=0,
):
    """One body panel = several control meshes welded together → subdivided → edges inset for the panel gap + small
    bevel + inward flange (for depth).
    patches: [dict(G=mesh, cr=crease rows, cc=crease columns, f=spline refinement factor for the rows)]. gap = inset per
    side (two neighboring panels leave a gap of 2×gap)
    """
    bm = bmesh.new()
    for p in patches:
        G, cr_rows = geo.refine_rows(p['G'], p.get('f', 1), p.get('cr', ()))
        cage(bm, G, cr_rows, p.get('cc', ()), cr_val=p.get('crv', 1.0), wrap=p.get('wrap', False), fade=p.get('fade'))
        if sym:
            cage(
                bm,
                np.asarray(G) * [-1, 1, 1],
                cr_rows,
                p.get('cc', ()),
                cr_val=p.get('crv', 1.0),
                wrap=p.get('wrap', False),
                fade=p.get('fade'),
            )
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=weld)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    cl = bm.edges.layers.float.get('crease_edge') or bm.edges.layers.float.new('crease_edge')
    for e in bm.edges:
        if e.is_boundary:
            e[cl] = 1.0
    if corners:  # Keep corner points on the boundary sharp
        vl = bm.verts.layers.float.get('crease_vert') or bm.verts.layers.float.new('crease_vert')
        for v in bm.verts:
            be = [e for e in v.link_edges if e.is_boundary]
            if len(be) == 2:
                d = [(e.other_vert(v).co - v.co).normalized() for e in be]
                if d[0].dot(d[1]) > -0.80:
                    v[vl] = 1.0
            sh = [e for e in v.link_edges if e[cl] > 0]
            if len(sh) >= 3:
                v[vl] = 1.0
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    me.materials.append(C.mat(mat))
    C.link(o, parent)
    if level:
        C.modifier(o, 'SUBSURF', levels=level, render_levels=level, boundary_smooth='ALL', use_creases=True)
    bm = bmesh.new()
    bm.from_mesh(o.data)
    # Orientation: by default, normals point away from the center axis of the car body
    if auto_orient:
        s = 0.0
        for f in bm.faces:
            c = f.calc_center_median()
            w = C.T(c)
            out = Vector(C.B((w[0], w[1] - 0.45, 0)))
            s += f.normal.dot(out) * f.calc_area()
        if (s < 0) != flip:
            bmesh.ops.reverse_faces(bm, faces=bm.faces)
    elif flip:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    for f in bm.faces:
        f.smooth = True
    if gap or depth:
        flange(bm, gap, depth, chamfer, open_ends)
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()
    return o


def flange(bm, gap, depth, chamfer, skip=None):
    """Inset the boundary by gap, add a small bevel of size chamfer, then extrude a flange of length depth opposite to
    the normal. Boundary points where skip(web-coordinate point)->True are left alone (for example edges on the
    centerline)
    """
    bm.normal_update()
    bv = {}
    for e in bm.edges:
        if not e.is_boundary:
            continue
        f = e.link_faces[0]
        l = next(l for l in f.loops if l.edge == e)
        d = (l.link_loop_next.vert.co - l.vert.co).normalized()
        t = f.normal.cross(d).normalized()
        for v in e.verts:
            bv.setdefault(v, []).append(t)
    info = {}
    for v, ts in bv.items():
        if skip and skip(C.T(v.co)):
            continue
        t = sum(ts, Vector())
        if t.length < 1e-6:
            continue
        t.normalize()
        k = 1 / max(0.45, min(t.dot(x) for x in ts))
        info[v] = (t * k, v.normal.copy())
    edges = [e for e in bm.edges if e.is_boundary and e.verts[0] in info and e.verts[1] in info]
    if not edges:
        return
    for v, (t, n) in info.items():
        v.co += t * (gap + chamfer)

    def ring(es, fn, sharp):
        r = bmesh.ops.extrude_edge_only(bm, edges=es)
        nv = [x for x in r['geom'] if isinstance(x, bmesh.types.BMVert)]
        ne = [x for x in r['geom'] if isinstance(x, bmesh.types.BMEdge)]
        return nv, ne

    # Keep the source data for each new vertex: right after the extrude a new vertex sits exactly on its original, so
    # match them by position
    key = lambda co: (round(co.x, 6), round(co.y, 6), round(co.z, 6))
    base = {key(v.co): d for v, d in info.items()}
    cur = edges
    for step, (dt, dn, sh) in enumerate(
        ((-chamfer, -chamfer, False), (0, -depth, True)) if chamfer else ((0, -depth, True),)
    ):
        r = bmesh.ops.extrude_edge_only(bm, edges=cur)
        nv = [x for x in r['geom'] if isinstance(x, bmesh.types.BMVert)]
        ne = [x for x in r['geom'] if isinstance(x, bmesh.types.BMEdge)]
        nb = {}
        for v in nv:
            t, n = base[key(v.co)]
            v.co += t * dt + n * dn
            nb[key(v.co)] = (t, n)
        for e in cur:
            e.smooth = not sh if step else True
        if sh:
            for e in cur:
                e.smooth = False
        base = nb
        cur = [e for e in ne if all(x in nv for x in e.verts)]
        for f in r['geom']:
            if isinstance(f, bmesh.types.BMFace):
                f.smooth = True


def flat(name, mat, loops, parent=None, flip=False):
    """Simple polygon faces (no subdivision), loops = [list of points, ...]"""
    bm = bmesh.new()
    for L in loops:
        vs = [bm.verts.new(C.B(p)) for p in L]
        bm.faces.new(vs[::-1] if flip else vs)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    me.materials.append(C.mat(mat))
    return C.link(o, parent)
