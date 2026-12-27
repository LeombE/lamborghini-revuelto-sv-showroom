"""Openable doors: cut along the outline when the door skin is not a separate piece; add the door's thickness, the door
edge, the side walls of the door opening and the closing panel at its front.
"""

import numpy as np
from scipy import ndimage
import ic_draw as D
from ic_geom import face_pairs, in_poly, patches, resmooth, slice_polygon
from ic_guess import PID, belt_y, door_mask, vane_mask

SEAL = 'M_black'  # Material for the door edge, the door opening and the closing panel
LIP = 0.025  # Width of the edge strip that keeps the skin's material before turning black, as on the real car


def shoot_side(s, sel, sg, size=(1500, 900)):
    g = D.Scene(s, sel)
    cam, idx = g.shoot(dict(pos=(9 * sg, 0.62, 0.35), at=(0, 0.62, 0.35), height=1.2, fit=False), size)
    g.close()
    return cam, idx


def coverage(c, side, sg):
    """How much of the outermost layer inside the door outline (not counting glass and side mirror) is already a
    separate door part
    """
    s = c.s
    skip = c.glass_faces() | np.isin(s.part, [PID[f'mirror_{side}'], PID['drop']])
    cam, idx = shoot_side(s, ~skip, sg)
    y, x, f, p, w, d = D.hits(s, cam, idx)
    below = p[:, 1] < belt_y(c.belt, p[:, 2]) + 0.01
    m = in_poly(c.outline, p[:, [2, 1]]) & below
    return (
        float(np.isin(s.part[f[m]], [PID[f'door_{side}'], PID[f'handle_{side}'], PID[f'doorcard_{side}']]).mean())
        if m.any()
        else 0.0
    )


def raised(outline, belt, up=0.22):
    """Outline for cutting the glass: the stretch along the top of the window is raised so that no strip is cut off. The
    slanted front edge down the A-pillar stays as it is, because raising it would cut into the windshield.
    """
    return [(z, y + up if y > belt_y(belt, z) + 0.02 and z < 0.6 else y) for z, y in outline]


def split(c, side, sg, crease, log):
    """Cut out the part of the body that belongs to the door. The surface is first split into patches along its creases:
    patches that lie entirely inside the door are taken whole (which follows the model's own shut lines), and only
    patches that cross the boundary are cut along the outline.
    """
    s = c.s
    A = s.area()
    gl = c.glass_faces()
    src = np.isin(s.part, [PID['body'], PID['details']])
    x = s.centers()[:, 0] * sg
    cand = src & (x > 0.45)
    ids, lab = patches(s, cand, crease)
    if not len(ids):
        return dict(whole=0, cut=0)
    n = lab.max() + 1
    full = np.full(len(s), -1)
    full[ids] = lab
    m, dep = door_mask(s, c.sv, sg, c.outline, c.belt, grow=0)
    C = s.centers()
    up = C[:, 1] > belt_y(c.belt, C[:, 2]) + 0.012
    f = lambda k: np.bincount(lab, A[ids] * k[ids], n)
    tot = np.maximum(f(np.ones(len(s), bool)), 1e-12)
    inn = f(m)
    low = f(m & ~up)
    mv = m | vane_mask(s, sg, dep, full, n)
    fr = f(mv) / tot
    pg = np.zeros(n, bool)
    pg[lab[gl[ids]]] = True
    pg &= f(np.abs(s.normals()[:, 0])) / tot > 0.5
    whole = (fr > 0.90) | (fr > 0.6) & (tot < 0.012)
    cut = ~whole & (inn > 0.0004) & (fr > 0.02) & (pg | (low > 2 * (inn - low)))
    before = len(s)
    near = np.isin(full, np.where(cut)[0]) & (np.nan_to_num(dep, nan=9) < 0.36)
    s.part[np.isin(full, np.where(whole)[0]) & mv] = PID[f'door_{side}']
    wf = np.isin(full, np.where(whole)[0])
    s.part[wf & src & (np.nan_to_num(dep, nan=9) < 0.12)] = PID[f'door_{side}']
    if near.any():
        g = near & gl
        h = near & ~gl
        par = slice_polygon(s, h, c.outline)
        g, h = g[par], h[par]
        ol = raised(c.outline, c.belt)
        if g.any():
            par = slice_polygon(s, g, ol)
            g, h = g[par], h[par]
        m2, _ = door_mask(s, c.sv, sg, c.outline, c.belt, grow=0)
        Q = s.centers()[:, [2, 1]]
        s.part[(h & m2) | (g & in_poly(ol, Q))] = PID[f'door_{side}']
    return dict(whole=int(whole.sum()), cut=int(cut.sum()), extra=len(s) - before)


