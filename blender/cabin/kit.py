"""Cabin modeling toolkit: draw 2D outlines on an "unrolled" surface (s, t), then map them onto a curved surface to
build padding, borders and stitching with real volume.
Every function returns (N×3 vertex array in web coordinates, face list); Part collects them and merges them into meshes
by material.
"""

import math
import numpy as np
from scipy.spatial import cKDTree
from mathutils.geometry import delaunay_2d_cdt
from mathutils import Vector


# ---------- 2D polyline tools ----------
def A(p):
    return np.asarray(p, dtype=float)


def resample(path, step, closed=False):
    """Resample at equal arc-length steps"""
    p = A(path)
    if closed:
        p = np.vstack([p, p[:1]])
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    n = max(2, int(round(d[-1] / step)))
    q = np.linspace(0, d[-1], n + 1)
    out = np.c_[np.interp(q, d, p[:, 0]), np.interp(q, d, p[:, 1])]
    return out[:-1] if closed else out


def rounded(poly, r, n=4, closed=True):
    """Replace corners with small arcs (quadratic Bezier). r can be one number or one number per corner."""
    p = A(poly)
    m = len(p)
    rr = np.full(m, r) if np.isscalar(r) else A(r)
    out = []
    for i in range(m):
        if not closed and i in (0, m - 1):
            out.append(p[i])
            continue
        a, b, c = p[i - 1], p[i], p[(i + 1) % m]
        u, v = a - b, c - b
        lu, lv = np.linalg.norm(u), np.linalg.norm(v)
        d = min(rr[i], 0.45 * lu, 0.45 * lv)
        if d < 1e-5:
            out.append(b)
            continue
        p0, p1 = b + u / lu * d, b + v / lv * d
        for k in range(n + 1):
            t = k / n
            out.append((1 - t) ** 2 * p0 + 2 * t * (1 - t) * b + t * t * p1)
    return np.array(out)


def normals2(p, closed):
    """Left normal at each point of a polyline (with miter scaling)"""
    p = A(p)
    if closed:
        tin = p - np.roll(p, 1, 0)
        tout = np.roll(p, -1, 0) - p
    else:
        d = np.diff(p, axis=0)
        tin = np.vstack([d[:1], d])
        tout = np.vstack([d, d[-1:]])
    tin /= np.linalg.norm(tin, axis=1)[:, None] + 1e-12
    tout /= np.linalg.norm(tout, axis=1)[:, None] + 1e-12
    t = tin + tout
    t /= np.linalg.norm(t, axis=1)[:, None] + 1e-12
    nrm = np.c_[-t[:, 1], t[:, 0]]
    cosh = np.clip((t * tout).sum(1), 0.5, 1)
    return nrm / cosh[:, None]


def offset(path, d, closed=False):
    """Offset a polyline to its left by d (negative = to the right)"""
    p = A(path)
    return p + normals2(p, closed) * d


