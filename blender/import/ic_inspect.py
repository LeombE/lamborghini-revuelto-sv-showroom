"""Inspection: writes the overview sheets, a text report, a draft map.json and the ID buffers that pick reads."""

import json, os
import numpy as np
import ic_core, ic_draw as D, ic_guess as G, ic_map
from ic_geom import in_poly

EXT = ['left', 'front34', 'front', 'right', 'rear34', 'rear', 'top', 'bottom']
INN = ['driver', 'passenger', 'console', 'seats', 'doorcard']
SIZE = (1300, 660)


def part_color():
    p = D.palette(len(G.PLIST))
    p[G.PID['body']] = (0.62, 0.66, 0.70)
    p[G.PID['drop']] = (1, 0, 1)
    p[G.PID['door_L']] = (0.95, 0.45, 0.15)
    p[G.PID['door_R']] = (0.98, 0.72, 0.2)
    p[G.PID['cabin']] = (0.45, 0.52, 0.35)
    p[G.PID['dash']] = (0.35, 0.45, 0.62)
    return p


def interior_quality(c):
    """Whether the interior is good enough to use. Returns (usable or not, explanation, figures)."""
    s, sv = c.s, c.sv
    P = np.array(G.PLIST)[s.part]
    inn = np.isin(P, [p for p in G.PLIST if G.FILE[p] in ('dash', 'cabin')])
    n = int(inn.sum())
    seen = sv.front_in + sv.back_in
    cov = float(seen[inn].sum() / (3 * 1400 * 700))
    wheel = c.sw is not None
    seats = [p for p in ('seat_L', 'seat_R') if (P == p).sum() > 200]
    ok = n > 25000 and wheel and len(seats) == 2 and cov > 0.35
    return (
        ok,
        f'{n} triangles in the cabin, the interior fills {cov * 100:.0f}% of the view from inside, steering wheel {"found" if wheel else "not found"}, seats {"recognized" if len(seats) == 2 else "not recognized"}',
        dict(tris=n, cover=round(cov, 3)),
    )


def door_state(c):
    """Whether the doors are separate: how much of the outermost layer inside the door outline already belongs to
    separate door islands
    """
    out = {}
    for side, sg in (('L', 1), ('R', -1)):
        cam, idx = c.sv.shots['left' if sg > 0 else 'right']
        y, x, f, p, w, d = D.hits(c.s, cam, idx)
        q = p[:, [2, 1]]
        m = in_poly(c.outline, q)
        own = np.isin(c.s.part[f], [G.PID[f'{a}_{side}'] for a in ('door', 'handle')])
        glass = c.sv.glass[f] if len(c.sv.glass) == len(c.s) else np.zeros(len(f), bool)
        skin = m & ~glass
        out[side] = dict(
            skin=round(float(own[skin].mean()) if skin.any() else 0, 3),
            glass=round(float(own[m & glass].mean()), 3) if (m & glass).sum() > 200 else None,
        )
    return out


