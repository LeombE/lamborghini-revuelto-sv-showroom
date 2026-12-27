"""Guessing: which part each island (a connected piece of mesh) belongs to, and which M_* each material should become.
Position matters most (after alignment the coordinates are known, and the contract's hard points serve as the map);
names and material parameters are supporting evidence. Every verdict comes with a confidence and a reason.
"""

import re
import numpy as np
import ic_spec as S
from check_glb import BOX
from ic_geom import by_group, group_stats, in_poly, poly_dist, unit
from ic_load import LINEAR

OUTLINE, BELT, PIVOT, W4 = S.OUTLINE, S.BELT, S.PIVOT['L'], S.W4
PARTS = {
    'body': 'body (fixed parts)',
    'door_L': 'left door (skin, side window, frame)',
    'door_R': 'right door',
    'handle_L': 'left outside handle',
    'handle_R': 'right outside handle',
    **{
        f'wheel_{k}': f'{n} wheel (rolls: tire, rim, disc)'
        for k, n in zip(W4, ('front left', 'front right', 'rear left', 'rear right'))
    },
    **{
        f'caliper_{k}': f'{n} caliper (does not roll)'
        for k, n in zip(W4, ('front left', 'front right', 'rear left', 'rear right'))
    },
    'wing': 'rear wing',
    'mirror_L': 'left side mirror',
    'mirror_R': 'right side mirror',
    'exhaust': 'exhaust',
    'engine': 'engine',
    'details': 'other details (badges, license plate, other fixed parts)',
    'dash': 'dashboard (and center tunnel, fixed parts)',
    'steering_wheel': 'steering wheel',
    'paddle_L': 'left paddle shifter',
    'paddle_R': 'right paddle shifter',
    'knob_drive': 'lower right steering wheel knob (red)',
    'knob_ev': 'upper left steering wheel knob',
    'screen_driver': 'driver display',
    'screen_center': 'center touchscreen',
    'screen_passenger': 'passenger display',
    'btn_start': 'start button',
    'cover_start': 'red flip cover (start button)',
    'btn_lights': 'light panel',
    'btn_hazard': 'hazard button',
    'btn_ambient': 'ambient lighting button',
    'btn_wing': 'rear wing button',
    'btn_P': 'P button',
    'btn_R': 'R button',
    'btn_M': 'M button',
    'pedal_brake': 'brake pedal',
    'pedal_gas': 'gas pedal',
    'cabin': 'cabin (fixed parts)',
    'seat_L': 'left seat',
    'seat_R': 'right seat',
    'doorcard_L': 'left door card',
    'doorcard_R': 'right door card',
    'handle_in_L': 'left inside handle',
    'handle_in_R': 'right inside handle',
    'headliner': 'headliner',
    'carpet': 'carpet',
    'mirror_int': 'rear-view mirror',
    'drop': 'drop',
}
PLIST = list(PARTS)
PID = {p: i for i, p in enumerate(PLIST)}
FILE = {
    **{p: 'exterior' for p in ('body', 'door_L', 'door_R', 'handle_L', 'handle_R')},
    **{f'{a}_{k}': 'wheels' for a in ('wheel', 'caliper') for k in W4},
    **{p: 'details' for p in ('wing', 'mirror_L', 'mirror_R', 'exhaust', 'engine', 'details')},
    **{
        p: 'cabin'
        for p in (
            'cabin',
            'seat_L',
            'seat_R',
            'doorcard_L',
            'doorcard_R',
            'handle_in_L',
            'handle_in_R',
            'headliner',
            'carpet',
            'mirror_int',
        )
    },
}
for p in PLIST:
    FILE.setdefault(p, None if p == 'drop' else 'dash')

# Clues in names: mostly English, plus some Spanish, Italian, German, French, romanized Russian and Chinese. Match whole
# words: Paint_ contains int, Black contains lack, Bonnet_ contains net, Windscreen contains screen
W = lambda *w: '|'.join(rf'(?<![a-z]){x}(?![a-z])' for x in w)
NAMES = [
    ('steering_wheel', r'steer|volant|lenkrad|sterzo|' + W('rul')),
    ('liner', r'(?<![a-z])arch|wheel.?well|wheel.?hous|liner|splash'),
    ('caliper', r'call?ip|pinza|etrier|bremssattel|support_?brake'),
    ('disc', r'brake.?dis[ck]|rotor|freno|bremsscheib|' + W('dis[ck]s?')),
    ('tire', r'(?<![a-z])(tire|shina)|tyre|pneu|reifen|gomm|neumatic|p.?zero|bridgestone|pirelli'),
    ('wheel', r'wheel|felge|jante|cerchi|llanta|rueda|(?<![a-z])roue|koles|spoke|' + W('rims?', 'alloys?')),
    ('mirror_int', r'(rear.?view|(?<![a-z])int(erior)?|inside|inner).?mirror'),
    ('mirror', r'mirror|retrovis|spiegel|specchi|zerkal'),
    ('wing', r'spoiler|aleron|' + W('(?<!front.)wing(?!.?(l|r|left|right)(?![a-z]))', 'ala')),
    ('handle', r'door.?handle|handle|maniglia'),
    ('door', r'(?<!out)door|puerta|portier|(?<![a-z])dver|' + W('t[uü]r', 'tuer')),
    (
        'screen',
        r'(?<!wind)(?<!wind.)(?<!sun.)screen|display|infotain|gauge|cluster|instrument|tacho|speedo|' + W('navi'),
    ),
    ('seat', r'seat(?!.?belt)|asiento|sedil|sitz|recaro|headrest'),
    ('pedal', r'pedal'),
    ('dash', r'dash|console|cockpit|tablero|cruscott|armatur'),
    ('belt', r'belt|cintur|gurt'),
    ('exhaust', r'exhaust|muffler|scarico|escape|auspuff|tail.?pipe'),
    ('engine', r'engine|motor(?!.?sport)|v12|moteur'),
    (
        'plate',
        r'licen[sc]e|number.?plate|nummernschild|kennzeich|targa|'
        + W('(?<!skid.)(?<!kick.)(?<!base.)(?<!scuff.)plate'),
    ),
    ('badge', r'logo|badge|emblem|sticker|decal'),
    (
        'light',
        r'(?<!high)light(?!ning|weight|.?(gr[ae]y|blue|brown|beige|tan|leather|metal|wood|plastic))|(?<!c)lamp|(?<![a-z])(faro|luz|drl)|fanale|phare|optic|turn.?signal|blinker|indicator|'
        + W('leds?'),
    ),
    ('glass', r'glass|window|windsh|wind.?screen|vetro|vidrio|vitre|scheibe|steklo'),
    ('interior', r'interior|(?<![a-z])cabin|inside|carpet|floor.?mat|' + W('int')),
    ('grille', r'grill|honeycomb|(black|metal|wire|grid|hex).?mesh|mesh.?(black|metal|grid|hex)|' + W('net')),
]
HINT_NAMES = dict(
    steering_wheel='steering wheel',
    liner='wheel arch liner',
    caliper='caliper',
    disc='brake disc',
    tire='tire',
    wheel='wheel',
    mirror_int='rear-view mirror',
    mirror='mirror',
    wing='rear wing',
    handle='handle',
    door='door',
    screen='screen',
    seat='seat',
    pedal='pedal',
    dash='dashboard',
    belt='seat belt',
    exhaust='exhaust',
    engine='engine',
    plate='license plate',
    badge='badge',
    light='light',
    glass='glass',
    interior='interior',
    grille='grille',
)


def name_hint(*texts):
    """Return the first category a name matches (the object's own name first, then its parents')"""
    for t in texts:
        t = re.sub(r'(?<=[a-z])(?=[A-Z])', '_', str(t)).lower()
        for k, r in NAMES:
            if re.search(r, t):
                return k
    return None


def is_glass(m):
    """Whether a material is glass: transparent, or simply named glass (some formats lose transparency on export)"""
    if hasattr(m, '_glass'):
        return m._glass
    n = name_hint(m.name)
    a = float(m.alpha)
    even = True
    # Alpha drawn in a texture: only an evenly thin image counts as glass, cut-out decals do not
    if m.alpha_tex is not None and a > 0.9 and (im := m.alpha_tex.image()) is not None:
        v = (
            np.asarray(
                (im.getchannel('A') if m.alpha_ch == 'A' and im.mode == 'RGBA' else im.convert('L')).resize((32, 32)),
                float,
            )
            / 255
        )
        a, even = float(v.mean()), v.std() < 0.2
    m._glass = bool(
        m.trans > 0.3
        or a < 0.85
        and even
        or n == 'glass'
        and m.metal < 0.9
        and not re.search(r'fib(er|re).?glass|frame|trim|rubber|seal|surround', m.name.lower())
    )
    return m._glass


