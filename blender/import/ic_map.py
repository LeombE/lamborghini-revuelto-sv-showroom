"""map.json: inspect writes the draft, the user edits it, build follows it. This module reads, writes and checks it, and
executes the rules.
"""

import json, os, re
import numpy as np
import ic_spec as S
from ic_geom import in_poly, patches, slice_box, slice_plane, slice_polygon
from ic_guess import PARTS, PID, PLIST, face_glow

HELP = [
    "IDs: o3 = object 3, o3.17 = piece 17 of that object (a piece is one connected chunk of mesh), m5 = material 5. The labels on the overview sheets are these IDs. If you do not know an ID, look up a pixel of a sheet with import_car.py pick.",
    "Coordinates are always web coordinates after alignment (meters): +x is left, +y is up, +z is the front. Read them off 5_side_grid_left.png.",
    "use in materials: a name that starts with M_ = replace with our material; keep = keep the original texture; split = see rules. two_sided:true = visible from both sides (thin sheets, inside of the fenders); smooth:35 = recompute the normals at 35 degrees.",
    "part in objects: auto = every piece in it is assigned by its position; or write a part name, and the whole object goes to that part. drop = leave it out.",
    "pieces: assign a single piece, for example \"o3.17\": \"wing\". Takes priority over objects.",
    "rules: run from top to bottom, later ones override earlier ones. Each rule first selects (pick / part / box / plane / outline / near / color; with several of them, all must match), then acts (to = which part it goes to, use = which material it gets).",
    "  how: cut = really cut along the border (default), whole = take the whole piece if at least 60% of it is in range, faces = no cutting, pick faces by their centers. mirror:true = do it on both sides, L and R in part names are swapped automatically.",
    "  Example: {\"pick\":\"o1\",\"box\":[[0.93,0.66,0.60],[1.25,0.95,1.10]],\"how\":\"cut\",\"to\":\"mirror_L\",\"mirror\":true}",
    "  Example: {\"part\":\"body\",\"plane\":{\"at\":[0,0.93,-2.0],\"dir\":[0,1,0]},\"box\":[[-1,0.9,-2.5],[1,1.3,-1.9]],\"to\":\"wing\"}",
    "  Example: {\"near\":[0.97,0.5,0.3],\"angle\":30,\"to\":\"door_L\"}   starts at this point and follows the smooth surface up to a crease or a shut line",
    "  Example: {\"pick\":\"m1\",\"color\":\"#8ea3ad\",\"tol\":0.12,\"use\":\"M_paint\"}   picks the paint by texture color when the whole car shares one texture",
    "  Example: {\"pick\":\"m7\",\"lit\":0.35,\"box\":[[null,null,null],[null,null,-1]],\"use\":\"M_light_tail\"}   turns the lit faces of an emission texture into the taillight, the rest stays as it is",
    "doors.mode: auto = use the door skin as it is if it is already a separate piece, otherwise cut along outline; cut = always cut; pieces = use only the pieces that were assigned, no cutting. outline is a list of [z, y] points, belt is the beltline (glass above it).",
    "Part names: "
    + '; '.join(f'{k} = {v}' for k, v in PARTS.items() if k == 'btn_R' or not re.search(r'_(FR|RL|RR|R)$', k))
    + '. Every name with _L also exists with _R, every name with _FL also with _FR, _RL and _RR.',
]


def sig(v, n=5):
    return (
        [sig(x, n) for x in v]
        if isinstance(v, (list, tuple, np.ndarray))
        else round(float(v), n)
        if isinstance(v, (float, np.floating))
        else int(v)
        if isinstance(v, np.integer)
        else v
    )