def area2(poly):
    p = A(poly)
    x, y = p[:, 0], p[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def ccw(poly):
    p = A(poly)
    return p if area2(p) > 0 else p[::-1].copy()


def inside(pts, poly):
    """Test whether points are inside a polygon (ray casting, vectorized)"""
    pts = A(pts)
    poly = A(poly)
    x, y = pts[:, 0], pts[:, 1]
    r = np.zeros(len(pts), bool)
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        c = ((y1 > y) != (y2 > y)) & (x < (x2 - x1) * (y - y1) / (y2 - y1 + 1e-30) + x1)
        r ^= c
    return r


def dist_poly(pts, path, closed=True):
    """Shortest distance from points to a polyline"""
    pts = A(pts)
    p = A(path)
    a = p if closed else p[:-1]
    b = np.roll(p, -1, 0) if closed else p[1:]
    d = np.full(len(pts), 1e9)
    for i in range(len(a)):
        ab = b[i] - a[i]
        l2 = float(ab @ ab) + 1e-18
        t = np.clip(((pts - a[i]) @ ab) / l2, 0, 1)
        d = np.minimum(d, np.linalg.norm(pts - (a[i] + t[:, None] * ab), axis=1))
    return d


def mirror_s(path):
    """Mirror left to right (negate s) while keeping the winding direction"""
    p = A(path).copy()
    p[:, 0] *= -1
    return p[::-1]


def stadium(c, half_len, r, ang=0.0, n=8):
    """Stadium shape (slot with rounded ends)"""
    out = []
    for k in range(2 * n + 2):
        side = 0 if k <= n else 1
        a = -math.pi / 2 + math.pi * ((k if side == 0 else k - 1) / n)
        out.append((half_len * (1 if side == 0 else -1) + r * math.cos(a), r * math.sin(a)))
    ca, sa = math.cos(ang), math.sin(ang)
    return np.array([(c[0] + x * ca - y * sa, c[1] + x * sa + y * ca) for x, y in out])


def ngon(c, r, n=6, rot=0.0):
    return np.array(
        [
            (c[0] + r * math.cos(rot + 2 * math.pi * k / n), c[1] + r * math.sin(rot + 2 * math.pi * k / n))
            for k in range(n)
        ]
    )


# ---------- Surfaces ----------
class Surf:
    """Unrolled surface (s, t) → point in space. Subclasses implement P(s, t) (numpy arrays in, (...,3) out). flip=-1
    reverses the normal.
    """

    flip = 1.0

    def N(self, s, t):
        e = 1e-3
        a = self.P(s + e, t) - self.P(s - e, t)
        b = self.P(s, t + e) - self.P(s, t - e)
        n = np.cross(a, b) * self.flip
        return n / (np.linalg.norm(n, axis=-1, keepdims=True) + 1e-12)

    def at(self, s, t, h=0.0):
        s = A(s)
        t = A(t)
        return self.P(s, t) + np.asarray(h)[..., None] * self.N(s, t)


class Plane(Surf):
    """Plane: origin o, s direction u, t direction v; an optional bump(s,t) adds a displacement along the normal that
    varies with (s,t)
    """

    def __init__(self, o, u, v, bump=None, flip=1.0):
        self.o, self.u, self.v = A(o), A(u), A(v)
        self.bump = bump
        self.flip = flip
        n = np.cross(self.u, self.v) * flip
        self.n = n / np.linalg.norm(n)

    def P(self, s, t):
        s = A(s)
        t = A(t)
        p = self.o + s[..., None] * self.u + t[..., None] * self.v
        if self.bump:
            p = p + np.asarray(self.bump(s, t))[..., None] * self.n
        return p


# ---------- Padding ----------
class Pad:
    """A raised upholstery pad. outline is a closed (s,t) outline; H is the height it rises; R is the width of the
    rounded edge; seams are the polylines of sunken seams; holes are cutouts.
    """

    def __init__(
        self,
        surf,
        outline,
        H=0.012,
        R=0.012,
        holes=(),
        seams=(),
        groove=(0.0035, 0.0025),
        step=0.010,
        base=0.0,
        dome=0.0,
        bury=0.0015,
    ):
        self.surf, self.H, self.R, self.dome, self.bury = surf, H, R, dome, bury
        self.outline = ccw(outline)
        self.holes = [ccw(h) for h in holes]
        self.seams = [A(s) for s in seams]
        self.gw, self.gd = groove
        self.step = step
        self.base = base if callable(base) else (lambda s, t, b=base: np.full(np.shape(s), b))
        self._dmax = None

    def dist(self, pts):
        d = dist_poly(pts, self.outline)
        for h in self.holes:
            d = np.minimum(d, dist_poly(pts, h))
        return d

    def height(self, s, t):
        """Height of the pad surface above the base surface (0 outside the outline)"""
        s = A(s)
        t = A(t)
        pts = np.c_[s.ravel(), t.ravel()]
        d = self.dist(pts)
        ins = inside(pts, self.outline)
        for h in self.holes:
            ins &= ~inside(pts, h)
        x = np.clip(d / self.R, 0, 1)
        hh = self.H * np.sqrt(1 - (1 - x) ** 2)
        if self.dome:
            hh = hh + self.dome * np.clip(d / (self._dmax or 0.1), 0, 1) ** 0.7
        for sm in self.seams:
            ds = dist_poly(pts, sm, closed=False)
            hh = hh - self.gd * np.exp(-((ds / self.gw) ** 2)) * x
        hh = np.where(ins, hh, 0.0) + self.base(pts[:, 0], pts[:, 1])
        return hh.reshape(np.shape(s))

    def build(self):
        st, R = self.step, self.R
        groups = []
        edges = []
        o = resample(self.outline, st * 0.6, True)
        groups.append(o)
        edges += [(i, (i + 1) % len(o)) for i in range(len(o))]
        n0 = len(o)
        rings = [(o, True)]
        for h in self.holes:
            hp = resample(h, st * 0.5, True)
            groups.append(hp)
            edges += [(n0 + i, n0 + (i + 1) % len(hp)) for i in range(len(hp))]
            n0 += len(hp)
            rings.append((hp, False))
        for ring, outer in rings:  # Extra rings of points along the rounded edge
            nr = normals2(ring, True) * (1 if outer else -1)
            for f in (0.1, 0.28, 0.55, 1.0):
                groups.append(ring + nr * R * f)
        for sm in self.seams:  # Extra points on both sides of each sunken seam
            q = resample(sm, st * 0.5)
            nq = normals2(q, False)
            for k in (0, -1.1, 1.1, -2.6, 2.6):
                groups.append(q + nq * self.gw * k)
        lo, hi = self.outline.min(0), self.outline.max(0)
        xs = np.arange(lo[0], hi[0], st)
        ys = np.arange(lo[1], hi[1], st * 0.866)
        gx, gy = np.meshgrid(xs, ys)
        gx[1::2] += st / 2
        groups.append(np.c_[gx.ravel(), gy.ravel()])
        nfix = sum(len(g) for g in groups[: len(rings)])
        pts = np.vstack(groups)
        keep = np.ones(len(pts), bool)
        d = self.dist(pts)
        ins = inside(pts, self.outline)
        for h in self.holes:
            ins &= ~inside(pts, h)
        keep[nfix:] = ins[nfix:] & (d[nfix:] > R * 0.06)
        nlat = len(groups[-1])
        keep[-nlat:] &= d[-nlat:] > R + st * 0.35
        # Remove points that crowd together (first come, first served)
        idx = np.where(keep)[0]
        tree = cKDTree(pts[idx])
        pairs = tree.query_pairs(st * 0.22)
        drop = set()
        for a, b in sorted(pairs):
            if a in drop:
                continue
            if idx[b] >= nfix:
                drop.add(b)
        idx = np.array([i for k, i in enumerate(idx) if k not in drop])
        remap = -np.ones(len(pts), int)
        remap[idx] = np.arange(len(idx))
        p2 = pts[idx]
        e2 = [(int(remap[a]), int(remap[b])) for a, b in edges]
        res = delaunay_2d_cdt([Vector(p) for p in p2], e2, [], 0, 1e-7)
        v = np.array([tuple(x) for x in res[0]])
        tri = [tuple(f) for f in res[2] if len(f) == 3]
        cen = np.array([v[list(f)].mean(0) for f in tri])
        ok = inside(cen, self.outline)
        for h in self.holes:
            ok &= ~inside(cen, h)
        tri = [f for f, k in zip(tri, ok) if k]
        self._dmax = float(self.dist(v).max())
        hh = self.height(v[:, 0], v[:, 1])
        dd = self.dist(v)
        hh = np.where(dd < 1e-6, self.base(v[:, 0], v[:, 1]) - self.bury, hh)
        P = self.surf.at(v[:, 0], v[:, 1], hh)
        # Unify the winding: face normals point the same way as the surface normal
        out = []
        for f in tri:
            a, b, c = v[f[0]], v[f[1]], v[f[2]]
            out.append(f if (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]) > 0 else (f[0], f[2], f[1]))
        return P, out


