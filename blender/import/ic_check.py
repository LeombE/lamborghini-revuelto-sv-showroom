"""Checks after export: validate against the contract, see whether the wheels wobble and whether the interior and the
body shell clip through each other, and render the car with its doors open; also writes the author credit to
credits.json.
"""

import contextlib, io, json, os, re, tempfile
import numpy as np
import ic_draw as D, ic_guess as G, ic_spec as S
from ic_geom import Soup, compact, unit
from ic_load import clean_text, load

FILES = ('exterior', 'wheels', 'details', 'dash', 'cabin')
FILE_NAMES = {
    'exterior': 'exterior',
    'wheels': 'wheels',
    'details': 'rear wing and details',
    'dash': 'dashboard',
    'cabin': 'cabin',
}


def concat(a, b):
    """Concatenate two Soups (the material indices of b are reset to zero)"""
    o = Soup(
        np.concatenate([a.P, b.P]),
        np.concatenate([a.F, b.F + len(a.P)]).astype(np.int32),
        np.concatenate([a.N, b.N]),
        np.concatenate([a.UV, b.UV]),
        np.concatenate([a.mat, np.zeros(len(b), a.mat.dtype)]),
        np.concatenate([a.obj, np.full(len(b), -1, a.obj.dtype)]),
    )
    o.part = np.concatenate([a.part, b.part])
    o.isl = np.concatenate([a.isl, b.isl + a.isl.max() + 1])
    return o


def read_glb(path):
    """Read a GLB back. Returns (Soup in web coordinates, node chain of each object, material table)."""
    with tempfile.TemporaryDirectory() as w:
        s, objs, mats, info = load(path, w)
    # Blender coordinates -> web coordinates
    s.transform(np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1.0]]))
    s.isl = s.obj.copy()
    return s, [o['path'] + [o['name']] for o in objs], mats


def own_interior(folder, log):
    """Our own dash.glb and cabin.glb, used to block lines of sight and to check for clipping"""
    out = None
    for f in ('dash', 'cabin'):
        p = os.path.join(folder, f + '.glb')
        if not os.path.exists(p):
            log(f'  {p} is missing, skipping this part of the clipping check')
            continue
        s, *_ = read_glb(p)
        s.part[:] = G.PID[f]
        out = s if out is None else concat(out, s)
    return out


def door_matrix(side, amount=1.0, piv=None):
    """The transform car.js uses to open a door: a rotation about a slanted axis (right-handed). Returns (3x3, a point
    on the axis): p' = point + R @ (p - point).
    """
    x, y, z = S.AXIS[side]
    t = S.OPEN * amount
    K = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + np.sin(t) * K + (1 - np.cos(t)) * K @ K, np.array(piv or S.PIVOT['L']) * (
        1 if side == 'L' else -1,
        1,
        1,
    )


def door_pose(s, chain, amount, piv=None):
    """Raise door_X, and the doorcard_X and mirror_X attached to it, the way car.js does"""
    for q in 'LR':
        sel = np.isin(s.obj, [i for i, c in enumerate(chain) if {f'door_{q}', f'doorcard_{q}', f'mirror_{q}'} & set(c)])
        if sel.any():
            R, p = door_matrix(q, amount, piv)
            u, inv = compact(s.F[sel], len(s.P))
            n = len(s.P)
            s.P = np.concatenate([s.P, (s.P[u] - p) @ R.T + p])
            s.F[sel] = n + inv.reshape(-1, 3)
            s.N[sel] = s.N[sel] @ R.T
    return s


def covers(s, front, back, views, size, names, limit=0.25, tol=0.003, rest='cabin'):
    """Places where faces from front hide faces from back with less than limit between them (normally there should be
    none). Summed up per object, worst first.
    """
    a = D.Scene(s, front | back)
    b = D.Scene(s, back)
    P, dep, who, n = [], [], [], 0
    for v in views:
        cam, i = a.shoot(v, size)
        _, j = b.shoot(v, size)
        n += int((i >= 0).sum())
        m = (i >= 0) & front[np.maximum(i, 0)] & (j >= 0)
        if m.any():
            _, _, f, p, *_ = D.hits(s, cam, np.where(m, i, -1))
            q = D.hits(s, cam, np.where(m, j, -1))[3]
            d = np.linalg.norm(q - p, axis=1)
            k = (d < limit) & (d > tol)
            P.append(p[k])
            dep.append(d[k])
            who.append(f[k])
    a.close()
    b.close()
    out = []
    if P:
        P, d, o = np.concatenate(P), np.concatenate(dep), s.obj[np.concatenate(who)]
        for x in np.unique(o):
            g = o == x
            g.sum() >= 8 and out.append(
                dict(
                    what=names[x][-1],
                    part=next(
                        (n for n in names[x][::-1] if n in G.PARTS), 'dash' if names[x][0].startswith('dash') else rest
                    ),
                    share=round(100 * float(g.sum()) / max(n, 1), 3),
                    depth=round(float(np.quantile(d[g], 0.95)), 3),
                    at=np.round(P[g][np.argmax(d[g])], 2).tolist(),
                )
            )
    return sorted(out, key=lambda t: -t['share'] * t['depth'])