# ---------- Visibility survey ----------
class Survey:
    """Shoot ID buffers from 12 directions outside and 3 positions inside the car (panoramas) and count how much of each
    face is seen, and whether from the front or the back; also keep depth maps of the outer contour on the left and
    right sides.
    The images are kept in shots and reused directly for the overview sheets.
    """

    SIX = ('left', 'right', 'front', 'rear', 'top', 'bottom')
    DIAG = [(1, 0.7, 1), (-1, 0.7, 1), (1, 0.7, -1), (-1, 0.7, -1), (1, -0.35, -1), (-1, -0.35, 1)]
    EYES = [S.EYE, (-S.EYE[0], *S.EYE[1:]), (0, 0.74, 0.32)]

    def __init__(v, s, mats, inside=True, size=(1300, 660), glass=None, six=True):
        from ic_draw import Scene, facing, hits

        v.s = s
        m = len(s)
        v.front_out = np.zeros(m)
        v.back_out = np.zeros(m)
        v.front_in = np.zeros(m)
        v.back_in = np.zeros(m)
        v.shots = {}
        v.depth = {}
        v.glass = np.array([is_glass(x) for x in mats] or [False])[s.mat] if glass is None else glass

        def count(g, view, size, F, B):
            c, idx = g.shoot(view, size)
            n = np.bincount(idx[idx >= 0], minlength=m)
            u = np.flatnonzero(n)
            fr = facing(s, c, u)
            F[u[fr]] += n[u[fr]]
            B[u[~fr]] += n[u[~fr]]
            return c, idx

        v.out = g = Scene(s)
        for name in v.SIX if six else ():
            c, idx = v.shots[name] = count(g, name, size, v.front_out, v.back_out)
            if name in ('left', 'right'):
                sg = 1 if name == 'left' else -1
                y, x, _, p, *_ = hits(s, c, idx)
                z = np.full(idx.shape, np.nan)
                z[y, x] = p[:, 0] * sg
                v.depth[sg] = (c, z)
        for d in v.DIAG:
            count(
                g,
                dict(pos=(unit(d) * 9 + (0, 0.6, 0)).tolist(), at=(0, 0.6, 0), height=2.7, fit=False),
                (1100, 560),
                v.front_out,
                v.back_out,
            )
        v.clear = Scene(s, ~v.glass) if v.glass.any() else g
        for e in v.EYES if inside else ():
            count(v.clear, dict(pos=e, at=(e[0], e[1], e[2] + 1), pano=True), (1400, 700), v.front_in, v.back_in)

    def shot(v, name, size=(1300, 660)):
        """Get one of the ID buffers used by the overview sheets; interior views look through the glass"""
        from ic_draw import PERSP

        if name not in v.shots:
            v.shots[name] = (v.out if name.endswith('34') or name not in PERSP else v.clear).shoot(name, size)
        return v.shots[name]

    def see_through(v, mats):
        """The set of glass materials has changed: shoot the interior views again, looking through the glass"""
        from ic_draw import Scene

        v.glass = np.array([is_glass(x) for x in mats])[v.s.mat]
        if v.clear is not v.out:
            v.clear.close()
        v.clear = Scene(v.s, ~v.glass)

    def close(v):
        for g in {v.out, v.clear}:
            g.close()

    def outer(v, side, z, y):
        """|x| of the outermost layer seen from the side, nan where there is nothing"""
        c, D = v.depth[side]
        p, _ = c.project(np.stack([np.zeros(len(z)), y, z], 1))
        i, j = np.clip(p[:, 1].astype(int), 0, c.h - 1), np.clip(p[:, 0].astype(int), 0, c.w - 1)
        return D[i, j]


# ---------- Position rules ----------
def cabin_volume(c, pad=0.0):
    """Whether points are inside the cabin space (contract, section 3)"""
    x, y, z = np.abs(c[:, 0]), c[:, 1], c[:, 2]
    w = np.where(y < 0.8, 0.76, 0.76 - (y - 0.8) * 0.72)
    roof = np.interp(z, *zip(*S.ROOF))
    back = np.interp(y, *zip(*S.BACK))
    return (
        (x < w + pad)
        & (y > S.FLOOR - 0.035 - pad)
        & (y < roof + pad)
        & (z > back - pad)
        & (z < np.where(y > 0.62, 1.46, S.CABIN_FRONT) + pad)
    )


def belt_y(belt, z):
    p = sorted(belt)
    return np.interp(z, [q[0] for q in p], [q[1] for q in p])


def door_mask(s, sv, side, outline=OUTLINE, belt=BELT, grow=0.012):
    """Whether each face is within the door: its side projection is inside the outline and it is close enough to the
    outer skin (above the beltline only the glass layer, at sill height only the skin, in between as deep as the door
    card). Returns (bool, depth below the outer skin).
    """
    c = s.centers()
    x = c[:, 0] * side
    q = c[:, [2, 1]]
    z = [p[0] for p in outline]
    near = (x > 0.5) & (q[:, 0] > min(z) - 0.05) & (q[:, 0] < max(z) + 0.05)
    d = np.full(len(s), np.nan)
    o = np.zeros(len(s), bool)
    i = np.where(near)[0]
    if not len(i):
        return o, d
    q = q[i]
    dep = sv.outer(side, q[:, 0], q[:, 1]) - x[i]
    dep = np.where(np.isfinite(dep), dep, 0)
    d[i] = dep
    y, by = q[:, 1], belt_y(belt, q[:, 0])
    ok = in_poly(outline, q)
    ok = ok | (poly_dist(outline, q, 0.05) < grow) if grow else ok
    o[i] = ok & np.where(y > by + 0.012, dep < 0.07, np.where(y < 0.345, dep < 0.05, (dep < 0.33) & (x[i] > 0.585)))
    return o, d


def vane_mask(s, side, dep, lab, n):
    """The vane behind the front wheel moves with the door. lab: which piece each face belongs to (-1 = ignore). Only
    pieces that lie entirely inside VANE and against the outer skin count; if together they cover less than half of it,
    this car has no such vane.
    """
    c, A = s.centers(), s.area()
    v = in_poly(S.VANE, c[:, [2, 1]]) & (c[:, 0] * side > 0.5) & (np.nan_to_num(dep, nan=9.0) < 0.03)
    k = lab >= 0
    tot = np.maximum(np.bincount(lab[k], A[k], n), 1e-12)
    good = np.bincount(lab[k], (A * v)[k], n) / tot > 0.8
    x = np.bincount(lab[k], (A * c[:, 0] * side)[k], n) / tot
    big = good & (tot > 0.01)
    if not big.any():
        return np.zeros(len(s), bool)
    # Outermost layer only: the fixed backing plate a few cm behind the vane stays on the body
    good &= x > x[big].max() - 0.02
    on = v & k
    on[k] &= good[lab[k]]
    z, y = np.array(S.VANE).T
    size = abs(np.sum(z * np.roll(y, -1) - y * np.roll(z, -1))) / 2
    return on if (A * np.clip(s.normals()[:, 0] * side, 0, 1))[on].sum() > 0.5 * size else np.zeros(len(s), bool)


def ring_axis(s, faces):
    """Steering wheel rim: returns (center, axis, radius, flatness error). The circle is fitted robustly, so the
    straight part of a flat-bottom wheel does not shift the center.
    """
    P = s.used(faces)
    T = s.tri(faces)
    A = s.area(faces)
    c = (T.mean(1) * A[:, None]).sum(0) / A.sum()
    D = T.mean(1) - c
    w, V = np.linalg.eigh((D * A[:, None]).T @ D)
    ax = V[:, 0]
    ax = ax * (1 if ax[2] < 0 else -1)
    u = unit(np.cross([1, 0, 0], ax))
    r = np.cross(ax, u)
    q = np.stack([(P - c) @ r, (P - c) @ u], 1)
    k = np.array([0.0, 0.0])
    for _ in range(3):  # Take the outermost point in each direction as the outline, then fit a circle robustly
        d = q - k
        a = np.arctan2(d[:, 1], d[:, 0])
        R = np.hypot(*d.T)
        b = ((a + np.pi) / (2 * np.pi) * 48).astype(int) % 48
        o = np.lexsort((R, b))
        last = np.r_[b[o][1:] != b[o][:-1], True]
        E = q[o[last]]
        W = np.ones(len(E))
        for _ in range(12):
            Z = np.c_[2 * E, np.ones(len(E))] * W[:, None]
            sol = np.linalg.lstsq(Z, (E**2).sum(1) * W, rcond=None)[0]
            rad = np.sqrt(max(sol[2] + sol[0] ** 2 + sol[1] ** 2, 1e-9))
            e = np.abs(np.hypot(*(E - sol[:2]).T) - rad)
            W = 1 / np.maximum(e, 0.0008)
        k = sol[:2]
    c = c + r * k[0] + u * k[1]
    # The rim varies in thickness and comes in pieces, so an area-weighted plane is off: take the tube's midline every
    # 10 degrees, one vote each, then fit a plane robustly
    for _ in range(4):
        d = P - c
        h = d @ ax
        x, y = d @ r, d @ u
        q = np.hypot(x, y)
        g = np.abs(q - rad + 0.016) < 0.022
        if g.sum() < 60:
            break
        b = ((np.arctan2(y[g], x[g]) + np.pi) / (2 * np.pi) * 36).astype(int) % 36
        hi, lo = np.full(36, -9.0), np.full(36, 9.0)
        np.maximum.at(hi, b, h[g])
        np.minimum.at(lo, b, h[g])
        i = np.flatnonzero(hi > -9)
        if len(i) < 18:
            break
        a = (i + 0.5) / 36 * 2 * np.pi - np.pi
        Z = np.c_[np.cos(a) * rad, np.sin(a) * rad, np.ones(len(i))]
        m = (hi[i] + lo[i]) / 2
        W = np.ones(len(i))
        for _ in range(15):
            v = np.linalg.lstsq(Z * W[:, None], m * W, rcond=None)[0]
            W = 1 / np.sqrt(np.maximum(np.abs(Z @ v - m), 0.0004))
        c = c + ax * v[2]
        ax = unit(ax - v[0] * r - v[1] * u)
        u = unit(np.cross([1, 0, 0], ax))
        r = np.cross(ax, u)
        if np.hypot(v[0], v[1]) < 1e-4:
            break
    h = (P - c) @ ax
    return c, ax, float(rad), float(np.quantile(np.abs(h - np.median(h)), 0.9))