def band(surf, path, width, H, base=0.0, closed=False, embed=0.002, n=7, power=2.4, step=0.008, taper=True):
    """Sweep a raised band along a polyline (borders, trim strips, piping). base: a number or a height function (s,t)"""
    q = resample(path, step, closed)
    nr = normals2(q, closed)
    m = len(q)
    u = np.linspace(-1, 1, n)
    cap = (1 - np.abs(u) ** power) ** (1 / power)
    bf = base if callable(base) else (lambda s, t: np.full(np.shape(s), base))
    S = q[:, None, 0] + nr[:, None, 0] * u[None, :] * width / 2
    T = q[:, None, 1] + nr[:, None, 1] * u[None, :] * width / 2
    hb = bf(S.ravel(), T.ravel()).reshape(S.shape)
    h = hb - embed + (H + embed) * cap[None, :]
    if taper and not closed:
        h[0] = hb[0] - embed
        h[-1] = hb[-1] - embed
    P = surf.at(S.ravel(), T.ravel(), h.ravel())
    faces = []
    for j in range(m if closed else m - 1):
        j2 = (j + 1) % m
        for k in range(n - 1):
            faces.append((j * n + k, j2 * n + k, j2 * n + k + 1, j * n + k + 1))
    return P, faces


def strip(
    surf,
    outer,
    inner,
    H,
    base=0.0,
    closed=False,
    embed=0.002,
    step=0.008,
    taper=True,
    us=(0, 0.015, 0.05, 0.11, 0.2, 0.35, 0.5, 0.65, 0.8, 0.9, 0.965, 1),
):
    """Fill a band between two polylines with the same number of points; its width can vary along the way (borders, red
    rings). Build outer/inner with the same number of corner segments so that their points match one to one.
    """
    o, i = A(outer), A(inner)
    m = len(o)
    assert m == len(i)
    qo, qi = [], []
    for k in range(m if closed else m - 1):
        k2 = (k + 1) % m
        c = max(1, int(math.ceil(max(np.linalg.norm(o[k2] - o[k]), np.linalg.norm(i[k2] - i[k])) / step)))
        for j in range(c):
            f = j / c
            qo.append(o[k] * (1 - f) + o[k2] * f)
            qi.append(i[k] * (1 - f) + i[k2] * f)
    if not closed:
        qo.append(o[-1])
        qi.append(i[-1])
    qo, qi = A(qo), A(qi)
    M = len(qo)
    u = A(us)
    n = len(u)
    cap = np.minimum(np.sqrt(1 - np.clip(1 - u / 0.05, 0, 1) ** 2), np.sqrt(1 - np.clip((u - 0.9) / 0.1, 0, 1) ** 2))
    bf = base if callable(base) else (lambda s, t: np.full(np.shape(s), base))
    Q = qo[:, None] * (1 - u)[None, :, None] + qi[:, None] * u[None, :, None]
    S, T = Q[..., 0], Q[..., 1]
    hb = bf(S.ravel(), T.ravel()).reshape(S.shape)
    h = hb - embed + (H + embed) * cap[None, :]
    if taper and not closed:
        h[0] = hb[0] - embed
        h[-1] = hb[-1] - embed
    d = np.roll(qo, -1, 0) - qo
    w = qi - qo
    left = float((d[:-1, 0] * w[:-1, 1] - d[:-1, 1] * w[:-1, 0]).sum()) > 0
    faces = []
    for j in range(M if closed else M - 1):
        j2 = (j + 1) % M
        for k in range(n - 1):
            f = (j * n + k, j2 * n + k, j2 * n + k + 1, j * n + k + 1)
            faces.append(f if left else f[::-1])
    return surf.at(S.ravel(), T.ravel(), h.ravel()), faces