def draft(c, obj_sum, mat_sum, parts, notes):
    A = c.s.area()
    m = {'help': HELP, 'inspection_notes': notes}
    m['source'] = dict(file=c.info['model'], sha1=c.info['sha1'], tris=c.info['tris'], format=c.info['format'])
    m['license'] = c.info.get('license') or {}
    m['align'] = dict(
        matrix=sig(c.matrix, 9), flip_front=False, mirror=False, nudge=[0, 0, 0], stretch=[1, 1, 1], wheel_points=None
    )
    m['wheels'] = {k: dict(center=sig(v[0]), radius=sig(v[1]), width=sig(v[2])) for k, v in sorted(c.wheels.items())}
    m['doors'] = dict(
        mode='auto',
        outline=sig(c.outline, 3),
        belt=sig(c.belt, 3),
        pivot=list(S.PIVOT['L']),
        crease=30,
        inner=True,
        jamb=True,
    )
    m['steering'] = (
        dict(center=sig(c.sw['center']), axis=sig(c.sw['axis']), radius=sig(c.sw['radius'])) if c.sw else None
    )
    m['screens'] = dict(driver='auto', center='auto', passenger='auto')
    m['output'] = dict(parts=parts, texture_max=2048, budget={}, backing=True)
    m['materials'] = {
        f'm{i}': dict(name=x.name, use=u, conf=k, why=w, two_sided=False, area=sig(A[c.s.mat == i].sum(), 3))
        for i, (x, (u, k, w)) in enumerate(zip(c.mats, mat_sum))
    }
    m['objects'] = {
        f'o{i}': dict(
            name=x['name'],
            part='drop' if i in c.junk else p,
            conf=round(k, 2),
            why=c.junk.get(i, w),
            tris=x['tris'],
            **({'auto': 'junk'} if i in c.junk else {}),
        )
        for i, (x, (p, k, w)) in enumerate(zip(c.objs, obj_sum))
    }
    m['pieces'] = {}
    m['rules'] = []
    return m


def dump(m, path):
    """One line per object, material and rule, so it is easy to edit"""
    J = lambda v: json.dumps(v, ensure_ascii=False)
    out = []
    for k, v in m.items():
        if k == 'align':
            out.append(
                f'"align": {{\n  "matrix": [{", ".join(J(r) for r in v["matrix"])}],\n  '
                + ', '.join(f'"{a}": {J(b)}' for a, b in v.items() if a != 'matrix')
                + '\n }'
            )
        elif isinstance(v, dict) and v and all(isinstance(x, dict) for x in v.values()):
            out.append(f'"{k}": {{\n' + ',\n'.join(f'  "{a}": {J(b)}' for a, b in v.items()) + '\n }')
        elif isinstance(v, dict) and k in ('doors', 'output', 'source', 'license') and v:
            out.append(f'"{k}": {{\n' + ',\n'.join(f'  "{a}": {J(b)}' for a, b in v.items()) + '\n }')
        elif isinstance(v, list) and v:
            out.append(f'"{k}": [\n' + ',\n'.join(f'  {J(x)}' for x in v) + '\n ]')
        else:
            out.append(f'"{k}": {J(v)}')
    t = '{\n ' + ',\n '.join(out) + '\n}\n'
    json.loads(t)
    open(path, 'w').write(t)


def parse(path):
    """Read JSON. Accepts // comments (at the start of a line or after its content) and trailing commas, and says where
    a mistake is.
    """
    t = open(path, encoding='utf-8-sig').read()
    t = '\n'.join(re.sub(r'^((?:[^"/]|/(?!/)|"(?:[^"\\]|\\.)*")*)//.*$', r'\1', l) for l in t.splitlines())
    t = re.sub(r',(\s*[}\]])', r'\1', t)

    def pairs(v):  # "rules" may be written several times; the lists are merged
        d = {}
        for k, x in v:
            d[k] = d[k] + x if k == 'rules' and isinstance(d.get(k), list) and isinstance(x, list) else x
        return d

    try:
        j = json.loads(t, object_pairs_hook=pairs)
    except json.JSONDecodeError as e:
        raise SystemExit(
            f'{os.path.basename(path)}, line {e.lineno}: {e.msg}\n  {(t.splitlines() + [""])[e.lineno - 1][:160]}'
        )
    if not isinstance(j, dict):
        raise SystemExit(f'{os.path.basename(path)} must start with {{ and end with }}')
    return j


