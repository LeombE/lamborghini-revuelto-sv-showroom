"""Measure how many millimeters the model is off from the points measured in the photos.
  python tools/ptcheck.py <points.json> <glb>[,<glb>...] [--only name-prefix,...] [--min mm] [--err mm] [--angle deg]
  face = distance from the point to the nearest surface (shows whether the relief is right)
  edge = distance from the point to the nearest "visible edge": material boundaries, part boundaries, creases sharper
  than 35° (set with --angle; use 12 for soft creases such as the door beltline). Shows whether lines are in the right
  place: red lines, gaps, wheel arch edges, light frames
  The columns with a sign say which way the model has to move: outward (x+) / up / forward, in mm, relative to the
  nearest edge, or to the nearest surface if there is no edge.
All measured points are on the left side (x>0); the model is symmetric. err_mm is the error of the measured point
itself: any difference smaller than that already counts as a match.
"""

import json, struct, sys
import numpy as np

A = [a for a in sys.argv[1:] if not a.startswith('--')]
O = {sys.argv[i][2:]: sys.argv[i + 1] for i in range(1, len(sys.argv) - 1) if sys.argv[i].startswith('--')}
A = [a for a in A if a not in O.values()]
pts = json.load(open(A[0]))
only = [s for s in O.get('only', '').split(',') if s]
lo = float(O.get('min', 0))
emax = float(O.get('err', 20))
ANG = float(O.get('angle', 35))
CT = {5120: 'i1', 5121: 'u1', 5122: 'i2', 5123: 'u2', 5125: 'u4', 5126: 'f4'}
NC = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}


