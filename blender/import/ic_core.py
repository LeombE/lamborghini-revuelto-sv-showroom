"""First half shared by inspect and build: open -> remove clutter -> weld -> number -> align -> fix flipped faces ->
guess the part of each island.
Numbering depends only on the file itself, so the o3, o3.17 and m5 seen in inspect still mean the same things in build.
"""

import json, re, time
import numpy as np
from ic_geom import components, face_pairs, weld
from ic_load import Refuse, load
import ic_align as AL, ic_guess as G, ic_spec as S


class Car:
    """A car being processed. s: Soup (web coordinates); objs/mats: objects and materials; al: alignment result; wheels:
    wheel centers; sv: visibility survey; part/conf/why: the verdict for each island.
    """

    def oid(c, i):
        return f'o{i}'

    def isl_names(c):
        """Global island index -> 'o3.17'"""
        n = int(c.s.isl.max()) + 1
        ob = np.zeros(n, int)
        ob[c.s.isl] = c.s.obj
        first = {}
        out = []
        for i in range(n):
            first.setdefault(ob[i], i)
            out.append(f'o{ob[i]}.{i - first[ob[i]]}')
        return out


def renumber(s, objs, mats):
    """Number objects and materials by area, largest first"""
    A = s.area()
    k = np.bincount(s.obj, A, len(objs))
    o = np.array(sorted(range(len(objs)), key=lambda i: (-round(float(k[i]), 9), objs[i]['name'], i)), int)
    r = np.empty(len(o), int)
    r[o] = np.arange(len(o))
    s.obj = r[s.obj].astype(np.int32)
    objs = [objs[i] for i in o]
    k = np.bincount(s.mat, A, len(mats))
    o = np.array(sorted(range(len(mats)), key=lambda i: (-round(float(k[i]), 9), mats[i].name, i)), int)
    r = np.empty(len(o), int)
    r[o] = np.arange(len(o))
    s.mat = r[s.mat].astype(np.int16)
    return objs, [mats[i] for i in o]


MEANS = (
    'paint|(?<![a-z])lack|vernic|pintur|kuzov|krask|carros',
    'carbon',
    'leather|cuero|pelle',
    'alcant|suede',
    'carpet',
    'stitch',
    'chrome|cromo',
    'plastic',
    'rubber',
    'matt|satin',
    'gloss',
    'left|right|front|rear',
    'black|white|red',
    'brake|stop|turn|indic|blink',
)


def meaning(n):
    """Useful meaning found in a name. Names with nothing but numbers and stock words (Material.012, lambert4SG,
    wire_8860) come back empty.
    """
    n = str(n).lower()
    return (G.name_hint(n), *(i for i, r in enumerate(MEANS) if re.search(r, n)))


def merge_materials(s, mats):
    """Merge materials that have identical parameters and textures and show no meaningful difference in name. Returns
    (material list, number merged away).
    """
    key = {}
    new = np.zeros(len(mats), int)
    out = []
    for i, m in enumerate(mats):
        k = (
            meaning(m.name),
            *(
                round(float(v), 3)
                for v in (
                    *m.base[:3],
                    m.metal,
                    m.rough,
                    m.alpha,
                    *np.asarray(m.emit[:3], float) * m.emit_k,
                    m.coat,
                    m.trans,
                )
            ),
            m.mode,
            *((n, t.key(), getattr(m, n + '_ch', '')) for n, t in m.texs().items()),
            json.dumps(getattr(m, 'uvt', None), default=str),
            m.uv if m.texs() else 0,
        )
        if k not in key:
            key[k] = len(out)
            out.append(m)
            m.alias = []
        else:
            out[key[k]].alias.append(m.name)
            out[key[k]].double |= m.double
        new[i] = key[k]
    s.mat = new[s.mat].astype(np.int16)
    return out, len(mats) - len(out)


