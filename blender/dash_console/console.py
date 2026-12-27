"""Center tunnel, gear selector, start button housing and red flip cover, two groups of three toggle switches, storage
tray.
Called by blender/dash.py; the entry points are tunnel() and console().
"""

from params import *
from ckit import *

# ================= Center tunnel =================
DECK = 0.430  # Height of the carbon fiber deck in the middle
TRAY = (0.432, 0.598, 0.404)  # Storage tray: rear edge z, front edge z, floor height
ZE, RE = 0.345, 0.045  # Alcantara recess on the sides: z of its rounded rear end, radius of that end


# Height of the side rails: rises slightly toward the rear, sweeps up at the very front to meet the dashboard
def yt(z):
    return 0.45 + 0.05 * float(sstep(0.40, 0.62, z)) + 0.008 * float(sstep(0.30, -0.10, z))


def yd(z):
    return yt(z) if z <= 0.0681 or z >= 0.6019 else DECK  # Height of the middle deck


SHZ = 0.230  # z of the center of the R hexagonal prism
BZ = (SHZ - 0.131, SHZ + 0.024)  # Fore-aft extent of the gear selector base plate (sunk 3 mm into the deck)


# Half-width of the gear selector base plate
def base_x(z):
    return float(np.interp(z - SHZ, [-0.131, -0.115, -0.030, -0.015, 0.024], [0.038, 0.046, 0.046, 0.044, 0.034]))


def side(z):
    """Zones of the side face: lower edge yb and upper edge top of the light-colored leather, lower / upper edge y1 / y2
    of the Alcantara recess set into it, and the recess fraction k
    """
    t = yt(z)
    top = t - 0.016
    H = 0.128 * float(np.clip((z + 0.03) / 0.45, 0, 1)) ** 0.85
    yb = top - H
    mid = (yb + top) / 2
    u = float(np.clip((ZE + RE - z) / RE, 0, 1))
    half = max(0, H / 2 - 0.026) * math.sqrt(max(0, 1 - u * u)) if z > ZE else 0
    k = min(1, half / 0.005)
    return t, top, yb, mid - half, mid + half, k