def fit_check(s, inn, glass, names):
    """Clipping between the interior and the body shell. poke: seen from outside, the interior sticks out through the
    body shell; intrude: seen from the seats, the body shell sticks into the cabin and hides the interior.
    """
    out = [
        dict(
            pos=(unit(d) * 9 + (0, 0.6, 0)).tolist(),
            at=(0, 0.6, 0),
            up=(0, 1, 0) if abs(d[1]) < 5 else (1, 0, 0),
            height=2.7,
            fit=False,
        )
        for d in (
            (1, 0, 0),
            (-1, 0, 0),
            (0, 9, 0.01),
            (0, 0, 1),
            (0, 0, -1),
            (0.7, 0.5, 0.7),
            (-0.7, 0.5, 0.7),
            (0.7, 0.5, -0.7),
            (-0.7, 0.5, -0.7),
            (0, -9, 0.01),
        )
    ]
    e = S.EYE
    eyes = [dict(pos=p, at=(p[0], p[1], p[2] + 1), pano=True) for p in (e, (-e[0], *e[1:]), (0, 0.80, 0.25))]
    return dict(
        poke=covers(s, inn, ~inn, out, (1000, 520), names),
        intrude=covers(s, ~inn & ~glass, inn, eyes, (1300, 650), names, rest='details'),
    )


def run(c, m, want, out, interior, rep, quick, log):
    import check_glb

    failed, res = [], {}
    for f in want:
        b = io.StringIO()
        with contextlib.redirect_stdout(b):
            check_glb.main(os.path.join(out, f + '.glb'), f)
        bad = [l[5:] for l in b.getvalue().splitlines() if l.startswith('FAIL')]
        real = [l for l in bad if not l.startswith('no embedded textures')]
        res[f] = bad
        failed += [f'{f}: {l}' for l in real]
        log(
            f'  Check of {f}.glb: '
            + (
                'all passed'
                if not bad
                else 'passed (only "no embedded textures" fails, which is fine for a textured model)'
                if not real
                else 'failed: ' + '; '.join(real)
            )
        )
    SS = None
    names, mats = [], []
    for f in FILES:
        p = os.path.join(out if f in want else interior, f + '.glb')
        if not os.path.exists(p):
            continue
        s, ch, ms = read_glb(p)
        s.part[:] = {'dash': 1, 'cabin': 1}.get(f, 0)
        s.obj += len(names)
        s.mat = (s.mat + len(mats)).astype(np.int16)
        names += ch
        mats += ms
        if SS is None:
            SS = s
        else:
            k = np.concatenate([SS.mat, s.mat]), np.concatenate([SS.obj, s.obj])
            SS = concat(SS, s)
            SS.mat, SS.obj = k
    s = SS
    glass = np.array([bool(re.match(r'M_(glass|lens)', x.name)) or x.mode == 'BLEND' for x in mats])[s.mat]
    r = dict(failed=failed, check=res)
    wob = {}
    for k in S.W4:  # Does the wheel wobble when it turns: spread of the outer radius over all directions
        f = np.isin(s.obj, [i for i, ch in enumerate(names) if f'wheel_{k}' in ch])
        if f.any() and 'wheels' in want:
            C = c.wheels[k][0]
            P = s.used(f)
            q = np.hypot(P[:, 1] - C[1], P[:, 2] - C[2])
            a = ((np.arctan2(P[:, 1] - C[1], P[:, 2] - C[2]) + np.pi) / (2 * np.pi) * 24).astype(int) % 24
            e = np.array([q[a == i].max() if (a == i).any() else np.nan for i in range(24)])
            wob[k] = round(float(np.nanmax(e) - np.nanmin(e)) * 1000, 1)
    if wob:
        r['wobble_mm'] = wob
        log('  Wheel runout over one turn (mm): ' + ', '.join(f'{k} {v}' for k, v in wob.items()))
    inn = s.part == 1
    if inn.any() and not inn.all():
        r['fit'] = t = fit_check(s, inn, glass, names)
        say = lambda L: '; '.join(
            f'{p["what"]} at {p["at"]}, {p["share"]:.2f}% of the picture, {p["depth"] * 100:.1f} cm deep' for p in L[:4]
        )
        log(
            f'  Places where the interior sticks out of the body: {len(t["poke"])}'
            + ('. ' + say(t['poke']) if t['poke'] else '')
        )
        log(
            f'  Places where the body sticks into the cabin and hides the interior: {len(t["intrude"])}'
            + ('. ' + say(t['intrude']) if t['intrude'] else '')
        )
    if rep:
        pictures(s, names, mats, glass, rep, (m.get('doors') or {}).get('pivot'), quick)
        log(
            f'  Result pictures: {os.path.join(rep, "result_doors_closed.png")}, {os.path.join(rep, "result_doors_open.png")}'
        )
    return r, (s, names, mats, glass)