def find_steering(s, st, isl_ok):
    """Find a ring 0.28–0.43 m in diameter in front of the driver's seat: first a single island that forms a full
    circle, otherwise one pieced together from several segments. Returns a dict or None.
    """
    best = None
    n = len(st['area'])
    o, q = by_group(s.isl, n)
    d = st['hi'] - st['lo']

    def judge(f, i, ctr, sg, extra=0.0):
        nonlocal best
        c, ax, r, h = ring_axis(s, f)
        P = s.used(f)
        rad = np.linalg.norm(np.cross(P - c, ax), axis=1)
        tilt = np.degrees(np.arctan2(ax[1], -ax[2]))
        hollow = (rad < 0.55 * r).mean()
        if not (0.14 < r < 0.215 and 2 < tilt < 50 and abs(ax[0]) < 0.2):
            return
        sc = np.linalg.norm(c - ctr) * 4 + abs(tilt - S.STEER_TILT) / 40 + hollow + extra
        if best is None or sc < best['score']:
            best = dict(
                score=sc,
                center=c,
                axis=ax,
                radius=r,
                tilt=float(tilt),
                island=int(i),
                side='L' if sg > 0 else 'R',
                flat=h,
            )

    for sg in (1, -1):
        ctr = np.array([S.STEER[0] * sg, *S.STEER[1:]])
        near = (
            isl_ok
            & (np.linalg.norm(st['center'] - ctr, axis=1) < 0.26)
            & (d[:, 0] > 0.26)
            & (d[:, 0] < 0.44)
            & (d.max(1) < 0.48)
            & (st['count'] > 40)
        )
        for i in np.where(near)[0]:
            w = np.linalg.eigvalsh(st['cov'][i])
            if w[1] < 0.55 * w[2] or w[0] > 0.35 * w[1]:
                continue
            judge(o[q[i] : q[i + 1]], i, ctr, sg)
    if best:
        return best
    # Grips, top and bottom are separate pieces: try circles through three random points and keep the one with geometry
    # all the way around
    for sg in (1, -1):
        ctr = np.array([S.STEER[0] * sg, *S.STEER[1:]])
        near = np.where(
            isl_ok & (np.linalg.norm(st['center'] - ctr, axis=1) < 0.30) & (d.max(1) < 0.46) & (d.max(1) > 0.025)
        )[0]
        if not len(near):
            continue
        f = np.concatenate([o[q[i] : q[i + 1]] for i in near])
        A = s.area(f)
        T = s.tri(f)
        for seed in range(8):  # Random sampling is partly luck: try several rounds and stop once the fit is good
            rng = np.random.default_rng(seed)
            k = rng.choice(len(f), 3000, p=A / A.sum())
            u = np.sort(rng.random((3000, 2)), 1)
            X = T[k, 0] * u[:, :1] + T[k, 1] * (u[:, 1:] - u[:, :1]) + T[k, 2] * (1 - u[:, 1:])
            X = X[np.linalg.norm(X - ctr, axis=1) < 0.27]
            if len(X) < 200:
                break
            t = X[rng.integers(0, len(X), (40000, 3))]
            a, b = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
            nn = np.cross(a, b)
            L = np.maximum((nn**2).sum(1), 1e-18)
            C = t[:, 0] + (np.cross(nn, a) * (b**2).sum(1)[:, None] + np.cross(b, nn) * (a**2).sum(1)[:, None]) / (
                2 * L[:, None]
            )
            R = np.linalg.norm(C - t[:, 0], axis=1)
            nn = nn / np.sqrt(L)[:, None]
            nn = nn * np.where(nn[:, 2] > 0, -1, 1)[:, None]
            tilt = np.degrees(np.arctan2(nn[:, 1], -nn[:, 2]))
            g = np.where(
                (R > 0.14)
                & (R < 0.205)
                & (tilt > 2)
                & (tilt < 50)
                & (np.abs(nn[:, 0]) < 0.12)
                & (np.linalg.norm(C - ctr, axis=1) < 0.15)
                & (np.sqrt(L) > 0.012)
            )[0][:1500]
            cov = np.zeros(len(g))
            for j, i in enumerate(g):
                D = X - C[i]
                h = D @ nn[i]
                v = D - h[:, None] * nn[i]
                r = np.linalg.norm(v, axis=1)
                on = (r - R[i]) ** 2 + h**2 < 0.021**2
                e = np.cross(nn[i], [1.0, 0, 0])
                ang = np.arctan2(v[on] @ e, v[on] @ np.cross(e, nn[i]))
                cov[j] = len(np.unique(((ang + np.pi) / (2 * np.pi) * 36).astype(int) % 36)) + 4 * on.mean()
            for i in g[np.argsort(-cov)[:4]] if len(g) and cov.max() > 22 else ():
                c0, ax, R0 = C[i], nn[i], R[i] + 0.016
                ring = None
                # Grow from the rough circle: collect islands along the ring, refit, repeat until stable (paddles and
                # spokes fall outside the ring's thickness or radius)
                for _ in range(8):
                    D = T - c0
                    h = D @ ax
                    r = np.linalg.norm(D - h[..., None] * ax, axis=2)
                    bad = ((r < 0.62 * R0) | (r > 1.13 * R0) | (np.abs(h) > 0.034)).any(1)
                    w = near[(np.bincount(s.isl[f], bad, n)[near] == 0) & (st['area'][near] > 1.5e-4)]
                    if not len(w) or ring is not None and np.array_equal(w, ring):
                        break
                    ring = w
                    c0, ax, R0, _ = ring_axis(s, np.concatenate([o[q[j] : q[j + 1]] for j in ring]))
                if ring is None:
                    continue
                D = T[np.isin(s.isl[f], ring)].mean(1) - c0
                e = np.cross(ax, [1.0, 0, 0])
                full = len(
                    np.unique(((np.arctan2(D @ e, D @ np.cross(e, ax)) + np.pi) / (2 * np.pi) * 36).astype(int) % 36)
                )
                if full >= 24:
                    judge(
                        np.concatenate([o[q[j] : q[j + 1]] for j in ring]),
                        ring[np.argmax(st['area'][ring])],
                        ctr,
                        sg,
                        (36 - full) * 0.01,
                    )
            if best and best['score'] < 0.12:
                break
    return best


def silhouette(s, sel, side, outline):
    """Shape of a separate door seen from the side (window opening filled in, grown outward by 6 mm). If the door skin
    covers less than 70% of the contract outline, the door does not count as separate and None is returned.
    """
    from scipy.ndimage import binary_dilation, binary_fill_holes
    from ic_draw import Scene

    if sel.sum() < 20:
        return None
    g = Scene(s, sel)
    cam, idx = g.shoot(dict(pos=(9 * side, 0.62, 0.35), at=(0, 0.62, 0.35), height=1.2, fit=False), (1000, 600))
    g.close()
    m = binary_fill_holes(idx >= 0)
    y, x = np.mgrid[0 : cam.h : 4, 0 : cam.w : 4]
    o, _ = cam.rays(x.ravel(), y.ravel())
    inside = in_poly(outline, o[:, [2, 1]]) & (o[:, 1] < 0.74)
    return (cam, binary_dilation(m, iterations=3)) if m[y.ravel()[inside], x.ravel()[inside]].mean() > 0.7 else None


def dep_all(sv, side, c):
    """How deep each point lies below the outer skin"""
    d = sv.outer(side, c[:, 2], c[:, 1]) - c[:, 0] * side
    return np.where(np.isfinite(d), d, 9.0)


