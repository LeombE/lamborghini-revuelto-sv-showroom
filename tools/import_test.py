"""Self-test of the car import tool:
  python tools/import_test.py [options]
One command reruns everything. That takes about 25 minutes, so run it in the background, or use the options below to
split it into chunks of one or two minutes.

What it does: scrambles stand-in cars until they look downloaded, splits them with the single command import_car.py auto
and compares the result with the originals item by item; then puts them in the showroom for an automatic playthrough and
screenshots. The three scrambled cars:
  - ours: our own five GLBs (or the blockout car if they are missing) scrambled into two big meshes, exterior and
    interior; units in cm, heading rotated 90 degrees, materials named Material.001, with textures and a ground plane;
    all four formats
  - smooth: a car whose side is one continuous skin without separate doors, all merged into one mesh; units in inches,
    heading rotated 180 degrees; all four formats
  - messy: hundreds of objects, hundreds of materials with random names, deeply nested hierarchies, non-uniform and
    negative scales, steered front wheels, some faces flipped; the taillights do not glow and are not recognized, which
    takes one line in overrides.json and a second run

Options:
  --only LIST     which tests to run: safety,convert,zip,bare,adjust,hard,web
  --cars LIST     ours,smooth,messy
  --formats LIST  glb,fbx,obj,blend
  --cases LIST    which of the hard cases to run: names,script,sketchfab,atlas,dense,nowheel,yaw23,one,...
  --work FOLDER   where the test files go
  --reuse         skip steps whose intermediate results still exist
"""

import argparse, json, os, re, shutil, struct, subprocess, sys, time, zipfile

if not (sys.flags.isolated and sys.flags.utf8_mode):
    os.execv(sys.executable, [sys.executable, '-I', '-X', 'utf8', '-u', os.path.abspath(__file__), *sys.argv[1:]])
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL, HEAVY = os.path.join(ROOT, 'blender', 'import_car.py'), os.path.join(ROOT, 'tools', 'heavy.sh')
sys.path[:0] = [os.path.join(ROOT, 'blender', 'import'), os.path.join(ROOT, 'blender'), os.path.join(ROOT, 'tools')]
WORK = os.path.join(
    os.environ.get('WORK') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '.work'),
    'shots',
    'import',
    'test',
)
PARTS = ['exterior', 'wheels', 'details', 'dash', 'cabin']
# messy is tested in only two formats
CARS = {
    'ours': dict(scale=100.0, yaw=90.0),
    'smooth': dict(scale=39.37, yaw=180.0, merge='one', ground=False),
    'messy': dict(
        scale=1000.0,
        yaw=137.0,
        merge='none',
        dup=True,
        nested=True,
        steer=14.0,
        flip_some=0.15,
        seed=11,
        dull=['M_light_tail', 'M_light_brake'],
    ),
}
ONLY = {'messy': ('fbx', 'glb')}
NOISE = re.compile(
    r'Warning|use_nodes|INFO|^\s*$|^ERROR|Failed to open|import of|Read blend|Saved|Fra:|OBJ import|FBX version|^Info|^Cycles'
)
LIMIT = dict(wheel=4.0, door=5.0, door_deg=0.2, steer=4.0, steer_deg=0.5)  # In mm and degrees
bad = []


def say(ok, text):
    print(('PASS ' if ok else 'FAIL ') + text)
    ok or bad.append(text)
    return ok


def sh(cmd, log=None, timeout=3000):
    """Run a command through the queue; returns (exit code, output, seconds)"""
    t = time.time()
    r = subprocess.run(
        ['bash', HEAVY, *cmd],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors='replace',
        timeout=timeout,
        cwd=ROOT,
    )
    out = '\n'.join(l for l in r.stdout.splitlines() if not NOISE.search(l))
    if log:
        open(log, 'w').write(out)
    return r.returncode, out, time.time() - t


def tool(*a, log=None):
    return sh([sys.executable, TOOL, *map(str, a)], log)


# ---------- Make the stand-ins ----------
def make(car, work, variant='car', **kw):
    """Make a stand-in car in a separate process: the originals go to work/car/truth, the scrambled files to
    work/car/dl
    """
    import ic_fake as F

    truth, dl = os.path.join(work, car, 'truth'), os.path.join(work, car, 'dl')
    os.makedirs(truth, exist_ok=True)
    if not os.path.exists(os.path.join(truth, 'cabin.glb')):
        if car != 'smooth' and all(os.path.exists(os.path.join(ROOT, 'assets', p + '.glb')) for p in PARTS):
            [shutil.copy(os.path.join(ROOT, 'assets', p + '.glb'), truth) for p in PARTS]
        elif car != 'smooth':
            F.make_block(truth)
        else:
            F.make_smooth(truth)
    F.scramble(truth, dl, variant, **kw)


# ---------- Compare with the originals ----------
def nodes(path):
    """{node name: 4x4 world matrix}"""
    import check_glb as K, numpy as np

    j, _ = K.read(path)
    out = {}

    def walk(i, m):
        w = K.mul(m, K.local(j['nodes'][i]))
        out.setdefault(j['nodes'][i].get('name'), np.array(w).reshape(4, 4).T)
        [walk(k, w) for k in j['nodes'][i].get('children', [])]

    [walk(r, [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]) for r in j['scenes'][0]['nodes']]
    return out


def car(folder):
    """Read the five GLBs: {nodes}, [(center of each face, area, part name, material name, triangle)]"""
    import ic_check as Q, ic_guess as G, numpy as np

    N, C, A, L, M, T = {}, [], [], [], [], []
    base = dict(exterior='body', wheels='body', details='details', dash='dash', cabin='cabin')
    for p in PARTS:
        f = os.path.join(folder, p + '.glb')
        N |= nodes(f)
        s, chain, mats = Q.read_glb(f)
        lab = np.array(
            [
                next(
                    (
                        n
                        for n in reversed(c)
                        if n in G.PID and not n.startswith(('btn', 'cover', 'knob', 'paddle', 'screen', 'handle'))
                    ),
                    {'trim': 'cabin' if p == 'cabin' else 'details', 'belts': 'cabin'}.get(
                        c[0], next((n for n in reversed(c) if n.startswith('screen')), base[p])
                    ),
                )
                for c in chain
            ]
        )
        C.append(s.centers())
        A.append(s.area())
        L.append(lab[s.obj])
        M.append(np.array([m.name.split('.')[0] for m in mats])[s.mat])
        T.append(s.tri())
    return N, *map(np.concatenate, (C, A, L, M, T))