def load(path):
    b = open(path, 'rb').read()
    n = struct.unpack('<I', b[12:16])[0]
    j = json.loads(b[20 : 20 + n])
    bin_ = b[28 + n :]

    def acc(i):
        a = j['accessors'][i]
        v = j['bufferViews'][a['bufferView']]
        o = v.get('byteOffset', 0) + a.get('byteOffset', 0)
        c = NC[a['type']]
        t = np.dtype('<' + CT[a['componentType']])
        st = v.get('byteStride') or t.itemsize * c
        if st == t.itemsize * c:
            return np.frombuffer(bin_, t, a['count'] * c, o).reshape(-1, c)
        return np.stack([np.frombuffer(bin_, t, c, o + k * st) for k in range(a['count'])])

    def mat(nd):
        if 'matrix' in nd:
            return np.array(nd['matrix']).reshape(4, 4).T
        x, y, z, w = nd.get('rotation', [0, 0, 0, 1])
        s = np.array(nd.get('scale', [1, 1, 1]))
        M = np.eye(4)
        M[:3, :3] = (
            np.array(
                [
                    [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                    [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                    [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
                ]
            )
            * s
        )
        M[:3, 3] = nd.get('translation', [0, 0, 0])
        return M

    out = []

    def walk(i, M):
        nd = j['nodes'][i]
        W = M @ mat(nd)
        if 'mesh' in nd:
            for p in j['meshes'][nd['mesh']]['primitives']:
                V = acc(p['attributes']['POSITION']).astype('f8') @ W[:3, :3].T + W[:3, 3]
                F = acc(p['indices']).reshape(-1, 3).astype(int) if 'indices' in p else np.arange(len(V)).reshape(-1, 3)
                out.append(
                    (nd.get('name', '?'), j['materials'][p['material']]['name'] if 'material' in p else '-', V, F)
                )
        for c in nd.get('children', []):
            walk(c, W)

    for r in j['scenes'][j.get('scene', 0)]['nodes']:
        walk(r, np.eye(4))
    return out


def edges(V, F):
    """Open edges and hard creases of one piece of mesh (one material within one part). Vertices are merged by position
    first, so that UV seams are not mistaken for edges.
    """
    q = np.round(V * 2e4).astype('i8')
    u, inv = np.unique(q, axis=0, return_inverse=True)
    inv = inv.reshape(-1)
    P = np.zeros((len(u), 3))
    P[inv] = V
    f = inv[F]
    f = f[(f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2])]
    if not len(f):
        return np.zeros((0, 2, 3))
    N = np.cross(P[f[:, 1]] - P[f[:, 0]], P[f[:, 2]] - P[f[:, 0]])
    N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-12
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    t = np.tile(np.arange(len(f)), 3)
    e = np.sort(e, 1)
    o = np.lexsort((e[:, 1], e[:, 0]))
    e, t = e[o], t[o]
    same = np.r_[False, (e[1:] == e[:-1]).all(1)]
    start = np.flatnonzero(~same)
    cnt = np.diff(np.r_[start, len(e)])
    a = start[cnt == 1]
    b = start[cnt == 2]
    hard = b[np.abs((N[t[b]] * N[t[b + 1]]).sum(1)) < np.cos(np.radians(ANG))] if len(b) else b
    k = np.r_[a, hard].astype(int)
    return P[e[k]]


def seg(p, S):  # Distance from a point to a batch of segments
    a, d = S[:, 0], S[:, 1] - S[:, 0]
    t = np.clip(((p - a) * d).sum(1) / ((d * d).sum(1) + 1e-15), 0, 1)
    c = a + d * t[:, None]
    r = ((c - p) ** 2).sum(1)
    i = r.argmin()
    return r[i] ** 0.5, c[i], i


class Near:  # Coarse filter by "center + radius" first, then exact math only for the few candidates that can be nearest
    def __init__(s, X):
        s.X = X.astype('f4')
        s.m = s.X.mean(1)
        s.r = np.sqrt(((s.X - s.m[:, None]) ** 2).sum(2).max(1))

    def pick(s, p):
        d = np.sqrt(((s.m - p.astype('f4')) ** 2).sum(1))
        return np.flatnonzero(d - s.r <= (d + s.r).min() + 1e-6)

    def seg(s, p):
        I = s.pick(p)
        r, c, i = seg(p, s.X[I].astype('f8'))
        return r, c, I[i]

    def tri(s, p):
        I = s.pick(p)
        a, b, c = np.moveaxis(s.X[I].astype('f8'), 1, 0)
        n = np.cross(b - a, c - a)
        L = np.linalg.norm(n, axis=1)
        ok = L > 1e-12
        n[ok] /= L[ok, None]
        h = ((p - a) * n).sum(1)
        q = p - n * h[:, None]
        ins = (
            ok
            & ((np.cross(b - a, q - a) * n).sum(1) >= -1e-12)
            & ((np.cross(c - b, q - b) * n).sum(1) >= -1e-12)
            & ((np.cross(a - c, q - c) * n).sum(1) >= -1e-12)
        )
        best = (1e9, None, -1)
        if ins.any():
            k = np.flatnonzero(ins)[np.abs(h[ins]).argmin()]
            best = (abs(h[k]), q[k], I[k])
        r, e, i = seg(p, np.concatenate([np.stack([a, b], 1), np.stack([b, c], 1), np.stack([c, a], 1)]))
        return (r, e, I[i % len(I)]) if r < best[0] else best


parts = [x for g in A[1].split(',') for x in load(g)]
T = np.concatenate([V[F] for _, _, V, F in parts])
TL = [(n, m) for n, m, _, F in parts for _ in range(len(F))]
E, EL = [], []
for n, m, V, F in parts:
    s = edges(V, F)
    E.append(s)
    EL += [(n, m)] * len(s)
E = np.concatenate(E)
NT, NE = Near(T), Near(E)
rows = []
for k, v in pts.items():
    if k.endswith('#r') or v['err_mm'] > emax or (only and not any(k.startswith(o) for o in only)):
        continue
    p = np.array(v['p'])
    ds, cs, i = NT.tri(p)
    de, ce, je = NE.seg(p)
    g = (p - ce) if de < 0.12 else (p - cs)
    if max(ds, de) * 1000 < lo:
        continue
    rows.append((k, v['err_mm'], ds * 1000, de * 1000, g * 1000, TL[i], EL[je], v.get('note', '')))
rows.sort(key=lambda r: -r[3])
print(f"{'point':14}{'own err':>8}{'face':>7}{'edge':>7}   move out/up/fwd (mm)   nearest face | nearest edge | note")
for r in rows:
    print(
        f'{r[0]:14}{r[1]:8.0f}{r[2]:7.0f}{r[3]:7.0f}   {r[4][0]:+5.0f} {r[4][1]:+5.0f} {r[4][2]:+5.0f}   '
        f'{r[5][0]}·{r[5][1][2:]} | {r[6][0]}·{r[6][1][2:]} | {r[7][:46]}'
    )
if rows:
    a = np.array([[r[2], r[3]] for r in rows])
    print(f'{len(rows)} points')
    for i, name in enumerate(('face', 'edge')):
        print(f'  {name}: median {np.median(a[:, i]):.0f} mm, 90th percentile {np.percentile(a[:, i], 90):.0f} mm')
