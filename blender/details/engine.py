"""The engine (only what shows through the engine cover opening) → node engine in details.glb. Called by details.py."""

from mathutils import Vector
import common as C
from geo import *
from project import planar

# ---- Engine ----
# Colors from photo 11: black crinkle-finish covers, silver script lettering and thin ribs. Positions were measured
# along the view rays of photo 45
ENG_Y = 0.868  # Height of the top of the intake covers (more than 10 cm below the frame of the opening)
ENG_Z = (-0.645, -1.245)  # Front and rear of the covers (the front end reaches under the rear edge of the roof)
ENG_X = 0.116  # Center x of the cover on one side
ENG_W = 0.100  # Half-width of the cover on one side: the two banks together fill the opening
# Script lettering: center z, capital letter height, length of the thin ribs at both ends
SCRIPT = dict(z=-0.905, h=0.046, rib=0.105)

# Script letters (one continuous stroke): x right, y up, lowercase height 0.5, capital height 1; every letter starts and
# ends on the baseline; the last item of each tuple is the letter width
_CUR = {
    'L': (
        [
            (0.30, 0.78),
            (0.20, 0.98),
            (0.08, 0.88),
            (0.20, 0.55),
            (0.26, 0.22),
            (0.14, 0.03),
            (0.02, 0.10),
            (0.14, 0.16),
            (0.40, 0.03),
            (0.62, 0.02),
        ],
        0.66,
    ),
    'a': (
        [
            (0, 0.02),
            (0.34, 0.44),
            (0.20, 0.50),
            (0.07, 0.32),
            (0.10, 0.07),
            (0.22, 0.03),
            (0.35, 0.28),
            (0.38, 0.47),
            (0.38, 0.10),
            (0.48, 0.02),
        ],
        0.48,
    ),
    'm': (
        [
            (0, 0.02),
            (0.05, 0.46),
            (0.07, 0.02),
            (0.11, 0.38),
            (0.20, 0.50),
            (0.26, 0.38),
            (0.26, 0.02),
            (0.30, 0.38),
            (0.39, 0.50),
            (0.45, 0.38),
            (0.45, 0.08),
            (0.54, 0.02),
        ],
        0.54,
    ),
    'b': (
        [
            (0, 0.02),
            (0.10, 0.60),
            (0.15, 0.98),
            (0.07, 0.90),
            (0.06, 0.12),
            (0.14, 0.02),
            (0.27, 0.10),
            (0.30, 0.34),
            (0.20, 0.47),
            (0.10, 0.36),
            (0.24, 0.30),
            (0.40, 0.02),
        ],
        0.40,
    ),
    'o': (
        [
            (0, 0.02),
            (0.18, 0.47),
            (0.07, 0.40),
            (0.05, 0.12),
            (0.14, 0.02),
            (0.26, 0.10),
            (0.28, 0.36),
            (0.18, 0.47),
            (0.30, 0.34),
            (0.40, 0.02),
        ],
        0.40,
    ),
    'r': ([(0, 0.02), (0.07, 0.50), (0.13, 0.42), (0.27, 0.47), (0.27, 0.10), (0.37, 0.02)], 0.37),
    'g': (
        [
            (0, 0.02),
            (0.31, 0.44),
            (0.18, 0.50),
            (0.06, 0.32),
            (0.10, 0.07),
            (0.21, 0.03),
            (0.33, 0.28),
            (0.36, 0.47),
            (0.35, -0.30),
            (0.24, -0.46),
            (0.14, -0.34),
            (0.30, -0.06),
            (0.47, 0.02),
        ],
        0.47,
    ),
    'h': (
        [
            (0, 0.02),
            (0.10, 0.60),
            (0.15, 0.98),
            (0.07, 0.90),
            (0.06, 0.02),
            (0.10, 0.35),
            (0.21, 0.50),
            (0.28, 0.38),
            (0.28, 0.08),
            (0.38, 0.02),
        ],
        0.38,
    ),
    'i': ([(0, 0.02), (0.08, 0.47), (0.08, 0.08), (0.18, 0.02)], 0.18),
    'n': (
        [(0, 0.02), (0.05, 0.46), (0.07, 0.02), (0.11, 0.38), (0.21, 0.50), (0.27, 0.38), (0.27, 0.08), (0.36, 0.02)],
        0.36,
    ),
}