def classify(s, objs, mats, wheels, sv, outline=OUTLINE, belt=BELT):
    """Assign a part to every island. Returns (part index per island, confidence per island, reason per island, steering
    wheel info).
    """
    n = int(s.isl.max()) + 1
    st = group_stats(s, s.isl, n)
    A = s.area()
    T = s.tri()
    c = T.mean(1)
    ar = np.maximum(st['area'], 1e-12)
    frac = lambda m: np.bincount(s.isl, A * m, n) / ar
    part = np.full(n, PID['body'])
    conf = np.full(n, 0.55)
    why = np.array(['everything else counts as body'] * n, dtype=object)
    lo, hi, cen = st['lo'], st['hi'], st['center']
    size = hi - lo
    free = np.ones(n, bool)
    iobj = np.zeros(n, int)
    iobj[s.isl] = s.obj
    o_, q_ = by_group(s.isl, n)
    mm = np.zeros((n, len(mats)))
    np.add.at(mm, (s.isl, s.mat), A)
    imat = mm.argmax(1)
    glass = np.array([is_glass(m) for m in mats])[imat]
    hint = np.array([name_hint(objs[o]['name'], *objs[o]['path'][::-1][:3]) for o in range(len(objs))], dtype=object)[
        iobj
    ]
    mhint = np.array([name_hint(m.name) for m in mats], dtype=object)[imat]

    def put(i, p, k, w):
        i = np.asarray(i)
        part[i] = PID[p]
        conf[i] = k
        why[i] = w
        free[i] = False

    # Ground, shadow planes
    flat = (size[:, 1] < 0.004) & (np.abs(cen[:, 1]) < 0.02) & (np.minimum(size[:, 0], size[:, 2]) > 1.0)
    put(np.where(flat)[0], 'drop', 0.9, 'large flat sheet on the ground, looks like a shadow')
    # Wheels
    for k, (C, R, W, *_) in wheels.items():
        r = np.hypot(T[:, :, 1] - C[1], T[:, :, 2] - C[2]).max(1)
        x = np.abs(T[:, :, 0] - C[0]).max(1)
        inn = frac((r < R * 1.025) & (x < W / 2 + 0.07))
        sg = 1 if C[0] > 0 else -1
        g = np.where(free & (inn > 0.97))[0]
        if not len(g):
            continue
        cal = split_caliper(s, g, C, R, o_, q_, st, hint, mhint)
        put(np.setdiff1d(g, cal), f'wheel_{k}', 0.95, 'entirely inside the wheel cylinder, spread around the axle')
        put(cal, f'caliper_{k}', 0.8, 'inside the rim but covers only a small angle, not spread around the axle')
    # Steering wheel
    pts = (c, *(T[:, k] * 0.97 + c * 0.03 for k in range(3)))
    inner = frac(np.mean([cabin_volume(q, 0.04) for q in pts], 0))
    outv, inv = (np.bincount(s.isl, a + b, n) for a, b in ((sv.front_out, sv.back_out), (sv.front_in, sv.back_in)))
    sw = find_steering(s, st, free & ~glass)
    if sw:
        ax, C, R = sw['axis'], sw['center'], sw['radius']
        h = (T - C) @ ax
        rr = np.linalg.norm(np.cross(T - C, ax), axis=2)
        g = np.where(free & (frac((rr.max(1) < R * 1.12) & (h.min(1) > -0.085) & (h.max(1) < 0.075)) > 0.97))[0]
        put(g, 'steering_wheel', 0.9, f'within the steering wheel ring (radius {R:.3f} m, tilt {sw["tilt"]:.0f}°)')
        loc = np.stack([(cen - C) @ np.array([1.0, 0, 0]), (cen - C) @ ax], 1)
        for sd, sg in (('L', 1), ('R', -1)):
            b = [
                i
                for i in g
                if loc[i, 1] < -0.015
                and 0.06 < loc[i, 0] * sg < 0.19
                and np.linalg.norm(size[i]) < 0.24
                and size[i].min() < 0.035
                and (hi[i, 0] < sw['center'][0] - 0.02 or lo[i, 0] > sw['center'][0] + 0.02)
            ]
            if b:
                put(b, f'paddle_{sd}', 0.6, 'one of a pair of thin blades behind the steering wheel')
    # Side mirrors, rear wing, exhaust, engine
    for sd, sg in (('L', 1), ('R', -1)):
        x = cen[:, 0] * sg
        far = np.maximum(hi[:, 0] * sg, lo[:, 0] * sg)
        g = (
            free
            & (x > 0.84)
            & (cen[:, 1] > 0.64)
            & (cen[:, 1] < 0.97)
            & (cen[:, 2] > 0.52)
            & (cen[:, 2] < 1.12)
            & (size.max(1) < 0.42)
            & ((far > 1.005) | (x > 0.95))
        )
        put(np.where(g)[0], f'mirror_{sd}', 0.85, 'sticks out sideways above the front of the door')
        k = part == PID[f'mirror_{sd}']
        if k.any():
            L, H = lo[k].min(0) - 0.01, hi[k].max(0) + 0.01
            g = free & np.all((lo > L) & (hi < H), 1)
            put(np.where(g)[0], f'mirror_{sd}', 0.75, 'enclosed by the side mirror')
    g = free & (cen[:, 2] < -1.80) & (lo[:, 1] > 0.885) & (cen[:, 1] > 0.94) & (size[:, 0] > 1.0) & (size[:, 1] < 0.32)
    put(np.where(g)[0], 'wing', 0.85, 'wide horizontal panel above the rear end')
    g = (
        free
        & (cen[:, 2] < S.ZR + 0.27)
        & (np.abs(cen[:, 0]) < 0.40)
        & (cen[:, 1] > 0.60)
        & (cen[:, 1] < 0.92)
        & (size[:, 0] < 0.7)
        & (size[:, 1] < 0.22)
        & ((hint == 'exhaust') | (mhint == 'exhaust') | np.array([m.metal > 0.6 for m in mats])[imat])
    )
    put(np.where(g)[0], 'exhaust', 0.7, 'metal part in the middle of the rear end')
    k = part == PID['wing']
    if k.any():
        L, H = lo[k].min(0) - 0.03, hi[k].max(0) + 0.03
        g = (
            free
            & (cen[:, 2] < -1.75)
            & (size[:, 0] < 0.5)
            & (hi[:, 1] > L[1] + 0.01)
            & (lo[:, 1] > 0.70)
            & np.all((cen > L - [0, 0.25, 0.05]) & (cen < H + [0, 0, 0.05]), 1)
            & ((lo[:, 1] > 0.84) | (size[:, 1] > 0.10) & (size[:, 0] < 0.20))
        )
        put(np.where(g)[0], 'wing', 0.65, 'strut or end plate that leads up to the rear wing')
    g = (
        free
        & (np.abs(cen[:, 0]) < 0.62)
        & (np.abs(np.r_['1,2,0', lo[:, 0], hi[:, 0]]).max(1) < 0.72)
        & (lo[:, 2] > -2.0)
        & (hi[:, 2] < -0.62)
        & (lo[:, 1] > 0.35)
        & (hi[:, 1] < 1.05)
        & ~glass
        & (
            (hint == 'engine')
            | (mhint == 'engine')
            | (np.bincount(s.isl, sv.front_out + sv.back_out, n) > 30) & (cen[:, 1] < 1.0) & (size[:, 0] < 1.1)
        )
    )
    put(np.where(g)[0], 'engine', 0.6, 'behind the cabin, between the rear wheels')
    # Doors
    # At sill height, anything not upright is sill or sill plate and does not move with the door (sign ignored: some
    # models have double-layer panels whose normals cancel)
    steep = frac(np.abs(s.normals()[:, 0]))
    flat_low = (cen[:, 1] < 0.36) & (steep < 0.8)
    for sd, sg in (('L', 1), ('R', -1)):
        m, d = door_mask(s, sv, sg, outline, belt)
        vm = vane_mask(s, sg, d, np.where(free[s.isl], s.isl, -1), n)
        m = m | vm
        fr = frac(m)
        sill = flat_low & (steep < 0.35) & (frac(vm) < 0.5) | (frac(vm | in_poly(outline, c[:, [2, 1]])) < 0.5)
        dep = np.bincount(s.isl, A * np.nan_to_num(d) * m, n) / np.maximum(np.bincount(s.isl, A * m, n), 1e-12)
        z0, z1 = min(p[0] for p in outline) - 0.10, max(p[0] for p in outline) + 0.06
        g = free & (fr > 0.80) & ~sill & (lo[:, 2] > z0) & (hi[:, 2] < z1)
        x = cen[:, 0] * sg
        card = g & (dep > 0.085) & ~glass & (x < 0.84) & (cen[:, 1] < 0.90)
        g = g & ~(card & (size.max(1) < 0.15) & (x < 0.70))
        card &= g
        skin = g & ~card
        nx = np.abs(np.bincount(s.isl, A * s.normals()[:, 0], n) / ar)
        zin = frac((c[:, 2] > z0 + 0.06) & (c[:, 2] < z1 - 0.04))
        win = free & glass & (x > 0.5) & (cen[:, 1] > 0.70) & (zin > 0.85) & (nx > 0.3) & (size.max(1) > 0.15)
        put(np.where(win)[0], f'door_{sd}', 0.8, 'side glass, within the length of the door')
        skin = skin & free
        card = card & free
        put(np.where(skin)[0], f'door_{sd}', 0.85, 'in side view entirely within the door outline, on the outer skin')
        put(
            np.where(card)[0],
            f'doorcard_{sd}',
            0.75,
            'within the door outline, but more than 8 cm behind the outer skin',
        )
        k = skin & (size.max(1) < 0.30) & (size.max(1) > 0.05) & (hint == 'handle')
        put(np.where(k)[0], f'handle_{sd}', 0.7, 'name suggests handle, on the door')
        k = card & (hint == 'handle') & (size.max(1) < 0.35)
        put(np.where(k)[0], f'handle_in_{sd}', 0.7, 'name suggests handle, on the inside of the door')
        q = c[:, [2, 1]]
        wide = in_poly(outline, q) & (c[:, 0] * sg > 0.60)
        fr2 = frac(wide)
        av = frac(
            np.mean(
                [
                    in_poly(outline, T[:, k][:, [2, 1]]) | (poly_dist(outline, T[:, k][:, [2, 1]], 0.05) < 0.008)
                    for k in range(3)
                ],
                0,
            )
        )
        xin = np.minimum(lo[:, 0] * sg, hi[:, 0] * sg)
        # Door card base, storage bin: at varying distances from the outer skin
        k = (
            free
            & ~glass
            & (x > 0.70)
            & (xin > 0.60)
            & (cen[:, 1] < 0.93)
            & (size.max(1) > 0.02)
            & ((av > 0.985) & ~flat_low | (fr2 > 0.85) & (lo[:, 1] > 0.335) & (nx > 0.4))
        )
        put(
            np.where(k)[0],
            f'doorcard_{sd}',
            0.65,
            'on the inside of the door, in side view entirely within the door outline',
        )
        k = (part == PID[f'doorcard_{sd}']) & (size.max(1) > 0.15)
        # Anything above the beltline is one of the air vents at the ends of the dashboard
        if k.any():
            lo2, hi2 = lo[k].min(0) - 0.012, hi[k].max(0) + 0.012
            put(
                np.where(
                    free
                    & ~glass
                    & (x > 0.64)
                    & (size.max(1) < 0.25)
                    & (in_poly(outline, cen[:, [2, 1]]))
                    & (cen[:, 1] < belt_y(belt, cen[:, 2]) + 0.012)
                    & ~flat_low
                    & np.all((cen > lo2) & (cen < hi2), 1)
                )[0],
                f'doorcard_{sd}',
                0.6,
                'small part on the door card (stitching, trim)',
            )
        # Doors that are already separate: use the door's own shape to include the frame and liner hidden behind it
        sil = silhouette(s, np.isin(s.isl, np.where(part == PID[f'door_{sd}'])[0]), sg, outline)
        if sil:
            cam, mask = sil
            pk = lambda P: mask[
                (lambda q: (np.clip(q[:, 1].astype(int), 0, cam.h - 1), np.clip(q[:, 0].astype(int), 0, cam.w - 1)))(
                    cam.project(P)[0]
                )
            ]
            vin = frac(np.mean([pk(p) for p in pts], 0))
            # The liner around the door edge counts too, even if slightly wider than the door skin
            own_ = part == PID[f'door_{sd}']
            lo2, hi2 = lo[own_].min(0) - 0.015, hi[own_].max(0) + 0.015
            edge = (vin > 0.92) & (size[:, 2] > 0.8) & np.all((lo[:, 1:] > lo2[1:]) & (hi[:, 1:] < hi2[1:]), 1)
            k = (
                free
                & ~glass
                & (x > 0.62)
                & (xin > 0.55)
                & ((vin > 0.985) | edge)
                & (lo[:, 2] > z0 - 0.12)
                & (hi[:, 2] < z1 + 0.06)
                & (cen[:, 1] > 0.24)
                & ~flat_low
                & (frac(in_poly(S.VANE, q) & ~in_poly(outline, q)) < 0.5)
                & ((size.max(1) > 0.25) | (dep_all(sv, sg, cen) < 0.10))
            )
            put(np.where(k)[0], f'door_{sd}', 0.7, 'in side view entirely within the shape of this door')
        near = free & (fr > 0.25) & (fr <= 0.80)
        for i in np.where(near)[0]:
            why[i] = (
                f'{fr[i] * 100:.0f}% of it is within the {"left" if sg > 0 else "right"} door outline, to be cut along the shut line'
            )
            conf[i] = 0.5

    # Inside the cabin
    def fits(b):
        return np.all((lo > np.array(b[0]) + 0.002) & (hi < np.array(b[1]) - 0.002), 1)

    # Vent grille at the base of the windshield: visible from outside, so it belongs to the body
    cowl = (cen[:, 2] > 1.25) & (outv > 3 * inv + 20)
    ins = free & (inner > 0.92) & ~(glass & (np.abs(size).max(1) > 0.35)) & fits(BOX['cabin']) & ~cowl
    L, H = lo, hi
    xm = np.abs(cen[:, 0])
    seat = (
        ins
        & (cen[:, 2] < 0.40)
        & (xm > 0.155)
        & (xm < 0.66)
        & (cen[:, 1] < 1.02)
        & (cen[:, 1] > 0.14)
        & (size[:, 0] < 0.66)
        & (L[:, 0] * H[:, 0] > -0.004)
        & (size.max(1) > 0.02)
        & ~((size[:, 1] < 0.035) & (cen[:, 1] < 0.19))
    )
    for sd, sg in (('L', 1), ('R', -1)):
        put(
            np.where(seat & (cen[:, 0] * sg > 0))[0],
            f'seat_{sd}',
            0.7,
            'in the cabin, off to one side, where a seat belongs',
        )
        k = (part == PID[f'seat_{sd}']) & (size.max(1) > 0.15) & (cen[:, 0] * sg > 0.2)
        if k.any():
            lo2, hi2 = lo[k].min(0) - 0.01, hi[k].max(0) + 0.01
            put(
                np.where(free & ins & (size.max(1) < 0.35) & (cen[:, 2] < 0.50) & np.all((cen > lo2) & (cen < hi2), 1))[
                    0
                ],
                f'seat_{sd}',
                0.6,
                'small part inside the seat (stitching, trim)',
            )

    def tag(g, p, k, w):
        put(np.where(g & free)[0], p, k, w)

    tag(
        ins & (cen[:, 1] > 1.02) & (size[:, 1] < 0.14) & (np.minimum(size[:, 0], size[:, 2]) > 0.3),
        'headliner',
        0.75,
        'large sheet under the roof',
    )
    tag(ins & (cen[:, 1] < 0.22) & (size[:, 1] < 0.12) & (size[:, 2] > 0.4), 'carpet', 0.7, 'large sheet on the floor')
    tag(
        ins & (xm < 0.16) & (cen[:, 1] > 0.93) & (cen[:, 2] > 0.12) & (cen[:, 2] < 0.62) & (size.max(1) < 0.34),
        'mirror_int',
        0.75,
        'small part inside the windshield, in the middle',
    )
    sgx = 1 if not sw or sw['side'] == 'L' else -1
    ped = (
        ins
        & (cen[:, 2] > 0.88)
        & (cen[:, 1] < 0.46)
        & (cen[:, 0] * sgx > 0.18)
        & (cen[:, 0] * sgx < 0.60)
        & (size.max(1) < 0.24)
    )
    tag(ped & (cen[:, 0] < 0.33 * sgx), 'pedal_gas', 0.6, "small part in the driver's footwell (on the right)")
    tag(ped, 'pedal_brake', 0.6, "small part in the driver's footwell (further left)")
    glow = np.array([max(m.emit) > 0.03 for m in mats])[imat]
    for i, m in enumerate(mats):  # Emission drawn in a texture: check whether this island itself is lit
        if m.emit_tex is not None and max(m.emit) > 0.03:
            k = np.flatnonzero(s.mat == i)
            glow = np.where(
                imat == i,
                np.bincount(s.isl[k], A[k] * face_glow(s, m, k), n) > 0.15 * np.bincount(s.isl[k], A[k], n),
                glow,
            )
    ev = np.sqrt(12 * np.maximum(np.linalg.eigvalsh(st['cov']), 1e-12))
    thick, full = ev[:, 0], ar / (ev[:, 1] * ev[:, 2])
    emi = glow | np.array([name_hint(m.name) == 'screen' for m in mats])[imat]
    two = np.sort(size, 1)
    # Only a solid piece is a screen; a light strip is not
    scr = (
        ins
        & (cen[:, 2] > 0.40)
        & (thick < 0.03)
        & (emi | (hint == 'screen'))
        & (two[:, 1] > 0.04)
        & (two[:, 2] < 0.56)
        & (full > 0.45)
    )
    tag(
        scr & (cen[:, 0] * sgx > 0.16) & (size[:, 0] > 0.15),
        'screen_driver',
        0.7,
        'screen straight ahead of the driver',
    )
    tag(scr & (xm < 0.16), 'screen_center', 0.7, 'screen in the middle')
    tag(
        scr & (cen[:, 0] * sgx < -0.16) & (size[:, 0] > 0.12),
        'screen_passenger',
        0.7,
        'screen in front of the passenger',
    )
    tag(
        ins
        & fits(BOX['dash'])
        & ((cen[:, 2] > 0.50) | (xm < 0.17) & (cen[:, 1] < 0.64) & (cen[:, 2] > -0.45) & (size[:, 0] < 0.5)),
        'dash',
        0.7,
        'front of the cabin or center tunnel',
    )
    tag(ins, 'cabin', 0.6, 'inside the cabin space')
    lat = free & (hint == 'interior') & (inner > 0.6) & fits(BOX['cabin'])
    tag(lat, 'cabin', 0.55, 'name suggests interior, mostly inside the cabin')
    return part, conf, why, sw