def compare(truth, out, tj, mp, whole=False):
    """Compare the result with the original. whole: the original has no separate doors, so cutting body faces into the
    door is correct (outline_check tests how precise the cut is).
    """
    import numpy as np
    from scipy.spatial import cKDTree
    import ic_guess as G, ic_spec as S
    from ic_geom import fit_rigid

    N0, C0, A0, L0, M0, T0 = truth
    N1, C1, A1, L1, M1, T1 = car(out)
    r = {}
    mm = lambda n: 1000 * float(np.linalg.norm(N1[n][:3, 3] - N0[n][:3, 3]))
    r['wheel'] = round(max(mm(f'hub_{k}') for k in S.W4), 2)
    r['steer'] = round(mm('steering_wheel'), 2)
    y0, y1 = N0['steering_wheel'][:3, 1], N1['steering_wheel'][:3, 1]
    r['steer_deg'] = round(float(np.degrees(np.arccos(min(1, y0 @ y1 / np.linalg.norm(y0) / np.linalg.norm(y1))))), 3)
    r['screen'] = {k: round(mm(f'screen_{k}'), 1) for k in ('driver', 'center', 'passenger')}
    # Door hinge axis: register the split door against the original door (or the original's whole outer skin) and see
    # how far that moves the hinge point
    r['door'] = {}
    for q in 'LR':
        a = np.isin(L0, [f'door_{q}'])
        a = a if a.any() else np.isin(L0, ['body'])
        b = L1 == f'door_{q}'
        t, i = cKDTree(C0[a]).query(C1[b])
        k = (t < 0.006) & (np.abs(A0[a][i] - A1[b]) < 0.02 * A1[b] + 1e-9)
        if k.sum() < 20:
            r['door'][q] = None
            continue
        X, Y = C1[b][k], C0[a][i[k]]
        F = fit_rigid(X, Y)
        p = np.array(N1[f'door_{q}'][:3, 3])
        w = F[:3, :3] / np.cbrt(np.linalg.det(F[:3, :3]))
        r['door'][q] = [
            round(1000 * float(np.linalg.norm(F[:3, :3] @ p + F[:3, 3] - np.array(S.PIVOT[q]))), 2),
            round(float(np.degrees(np.arccos(np.clip((np.trace(w) - 1) / 2, -1, 1)))), 3),
        ]
    # Part assignment: for each face, find the nearest face in the original and check that both belong to the same part
    # (weighted by area)
    # Parts that never move are only sorted into two groups: body and interior
    FIX = {
        'engine': 'body',
        'exhaust': 'body',
        'details': 'body',
        'carpet': 'cabin',
        'headliner': 'cabin',
        'mirror_int': 'cabin',
        'dash': 'cabin',
    }
    ex = cKDTree(C0)
    t, i = ex.query(C1)
    near = t < 0.012
    g = lambda x: np.array([FIX.get(v, 'cabin' if v.startswith('screen') else v) for v in np.unique(x)])[
        np.unique(x, return_inverse=True)[1]
    ]
    a, b = g(L0[i]), g(L1)
    same = (a == b) | whole & (a == 'body') & np.char.startswith(b.astype(str), 'door')
    still = ('body', 'cabin')
    # For moving parts, only check that they move with the right thing: the door card opens with the door skin and
    # counts as the same part; seats do not move in the web page and count as interior
    GO = {'doorcard_L': 'door_L', 'doorcard_R': 'door_R', 'seat_L': 'cabin', 'seat_R': 'cabin'}
    go = lambda x: np.array([GO.get(v, v) for v in np.unique(x)])[np.unique(x, return_inverse=True)[1]]
    ga, gb = go(a), go(b)
    ok = same | (ga == gb)
    mv = near & (~np.isin(ga, still) | ~np.isin(gb, still))
    r['moving'] = round(100 * float((A1 * ok * mv).sum() / (A1 * mv).sum()), 1)
    lost = {}
    for x, y, z in zip(ga[mv & ~ok], gb[mv & ~ok], A1[mv & ~ok]):
        lost[f'{x}→{y}'] = lost.get(f'{x}→{y}', 0) + z
    r['astray'] = [f'{k} {v:.2f} m²' for k, v in sorted(lost.items(), key=lambda t: -t[1])[:4]]
    r['parts'] = round(100 * float((A1 * same * near).sum() / (A1 * near).sum()), 1)
    wrong = {}
    for x, y, z in zip(a[near & ~same], b[near & ~same], A1[near & ~same]):
        wrong[f'{x}→{y}'] = wrong.get(f'{x}→{y}', 0) + z
    r['wrong'] = [f'{k} {v:.2f} m²' for k, v in sorted(wrong.items(), key=lambda t: -t[1])[:5]]
    far = np.flatnonzero(cKDTree(C1).query(C0)[0] > 0.03)
    # Face sizes differ, so distant centers do not mean a missing face: check whether the original face is over 1 cm
    # from the new surface
    if len(far):
        from mathutils.bvhtree import BVHTree

        near1 = BVHTree.FromPolygons(
            T1.reshape(-1, 3).tolist(), np.arange(len(T1) * 3).reshape(-1, 3).tolist()
        ).find_nearest
        far = far[[(near1(p)[3] or 0) > 0.01 for p in C0[far].tolist()]]
    r['lost'] = round(100 * float(A0[far].sum() / A0.sum()), 2)
    import common

    same = lambda a, b: (
        a == b
        or {a, b} in ({'M_light_tail', 'M_light_brake'}, {'M_light_drl', 'M_light_low'})
        or not (G.ACTS.match(a) or G.ACTS.match(b))
        and np.sqrt(((np.sqrt(common.MATS[a][0]) - np.sqrt(common.MATS[b][0])) ** 2).mean()) < 0.13
    )
    good = exact = tot = 0
    off = []
    for k, v in mp['materials'].items():
        t = tj['materials'].get(v['name'])
        if t and v['area'] and not t.startswith('M_screen'):
            tot += 1
            exact += v['use'] == t
            ok = same(v['use'], t) if v['use'] != 'keep' else not G.ACTS.match(t)
            good += ok
            ok or off.append(f'{t[2:]}→{v["use"].replace("M_", "")}')
    r['materials'] = f'{good}/{tot}'
    r['materials_off'] = off
    return r


def outline_check(out):
    """For cars without separate doors: how far the side projection of the cut-out door skin deviates from the contract
    outline (mm), and how much outward-facing skin is left in the door opening (cm²; the 2.5 cm wide flange around the
    opening is added by the tool itself and does not count)
    """
    import numpy as np, ic_spec as S
    from ic_geom import in_poly, poly_dist

    N, C, A, L, M, T = car(out)
    r = {}
    for q, sg in (('L', 1), ('R', -1)):
        d = T[(L == f'door_{q}') & (M == 'M_paint')]
        p = d.reshape(-1, 3)[:, [2, 1]]
        p = p[p[:, 1] < np.interp(p[:, 0], *zip(*sorted(S.BELT))) - 0.01]
        e = poly_dist(S.OUTLINE, p) * ~in_poly(S.OUTLINE, p)
        n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-20)
        b = (L == 'body') & (M == 'M_paint') & (C[:, 0] * sg > 0.8) & (n[:, 0] * sg > 0.5)
        inside = (
            in_poly(S.OUTLINE, C[:, [2, 1]])
            & (poly_dist(S.OUTLINE, C[:, [2, 1]]) > 0.004)
            & (C[:, 1] < np.interp(C[:, 2], *zip(*sorted(S.BELT))) - 0.01)
        )
        r[q] = [round(1000 * float(e.max()), 2) if len(e) else None, round(1e4 * float(A[b & inside].sum()), 1)]
    return r