def fix_sides(s, sv, isl_part=None):
    """Fix flipped faces. Faces with consistent winding are first connected into groups; each group is then checked for
    whether more front or more back faces are seen from outside and from inside the car, and a group that mostly shows
    its back is flipped as a whole. Returns the number of faces flipped and the number whose normals were reversed.
    """
    # Opposite directions along the shared edge = consistent winding
    pr, ep, _ = face_pairs(s.edges(), s.isl)
    f, k = ep // 3, ep % 3
    a = s.F[f[:, 0], k[:, 0]]
    b = s.F[f[:, 1], k[:, 1]]
    same = a != b
    g = components(len(s), pr[same])
    n = g.max() + 1
    score = np.bincount(g, 3 * (sv.front_out - sv.back_out) + sv.front_in - sv.back_in, n)
    tot = np.bincount(g, 3 * (sv.front_out + sv.back_out) + sv.front_in + sv.back_in, n)
    bad = (score < -0.25 * tot) & (tot > 12)
    m = bad[g]
    s.flip(m)
    for x, y in ((sv.front_out, sv.back_out), (sv.front_in, sv.back_in)):
        x[m], y[m] = y[m].copy(), x[m].copy()
    # Normals must be on the same side as the front face
    nf = s.normals()
    d = (s.N * nf[:, None]).sum(2).mean(1)
    A = s.area()
    neg = np.bincount(g, A * (d < 0), n) > 0.5 * np.maximum(np.bincount(g, A, n), 1e-20)
    m2 = neg[g]
    s.N[m2] = -s.N[m2]
    lost = np.linalg.norm(s.N, axis=2).min(1) < 0.5
    if lost.any():
        s.N[lost] = nf[lost][:, None]
    s.group = g
    return int(m.sum()), int(m2.sum())


def unsteer(s, wheels):
    """Straighten the front wheels, which some models leave steered: if a wheel's axis is off by more than 1.5 degrees,
    turn it back about its center so that the wheel cylinder fits. Returns how many degrees each wheel was turned.
    """
    out = {}
    for k, w in wheels.items():
        C, R, W, ang = w[0], w[1], w[2], w[3]
        if ang < 1.5 or ang > 45:
            continue
        T = s.tri()
        near = np.linalg.norm(T - C, axis=2).max(1) < np.hypot(R, W / 2) * 1.06
        ids = np.unique(s.isl[near])
        cnt = np.bincount(s.isl, minlength=s.isl.max() + 1)
        ids = ids[np.bincount(s.isl[near], minlength=len(cnt))[ids] >= 0.98 * cnt[ids]]
        f = np.isin(s.isl, ids)
        if not f.any():
            continue
        # Rotate by -yaw about Y
        ax = w[5]
        ax = ax * np.sign(ax[0])
        yaw = np.arctan2(-ax[2], ax[0])
        c, q = np.cos(-yaw), np.sin(-yaw)
        M = np.array([[c, 0, q], [0, 1, 0], [-q, 0, c]])
        v = np.unique(s.F[f])
        s.P[v] = (s.P[v] - C) @ M.T + C
        s.N[f] = s.N[f] @ M.T
        out[k] = round(float(np.degrees(yaw)), 1)
        wheels[k] = (*w[:3], 0.0, w[4], np.array([1.0, 0, 0]))
    return out


def fit_radius(s, w):
    """Measure the radius when the wheel centers are given by the user: the outermost edge of the faces around the
    wheel, near ground level
    """
    C = np.asarray(w[0])
    c = s.centers()
    near = (np.abs(c[:, 0] - C[0]) < 0.16) & (np.hypot(c[:, 1] - C[1], c[:, 2] - C[2]) < 0.48)
    low = near.sum() and (C[1] - c[near, 1]).max()
    return float(np.clip(low if low else w[1], 0.28, 0.42))