def tunnel():
    zs = np.r_[
        np.arange(-0.48, 0.621, 0.02),
        [
            -0.47,
            0.068,
            0.072,
            0.598,
            0.602,
            TRAY[0] - 0.0002,
            TRAY[0] + 0.0002,
            -0.03,
            -0.025,
            -0.015,
            BZ[0] - 0.0002,
            BZ[0] + 0.0002,
            BZ[1] - 0.0002,
            BZ[1] + 0.0002,
            SHZ - 0.115,
            SHZ - 0.030,
            SHZ - 0.015,
        ],
        np.arange(ZE, ZE + RE + 0.001, 0.003),
        np.arange(ZE, ZE + 0.0065, 0.001),
    ]
    zs = [z for z in sorted(set(np.round(zs, 4))) if z >= -0.4701]
    rings = []
    for z in zs:
        t, top, yb, y1, y2, k = side(z)
        d = yd(z)
        f = TRAY[2] if TRAY[0] < z < TRAY[1] else d
        xi = 0.1412 - 0.0055 * k
        inb = BZ[0] < z < BZ[1]
        xs = base_x(z) if inb else 0.05
        g = DECK - 0.003 if inb else f
        h = [
            (0, FLOOR),
            (0.142, FLOOR),
            (0.1415, yb),
            (0.1412, y1),
            (xi, y1 + 0.004 * k),
            (xi, y2 - 0.004 * k),
            (0.1412, y2),
            (0.1405, top),
            (0.1375, t - 0.0095),
            (0.130, t - 0.0025),
            (0.122, t),
            (0.101, t),
            (0.097, d),
            (0.091, d),
            (0.090, f),
            (xs + 0.0006, f),
            (xs, g),
            (0, g),
        ]
        rings.append([(x, y, z) for x, y in h] + [(-x, y, z) for x, y in h[-2:0:-1]])
    hm = [BLK, ALC, LL, LL, ALC, LL, LL, LL, ALC, ALC, ALC, ALC, CF, CF, CF, CF, CF]
    sm = hm + hm[::-1]
    loft('', ALC, rings, caps=(ALC, BLK), seg_mat=lambda i, j: sm[j])
    # The tunnel continues forward under the dashboard
    loft(
        '',
        BLK,
        [
            [(-0.142, FLOOR, 0.62), (-0.141, 0.50, 0.62), (0.141, 0.50, 0.62), (0.142, FLOOR, 0.62)],
            [(-0.17, FLOOR, 1.28), (-0.165, 0.47, 1.28), (0.165, 0.47, 1.28), (0.17, FLOOR, 1.28)],
        ],
        caps=(BLK, BLK),
    )
    z = np.arange(-0.465, 0.612, 0.005)
    zl = np.arange(-0.02, 0.612, 0.004)
    for s in (1, -1):
        # Red cross stitching where the side rail meets the light-colored leather
        stitches(
            '',
            np.stack([np.full(len(z), s * 0.1398), [yt(q) - 0.0145 for q in z], z], 1),
            (s * 0.85, 0.5, 0),
            pitch=0.0062,
            cross=True,
        )
        # Ambient light strip along the lower edge of the light-colored leather
        tube('', AMB, np.stack([np.full(len(zl), s * 0.1418), [side(q)[2] - 0.0006 for q in zl], zl], 1), 0.0013, 5)
        # A slanted line of red stitching on the lower part of the side
        stitches('', np.stack([np.full(len(z), s * 0.1418), 0.265 + 0.07 * (z + 0.47), z], 1), (s, 0, 0))
    # Armrest pad: stands higher than the side rails, with a crowned top and a step at the front end
    o = round_poly(rect(0.196, 0.532, 0, -0.203), 0.016, 4)
    ys = [0.440, 0.462, 0.4685, 0.4725, 0.4745, 0.4752]
    ins = [0, 0, 0.0012, 0.004, 0.008, 0.013]
    loft('', ALC, [o3(inset(o, a), y) for a, y in zip(ins, ys)], caps=(ALC, ALC))
    az = np.arange(-0.45, 0.045, 0.005)
    for s in (1, -1):
        stitches('', np.stack([np.full(len(az), s * 0.074), np.full(len(az), 0.4752), az], 1), (0, 1, 0))


# ================= Start button =================
# Carbon fiber mound + black base + round button + two-part red flip cover
SC0, SA = V(0, 0.447, 0.304), 0.50  # Start button center, rearward tilt of the button face
# Top of the mound rim (one sloping plane): front end z, ramp tip z, height of the front end above the deck
MZF, MZR, MH = 0.358, 0.150, 0.054


