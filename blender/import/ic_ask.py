"""Write up everything that was not recognized or is uncertain in a report people can read (report.txt), and generate a
small JSON file that can be edited directly (overrides.json).
"""

import os, re
import numpy as np
import ic_guess as G, ic_map
from ic_guess import FILE, PLIST
from ic_load import SRGB

USE_NAMES = {}
for k, v in ic_map.MATERIAL_NAMES.items():
    USE_NAMES.setdefault(v, k)
USE_NAMES['keep'] = 'keep as is'
LEVEL = {
    1: 'A. Needs your input (otherwise that feature will be missing)',
    2: 'B. Worth a look (the tool made a guess but is not sure)',
    3: 'C. Can be ignored (only affects small things)',
}


def part_label(p):
    return re.sub(r' \(.*', '', G.PARTS.get(p, p))


def where(P, A):
    """Describe in plain words roughly where on the car these faces are"""
    c = np.average(P, axis=0, weights=A)
    x = P[:, 0]
    w = A / A.sum()
    left, right = w[x > 0.12].sum(), w[x < -0.12].sum()
    z = c[2]
    a = (
        'front end'
        if z > 1.75
        else 'rear end'
        if z < -1.75
        else 'near the front wheels'
        if z > 1.05
        else 'near the rear wheels'
        if z < -1.0
        else 'middle of the car'
    )
    b = (
        'both sides'
        if min(left, right) > 0.25
        else 'left side'
        if left > 0.75
        else 'right side'
        if right > 0.75
        else 'center'
    )
    spread = np.sqrt((w * (P[:, 2] - z) ** 2).sum())
    a = 'all over the car' if spread > 1.15 else a
    h = f'{c[1]:.2f} m above the ground'
    return f'{a}{"" if a == "all over the car" else ", " + b}, {h}'


def spot(p):
    """Describe a coordinate in plain words"""
    x, y, z = p
    return f'{"left" if x > 0.15 else "right" if x < -0.15 else "center"}{", below the windshield" if z > 1.0 else ", behind the seats" if z < -0.3 else ", next to the seat" if abs(x) > 0.5 else ""}, {y:.1f} m above the ground'


def fit(rep):
    """Phrase the places where the interior and the body shell clip through each other as report entries"""
    out = []
    for k, L in (rep.get('fit') or {}).items():
        seen = {}
        for p in L:
            if p['share'] > 0.02 and p['depth'] > 0.01:
                seen.setdefault(p['part'], p)
        if seen:
            out.append(
                dict(
                    level=2,
                    text=(
                        'Interior parts stick out of the body when seen from outside: '
                        if k == 'poke'
                        else 'Body parts stick into the cabin when seen from the seats: '
                    )
                    + '; '.join(
                        f'{part_label(n)} ({spot(p["at"])}, {p["depth"] * 100:.0f} cm deep)'
                        for n, p in list(seen.items())[:4]
                    )
                    + '. Check in comparison.png whether it really shows, and only then do something about it.',
                    key=None,
                    value=None,
                )
            )
    return out


def swatch(m):
    """Describe a color in plain words plus its hex code"""
    r, g, b = [float(v) for v in np.clip(SRGB(m.mean()), 0, 1)]
    hi, lo = max(r, g, b), min(r, g, b)
    name = (
        'black'
        if hi < 0.22
        else ('white' if lo > 0.8 else 'light gray' if lo > 0.55 else 'gray' if hi > 0.35 else 'dark gray')
        if hi - lo < 0.12
        else 'red'
        if r == hi and g < 0.55 * r and b < 0.55 * r
        else 'orange-yellow'
        if r == hi and b < 0.6 * r
        else 'green'
        if g == hi
        else 'blue'
        if b == hi
        else 'multicolor'
    )
    return (
        f'{name} #{round(r * 255):02x}{round(g * 255):02x}{round(b * 255):02x}'
        + (', textured' if m.base_tex is not None else '')
        + (', glowing' if m.glow().max() > 0.03 else '')
        + (', transparent' if G.is_glass(m) and not getattr(m, 'pane', False) else '')
    )