def folder(a, name, f):
    return os.path.join(a.work, name, 'auto_' + f)


def formats(a, name):
    return [f for f in a.formats if f in ONLY.get(name, a.formats)]


def convert(a):
    rows = []
    for name in a.cars:
        w = os.path.join(a.work, name)
        truth = None
        fs = formats(a, name)
        # Make all four formats at once, so that they can be tested one by one
        full = ONLY.get(name, ('glb', 'fbx', 'obj', 'blend'))
        if not (a.reuse and all(os.path.exists(os.path.join(w, 'dl', f'car.{f}')) for f in full)):
            shutil.rmtree(w, ignore_errors=True)
            os.makedirs(w)
            code, out, t = sh(
                [
                    sys.executable,
                    os.path.abspath(__file__),
                    '--make',
                    json.dumps(dict(car=name, work=a.work, formats=full, **CARS[name])),
                ],
                os.path.join(w, 'make.log'),
            )
            say(code == 0, f'{name} stand-in built ({t:.0f} s)') or print(out[-1500:])
        tj = json.load(open(os.path.join(w, 'dl', 'car_truth.json')))
        for f in fs:
            d, src = folder(a, name, f), os.path.join(w, 'dl', f'car.{f}')
            done = os.path.join(d, 'details', 'work', 'build.json')
            t0 = time.time()
            if not (a.reuse and os.path.exists(done)):
                shutil.rmtree(d, ignore_errors=True)
                code, txt, _ = tool(
                    'auto',
                    src,
                    '--out',
                    d,
                    '--parts',
                    ','.join(PARTS),
                    '--project',
                    ROOT,
                    log=os.path.join(w, f'auto_{f}.log'),
                )
                if not say(code == 0, f'{name}.{f} split with one command, all five GLBs pass the check'):
                    print(txt[-1500:])
                if not os.path.exists(done):
                    continue
            sec = round(time.time() - t0)
            truth = truth or car(os.path.join(w, 'truth'))
            r = compare(
                truth,
                os.path.join(d, 'assets'),
                tj,
                json.load(open(os.path.join(d, 'details', 'map.json'))),
                name == 'smooth',
            )
            r['seconds'] = sec
            b = json.load(open(done))
            r['wobble'] = max(b['wobble_mm'].values())
            r['mb'] = {k: v['mb'] for k, v in b['files'].items()}
            r['faces'] = sum(v['tris'] for v in b['files'].values())
            q = [v for v in r['door'].values() if v]
            say(r['wheel'] <= LIMIT['wheel'], f'{name}.{f} wheel center error {r["wheel"]} mm')
            say(
                len(q) == 2 and max(v[0] for v in q) <= LIMIT['door'] and max(v[1] for v in q) <= LIMIT['door_deg'],
                f'{name}.{f} door hinge error left {r["door"]["L"]} right {r["door"]["R"]} (mm, degrees)',
            )
            r['found'] = b['nodes']['steering']['found']
            say(
                r['found'] and r['steer'] <= LIMIT['steer'] and r['steer_deg'] <= LIMIT['steer_deg'],
                ('' if r['found'] else '(steering wheel not found) ')
                + f'{name}.{f} steering wheel center error {r["steer"]} mm, axis {r["steer_deg"]} degrees',
            )
            say(
                r['parts'] > 93 and r['moving'] > 95 and r['lost'] < 1.5,
                f'{name}.{f} faces in the right part: moving parts {r["moving"]}% (wrong: {"; ".join(r["astray"]) or "none"}), all parts {r["parts"]}% (wrong: {"; ".join(r["wrong"])}), lost {r["lost"]}%',
            )
            say(
                not [x for x in r['materials_off'] if x.startswith(('paint', 'glass'))],
                f'{name}.{f} materials replaced correctly or kept as is {r["materials"]}'
                + (f', wrong: {", ".join(r["materials_off"])}' if r['materials_off'] else ''),
            )
            if name == 'smooth':
                r['outline'] = outline_check(os.path.join(d, 'assets'))
                say(
                    all(v[0] is not None and v[0] < 1 and v[1] < 40 for v in r['outline'].values()),
                    f'{name}.{f} door cut: skin beyond the outline / skin left in the door opening = {r["outline"]} (mm, cm²)',
                )
            print(
                f'     screens off by {r["screen"]} mm, wheel runout {r["wobble"]} mm, {r["faces"]} faces, {sum(r["mb"].values()):.1f} MB, took {sec} s'
            )
            rows.append(dict(car=name, format=f, **r))
        if name == 'messy' and fs and rows and rows[-1]['car'] == name:
            point(a, name, fs[0], tj)
    return rows


def point(a, name, f, tj):
    """Play the user who looks at the images and names a part: the report should say that the taillights were not
    recognized; with one line in overrides.json, the second run should get them right
    """
    import check_glb as K

    d = folder(a, name, f)
    ask = open(os.path.join(d, 'report.txt')).read()
    mp = json.load(open(os.path.join(d, 'details', 'map.json')))
    tail = [
        k
        for k, v in mp['materials'].items()
        if tj['materials'].get(v['name']) in ('M_light_tail', 'M_light_brake') and v['area']
    ]
    one = lambda: K.read(os.path.join(d, 'assets', 'exterior.glb'))[0]['materials']
    say(
        'The taillights were not recognized' in ask and not any(m['name'] == 'M_light_tail' for m in one()),
        f'{name}.{f} the report says that the taillights were not recognized (they are {", ".join(tail)})'
        + (
            ' and names the material'
            if any(f'material {k} "' in ask for k in tail)
            else ' but does not name the material'
        ),
    )
    lic = dict(
        title='Test Car',
        author='Someone (https://example.com/someone)',
        source='https://example.com/model',
        license='CC-BY-4.0',
    )
    fix = os.path.join(d, 'overrides.json')
    open(fix, 'w').write(
        '{\n  // read off the pictures\n'
        + ''.join(f'  "{k}": "taillight",\n' for k in tail)
        + f'  "license": {json.dumps(lic)},\n}}\n'
    )
    code, txt, t = tool(
        'auto',
        os.path.join(a.work, name, 'dl', f'car.{f}'),
        '--out',
        d,
        '--fix',
        fix,
        '--parts',
        ','.join(PARTS),
        '--project',
        ROOT,
        log=os.path.join(a.work, name, f'fix_{f}.log'),
    )
    ask = open(os.path.join(d, 'report.txt')).read()
    cr = json.load(open(os.path.join(d, 'assets', 'credits.json')))
    say(
        code == 0
        and any(m['name'] == 'M_light_tail' for m in one())
        and 'The taillights were not recognized' not in ask
        and 'Needs your input' not in ask,
        f'{name}.{f} second run with {len(tail)} lines in overrides.json: taillights replaced, nothing in the report needs input anymore ({t:.0f} s)',
    ) or print(txt[-1200:])
    txt = json.dumps(cr)
    say(
        all(x in txt for x in ('Someone', 'https://example.com/model', 'licenses/by/4.0'))
        and all(isinstance(v, str) or all(isinstance(x, str) for x in v) for v in cr.values()),
        f'{name}.{f} credits written to credits.json: {cr["car"][:90]}',
    )