def mound():
    """Matte carbon fiber mound, a faceted solid. A flat-topped rim about 1.5 cm wide runs all the way around in a
    single sloping plane; its inner loop is a hexagon, and flat sloping inner walls lead down to the floor of the
    recess. Large outer slopes drop to the inside of the side rails and, at the front, to the toggle platform; toward
    the rear, two ramps taper to points. The edges get only a small 2.5 mm radius.
    """
    yl = lambda z: DECK + MH * (z - MZR) / (MZF - MZR)
    L = lambda x, z: (x, yl(z), z)
    D = lambda x, z: (x, DECK - 0.0004, z)
    zi = MZF - 0.015
    # Inner edge of the rim (hexagonal recess)
    P = dict(
        I1=L(0.026, zi),
        I2=L(0.041, zi - 0.021),
        I3=L(0.039, zi - 0.081),
        I4=L(0.046, zi - 0.128),
        # Outer edge of the rim
        O1=L(0.034, MZF),
        O2=L(0.057, MZF - 0.031),
        O3=L(0.0545, MZF - 0.100),
        O4=L(0.064, MZF - 0.143),
        T=D(0.053, MZR),  # Tip of the ramp
        # Inner walls down to the recess floor
        J1=D(0.0225, zi - 0.004),
        J2=D(0.036, zi - 0.023),
        J3=D(0.035, zi - 0.081),
        J4=D(0.044, zi - 0.128),
        # Front slope down to the toggle platform
        F1=D(0.037, MZF + 0.027),
        F2=D(0.099, MZF + 0.016),
        # Outer slopes down to the inside of the side rails
        K2=(0.099, yt(0.34) - 0.004, MZF - 0.014),
        K3=(0.099, yt(0.26) - 0.004, MZF - 0.100),
        K4=(0.099, yl(MZF - 0.143) - 0.004, MZF - 0.143),
        K5=D(0.099, MZR),
    )
    faces = [
        ['I1_', 'I1', 'O1', 'O1_'],
        ['I1', 'I2', 'O2', 'O1'],
        ['I2', 'I3', 'O3', 'O2'],
        ['I3', 'I4', 'O4', 'O3'],
        ['I4', 'T', 'O4'],
        ['J1_', 'J1', 'I1', 'I1_'],
        ['J1', 'J2', 'I2', 'I1'],
        ['J2', 'J3', 'I3', 'I2'],
        ['J3', 'J4', 'I4', 'I3'],
        ['J4', 'T', 'I4'],
        ['O1_', 'O1', 'F1', 'F1_'],
        ['O1', 'O2', 'F2', 'F1'],
        ['O2', 'K2', 'F2'],
        ['O2', 'O3', 'K3', 'K2'],
        ['O3', 'O4', 'K4', 'K3'],
        ['O4', 'T', 'K5', 'K4'],
    ]
    P, F = mir(P, faces)
    names = sorted(P)
    idx = {n: i for i, n in enumerate(names)}
    solid('', CF, [P[n] for n in names], [[idx[n] for n in f] for f in F], bevel=0.0025, segs=3, ang=12, hint=(0, 1, 0))


def start():
    a = SA
    Fs = (SC0, np.stack([V(1, 0, 0), V(0, cos(a), -sin(a)), V(0, sin(a), cos(a))], 1))
    mound()
    # Black base: a hexagonal wedge rising from the deck, its top parallel to the button face; at the rear it extends
    # past the flip cover (the part visible below the chin of the red cover in the photos)
    ob = round_poly(
        V(
            [-0.023, 0.034],
            [0.023, 0.034],
            [0.030, 0.018],
            [0.028, -0.026],
            [0.019, -0.038],
            [-0.019, -0.038],
            [-0.028, -0.026],
            [-0.030, 0.018],
        ),
        0.004,
        3,
    )
    prism('', BTN, ob, -0.060, -0.0005, Fs, bevel=0.0022, segs=3)
    # Wider step around the foot of the base
    prism(
        '',
        BLK,
        round_poly(
            V([-0.033, 0.024], [0.033, 0.024], [0.033, -0.036], [0.022, -0.050], [-0.022, -0.050], [-0.033, -0.036]),
            0.004,
            3,
        ),
        -0.060,
        -0.011,
        Fs,
        bevel=0.002,
        segs=2,
    )
    # Gloss black washer of the button housing
    prism('', GLS, round_poly(hexo(0.0215, 0.0215, 0.007, 0.007, 1), 0.004, 3), -0.002, 0.0012, Fs, bevel=0.0008)
    node('btn_start', fpt(Fs, (0, 0.001, 0)), Fs[1])
    B = 'btn_start'
    lathe(B, MET, [(0.0176, 0), (0.0176, 0.0030), (0.0170, 0.0038), (0.0160, 0.0042)], 40)
    lathe(B, GLS, [(0.0156, 0.003), (0.0156, 0.0052), (0.0150, 0.0059), (0.0138, 0.0062)], 40)
    text(B, LIT, 'START', 0.0050, None, y=0.0065, at=(0, 0.0047), bold=0.01)
    text(B, LIT, 'ENGINE', 0.0025, None, y=0.0065)
    text(B, LIT, 'STOP', 0.0050, None, y=0.0065, at=(0, -0.0047), bold=0.01)
    # Flip cover: hinged at the front edge. An extra node in between, turned by 180°, keeps the rest rotation of
    # cover_start itself at zero, and rotation.x = -1.9 then flips the cover up and forward
    hy, hz = 0.0125, 0.0360
    node('start_hinge', fpt(Fs, (0, hy, hz)), Fs[1] @ rot('y', pi))
    node('cover_start', (0, 0, 0), None, 'start_hinge')
    C = 'cover_start'
    cover(C)
    # Hinge lugs fixed to the base
    for s in (1, -1):
        box('', BLK, (s * 0.0125, hy - 0.0075, hz + 0.0025), (0.006, 0.011, 0.007), Fs, bevel=0.0015)
    # Hinge pin
    lathe('', MET, [(0.0016, -0.0165), (0.0016, 0.0165)], 10, sub(Fs, (0, hy - 0.003, hz + 0.0025), rot('z', pi / 2)))


