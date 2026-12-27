"""Alignment: find the four wheels, use them to work out heading, up direction, scale and translation, and place the
model in the contract's coordinates (wheelbase 2.779 m, origin directly below the midpoint between the axles).
"""

import itertools, re
import numpy as np
import ic_spec as S
from ic_geom import by_group, components, group_stats, round_fit, unit

REF = dict(
    wheelbase=S.WHEELBASE,
    front=S.WHEELS['FL'],
    rear=S.WHEELS['RL'],
    length=S.LENGTH,
    width=S.WIDTH,
    height=S.HEIGHT,
    zf=S.ZF,
    zr=S.ZR,
)
AXN = ['+x', '-x', '+y', '-y', '+z', '-z']


LOD = re.compile(r'(?:(?<![A-Za-z])lod|(?<![A-Z])LOD)[ _-]?(\d|[A-D](?![A-Za-z]))')  # Matches LOD0, lod_1, Geo_lodA


def spare_objects(objs):
    """Find redundant objects. Models that come from games often stack several levels of detail and collision meshes in
    the same place; only the most detailed set is kept. Returns {object index: reason}.
    """
    out, lods, best = {}, {}, {}
    for i, o in enumerate(objs):
        names = [o['name'], *o.get('path', [])[::-1]]
        if any(re.search(r'^(ucx|ubx|ucp|usp)_|collision|collider', n.lower()) for n in names):
            out[i] = 'a collision mesh, not meant to be seen'
            continue
        for n in names:
            if m := LOD.search(n):
                k = re.sub(r'[\W_\d]+$', '', n[: m.start()] + n[m.end() :]).lower()
                v = 'ABCD'.find(m[1]) if m[1].isalpha() else int(m[1])
                lods[i] = k, v
                best[k] = min(best.get(k, 9), v)
                break
    out.update(
        {
            i: f'a low-detail stand-in (LOD{v}), the more detailed LOD{best[k]} is there too'
            for i, (k, v) in lods.items()
            if v > best[k]
        }
    )
    return out


def junk_objects(s, objs):
    """Find objects that are not part of the car, such as the ground, a backdrop sphere or a display stand. Returns
    {object index: reason}.
    """
    out = spare_objects(objs)
    n = len(objs)
    st = group_stats(s, s.obj, n)
    lo, hi, cnt = st['lo'], st['hi'], st['count'].astype(float)
    live = cnt > 0
    live[list(out)] = False
    if not live.any():
        out = {}
        live = cnt > 0
    for _ in range(12):
        ids = np.where(live)[0]
        if len(ids) < 2:
            break
        d = np.linalg.norm(hi - lo, axis=1)
        d[~live] = -1
        i = int(np.argmax(d))
        o = ids[ids != i]
        L, H = lo[o].min(0), hi[o].max(0)
        dd = np.linalg.norm(H - L)
        if d[i] > 1.25 * dd and cnt[i] < 0.10 * cnt[live].sum():
            out[i] = 'much larger than everything else put together, looks like a floor or a backdrop'
            live[i] = False
            continue
        e = hi[ids] - lo[ids]
        car = np.ptp(np.stack([lo[ids].min(0), hi[ids].max(0)]), 0).max()
        hit = None
        for k, i in enumerate(ids):
            a = int(np.argmin(e[k]))
            b = [x for x in range(3) if x != a]
            if e[k][a] < 0.004 * car and e[k][b].min() > 0.32 * car and cnt[i] < 400:
                o = ids[ids != i]
                if lo[i][a] <= lo[o].min(0)[a] + 0.012 * car or hi[i][a] >= hi[o].max(0)[a] - 0.012 * car:
                    hit = i
                    break
        if hit is None:
            break
        out[hit] = 'a large flat sheet at the very edge, looks like a floor or a shadow plane'
        live[hit] = False
    return out


