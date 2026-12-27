"""Steering wheel, buttons, knobs, paddle shifters, steering column shroud. Called by blender/dash.py; the entry point
is steering().
All dimensions are real meters (measured in photos b37 / 50 after solving their cameras, see solve37.py). kit multiplies
the geometry under steering_wheel by SW_SCALE again, so every local frame here derives from F0 (its rotation matrix is
pre-divided by SW_SCALE) and the two cancel out.
Steering wheel local coordinates: x = the driver's left, y = steering column axis toward the driver, z = up within the
plane of the wheel.
"""

from params import *

S = SW_SCALE
F0 = (np.zeros(3), I3 / S)


def at(o, R=None, F=F0):
    return sub(F, o, R)


ACC = 'M_int_accent'
# Radius of the rim centerline, distance from the wheel center to the centerline of the flat bottom
RC, FLAT = 0.170, 0.153
# Material boundary angles (from 12 o'clock): upper carbon fiber / Alcantara grip / lower corner carbon fiber / flat
# bottom Alcantara
A_TOP, A_GRIP, A_LOW, A_FLAT = 45.0, 130.0, 158.0, 180.0
# Positions of the four knobs on the wheel face (x, z)
KNOB = dict(ev=(0.085, 0.032), drive=(-0.085, -0.016), blk_l=(0.081, -0.016), blk_r=(-0.084, 0.035))
KRED, KBLK = 'M_knob_red', 'M_int_metal_dark'  # Knobs: dark red metal / dark metal


def yface(x):
    """Height of the front face of the horizontal spokes: high at the airbag cover, low at the rim (a slope)"""
    return float(np.interp(abs(x), [0.040, 0.075, 0.100, 0.122, 0.136], [0.0110, 0.0085, 0.0058, 0.0035, 0.0020]))


TILT = 0.113  # Angle of that slope (rad); the knobs and button islands lean outward slightly with it


def on_face(x, z, dy=0.0, spin=0.0):
    """Frame on the sloped face of a horizontal spoke: origin at (x, slope height + dy, z), y axis leaning outward; spin
    adds a further rotation within the face
    """
    sg = 1 if x > 0 else -1
    return at((x, yface(x) + dy, z), rot('z', -sg * TILT) @ rot('y', spin))


# ================= Rim =================
def rim_path(n=360):
    """Rim centerline: circle + flat bottom (rounded transition); returns (x, z), from 12 o'clock toward +x"""
    ph = np.linspace(0, 2 * pi, 1440, endpoint=False)
    x, z = RC * np.sin(ph), RC * np.cos(ph)
    k = 120.0
    z = -FLAT + np.log1p(np.exp(k * (z + FLAT))) / k
    return resample(np.stack([x, z], 1), n, True)


def adiff(a, b):
    return (a - b + pi) % (2 * pi) - pi


def rim_sec(ang, off=0.0, n=28):
    """Grip cross-section (radial offset outward, axial). ang = angle from 12 o'clock (degrees).
    Section angle a: 0 = outward, π/2 = toward the driver, π = toward the center, 3π/2 = back.
    """
    grip = float(sstep(A_TOP - 4, A_TOP + 10, ang) * sstep(A_GRIP + 4, A_GRIP - 8, ang))
    low = float(sstep(A_GRIP - 6, A_GRIP + 6, ang))
    # Diameter about 2.9 cm at the top, 3.3 at the grip, 3.0 at the bottom; squarish grip section with distinct edges
    A = 0.0145 + 0.0007 * grip - 0.0007 * low
    Bx = 0.0155 + 0.0025 * grip - 0.0005 * low
    p = 2.5 + 0.8 * grip + 0.9 * float(sstep(A_GRIP - 3, A_GRIP + 5, ang) * sstep(A_LOW + 5, A_LOW - 3, ang))
    thumb = math.exp(-(((ang - 65) / 10.5) ** 2))
    palm = math.exp(-(((ang - 92) / 17) ** 2))
    out = []
    for a in np.linspace(0, 2 * pi, n, endpoint=False):
        c, s = cos(a), sin(a)
        r = 1 / ((abs(c) / A) ** p + (abs(s) / Bx) ** p) ** (1 / p)
        # Thumb bulge: toward the center, slightly to the front
        r += 0.0048 * thumb * math.exp(-((adiff(a, 2.45) / 0.62) ** 2))
        r -= (
            0.0014 * math.exp(-(((ang - 76) / 4.5) ** 2)) * math.exp(-((adiff(a, 2.2) / 0.8) ** 2))
        )  # Groove below the bulge
        r += 0.0006 * palm * math.exp(-((adiff(a, 0.6) / 1.0) ** 2))  # Palm rest at 3/9 o'clock, the thickest point
        # Finger grooves on the back
        r -= (
            0.0022
            * grip
            * (0.5 + 0.5 * cos(2 * pi * (ang - 84) / 11.5))
            * math.exp(-((adiff(a, 4.35) / 0.55) ** 2))
            * float(sstep(66, 74, ang) * sstep(126, 118, ang))
        )
        out.append(((r + off) * c, (r + off) * s))
    return out