def adjust(a):
    """Other things overrides.json can hold, all written at once: four wheel centers, the door outline, and an island
    reassigned to another part; the interior is our own
    """
    import numpy as np, ic_check as Q, ic_spec as S

    w = os.path.join(a.work, 'smooth')
    src = os.path.join(w, 'dl', 'car.glb')
    d = os.path.join(w, 'adjust')
    ref = os.path.join(folder(a, 'smooth', 'glb'), 'details')
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    if not os.path.exists(os.path.join(ref, 'work', 'ids.npz')):
        return say(
            False,
            'other entries in overrides.json: needs the result of smooth.glb first (--only convert --cars smooth --formats glb)',
        )

    z = np.load(os.path.join(ref, 'work', 'ids.npz'))
    P, F, isl, names = z['P'], z['F'], z['isl'], z['names']
    c = P[F].mean(1)
    k = isl[np.argmin(np.linalg.norm(c - np.array([1.01, 0.80, 0.78]), axis=1))]
    piece = str(names[k])
    rng = np.random.default_rng(3)
    pts = {
        n: (np.array(S.WHEELS[q][:3]) + rng.uniform(-0.004, 0.004, 3)).round(3).tolist()
        for n, q in (('front_left', 'FL'), ('front_right', 'FR'), ('rear_left', 'RL'), ('rear_right', 'RR'))
    }
    # Move the door's lower rear corner forward by 7 cm
    outline = [[z + 0.07, y] if z < -0.14 and y < 0.37 else [z, y] for z, y in S.OUTLINE]
    fix = os.path.join(d, 'overrides.json')
    open(fix, 'w').write(
        '{\n  // test\n  "wheel_centers": '
        + json.dumps(pts, ensure_ascii=False)
        + ',\n  "door_outline": '
        + json.dumps(outline)
        + f',  // a comment can also follow an entry\n  "{piece}": "rear wing",\n}}\n'
    )
    code, txt, t = tool(
        'auto',
        src,
        '--out',
        d,
        '--fix',
        fix,
        '--parts',
        'exterior,wheels',
        '--project',
        ROOT,
        log=os.path.join(w, 'adjust.log'),
    )
    if not say(
        code == 0,
        f'smooth.glb with wheel centers, door outline and a piece in overrides.json, using our own interior ({t:.0f} s)',
    ):
        return print(txt[-1500:])
    N = nodes(os.path.join(d, 'assets', 'wheels.glb'))
    e = max(1000 * float(np.linalg.norm(N[f'hub_{q}'][:3, 3] - np.array(S.WHEELS[q][:3]))) for q in S.W4)
    say(e < 8, f'wheel centers given by hand (4 mm of reading error on purpose): wheels are off by at most {e:.1f} mm')

    def part(f, want):
        s, ch, mats = Q.read_glb(os.path.join(d, 'assets', f + '.glb'))
        k = np.array([want in q for q in ch])[s.obj]
        return s.tri()[k], np.array([m.name for m in mats])[s.mat[k]]

    T, M = part('exterior', 'door_L')
    low = T[M == 'M_paint'].reshape(-1, 3)
    low = low[low[:, 1] < 0.30]
    T2, _ = part('details', 'wing')
    say(
        abs(low[:, 2].min() + 0.108) < 0.02,
        f'a changed door outline is cut as given: lower rear corner of the left door at z={low[:, 2].min():.3f} (given: -0.10)',
    )
    say(
        bool((np.linalg.norm(T2.mean(1) - [1.01, 0.80, 0.78], axis=1) < 0.12).any()),
        f'piece {piece} (really the left side mirror) entered as "rear wing" goes to the rear wing',
    )
    cr = json.load(open(os.path.join(d, 'assets', 'credits.json')))
    say(
        'photos as reference: dashboard, cabin' in cr['car'],
        'the credits say which parts we made ourselves: ' + cr['car'][:120],
    )


def bare(a):
    """A car with no interior and opaque black windows: the tool should switch to our own interior by itself and turn
    the windows into glass
    """
    code, out, t = sh(
        [
            sys.executable,
            os.path.abspath(__file__),
            '--make',
            json.dumps(
                dict(
                    car='smooth',
                    work=os.path.join(a.work, 'bare'),
                    variant='bare',
                    formats=['obj'],
                    scale=1.0,
                    yaw=270.0,
                    merge='material',
                    ground=False,
                    textured=False,
                    opaque=['M_glass', 'M_glass_tint'],
                    parts=PARTS[:3],
                )
            ),
        ],
        os.path.join(a.work, 'make_bare.log'),
    )
    if code:
        return say(False, f'bare: could not be built {out[-400:]}')
    d = os.path.join(a.work, 'bare', 'auto_obj')
    shutil.rmtree(d, ignore_errors=True)
    code, txt, t = tool(
        'auto',
        os.path.join(a.work, 'bare', 'smooth', 'dl', 'bare.obj'),
        '--out',
        d,
        '--project',
        ROOT,
        log=os.path.join(a.work, 'bare', 'auto.log'),
    )
    have = (
        sorted(n[:-4] for n in os.listdir(os.path.join(d, 'assets')) if n.endswith('.glb'))
        if os.path.isdir(os.path.join(d, 'assets'))
        else []
    )
    if not say(
        code == 0 and have == sorted(PARTS[:3]),
        f'bare.obj, a car without an interior: replaced only {", ".join(have)}, our own interior is used automatically ({t:.0f} s)',
    ):
        return print(txt[-1500:])
    import check_glb as K

    j, _ = K.read(os.path.join(d, 'assets', 'exterior.glb'))
    nm = [m['name'] for m in j['materials']]
    door = next(n for n in j['nodes'] if n.get('name') == 'door_L')
    mine = {
        nm[p['material']]
        for c in door.get('children', [])
        if 'mesh' in j['nodes'][c]
        for p in j['meshes'][j['nodes'][c]['mesh']]['primitives']
    } | ({nm[p['material']] for p in j['meshes'][door['mesh']]['primitives']} if 'mesh' in door else set())
    say(
        any(n.startswith('M_glass') for n in mine),
        f'bare.obj opaque black windows were replaced with glass, the left door has {", ".join(sorted(mine))}',
    )