def cover(C):
    """Red flip cover (local coordinates: x sideways, y outward, z = distance from the hinge). The upper part is a
    shield-shaped faceted roof, the lower part a V-shaped chin; they join at both sides around an eye-shaped opening.
    """
    r = 0.0020
    # Outer ring: 6.8 cm wide, 6 cm long; the front edge is wide and flat, the rear narrows to a broad V-shaped chin
    P = dict(
        a=(0.0260, r, 0),
        b=(0.0340, r, 0.0160),
        c=(0.0330, r, 0.0370),
        d=(0.0270, r, 0.0510),
        e=(0.0140, r, 0.0605),
        # Upper part: one large hexagonal roof + the notch between the brows
        p1=(0.0175, 0.0105, 0.0055),
        p2=(0.0262, 0.0105, 0.0175),
        p3=(0.0185, 0.0095, 0.0312),
        n2=(0.0070, 0.0099, 0.0278),
        q=(0.0255, 0.0050, 0.0358),  # Corner of the eye
        # Lower part: nose bridge and both cheeks
        r1=(0.0190, 0.0086, 0.0448),
        t1=(0.0080, 0.0092, 0.0422),
        r2=(0.0090, 0.0060, 0.0578),
    )
    top = [
        ['p1_', 'p1', 'p2', 'p2_'],
        ['p2_', 'p2', 'n2', 'n2_'],
        ['p2', 'p3', 'n2'],
        ['a_', 'a', 'p1', 'p1_'],
        ['a', 'b', 'p2', 'p1'],
        ['b', 'c', 'q', 'p2'],
        ['p2', 'q', 'p3'],
        ['c', 'd', 'r1', 'q'],
        ['t1_', 't1', 'r2', 'r2_'],
        ['t1', 'r1', 'r2'],
        ['r1', 'd', 'e', 'r2'],
        ['r2_', 'r2', 'e', 'e_'],
    ]
    P, F2 = mir(P, top)
    # The eye-shaped opening is asymmetric: pointed on the driver's side, wider on the other (local -x = driver's side)
    P['q_'] = (-0.0282, 0.0050, 0.0368)
    P['q'] = (0.0240, 0.0050, 0.0350)
    P['p3'] = (0.0200, 0.0095, 0.0300)
    v, f = slab(P, F2, -0.0040)
    solid(C, RED, v, f, bevel=0.0011, segs=3, ang=10)
    box(C, BLK, (0, -0.0035, 0.0025), (0.0185, 0.006, 0.0065), bevel=0.0015)  # Hinge barrel that turns with the cover


# ================= Gear selector =================
DM = 'M_int_metal_dark'  # Dark gray satin metal: the hexagonal prism and the two arms