def rim():
    P = rim_path()
    n = len(P)
    ds = np.linalg.norm(P[1] - P[0])

    def pt(u):
        i = int(math.floor(u)) % n
        f = u - math.floor(u)
        p = lerp(P[i], P[(i + 1) % n], f)
        tg = unit(P[(i + 1) % n] - P[i - 1] if f < 1e-9 else P[(i + 1) % n] - P[i])
        nr = V(tg[1], -tg[0])
        nr *= np.sign(np.dot(nr, p)) or 1
        return p, nr, float(np.degrees(abs(math.atan2(p[0], p[1]))))

    def ring(u, off):
        p, nr, ang = pt(u)
        return [(p[0] + d * nr[0], y, p[1] + d * nr[1]) for d, y in rim_sec(ang, off)]

    def zone(i):
        a = pt(i)[2]
        return (
            (ACC if a < 2.3 else CF, 0.0)
            if a < A_TOP
            else (ALC, 0.0013)
            if a < A_GRIP
            else (CF, 0.0012)
            if a < A_LOW
            else (ALC, 0.0008)
        )

    rings, mats = [], []
    d = 0.0003 / ds
    for i in range(n):
        m, o = zone(i)
        m2, o2 = zone((i + 1) % n)
        rings.append(ring(i, o))
        if o == o2:
            mats.append(m if m == m2 or m == ACC else m2)
        else:  # Between carbon fiber and Alcantara: a thin black gap of 0.6 mm, with the Alcantara side one step higher
            # The higher side (Alcantara) gets a rounded, wrapped shoulder, so no upright edge catches the light
            u = i + 0.5
            g = min(o, o2) - 0.0008
            e1, e2 = (0.0016 / ds if o > o2 else 0), (0.0016 / ds if o2 > o else 0)
            rings += [ring(u - d - e1, o), ring(u - d, g), ring(u + d, g), ring(u + d + e2, o2)]
            mats += [m, m if e1 else BLK, BLK, m2 if e2 else BLK, m2]
    loft(W, mats, rings, loop=True, F=F0)
    # Red stitching on the inside of the grips: along the inner circumference from 2 to 4 o'clock (on both sides)
    for sg in (1, -1):
        pts, nrm = [], []
        for u in np.arange(52, 127.01, 1.0):
            uu = u / 360 * n if sg > 0 else n - u / 360 * n
            r = np.array(ring(uu, 0.0013))
            c = r.mean(0)
            q = r[13]
            pts.append(q)
            nrm.append(unit(q - c))
        pts, nrm = np.array(pts), np.array(nrm)
        stitches(W, pts + nrm * 0.0002, nrm, pitch=0.0052, L=0.0034, w=0.0011, h=0.0007, F=F0)


# ================= Hub, horizontal spokes, V-shaped fork =================
def rrect(w, h, r, cx=0, cz=0, segs=3):
    return round_poly(rect(w, h, cx, cz), r, segs)


