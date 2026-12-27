"""Geometry tools: everything is computed in bulk with numpy, always in web coordinates (x left, y up, z forward,
meters).
The core data structure is Soup: a big pile of triangles where every corner carries a normal and UVs, and every face
remembers which object, material and island (connected piece of mesh) it came from.
"""

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

NEXT = np.array([1, 2, 0])


def unit(v, axis=-1):
    v = np.asarray(v, float)
    n = np.linalg.norm(v, axis=axis, keepdims=True)
    return v / np.where(n > 1e-20, n, 1)


def compact(f, n):
    """Find which indices occur in f (all below n). Returns (those indices, the position of each entry of f among them);
    same result as np.unique, but much faster.
    """
    seen = np.zeros(n, bool)
    seen[f] = True
    u = np.flatnonzero(seen)
    m = np.empty(n, np.int32)
    m[u] = np.arange(len(u))
    return u, m[f]


def weld(P, tol):
    """Treat points closer than tol as one point. Returns (new index of each point, coordinates of the new points)."""
    U, inv = np.unique(np.round(P / (tol * 0.1)).astype(np.int64), axis=0, return_inverse=True)
    inv = inv.ravel()
    n = len(U)
    C = np.empty((n, 3))
    C[inv] = P
    pr = cKDTree(C).query_pairs(tol, output_type='ndarray')
    if len(pr):
        n, l = connected_components(coo_matrix((np.ones(len(pr), bool), (pr[:, 0], pr[:, 1])), (n, n)), False)
        inv = l[inv]
        C = np.empty((n, 3))
        C[inv] = P
    return inv, C