def examine(c):
    """Draw conclusions: what each material and object appears to be, whether the interior is usable, whether the doors
    are separate. Returns (draft map, door state).
    """
    s = c.s
    c.names = c.isl_names()
    ms, c.paint = G.guess_materials(s, c.mats, c.sv, c.wheels, s.part, c.outline, c.belt)
    rules = G.auto_rules(c, ms, c.paint)
    os_ = G.summarize_objects(s, c.objs, c.part, c.conf, c.why)
    q_ok, q_txt, q = interior_quality(c)
    doors = door_state(c)
    info = c.info
    notes = list(info['notes'])
    if c.al['confidence'] < 0.5:
        notes.insert(
            0, 'Four wheels were not found reliably, so the alignment cannot be trusted: give the four wheel centers'
        )
    if c.al['front_confidence'] < 0.7:
        notes.append(
            'Not sure which end is the front, check the pictures. If it is the wrong one, write "front_reversed": true'
        )
    if c.sw and c.sw['side'] == 'R':
        notes.append(
            'The steering wheel is on the right: a right-hand-drive car, or a mirrored model. To swap left and right, write "sides_reversed": true (lettering on the car will then read backwards)'
        )
    if info.get('unsteer'):
        notes.append(f'The front wheels were steered, turned straight (degrees): {info["unsteer"]}')
    if info['flipped']:
        notes.append(f'Faces that were inside out, flipped: {info["flipped"]}')
    if info['renormal']:
        notes.append(f'Faces with normals pointing away from their front side, corrected: {info["renormal"]}')
    if sum(info['clean']):
        notes.append(f'Removed faces: {info["clean"][0]} without area, {info["clean"][1]} duplicates')
    if info.get('animations'):
        notes.append(
            f'Contains animations ({len(info["animations"])}), the rest pose is used. Animated nodes: {", ".join(info["animated"][:12])}'
        )
    for k, v in c.junk.items():
        notes.append(f'o{k} "{c.objs[k]["name"]}" is not part of the car: {v}')
    dn = {
        k: 'the door is already a separate piece'
        if v['skin'] > 0.8
        else 'the door is not separate, it will be cut along the outline'
        if v['skin'] < 0.2
        else 'only part of the door is separate, the rest will be cut along the outline'
        for k, v in doors.items()
    }
    parts = ['exterior', 'wheels', 'details'] + (['dash', 'cabin'] if q_ok else [])
    notes.append(f'Interior: {q_txt}. ' + ('It can be used' if q_ok else 'Better to keep our own dashboard and cabin'))
    notes += [
        f'{"Left" if k == "L" else "Right"} side: {v} (already separate: {doors[k]["skin"] * 100:.0f}% of the skin'
        + ('' if doors[k]['glass'] is None else f', {doors[k]["glass"] * 100:.0f}% of the window')
        + ')'
        for k, v in dn.items()
    ]
    [notes.append('Added a rule automatically: ' + json.dumps(r, ensure_ascii=False)) for r in rules]
    m = ic_map.draft(c, os_, ms, parts, notes)
    m['rules'] = rules
    return m, doors


def run(o):
    os.makedirs(o.out, exist_ok=True)
    print('Opening', o.file)
    c = ic_core.prepare(o.file, os.path.join(o.out, 'work'), inner=o.inner, subsurf=o.subsurf, hidden=o.hidden)
    m, _ = examine(c)
    save_map(m, os.path.join(o.out, 'map.json'))
    pictures(c, o.out, o.quick)
    report(c, m, o.out)
    print(open(os.path.join(o.out, 'report.txt')).read())
    print('map.json and the pictures are in', o.out)


def save_map(m, path):
    if os.path.exists(path):
        old = path[:-5] + '.old.json'
        os.replace(path, old)
        print('The previous map.json was renamed to', old)
    ic_map.dump(m, path)