def cord(surf, path, r, base=0.0, lift=0.0, closed=False, step=0.007, n=6):
    """Piping: a thin round cord along a polyline, its center base + lift above the surface"""
    q = resample(path, step, closed)
    m = len(q)
    bf = base(q[:, 0], q[:, 1]) if callable(base) else np.full(m, base)
    c = surf.at(q[:, 0], q[:, 1], bf + lift)
    nn = surf.N(q[:, 0], q[:, 1])
    d = np.roll(c, -1, 0) - np.roll(c, 1, 0) if closed else np.gradient(c, axis=0)
    d /= np.linalg.norm(d, axis=1)[:, None]
    b = np.cross(d, nn)
    b /= np.linalg.norm(b, axis=1)[:, None]
    nn = np.cross(b, d)
    a = np.arange(n) * 2 * math.pi / n
    P = (c[:, None] + (nn[:, None] * np.cos(a)[None, :, None] + b[:, None] * np.sin(a)[None, :, None]) * r).reshape(
        -1, 3
    )
    F = []
    for j in range(m if closed else m - 1):
        j2 = (j + 1) % m
        for k in range(n):
            k2 = (k + 1) % n
            F.append((j * n + k, j * n + k2, j2 * n + k2, j2 * n + k))
    k0 = F[0]
    e = np.cross(P[k0[1]] - P[k0[0]], P[k0[3]] - P[k0[0]])
    out = (P[k0[0]] + P[k0[2]]) / 2 - c[0]
    return P, F if e @ out > 0 else [f[::-1] for f in F]