def dress(mats):
    """Preview colors: our materials use the preview colors from common.py"""
    import common

    for x in mats:
        if x.name in common.MATS:
            v = common.MATS[x.name]
            x.base, x.metal, x.rough, x.coat = [max(q, 0.02) for q in v[0]], v[1] * 0.5, v[2], v[3]
            x.emit, x.emit_k = (list(v[0]), 1.0) if v[5] else ([0, 0, 0], 1.0)


def pictures(s0, names, mats, glass, rep, piv, quick):
    dress(mats)
    for title, amount, views in (
        ('result_doors_closed', 0.0, ['left', 'front34', 'rear34', 'driver', 'seats', 'top']),
        (
            'result_doors_open',
            1.0,
            [
                'left',
                'right',
                {'pos': (3.4, 1.55, -1.4), 'at': (0.5, 0.6, 0.1), 'fov': 45},
                {'pos': (2.6, 1.3, 2.9), 'at': (0.6, 0.7, 0.3), 'fov': 42},
                {'pos': (1.9, 1.1, 0.1), 'at': (0.3, 0.5, 0.15), 'fov': 62},
                {'pos': (-3.0, 1.4, 0.3), 'at': (-0.5, 0.6, 0.2), 'fov': 45},
            ],
        ),
    ):
        s = s0.take(slice(None))
        s = door_pose(s, names, amount, piv) if amount else s
        g = D.Scene(s)
        h = D.Scene(s, ~glass)
        ims = []
        for v in views[:3] if quick else views:
            cam, idx = (h if v in ('driver', 'seats') else g).shoot(v, (1200, 640))
            ims.append(ghost(s, mats, cam, idx, h, glass, D.VIEW_NAMES.get(v, '') if isinstance(v, str) else ''))
        g.close()
        h.close()
        D.sheet(ims, 3, os.path.join(rep, title + '.png'))