# Plain-language names -> contract names. The small JSON accepts either.
PART_NAMES = {re.sub(r' \(.*', '', v): k for k, v in PARTS.items()} | {
    'body': 'body',
    'roof lining': 'headliner',
    'steering wheel': 'steering_wheel',
    'dashboard': 'dash',
    'center console': 'dash',
    'cabin': 'cabin',
    'interior': 'cabin',
    'left mirror': 'mirror_L',
    'right mirror': 'mirror_R',
    'remove': 'drop',
    'delete': 'drop',
    'auto': 'auto',
    'details': 'details',
}
MATERIAL_NAMES = {
    'paint': 'M_paint',
    'carbon fiber': 'M_carbon',
    'gloss carbon': 'M_carbon',
    'matte carbon': 'M_carbon_matte',
    'black': 'M_black',
    'matte black': 'M_black',
    'piano black': 'M_gloss',
    'gloss black': 'M_gloss',
    'glass': 'M_glass',
    'clear glass': 'M_glass',
    'tinted glass': 'M_glass_tint',
    'red accent': 'M_accent',
    'red accent line': 'M_accent',
    'rim': 'M_rim',
    'wheel rim': 'M_rim',
    'tire': 'M_rubber',
    'caliper': 'M_caliper',
    'brake disc': 'M_disc',
    'metal': 'M_metal',
    'chrome': 'M_chrome',
    'exhaust': 'M_exhaust',
    'grille': 'M_mesh',
    'lamp lens': 'M_lens',
    'license plate': 'M_plate',
    'badge': 'M_badge',
    'engine': 'M_engine',
    'white lettering': 'M_white',
    'reflector': 'M_reflector',
    'honeycomb': 'M_honeycomb',
    'headlight housing': 'M_carbon_deep',
    'daytime running light': 'M_light_drl',
    'low beam': 'M_light_low',
    'headlight': 'M_light_low',
    'taillight': 'M_light_tail',
    'brake light': 'M_light_brake',
    'turn signal': 'M_light_turn',
    'suede': 'M_alcantara',
    'leather': 'M_leather',
    'light leather': 'M_leather_light',
    'stitching': 'M_stitch',
    'interior carbon fiber': 'M_int_carbon',
    'interior black': 'M_int_black',
    'interior gloss black': 'M_int_gloss',
    'interior metal': 'M_int_metal',
    'dark gray metal': 'M_int_metal_dark',
    'red knob': 'M_knob_red',
    'seat belt': 'M_belt',
    'carpet': 'M_carpet',
    'interior red': 'M_int_accent',
    'headliner': 'M_headliner',
    'mirror': 'M_mirror',
    'mirror glass': 'M_mirror',
    'keep as is': 'keep',
    'as is': 'keep',
    'keep': 'keep',
}
SECTIONS = (
    'source',
    'license',
    'align',
    'wheels',
    'doors',
    'steering',
    'screens',
    'output',
    'materials',
    'objects',
    'pieces',
    'rules',
)
KEY_NAMES = {
    'wheel_centers': 'wheel_points',
    'steering_wheel': 'steering',
    'front_reversed': 'flip_front',
    'sides_reversed': 'mirror',
    'door_outline': 'outline',
    'rules': 'rules',
    'license': 'license',
}
WHEEL_NAMES = {'front_left': 'FL', 'front_right': 'FR', 'rear_left': 'RL', 'rear_right': 'RR'}


def part_name(v):
    v = str(v).strip()
    return PART_NAMES.get(v, PART_NAMES.get(v.lower(), v))


def mat_name(v):
    v = str(v).strip()
    return MATERIAL_NAMES.get(v, MATERIAL_NAMES.get(v.lower(), v))


def deep(a, b):
    """Lay b over a: dicts are merged entry by entry, rules are appended, everything else is replaced"""
    for k, v in b.items():
        if isinstance(v, dict) and isinstance(a.get(k), dict):
            deep(a[k], v)
        elif k == 'rules' and isinstance(a.get(k), list):
            a[k] = a[k] + v
        else:
            a[k] = v
    return a


def load_fix(path):
    """Small JSON (overrides.json) -> map.json format. Example: {"m5": "taillight", "o3": "left door", "o7.12": "left
    side mirror", "flip_front": true}; for fine-tuning, any section of map.json can be written in directly
    """
    m = {}
    for k, v in (parse(path) if path else {}).items():
        k = str(k).strip()
        k = KEY_NAMES.get(k, k)
        if v is None or k.startswith('help'):
            continue
        if re.match(r'^m\d+$', k):
            m.setdefault('materials', {})[k] = (
                {**v, **({'use': mat_name(v['use'])} if 'use' in v else {})}
                if isinstance(v, dict)
                else {'use': mat_name(v)}
            )
        elif re.match(r'^o\d+$', k):
            m.setdefault('objects', {})[k] = (
                {**v, **({'part': part_name(v['part'])} if 'part' in v else {})}
                if isinstance(v, dict)
                else {'part': part_name(v)}
            )
        elif re.match(r'^o\d+\.\d+$', k):
            m.setdefault('pieces', {})[k] = part_name(v)
        elif k == 'wheel_points':
            m.setdefault('align', {})[k] = {WHEEL_NAMES.get(a, a): b for a, b in v.items()}
        elif k in ('flip_front', 'mirror'):
            m.setdefault('align', {})[k] = bool(v)
        elif k == 'outline':
            m.setdefault('doors', {})[k] = v
        elif k in SECTIONS:
            m[k] = (
                deep(m[k], v)
                if isinstance(m.get(k), dict) and isinstance(v, dict)
                else m.get(k, []) + v
                if k == 'rules'
                else v
            )
        else:
            raise SystemExit(
                f'{os.path.basename(path)}: cannot make sense of {k!r}. On the left, write an ID (m5, o3, o7.12) or one of: {", ".join(KEY_NAMES)}. For fine tuning, use the section names of map.json: {", ".join(SECTIONS)}'
            )
    for r in m.get('rules') or []:
        if 'to' in r:
            r['to'] = part_name(r['to'])
        if 'use' in r:
            r['use'] = mat_name(r['use'])
    return check(m, os.path.basename(path or ''))