def spokes():
    lathe(W, BLK, [(0.032, -0.066), (0.034, -0.050), (0.058, -0.034), (0.060, -0.022)], 28, F0)  # Hub mount at the back
    hub = round_poly(
        V(
            [-0.052, 0.056],
            [0.052, 0.056],
            [0.071, 0.036],
            [0.064, -0.032],
            [0.034, -0.072],
            [-0.034, -0.072],
            [-0.064, -0.032],
            [-0.071, 0.036],
        ),
        0.012,
        3,
    )
    prism(W, BLK, hub, -0.030, 0.0075, F0, bevel=0.003)
    for s in (1, -1):
        # Horizontal spoke: a series of rounded cross-sections growing out from behind the airbag cover. The front face
        # slopes (higher inside, lower outside); near the rim the spoke narrows, then widens into a "neck" that blends
        # into the grip
        st = [
            (0.040, 0.042, -0.044, -0.030),
            (0.075, 0.042, -0.044, -0.030),
            (0.100, 0.039, -0.042, -0.028),
            (0.122, 0.033, -0.039, -0.025),
            (0.136, 0.029, -0.037, -0.022),
            (0.146, 0.031, -0.039, -0.020),
            (0.152, 0.037, -0.045, -0.017),
            (0.160, 0.042, -0.052, -0.014),
        ]
        xs = [q[0] for q in st]
        dense = np.linspace(xs[0], xs[-1], 22)
        rings = []
        for x in dense:
            zt, zb, yb = [float(np.interp(x, xs, [q[k] for q in st])) for k in (1, 2, 3)]
            yf = yface(x) + 0.006 * float(sstep(0.136, 0.158, x))
            o = round_poly(
                V([yb, zb], [yf - 0.004, zb], [yf, zb + 0.006], [yf, zt - 0.006], [yf - 0.004, zt], [yb, zt]),
                [0.006, 0.003, 0.004, 0.004, 0.003, 0.006],
                2,
            )
            rings.append([(s * x, q[0], q[1]) for q in o])
        loft(W, [BLK if x < 0.134 else ALC for x in dense[:-1]], rings, caps=(BLK, ALC), F=F0)
        # One slim leg of the V-shaped fork (a rounded slanted bar about 1.8 cm wide, carbon fiber); the side facing the
        # opening has a polished metal edge
        path = cr(
            [
                V(s * 0.062, -0.014, -0.040),
                V(s * 0.054, -0.013, -0.074),
                V(s * 0.043, -0.012, -0.104),
                V(s * 0.031, -0.011, -0.130),
            ],
            5,
        )
        sweep(W, CF, path, (1, 0, 0), round_poly(rect(0.018, 0.020), 0.0065, 3), F=F0)
        sweep(W, MET, path + V(-s * 0.0080, 0.0008, 0), (1, 0, 0), round_poly(rect(0.0034, 0.0180), 0.0012, 1), F=F0)
    # Raised bases for the knobs (standing up from the sloped spoke face)
    for (x, z), r in ((KNOB['ev'], 0.0128), (KNOB['drive'], 0.0128), (KNOB['blk_l'], 0.0102), (KNOB['blk_r'], 0.0102)):
        lathe(W, BLK, [(r + 0.004, -0.030), (r + 0.003, -0.003), (r, 0.0012)], 28, on_face(x, z))
    # At the bottom, only a small piece of carbon fiber carries the tricolor stripe; a short neck below it joins the
    # flat bottom. The space between the two legs is a large opening
    prism(
        W,
        CF,
        round_poly(
            V([-0.041, -0.120], [0.041, -0.120], [0.036, -0.139], [-0.036, -0.139]), [0.005, 0.005, 0.004, 0.004], 3
        ),
        -0.021,
        -0.001,
        F0,
        bevel=0.002,
    )
    prism(
        W,
        ALC,
        round_poly(V([-0.031, -0.132], [0.031, -0.132], [0.036, -0.150], [-0.036, -0.150]), 0.003, 2),
        -0.019,
        -0.003,
        F0,
        bevel=0.002,
    )
    for x, m in ((0.0122, GREEN), (0, LIT), (-0.0122, ACC)):
        box(W, m, (x, -0.0004, -0.1326), (0.0112, 0.0014, 0.0034), F0)


# ================= Airbag cover =================
def bar(par, mat, a, b, w, y0, y1, F):
    a, b = V(*a), V(*b)
    t = unit(b - a)
    nn = V(-t[1], t[0]) * w / 2
    prism(par, mat, [a + nn, b + nn, b - nn, a - nn], y0, y1, F)