def split_caliper(s, g, C, R, o, q, st, hint, mhint):
    """Islands inside a wheel cylinder: separate out the caliper, which does not roll with the wheel. Returns the island
    indices of the caliper.
    """
    info = []
    for i in g:
        T = s.tri(o[q[i] : q[i + 1]])
        P = np.concatenate(
            [T.reshape(-1, 3), T.mean(1), (T[:, 0] + T[:, 1]) / 2, (T[:, 1] + T[:, 2]) / 2, (T[:, 0] + T[:, 2]) / 2]
        )
        y, z = P[:, 1] - C[1], P[:, 2] - C[2]
        r = np.hypot(y, z)
        a = np.arctan2(y, z)
        b = np.unique(((a[r > 0.02] + np.pi) / (2 * np.pi) * 36).astype(int) % 36)
        gap = np.diff(np.r_[b, b[0] + 36]).max() if len(b) else 36
        info.append(
            (
                r.max(),
                r.min(),
                36 - gap + 1 if len(b) else 0,
                np.arctan2(st['center'][i][1] - C[1], st['center'][i][2] - C[2]),
                np.hypot(st['center'][i][1] - C[1], st['center'][i][2] - C[2]),
                abs(st['center'][i][0] - C[0]),
                st['area'][i],
            )
        )
    I = np.array(info)
    out = []
    ar = I[:, 6]
    for k, i in enumerate(g):
        if hint[i] == 'caliper' or mhint[i] == 'caliper':
            out.append(i)
            continue
        rmax, rmin, span, ang, rc, xc, a = I[k]
        # Anything that goes most of the way around, sits at the axle or reaches the tire area rolls
        if span >= 24 or rc < 0.05 or rmax > 0.80 * R or rc < 0.22 * R or hint[i] in ('tire',) or mhint[i] in ('tire',):
            continue
        twin = (np.abs(ar - a) < 0.04 * a + 1e-7) & (np.abs(I[:, 4] - rc) < 0.02 * R) & (np.abs(I[:, 5] - xc) < 0.012)
        others = np.sort(I[twin, 3])
        # Several copies of the same thing around the axle: spokes, bolts
        if twin.sum() >= 3 and np.diff(np.r_[others, others[0] + 2 * np.pi]).max() < np.radians(150):
            continue
        out.append(i)
    if not out:
        return np.zeros(0, int)
    # Of what is left, the caliper is the biggest lump; small items too far from it in angle (valve stem, rivets) go
    # back to the wheel
    k = np.isin(g, out)
    big = np.where(k)[0][np.argmax(ar[k])]
    keep = [
        i
        for j, i in enumerate(g)
        if k[j]
        and (
            abs((I[j, 3] - I[big, 3] + np.pi) % (2 * np.pi) - np.pi) < np.radians(65)
            or hint[i] == 'caliper'
            or mhint[i] == 'caliper'
        )
    ]
    return np.array(keep, int)