def check(m, name='map.json'):
    """Stop on a wrong name or ID and say what is wrong"""
    import ic_out

    bad = []
    lib = ('keep', 'split', *ic_out.lib_mats())
    for k, v in (m.get('materials') or {}).items():
        if v.get('use', 'keep') not in lib:
            bad.append(f'material {k} is set to {v.get("use")!r}')
    for k, v in (m.get('objects') or {}).items():
        if v.get('part', 'auto') not in ('auto', *PLIST):
            bad.append(f'object {k} is set to {v.get("part")!r}')
    for k, v in (m.get('pieces') or {}).items():
        if v not in PLIST:
            bad.append(f'piece {k} is set to {v!r}')
        if not re.match(r'^o\d+\.\d+$', k):
            bad.append(f'piece IDs look like o3.17, not {k!r}')
    for i, r in enumerate(m.get('rules') or []):
        if r.get('to') is not None and r['to'] not in PLIST:
            bad.append(f'rule {i + 1} has to = {r["to"]!r}')
        if r.get('use') is not None and r['use'] not in lib:
            bad.append(f'rule {i + 1} has use = {r["use"]!r}')
        if r.get('how', 'cut') not in ('cut', 'whole', 'faces'):
            bad.append(f'rule {i + 1} has how = {r["how"]!r}')
        if not {'to', 'use'} & set(r):
            bad.append(f'rule {i + 1} has neither to nor use')
    if bad:
        raise SystemExit(
            f'{name} contains something unknown:\n  '
            + '\n  '.join(bad)
            + '\nParts you can write (plain name=internal name, either works): '
            + ', '.join(f'{a}={b}' for a, b in PART_NAMES.items())
            + '\nMaterials you can write (same notation): '
            + ', '.join(f'{a}={b}' for a, b in MATERIAL_NAMES.items())
        )
    return m


def read(path):
    return check(parse(path), os.path.basename(path))


def other(p):
    q = (
        re.sub(
            r'_(FL|FR|RL|RR|L|R)$',
            lambda m: '_' + {'L': 'R', 'R': 'L', 'FL': 'FR', 'FR': 'FL', 'RL': 'RR', 'RR': 'RL'}[m[1]],
            p,
        )
        if p
        else p
    )
    return q if q in PID else p


def selector(c, text):
    """Select faces by "o3", "o3.17", "m5" or a part name; join several with & to require all of them"""
    s = c.s
    ok = np.ones(len(s), bool)
    for t in str(text).split('&'):
        t = t.strip()
        if re.match(r'^o\d+$', t):
            ok &= s.obj == int(t[1:])
        elif re.match(r'^o\d+\.\d+$', t):
            names = c.names
            ok &= s.isl == names.index(t) if t in names else False
        elif re.match(r'^m\d+$', t):
            ok &= s.mat == int(t[1:])
        elif t in PID:
            ok &= s.part == PID[t]
        else:
            raise SystemExit(f'cannot make sense of the selection {t!r} (write o3, o3.17, m5 or a part name)')
    return ok


def texture_color(c, sel):
    """Texture color at the center of each selected face (sRGB 0..1)"""
    s = c.s
    out = np.zeros((len(s), 3))
    uv = s.UV[:, :, :2].mean(1)
    for i in np.unique(s.mat[sel]):
        g = sel & (s.mat == i)
        M = c.mats[i]
        im = M.base_tex.image() if M.base_tex is not None else None
        b = np.asarray(M.base[:3], float)
        if im is None:
            out[g] = np.where(b <= 0.0031308, b * 12.92, 1.055 * np.maximum(b, 1e-9) ** (1 / 2.4) - 0.055)
            continue
        a = np.asarray(im.convert('RGB')) / 255.0
        h, w = a.shape[:2]
        out[g] = a[((1 - uv[g, 1]) % 1 * h).astype(int) % h, (uv[g, 0] % 1 * w).astype(int) % w]
    return out


def hexrgb(h):
    h = h.lstrip('#')
    return np.array([int(h[i : i + 2], 16) / 255 for i in (0, 2, 4)])