def stitches(surf, path, base=0.0, closed=False, length=0.0040, gap=0.0026, w=0.0011, hh=0.0007, sink=0.0004):
    """A row of stitches, each shaped like a small gable roof"""
    pitch = length + gap
    q = resample(path, pitch, closed)
    m = len(q)
    if m < 2:
        return np.zeros((0, 3)), []
    tg = (np.roll(q, -1, 0) - q) if closed else np.vstack([np.diff(q, axis=0), (q[-1] - q[-2])[None]])
    tg /= np.linalg.norm(tg, axis=1)[:, None] + 1e-12
    nr = np.c_[-tg[:, 1], tg[:, 0]]
    bf = base if callable(base) else (lambda s, t: np.full(np.shape(s), base))
    c = q
    a0 = c - tg * length / 2
    a1 = c + tg * length / 2
    # 4 base corners + 2 ridge points
    pts2 = np.stack(
        [
            a0 - nr * w / 2,
            a0 + nr * w / 2,
            a1 + nr * w / 2,
            a1 - nr * w / 2,
            c - tg * length * 0.3,
            c + tg * length * 0.3,
        ],
        1,
    )
    hb = bf(c[:, 0], c[:, 1])
    h = np.stack([hb - sink] * 4 + [hb + hh] * 2, 1)
    P = surf.at(pts2[..., 0].ravel(), pts2[..., 1].ravel(), h.ravel())
    faces = []
    for i in range(m):
        o = i * 6
        faces += [(o, o + 4, o + 1), (o + 3, o + 2, o + 5), (o, o + 3, o + 5, o + 4), (o + 1, o + 4, o + 5, o + 2)]
    return P, faces


def grid(Pfun, us, vs, flip=False, close_u=False):
    """Parametric grid: Pfun(u, v) → (...,3); face normal = du × dv (flip reverses it)"""
    U, V = np.meshgrid(us, vs, indexing='ij')
    P = Pfun(U.ravel(), V.ravel())
    nu, nv = len(us), len(vs)
    faces = []
    for i in range(nu if close_u else nu - 1):
        i2 = (i + 1) % nu
        for j in range(nv - 1):
            f = (i * nv + j, i2 * nv + j, i2 * nv + j + 1, i * nv + j + 1)
            faces.append(f[::-1] if flip else f)
    return P, faces


def loft(rings, cap0=True, cap1=True, flip=False):
    """Join a series of closed cross-sections into a solid. rings: (m, n, 3); the points must be in the same order in
    every cross-section.
    """
    R = np.asarray(rings)
    m, n = R.shape[:2]
    P = R.reshape(-1, 3)
    faces = []
    for j in range(m - 1):
        for i in range(n):
            i2 = (i + 1) % n
            faces.append((j * n + i, j * n + i2, (j + 1) * n + i2, (j + 1) * n + i))
    P = list(P)
    if cap0:
        P.append(R[0].mean(0))
        c = len(P) - 1
        faces += [(c, (i + 1) % n, i) for i in range(n)]
    if cap1:
        P.append(R[-1].mean(0))
        c = len(P) - 1
        o = (m - 1) * n
        faces += [(c, o + i, o + (i + 1) % n) for i in range(n)]
    if flip:
        faces = [f[::-1] for f in faces]
    return np.array(P), faces