def open_edges(s, sel):
    """Edges used only once among the selected faces. Returns (face index, start point, end point), in the winding
    direction of the face.
    """
    ids = np.where(sel)[0]
    if not len(ids):
        return np.zeros(0, int), np.zeros(0, int), np.zeros(0, int)
    _, _, op = face_pairs(s.edges(ids))
    k = np.where(op)[0]
    f, e = ids[k // 3], k % 3
    return f, s.F[f, e], s.F[f, (e + 1) % 3]


def wall(s, f, a, b, target, mat_of, part, lip=LIP):
    """Extrude side walls inward from the open edges: first a narrow strip in the skin's material, then a black one.
    target(P) says where each point ends up on the inside. Returns the new faces.
    """
    A, B = s.P[a], s.P[b]
    ta, tb = target(A), target(B)
    L = np.maximum(np.linalg.norm(ta - A, axis=1), np.linalg.norm(tb - B, axis=1))
    k = (L > 0.006) & (np.linalg.norm(A - B, axis=1) > 1e-5)
    f, A, B, ta, tb, L = f[k], A[k], B[k], ta[k], tb[k], L[k]
    if not len(f):
        return np.zeros(0, int)
    q = np.minimum(lip / L, 1)[:, None]
    A1, B1 = A + (ta - A) * q, B + (tb - B) * q
    new = [
        s.add(
            np.concatenate([np.stack([B, A, A1], 1), np.stack([B, A1, B1], 1)]),
            mat=np.r_[s.mat[f], s.mat[f]],
            use=np.r_[s.use[f], s.use[f]],
            part=part,
            obj=np.r_[s.obj[f], s.obj[f]],
        )
    ]
    r = q[:, 0] < 0.999
    if r.any():
        new.append(
            s.add(
                np.concatenate([np.stack([B1[r], A1[r], ta[r]], 1), np.stack([B1[r], ta[r], tb[r]], 1)]),
                mat=0,
                use=mat_of,
                part=part,
            )
        )
    return np.concatenate(new)


def inner_x(y, x):
    """|x| of the door's inner surface: just behind the door card (0.74); near the sill it moves outward to clear the
    sill
    """
    return np.maximum(np.minimum(np.where(y > 0.335, 0.775, 0.775 + (0.335 - y) * 1.7), x - 0.018), 0.3)


def smooth_new(s, new):
    """Weld the points of the newly added side walls among themselves, then compute smooth normals"""
    if not len(new):
        return
    from ic_geom import weld

    v = np.unique(s.F[new])
    w, P = weld(s.P[v], 2e-5)
    r = np.full(len(s.P), -1)
    r[v] = w + len(s.P)
    s.P = np.concatenate([s.P, P])
    s.F[new] = r[s.F[new]]
    s.isl[new] = s.isl.max() + 1
    m = np.zeros(len(s), bool)
    m[new] = True
    resmooth(s, m, 35)


def thicken(c, side, sg, log):
    """Give the door thickness: extrude the open edges of the skin inward to form the door edge, then close the inside
    with a panel
    """
    s = c.s
    gl = c.glass_faces()
    door = np.isin(s.part, [PID[f'door_{side}'], PID[f'handle_{side}']]) & ~gl
    if not door.any():
        return dict(inner=False)
    g = D.Scene(s, np.isin(s.part, [PID[f'door_{side}'], PID[f'doorcard_{side}'], PID[f'handle_{side}']]) & ~gl)
    cam, idx = g.shoot(dict(pos=(0, 0.62, 0.35), at=(9 * sg, 0.62, 0.35), height=1.2, fit=False), (900, 540))
    g.close()
    y, x, f, p, w, d = D.hits(s, cam, idx)
    back = float((((s.normals(f) * d).sum(1) > 0) & (s.part[f] == PID[f'door_{side}'])).mean()) if len(f) else 1.0
    need = back > 0.3
    if not need:
        return dict(inner=False, back=round(back, 2))
    C = s.centers()
    dep = c.sv.outer(sg, C[:, 2], C[:, 1]) - C[:, 0] * sg
    skin = door & (np.nan_to_num(dep) < 0.06) & (C[:, 1] < belt_y(c.belt, C[:, 2]) + 0.05)
    target = lambda P: np.stack([sg * inner_x(P[:, 1], P[:, 0] * sg), P[:, 1], P[:, 2]], 1)
    f, a, b = open_edges(s, door)
    k = skin[f]
    n0 = len(s)
    fn = s.normals()
    new = wall(s, f[k], a[k], b[k], target, c.use_id(SEAL), PID[f'door_{side}'])
    plate = np.where(skin & (fn[:, 0] * sg > 0.15))[0]
    T = s.tri(plate)
    Q = target(T.reshape(-1, 3)).reshape(T.shape)
    s.add(Q[:, ::-1], mat=0, use=c.use_id(SEAL), part=PID[f'door_{side}'])
    smooth_new(s, new)
    return dict(inner=True, back=round(back, 2), added=len(s) - n0)


def jamb(c, side, sg, log):
    """Door opening: extrude side walls inward from the body's open edges along the shut line, sloping up at the sill;
    if nothing covers the front of the opening (A-pillar base, behind the wheel arch), add a closing panel
    """
    s = c.s
    gl = c.glass_faces()
    door = np.isin(s.part, [PID[f'door_{side}'], PID[f'handle_{side}']])
    cam, idx = shoot_side(s, door, sg)
    if not (idx >= 0).any():
        return dict(jamb=0)
    out = ndimage.distance_transform_edt(idx < 0) * (cam.height / cam.h)
    f, a, b = open_edges(s, (s.part == PID['body']) & ~gl)
    M = (s.P[a] + s.P[b]) / 2
    px, _ = cam.project(M)
    i, j = np.clip(px[:, 1].astype(int), 0, cam.h - 1), np.clip(px[:, 0].astype(int), 0, cam.w - 1)
    dep = c.sv.outer(sg, M[:, 2], M[:, 1]) - M[:, 0] * sg
    k = (
        (M[:, 0] * sg > 0.5)
        & (out[i, j] < 0.022)
        & (np.nan_to_num(dep) < 0.05)
        & (M[:, 1] < belt_y(c.belt, M[:, 2]) + 0.03)
    )

    def target(P):
        x = P[:, 0] * sg
        low = np.clip((0.31 - P[:, 1]) / 0.06, 0, 1)
        xi = np.where(P[:, 1] > 0.30, 0.748, 0.752)
        xi = np.minimum(xi, x - 0.01)
        return np.stack([xi * sg, P[:, 1] + low * np.clip((x - xi) * 0.48, 0, 0.11), P[:, 2]], 1)

    n0 = len(s)
    new = wall(s, f[k], a[k], b[k], target, c.use_id(SEAL), PID['body'])
    smooth_new(s, new)
    r = dict(jamb=int(k.sum()), added=len(s) - n0)
    # Closing panel: the area inside the door outline and ahead of the slanted line (on the real car, a black inner
    # fender liner)
    keep = ~c.glass_faces() & ~np.isin(
        s.part, [PID[p] for p in ('drop', f'door_{side}', f'handle_{side}', f'doorcard_{side}', f'mirror_{side}')]
    )
    cam, idx = shoot_side(s, keep, sg)
    line = lambda q: q[:, 0] > 0.70 + (q[:, 1] - 0.20) * 0.42
    yy, xx = np.mgrid[0 : cam.h : 4, 0 : cam.w : 4]
    o, _ = cam.rays(xx.ravel(), yy.ravel())
    q = o[:, [2, 1]]
    m = in_poly(c.outline, q) & line(q) & (q[:, 1] < belt_y(c.belt, q[:, 0]) - 0.01)
    if m.any():
        h = idx[yy.ravel()[m], xx.ravel()[m]]
        ok = h >= 0
        near = np.zeros(m.sum(), bool)
        near[ok] = s.centers(h[ok])[:, 0] * sg > 0.5
        r['front_open'] = round(1 - float(near.mean()), 2)
        if near.mean() < 0.7:
            poly = clip(list(c.outline), lambda p: p[0] - 0.70 - (p[1] - 0.20) * 0.42)
            poly = [p for p in poly if p[1] < belt_y(c.belt, p[0]) + 0.02]
            if len(poly) >= 3:
                X = 0.744 * sg
                pts = np.array([(X, y, z) for z, y in poly])
                T = np.array([(pts[0], pts[i], pts[i + 1]) for i in range(1, len(pts) - 1)])
                n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
                T[n[:, 0] * sg < 0] = T[n[:, 0] * sg < 0][:, ::-1]
                s.add(T, mat=0, use=c.use_id(SEAL), part=PID['body'])
                r['panel'] = True
    return r


def clip(poly, side):
    """Clip a polygon, removing the side<0 part"""
    out = []
    for i, p in enumerate(poly):
        q = poly[(i + 1) % len(poly)]
        a, b = side(p), side(q)
        if a >= 0:
            out.append(p)
        if a * b < 0:
            t = a / (a - b)
            out.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
    return out


def run(c, cfg, log=print):
    """Process the doors on both sides. Returns the report."""
    rep = {}
    for side, sg in (('L', 1), ('R', -1)):
        cov = coverage(c, side, sg)
        mode = cfg.get('mode', 'auto')
        do = 'pieces' if mode == 'pieces' or mode == 'auto' and cov > 0.82 else 'cut'
        r = dict(mode=do, coverage=round(cov, 2))
        if do == 'cut':
            r |= split(c, side, sg, cfg.get('crease', 30), log)
            r['after'] = round(coverage(c, side, sg), 2)
        if cfg.get('inner', True):
            r |= {'thick': thicken(c, side, sg, log)}
        if cfg.get('jamb', True):
            r |= {'hole': jamb(c, side, sg, log)}
        rep[side] = r
        log(
            f'  {"Left" if sg > 0 else "Right"} door: {"already a separate piece" if do == "pieces" else "cut along the outline"} ({cov * 100:.0f}% separate before the cut'
            + (f', {r["after"] * 100:.0f}% after it' if 'after' in r else '')
            + f'); {"door thickness and inner panel added" if r.get("thick", {}).get("inner") else "the door has its own inner side, nothing to add"}; {r.get("hole", {}).get("jamb", 0)} jamb segments in the door opening{", front section closed with a panel" if r.get("hole", {}).get("panel") else ""}'
        )
    return rep