def shifter():
    I = (V(0, 0, 0), I3)
    zc = SHZ
    yb = DECK - 0.003
    # Base plate: gloss black, sunk 3 mm into the deck (the recess is in the tunnel() cross-section), no raised frame
    zz = [BZ[0] + 0.0008, SHZ - 0.115, SHZ - 0.030, SHZ - 0.015, BZ[1] - 0.0008]
    ob = [(base_x(z) - 0.0008, z) for z in zz] + [(-base_x(z) + 0.0008, z) for z in zz[::-1]]
    prism('', GLS, ob, yb - 0.001, yb + 0.0006, I, bottom=False)
    # R: a hexagonal prism standing on the base plate (wide and low), its top face tilted up toward the rear
    bot = V(
        [-0.024, 0.024], [0.024, 0.024], [0.0325, 0.003], [0.0255, -0.021], [-0.0255, -0.021], [-0.0325, 0.003]
    ) + V(0, zc)
    topo = V(
        [-0.0165, 0.0130], [0.0165, 0.0130], [0.0235, -0.001], [0.0170, -0.0155], [-0.0170, -0.0155], [-0.0235, -0.001]
    ) + V(0, zc)
    ty = [0.4745, 0.4745, 0.4678, 0.4605, 0.4605, 0.4678]
    v, f = hull_prism(bot, topo, yb, ty)
    solid('', DM, v, f, bevel=0.0020, segs=3)
    ar = math.atan2(ty[0] - ty[3], 0.0285)
    Fr = frame((0, (ty[0] + ty[3]) / 2, zc - 0.00125), (0, cos(ar), -sin(ar)), (0, 0, 1))
    node('btn_R', Fr[0], Fr[1])
    prism(
        'btn_R',
        BTN,
        round_poly(
            V([-0.0130, 0.0108], [0.0130, 0.0108], [0.0188, 0], [0.0134, -0.0116], [-0.0134, -0.0116], [-0.0188, 0]),
            0.002,
            2,
        ),
        -0.002,
        0.0012,
        bevel=0.0008,
    )
    text('btn_R', LIT, 'R', 0.0125, None, y=0.0015, bold=0.012)
    # Two flat, faceted, blade-shaped arms (1.6 cm wide, 0.7 cm thick): they slant outward, rearward and down from both
    # sides of the prism, with one crease in the middle, and their ends run into the base plate at an angle
    for s in (1, -1):
        v, f = blade(
            [
                (0.0200, 0.4630, zc + 0.003, 0.0140, 0.0070, 0.50),
                (0.0405, 0.4590, zc - 0.046, 0.0160, 0.0070, 0.58),
                (0.0400, 0.4330, zc - 0.110, 0.0160, 0.0070, 0.30),
            ],
            s,
        )
        solid('', DM, v, f, bevel=0.0020, segs=2)
    # P / M side by side under the arch
    for n, x in (('btn_P', 0.0170), ('btn_M', -0.0170)):
        node(n, (x, yb + 0.0006, zc - 0.074))
        prism(
            n,
            BTN,
            round_poly(V([-0.0128, 0.0150], [0.0128, 0.0150], [0.0128, -0.0150], [-0.0128, -0.0150]), 0.003, 3),
            -0.001,
            0.0050,
            bevel=0.0014,
            segs=3,
        )
        text(n, LIT, n[-1], 0.0120, None, y=0.0053, bold=0.012)