# ---------- Materials ----------
PAINT = r'paint|(?<![a-z])(auto)?lack(ier\w*)?(?![a-z])|vernic|pintur|kuzov|krask|carros|carrocer|carrozz|karosser|body.?colou?r|car.?body'
# The web page drives these at runtime: once recognized, they must be replaced
ACTS = re.compile(r'M_(paint|glass|glass_tint|lens|light_\w+|screen_\w+|mirror|btn_lit|ambient|start_red)$')
POOL = {
    'out': (
        'M_black',
        'M_gloss',
        'M_accent',
        'M_metal',
        'M_chrome',
        'M_exhaust',
        'M_white',
        'M_badge',
        'M_flag_green',
        'M_carbon',
    ),
    'in': (
        'M_int_black',
        'M_int_gloss',
        'M_int_metal',
        'M_int_metal_dark',
        'M_int_accent',
        'M_leather_light',
        'M_leather',
        'M_stitch',
        'M_badge',
        'M_white',
        'M_btn',
    ),
    'wheel': (
        'M_rim',
        'M_rubber',
        'M_rubber_text',
        'M_disc',
        'M_caliper',
        'M_metal',
        'M_chrome',
        'M_accent',
        'M_gloss',
        'M_black',
        'M_white',
        'M_badge',
    ),
}


def gap(m, name):
    """How different material m looks from our M_name: 0 = identical, up to 0.13 counts as close enough"""
    import common

    c, me, ro, *_ = common.MATS[name]
    return (
        float(np.sqrt(((np.sqrt(np.clip(m.mean(), 0, 1)) - np.sqrt(np.clip(c, 0, 1))) ** 2).mean()))
        + 0.16 * max(abs(m.metal - me) - 0.35, 0) / 0.65
        + 0.05 * abs(m.rough - ro)
    )


def paint_votes(s, sv, n, skip, outline, belt):
    """Share of each material on the door below the beltline and on the whole side, both seen from the side, and on the
    whole exterior of the car
    """
    from ic_draw import hits

    door, side = np.zeros(n), np.zeros(n)
    al = np.bincount(s.mat, (sv.front_out + sv.back_out) * ~skip, n)
    for v in ('left', 'right'):
        _, _, f, p, *_ = hits(s, *sv.shots[v])
        k = ~skip[f]
        f, q = f[k], p[k][:, [2, 1]]
        d = in_poly(outline, q) & (q[:, 1] < belt_y(belt, q[:, 0]) - 0.01)
        door += np.bincount(s.mat[f[d]], minlength=n)
        side += np.bincount(s.mat[f[q[:, 1] > 0.33]], minlength=n)
    return [x / max(x.sum(), 1) for x in (door, side, al)]


def black_windows(s, sv, mats, skip, outline, belt, told=()):
    """Some models have opaque black windows, or lost their transparency on export. If a dark material shows up at the
    side windows and windshield and is used only there, treat it as glass (recorded in m.pane).
    It has to lie on the body surface: through an open window you see the seats, and those are not glass. Returns
    {material index: share of the side windows} for the uncertain ones, which only serve as hints.
    """
    from ic_draw import hits

    n = len(mats)
    side, win, al = np.zeros(n), np.zeros(n), np.zeros(n)
    for v in ('left', 'right', 'top'):
        _, _, f, p, *_ = hits(s, *sv.shots[v])
        k = ~skip[f]
        f, p = f[k], p[k]
        m = s.mat[f]
        al += np.bincount(m, minlength=n)
        x, y, z = np.abs(p[:, 0]), p[:, 1], p[:, 2]
        if v != 'top':
            q = p[:, [2, 1]]
            g = in_poly(outline, q) & (poly_dist(outline, q, 0.05) > 0.02) & (y > belt_y(belt, z) + 0.035)
            side += np.bincount(m[g], minlength=n)
        front = (z > 0.22) & (z < 1.55) & (x < 0.86) & (y > 1.038 - (z - 0.30) * 0.259)
        flank = (z > -0.32) & (z < 1.0) & (y > belt_y(belt, z) - 0.01) & (y < 1.04) & (x > 0.70 - (y - 0.85))
        win += np.bincount(m[front | flank], minlength=n)
    pane, only = side / max(side.sum(), 1), win / np.maximum(al, 1)
    out = {}
    for i in np.argsort(-pane):
        if pane[i] < 0.2 or is_glass(mats[i]) or i in told:
            continue
        if pane[i] > 0.35 and only[i] > 0.7 and mats[i].mean().max() < 0.25:
            mats[i]._glass = mats[i].pane = True
        else:
            out[int(i)] = round(float(pane[i]), 2)
    return out


def sample(tex, uv):
    """Color 0..1 of the texture at uv (v up), (n,3); returns None if the texture cannot be read"""
    im = tex.image() if tex is not None else None
    if im is None:
        return None
    a = np.asarray(im.convert('RGB')) / 255.0
    h, w = a.shape[:2]
    return a[((1 - uv[:, 1]) % 1 * h).astype(int) % h, (uv[:, 0] % 1 * w).astype(int) % w]