def ghost(s, mats, cam, idx, h, glass, title):
    """Draw the result: glass is semi-transparent, and whatever would vanish in the web page (back faces of single-sided
    materials) is painted magenta
    """
    from PIL import Image, ImageDraw

    a = np.array(D.look(s, mats, cam, idx, 1), np.float32)
    m = glass[np.maximum(idx, 0)] & (idx >= 0)
    if m.any():
        i2 = np.where(m, h.shoot(cam, (cam.w, cam.h))[1], -1)
        a[m] = a[m] * 0.3 + np.asarray(D.look(s, mats, cam, i2, 1), np.float32)[m] * 0.7
        idx = np.where(m, i2, idx)
    ok = idx >= 0
    u, k = D.compact(idx[ok], len(s))
    lost = np.zeros(idx.shape, bool)
    lost[ok] = (~D.facing(s, cam, u) & np.array([v.name.startswith('M_src') and not v.double for v in mats])[s.mat[u]])[
        k
    ]
    a[lost] = a[lost] * 0.4 + np.array([255, 0, 255], np.float32) * 0.6
    im = Image.fromarray(a.clip(0, 255).astype(np.uint8)).resize((cam.w // 2, cam.h // 2), Image.BOX)
    title and ImageDraw.Draw(im).text(
        (8, 6), title, font=D.font(17), fill=(20, 20, 20), stroke_width=2, stroke_fill=(255, 255, 255)
    )
    return im


LICENSES = [
    (r'cc0|public domain|zero', 'CC0 (public domain)', '', 'https://creativecommons.org/publicdomain/zero/1.0/'),
    (
        r'by-nc-nd|noncommercial-noderiv',
        'CC BY-NC-ND 4.0',
        'modified versions may not be published. Splitting the model and changing materials both count as modifying, so it is for your own use only',
        'by-nc-nd',
    ),
    (
        r'by-nd|noderiv',
        'CC BY-ND 4.0',
        'modified versions may not be published. Splitting the model and changing materials both count as modifying, so it is for your own use only',
        'by-nd',
    ),
    (
        r'by-nc-sa|noncommercial-sharealike',
        'CC BY-NC-SA 4.0',
        'no commercial use; if you publish it, credit the author and put the modified model under the same license',
        'by-nc-sa',
    ),
    (r'by-nc|noncommercial', 'CC BY-NC 4.0', 'no commercial use; if you publish it, credit the author', 'by-nc'),
    (
        r'by-sa|sharealike',
        'CC BY-SA 4.0',
        'if you publish it, credit the author and put the modified model under the same license',
        'by-sa',
    ),
    (
        r'cc-by|cc by|attribution|creativecommons\.org/licenses/by/',
        'CC BY 4.0',
        'if you publish it, credit the author (already written to credits.json)',
        'by',
    ),
    (r'editorial', 'Editorial use only', 'not suitable for a public web project', None),
    (
        r'standard',
        'Standard store license',
        'nobody else may get the model file, and a public web page hands it to everyone; ask the author first',
        None,
    ),
]


def license_info(t):
    """License text -> (name, what to watch out for, URL of the full license)"""
    t = re.sub(
        r'[\s_]+',
        '-',
        str(t or '')
        .lower()
        .replace('non-commercial', 'noncommercial')
        .replace('share alike', 'sharealike')
        .replace('no derivatives', 'noderivatives'),
    )
    t = t + ' ' + t.replace('-', ' ')
    return next(
        (
            (n, w, u if not u or u.startswith('http') else f'https://creativecommons.org/licenses/{u}/4.0/')
            for r, n, w, u in LICENSES
            if re.search(r, t)
        ),
        (None, None, None),
    )


def credits(c, m, out, want, log):
    """Write the author, source, license and a note about changes to credits.json (the four things CC BY asks for:
    author, source, license link and a statement that changes were made).
    The web page shows every entry, so write only strings and lists of strings; existing notices and open-source
    components are kept as they are.
    """
    lic = {**(c.info.get('license') or {}), **{k: v for k, v in (m.get('license') or {}).items() if v}}
    path = os.path.join(out, 'credits.json')
    j = {}
    for p in (path, os.path.join(S.ROOT, 'assets', 'credits.json')):
        if not j and os.path.exists(p):
            try:
                j = json.load(open(p))
            except ValueError:
                pass
    name, note, deed = license_info(lic.get('license'))
    url = lambda t: (re.search(r'https?://[^\s)<>"\']+', str(t or '')) or [None])[0]
    pick = lambda k: re.sub(r'\s*\(?https?://\S+\)?', '', clean_text(lic.get(k, ''))).strip(' ()') or None
    # Without a readable name, the author is credited with the user name from the link to the profile
    user = (url(lic.get('author')) or '').rstrip('/').split('/')[-1] or None
    e = dict(
        title=pick('title'),
        author=pick('author') or user,
        source=url(lic.get('source')),
        license=name or pick('license'),
    )
    q = lambda k: e[k] or '(to be filled in)'
    link = lambda u: f' ({u})' if u else ''
    used = ', '.join(FILE_NAMES[w] for w in want)
    own = ', '.join(FILE_NAMES[w] for w in FILE_NAMES if w not in want)
    new = {
        'car': f'Model "{q("title")}" by {q("author")}, license {q("license")}, modified. Used for: {used}.'
        + (
            f' Modeled from scratch in Blender code, using officially published photos as reference: {own}.'
            if own
            else ''
        ),
        'model': [
            f'Model: {q("title")}',
            f'Author: {q("author")}{link(url(lic.get("author")))}',
            f'Source: {q("source")}',
            f'License: {q("license")}{link(url(lic.get("license")) or deed)}',
            'Changes: scaled and aligned, split into parts, door edges and door openings added, some materials replaced, textures scaled down',
        ],
    }
    j = {
        **new,
        'note': 'A personal learning project, not affiliated with Automobili Lamborghini.',
        **{k: v for k, v in j.items() if k not in new},
    }
    json.dump(j, open(path, 'w'), ensure_ascii=False, indent=1)
    miss = [k for k in ('title', 'author', 'source', 'license') if not e[k]]
    log(
        f'  Credits written to {path}'
        + (f'; missing: {", ".join(miss)}. Add this under "license" in overrides.json and run again' if miss else '')
    )
    note and log(f'  License {name}: {note}')
    return dict(missing=miss, license=name, note=note, credit=j['car'])