class Soup:
    """Triangle soup. P: points; F (m,3): point indices; N (m,3,3): corner normals; UV (m,3,2); mat/obj/isl/part (m,):
    material, object, island and part index of each face; use: material assigned individually (-1 = follow the material
    table).
    """

    FACE = ('F', 'N', 'UV', 'mat', 'obj', 'isl', 'part', 'use')

    def __init__(s, P, F, N, UV, mat, obj):
        s.P, s.F, s.N, s.UV, s.mat, s.obj = P, F, N, UV, mat, obj
        s.isl = np.zeros(len(F), np.int32)
        s.part = np.zeros(len(F), np.int16)
        s.use = np.full(len(F), -1, np.int16)

    def __len__(s):
        return len(s.F)

    def tri(s, sel=slice(None)):
        return s.P[s.F[sel]]

    def normals(s, sel=slice(None), raw=False):
        t = s.tri(sel)
        n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        return n if raw else unit(n)

    def area(s, sel=slice(None)):
        return np.linalg.norm(s.normals(sel, True), axis=1) / 2

    def centers(s, sel=slice(None)):
        return s.tri(sel).mean(1)

    def used(s, sel=slice(None)):
        """The points that are actually used"""
        F = s.F[sel]
        if F.size * 20 < len(s.P):
            return s.P[np.unique(F)]
        m = np.zeros(len(s.P), bool)
        m[F] = True
        return s.P[m]

    def take(s, sel):
        """Take some of the faces into a new Soup (points are renumbered and unused ones dropped)"""
        o = object.__new__(Soup)
        for k in s.FACE:
            setattr(o, k, getattr(s, k)[sel].copy())
        u, o.F = compact(o.F, len(s.P))
        o.P = s.P[u]
        return o

    def keep(s, sel):
        for k in s.FACE:
            setattr(s, k, getattr(s, k)[sel])

    def add(s, tri, nrm=None, uv=None, **face):
        """Append triangles tri (m,3,3). face can supply values for mat/obj/isl/part."""
        m = len(tri)
        n0 = len(s.P)
        if not m:
            return np.zeros(0, int)
        w, C = weld(tri.reshape(-1, 3), 1e-6)
        s.P = np.concatenate([s.P, C])
        s.F = np.concatenate([s.F, (w.reshape(-1, 3) + n0).astype(s.F.dtype)])
        if nrm is None:
            nrm = np.repeat(unit(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]))[:, None], 3, 1)
        s.N = np.concatenate([s.N, nrm])
        s.UV = np.concatenate([s.UV, np.zeros((m, 3, s.UV.shape[2])) if uv is None else uv])
        for k, d in (
            ('mat', 0),
            ('obj', -1),
            ('isl', int(s.isl.max()) + 1 if len(s.isl) else 0),
            ('part', 0),
            ('use', -1),
        ):
            a = getattr(s, k)
            setattr(s, k, np.concatenate([a, np.broadcast_to(np.asarray(face.get(k, d), a.dtype), (m,))]))
        return np.arange(len(s) - m, len(s))

    def transform(s, M):
        """Apply M, a 4×4 matrix that may rotate, scale, translate and mirror (after mirroring, the faces are
        automatically turned right side out again)
        """
        A = M[:3, :3]
        s.P = s.P @ A.T + M[:3, 3]
        s.N = unit(s.N @ np.linalg.inv(A))
        if np.linalg.det(A) < 0:
            s.flip(np.ones(len(s), bool))
            s.N = -s.N
        return s

    def flip(s, sel):
        """Flip the selected faces (front/back side and normals together)"""
        s.F[sel] = s.F[sel][:, ::-1]
        s.UV[sel] = s.UV[sel][:, ::-1]
        s.N[sel] = -s.N[sel][:, ::-1]

    def clean(s):
        """Remove zero-area faces and exact duplicates; returns (number of zero-area faces, number of duplicates)"""
        bad = (s.F[:, 0] == s.F[:, 1]) | (s.F[:, 1] == s.F[:, 2]) | (s.F[:, 0] == s.F[:, 2]) | (s.area() < 1e-13)
        s.keep(~bad)
        # Start from the smallest index, keeping the winding
        r = np.argmin(s.F, 1)
        c = np.stack([s.F[np.arange(len(s)), (r + i) % 3] for i in range(3)], 1)
        _, first = np.unique(np.c_[c, s.mat], axis=0, return_index=True)
        k = np.zeros(len(s), bool)
        k[first] = True
        d = int((~k).sum())
        s.keep(k)
        return int(bad.sum()), d

    def edges(s, sel=None):
        """(3m,2) array with the point indices at the two ends of each edge (smaller first), ordered as edges 01, 12, 20
        of each face
        """
        F = s.F if sel is None else s.F[sel]
        e = np.stack([F, F[:, NEXT]], -1).reshape(-1, 2)
        return np.sort(e, 1)

    def islands(s):
        """Connected faces within one object = one island. Numbered by object, then by area from largest to smallest, so
        the result is stable and repeatable.
        """
        m = len(s)
        key = s.obj[:, None].astype(np.int64) * (len(s.P) + 1) + s.F
        u, inv = np.unique(key, return_inverse=True)
        inv = inv.reshape(-1, 3)
        i, j = np.r_[inv[:, 0], inv[:, 1]], np.r_[inv[:, 1], inv[:, 2]]
        n, l = connected_components(coo_matrix((np.ones(2 * m, bool), (i, j)), (len(u), len(u))), False)
        f = l[inv[:, 0]]
        a = np.bincount(f, s.area(), n)
        ob = np.zeros(n, int)
        ob[f] = s.obj
        c = np.zeros((n, 3))
        [np.add.at(c[:, k], f, s.centers()[:, k]) for k in range(3)]
        order = np.lexsort((c[:, 0].round(3), -a.round(9), ob))
        rank = np.empty(n, int)
        rank[order] = np.arange(n)
        s.isl = rank[f].astype(np.int32)
        return n


def components(n, pairs):
    if not len(pairs):
        return np.arange(n)
    return connected_components(coo_matrix((np.ones(len(pairs), bool), (pairs[:, 0], pairs[:, 1])), (n, n)), False)[1]