def clusters(s, isl, key, n, margin):
    """Cluster islands that share a key (material or object) and have touching bounding boxes. Handles wheels whose
    tread blocks and spokes are all separate pieces.
    """
    out = []
    st = group_stats(s, isl, n)
    lab = np.full(n, -1)
    lab[isl] = key
    for k in np.unique(lab[lab >= 0]):
        i = np.where(lab == k)[0]
        if not 4 <= len(i) <= 6000:
            continue
        lo, hi = st['lo'][i] - margin, st['hi'][i] + margin
        big = np.linalg.norm(hi - lo, axis=1)
        keep = big < np.median(big) * 30 + 40 * margin
        i, lo, hi = i[keep], lo[keep], hi[keep]
        pr = []
        for a in range(0, len(i), 500):
            t = np.all((lo[a : a + 500, None] < hi[None]) & (hi[a : a + 500, None] > lo[None]), 2)
            q = np.argwhere(t)
            pr.append(q + [a, 0])
        c = components(len(i), np.concatenate(pr) if pr else np.zeros((0, 2), int))
        [out.append(i[c == g]) for g in range(c.max() + 1) if (c == g).sum() > 1]
    return out


def round_things(s, size):
    """Everything that is as round as a wheel: [(center, radius, axis, width, roundness error, array of face
    indices)]
    """
    n = int(s.isl.max()) + 1
    st = group_stats(s, s.isl, n)
    o, q = by_group(s.isl, n)
    out = []

    def test(faces, C):
        w, V = np.linalg.eigh(C)
        w = np.maximum(w, 0)
        if w[1] <= 0:
            return
        # Disc-shaped (wheel, brake disc): the two larger principal axes are equal and the smallest one is the rotation
        # axis; wide tires are allowed too
        if w[2] / w[1] > 1.16:
            return
        P = s.used(faces)
        c, r, e, a0, a1 = round_fit(P, V[:, 0])
        if e < 0.035 and 0.04 * size < 2 * r < 0.30 * size and 0.03 < (a1 - a0) / (2 * r) < 0.85:
            out.append((c, r, V[:, 0], a1 - a0, e, faces))

    for i in np.where(st['count'] > 20)[0]:
        d = st['hi'][i] - st['lo'][i]
        if 0.03 * size < np.sort(d)[1] and d.max() < 0.34 * size:
            test(o[q[i] : q[i + 1]], st['cov'][i])
    if len(out) < 40:
        for key in (s.mat, s.obj):
            for g in clusters(s, s.isl, key, n, 0.004 * size):
                f = np.concatenate([o[q[i] : q[i + 1]] for i in g])
                lo, hi = st['lo'][g].min(0), st['hi'][g].max(0)
                if 0.06 * size < np.sort(hi - lo)[1] and (hi - lo).max() < 0.34 * size:
                    test(f, group_stats(s.take(f), np.zeros(len(f), int), 1)['cov'][0])
    return out


def pick_four(rounds, size):
    """Pick the four wheels from the round things: the four that form a rectangle. Returns the pairs [(i,j),(k,l)], each
    on one axle, together with the cost.
    """
    rounds = sorted(rounds, key=lambda t: -t[1])
    pos = []
    for t in rounds:  # Of concentric ones, keep only the largest (the tire covers the rim and the brake disc)
        if all(
            np.linalg.norm(np.cross(t[0] - p[0], p[2])) > 0.5 * p[1] or abs((t[0] - p[0]) @ p[2]) > 1.2 * p[1]
            for p in pos
        ):
            pos.append(t)
        if len(pos) >= 22:
            break
    best = None
    for c in itertools.combinations(range(len(pos)), 4):
        p = [pos[i] for i in c]
        r = np.array([q[1] for q in p])
        if r.min() < 0.82 * r.max():
            continue
        C = np.array([q[0] for q in p])
        for (i, j), (k, l) in (((0, 1), (2, 3)), ((0, 2), (1, 3)), ((0, 3), (1, 2))):
            a, b = C[i] - C[j], C[k] - C[l]
            ta, tb = np.linalg.norm(a), np.linalg.norm(b)
            if min(ta, tb) < 1e-9:
                continue
            if a @ b < 0:
                k, l = l, k
                b = -b
            if a @ b < 0.995 * ta * tb:
                continue
            ax = unit(a / ta + b / tb)
            w = (C[i] + C[j]) / 2 - (C[k] + C[l]) / 2
            wb = np.linalg.norm(w - (w @ ax) * ax)
            tr = (ta + tb) / 2
            R = r.mean()
            if wb < 2.2 * R or abs(w @ ax) > 0.25 * R or min(abs(q[2] @ ax) for q in p) < 0.7:
                continue
            cost = (
                abs(ta - tb) / R * 0.5
                + abs(w @ ax) / R
                + 1.5 * abs(np.log(wb / (2 * R) / 3.88))
                + 1.5 * abs(np.log(tr / wb / 0.611))
                + r.std() / R
            )
            if best is None or cost < best[0]:
                best = (cost, [(i, j), (k, l)], [pos[x] for x in c])
    return best