def airbag():
    ab = match(
        round_poly(
            V(
                [-0.047, 0.053],
                [0.047, 0.053],
                [0.066, 0.034],
                [0.058, -0.028],
                [0.030, -0.066],
                [-0.030, -0.066],
                [-0.058, -0.028],
                [-0.066, 0.034],
            ),
            0.012,
            4,
        ),
        72,
    )
    c = V(0, -0.004)
    prof = [
        (1.0, 0.0060),
        (1.0, 0.0105),
        (0.992, 0.0140),
        (0.972, 0.0168),
        (0.945, 0.0186),
        (0.905, 0.0199),
        (0.882, 0.0200),
        (0.868, 0.0191),
        (0.854, 0.0201),
        (0.80, 0.0210),
        (0.62, 0.0224),
        (0.40, 0.0233),
        (0.18, 0.0238),
    ]

    def R(sc, y):  # The lower end is thicker and hangs down: it bulges more toward the bottom
        q = c + (ab - c) * sc
        return o3(q, y + (0.0035 * sstep(-0.020, -0.066, q[:, 1]) if y > 0.011 else 0))

    loft(W, LTH, [R(sc, y) for sc, y in prof], caps=(LTH, LTH), F=F0)
    # Edge trim strip
    sp = c + (ab - c) * 1.012
    tube(W, LTH, o3(sp, 0.0068), 0.0021, 8, closed=True, F=F0)
    # Topstitching (sunk into a shallow groove)
    st = R(0.868, 0.0193)
    st = np.vstack([st, st[:1]])
    stitches(W, st, (0, 1, 0), mat=BTN, pitch=0.0042, L=0.0029, w=0.0009, h=0.0007, F=F0)
    # Badge: shield-shaped, thick gold border + recessed gloss black field + gold Y-shaped line (no bull)
    Fb = at((0, 0.0226, -0.004))
    sh = round_poly(
        V([-0.0165, 0.0195], [0, 0.0218], [0.0165, 0.0195], [0.0170, -0.004], [0, -0.0225], [-0.0170, -0.004]), 0.003, 2
    )
    loft(
        W,
        'M_badge',
        [
            o3(inset(sh, -0.0006), 0),
            o3(sh, 0.0019),
            o3(inset(sh, 0.0006), 0.0024),
            o3(inset(sh, 0.0018), 0.0024),
            o3(inset(sh, 0.0024), 0.0012),
        ],
        caps=('M_badge', GLS),
        F=Fb,
    )
    for a, b in (
        ((-0.0098, 0.0118), (0, 0.0140)),
        ((0, 0.0140), (0.0098, 0.0118)),
        ((-0.0066, 0.0052), (0, -0.0026)),
        ((0.0066, 0.0052), (0, -0.0026)),
        ((0, -0.0020), (0, -0.0128)),
    ):
        bar(W, 'M_badge', a, b, 0.0019, 0.0010, 0.0020, Fb)
    # Small icon (person + airbag) and the AIRBAG lettering
    Fi = at((0, 0.0243, -0.0395))
    stroke(W, GLS, ring2d(0.0017, 12) + V(-0.0012, 0.0004), 0.0005, Fi, closed=True)
    flat(W, GLS, ngon(0.0007, 8) + V(0.0016, 0.0016), Fi)
    stroke(W, GLS, [(0.0016, 0.0006), (0.0020, -0.0012), (0.0004, -0.0018)], 0.0006, Fi)
    text(W, GLS, 'AIRBAG', 0.0032, at((0, 0.0244, -0.0485)), y=0.0002, spacing=1.25)


# ================= Button islands =================
def key(F, o2, h=0.0018, y0=0.0006):
    """One button: gap all around, beveled top edge, slightly concave face. Returns the frame at the face center."""
    o = np.asarray(o2, float)
    c = o.mean(0)
    loft(
        W,
        BTN,
        [
            o3(o, y0),
            o3(o, y0 + h - 0.0005),
            o3(inset(o, 0.0005), y0 + h),
            o3(c + (inset(o, 0.0005) - c) * 0.55, y0 + h - 0.0004),
        ],
        caps=(BTN, BTN),
        F=F,
    )
    return sub(F, (c[0], y0 + h - 0.0003, c[1]))


def chev(d, x0, x1, tip, hz):
    return round_poly(
        [(d * x0, hz), (d * x1, hz), (d * tip, 0), (d * x1, -hz), (d * x0, -hz), (d * (x0 + 0.0034), 0)], 0.0009, 2
    )