def apply_rules(c, rules, log=print):
    """Apply the rules in order"""
    s = c.s
    c.dim = set()
    for i, r in enumerate(rules or []):
        for flip in (False, True) if r.get('mirror') else (False,):
            sg = -1 if flip else 1
            to = other(r.get('to')) if flip else r.get('to')
            pk = r.get('pick')
            pk = [pk] if isinstance(pk, str) else pk
            ok = np.zeros(len(s), bool) if pk else np.ones(len(s), bool)
            for t in pk or []:
                ok |= selector(c, other(t) if flip and t in PID else t)
            if r.get('part'):
                ps = [r['part']] if isinstance(r['part'], str) else r['part']
                ok &= np.isin(s.part, [PID[other(p) if flip else p] for p in ps])
            how = r.get('how', 'cut')
            how = 'faces' if how == 'cut' and {'near', 'color', 'lit'} & set(r) else how
            n0 = len(s)
            box = r.get('box')
            lo = hi = None
            if box:
                b = np.array(
                    [[-1e9 if v is None else v for v in box[0]], [1e9 if v is None else v for v in box[1]]], float
                )
                b[:, 0] *= sg
                lo, hi = b.min(0), b.max(0)
            if how == 'cut':
                if box:
                    ok = ok[
                        slice_box(
                            s, ok, np.where(np.abs(lo) > 1e8, -np.inf, lo), np.where(np.abs(hi) > 1e8, np.inf, hi)
                        )
                    ]
                if r.get('plane'):
                    a, d = np.array(r['plane']['at'], float), np.array(r['plane']['dir'], float)
                    a[0] *= sg
                    d[0] *= sg
                    d /= np.linalg.norm(d)
                    ok = ok[slice_plane(s, ok, d, a @ d)]
            C = s.centers()
            m = ok.copy()
            if r.get('outline') is not None:
                pl = c.outline if r['outline'] == 'door' else [tuple(p) for p in r['outline']]
                sd = {'L': [1], 'R': [-1], 'both': [1, -1]}[r.get('side', 'both')]
                sd = [v * sg for v in sd]
                x0, x1 = r.get('x', [0.4, 9])
                on = np.any([(C[:, 0] * v > x0) & (C[:, 0] * v < x1) for v in sd], 0)
                if how == 'cut':
                    par = slice_polygon(s, ok & on, pl)
                    ok, on = ok[par], on[par]
                    C = s.centers()
                m = ok & on & in_poly(pl, C[:, [2, 1]])
            if box:
                m &= np.all((C > lo) & (C < hi), 1)
            if r.get('plane'):
                a, d = np.array(r['plane']['at'], float), np.array(r['plane']['dir'], float)
                a[0] *= sg
                d[0] *= sg
                m &= (C - a) @ d > 0
            if r.get('near'):
                p = np.array(r['near'], float) * (sg, 1, 1)
                ids, lab = patches(s, ok, r.get('angle', 30))
                q = C[ids]
                k = np.argmin(np.linalg.norm(q - p, axis=1))
                m2 = np.zeros(len(s), bool)
                m2[ids[lab == lab[k]]] = True
                m &= m2
            if r.get('color'):
                m &= np.linalg.norm(texture_color(c, m) - hexrgb(r['color']), axis=1) < r.get('tol', 0.12) * 1.732
            if r.get('lit'):
                for j in np.unique(s.mat[m]):
                    M = c.mats[j]
                    k = np.where(m & (s.mat == j))[0]
                    m[k] = (
                        face_glow(s, M, k) >= r['lit']
                        if M.emit_tex is not None and max(M.emit) > 0
                        else max(M.emit) * M.emit_k > 0.03
                    )
                    c.dim.add(int(j))
            if how == 'whole':
                A = s.area()
                n = s.isl.max() + 1
                f = np.bincount(s.isl, A * m, n) / np.maximum(np.bincount(s.isl, A * ok, n), 1e-12)
                m = ok & (f[s.isl] > r.get('min', 0.6))
            if to:
                s.part[m] = PID[to]
            if r.get('use'):
                s.use[m] = c.use_id(r['use'])
            log(
                f'  Rule {i + 1}{" (mirrored to the right)" if flip else ""}: {int(m.sum())} faces -> {to or ""}{" " + r["use"] if r.get("use") else ""}'
                + (f', cutting added {len(s) - n0} faces' if len(s) > n0 else '')
                + ('  ← nothing selected, check the range' if not m.any() else '')
            )
    for i in c.dim:
        c.mats[i].emit = [0, 0, 0]  # The lit faces are now picked out as lights; the rest no longer glow