def script_paths(s, slant=0.32):
    """A line of joined-up script lettering → [lists of stroke points] (the first is the connected main stroke, the rest
    are the dots on the i), plus the total width. Unit: capital letter height = 1.
    """
    main = []
    dots = []
    u = 0.0
    for ch in s:
        pts, w = _CUR[ch]
        main += [(u + x, y) for x, y in pts]
        if ch == 'i':
            dots.append([(u + 0.085, 0.66), (u + 0.10, 0.74)])
        u += w
    for _ in range(2):  # Cut the corners twice to turn the polyline into a smooth curve
        q = [main[0]]
        for a, b in zip(main[:-1], main[1:]):
            q += [
                (a[0] * 0.75 + b[0] * 0.25, a[1] * 0.75 + b[1] * 0.25),
                (a[0] * 0.25 + b[0] * 0.75, a[1] * 0.25 + b[1] * 0.75),
            ]
        main = q + [main[-1]]
    sl = lambda P: [(x + slant * y - u / 2, y - 0.32) for x, y in P]
    return [sl(main)] + [sl(d) for d in dots], u


# ---- Engine: only the part visible from above through the opening ----
def build_engine():
    # zf: a position near the front of the opening that the roof does not hide
    b = Builder()
    Y = ENG_Y
    z0, z1 = ENG_Z
    zc = (z0 + z1) / 2
    W = ENG_W
    zf = -0.80
    # Top of the engine block underneath, blocks the view through. All parts must stay at z < -.58: any further forward
    # and they pass through the cabin's rear bulkhead
    b.add(*box((0, Y - 0.135, -1.06), (0.86, 0.05, 0.92), 'M_black'))
    # Floor of the V-shaped valley in the middle
    b.add(*box((0, Y - 0.075, zc), (0.05, 0.05, abs(z1 - z0) - 0.04), 'M_black'))
    # Top cover of the gearbox behind the intake covers
    b.add(*box((0, Y - 0.10, z1 - 0.13), (0.40, 0.06, 0.20), 'M_engine'))
    for sx in (1, -1):
        x0 = sx * ENG_X
        # Intake covers (black crinkle finish): slightly crowned on top, inner side sloping to the V-shaped valley, both
        # ends narrower and lower
        sec = [
            (-1, -0.11),
            (-1, -0.030),
            (-0.80, -0.006),
            (-0.30, 0),
            (0.30, 0),
            (0.80, -0.006),
            (1, -0.030),
            (1, -0.11),
        ]
        st = [(z0, -0.035, 0.84), (z0 - 0.035, 0, 1), (z1 + 0.06, 0, 1), (z1 + 0.02, -0.012, 0.94), (z1, -0.045, 0.80)]
        b.add(
            *loft(
                [[Vector((x0 + x * W * w, Y + (y + dy if y > -0.05 else y), z)) for x, y in sec] for z, dy, w in st],
                default='M_engine',
            )
        )
        # Lamborghini script on the covers: the tops of the letters point outward, to be read from the opposite side of
        # the car (photo 11); three thin ribs at each end, offset upward at one end and downward at the other
        U, Vd = (0, 0, sx), (sx, 0, 0)
        pl = planar((x0, Y, SCRIPT['z']), U, Vd, (0, 1, 0))
        h = SCRIPT['h']
        paths, wd = script_paths('Lamborghini')
        for i, pts in enumerate(paths):
            v, f = stroke_solid([(x * h, y * h) for x, y in pts], h * (0.075 if i == 0 else 0.10), pl, 0.0016, 0.001)
            b.add(v, f, 'M_chrome', fixed=True)
        for end in (-1, 1):
            for k in range(3):
                c = pl(end * (wd * h / 2 + 0.012 + SCRIPT['rib'] / 2), end * (0.004 + k * 0.011), 0.001)
                b.add(*box(c, (0.0035, 0.003, SCRIPT['rib']), 'M_chrome'))
        # Row of recesses on the inner side of the covers (the row of black holes below the lettering in photo 11)
        for k in range(4):
            b.add(
                *box((x0 - sx * W * 0.93, Y - 0.02, lerp(zf - 0.02, z1 + 0.12, k / 3)), (0.012, 0.012, 0.07), 'M_black')
            )
        # Bolts along the edges of the covers
        for zz in (zf, zc - 0.08, z1 + 0.07):
            for xx in (-0.9 * W, 0.9 * W):
                b.add(*tube([(x0 + xx, Y - 0.022, zz), (x0 + xx, Y - 0.008, zz)], 0.006, 6, 'M_metal'))
        # Silver intake pipes at both ends + hose clamps + black hoses (bending away outward and down)
        for ze, dz in ((z0, 1), (z1, -1)):
            # The front end is very close to the cabin's rear bulkhead: shorter pipes that turn sideways along it
            k = 1 if dz < 0 else 0.30
            r = 1 if dz < 0 else 0.85
            b.add(
                *tube(
                    [(x0, Y - 0.058, ze - dz * 0.02), (x0 + sx * 0.02, Y - 0.06, ze + dz * 0.075 * k)],
                    0.040 * r,
                    14,
                    'M_metal',
                )
            )
            if dz < 0:
                b.add(
                    *tube(
                        [(x0 + sx * 0.012, Y - 0.059, ze + dz * 0.034), (x0 + sx * 0.016, Y - 0.06, ze + dz * 0.046)],
                        0.043,
                        14,
                        'M_chrome',
                    )
                )
            b.add(
                *tube(
                    bezier(
                        (x0 + sx * 0.02, Y - 0.06, ze + dz * 0.07 * k),
                        (x0 + sx * 0.05, Y - 0.065, ze + dz * 0.17 * k * 0.6),
                        (x0 + sx * 0.19, Y - 0.14, ze + dz * 0.19 * k * 0.5),
                        6,
                    ),
                    0.041 * r,
                    12,
                    'M_black',
                )
            )
        # Fuel rails in the valley
        b.add(*tube([(sx * 0.012, Y - 0.043, z0 - 0.04), (sx * 0.012, Y - 0.043, z1 + 0.04)], 0.006, 8, 'M_metal'))
        for k in range(6):
            zz = lerp(z0 - 0.06, z1 + 0.06, k / 5)
            b.add(*tube([(sx * 0.012, Y - 0.05, zz), (sx * 0.012, Y - 0.036, zz)], 0.009, 8, 'M_chrome'))
        # Outboard of the covers: valve cover tops + ignition coils + exhaust manifolds (glimpsed through the side
        # cooling vents and at the edge of the opening)
        b.add(
            *box(
                (sx * 0.30, Y - 0.105, zc),
                (0.13, 0.04, abs(z1 - z0) + 0.02),
                'M_engine',
                ax=[(1, -sx * 0.35, 0), (sx * 0.35, 1, 0), (0, 0, 1)],
            )
        )
        for k in range(6):
            zz = lerp(z0 - 0.07, z1 + 0.07, k / 5)
            b.add(*tube([(sx * 0.285, Y - 0.095, zz), (sx * 0.293, Y - 0.070, zz)], 0.016, 8, 'M_black'))
            b.add(
                *tube(
                    bezier((sx * 0.34, Y - 0.13, zz), (sx * 0.41, Y - 0.11, zz), (sx * 0.43, Y - 0.20, zz - 0.03), 5),
                    0.019,
                    8,
                    'M_exhaust',
                )
            )
        b.add(*tube([(sx * 0.43, Y - 0.20, z0 - 0.06), (sx * 0.43, Y - 0.20, z1 - 0.02)], 0.028, 10, 'M_exhaust'))
        # Filler caps below the cooling vents (faintly visible through them)
        for zz, mt, hh in ((-0.76, 'M_metal', 0.168), (-0.945, 'M_chrome', 0.145)):
            b.add(*tube([(sx * 0.385, Y + 0.10, zz), (sx * 0.385, Y + hh, zz)], 0.026, 12, mt))
        # Slanted carbon fiber brace at the front corner of the opening (photo 11, upper left)
        p0, p1 = Vector((sx * 0.285, Y + 0.05, zf + 0.10)), Vector((sx * 0.225, Y + 0.01, zf - 0.16))
        d = (p1 - p0).normalized()
        b.add(
            *box(
                (p0 + p1) / 2,
                (0.034, 0.014, (p1 - p0).length),
                'M_carbon',
                ax=[d.cross(Vector((0, 1, 0))), d.cross(Vector((0, 1, 0))).cross(d), d],
            )
        )
    # V12 nameplate at the rear end: tilted carbon fiber plate + raised letters + a red line
    c = Vector((0, Y - 0.035, z1 - 0.03))
    N = Vector((0, 0.8, -0.6)).normalized()
    U = Vector((-1, 0, 0))
    Vd = N.cross(U)
    b.add(*box(c - N * 0.004, (0.085, 0.05, 0.008), 'M_carbon', ax=[U, Vd, N]))
    pl = planar(c, U, Vd, N)
    v, f = text_solid('V12', 0.022, pl, 0.0015, 0.0005, stroke=0.17, slant=0.2)
    b.add(v, f, 'M_chrome', fixed=True)
    b.add(*box(pl(0, -0.018, 0.0006), (0.06, 0.0025, 0.0012), 'M_accent', ax=[U, Vd, N]))
    o = (0, Y, zc)
    e = C.empty('engine', o)
    b.build('engine_mesh', e, o, angle=35)
    return e