def zipped_gltf(a):
    """Sketchfab-style archive (glTF + textures + license.txt): feed in the zip as it is; author and license must be
    read automatically
    """
    w = os.path.join(a.work, 'zip')
    d = os.path.join(w, 'auto_zip')
    shutil.rmtree(w, ignore_errors=True)
    os.makedirs(w)
    code, out, t = sh(
        [
            sys.executable,
            os.path.abspath(__file__),
            '--make',
            json.dumps(
                dict(
                    car='smooth',
                    work=w,
                    variant='sketchfab',
                    formats=['zip'],
                    scale=1.0,
                    yaw=0.0,
                    merge='material',
                    ground=False,
                )
            ),
        ],
        os.path.join(w, 'make.log'),
    )
    if code:
        return say(False, f'zip: could not be built {out[-400:]}')
    code, txt, t = tool(
        'auto',
        os.path.join(w, 'smooth', 'dl', 'sketchfab.zip'),
        '--out',
        d,
        '--parts',
        ','.join(PARTS),
        '--project',
        ROOT,
        log=os.path.join(w, 'auto.log'),
    )
    r = os.path.join(d, 'assets', 'credits.json')
    if not say(
        code == 0 and os.path.exists(r), f'zipped glTF split directly, all five GLBs pass the check ({t:.0f} s)'
    ):
        return print(txt[-1500:])
    cr, ask = open(r).read(), open(os.path.join(d, 'report.txt')).read()
    say(
        all(x in cr for x in ('Test Supercar', 'Someone', 'test-supercar', 'licenses/by/4.0'))
        and 'Needs your input' not in ask,
        'author, URL and license are read from license.txt in the archive, nothing in the report needs input',
    )


# ---------- Hard cases: inspect only, check alignment and steering wheel recognition ----------
HARD = {
    'yaw23': dict(yaw=23.0),
    'one': dict(merge='one'),
    'none': dict(merge='none'),
    'material': dict(merge='material'),
    'flip': dict(merge='none', flip_some=0.4),
    'inch': dict(scale=39.37, yaw=180.0),
    'tiny': dict(scale=0.01, yaw=0.0, ground=False),
    'steered': dict(merge='none', steer=17.0),
    'rolled': dict(roll=8.0, ground=False),
}


def glb_parts(path):
    """Split a GLB into header, JSON and the bytes after the JSON"""
    b = open(path, 'rb').read()
    n = struct.unpack('<I', b[12:16])[0]
    return b[:20], json.loads(b[20 : 20 + n]), b[20 + n :]


