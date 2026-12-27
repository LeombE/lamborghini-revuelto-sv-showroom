"""Check a GLB against docs/CONTRACT.md: python3 tools/check_glb.py assets/exterior.glb exterior"""

import json, struct, sys

NEED = {
    'exterior': ['door_L', 'door_R', 'handle_L', 'handle_R'],
    'wheels': [a + b for a in ('hub_', 'wheel_', 'caliper_') for b in ('FL', 'FR', 'RL', 'RR')],
    'details': ['wing', 'mirror_L', 'mirror_R', 'exhaust', 'engine'],
    'dash': [
        'steering_wheel',
        'screen_driver',
        'screen_center',
        'screen_passenger',
        'btn_start',
        'cover_start',
        'btn_lights',
        'btn_hazard',
        'btn_ambient',
        'btn_wing',
        'btn_P',
        'btn_R',
        'btn_M',
        'knob_drive',
        'knob_ev',
        'paddle_L',
        'paddle_R',
        'pedal_brake',
        'pedal_gas',
    ],
    'cabin': [
        'seat_L',
        'seat_R',
        'doorcard_L',
        'doorcard_R',
        'handle_in_L',
        'handle_in_R',
        'mirror_int',
        'headliner',
        'carpet',
    ],
}
BOX = {
    'exterior': ((-1.06, -0.01, -2.40), (1.06, 1.20, 2.66)),
    'wheels': ((-1.03, -0.01, -1.80), (1.03, 0.76, 1.76)),
    'details': ((-1.16, 0.10, -2.45), (1.16, 1.22, 2.66)),
    'dash': ((-0.86, 0.12, -0.45), (0.86, 1.02, 1.50)),
    'cabin': ((-1.0, 0.10, -0.90), (1.0, 1.16, 1.50)),
}
TRIS = {'exterior': 380000, 'wheels': 260000, 'details': 200000, 'dash': 240000, 'cabin': 240000}


def read(path):
    b = open(path, 'rb').read()
    assert b[:4] == b'glTF', 'not a GLB file'
    n = struct.unpack('<I', b[12:16])[0]
    return json.loads(b[20 : 20 + n]), len(b)


def mul(a, b):
    return [sum(a[r + 4 * k] * b[k + 4 * c] for k in range(4)) for c in range(4) for r in range(4)]


def local(n):
    if 'matrix' in n:
        return n['matrix']
    x, y, z, w = n.get('rotation', [0, 0, 0, 1])
    s = n.get('scale', [1, 1, 1])
    t = n.get('translation', [0, 0, 0])
    r = [
        1 - 2 * (y * y + z * z),
        2 * (x * y + z * w),
        2 * (x * z - y * w),
        2 * (x * y - z * w),
        1 - 2 * (x * x + z * z),
        2 * (y * z + x * w),
        2 * (x * z + y * w),
        2 * (y * z - x * w),
        1 - 2 * (x * x + y * y),
    ]
    return [
        r[0] * s[0],
        r[1] * s[0],
        r[2] * s[0],
        0,
        r[3] * s[1],
        r[4] * s[1],
        r[5] * s[1],
        0,
        r[6] * s[2],
        r[7] * s[2],
        r[8] * s[2],
        0,
        *t,
        1,
    ]


def main(path, part):
    j, size = read(path)
    nodes = j['nodes']
    names = {n.get('name') for n in nodes}
    bad = 0
    lo, hi = [1e9] * 3, [-1e9] * 3
    tri = draws = 0

    def ok(p, t):
        nonlocal bad
        print(('PASS ' if p else 'FAIL ') + t)
        bad += not p

    def walk(i, m):
        nonlocal tri, draws
        n = nodes[i]
        w = mul(m, local(n))
        if 'mesh' in n:
            for pr in j['meshes'][n['mesh']]['primitives']:
                draws += 1
                a = j['accessors'][pr['attributes']['POSITION']]
                tri += (j['accessors'][pr['indices']]['count'] if 'indices' in pr else a['count']) // 3
                for c in range(8):
                    p = [(a['max'] if c >> k & 1 else a['min'])[k] for k in range(3)]
                    q = [w[r] * p[0] + w[4 + r] * p[1] + w[8 + r] * p[2] + w[12 + r] for r in range(3)]
                    for k in range(3):
                        lo[k] = min(lo[k], q[k])
                        hi[k] = max(hi[k], q[k])
        for c in n.get('children', []):
            walk(c, w)

    for r in j['scenes'][j.get('scene', 0)]['nodes']:
        walk(r, [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1])
    miss = [n for n in NEED[part] if n not in names]
    ok(not miss, f'required nodes present {miss or ""}')
    bl, bh = BOX[part]
    ok(
        all(lo[k] >= bl[k] and hi[k] <= bh[k] for k in range(3)),
        f'bounding box {[round(v, 3) for v in lo]} to {[round(v, 3) for v in hi]}, allowed {bl} to {bh}',
    )
    ok(tri <= TRIS[part], f'{tri} triangles, limit {TRIS[part]}')
    ok(draws <= 90, f'{draws} draw calls, limit 90')
    ok(size < 20e6, f'file size {size / 1e6:.2f} MB, limit 20 MB')
    mats = [m.get('name', '?') for m in j.get('materials', [])]
    ok(all(m.startswith('M_') and '.' not in m for m in mats), f'material names follow the contract {sorted(mats)}')
    ok(not j.get('images'), 'no embedded textures')
    uv = all('TEXCOORD_0' in p['attributes'] for m in j['meshes'] for p in m['primitives'])
    ok(uv, 'every mesh has UVs')
    print('\nAll checks passed' if not bad else f'\n{bad} failed')
    return bad


if __name__ == '__main__':
    sys.exit(1 if main(sys.argv[1], sys.argv[2]) else 0)
