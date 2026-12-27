"""Small geometry helpers in pure numpy (no Blender dependency; the photo overlay debug script uses them too). All
coordinates are web coordinates (x left, y up, z forward).
"""

import numpy as np, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cams

C33 = cams.CAMS['33']


def sp(px, py, x):
    """Pixel in side photo 33 (which shows the right side) → 3D point on the left side, on the plane at x"""
    p = cams.on_plane(C33, px, py, 'x', -x)
    return (x, float(p[1]), float(p[2]))


def S(*t):
    """A series of (pixel x, pixel y, x) → list of points"""
    return [sp(*q) for q in t]


def cr(P, t):
    """Catmull-Rom interpolation: P is N×3 control points, t is the parameter in 0..N-1 (may be an array)"""
    P = np.asarray(P, float)
    n = len(P)
    t = np.atleast_1d(np.asarray(t, float))
    i = np.clip(np.floor(t).astype(int), 0, n - 2)
    u = (t - i)[:, None]
    p1, p2 = P[i], P[i + 1]
    p0 = np.where((i > 0)[:, None], P[np.maximum(i - 1, 0)], 2 * p1 - p2)
    p3 = np.where((i < n - 2)[:, None], P[np.minimum(i + 2, n - 1)], 2 * p2 - p1)
    return 0.5 * (
        (2 * p1) + (-p0 + p2) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u * u + (-p0 + 3 * p1 - 3 * p2 + p3) * u**3
    )


def row(pts, n, sharp=False, at=None):
    """Resample the line through a few points into n points evenly spaced by arc length. sharp=True follows the straight
    polyline, otherwise a smooth spline. at = custom positions in 0..1
    """
    P = np.asarray(pts, float)
    if len(P) == 1:
        return np.repeat(P, n, 0)
    if sharp or len(P) == 2:
        D = P
    else:
        D = cr(P, np.linspace(0, len(P) - 1, (len(P) - 1) * 16 + 1))
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(D, axis=0), axis=1))]
    s = s / s[-1] if s[-1] > 0 else np.linspace(0, 1, len(D))
    q = np.linspace(0, 1, n) if at is None else np.asarray(at, float)
    return np.stack([np.interp(q, s, D[:, k]) for k in range(3)], 1)


def lerp(a, b, t):
    return np.asarray(a, float) * (1 - t) + np.asarray(b, float) * t


def refine_rows(G, f, creases=()):
    """Make the rows of the control mesh G (R×C×3) f times denser with splines. Rows listed in creases are creases: the
    two sides are interpolated separately so that they stay sharp
    """
    G = np.asarray(G, float)
    R = len(G)
    if f <= 1 or R < 2:
        return G, list(creases)
    cuts = sorted(set([0, R - 1] + [c for c in creases if 0 < c < R - 1]))
    out = []
    newc = []
    for a, b in zip(cuts[:-1], cuts[1:]):
        seg = G[a : b + 1]
        ts = np.linspace(0, b - a, (b - a) * f + 1)
        blk = np.stack([cr(seg[:, c], ts) for c in range(G.shape[1])], 1)
        if out:
            blk = blk[1:]
        out.append(blk)
        newc.append(sum(len(o) for o in out) - 1)
    return np.concatenate(out), newc[:-1]


C41 = cams.CAMS['41']


def fp(px, py, z):
    """Pixel in front photo 41 → 3D point on the plane at z (right side of the photo = left side of the car, x>0)"""
    p = cams.on_plane(C41, px, py, 'z', z)
    return (float(p[0]), float(p[1]), z)


def tri(s, f):
    """Pixels of one point in side photo 33 (right side, x negated) and in front photo 41 → 3D point (left side). For f,
    use the pixel in the right half of the photo
    """
    c = dict(C33)
    p, d = cams.ray(c, *s)
    p = p * [-1, 1, 1]
    d = d * [-1, 1, 1]
    p2, d2 = cams.ray(C41, *f)
    A = np.zeros((3, 3))
    b = np.zeros(3)
    for q, e in ((p, d), (p2, d2)):
        M = np.eye(3) - np.outer(e, e)
        A += M
        b += M @ q
    return tuple(float(v) for v in np.linalg.solve(A, b))


def tri2(a, pa, b, pb):
    """Pixels of one point in two photos that both show the car's right side (camera names a, b) → 3D point (moved to
    the left side, x>0). Returns (point, distance from the point to the two view rays)
    """
    X = cams.triangulate([(cams.CAMS[a], *pa), (cams.CAMS[b], *pb)])
    e = [np.linalg.norm(np.cross(X - p, d)) for p, d in (cams.ray(cams.CAMS[a], *pa), cams.ray(cams.CAMS[b], *pb))]
    return (float(-X[0]), float(X[1]), float(X[2])), float(max(e))


def px3(P):
    """3D point (left side) → (photo 33 pixel x, pixel y, x), so that sp()/S() gives back exactly this point. Used to
    insert points located in other photos into feature lines written as photo 33 pixels
    """
    u, v = cams.project(C33, [(-P[0], P[1], P[2])])[0]
    return (float(u), float(v), float(P[0]))