def arrow(F, d, k=0.72):  # d=1 points to the viewer's right
    flat(
        W,
        LIT,
        np.array(
            [
                (d * 0.0040, 0),
                (d * 0.0008, 0.0027),
                (d * 0.0008, 0.0010),
                (-d * 0.0032, 0.0010),
                (-d * 0.0032, -0.0010),
                (d * 0.0008, -0.0010),
                (d * 0.0008, -0.0027),
            ]
        )
        * k,
        F,
    )


def lamp(F, wavy=False):  # Light icon: D-shaped lamp + three beams (slanted for the fog light)
    stroke(
        W,
        LIT,
        np.array([(0.0008, 0.0022), (0.0030, 0.0015), (0.0038, 0), (0.0030, -0.0015), (0.0008, -0.0022)]),
        0.0006,
        F,
        closed=True,
    )
    for q in (-0.0015, 0, 0.0015):
        stroke(W, LIT, [(-0.0040, q - (0.0008 if wavy else 0)), (-0.0008, q)], 0.0005, F)


def island(m, cx, cz, icons):
    """Blade-shaped button island: a long horizontal arrow shape whose outer end narrows to a point, tilted by 15° as a
    whole and lying on the sloped spoke face. m = 1 is the left island, -1 the right; local +x*m points outward. From
    top to bottom: one small button / outer button + hexagonal button + inner button / two small buttons. icons = the
    functions that draw the icon on each button (in the order top, outer, middle, inner, lower inner, lower outer).
    """
    F = on_face(cx, cz, 0.0006, m * 0.26)
    X = lambda pts: np.asarray(pts, float) * V(m, 1)
    o = round_poly(
        X(
            [
                (-0.0245, 0.0150),
                (0.0110, 0.0150),
                (0.0265, 0.0015),
                (0.0140, -0.0150),
                (-0.0225, -0.0150),
                (-0.0265, -0.0015),
            ]
        ),
        [0.003, 0.003, 0.0012, 0.003, 0.003, 0.003],
        3,
    )
    # Thin bright metal edge + gloss black base
    prism(W, MET, o, -0.0035, 0.0004, F, bevel=0.0004)
    prism(W, GLS, inset(o, 0.0008), -0.002, 0.0007, F, bevel=0.0003)
    h0 = V(-0.0035, 0.0012)
    keys = [
        # Top: small button
        round_poly(X([(-0.0200, 0.0132), (-0.0030, 0.0132), (-0.0012, 0.0090), (-0.0212, 0.0090)]), 0.0010, 2),
        chev(m, 0.0040, 0.0160, 0.0192, 0.0060) + h0 * V(m, 1),  # Outer button
        round_poly(ngon(0.0056, 6), 0.0009, 2) + h0 * V(m, 1),  # Hexagonal button
        chev(-m, 0.0040, 0.0138, 0.0166, 0.0060) + h0 * V(m, 1),  # Inner button
        # Lower inner
        round_poly(X([(-0.0200, -0.0066), (-0.0045, -0.0066), (-0.0045, -0.0130), (-0.0188, -0.0130)]), 0.0010, 2),
        round_poly(X([(-0.0025, -0.0066), (0.0150, -0.0066), (0.0108, -0.0130), (-0.0025, -0.0130)]), 0.0010, 2),
    ]  # Lower outer
    for k, (o2, ic) in enumerate(zip(keys, icons)):
        Fk = key(F, o2, h=0.0023 if k == 2 else 0.0018)
        if ic:
            ic(Fk)


def islands():
    def wiper(F):
        for q in (-0.0028, 0, 0.0028):
            stroke(W, LIT, [(q - 0.0008, -0.0013), (q + 0.0008, 0.0013)], 0.0006, F)

    def voice(F):
        stroke(W, LIT, [(-0.0022, -0.0010), (-0.0008, 0.0012), (0.0008, -0.0012), (0.0022, 0.0010)], 0.0006, F)

    def hexi(F):
        stroke(W, LIT, ngon(0.0026, 6), 0.0006, F, closed=True)
        flat(W, LIT, ngon(0.0009, 6), F)

    def wash(F):
        stroke(W, LIT, [(-0.0024, -0.0012), (-0.0012, 0.0011), (0.0012, 0.0011), (0.0024, -0.0012)], 0.0006, F)
        stroke(W, LIT, [(0, -0.0018), (0.0014, 0.0012)], 0.0006, F)

    def menu(F):
        for q in (-0.0016, 0, 0.0016):
            stroke(W, LIT, [(-0.0022, q), (0.0022, q)], 0.0006, F)

    # Left island: small wiper button / ← hexagonal OFF → / high beam + fog light
    island(
        1,
        0.1185,
        -0.004,
        [
            wiper,
            lambda F: arrow(sub(F, (0.0006, 0, 0)), -1),
            lambda F: text(W, LIT, 'OFF', 0.0027, F, y=0.0002),
            lambda F: arrow(sub(F, (-0.0006, 0, 0)), 1),
            lamp,
            lambda F: lamp(F, True),
        ],
    )
    # Right island: small voice button / three buttons in a row / VIEW + small round button (all of them on the island,
    # none reaching into the spoke)
    island(
        -1,
        -0.1185,
        0.007,
        [
            voice,
            menu,
            hexi,
            wash,
            lambda F: text(W, LIT, 'VIEW', 0.0025, F, y=0.0002),
            lambda F: stroke(W, LIT, ring2d(0.0019, 12), 0.0006, F, closed=True),
        ],
    )