def face_glow(s, m, ids):
    """For a material with an emissive map: how bright each face is (0..1), averaged over its three corners and its
    center
    """
    uv = s.UV[ids][:, :, :2]
    c = uv.mean(1)
    v = [sample(m.emit_tex, q) for q in (c, *(uv[:, k] * 0.8 + c * 0.2 for k in range(3)))]
    return np.zeros(len(ids)) if v[0] is None else np.mean(v, 0).max(1) * min(1.0, max(m.emit))


def lamp(e, z, name=''):
    """Emission color and front/rear position -> type of light"""
    t = name.lower()
    if (
        re.search(r'(?<![a-z])(turn|amber)|blink|indicat|orange', t)
        or e[0] > 1.6 * e[2]
        and 0.15 * e[0] < e[1] < 0.7 * e[0]
    ):
        return 'M_light_turn', 0.55
    if z < 0:
        return 'M_light_brake' if re.search(r'brake|stop', t) else 'M_light_tail', 0.75 if e[0] > 2 * max(
            e[1], e[2], 0.001
        ) else 0.5
    return ('M_light_low' if re.search(r'low.?beam|bulb|projector|xenon', t) else 'M_light_drl'), 0.65


def guess_materials(s, mats, sv, wheels, fpart, outline=OUTLINE, belt=BELT):
    """Which M_* each material should become. Returns ([(M_name or 'keep', confidence, reason)], paint info)."""
    A = s.area()
    out = []
    c = s.centers()
    P = np.array(PLIST)[fpart]
    wh = np.char.startswith(P.astype(str), 'wheel')
    cal = np.char.startswith(P.astype(str), 'caliper')
    inside = np.isin(P, [p for p in PLIST if FILE[p] in ('dash', 'cabin')])
    rad = np.full(len(s), 9.0)
    n = len(mats)
    for k, (C, R, W, *_) in wheels.items():
        g = wh & (P == f'wheel_{k}')
        rad[g] = np.hypot(c[g, 1] - C[1], c[g, 2] - C[2]) / R
    door, side, al = paint_votes(s, sv, n, wh | cal | inside | sv.glass, outline, belt)
    names = [m.name.lower() for m in mats]
    hints = [name_hint(m.name) for m in mats]
    col = [m.mean() for m in mats]
    # Paint: the material seen most on the doors and fenders, with name and color as supporting evidence
    sc = np.array(
        [
            0.55 * door[i]
            + 0.3 * side[i]
            + 0.15 * al[i]
            + (0.45 if re.search(PAINT, names[i]) and al[i] > 0.01 else 0)
            - (
                0.3
                if hints[i]
                in (
                    'glass',
                    'tire',
                    'wheel',
                    'light',
                    'grille',
                    'plate',
                    'interior',
                    'seat',
                    'liner',
                    'disc',
                    'caliper',
                    'exhaust',
                    'engine',
                    'badge',
                )
                or re.search(r'carbon|plastic|rubber|chrome', names[i])
                else 0
            )
            - (0.1 if col[i].max() < 0.03 else 0)
            - (1 if is_glass(mats[i]) or mats[i].glow().max() > 0.2 else 0)
            for i in range(n)
        ]
    )
    top = np.argsort(-sc)
    best = int(top[0]) if n and sc[top[0]] > 0.15 else -1
    lead = float(sc[top[0]] - sc[top[1]]) if n > 1 else 1.0
    own = dict(
        carpet='M_carpet',
        headliner='M_headliner',
        engine='M_engine',
        exhaust='M_exhaust',
        screen_driver='M_screen_driver',
        screen_center='M_screen_center',
        screen_passenger='M_screen_passenger',
        cover_start='M_start_red',
    )
    for i, m in enumerate(mats):
        g = s.mat == i
        if not g.any():
            out.append(('keep', 0.1, 'not used'))
            continue
        a = A[g]
        w = a / a.sum()
        f = lambda x: float((x[g] * w).sum())
        h, t = hints[i], names[i]
        lum = float(col[i].max())
        red = col[i][0] > 2.5 * max(col[i][1], col[i][2], 0.004) and col[i][0] > 0.08
        e = np.asarray(m.emit[:3], float) * min(m.emit_k, 10)
        lit = float(e.max())
        C = (c[g] * w[:, None]).sum(0)
        tex = m.base_tex is not None
        fin, fwh, fcal = f(inside), f(wh), f(cal)
        zone = 'wheel' if fwh + fcal > 0.5 else 'in' if fin > 0.5 else 'out'
        # Anything glowing mid-car is a sill plate or door light, not a headlight or taillight (red is left for the
        # high-mounted brake light)
        if zone == 'out' and lit > 0.03 and h != 'light' and f(np.abs(c[:, 2]) < 1.2) > 0.5:
            q = lamp(e, C[2], t)
            zone = 'in' if q[0] in ('M_light_drl', 'M_light_tail') and q[1] < 0.7 else zone
        desc = f'color {np.round(col[i], 2).tolist()} metallic {m.metal:.1f} roughness {m.rough:.1f}' + (
            ' textured' if tex else ''
        )

        def say(name, k, w):
            return name, round(k, 2), w + '; ' + desc

        if getattr(m, 'pane', False):
            r = say('M_glass', 0.45, 'opaque, but used only on the windows, treated as glass')
        elif is_glass(m) and not lit > 0.2:
            r = (
                say('M_lens', 0.6, 'transparent, at the front or rear end')
                if abs(C[2]) > 1.55 and a.sum() < 1.2 or h == 'light'
                else say(
                    'M_glass_tint' if lum < 0.01 and m.alpha > 0.6 else 'M_glass',
                    0.85 if h == 'glass' else 0.75,
                    'transparent',
                )
            )
        elif i == best:
            r = say(
                'M_paint',
                0.9 if re.search(PAINT, t) else 0.8 if lead > 0.25 else 0.65 if lead > 0.1 else 0.45,
                f'{door[i] * 100:.0f}% of the doors, {side[i] * 100:.0f}% of the whole side'
                + (f', could also be m{top[1]}' if lead <= 0.1 else ''),
            )
            if tex and np.asarray(m.base_tex.image().convert('RGB').resize((24, 24)), float).std((0, 1)).max() > 45:
                r = say(
                    'keep', 0.45, 'paint and other things share one texture, replacing all of it would lose the artwork'
                )
        elif zone != 'wheel' and lit > 0.03:
            if m.emit_tex is not None:
                q = face_glow(s, m, np.where(g)[0])
                k = float((w * (q > 0.35)).sum())
                r = (
                    say(*lamp(e, C[2], t), 'glows, almost the whole texture is lit')
                    if k > 0.8 and zone == 'out'
                    else say('keep', 0.55, f'has an emission texture, {k * 100:.0f}% of the area is lit')
                )
            elif zone == 'in':
                r = (
                    say('M_ambient', 0.5, 'colored light strip inside the car')
                    if e.max() - e.min() > 0.5 * e.max()
                    else say('M_btn_lit', 0.45, 'glows inside the car')
                )
            else:
                r = say(*lamp(e, C[2], t), 'glows at the front end' if C[2] > 0 else 'glows at the rear end')
        elif zone == 'wheel':
            rr = f(np.where(wh, rad, 0)) / max(fwh, 1e-6)
            tread = f(wh & (rad > 0.74)) / max(fwh, 1e-6)
            r = (
                say('M_caliper', 0.8, 'used on the calipers')
                if fcal > 0.5
                else say('M_rubber', 0.9, 'outer ring of the wheel')
                if tread > 0.55 or h == 'tire'
                else say('M_disc', 0.75, 'inside the wheel, name suggests brake disc')
                if h == 'disc'
                else say('M_accent', 0.5, 'small red part on the wheel')
                if red
                else say('M_disc', 0.55, 'inside the wheel, bright metal around the axle')
                if m.metal > 0.6 and lum > 0.12 and rr < 0.56
                else say('M_rim', 0.7, 'inside the wheel, not in its outer ring')
            )
        elif zone == 'in':
            q = next(
                (
                    (v, k, x)
                    for r_, v, k, x in (
                        (r'alcant|suede|velour', 'M_alcantara', 0.7, 'name suggests suede'),
                        (r'leather|cuero|pelle|leder', 'M_leather', 0.65, 'name suggests leather'),
                        (r'carbon', 'M_int_carbon', 0.7, 'name suggests carbon fiber'),
                        (r'carpet|floor.?mat', 'M_carpet', 0.7, 'name suggests carpet'),
                        (r'stitch', 'M_stitch', 0.6, 'name suggests stitching'),
                    )
                    if re.search(r_, t)
                ),
                None,
            )
            r = (
                say('M_belt', 0.6, 'name suggests seat belt')
                if h == 'belt'
                else say('M_mirror', 0.6, 'looks like a mirror')
                if m.metal > 0.6 and m.rough < 0.06 and lum > 0.6
                else say(*q)
                if q
                else say('M_int_metal', 0.6, 'interior metal')
                if m.metal > 0.6 and lum > 0.1
                else say('M_int_accent', 0.55, 'interior, red')
                if red
                else say('M_leather_light', 0.5, 'interior, light color')
                if lum > 0.2
                else say('M_int_gloss', 0.55, 'interior, glossy black')
                if m.rough < 0.2
                else say('M_int_black', 0.55, 'interior, black')
            )
        elif re.search(PAINT, t) and al[i] > 0.002:
            r = say('M_paint', 0.75, 'name suggests paint')
        elif (
            best >= 0
            and not tex
            and mats[best].base_tex is None
            and al[i] > 0.001
            and np.abs(np.sqrt(col[i]) - np.sqrt(col[best])).max() < 0.04
            and abs(m.metal - mats[best].metal) < 0.15
            and abs(m.rough - mats[best].rough) < 0.15
            and lum > 0.02
        ):
            r = say('M_paint', 0.65, f'looks the same as the paint m{best}')
        elif h == 'light':
            r = (
                say('keep', 0.4, 'name suggests light, but it is textured and would not light up')
                if tex
                else say(*lamp(col[i], C[2], t)[:1], 0.5, 'name suggests light')
                if abs(C[2]) > 1.2 and a.sum() < 1.5
                else say('keep', 0.4, 'name suggests light')
            )
        elif re.search(r'carbon|(?<![a-z])cf(?![a-z])|fib(er|re)(?!.?glass)', t):
            r = say('M_carbon_matte' if re.search(r'matt|satin', t) else 'M_carbon', 0.75, 'name suggests carbon fiber')
        elif h in ('exhaust', 'plate', 'grille'):
            r = say(
                dict(exhaust='M_exhaust', plate='M_plate', grille='M_mesh')[h], 0.7, 'name suggests ' + HINT_NAMES[h]
            )
        elif h == 'badge':
            r = say('M_badge', 0.5, 'name suggests badge')
        elif m.metal > 0.6 and m.rough < 0.06 and lum > 0.6:
            r = say('M_mirror', 0.55, 'looks like a mirror')
        elif re.search(r'chrome|cromo|хром', t):
            r = say('M_chrome', 0.75, 'name suggests chrome')
        elif red:
            r = say('M_accent', 0.6, 'red')
        elif m.metal > 0.6 and lum > 0.08:
            r = say('M_metal', 0.6, 'metal')
        elif lum < 0.03:
            r = (
                say('M_gloss', 0.55, 'black, smooth')
                if m.rough < 0.25 or m.coat > 0.5
                else say('M_black', 0.6, 'black, not shiny')
            )
        else:
            r = say('keep', 0.55, 'not clear what it is, original color kept')
        sh = np.bincount(fpart[g], a, len(PLIST)) / a.sum()
        q = PLIST[int(sh.argmax())]
        if sh.max() > 0.8 and q in own and r[1] < 0.72 and not (tex and not q.startswith('screen')):
            r = say(own[q], 0.7, f'used almost only on: {PARTS[q]}')
        if sum(sh[PID[f'screen_{x}']] for x in ('driver', 'center', 'passenger')) > 0.8 and not tex:
            r = say('M_int_gloss', 0.7, 'used only on the screens, which get our own picture')
        # Materials that only affect looks: keep the texture if there is one; if the color does not match, pick a closer
        # one; failing that, keep the original color
        if r[0] != 'keep' and not ACTS.match(r[0]):
            if tex or m.normal_tex is not None and r[0] not in ('M_carbon', 'M_carbon_matte'):
                r = (
                    ('keep', max(r[1], 0.6), 'textured, kept as is (' + r[2].split('; ')[0] + '); ' + desc)
                    if not (r[0].startswith('M_carbon') and r[1] > 0.7)
                    else r
                )
            elif gap(m, r[0]) > 0.13:
                k = min(POOL[zone], key=lambda v: gap(m, v))
                d = gap(m, k)
                why = r[2].split('; ')[0]
                r = (
                    say(k, 0.6, f'{why}, replaced with the closest color')
                    if d <= 0.10
                    else say('keep', 0.6, f'{why}, but the color differs from ours, original color kept')
                )
        if m.notes:
            r = (r[0], r[1], r[2] + '; note: ' + ', '.join(m.notes[:2]))
        out.append(r)
    return out, dict(best=best, second=int(top[1]) if n > 1 else -1, lead=lead)