def sweep(path3, prof, up=(0, 1, 0), closed_prof=True, cap=True, flip=False, scale=None):
    """Sweep a 2D cross-section prof[(a, b)] along a 3D polyline: a runs "sideways", b runs "up". The cross-section is
    counterclockwise as seen from ahead, looking back along the path.
    """
    p = A(path3)
    m = len(p)
    d = np.gradient(p, axis=0)
    d /= np.linalg.norm(d, axis=1)[:, None]
    up = A(up)
    rings = []
    for i in range(m):
        side = np.cross(up, d[i])
        side /= np.linalg.norm(side) + 1e-12
        u2 = np.cross(d[i], side)
        k = 1 if scale is None else scale[i]
        rings.append([p[i] + side * a * k + u2 * b * k for a, b in prof])
    if closed_prof:
        return loft(rings, cap, cap, flip)
    R = np.asarray(rings)
    n = R.shape[1]
    faces = [
        (j * n + i, j * n + i + 1, (j + 1) * n + i + 1, (j + 1) * n + i) for j in range(m - 1) for i in range(n - 1)
    ]
    return R.reshape(-1, 3), [f[::-1] for f in faces] if flip else faces


def ribbon(path3, wdir, width, thick=0.0014):
    """Flat ribbon (seat belt) along a 3D polyline; wdir is the width direction (one vector, or one per point)"""
    p = A(path3)
    m = len(p)
    d = np.gradient(p, axis=0)
    d /= np.linalg.norm(d, axis=1)[:, None]
    w = np.broadcast_to(A(wdir), p.shape).copy()
    rings = []
    for i in range(m):
        wi = w[i] - d[i] * (w[i] @ d[i])
        wi /= np.linalg.norm(wi)
        n = np.cross(d[i], wi)
        rings.append(
            [
                p[i] - wi * width / 2 - n * thick / 2,
                p[i] + wi * width / 2 - n * thick / 2,
                p[i] + wi * width / 2 + n * thick / 2,
                p[i] - wi * width / 2 + n * thick / 2,
            ]
        )
    return loft(rings)


def smooth_path(pts, n=8):
    """Join a few control points into a smooth polyline with Catmull-Rom"""
    p = A(pts)
    q = np.vstack([p[:1], p, p[-1:]])
    out = []
    for i in range(len(p) - 1):
        p0, p1, p2, p3 = q[i], q[i + 1], q[i + 2], q[i + 3]
        for k in range(n):
            t = k / n
            out.append(
                0.5
                * (
                    (2 * p1)
                    + (-p0 + p2) * t
                    + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                    + (-p0 + 3 * p1 - 3 * p2 + p3) * t**3
                )
            )
    out.append(p[-1])
    return np.array(out)