def collect(c, m, doors, fixed=()):
    """Collect the open questions. Returns [dict(level, text, key, value)]: key is the ID, value is the current guess as
    a plain-language name. IDs in fixed were already set by the user and are not asked about again.
    """
    s, sv = c.s, c.sv
    out = []
    A = s.area()
    C = s.centers()
    vis = sv.front_out + sv.back_out
    vin = sv.front_in + sv.back_in
    part = np.array(PLIST)[s.part]
    use = np.array([m['materials'][f'm{i}']['use'] for i in range(len(c.mats))])
    fu = use[s.mat]
    want = m['output']['parts']
    tot = max(vis.sum(), 1)

    def add(level, text, key=None, value=None, need=None):
        out.append(dict(level=level, text=text, key=key, value=value, need=need))

    def desc(i):
        g = s.mat == i
        return f'material m{i} "{c.mats[i].name}" ({swatch(c.mats[i])}; {where(C[g], A[g])})'

    # Alignment
    if c.al['confidence'] < 0.5:
        add(
            1,
            'No four round wheels were found. The size and position of the car are guessed from its outline, so the rest cannot be trusted. Read z and y of the front left and rear left wheel centers off details/5_side_grid_left.png (the numbers on the grid). x is the distance from the center line of the car to the middle of the wheel (estimate it from the front view in details/1_original.png, negative on the right side). Write all four as [x, y, z] and run again.',
            'wheel_centers',
            {
                'front_left': [0.86, 0.35, 1.39],
                'front_right': [-0.86, 0.35, 1.39],
                'rear_left': [0.84, 0.37, -1.39],
                'rear_right': [-0.84, 0.37, -1.39],
            },
        )
    if c.al['front_confidence'] < 0.7:
        add(
            1,
            'It is not clear which end is the front. Look at the first row of comparison.png: the front of the car should be on the left. If it is on the right, add this line.',
            'front_reversed',
            True,
        )
    off = [
        (n, d)
        for n, a, b, d in c.table
        if abs(d) > 0.06
        and n
        in (
            'front wheel x',
            'rear wheel x',
            'front end z',
            'rear end z',
            'height',
            'front wheel radius',
            'rear wheel radius',
        )
    ]
    if off:
        add(
            2,
            'The proportions differ from the real car: '
            + ', '.join(f'{n} {d * 100:+.0f} cm' for n, d in off)
            + '. The exterior follows the model. If you keep our own interior, check in comparison.png that nothing pokes through.',
        )
    hi = float(c.bbox[1][1])
    up = (C[:, 1] > 1.32) & (np.abs(C[:, 0]) < 1.6) & (np.abs(C[:, 2]) < 1.6)
    if hi > 1.40 and A[up].sum() > 0.15:
        add(
            1,
            f'Something sits above the roof (highest point {hi:.2f} m, real car 1.16 m). If these are open doors: this tool cannot close them, get a version of the model with closed doors. If it is a light rig, a sign or a cover, write its ID to remove it.',
            'o?',
            'drop',
        )
    # Parts
    has = lambda *p: np.isin(part, p).any()
    for k, n in zip(G.W4, ('front left', 'front right', 'rear left', 'rear right')):
        if 'wheels' in want and not has(f'wheel_{k}'):
            add(
                1,
                f'The {n} wheel was not recognized. Find it in details/2_object_ids.png and write its ID.',
                'o?',
                f'{n} wheel',
                f'wheel_{k}',
            )
        elif 'wheels' in want and not has(f'caliper_{k}'):
            add(
                3,
                f'The {n} caliper was not recognized (it may be joined to the wheel, or the model has none). It will turn with the wheel.',
                'o?.?',
                f'{n} caliper',
                f'caliper_{k}',
            )
    for sd, n in (('L', 'left'), ('R', 'right')):
        d = doors[sd]
        if d['skin'] <= 0.8:
            add(
                2,
                f'The {n} door is not a separate part in the model, so it was cut along the shut line of the real car. Look at the "Doors open" column of comparison.png. If the cut is off, change "door_outline" ([z, y] points, read them off details/5_side_grid_{n}.png).',
            )
        if d['glass'] is not None and d['glass'] < 0.5:
            add(
                2,
                f'The {n} side window does not move with the door. Find its ID in details/6_piece_ids.png and write it.',
                'o?.?',
                f'{n} door',
            )
    if 'dash' in want and not c.sw:
        add(
            1,
            'The steering wheel was not found. Find its ID and write it. If the model has none, use our own interior (add --parts exterior,wheels to the command).',
            'o?.?',
            'steering wheel',
            'steering_wheel',
        )
    for p, lv, why in (
        ('wing', 2, 'it will not move when the rear wing is raised or lowered'),
        ('mirror_L', 2, 'it will stay in place when the door opens'),
        ('mirror_R', 2, 'it will stay in place when the door opens'),
        ('exhaust', 3, 'it will stay on the body'),
        ('engine', 3, 'it will stay on the body'),
    ):
        if 'details' in want and not has(p):
            add(lv, f'Not recognized: {part_label(p)} ({why}).', 'o?.?', part_label(p), p)
    for p in ('seat_L', 'seat_R', 'screen_driver', 'screen_center', 'screen_passenger'):
        if FILE[p] in want and not has(p):
            add(
                3,
                f'Not recognized: {part_label(p)}'
                + (
                    '; a new one of the standard size is added'
                    if p.startswith('screen')
                    else '; it stays part of the cabin'
                )
                + '.',
                'o?.?',
                part_label(p),
                p,
            )
    # Key materials
    seen = lambda n: bool((fu == n).any())
    cand = lambda g, k: [i for i in np.argsort(-np.bincount(s.mat[g], A[g], len(c.mats))) if (s.mat[g] == i).any()][:k]
    ex = np.isin(part, ['body', 'details', 'door_L', 'door_R', 'wing']) & (vis > 0)
    if not seen('M_paint'):
        add(
            1,
            'The paint was not recognized, so changing the body color will do nothing. Candidates: '
            + '; '.join(desc(i) for i in cand(ex, 2)),
            f'm{cand(ex, 1)[0]}' if ex.any() else 'm?',
            'paint',
            'M_paint',
        )
    q = getattr(c, 'paint', None)
    if (
        q
        and q['best'] >= 0
        and q['second'] >= 0
        and q['lead'] < 0.1
        and seen('M_paint')
        and f'm{q["best"]}' not in fixed
    ):
        add(
            2,
            f'Chosen as the paint: {desc(q["best"])}. It could also be {desc(q["second"])}. Change it if that is wrong.',
            f'm{q["second"]}',
            'paint',
        )
    for i, x in enumerate(c.mats):  # Switching to our paint loses anything drawn on the texture
        if (
            use[i] == 'M_paint'
            and f'm{i}' not in fixed
            and (s.mat == i).any()
            and (x.base_tex is not None or x.normal_tex is not None)
        ):
            add(
                2,
                f'The paint m{i} "{x.name}" came with textures. With our paint, anything drawn on them (shut lines, lettering, patterns) disappears. Compare the columns of comparison.png; if something important is missing, switch it back (the body color can then no longer be changed).',
                f'm{i}',
                'keep as is',
            )
    if not (seen('M_glass') or seen('M_glass_tint') or any(G.is_glass(x) for x in c.mats)):
        k = list(getattr(c, 'panes', {}))[:2]
        add(
            1,
            'The glass was not recognized, so the windows will be opaque and you cannot see out of the car.'
            + (
                ' The windows use: '
                + '; '.join(desc(i) for i in k)
                + '. If it is used only on the windows, write that it is glass. If the roof uses it too, write a rule that cuts out just the window area.'
                if k
                else ''
            ),
            f'm{k[0]}' if k else 'm?',
            'glass',
            'M_glass',
        )
    small = np.bincount(s.mat, A, len(c.mats)) < 0.8
    for n, ok, z in (
        ('front lights (daytime running lights, headlights)', seen('M_light_drl') or seen('M_light_low'), 1),
        ('taillights', seen('M_light_tail'), -1),
    ):
        if ok:
            continue
        far = np.bincount(s.mat[ex], A[ex] * (C[ex, 2] * z > 1.45), len(c.mats))
        al = np.maximum(np.bincount(s.mat[ex], A[ex], len(c.mats)), 1e-9)
        col = [np.clip(SRGB(x.mean()), 0, 1) for x in c.mats]
        like = np.array(
            [
                (far[i] / al[i])
                * (
                    1
                    + (G.name_hint(x.name) == 'light')
                    + 0.8 * bool(x.glow().max() > 0.01)
                    + (float(col[i][0] - max(col[i][1:])) if z < 0 else 0.5 * float(min(col[i])))
                )
                if far[i] > 0.001 and small[i] and use[i] not in ('M_glass', 'M_glass_tint', 'M_paint', 'M_rubber')
                else 0
                for i, x in enumerate(c.mats)
            ]
        )
        hint = [int(i) for i in np.argsort(-like)[:3] if like[i] > 0.35]
        name = 'daytime running light' if z > 0 else 'taillight'
        both = False
        # Headlights and taillights share one material: replace it only at this end
        if hint:
            g = s.mat == hint[0]
            both = A[g & (C[:, 2] * z < -1.2)].sum() > 0.1 * A[g].sum()
        add(
            1,
            f'The {n} were not recognized, so nothing lights up there when the lights are on.'
            + (
                ' Most likely: ' + '; '.join(desc(i) for i in hint)
                if hint
                else ' No material looks like a light; the lights may be painted on a texture.'
            )
            + (
                f'. m{hint[0]} is used at both ends; the line below changes only the {"front" if z > 0 else "rear"} half.'
                if both
                else ''
            ),
            'rules' if both else f'm{hint[0]}' if hint else 'm?',
            [
                dict(
                    pick=f'm{hint[0]}',
                    box=[[None, None, 1], [None, None, None]] if z > 0 else [[None, None, None], [None, None, -1]],
                    use=name,
                )
            ]
            if both
            else name,
            'M_light_drl' if z > 0 else 'M_light_tail',
        )
    # Uncertain materials
    for i in np.argsort(-np.bincount(s.mat, vis + vin * 0.5, len(c.mats))):
        v = m['materials'][f'm{i}']
        g = s.mat == i
        if not g.any() or f'm{i}' in fixed:
            continue
        share = float(vis[g].sum() / tot)
        inside = float(vin[g].sum() / max(vin.sum(), 1))
        if getattr(c.mats[i], 'pane', False):
            add(
                2,
                f'Material m{i} "{c.mats[i].name}" is opaque in the original model but used only on the windows, so it was replaced with glass. Look at comparison.png and switch it back if that is wrong.',
                f'm{i}',
                'keep as is',
            )
            continue
        if (
            v['conf'] < 0.5
            and (share > 0.004 or inside > 0.02)
            and not (v['use'] == 'keep' and c.mats[i].base_tex is not None)
        ):
            add(
                2 if share > 0.015 or inside > 0.06 else 3,
                f'Not sure about {desc(i)}. Currently treated as "{USE_NAMES.get(v["use"], v["use"])}".',
                f'm{i}',
                USE_NAMES.get(v['use'], v['use']),
            )
    # Uncertain islands
    ar = np.bincount(s.isl, A)
    fp = np.zeros(len(ar), int)
    fp[s.isl] = s.part
    vi = np.bincount(s.isl, vis)
    n = 0
    for i in np.argsort(-vi):
        if n >= 8 or vi[i] < 0.004 * tot:
            break
        k = c.names[i]
        if c.conf[i] >= 0.55 or k in fixed or k.split('.')[0] in fixed or 'door outline' in str(c.why[i]):
            continue
        g = s.isl == i
        n += 1
        add(
            3,
            f'Piece {k} ({where(C[g], A[g])}, {int(g.sum())} faces) currently counts as "{part_label(PLIST[fp[i]])}": {c.why[i]}.',
            k,
            part_label(PLIST[fp[i]]),
        )
    return [x for x in out if x['key'] not in fixed or x['key'] in ('o?', 'o?.?', 'm?', 'rules', None)]