def report(c, m, out):
    s = c.s
    notes = m['inspection_notes']
    A = s.area()
    L = [
        f'File {os.path.basename(c.info["model"])}  {c.info["format"]}  {c.info["mb"]} MB',
        f'Triangles {c.info["tris"]}, objects {len(c.objs)}, materials {len(c.mats)}, pieces {len(c.part)}',
        f'Source file: up {c.al["up"]}, front {c.al["front"]}, left {c.al["left"]}, scale ×{c.al["scale"]:.6g}; confidence: alignment {c.al["confidence"]}, front {c.al["front_confidence"]}',
        'Based on: ' + '; '.join(c.al['why']),
        '',
        'Dimensions (m)            model real car     diff',
    ]
    L += [f'  {n:<20} {a:8.3f} {b:8.3f} {d:+8.3f}' + ('  ←' if abs(d) > 0.03 else '') for n, a, b, d in c.table]
    lic = c.info.get('license') or {}
    L += [
        '',
        'License: '
        + (
            '; '.join(f'{k} {v}' for k, v in lic.items())
            if lic
            else 'not given in the file, look it up on the download page'
        ),
        '',
        'Notes:',
    ] + ['  - ' + n for n in notes]
    if c.sw:
        L += [
            '',
            f'Steering wheel: center {np.round(c.sw["center"], 3).tolist()}, tilt {c.sw["tilt"]:.1f}°, outer radius {c.sw["radius"]:.3f}',
        ]
    n = np.bincount(s.part, minlength=len(G.PLIST))
    a = np.bincount(s.part, A, len(G.PLIST))
    L += ['', 'Automatic split (faces per part):'] + [
        '  ' + ', '.join(f'{G.PLIST[i]} {n[i]}' for i in np.argsort(-a) if n[i])
    ]
    L += ['', 'Materials:'] + [
        f'  {k} {v["name"][:28]:<28} -> {v["use"]:<16} {v["conf"]:.2f}  {v["why"]}' for k, v in m['materials'].items()
    ]
    T = [(f'm{i}', k, t) for i, x in enumerate(c.mats) for k, t in x.texs().items()]
    L += (
        ['', 'Textures:']
        + [
            f'  {i} {k:<6} {t.name[:40]:<40} {t.info()[0]}×{t.info()[1]}'
            + (f'  cannot be read: {t.err}' if t.err else '')
            for i, k, t in T
        ]
        if T
        else ['', 'No textures']
    )
    L += ['', 'Objects (by area, first 60; all of them are in map.json):'] + [
        f'  {k} {v["name"][:34]:<34} {v["tris"]:>7} faces  {v["part"]:<14} {v["conf"]:.2f}  {v["why"]}'
        for k, v in list(m['objects'].items())[:60]
    ]
    open(os.path.join(out, 'report.txt'), 'w').write('\n'.join(L) + '\n')