def box(c, size, rot=None):
    """Box. c = center, size = the three edge lengths, rot = optional 3×3 rotation."""
    c = A(c)
    h = A(size) / 2
    v = np.array([(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]) * h
    if rot is not None:
        v = v @ np.asarray(rot).T
    f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    return v + c, f


def rot_x(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def rot_y(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def rot_z(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def extrude(surf, outline, h0, h1, cap0=True, cap1=True):
    """Extrude an (s,t) outline along the surface normal from h0 to h1 into a prism (for hole cutters or flat parts)"""
    o = ccw(outline)
    n = len(o)
    a = surf.at(o[:, 0], o[:, 1], np.full(n, h0))
    b = surf.at(o[:, 0], o[:, 1], np.full(n, h1))
    P = np.vstack([a, b])
    faces = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    if surf.flip < 0:
        faces = [f[::-1] for f in faces]
    top = tuple(range(n, 2 * n))
    bot = tuple(range(n - 1, -1, -1))
    if surf.flip < 0:
        top, bot = top[::-1], bot[::-1]
    if cap1:
        faces.append(top)
    if cap0:
        faces.append(bot)
    return P, faces


def plate(surf, outline, h, holes=(), step=None, thick=0.0, hfun=None, extra=()):
    """Flat plate with holes: triangulates inside the outline and leaves the holes open; thick>0 adds an outer edge and
    hole walls (going down by thick)
    """
    o = ccw(outline)
    pts = [o]
    edges = [(i, (i + 1) % len(o)) for i in range(len(o))]
    n0 = len(o)
    loops = [(0, len(o))]
    for hl in holes:
        hp = ccw(hl)
        pts.append(hp)
        edges += [(n0 + i, n0 + (i + 1) % len(hp)) for i in range(len(hp))]
        loops.append((n0, len(hp)))
        n0 += len(hp)
    if step:
        lo, hi = o.min(0), o.max(0)
        gx, gy = np.meshgrid(np.arange(lo[0], hi[0], step), np.arange(lo[1], hi[1], step))
        g = np.c_[gx.ravel(), gy.ravel()]
        k = inside(g, o) & (dist_poly(g, o) > step * 0.4)
        for hl in holes:
            k &= ~inside(g, hl) & (dist_poly(g, hl) > step * 0.4)
        pts.append(g[k])
    for ex in extra:
        ex = A(ex)
        k = inside(ex, o) & (dist_poly(ex, o) > 2e-3)
        for hl in holes:
            k &= ~inside(ex, hl) & (dist_poly(ex, hl) > 2e-3)
        pts.append(ex[k])
    p2 = np.vstack(pts)
    res = delaunay_2d_cdt([Vector(p) for p in p2], edges, [], 0, 1e-7)
    v = np.array([tuple(x) for x in res[0]])
    tri = [tuple(f) for f in res[2] if len(f) == 3]
    cen = np.array([v[list(f)].mean(0) for f in tri])
    ok = inside(cen, o)
    for hl in holes:
        ok &= ~inside(cen, hl)
    faces = []
    for f, k in zip(tri, ok):
        if not k:
            continue
        a, b, c = v[f[0]], v[f[1]], v[f[2]]
        faces.append(f if (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]) > 0 else (f[0], f[2], f[1]))
    hv = np.full(len(v), h) if hfun is None else hfun(v[:, 0], v[:, 1])
    P = surf.at(v[:, 0], v[:, 1], hv)
    if surf.flip < 0:
        pass
    if thick:
        P = list(P)
        for li, (s0, n) in enumerate(loops):
            ring = p2[s0 : s0 + n]
            hb = (np.full(n, h) if hfun is None else hfun(ring[:, 0], ring[:, 1])) - thick
            low = surf.at(ring[:, 0], ring[:, 1], hb)
            b0 = len(P)
            P += list(low)
            for i in range(n):
                i2 = (i + 1) % n
                f = (s0 + i2, s0 + i, b0 + i, b0 + i2)
                faces.append(f if li == 0 else f[::-1])
        P = np.array(P)
    return P, faces


class Part:
    """Collects the geometry under one node, grouped by material; finish() builds one mesh per material"""

    def __init__(self, name, origin=(0, 0, 0)):
        self.name, self.origin, self.geo = name, A(origin), {}

    def add(self, material, geom, mirror=False):
        P, F = geom
        P = np.asarray(P, float).reshape(-1, 3)
        if not len(P):
            return
        g = self.geo.setdefault(material, [[], [], 0])
        g[0].append(P - self.origin)
        g[1] += [tuple(int(i) + g[2] for i in f) for f in F]
        g[2] += len(P)
        if mirror:
            Pm = P.copy()
            Pm[:, 0] *= -1
            self.add(material, (Pm, [f[::-1] for f in F]))

    def finish(self, C, parent, smooth_angle=40, per_mat_angle=None):
        objs = []
        for m, (Ps, F, _) in self.geo.items():
            o = C.mesh(f'{self.name}_{m[2:]}', np.vstack(Ps).tolist(), F, m, parent)
            C.sharp(o, (per_mat_angle or {}).get(m, smooth_angle))
            objs.append(o)
        return objs