# ================= Toggle switches =================
# One group each at the front left and front right of the mound
def toggles():
    def hoop(F, x):  # Gloss black arched guard (like a small roll bar)
        v, f = [], []
        pts = [
            (-0.0150, -0.002),
            (-0.0128, 0.0200),
            (-0.0040, 0.0285),
            (0.0075, 0.0260),
            (0.0138, 0.0150),
            (0.0150, -0.002),
        ]
        w, th = 0.0050, 0.0047
        m = len(pts)
        for i, (z, y) in enumerate(pts):
            a, b = pts[max(i - 1, 0)], pts[min(i + 1, m - 1)]
            t = unit(V(b[0] - a[0], b[1] - a[1]))
            nn = V(-t[1], t[0]) * (th / 2) / max(0.6, abs(np.dot(unit(V(b[0] - z, b[1] - y)) if i < m - 1 else t, t)))
            v += [
                (x - w / 2, y - nn[1], z - nn[0]),
                (x + w / 2, y - nn[1], z - nn[0]),
                (x + w / 2, y + nn[1], z + nn[0]),
                (x - w / 2, y + nn[1], z + nn[0]),
            ]
        for i in range(m - 1):
            f += [[4 * i + k, 4 * i + (k + 1) % 4, 4 * i + 4 + (k + 1) % 4, 4 * i + 4 + k] for k in range(4)]
        solid('', GLS, v, f + [[0, 1, 2, 3], [4 * m - 1, 4 * m - 2, 4 * m - 3, 4 * m - 4]], F, bevel=0.0013, segs=2)

    def lever(par, mat, F=None):  # Short toggle: narrow at the root, wide at the head, tilted up toward the rear
        # About 40% thicker than the previous version
        bot = V([-0.0060, 0.0058], [0.0060, 0.0058], [0.0060, -0.0058], [-0.0060, -0.0058])
        top = V([-0.0074, 0.0074], [0.0074, 0.0074], [0.0076, -0.0080], [-0.0076, -0.0080])
        # Large bevel = teardrop-shaped head
        v, f = hull_prism(bot, top, -0.002, [0.0200, 0.0200, 0.0172, 0.0172])
        solid(par, mat, v, f, F, bevel=0.0034, segs=3)

    def icon(par, kind, F):
        if kind == 'hazard':
            stroke(par, LIT, [(0, 0.0038), (0.0042, -0.0030), (-0.0042, -0.0030)], 0.0010, F, closed=True)
            stroke(par, LIT, [(0, 0.0012), (0.0017, -0.0015), (-0.0017, -0.0015)], 0.0007, F, closed=True)
        elif kind == 'wing':
            stroke(par, LIT, [(-0.0048, 0.0022), (0.0048, 0.0022)], 0.0013, F)
            stroke(par, LIT, [(-0.0028, 0.0022), (-0.0028, -0.0026)], 0.0008, F)
            stroke(par, LIT, [(0.0028, 0.0022), (0.0028, -0.0026)], 0.0008, F)
            stroke(par, LIT, [(-0.0048, -0.0030), (0.0048, -0.0030)], 0.0007, F)
        elif kind == 'ambient':
            flat(par, LIT, ring2d(0.0017, 10), F)
            for k in range(8):
                stroke(
                    par,
                    LIT,
                    [
                        (0.0026 * cos(k * pi / 4), 0.0026 * sin(k * pi / 4)),
                        (0.0044 * cos(k * pi / 4), 0.0044 * sin(k * pi / 4)),
                    ],
                    0.0007,
                    F,
                )
        elif kind == 'lock':
            stroke(
                par,
                LIT,
                [(-0.003, 0.0005), (0.003, 0.0005), (0.003, -0.0036), (-0.003, -0.0036)],
                0.0008,
                F,
                closed=True,
            )
            stroke(
                par,
                LIT,
                [
                    (-0.0018, 0.0005),
                    (-0.0018, 0.0026),
                    (-0.0008, 0.0038),
                    (0.0008, 0.0038),
                    (0.0018, 0.0026),
                    (0.0018, 0.0005),
                ],
                0.0008,
                F,
            )
        elif kind == 'lift':
            stroke(par, LIT, [(-0.0042, -0.003), (0.0042, -0.003)], 0.0008, F)
            stroke(par, LIT, [(-0.0025, 0.0005), (0, 0.0034), (0.0025, 0.0005)], 0.0008, F)
            stroke(par, LIT, [(0, 0.0034), (0, -0.0018)], 0.0008, F)
        else:
            stroke(par, LIT, [(-0.0036, 0), (0.0036, 0)], 0.0009, F)

    # K: scale factor for the whole group
    tilt = 0.32
    Rt = np.stack([V(1, 0, 0), V(0, cos(tilt), -sin(tilt)), V(0, sin(tilt), cos(tilt))], 1)
    K = 1.2
    for sgn, names in ((1, ('lift', 'btn_hazard', 'park')), (-1, ('btn_wing', 'lock', 'btn_ambient'))):
        # One frame per group: local x runs along the row (crosswise, right at the foot of the mound's front slope)
        Gr = rot('y', 0.0)
        G = (V(sgn * 0.0555, DECK, 0.4085), Gr * K)
        prism('', GLS, round_poly(rect(0.074, 0.030), 0.005, 3), -0.001, 0.0030, G, bevel=0.0012)
        for x in (-0.0305, -0.0102, 0.0102, 0.0305):
            hoop(G, x)
        for k, n in enumerate(names):
            o = fpt(G, ((k - 1) * 0.0204, 0.003, -0.001))
            R = Gr @ Rt
            isbtn = n.startswith('btn_')
            par = n if isbtn else ''
            if isbtn:
                node(n, o, R)
            F = (V(0, 0, 0), I3 * K) if isbtn else (o, R * K)
            lever(par, RED if n == 'btn_hazard' else GLS, F)
            icon(par, n.replace('btn_', ''), sub(F, (0, 0.01872, -0.0003), rot('x', -0.180)))