def matrix(left, up, front, scale, origin):
    M = np.eye(4)
    R = np.stack([left, up, front])
    M[:3, :3] = scale * R
    M[:3, 3] = -scale * R @ origin
    return M


def snap(v, deg):
    """Treat anything within deg degrees of a coordinate axis as exactly aligned with it"""
    k = int(np.argmax(np.abs(v)))
    e = np.zeros(3)
    e[k] = np.sign(v[k])
    return e if v @ e > np.cos(np.radians(deg)) else None


def name_of(v):
    k = int(np.argmax(np.abs(v)))
    return AXN[2 * k + (v[k] < 0)] if abs(v[k]) > 0.9999 else np.round(v, 4).tolist()


def front_votes(s, objs, mats, wheels, zf_guess):
    """Collect evidence for and against the current assumption that +z is the front of the car. wheels: name -> (center,
    radius, width). Returns [(score, description)].
    """
    v = []
    T = s.tri()
    c = T.mean(1)
    A = s.area()
    f, r = [(wheels[a][1] + wheels[b][1]) / 2 for a, b in (('FL', 'FR'), ('RL', 'RR'))]
    d = (r - f) / max(r, f)
    if abs(d) > 0.012:
        v.append((np.sign(d) * min(3, abs(d) * 60), f'rear wheel radius {d * 100:+.1f}% compared with the front'))
    f, r = [(wheels[a][2] + wheels[b][2]) / 2 for a, b in (('FL', 'FR'), ('RL', 'RR'))]
    d = (r - f) / max(r, f)
    if abs(d) > 0.04:
        v.append((np.sign(d) * min(2.5, abs(d) * 12), f'rear wheel width {d * 100:+.0f}% compared with the front'))
    zs = c[:, 2]
    lo, hi = np.quantile(zs, [0.002, 0.998])
    body = np.abs(c[:, 0]) < 0.55

    def top(a, b):
        m = body & (zs > a) & (zs < b)
        return np.quantile(c[m, 1], 0.97) if m.sum() > 5 else np.nan

    e = [(top(hi - 0.55, hi - 0.12), top(lo + 0.12, lo + 0.55))]
    if np.isfinite(e[0]).all():
        h, t = e[0]
        v.append(
            (
                np.clip((t - h) * 12, -3, 3),
                f'one end is {h:.2f} m high, the other {t:.2f} m (the lower one is the front)',
            )
        )
    for i, m in enumerate(mats):  # Materials that glow red or are named like taillights should be at the rear
        g = s.mat == i
        if not g.any():
            continue
        z = np.average(zs[g], weights=A[g] + 1e-12)
        n = m.name.lower()
        base = np.asarray(m.emit) if max(m.emit) > 0.05 else np.asarray(m.base)
        if abs(z) < 1.5:
            continue
        if re.search(r'(?<!de)tail|brake.?light|stop.?lamp|rear.?l', n):
            v.append((-2 * np.sign(z), f'"{m.name}" is at z={z:+.1f}'))
        elif re.search(r'head.?(light|lamp)|front.?l|drl', n):
            v.append((2 * np.sign(z), f'"{m.name}" is at z={z:+.1f}'))
        elif max(m.emit) > 0.05 and base[0] > 3 * max(base[1], base[2], 0.01):
            v.append((-1.5 * np.sign(z), f'red glowing material "{m.name}" is at z={z:+.1f}'))
    for i, o in enumerate(objs):
        n = o['name'].lower()
        k = (
            1
            if re.search(r'front|hood|bonnet', n)
            else -1
            if re.search(r'rear(?!.?view)|spoiler|(?<![a-z])wing(?!.?mirror)|diffus|exhaust', n)
            else 0
        )
        g = s.obj == i
        if k and g.any():
            z = np.average(zs[g], weights=A[g] + 1e-12)
            if abs(z) > 1.2:
                v.append((k * 0.8 * np.sign(z), f'"{o["name"]}" is at z={z:+.1f}'))
    return v