def face_pairs(edge, group=None):
    """Find adjacent faces. edge: (3m,2) edges. Returns (k,2) pairs of adjacent faces and the matching edge positions.
    Faces with different group values do not count as adjacent.
    """
    e = edge if group is None else np.c_[np.repeat(group, 3), edge]
    _, inv, cnt = np.unique(e, axis=0, return_inverse=True, return_counts=True)
    inv = inv.ravel()
    o = np.argsort(inv, kind='stable')
    st = np.r_[0, np.cumsum(cnt)]
    two = np.where(cnt == 2)[0]
    a, b = o[st[two]], o[st[two] + 1]
    # Edge shared by three or more faces: connect them all to the first one
    extra = [o[st[i] : st[i + 1]] for i in np.where(cnt > 2)[0]]
    if extra:
        a = np.r_[a, np.concatenate([np.full(len(x) - 1, x[0]) for x in extra])]
        b = np.r_[b, np.concatenate([x[1:] for x in extra])]
    # Third value: whether each edge is an open edge
    return np.stack([a // 3, b // 3], 1), np.stack([a, b], 1), cnt[inv] == 1


def patches(s, sel, angle):
    """Join selected faces into patches where they bend by less than angle degrees. Returns (face indices, patch index
    of each of them).
    """
    ids = np.where(sel)[0]
    pr, _, _ = face_pairs(s.edges(ids), s.isl[ids])
    n = s.normals(ids)
    ok = (n[pr[:, 0]] * n[pr[:, 1]]).sum(1) > np.cos(np.radians(angle))
    return ids, components(len(ids), pr[ok])


def by_group(g, n=None):
    """Return (sorted face indices, start of each group), used for per-group max/min"""
    o = np.argsort(g, kind='stable')
    return o, np.searchsorted(g[o], np.arange((n if n is not None else (g.max() + 1 if len(g) else 0)) + 1))


def group_stats(s, g, n):
    """Area, bounding box, center and principal axes of inertia of each group (weighted by area, so independent of point
    density)
    """
    A = s.area()
    T = s.tri()
    c = T.mean(1)
    area = np.bincount(g, A, n)
    a = np.maximum(area, 1e-30)
    cen = np.stack([np.bincount(g, A * c[:, k], n) for k in range(3)], 1) / a[:, None]
    o, st = by_group(g, n)
    lo = np.full((n, 3), np.nan)
    hi = lo.copy()
    ok = st[1:] > st[:-1]
    q = st[:-1][ok]
    if len(o):
        lo[ok] = np.minimum.reduceat(T.min(1)[o], q, 0)
        hi[ok] = np.maximum.reduceat(T.max(1)[o], q, 0)
    C = np.zeros((n, 3, 3))
    D = T - cen[g][:, None]
    dc = D.mean(1)
    for i in range(3):
        for j in range(i, 3):
            C[:, i, j] = C[:, j, i] = (
                np.bincount(g, A / 12 * ((D[:, :, i] * D[:, :, j]).sum(1) + 9 * dc[:, i] * dc[:, j]), n) / a
            )
    return dict(area=area, center=cen, lo=lo, hi=hi, cov=C, count=np.bincount(g, minlength=n))


def round_fit(Q, ax, dirs=24):
    """Whether point cloud Q is round about axis ax, measured by its "caliper width" in every direction. Returns
    (center, radius, relative roundness error, axial minimum, axial maximum).
    """
    ax = unit(ax)
    u = unit(np.cross(ax, [0, 1, 0] if abs(ax[1]) < 0.9 else [1, 0, 0]))
    v = np.cross(ax, u)
    t = np.arange(dirs) * np.pi / dirs
    D = np.outer(np.cos(t), u) + np.outer(np.sin(t), v)
    h = Q @ D.T
    hi, lo = h.max(0), h.min(0)
    w = (hi - lo) / 2
    r = np.median(w)
    m = (hi + lo) / 2
    good = np.abs(w - r) < 0.02 * r + 1e-9
    if good.sum() < dirs // 2:
        good[:] = True
    k = np.linalg.lstsq(np.stack([np.cos(t), np.sin(t)], 1)[good], m[good], rcond=None)[0]
    z = Q @ ax
    return (
        k[0] * u + k[1] * v + ax * (z.min() + z.max()) / 2,
        r,
        float(np.sort(np.abs(w - r))[: int(dirs * 0.85)].max() / max(r, 1e-9)),
        z.min(),
        z.max(),
    )


def in_poly(poly, q):
    """Whether points q (n,2) are inside the polygon"""
    p = np.asarray(poly, float)
    r = np.roll(p, -1, 0)
    x, y = q[:, 0], q[:, 1]
    c = np.zeros(len(q), bool)
    for (x0, y0), (x1, y1) in zip(p, r):
        if y0 != y1:
            c ^= ((y0 > y) != (y1 > y)) & (x < (x1 - x0) * (y - y0) / (y1 - y0) + x0)
    return c


def poly_dist(poly, q, far=np.inf):
    """Shortest distance from points to the edges of the polygon. Pass far when only nearby points matter: points
    farther than that outside the polygon are skipped and simply get infinity.
    """
    p = np.asarray(poly, float)
    d = np.full(len(q), np.inf)
    k = np.flatnonzero(((q > p.min(0) - far) & (q < p.max(0) + far)).all(1))
    x, y = q[k, 0], q[k, 1]
    m = np.full(len(k), np.inf)
    for (ax, ay), (bx, by) in zip(p, np.roll(p, -1, 0)):
        ex, ey = bx - ax, by - ay
        u, v = x - ax, y - ay
        t = np.clip((u * ex + v * ey) / max(ex * ex + ey * ey, 1e-12), 0, 1)
        u -= t * ex
        v -= t * ey
        np.minimum(m, u * u + v * v, out=m)
    d[k] = np.sqrt(m)
    return d


def poly_area(p):
    p = np.asarray(p, float)
    x, y = p[:, 0], p[:, 1]
    return abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) / 2


def slice_plane(s, mask, n, d, seg=None, eps=1e-6):
    """Cut the faces selected by mask with the plane dot(n, p) = d (with seg=(axis1,axis2,a,b), only faces whose
    projection touches the segment ab). Neighbors that share a cut edge are cut as well, so no cracks appear.
    Returns par: for each face after the cut, which face it came from. Carry other per-face arrays along with arr[par].
    """
    D = s.P @ np.asarray(n, float) - d
    D[np.abs(D) < eps] = 0
    f = np.where(mask)[0]
    q = D[s.F[f]]
    f = f[(q.min(1) < 0) & (q.max(1) > 0)]
    if seg is not None and len(f):
        i, j, a, b = seg
        a, b = np.asarray(a, float), np.asarray(b, float)
        e = b - a
        L = np.linalg.norm(e)
        e = e / max(L, 1e-12)
        T = s.P[s.F[f]][:, :, [i, j]] @ e - a @ e
        f = f[(T.max(1) > -eps) & (T.min(1) < L + eps)]
    if not len(f):
        return np.arange(len(s))
    big = len(s.P)
    E = s.edges()
    K = (E[:, 0].astype(np.int64) * big + E[:, 1]).reshape(-1, 3)
    cross = (D[E[:, 0]] * D[E[:, 1]] < 0).reshape(-1, 3)
    cut = np.unique(K[f][cross[f]])
    a, b = cut // big, cut % big
    t = D[a] / (D[a] - D[b])
    s.P = np.concatenate([s.P, s.P[a] + t[:, None] * (s.P[b] - s.P[a])])
    pos = np.searchsorted(cut, K)
    pos[pos == len(cut)] = 0
    hit = cut[pos] == K
    vid = big + pos
    cnt = hit.sum(1)
    out = {k: [] for k in s.FACE}
    par = []
    A0 = np.concatenate([s.N, s.UV], 2)

    def emit(ids, corners):  # corners: the three corners of each new triangle = (point index, attributes)
        F = np.stack([c[0] for c in corners], 1)
        Q = np.stack([c[1] for c in corners], 1)
        par.append(ids)
        for k in s.FACE:
            out[k].append(
                F if k == 'F' else unit(Q[..., :3]) if k == 'N' else Q[..., 3:] if k == 'UV' else getattr(s, k)[ids]
            )

    def corner(ids, r):
        return s.F[ids, r], A0[ids, r]

    def mid(ids, r):  # New point on edge r (r -> r+1)
        p0, p1 = s.F[ids, r], s.F[ids, NEXT[r]]
        w = D[p0] / (D[p0] - D[p1])
        return vid[ids, r], A0[ids, r] + w[:, None] * (A0[ids, NEXT[r]] - A0[ids, r])

    one = np.where(cnt == 1)[0]
    if len(one):
        r = np.argmax(hit[one], 1)
        r1, r2 = NEXT[r], NEXT[NEXT[r]]
        m = mid(one, r)
        emit(one, (corner(one, r), m, corner(one, r2)))
        emit(one, (m, corner(one, r1), corner(one, r2)))
    two = np.where(cnt == 2)[0]
    if len(two):  # r is the edge that was not cut; the opposite corner r2 is alone on its side
        r = np.argmin(hit[two], 1)
        r1, r2 = NEXT[r], NEXT[NEXT[r]]
        m1, m2 = mid(two, r1), mid(two, r2)
        emit(two, (m1, corner(two, r2), m2))
        emit(two, (corner(two, r), corner(two, r1), m1))
        emit(two, (corner(two, r), m1, m2))
    keep = np.where(cnt == 0)[0]
    for k in s.FACE:
        a0 = getattr(s, k)
        setattr(s, k, np.concatenate([a0[keep]] + [x.astype(a0.dtype) for x in out[k]]))
    return np.concatenate([keep] + par)


def slice_polygon(s, mask, poly, axes=(2, 1)):
    """Cut the selected faces along a polygon (projected onto the plane of the two coordinates in axes); afterwards
    every face is entirely inside or outside. Returns par.
    """
    p = np.asarray(poly, float)
    i, j = axes
    total = np.arange(len(s))
    mask = mask.copy()
    for a, b in zip(p, np.roll(p, -1, 0)):
        e = b - a
        if np.linalg.norm(e) < 1e-6:
            continue
        n = np.zeros(3)
        n[i], n[j] = -e[1], e[0]
        n /= np.linalg.norm(n)
        par = slice_plane(s, mask, n, n[i] * a[0] + n[j] * a[1], (i, j, a, b))
        total, mask = total[par], mask[par]
    return total


def slice_box(s, mask, lo, hi):
    """Cut along the six sides of a box, touching only faces that meet the box. Returns par."""
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    total = np.arange(len(s))
    mask = mask.copy()
    for k in range(3):
        for v in (lo[k], hi[k]):
            if not np.isfinite(v):
                continue
            t = s.tri()
            near = mask & np.all((t.max(1) > lo - 1e-6) & (t.min(1) < hi + 1e-6), 1)
            n = np.zeros(3)
            n[k] = 1
            par = slice_plane(s, near, n, v)
            total, mask = total[par], mask[par]
    return total


def fit_rigid(A, B, scale=True):
    """Find the rotation, scale and translation that map point set A onto B (least squares); returns a 4×4 matrix"""
    ca, cb = A.mean(0), B.mean(0)
    X, Y = A - ca, B - cb
    U, S, Vt = np.linalg.svd(Y.T @ X)
    d = np.sign(np.linalg.det(U @ Vt))
    D = np.diag([1, 1, d])
    R = U @ D @ Vt
    k = (S * [1, 1, d]).sum() / (X**2).sum() if scale else 1
    M = np.eye(4)
    M[:3, :3] = k * R
    M[:3, 3] = cb - k * R @ ca
    return M


def resmooth(s, sel, angle):
    """Recompute normals: smooth where the surface bends by less than angle degrees, keep the crease where it bends
    more. Weighted by corner angle.
    """
    ids = np.where(sel)[0]
    if not len(ids):
        return
    F = s.F[ids]
    n = s.normals(ids)
    T = s.P[F]
    w = np.empty((len(ids), 3))
    for k in range(3):
        a, b = unit(T[:, (k + 1) % 3] - T[:, k]), unit(T[:, (k + 2) % 3] - T[:, k])
        w[:, k] = np.arccos(np.clip((a * b).sum(1), -1, 1))
    # Corners around one point are grouped wherever neighboring faces bend only slightly, then averaged within each
    # group
    pr, ep, _ = face_pairs(s.edges(ids), s.isl[ids])
    ok = (n[pr[:, 0]] * n[pr[:, 1]]).sum(1) > np.cos(np.radians(angle))
    ep = ep[ok]
    c0 = ep[:, 0]
    c1 = ep[:, 1]

    def corners(e):
        f, k = e // 3, e % 3
        return f * 3 + k, f * 3 + NEXT[k]

    a0, a1 = corners(c0)
    b0, b1 = corners(c1)
    va, vb = F.ravel()[a0], F.ravel()[b0]
    same = va == vb
    l = components(
        3 * len(ids),
        np.concatenate([np.stack([a0, np.where(same, b0, b1)], 1), np.stack([a1, np.where(same, b1, b0)], 1)]),
    )
    acc = np.stack([np.bincount(l, (n[:, None, k] * w).ravel()) for k in range(3)], 1)
    s.N[ids] = unit(acc)[l].reshape(-1, 3, 3)