def settle(asks, c, rep):
    """Look back after the split: parts that a rule has cut out and materials that are now in place no longer need to be
    asked about
    """
    got = {PLIST[i] for i in np.unique(c.s.part)} | {n for f in rep['files'].values() for n in f['materials']}
    return [a for a in asks if not a.get('need') or a['need'] not in got]


def write(folder, asks, cmd, split=True):
    """Write report.txt and, the first time, an overrides.json template (an existing one is not overwritten, so the
    user's edits are safe)
    """
    import json

    J = lambda v: json.dumps(v, ensure_ascii=False)
    L = [
        'Look at comparison.png first: the original on the left, the split car in the middle, the doors open on the right.'
        if split
        else 'Nothing has been split yet, so comparison.png shows only the original.',
        '',
    ]
    tpl = [
        '{',
        '  // Left: the ID (look it up in details/2_object_ids.png, 3_material_ids.png or 6_piece_ids.png). Right: what it is.',
        '  // Lines that start with // are ignored. To use one, remove the // at the start and correct the right side (replace IDs that contain ? with real ones).',
        '',
    ]
    n = 0
    for lv in (1, 2, 3):
        g = [a for a in asks if a['level'] == lv]
        if not g:
            continue
        L += [LEVEL[lv]]
        tpl += [f'  // ---- {LEVEL[lv]}'] if any(a['key'] for a in g) else []
        for a in g:
            n += 1
            L += [f'  {n}. {a["text"]}' + (f'\n      Write: {J(a["key"])}: {J(a["value"])}' if a['key'] else '')]
            if a['key']:
                tpl += [f'  // {n}. {a["text"]}', f'  // {J(a["key"])}: {J(a["value"])},']
        L += ['']
    if not n:
        L += ['Nothing needs your attention.', '']
    L += [
        'To correct something: open overrides.json, write a few lines as explained there, and run again (note the added --fix):',
        '  ' + cmd,
        '',
        'Parts you can write on the right: '
        + ', '.join(
            sorted(
                {part_label(p) for p in PLIST if p not in ('cabin', 'dash')} | {'dashboard', 'cabin', 'drop'},
                key=lambda t: (len(t), t),
            )
        ),
        'Materials you can write on the right: ' + ', '.join(dict.fromkeys(USE_NAMES.values())),
    ]
    open(os.path.join(folder, 'report.txt'), 'w').write('\n'.join(L) + '\n')
    p = os.path.join(folder, 'overrides.json')
    if not os.path.exists(p):
        open(p, 'w').write('\n'.join(tpl) + '\n}\n')
    return n