# ================= Knobs =================
def gear(par, mat, r, y0, y1, F, lobes=12, depth=0.17, n=120, ch=0.0012):
    """Knurled knob body: 12 deep grooves, like a small gear; beveled top and bottom edges"""

    def ring(rr, y, k=1.0):
        out = []
        for i in range(n):
            a = 2 * pi * i / n
            ph = adiff(a * lobes, 0)
            g = math.exp(-((ph / 0.95) ** 2))
            out.append((rr * (1 - depth * k * g) * cos(a), y, rr * (1 - depth * k * g) * sin(a)))
        return out

    loft(
        par,
        mat,
        [
            ring(r - ch, y0, 0.7),
            ring(r, y0 + ch),
            ring(r, y1 - ch),
            ring(r - ch, y1, 0.7),
            ring(r * 0.80, y1 + 0.0004, 0),
        ],
        caps=(mat, mat),
        F=F,
    )


def knob(par, F, r, h, body, icon):
    lathe(par, BLK, [(r + 0.0024, -0.004), (r + 0.0022, 0.0010), (r + 0.0008, 0.0022)], 32, F)  # Base ring
    lathe(par, MET, [(r * 0.86, 0.0010), (r * 0.86, 0.0030)], 32, F)
    gear(par, body, r, 0.0026, h, F)
    lathe(par, GLS, [(r * 0.78, h - 0.0006), (r * 0.78, h + 0.0006), (r * 0.72, h + 0.0011)], 32, F)
    icon(par, sub(F, (0, h + 0.0011, 0)))


def ic_drive(p, F):
    stroke(p, LIT, ring2d(0.0040, 14, pi * 0.15, pi * 1.85), 0.0010, F)
    flat(p, LIT, ngon(0.0014, 6), F)


def ic_hybrid(p, F):
    stroke(p, LIT, ngon(0.0040, 6, pi / 6), 0.0009, F, closed=True)
    flat(
        p,
        LIT,
        [
            (-0.0010, 0.0026),
            (0.0016, 0.0003),
            (0.0002, 0.0003),
            (0.0010, -0.0026),
            (-0.0016, -0.0003),
            (-0.0002, -0.0003),
        ],
        F,
    )


def ic_ev(p, F):
    text(p, LIT, 'EV', 0.0048, F, y=0.0002, bold=0.012)


def ic_lift(p, F):
    stroke(p, LIT, [(-0.0026, -0.0016), (0, 0.0024), (0.0026, -0.0016)], 0.0009, F)


def knobs():
    """Knobs standing on the sloped spoke face; their axis (the node's local y) leans outward slightly with the slope"""
    # Two red knobs: lower right = drive mode, upper left = hybrid mode
    for nm, key_, ic in (('knob_drive', 'drive', ic_drive), ('knob_ev', 'ev', ic_hybrid)):
        x, z = KNOB[key_]
        F = on_face(x, z)
        node(nm, F[0], F[1] * S, W)
        knob(nm, F0, 0.0108, 0.0155, KRED, ic)
    # Two small black knobs: upper right (EV) and lower left
    for k, ic in (('blk_r', ic_ev), ('blk_l', ic_lift)):
        knob(W, on_face(*KNOB[k]), 0.0084, 0.0118, KBLK, ic)