# ================= Storage tray =================
def tray():
    I = (V(0, 0, 0), I3)
    z0, z1, yf = TRAY
    ym = yf + 0.0022
    # Rubber non-slip mat
    prism(
        '',
        BTN,
        round_poly(rect(0.176, z1 - z0 - 0.034, 0, (z0 + z1) / 2 - 0.013), 0.007, 3),
        yf - 0.001,
        ym,
        I,
        bevel=0.0008,
    )
    # Mat texture: every edge of the honeycomb keeps only a raised bar in its middle, and the three bars stop short of
    # the point where they would meet = separate, broken Y shapes
    a = 0.0086
    bl, bw = a * 0.56, 0.0013
    hw = 0.176 / 2 - 0.005
    zc = (z0 + z1) / 2 - 0.013
    hz = (z1 - z0 - 0.034) / 2 - 0.005
    seen = set()
    for r in range(-12, 13):
        for c in range(-14, 15):
            cx, cz = c * a * math.sqrt(3) + (r % 2) * a * math.sqrt(3) / 2, r * a * 1.5
            for k in range(6):
                p0 = V(cx + a * cos(pi / 6 + k * pi / 3), cz + a * sin(pi / 6 + k * pi / 3))
                p1 = V(cx + a * cos(pi / 6 + (k + 1) * pi / 3), cz + a * sin(pi / 6 + (k + 1) * pi / 3))
                m = (p0 + p1) / 2
                key = (round(m[0] * 2e4), round(m[1] * 2e4))
                if key in seen or abs(m[0]) > hw or abs(m[1]) > hz:
                    continue
                seen.add(key)
                t = unit(p1 - p0)
                nn = V(-t[1], t[0])
                prism(
                    '',
                    BTN,
                    [m + V(0, zc) + t * bl / 2 * e + nn * bw / 2 * g for e, g in ((1, 1), (1, -1), (-1, -1), (-1, 1))],
                    ym - 0.0002,
                    ym + 0.0009,
                    I,
                    bottom=False,
                )
    # Front wall: a carbon fiber ramp with a slanted strip of brushed metal set into it and two USB-C ports
    sec = [
        (z1 + 0.003, yf - 0.001),
        (z1 - 0.030, yf - 0.001),
        (z1 - 0.028, yf + 0.006),
        (z1 - 0.016, yf + 0.028),
        (z1 - 0.0035, yf + 0.064),
        (z1 + 0.003, yf + 0.066),
    ]
    loft('', CF, [[(x, y, z) for z, y in sec] for x in (-0.0895, 0.0895)], caps=(CF, CF))
    d = unit(V(0.0125, 0.036))
    Fu = frame((0, yf + 0.046, z1 - 0.0098), (0, d[0], -d[1]), (0, 1, 0))
    prism('', MET, round_poly(rect(0.150, 0.026), 0.004, 3), -0.003, 0.0016, Fu, bevel=0.0008)
    for u in (-0.010, 0.022):
        p = round_poly(rect(0.0098, 0.0038, -u, 0), 0.0018, 3)
        prism('', BLK, inset(p, -0.0012), 0.0010, 0.0019, Fu)
        prism('', GLS, inset(p, 0.0005), 0.0010, 0.0021, Fu)
    Fi = sub(Fu, (-0.045, 0.0016, 0))
    stroke('', BTN, [(-0.005, 0), (0.004, 0)], 0.0007, Fi)
    flat('', BTN, ring2d(0.0012, 8) + V(-0.0055, 0), Fi)
    flat('', BTN, [(0.004, 0.0014), (0.0066, 0), (0.004, -0.0014)], Fi)
    stroke('', BTN, [(-0.002, 0), (0, 0.0022), (0.002, 0.0022)], 0.0006, Fi)
    stroke('', BTN, [(-0.0005, 0), (0.0015, -0.0022), (0.003, -0.0022)], 0.0006, Fi)


def console():
    start()
    shifter()
    toggles()
    tray()
