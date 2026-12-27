"""The whole run in one command: inspect -> split -> comparison image -> report -> preview page that opens directly. The
user's overrides go in a small JSON file, which is passed with --fix on the next run.
"""

import os, shutil, subprocess, sys
import ic_ask, ic_build, ic_check, ic_core, ic_draw as D, ic_inspect, ic_map, ic_spec as S

ROWS = [
    ('left side', 'left'),
    ('front left', 'front34'),
    ('rear right', 'rear34'),
    ('looking in through the left door', dict(pos=(2.35, 1.25, -0.35), at=(0.25, 0.60, 0.25), fov=62)),
    ("from the driver's seat", 'driver'),
]
CELL = (1280, 660)


def before(c):
    """Render the original model with the same cameras as the result"""
    out = []
    g = D.Scene(c.s)
    h = D.Scene(c.s, ~c.sv.glass) if c.sv.glass.any() else g
    for n, v in ROWS:
        out.append(
            ic_check.ghost(c.s, c.mats, *(h if v == 'driver' else g).shoot(v, CELL), h, c.sv.glass, 'Original: ' + n)
        )
    g.close()
    h is g or h.close()
    return out


def after(scene, piv):
    s0, names, mats, glass = scene
    ic_check.dress(mats)
    cols = []
    for title, a in (('Split: ', 0.0), ('Doors open: ', 1.0)):
        s = s0.take(slice(None))
        s = ic_check.door_pose(s, names, a, piv) if a else s
        g = D.Scene(s)
        h = D.Scene(s, ~glass)
        cols.append(
            [ic_check.ghost(s, mats, *(h if v == 'driver' else g).shoot(v, CELL), h, glass, title + n) for n, v in ROWS]
        )
        g.close()
        h.close()
    return cols


def site(folder, assets, project):
    """Preview page: the code is linked from the project and the models are the newly split ones; parts that were not
    replaced use the project's originals
    """
    root = os.path.join(folder, 'web')
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(os.path.join(root, 'assets'))

    def put(src, dst):
        try:
            os.symlink(src, dst)
        except OSError:
            (shutil.copytree if os.path.isdir(src) else shutil.copy2)(
                src, dst
            )  # Windows does not allow creating links by default, so copy instead

    for n in ('index.html', 'css', 'js', 'vendor'):
        if os.path.exists(os.path.join(project, n)):
            put(os.path.join(project, n), os.path.join(root, n))
    src = os.path.join(project, 'assets')
    have = set(os.listdir(assets))
    for n in os.listdir(src) if os.path.isdir(src) else []:
        n in have or put(os.path.join(src, n), os.path.join(root, 'assets', n))
    for n in have:
        put(os.path.join(assets, n), os.path.join(root, 'assets', n))
    return root


def run(o):
    out = o.out
    more = os.path.join(out, 'details')
    assets = os.path.join(out, 'assets')
    os.makedirs(more, exist_ok=True)
    print('Opening', o.file)
    fix = ic_map.load_fix(o.fix)
    c = ic_core.prepare(o.file, os.path.join(more, 'work'), fix, o.inner, o.subsurf, o.hidden)
    m, doors = ic_inspect.examine(c)
    # Alignment overrides are already part of the matrix
    ic_map.deep(m, {k: v for k, v in fix.items() if k != 'align'})
    want = ic_build.wanted(o, m)
    m['output']['parts'] = want
    for k in ('objects', 'materials'):
        for i in fix.get(k) or {}:
            if i in m[k] and set(m[k][i]) <= {'use', 'part'}:
                raise SystemExit(f'{i} in {os.path.basename(o.fix)} does not exist, check the ID')
    ic_map.dump(m, os.path.join(more, 'map.json'))
    ic_inspect.report(c, m, more)
    fixed = {*(fix.get('materials') or {}), *(fix.get('objects') or {}), *(fix.get('pieces') or {})}
    moved = any((fix.get('align') or {}).get(k) for k in ('wheel_points', 'flip_front', 'mirror'))
    old = before(c)
    asks = ic_ask.collect(c, m, doors, fixed)
    if not fix or moved or not os.path.exists(os.path.join(more, '3_material_ids.png')):
        ic_inspect.pictures(c, more, o.quick)
    cmd = subprocess.list2cmdline(
        [
            sys.executable,
            os.path.join(S.ROOT, 'blender', 'import_car.py'),
            'auto',
            o.file,
            '--out',
            out,
            '--fix',
            os.path.join(out, 'overrides.json'),
            *(
                x
                for k in ('parts', 'keep', 'interior', 'inner', 'subsurf')
                if getattr(o, k) not in (None, '')
                for x in (f'--{k}', str(getattr(o, k)))
            ),
            *(['--hidden'] if o.hidden else []),
        ]
    )
    if c.al['confidence'] < 0.5:
        D.sheet(old, 3, os.path.join(out, 'comparison.png'))
        ic_ask.write(out, asks[:1], cmd, split=False)
        print(
            f'\nFour wheels were not found, so nothing has been split yet. See {os.path.join(out, "report.txt")}, write the wheel centers into overrides.json and run again'
        )
        return 2
    c.sv.close()
    code, rep, scene = ic_build.build(
        c,
        m,
        want,
        assets,
        os.path.join(more, 'work'),
        o.interior or os.path.join(o.project, 'assets'),
        quick=True,
        pictures=False,
    )
    D.sheet(
        [im for row in zip(old, *after(scene, m['doors'].get('pivot'))) for im in row],
        3,
        os.path.join(out, 'comparison.png'),
    )
    if rep['nodes'].get('lost') and 'dash' in want:
        asks.append(
            dict(
                level=3,
                text=f'{", ".join(rep["nodes"]["lost"])}: no matching buttons in the model, their click points are placed near the standard positions.',
                key=None,
                value=None,
            )
        )
    asks += ic_ask.fit(rep) + [
        dict(
            level=2,
            text=f'Check failed: {x}. The files can still be used; first see whether something else was counted in by mistake.',
            key=None,
            value=None,
        )
        for x in rep['failed']
    ]
    cr = rep['credits']
    if cr['missing']:
        asks.append(
            dict(
                level=1,
                text='Missing from the model file: '
                + ', '.join(
                    {'title': 'model name', 'author': 'author', 'source': 'URL', 'license': 'license'}[k]
                    for k in cr['missing']
                )
                + '. Copy this from the download page; it goes into the credits file.',
                key='license',
                value={k: '' for k in ('title', 'author', 'source', 'license')},
            )
        )
    if cr['note']:
        asks.append(dict(level=2, text=f'License {cr["license"]}: {cr["note"]}.', key=None, value=None))
    asks = ic_ask.settle(asks, c, rep)
    n = ic_ask.write(out, asks, cmd)
    root = site(out, assets, o.project)
    print(
        f'\nComparison picture: {os.path.join(out, "comparison.png")}\nReport:             {os.path.join(out, "report.txt")} ({n} items, input needed for {sum(a["level"] == 1 for a in asks)})\nCorrections go in:  {os.path.join(out, "overrides.json")}\nSplit model:        {assets}\nPreview page:       {root}'
    )
    return code