# ================= Paddle shifters =================
def paddles():
    """Large light gray metal paddle shifters: they extend above and below from behind the horizontal spokes; an outer
    facet turns up toward the driver, and there is a long cutout
    """
    inn = cr(
        V(
            [0.014, 0.106],
            [0.022, 0.078],
            [0.016, 0.048],
            [-0.004, 0.022],
            [-0.006, -0.010],
            [0.004, -0.040],
            [0.018, -0.056],
        ),
        6,
    )
    out = cr(
        V(
            [0.026, 0.112],
            [0.046, 0.090],
            [0.058, 0.060],
            [0.060, 0.030],
            [0.058, -0.005],
            [0.050, -0.036],
            [0.034, -0.058],
        ),
        6,
    )
    inn, out = resample(inn, 28), resample(out, 28)
    K0, K1 = 4, 16
    for nm, s in (('paddle_L', 1), ('paddle_R', -1)):
        node(nm, (s * 0.098, -0.0415, 0.02), None, W)

        # u > 0.56 is the angled facet that turns up toward the driver
        def P(k, u, dy):
            q = lerp(inn[k], out[k], u)
            return (s * q[0], 0.013 * max(0.0, (u - 0.56) / 0.44) + dy, q[1])

        def strip(ks, us):
            loft(
                nm,
                MET,
                [[P(k, u, 0.0016) for u in us] + [P(k, u, -0.0016) for u in us[::-1]] for k in ks],
                caps=(MET, MET),
                F=F0,
            )

        strip(range(0, K0 + 1), (0, 0.3, 0.56, 0.70, 0.80, 1))
        strip(range(K1, len(inn)), (0, 0.3, 0.56, 0.70, 0.80, 1))
        # The middle section splits into two strips with the long cutout between them
        strip(range(K0, K1 + 1), (0, 0.3, 0.56, 0.70))
        strip(range(K0, K1 + 1), (0.80, 1))
        # Arm that connects to the steering column
        box(nm, BLK, (-s * 0.022, -0.004, 0.002), (0.060, 0.010, 0.026), F0, r=0.004)
        Fm = at((s * 0.030, 0.0052, 0.084))
        flat(nm, BLK, [(-0.0035, 0.0006), (0.0035, 0.0006), (0.0035, -0.0006), (-0.0035, -0.0006)], Fm)
        if s < 0:
            flat(nm, BLK, [(-0.0006, 0.0035), (0.0006, 0.0035), (0.0006, -0.0035), (-0.0006, -0.0035)], Fm)


# ================= Steering column shroud and stalks =================
# They do not turn with the wheel, so they are attached to the root node
def column(Rw):
    # No scaling under the root node: sizes here are real meters, the position uses the pre-shift steering wheel center
    Fw = (SW_C, Rw / 1.0)
    loft(
        '',
        LTH,
        [
            o3(round_poly(rect(w, h, 0, -0.006), 0.024, 4), y)
            for y, w, h in (
                (-0.070, 0.084, 0.074),
                (-0.078, 0.100, 0.086),
                (-0.120, 0.112, 0.096),
                (-0.215, 0.136, 0.112),
                (-0.37, 0.156, 0.132),
            )
        ],
        caps=(LTH, LTH),
        F=Fw,
    )
    for s in (1, -1):  # Short stalks with hexagonal ends
        sweep(
            '',
            BLK,
            cr([V(s * 0.050, -0.128, 0.020), V(s * 0.090, -0.122, 0.036), V(s * 0.122, -0.116, 0.046)], 4),
            (0, 1, 0),
            round_poly(rect(0.010, 0.014), 0.003, 2),
            F=Fw,
        )
        Fh = sub(Fw, (s * 0.124, -0.1155, 0.0466), rot('z', -s * pi / 2 + s * 0.30))
        lathe('', GLS, [(0.0090, -0.006), (0.0105, 0), (0.0105, 0.013), (0.0085, 0.017)], 6, Fh)
        lathe('', MET, [(0.0070, 0.017), (0.0070, 0.0185)], 6, Fh)


def steering():
    global W
    t = SW_TILT
    Rw = np.stack([V(1, 0, 0), V(0, sin(t), -cos(t)), V(0, cos(t), sin(t))], 1)
    W = node('steering_wheel', SW_C, Rw)
    rim()
    spokes()
    airbag()
    islands()
    knobs()
    paddles()
    column(Rw)