def prepare(path, work, m=None, inner=None, subsurf=None, hidden=False, inside=True, log=print):
    """Prepare a car. m: contents of map.json (fully automatic without it)."""
    t0 = time.time()
    c = Car()
    m = m or {}
    s, objs, mats, info = load(
        path,
        work,
        inner or m.get('source', {}).get('inner'),
        subsurf if subsurf is not None else m.get('source', {}).get('subsurf'),
        hidden or m.get('source', {}).get('hidden', False),
    )
    log(f'  Opened: triangles {len(s)}, objects {len(objs)}, materials {len(mats)} ({time.time() - t0:.1f} s)')
    n = len(mats)
    mats, k = merge_materials(s, mats)
    k and info['notes'].append(
        f'{n} materials, {k} of them duplicates (same parameters and textures, names with no difference in meaning), {len(mats)} left after merging'
    )
    objs, mats = renumber(s, objs, mats)
    junk = AL.junk_objects(s, objs)
    for k, v in (m.get('objects') or {}).items():  # Parts assigned by the user take precedence
        i = int(k[1:])
        if i < len(objs) and v.get('part') not in (None, 'auto', 'drop'):
            junk.pop(i, None)
        if i < len(objs) and v.get('part') == 'drop' and v.get('auto') != 'junk':
            junk.setdefault(i, 'dropped by your override')
    s.keep(~np.isin(s.obj, list(junk)))
    size = np.ptp(s.used(), axis=0).max()
    w, C = weld(s.P, 6e-6 * size)
    s.F = w[s.F].astype(np.int32)
    s.P = C
    info['clean'] = s.clean()
    s.islands()
    a = m.get('align') or {}
    c.al = al = AL.align(s, objs, mats)
    M = al['matrix']
    # Four wheel centers given by the user, as read off the overview sheets and the coordinate grids
    if a.get('wheel_points'):
        q = {k: np.asarray(v, float) for k, v in a['wheel_points'].items()}
        if set(q) != set(G.W4):
            raise Refuse('All four wheel centers are needed: front_left, front_right, rear_left, rear_right')
        inv = np.linalg.inv(M)
        M = AL.from_points(s, {k: inv[:3, :3] @ p + inv[:3, 3] for k, p in q.items()}, a.get('up_vector'))
        al['wheels'] = {k: (q[k], S.WHEELS[k][3], S.WHEELS[k][4], 0.0, 0.0) for k in q}
        al['confidence'] = 1.0
        al['why'] = ['the four wheel centers were given by you']
        c.given = True
    elif a.get('matrix'):
        M = np.asarray(a['matrix'], float)
    if a.get('flip_front'):
        M = np.diag([-1.0, 1, -1, 1]) @ M
    if a.get('mirror'):
        M = np.diag([-1.0, 1, 1, 1]) @ M
    st = np.asarray(a.get('stretch', [1, 1, 1]), float)
    M = np.diag([*st, 1]) @ M
    if a.get('nudge'):
        T = np.eye(4)
        T[:3, 3] = a['nudge']
        M = T @ M
    D = M @ np.linalg.inv(al['matrix'])
    s.transform(M)
    c.matrix = M
    wh = {}
    ax0 = {}
    for q in AL.round_things(s, 5.0) if any(v[3] > 1.5 for v in al['wheels'].values()) else []:
        ax0[tuple(np.round(q[0], 2))] = q[2]
    pts = {k: (D[:3, :3] @ v[0] + D[:3, 3]) for k, v in al['wheels'].items()}
    # If the alignment was changed, work out left/right and front/rear again from the new positions
    for k, v in al['wheels'].items():
        p = pts[k]
        nk = ('F' if p[2] > 0 else 'R') + ('L' if p[0] > 0 else 'R')
        ax = min(ax0.items(), key=lambda t: np.linalg.norm(np.array(t[0]) - p))[1] if ax0 else np.array([1.0, 0, 0])
        wh[nk] = (p, v[1], v[2], v[3], v[4], ax)
    for k, v in (m.get('wheels') or {}).items():
        old = wh.get(k, (None, 0.35, 0.3, 0.0, 0.0, np.array([1.0, 0, 0])))
        wh[k] = (np.asarray(v['center'], float), v.get('radius', old[1]), v.get('width', old[2]), *old[3:])
    info['unsteer'] = unsteer(s, wh) if not m.get('wheels') else {}
    if info['unsteer']:
        s.islands()
    if getattr(c, 'given', False):
        wh = {k: (v[0], fit_radius(s, v), *v[2:]) for k, v in wh.items()}
    c.wheels = wh
    lo, hi = s.used().min(0), s.used().max(0)
    c.table = AL.residuals(wh, lo, hi)
    c.bbox = (lo, hi)
    log(
        f'  Aligned: scale {np.cbrt(abs(np.linalg.det(M[:3, :3]))):.6g}, up={al["up"]}, front={al["front"]} ({time.time() - t0:.1f} s)'
    )
    # Take the user's word on what is glass: the rule that assigns windows to the doors depends on it
    told = {
        i: v.get('use')
        for i in range(len(mats))
        if (v := (m.get('materials') or {}).get(f'm{i}')) and v.get('use') not in (None, 'split')
    }
    for i, u in told.items():
        if u != 'keep':
            mats[i]._glass = u in ('M_glass', 'M_glass_tint', 'M_lens')
    c.sv = sv = G.Survey(s, mats, inside)
    info['flipped'], info['renormal'] = fix_sides(s, sv)
    d = m.get('doors') or {}
    c.outline = [tuple(p) for p in d.get('outline', G.OUTLINE)]
    c.belt = [tuple(p) for p in d.get('belt', G.BELT)]
    skip = np.zeros(len(s), bool)
    q = s.centers()
    for w in wh.values():
        skip |= np.linalg.norm(q - w[0], axis=1) < 0.42
    c.panes = G.black_windows(s, sv, mats, skip, c.outline, c.belt, told)
    if any(getattr(x, 'pane', False) for x in mats):
        sv.see_through(mats)
    c.part, c.conf, c.why, c.sw = G.classify(s, objs, mats, wh, sv, c.outline, c.belt)
    s.part = c.part[s.isl].astype(np.int16)
    c.s, c.objs, c.mats, c.info, c.junk = s, objs, mats, info, junk
    log(f'  Sorted into parts: {len(c.part)} pieces ({time.time() - t0:.1f} s)')
    return c