def auto_rules(c, ms, paint):
    """Write face-picking rules automatically when one material covers several things: faces lit in the emissive map
    become lights; when the whole car shares one texture, the paint is picked out by color
    """
    from ic_draw import hits
    from ic_map import texture_color

    s, sv = c.s, c.sv
    A = s.area()
    C = s.centers()
    out = []
    ext = np.isin(s.part, [PID[p] for p in PLIST if FILE[p] in ('exterior', 'details')])
    for i, m in enumerate(c.mats):
        if m.emit_tex is None or ms[i][0] not in ('keep', 'M_paint') or max(m.emit) * m.emit_k < 0.03:
            continue
        ids = np.where((s.mat == i) & ext)[0]
        lit = face_glow(s, m, ids) > 0.35 if len(ids) else np.zeros(0, bool)
        for z, box in ((1, [[None, None, 1.0], [None, None, None]]), (-1, [[None, None, None], [None, None, -1.0]])):
            k = ids[lit & (C[ids, 2] * z > 1.0)]
            if len(k) and 0.0004 < A[k].sum() < 1.2:
                e = LINEAR(np.average(sample(m.emit_tex, s.UV[k][:, :, :2].mean(1)), axis=0, weights=A[k]))
                out.append(dict(pick=f'm{i}', box=box, lit=0.35, use=lamp(e, z, m.name)[0]))
    b = paint['best']
    if b >= 0 and ms[b][0] == 'keep' and c.mats[b].base_tex is not None:
        w = np.zeros(len(s))
        for v in ('left', 'right'):
            _, _, f, p, *_ = hits(s, *sv.shots[v])
            q = p[:, [2, 1]]
            d = (s.mat[f] == b) & in_poly(c.outline, q) & (q[:, 1] < belt_y(c.belt, q[:, 0]) - 0.01)
            w += np.bincount(f[d], minlength=len(s))
        k = np.where(w > 0)[0]
        if len(k):
            sel = np.zeros(len(s), bool)
            sel[k] = True
            q = texture_color(c, sel)[k]
            mid = np.array(
                [q[o := np.argsort(q[:, j]), j][np.searchsorted(np.cumsum(w[k][o]), w[k].sum() / 2)] for j in range(3)]
            )
            near = np.linalg.norm(q - mid, axis=1) < 0.10 * 1.732
            if w[k][near].sum() > 0.6 * w[k].sum():
                out.append(
                    dict(
                        pick=f'm{b}',
                        color='#' + ''.join(f'{int(round(v * 255)):02x}' for v in mid),
                        tol=0.10,
                        use='M_paint',
                    )
                )
    return out


def summarize_objects(s, objs, part, conf, why):
    """Object-level verdict: an object that belongs entirely to one part gets that part's name, a mixed one gets auto"""
    A = s.area()
    out = []
    fp = part[s.isl]
    fc = conf[s.isl]
    for o, ob in enumerate(objs):
        g = s.obj == o
        if not g.any():
            out.append(('drop', 1.0, 'already ruled out, not part of the car'))
            continue
        w = np.bincount(fp[g], A[g], len(PLIST))
        t = w.sum()
        top = np.argsort(w)[::-1]
        sh = w[top[0]] / t
        h = name_hint(ob['name'], *ob['path'][::-1][:2])
        big = np.argmax(np.bincount(s.isl[g], A[g]))
        agree = h and (
            PLIST[top[0]].startswith(h)
            or h in ('tire', 'disc')
            and PLIST[top[0]].startswith('wheel')
            or h in ('glass', 'light', 'liner', 'grille', 'plate', 'badge')
            and FILE[PLIST[top[0]]] in ('exterior', 'details')
            or h == 'interior'
            and FILE[PLIST[top[0]]] in ('dash', 'cabin')
        )
        mix = ', '.join(f'{PLIST[k]} {w[k] / t * 100:.0f}%' for k in top[:5] if w[k] / t > 0.01)
        k = float((fc[g] * A[g]).sum() / t)
        nm = f', name suggests {HINT_NAMES[h]}' if h else ''
        if sh > 0.985:
            out.append(
                (
                    PLIST[top[0]],
                    min(0.97, k + 0.1)
                    if agree
                    else k * 0.8
                    if h and not agree and h not in ('door', 'handle', 'glass', 'light')
                    else k,
                    why[big] + nm,
                )
            )
        else:
            out.append(('auto', k, f'mixed: {mix}{nm}'))
    return out