def align(s, objs, mats, log=print):
    """Align the model. Returns dict(matrix, wheels, table, confidence, why, ...). The ground and other clutter must
    already be gone from s; s is not modified here.
    """
    ext = np.ptp(s.used(), axis=0)
    size = ext.max()
    rounds = round_things(s, size)
    best = pick_four(rounds, size)
    if best is None:
        return fallback(s, rounds)
    cost, pairs, p = best
    C = np.array([q[0] for q in p])
    R = np.array([q[1] for q in p])
    (i, j), (k, l) = pairs
    lat = unit(unit(C[i] - C[j]) + unit(C[k] - C[l]))
    fr = (C[i] + C[j]) / 2 - (C[k] + C[l]) / 2
    fr = unit(fr - (fr @ lat) * lat)
    up = np.cross(fr, lat)
    A = s.area()
    body = (s.centers() * A[:, None]).sum(0) / A.sum()
    if (body - C.mean(0)) @ up < 0:
        up, lat = -up, -lat
    # Front and rear wheels differ in size, so the line through the wheel centers is slightly pitched; use the ground
    # contact points to determine "up"
    for _ in range(3):
        G = C - R[:, None] * up
        f2 = (G[i] + G[j]) / 2 - (G[k] + G[l]) / 2
        f2 = unit(f2 - (f2 @ lat) * lat)
        up = np.cross(f2, lat)
        fr = f2
    su = snap(up, 1.0)
    note = 'the car is parallel to the axes of the source file'
    if su is not None:
        fr = unit(fr - (fr @ su) * su)
        sf = snap(fr, 0.6)
        up = su
        if sf is not None:
            fr = sf
        else:
            note = 'the front of the car is at an angle to the axes, turned straight using the wheel centers'
    else:
        note = 'the car is tilted, straightened using the contact points of the four wheels'
    lat = np.cross(up, fr)
    origin = C.mean(0)

    def build(fr, lat):
        order = {}
        for x in range(4):
            z = 'F' if (C[x] - origin) @ fr > 0 else 'R'
            order[z + ('L' if (C[x] - origin) @ lat > 0 else 'R')] = x
        wb = ((C[order['FL']] + C[order['FR']]) / 2 - (C[order['RL']] + C[order['RR']]) / 2) @ fr
        sc = REF['wheelbase'] / wb
        low = np.mean([np.quantile(s.used(q[5]) @ up, 0.001) for q in p])
        o = origin + (np.array([C[order[a]] @ fr for a in order]).mean() - origin @ fr) * fr
        o = o - ((o @ up) - low) * up
        M = matrix(lat, up, fr, sc, o)
        wh = {
            a: (
                M[:3, :3] @ C[x] + M[:3, 3],
                R[x] * sc,
                p[x][3] * sc,
                float(np.degrees(np.arccos(min(1, abs(p[x][2] @ lat))))),
                p[x][4],
            )
            for a, x in order.items()
        }
        return M, wh, sc

    M, wh, sc = build(fr, lat)
    t = s.take(slice(None)).transform(M)
    votes = front_votes(t, objs, mats, wh, 1)
    total = sum(v for v, _ in votes)
    if total < 0:
        fr, lat = -fr, -lat
        M, wh, sc = build(fr, lat)
        t = s.take(slice(None)).transform(M)
        votes = front_votes(t, objs, mats, wh, 1)
        total = sum(v for v, _ in votes)
    lo, hi = t.used().min(0), t.used().max(0)
    conf = float(np.clip(1 - cost / 2.5, 0.3, 0.97))
    fc = float(np.clip(0.5 + abs(total) / 8, 0.5, 0.99))
    tab = residuals(wh, lo, hi)
    return dict(
        matrix=M,
        scale=float(sc),
        up=name_of(up),
        front=name_of(fr),
        left=name_of(lat),
        wheels=wh,
        table=tab,
        confidence=round(conf, 2),
        front_confidence=round(fc, 2),
        why=[note] + [f'{w} ({v:+.1f})' for v, w in sorted(votes, key=lambda x: -abs(x[0]))[:6]],
        bbox=(lo, hi),
    )