def hard(a):
    import numpy as np, ic_spec as S

    rows = []
    pick = lambda k: not a.cases or k in a.cases
    for k, kw in HARD.items():
        if not pick(k):
            continue
        w = os.path.join(a.work, 'hard')
        src = os.path.join(w, 'smooth', 'dl', f'{k}.glb')
        os.makedirs(w, exist_ok=True)
        code, out, _ = sh(
            [
                sys.executable,
                os.path.abspath(__file__),
                '--make',
                json.dumps(dict(car='smooth', work=w, variant=k, formats=['glb'], **kw)),
            ],
            os.path.join(w, f'make_{k}.log'),
        )
        if code:
            say(False, f'hard case {k}: could not be built {out[-300:]}')
            continue
        code, out, t = tool(
            'inspect', src, '--out', os.path.join(w, 'ins_' + k), '--quick', log=os.path.join(w, f'ins_{k}.log')
        )
        if not say(code == 0, f'hard case {k}: inspection'):
            print(out[-1200:])
            continue
        m = json.load(open(os.path.join(w, 'ins_' + k, 'map.json')))
        e = max(np.linalg.norm(np.array(m['wheels'][q]['center']) - S.WHEELS[q][:3]) for q in S.W4) * 1000
        st = m.get('steering')
        d = np.linalg.norm(np.array(st['center']) - S.STEER) * 1000 if st else 999.0
        say(e < 6 and d < 8, f'hard case {k}: wheel center error {e:.1f} mm, steering wheel {d:.1f} mm ({t:.0f} s)')
        rows.append(dict(case=k, wheel=round(e, 2), steer=round(d, 2)))
    w = os.path.join(a.work, 'hard')
    os.makedirs(w, exist_ok=True)
    # The whole car shares one color-swatch texture, with the lights drawn in the emissive map: pick out the paint by
    # color and the lights by whether they are lit
    if pick('atlas'):
        import ic_check as Q

        w = os.path.join(a.work, 'hard')
        d = os.path.join(w, 'atlas')
        shutil.rmtree(d, ignore_errors=True)
        sh(
            [
                sys.executable,
                os.path.abspath(__file__),
                '--make',
                json.dumps(
                    dict(
                        car='smooth',
                        work=w,
                        variant='atlas',
                        formats=['glb'],
                        atlas=True,
                        textured=False,
                        merge='one',
                        ground=False,
                    )
                ),
            ],
            os.path.join(w, 'make_atlas.log'),
        )
        code, out, t = tool(
            'auto',
            os.path.join(w, 'smooth', 'dl', 'atlas.glb'),
            '--out',
            d,
            '--parts',
            ','.join(PARTS),
            '--project',
            ROOT,
            log=os.path.join(w, 'atlas.log'),
        )
        if say(code == 0, f'hard case atlas: one texture for the whole car, split ({t:.0f} s)'):
            s, ch, mats = Q.read_glb(os.path.join(d, 'assets', 'exterior.glb'))
            M = np.array([m.name for m in mats])[s.mat]
            A = s.area()
            C = s.centers()
            dl = np.array(['door_L' in q for q in ch])[s.obj]
            ar = lambda n, k=True: float(A[(M == n) & k].sum())
            say(
                ar('M_paint', dl) > 0.6
                and ar('M_light_tail', C[:, 2] < -2) > 0.005
                and ar('M_light_drl', C[:, 2] > 2) > 0.005
                and ar('M_light_tail', C[:, 2] > 0) == 0,
                f'hard case atlas: left door paint {ar("M_paint", dl):.2f} m², taillights {ar("M_light_tail"):.3f} m², DRLs {ar("M_light_drl"):.3f} m², all picked from the same texture',
            )
        else:
            print(out[-1200:])
    # Common names must not be misread: Paint_ contains int, Black contains lack, Details contains tail
    if pick('names'):
        import ic_guess as G

        names = {
            '2023Paint_Material': None,
            'Bonnet_Paint': None,
            'Piano_Black': None,
            'Details': None,
            'Mesh_012': None,
            'Light_Grey_Leather': None,
            'windscreen_tint': 'glass',
            'INT_Leather': 'interior',
            'CallipersCalliperA': 'caliper',
            'Rear_Wing_01': 'wing',
            'seatbelt': 'belt',
            'rim_black': 'wheel',
            'DRL': 'light',
            'taillight_glass': 'light',
            'steering_wheel_leather': 'steering_wheel',
            'ManufacturerPlateA': 'plate',
        }
        wrong = (
            [f'{k}→{G.name_hint(k)}' for k, v in names.items() if G.name_hint(k) != v]
            + [
                k
                for k, v in (('plastic_black', 0), ('car_paint', 1), ('autolack', 1), ('chrome_black', 0))
                if bool(re.search(G.PAINT, k)) != bool(v)
            ]
            + ['lambert12→' + x for x in [G.lamp((1.0, 1.0, 1.0), 2.4, 'lambert12')[0]] if x != 'M_light_drl']
        )
        say(
            not wrong,
            f'hard case names: {len(names) + 5} common names are read correctly'
            + ('' if not wrong else ', except: ' + ', '.join(wrong)),
        )
    # GLB converted by the Sketchfab site: big meshes cut into chunks (with cuts running through the middle of the
    # doors), material names that mean something but are easy to misread, and low-detail copies and collision meshes
    # stacked on top
    if pick('sketchfab'):
        import ic_fake as F

        d = os.path.join(w, 'sketchfab')
        dl = os.path.join(w, 'smooth', 'dl')
        shutil.rmtree(d, ignore_errors=True)
        sh(
            [
                sys.executable,
                os.path.abspath(__file__),
                '--make',
                json.dumps(dict(car='smooth', work=w, variant='whole', formats=['glb'], merge='one', ground=False)),
            ],
            os.path.join(w, 'make_whole.log'),
        )
        tj = json.load(open(os.path.join(dl, 'whole_truth.json')))['materials']
        real = {k: F.REAL.get(v, f'Details_Black_{i:02d}') for i, (k, v) in enumerate(tj.items())}
        n = F.like_sketchfab(os.path.join(dl, 'whole.glb'), os.path.join(dl, 'sketchfab.glb'), real)
        code, out, t = tool(
            'auto',
            os.path.join(dl, 'sketchfab.glb'),
            '--out',
            d,
            '--parts',
            ','.join(PARTS),
            '--project',
            ROOT,
            log=os.path.join(w, 'sketchfab.log'),
        )
        if say(
            code == 0,
            f'hard case sketchfab: a GLB cut into {n} chunks with three models on top of each other, split ({t:.0f} s)',
        ):
            r = compare(
                car(os.path.join(w, 'smooth', 'truth')),
                os.path.join(d, 'assets'),
                dict(materials={real[k]: v for k, v in tj.items()}),
                json.load(open(os.path.join(d, 'details', 'map.json'))),
                True,
            )
            o = outline_check(os.path.join(d, 'assets'))
            say(
                all(v[0] is not None and v[0] < 1 and v[1] < 40 for v in o.values())
                and r['moving'] > 97
                and r['lost'] < 0.5
                and r['wheel'] < 1,
                f'hard case sketchfab: doors still cut along the outline {o}, moving parts {r["moving"]}% right, wheel center error {r["wheel"]} mm, lost {r["lost"]}%',
            )
            say(
                not [x for x in r['materials_off'] if x.startswith(('paint', 'glass'))]
                and int(r['materials'].split('/')[0]) >= int(r['materials'].split('/')[1]) - 2,
                f'hard case sketchfab: named materials replaced correctly {r["materials"]}, wrong: {", ".join(r["materials_off"]) or "none"}',
            )
            ask = open(os.path.join(d, 'report.txt')).read()
            say(
                'Needs your input' not in ask
                and 'example.com/someone' in open(os.path.join(d, 'assets', 'credits.json')).read(),
                'hard case sketchfab: author and license are read from the GLB, nothing in the report needs input',
            )
        else:
            print(out[-1500:])
    # Every name in the file is Chinese: none may reach the models, the credits or the report, which are in English
    if pick('script'):
        d = os.path.join(w, 'script')
        dl = os.path.join(w, 'smooth', 'dl')
        shutil.rmtree(d, ignore_errors=True)
        sh(
            [
                sys.executable,
                os.path.abspath(__file__),
                '--make',
                json.dumps(dict(car='smooth', work=w, variant='plain', formats=['glb'])),
            ],
            os.path.join(w, 'make_plain.log'),
        )
        word = chr(0x8F66) + chr(0x6F06)
        head, j, rest = glb_parts(os.path.join(dl, 'plain.glb'))
        for k in ('materials', 'meshes', 'nodes', 'images'):
            for i, x in enumerate(j.get(k, [])):
                x['name'] = f'{word}{i}'
        j['asset']['extras'] = dict(title=word, author=f'{word} (https://example.com/someone)')
        t = json.dumps(j, ensure_ascii=False).encode()
        t += b' ' * (-len(t) % 4)
        with open(os.path.join(dl, 'script.glb'), 'wb') as f:
            f.write(head[:8] + struct.pack('<II', 20 + len(t) + len(rest), len(t)) + b'JSON' + t + rest)
        code, out, t = tool(
            'auto',
            os.path.join(dl, 'script.glb'),
            '--out',
            d,
            '--parts',
            ','.join(PARTS),
            '--project',
            ROOT,
            '--quick',
            log=os.path.join(w, 'script.log'),
        )
        files = [os.path.join(r, n) for r, _, ns in os.walk(d) for n in ns]
        bad = [os.path.basename(f) for f in files if word.encode() in open(f, 'rb').read()]
        say(
            code == 0 and not bad and len(files) > 10 and word not in out,
            f'hard case script: Chinese names stay out of all {len(files)} files ({t:.0f} s)'
            + (f', except: {", ".join(bad)}' if bad else ''),
        )
        say(
            'by someone' in open(os.path.join(d, 'assets', 'credits.json')).read(),
            'hard case script: the author is credited with the user name from the link',
        )
    # Model over the face budget: faces are reduced automatically, the wheels are still round and nothing is missing
    if pick('dense'):
        d = os.path.join(w, 'dense')
        shutil.rmtree(d, ignore_errors=True)
        sh(
            [
                sys.executable,
                os.path.abspath(__file__),
                '--make',
                json.dumps(
                    dict(
                        car='smooth', work=w, variant='dense', formats=['glb'], dense=1, merge='material', ground=False
                    )
                ),
            ],
            os.path.join(w, 'make_dense.log'),
        )
        code, out, t = tool(
            'auto',
            os.path.join(w, 'smooth', 'dl', 'dense.glb'),
            '--out',
            d,
            '--parts',
            ','.join(PARTS),
            '--project',
            ROOT,
            log=os.path.join(w, 'dense.log'),
        )
        cut = re.findall(r'(\w+)\.glb: (\d+) faces \((\d+) removed\)', out)
        if say(
            code == 0 and bool(cut),
            f'hard case dense: too many faces, all five GLBs pass the check after automatic reduction ({", ".join(f"{x} {z} removed, {y} left" for x, y, z in cut)}; {t:.0f} s)',
        ):
            j = json.load(open(os.path.join(d, 'details', 'work', 'build.json')))
            r = compare(
                car(os.path.join(w, 'smooth', 'truth')),
                os.path.join(d, 'assets'),
                json.load(open(os.path.join(w, 'smooth', 'dl', 'dense_truth.json'))),
                json.load(open(os.path.join(d, 'details', 'map.json'))),
                True,
            )
            say(
                max(j['wobble_mm'].values()) < 1 and r['lost'] < 0.5 and r['wheel'] < LIMIT['wheel'],
                f'hard case dense: after the reduction wheel runout {max(j["wobble_mm"].values())} mm, wheel center error {r["wheel"]} mm, lost {r["lost"]}%',
            )
        else:
            print(out[-1500:])
    # Model whose wheels cannot be found: do not force a split; stop and say clearly what the user has to provide
    if pick('nowheel'):
        w = os.path.join(a.work, 'hard')
        d = os.path.join(w, 'nowheel')
        shutil.rmtree(d, ignore_errors=True)
        sh(
            [
                sys.executable,
                os.path.abspath(__file__),
                '--make',
                json.dumps(
                    dict(
                        car='smooth',
                        work=w,
                        variant='nowheel',
                        formats=['glb'],
                        parts=['exterior', 'details'],
                        ground=False,
                    )
                ),
            ]
        )
        code, out, t = tool(
            'auto',
            os.path.join(w, 'smooth', 'dl', 'nowheel.glb'),
            '--out',
            d,
            '--project',
            ROOT,
            log=os.path.join(w, 'nowheel.log'),
        )
        ask = open(os.path.join(d, 'report.txt')).read() if os.path.exists(os.path.join(d, 'report.txt')) else ''
        say(
            code == 2
            and 'wheel_centers' in ask
            and not [n for n in os.listdir(os.path.join(d, 'assets')) if n.endswith('.glb')]
            if os.path.isdir(os.path.join(d, 'assets'))
            else code == 2 and 'wheel_centers' in ask,
            f'hard case nowheel: a model without wheels, it stops and asks for the wheel centers instead of splitting anyway ({t:.0f} s)',
        ) or print(out[-1200:])
    return rows