def pictures(c, O, quick=False):
    s, sv = c.s, c.sv
    os.makedirs(os.path.join(O, 'work'), exist_ok=True)
    views = EXT + (INN if len(c.part) else []) if not quick else ['left', 'front34', 'rear34', 'top', 'driver', 'seats']
    P = part_color()
    nm = len(c.mats)
    no = len(c.objs)
    T = s.tri()
    C = T.mean(1)
    top = (C[:, 1] < 0.90) | (C[:, 2] < -1.0)
    side = (C[:, 0] < 0.60) & (np.abs(C[:, 2]) < 2.6)
    cuts = {}
    if not quick:
        for n, k, v in (('cut_top', top & ~sv.glass, 'top'), ('cut_side', side & ~sv.glass, 'left')):
            g = D.Scene(s, k)
            cuts[n] = g.shoot(v, SIZE)
            g.close()
    shots = [(v, *sv.shot(v, SIZE)) for v in views] + [(k, *v) for k, v in cuts.items()]
    store = {}
    pal = D.palette(max(nm, no, int(np.bincount(s.isl).size)))

    def page(name, ims, cols=3):
        D.sheet(ims, cols, os.path.join(O, name))
        store[name] = [(v, i % cols, i // cols) for i, (v, *_) in enumerate(shots)]

    page('1_original.png', [D.look(s, c.mats, cam, idx, title=D.VIEW_NAMES[v]) for v, cam, idx in shots])
    page(
        '2_object_ids.png',
        [
            D.paint(s, cam, idx, pal[s.obj], s.obj, {i: f'o{i}' for i in range(no)}, title=D.VIEW_NAMES[v])
            for v, cam, idx in shots
        ],
    )
    page(
        '3_material_ids.png',
        [
            D.paint(s, cam, idx, pal[s.mat], s.mat, {i: f'm{i}' for i in range(nm)}, title=D.VIEW_NAMES[v])
            for v, cam, idx in shots
        ],
    )
    page(
        '4_auto_parts.png',
        [
            D.paint(
                s,
                cam,
                idx,
                P[s.part],
                s.part,
                {i: p for i, p in enumerate(G.PLIST) if p != 'body'},
                title=D.VIEW_NAMES[v],
                fs=13,
            )
            for v, cam, idx in shots
        ],
    )
    if not quick:
        page(
            '6_piece_ids.png',
            [
                D.paint(
                    s, cam, idx, pal[s.isl], s.isl, dict(enumerate(c.names)), title=D.VIEW_NAMES[v], fs=11, minpx=160
                )
                for v, cam, idx in shots
            ],
        )
    for v, f in (('left', '5_side_grid_left.png'), ('right', '5_side_grid_right.png')):
        z, h = (0, 2.7) if c.al['confidence'] < 0.5 else (0.15, 1.35)
        cam, idx = sv.out.shoot(
            dict(pos=(9 if v == 'left' else -9, 0.62, z), at=(0, 0.62, z), height=h, fit=False), (2600, 1360)
        )
        im = D.look(s, c.mats, cam, idx)
        D.grid(im, cam, [((230, 0, 0), [*c.outline, c.outline[0]]), ((255, 150, 0), c.belt)], 0.05).save(
            os.path.join(O, f)
        )
    np.savez_compressed(
        os.path.join(O, 'work', 'ids.npz'),
        sheets=json.dumps(store),
        size=SIZE,
        **{f'idx_{v}': idx[::2, ::2].astype(np.int32) for v, cam, idx in shots},
        **{
            f'cam_{v}': np.concatenate([cam.pos, cam.at, cam.u, [cam.height or 0, cam.fov or 0]])
            for v, cam, idx in shots
        },
        P=s.P.astype('f'),
        F=s.F,
        isl=s.isl,
        obj=s.obj,
        mat=s.mat,
        part=s.part,
        names=np.array(c.names),
        objn=np.array([x['name'] for x in c.objs]),
        matn=np.array([x.name for x in c.mats]),
    )
    D.legend(
        [
            (P[i], f'{p}  {G.PARTS[p]}  {int((s.part == i).sum())} faces')
            for i, p in enumerate(G.PLIST)
            if (s.part == i).any()
        ],
        os.path.join(O, '4_legend.png'),
        560,
        'Part colors',
    )


def pick(o):
    """Pixel on an overview sheet -> object, island, material, part and coordinates"""
    z = np.load(os.path.join(o.dir, 'work', 'ids.npz'))
    sheets = json.loads(str(z['sheets']))
    name = next(
        (k for k in sheets if k.startswith(o.image.split('.')[0].split('/')[-1][:3]) or k == os.path.basename(o.image)),
        None,
    )
    if not name:
        raise SystemExit(f'No such picture, choose from {list(sheets)}')
    W, H = z['size'] // 2
    pad = 6
    P, F = z['P'], z['F']
    for t in o.xy:
        x, y = map(float, t.split(','))
        cx, cy = int((x - pad) // (W + pad)), int((y - pad) // (H + pad))
        v = next((q[0] for q in sheets[name] if q[1] == cx and q[2] == cy), None)
        if v is None:
            print(t, '-> not inside any view')
            continue
        lx, ly = int(x - pad - cx * (W + pad)), int(y - pad - cy * (H + pad))
        idx = z[f'idx_{v}']
        f = int(idx[min(ly, idx.shape[0] - 1), min(lx, idx.shape[1] - 1)])
        if f < 0:
            print(f'{t} -> {D.VIEW_NAMES[v]}: empty spot')
            continue
        k = z[f'cam_{v}']
        cam = D.Cam(
            dict(pos=k[:3], at=k[3:6], up=k[6:9], fit=False, **({'height': k[9]} if k[9] else {'fov': k[10]})),
            (int(W), int(H)),
        )
        a, d = cam.rays(np.array([lx]), np.array([ly]))
        T = P[F[f]].astype(float)
        n = np.cross(T[1] - T[0], T[2] - T[0])
        p = a[0] + ((T[0] - a[0]) @ n) / (d[0] @ n) * d[0]
        print(
            f'{t} -> {D.VIEW_NAMES[v]}: object o{z["obj"][f]} "{z["objn"][z["obj"][f]]}", piece {z["names"][z["isl"][f]]} ({int((z["isl"] == z["isl"][f]).sum())} faces), material m{z["mat"][f]} "{z["matn"][z["mat"][f]]}", guessed as {G.PLIST[z["part"][f]]}, position {np.round(p, 3).tolist()}'
        )