def fallback(s, rounds):
    """Guess from the bounding box when the four wheels cannot be found: the longest side is front-to-back, the shortest
    is up-down. Only a starting point; the user has to supply the wheel centers.
    """
    P = s.used()
    e = np.ptp(P, axis=0)
    f, u = int(np.argmax(e)), int(np.argmin(e))
    up, fr = np.eye(3)[u], np.eye(3)[f]
    A = s.area()
    c = (s.centers() * A[:, None]).sum(0) / A.sum()
    mid = (P.min(0) + P.max(0)) / 2
    if c[u] > mid[u] + 0.02 * e[u]:
        up = -up  # The side with more surface (underbody, wheels) is usually the bottom
    lat = np.cross(up, fr)
    sc = REF['length'] / e[f]
    o = mid.copy()
    o -= ((o @ up) - (P @ up).min()) * up
    M = matrix(lat, up, fr, sc, o)
    Q = P @ M[:3, :3].T + M[:3, 3]
    wh = {
        a + b: (np.array([(1 if b == 'L' else -1) * REF[x][0], REF[x][1], REF[x][2]]), REF[x][3], REF[x][4], 0.0, 0.0)
        for a, x in (('F', 'front'), ('R', 'rear'))
        for b in 'LR'
    }
    return dict(
        matrix=M,
        scale=float(sc),
        up=name_of(up),
        front=name_of(fr),
        left=name_of(lat),
        wheels=wh,
        table=residuals(wh, Q.min(0), Q.max(0)),
        confidence=0.15,
        front_confidence=0.5,
        why=[
            f'could not find four round wheels in a rectangle (round shapes found: {len(rounds)}), guessed from the bounding box; fill in the four wheel centers in align.wheel_points in map.json'
        ],
        bbox=(Q.min(0), Q.max(0)),
    )


def from_points(s, pts, up=None):
    """Compute the alignment matrix directly from four wheel centers given by the user (source file coordinates, labeled
    FL FR RL RR, in any order)
    """
    C = {k: np.asarray(v, float) for k, v in pts.items()}
    fr = (C['FL'] + C['FR']) / 2 - (C['RL'] + C['RR']) / 2
    lat = unit((C['FL'] - C['FR']) + (C['RL'] - C['RR']))
    fr0 = fr - (fr @ lat) * lat
    u = np.cross(unit(fr0), lat)
    su = snap(u, 2.0) if up is None else np.asarray(up, float)
    if su is not None:
        u = su
        fr0 = fr - (fr @ u) * u
    fr = unit(fr0)
    lat = np.cross(u, fr)
    sc = REF['wheelbase'] / (((C['FL'] + C['FR']) / 2 - (C['RL'] + C['RR']) / 2) @ fr)
    o = sum(C.values()) / 4
    low = np.quantile(s.used() @ u, 0.0005)
    o = o - ((o @ u) - low) * u
    return matrix(lat, u, fr, sc, o)


def residuals(wh, lo, hi):
    """Compare with the contract dimensions item by item: [(name, model, contract, difference)], in meters"""
    F, B = REF['front'], REF['rear']
    a = lambda k, i: np.mean([wh[k + 'L'][i], wh[k + 'R'][i]])
    c = lambda k, i: wh[k][0][i]
    r = []
    r.append(('wheelbase', (c('FL', 2) + c('FR', 2) - c('RL', 2) - c('RR', 2)) / 2, REF['wheelbase']))
    r.append(('front wheel x', (c('FL', 0) - c('FR', 0)) / 2, F[0]))
    r.append(('rear wheel x', (c('RL', 0) - c('RR', 0)) / 2, B[0]))
    r.append(('front wheel y', (c('FL', 1) + c('FR', 1)) / 2, F[1]))
    r.append(('rear wheel y', (c('RL', 1) + c('RR', 1)) / 2, B[1]))
    r.append(('front wheel radius', a('F', 1), F[3]))
    r.append(('rear wheel radius', a('R', 1), B[3]))
    r.append(('front wheel width', a('F', 2), F[4]))
    r.append(('rear wheel width', a('R', 2), B[4]))
    r.append(('left-right asymmetry', max(abs(c('FL', i) + (1 if i == 0 else -1) * c('FR', i)) for i in range(3)), 0.0))
    r.append(('front end z', hi[2], REF['zf']))
    r.append(('rear end z', lo[2], REF['zr']))
    r.append(('height', hi[1], REF['height']))
    r.append(('width (with mirrors)', hi[0] - lo[0], 2.20))
    return [(n, round(float(m), 4), t, round(float(m - t), 4)) for n, m, t in r]