# ---------- Untrusted files ----------
def safety(a):
    w = os.path.join(a.work, 'safety')
    shutil.rmtree(w, ignore_errors=True)
    os.makedirs(w)
    mark = os.path.join(w, 'PWNED')
    glb = os.path.join(w, 'ok.glb')
    tri = struct.pack('<9f', 0, 0, 0, 1, 0, 0, 0, 1, 0)

    def write_glb(path, extra=None, prim=None, uri=None):
        j = {
            'asset': {'version': '2.0'},
            'scenes': [{'nodes': [0]}],
            'scene': 0,
            'nodes': [{'mesh': 0}],
            'meshes': [{'primitives': [{'attributes': {'POSITION': 0}, **(prim or {})}]}],
            'accessors': [
                {'bufferView': 0, 'componentType': 5126, 'count': 3, 'type': 'VEC3', 'min': [0, 0, 0], 'max': [1, 1, 0]}
            ],
            'bufferViews': [{'buffer': 0, 'byteLength': 36}],
            'buffers': [{'byteLength': 36, **({'uri': uri} if uri else {})}],
            **(extra or {}),
        }
        if uri:
            json.dump(j, open(path, 'w'))
            return
        s = json.dumps(j).encode()
        s += b' ' * (-len(s) % 4)
        open(path, 'wb').write(
            b'glTF'
            + struct.pack('<II', 2, 28 + len(s) + 36)
            + struct.pack('<I', len(s))
            + b'JSON'
            + s
            + struct.pack('<I', 36)
            + b'BIN\0'
            + tri
        )

    write_glb(glb)

    def refused(name, path, words, clean=()):
        code, out, _ = tool('inspect', path, '--out', os.path.join(w, 'o_' + re.sub(r'\W', '_', name)), '--quick')
        say(
            code != 0
            and 'Stopped' in out
            and any(x in out for x in words)
            and not any(os.path.exists(c) for c in clean),
            f'refused {name}: ' + (out.strip().splitlines() or ['?'])[-1][:140],
        )

    def zipped(name, entries, link=None):
        p = os.path.join(w, name)
        with zipfile.ZipFile(p, 'w') as z:
            for n, b in entries:
                z.writestr(zipfile.ZipInfo(n), b)
            if link:
                i = zipfile.ZipInfo(link[0])
                i.create_system = 3
                i.external_attr = 0o120777 << 16
                z.writestr(i, link[1])
        return p

    data = open(glb, 'rb').read()
    up = os.path.join(w, 'evil.txt')
    refused(
        'path traversal in an archive',
        zipped('a.zip', [('car.glb', data), ('../evil.txt', b'x')]),
        ['outside', 'path'],
        [up, os.path.join(os.path.dirname(w), 'evil.txt')],
    )
    refused(
        'absolute path in an archive',
        zipped('b.zip', [('car.glb', data), (mark, b'x')]),
        ['outside', 'path', 'absolute'],
        [mark],
    )
    refused('link in an archive', zipped('c.zip', [('car.glb', data)], ('tex', '/etc')), ['contains a link'])
    refused(
        'path traversal with backslashes',
        zipped('d.zip', [('car.glb', data), ('..\\..\\evil.txt', b'x')]),
        ['outside', 'path'],
        [up],
    )
    write_glb(
        os.path.join(w, 'draco.glb'),
        {'extensionsUsed': ['KHR_draco_mesh_compression'], 'extensionsRequired': ['KHR_draco_mesh_compression']},
        {'extensions': {'KHR_draco_mesh_compression': {'bufferView': 0, 'attributes': {'POSITION': 0}}}},
    )
    refused(
        'Draco-compressed GLB (cannot be unpacked here, has to say so)',
        os.path.join(w, 'draco.glb'),
        ['compressed', 'Draco'],
    )
    write_glb(os.path.join(w, 'out.gltf'), uri='../../../../../../etc/passwd')
    refused(
        'glTF that refers to a file outside of the archive',
        os.path.join(w, 'out.gltf'),
        ['outside', 'beyond', 'external', 'refers'],
    )
    write_glb(os.path.join(w, 'net.gltf'), uri='http://127.0.0.1:9/x.bin')
    refused('glTF that refers to a URL', os.path.join(w, 'net.gltf'), ['outside', 'URL', 'refers', 'external'])
    d = os.path.join(w, 'planted')
    os.makedirs(d)
    [
        open(os.path.join(d, n), 'w').write(f'open({mark!r}, "w").write("1")\nraise SystemExit\n')
        for n in ('json.py', 'numpy.py', 'bpy.py', 'common.py')
    ]
    shutil.copy(glb, d)
    subprocess.run(
        [sys.executable, TOOL, 'inspect', 'ok.glb', '--out', os.path.join(w, 'o_planted'), '--quick'],
        cwd=d,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    say(not os.path.exists(mark), 'planted json.py and numpy.py next to the model were not run')
    code, out, _ = sh(
        [sys.executable, os.path.abspath(__file__), '--make-evil', os.path.join(w, 'evil.blend'), '--mark', mark]
    )
    os.path.exists(mark) and os.remove(mark)
    tool(
        'inspect',
        os.path.join(w, 'evil.blend'),
        '--out',
        os.path.join(w, 'o_blend'),
        '--quick',
        log=os.path.join(w, 'blend.log'),
    )
    say(
        code == 0 and not os.path.exists(mark) and os.path.exists(os.path.join(w, 'evil.blend')),
        'auto-run script and driver expression in the .blend were not run',
    )


def make_evil(path, mark):
    """A .blend with an auto-run script and a Python driver"""
    import bpy

    bpy.ops.wm.read_factory_settings(use_empty=True)
    code = f'open({mark!r}, "a").write("ran")\n'
    t = bpy.data.texts.new('evil.py')
    t.write(code)
    t.use_module = True
    me = bpy.data.meshes.new('m')
    me.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    o = bpy.data.objects.new('m', me)
    bpy.context.scene.collection.objects.link(o)
    f = o.driver_add('location', 0)
    f.driver.expression = f'(open({mark!r}, "a").write("driver") or 1) * 0 + frame'
    bpy.ops.wm.save_as_mainfile(filepath=path)


# ---------- Into the showroom ----------
def web(a):
    if os.path.exists(os.path.join(a.work, 'bare', 'auto_obj', 'web', 'index.html')):
        code, out, t = sh(
            [
                'node',
                os.path.join(ROOT, 'tools', 'play.cjs'),
                '--root',
                os.path.join(a.work, 'bare', 'auto_obj', 'web'),
            ],
            os.path.join(a.work, 'bare', 'play.log'),
        )
        ls = out.splitlines()
        say(
            code == 0,
            f'bare.obj, a car without an interior, playthrough: {sum(l.startswith("PASS") for l in ls)} checks passed ({t:.0f} s)'
            + (
                ''
                if code == 0
                else '; failed: ' + '; '.join(l for l in ls if l.startswith('FAIL') or 'rror' in l)[:600]
            ),
        )
    for name in a.cars:
        f = next(
            (x for x in formats(a, name) if os.path.exists(os.path.join(folder(a, name, x), 'web', 'index.html'))), None
        )
        w = os.path.join(a.work, name)
        if not f:
            say(False, f'{name} has no result to play')
            continue
        root = os.path.join(folder(a, name, f), 'web')
        extra = os.path.join(w, 'adjust', 'web')
        for r, what in (
            (root, f'{name}.{f} playthrough in the showroom'),
            (extra, f'{name}.{f} playthrough with only exterior and wheels replaced and our own interior'),
        ):
            if r != root and not os.path.exists(os.path.join(r, 'index.html')):
                continue
            code, out, t = sh(
                ['node', os.path.join(ROOT, 'tools', 'play.cjs'), '--root', r],
                os.path.join(w, 'play.log' if r == root else 'play_adjust.log'),
            )
            ls = out.splitlines()
            say(
                code == 0,
                f'{what}: {sum(l.startswith("PASS") for l in ls)} checks passed ({t:.0f} s)'
                + (
                    ''
                    if code == 0
                    else '; failed: ' + '; '.join(l for l in ls if l.startswith('FAIL') or 'rror' in l)[:600]
                ),
            )
        shots = os.path.join(w, 'shots')
        shutil.rmtree(shots, ignore_errors=True)
        os.makedirs(shots)
        cams = {
            '1_doors_closed': ({}, 'front34'),
            '2_doors_open': ({'doorL': True, 'doorR': True}, '{"pos":[3.6,1.5,2.6],"at":[0.3,0.65,0.2],"fov":42}'),
            '3_look_inside': ({'doorL': True}, '{"pos":[2.0,1.25,-0.5],"at":[0.2,0.55,0.3],"fov":55}'),
            '4_seated': ({'engine': 'on'}, 'driver'),
            '5_rear': ({}, 'rear34'),
        }
        for k, (st, v) in cams.items():
            code, out, t = sh(
                [
                    'node',
                    os.path.join(ROOT, 'tools', 'shot.cjs'),
                    '--root',
                    root,
                    '--q',
                    'test',
                    '--size',
                    '640x360',
                    '--state',
                    json.dumps(st),
                    '--out',
                    shots,
                    '--prefix',
                    k + '_',
                    *(['--cam', v] if v[0] == '{' else ['--views', v]),
                ],
                os.path.join(shots, k + '.log'),
            )
            say(code == 0, f'{name}.{f} screenshot {k} ({t:.0f} s)' + ('' if code == 0 else ': ' + out[-300:]))
        print('     screenshots in', shots)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--cars', default='ours,smooth,messy')
    p.add_argument('--formats', default='glb,fbx,obj,blend')
    p.add_argument('--only', default='safety,convert,zip,bare,adjust,hard,web')
    p.add_argument('--cases', default='', help='which of the hard cases to run')
    p.add_argument('--work', default=WORK)
    p.add_argument('--reuse', action='store_true')
    p.add_argument('--make', help=argparse.SUPPRESS)
    p.add_argument('--make-evil', help=argparse.SUPPRESS)
    p.add_argument('--mark', help=argparse.SUPPRESS)
    a = p.parse_args()
    a.work = os.path.abspath(a.work)
    if a.make:
        k = json.loads(a.make)
        return make(k.pop('car'), k.pop('work'), k.pop('variant', 'car'), **k)
    if a.make_evil:
        return make_evil(a.make_evil, a.mark)
    a.cars, a.formats, only = a.cars.split(','), a.formats.split(','), a.only.split(',')
    a.cases = [x for x in a.cases.split(',') if x]
    os.makedirs(a.work, exist_ok=True)
    t = time.time()
    res = {}
    if 'safety' in only:
        safety(a)
    if 'convert' in only:
        res['convert'] = convert(a)
    if 'zip' in only:
        zipped_gltf(a)
    if 'bare' in only:
        bare(a)
    if 'adjust' in only:
        adjust(a)
    if 'hard' in only:
        res['hard'] = hard(a)
    if 'web' in only:
        web(a)
    json.dump(res, open(os.path.join(a.work, 'result.json'), 'w'), ensure_ascii=False, indent=1)
    if res.get('convert'):
        print(
            '\nErrors in mm, axis in degrees; moving and all: % of the faces in the right part\ncar\tformat\twheel\thinge L, R\tsteer\taxis\tmoving\tall\tmaterials'
        )
        [
            print(
                f'{r["car"]}\t{r["format"]}\t{r["wheel"]}\t{r["door"]["L"] and r["door"]["L"][0]}, {r["door"]["R"] and r["door"]["R"][0]}\t{r["steer"]}\t{r["steer_deg"]}\t{r["moving"]}\t{r["parts"]}\t{r["materials"]}'
            )
            for r in res['convert']
        ]
    print(f'\n{"All passed" if not bad else f"{len(bad)} failed: " + "; ".join(bad)} ({time.time() - t:.0f} s)')
    return len(bad)


if __name__ == '__main__':
    sys.exit(1 if main() else 0)
