"""Engine cover and engine bay (from the roof's rear edge at z≈-0.65 to the front edge of the rear deck lid at z≈-2.05):
carbon fiber cover panels and vents on both sides, the center opening and its well walls, the cover panel with cross
slots behind the engine, the rear window. Called by build() in rear.py.
Edges shared with other files are read-only: rear roof corner ROOF_CORNER, red line CREST / CR_END (lines.py). The
engine itself is in details/engine.py.
The points were measured in photo 45 (from high up, diagonally behind) by casting view rays onto the "red line surface",
then their heights were checked against triangulation with photo 38 (the vents are 1–2 cm higher than the red line, the
frame of the opening is about 2 cm lower).
"""

from lines import *
from kit import *

# ============================== Parameters (m; left half only, x>0) ==============================
DECK_FRONT = (0, 0.950, -2.10)
# Front outer corner of the rear deck lid's paint, same as DECK_IN in rear.py (read-only; change both together)
DECK_IN_ = (0.243, 0.905, -1.992)
# z of the red line stations (station 0 = rear roof corner, last station = CR_END; these two are not in the list)
EC_ZS = (-0.76, -1.0, -1.25, -1.50, -1.72, -1.95)
# Width of the gloss black border inboard of the red line; farther in, the carbon fiber cover panel begins
EC_TOP = 0.045
# Half-width of the cover panel's inner edge along z (= side of the opening; behind it, the boundary with the rear cover
# panel): wide at the front, narrow at the rear
RIM_X = [(-0.668, 0.300), (-0.72, 0.300), (-1.30, 0.225), (-1.42, 0.205), (-2.03, 0.180)]
# Height of the inner edge along z (about 2 cm below the red line at the opening, gradually level with the front edge of
# the rear deck lid toward the rear)
RIM_Y = [(-0.668, 1.114), (-0.76, 1.085), (-1.0, 1.046), (-1.25, 1.010), (-1.45, 0.984), (-1.72, 0.960), (-2.03, 0.940)]
# Opening: front edge, start of the honeycomb mesh, start of the rear corner, rear edge, half-width of its straight
# part, how far down the well walls go, frame thickness, mesh band height
OPEN = dict(z0=-0.668, zmesh=-1.0, zc=-1.42, z1=-1.48, xc=0.130, floor=0.78, rim=0.018, mesh=0.085)
# 3 slanted rectangular vents per side: center z, front-to-back length, start/end fraction of the panel width, lead of
# the outer end over the inner end, lift of the front edge, ramp length, fraction covered by the visor, depth
VENT = dict(
    zc=(-0.74, -0.925, -1.11), length=0.080, a=0.15, b=0.85, skew=0.08, lift=0.020, ramp=0.05, over=0.35, depth=0.06
)
HEX = dict(z=-1.38, u=0.60, r=0.028)  # Small hexagonal hole behind the vents
# Cross slots behind the engine: rows[1] = station of the rear deck lid's front edge (used by rear.py), slot count,
# half-width, front-to-back range, border width, drop at each step's front edge
STEPS = dict(rows=(4, 6), n=3, x=0.125, z=(-1.53, -1.87), edge=0.012, drop=0.028)
# Small opening outboard of the cross slots (x, z)
SLOT2 = [(0.165, -1.70), (0.215, -1.72), (0.215, -1.775), (0.165, -1.755)]
# Crest line of the hump ahead of the rear deck lid: midpoint, inner, on the inner edge, outer (heights from the sight
# lines in photo 23: less than 1 cm below the one to the lid's highest point)
HUMP = [(0, 0.957, -2.0), (0.07, 0.966, -1.995), (0.18, 0.966, -1.99), (0.27, 0.952, -1.955)]
# Front edge of the rear deck lid: midpoint, inner edge point. Photo 23 shows only a thin sliver of the silver lid, so
# this edge has to sit far back and high up
DECK_EDGE = dict(c=(0, 0.950, -2.05), e=(0.18, 0.940, -2.03))


def _tab(tb, z):
    return float(np.interp(-z, [-q[0] for q in tb], [q[1] for q in tb]))


def _E(z):
    return A((_tab(RIM_X, z), _tab(RIM_Y, z), z))


def ec_lines():
    """Lengthwise lines of the engine cover (8 stations each): c centerline, e inner edge of the cover panel, t inner
    edge of the gloss black border, cr red line. At station STEPS['rows'][1], c and e are the front edge of the rear
    deck lid
    """
    cs = row(S(*CREST), 80)
    zs = A(EC_ZS)
    mid = np.stack([np.interp(-zs, -cs[:, 2], cs[:, k]) for k in range(3)], 1)
    cr_ = np.vstack([[ROOF_CORNER], mid, [CR_END]])
    zs = cr_[:, 2].copy()
    e = np.array([_E(z) for z in zs])
    e[0] = _E(OPEN['z0'])
    c = e * (0, 1, 1) + (0, 0.004, 0)
    t = cr_ + (-EC_TOP, -0.006, 0)
    c[0] = (0, 1.118, -0.67)
    t[0] = lerp(e[0], ROOF_CORNER, 0.85)
    k = STEPS['rows'][1]
    c[k] = DECK_EDGE['c']
    e[k] = DECK_EDGE['e']
    c[-1] = DECK_FRONT
    e[-1] = (0.18, 0.945, -2.06)
    t[-1] = A(CR_END) + (-0.045, -0.006, 0)
    return c, e, t, cr_


def engine_cover():
    """Red line and the gloss black border inboard of it; the carbon fiber cover panels are made in build_cover()"""
    c, e, t, cr_ = ec_lines()
    ti = t + (-0.010, -0.004, 0)
    return dict(mat='M_gloss', group='body', sym=True, patches=[dict(G=[ti, t, cr_], cr=[1])])


def build_cover():
    """Carbon fiber cover panels on both sides (with vents), well walls and honeycomb mesh of the center opening, cover
    panel with cross slots behind the engine, bay lining, rear window
    """
    c, e, t, cr_ = ec_lines()
    k6 = STEPS['rows'][1]
    O = OPEN
    V = VENT
    tz = -t[: k6 + 1, 2]

    # Outer edge of the cover panel: tucked slightly under the gloss black border
    def T(z):
        return A((np.interp(-z, tz, t[: k6 + 1, 0]) + 0.012, np.interp(-z, tz, t[: k6 + 1, 1]) - 0.003, z))

    # Point on the cover panel: u=0 inner edge, 1 outer edge; sk = how far the outer end is shifted forward
    def P(z, u, sk=0.0):
        zz = min(z + sk * u, O['z0'])
        return lerp(_E(zz), T(zz), u)

    up = A((0, 1, 0))
    solid = []
    inner = []
    hood = []
    a, b = V['a'], V['b']
    sk = V['skew']
    U = (0, a, b, 1)
    # ---- Side cover panels, front part ----
    # Three slanted rectangular vents. The front edge of each vent lifts into a small visor (from behind the car you can
    # see into the vents, from the front they look like two rows of black humps); inside is a black box
    ln = [(O['z0'], 0.0)]
    for zc in V['zc']:
        zf = zc - sk * 0.5 + V['length'] / 2
        ln += [(zf, sk), (zf - V['length'], sk)]
    ln.append((-1.25, 0.0))
    for i in range(len(ln) - 1):
        (z0, s0), (z1, s1) = ln[i], ln[i + 1]
        for j in range(3):
            if i % 2 == 1 and j == 1:
                continue  # This cell is a vent
            solid.append([P(z0, U[j], s0), P(z1, U[j], s1), P(z1, U[j + 1], s1), P(z0, U[j + 1], s0)])
        if i % 2 == 1:
            # Four corners of the vent: front inner, front outer, rear outer, rear inner
            pa, pb, pc, pd = P(z0, a, s0), P(z0, b, s0), P(z1, b, s1), P(z1, a, s1)
            nn = np.cross(pd - pa, pb - pa)
            nn /= np.linalg.norm(nn)
            nn = nn if nn[1] > 0 else -nn
            dn = -nn * V['depth']
            cen = (pa + pb + pc + pd) / 4 + dn / 2
            for f_ in (
                [pa, pb, pb + dn, pa + dn],
                [pb, pc, pc + dn, pb + dn],
                [pc, pd, pd + dn, pc + dn],
                [pd, pa, pa + dn, pd + dn],
                [pa + dn, pb + dn, pc + dn, pd + dn],
            ):
                # All vent walls face inward
                fn = np.cross(f_[1] - f_[0], f_[2] - f_[0])
                inner.append(f_ if fn @ (cen - f_[0]) > 0 else f_[::-1])
            h = nn * V['lift']
            r0, r1 = P(z0 + V['ramp'], a, s0), P(z0 + V['ramp'], b, s0)
            ma, mb = lerp(pa, pd, V['over']), lerp(pb, pc, V['over'])
            hood += [
                [r0, r1, pb + h, pa + h],
                [pa + h, pb + h, mb + h, ma + h],
                [r0, pa + h, pa],
                [pa, pa + h, ma + h, ma],
                [r1, pb, pb + h],
                [pb, mb, mb + h, pb + h],
            ]
    # ---- Side cover panels, rear part: all the way to the front edge of the rear deck lid ----
    zs2 = [-1.25, -1.30, O['zc'], O['z1'], STEPS['z'][0], -1.72, STEPS['z'][1]]
    for z0, z1 in zip(zs2[:-1], zs2[1:]):
        solid.append([P(z0, 0), P(z1, 0), P(z1, 1), P(z0, 1)])
    # Hump just ahead of the rear deck lid's front edge (photo 23: seen from high up in front of the car, the black hump
    # hides all but a thin sliver of the silver lid; lower in the middle, higher at the sides)
    R0, R1, Rg, Rm = [A(q) for q in HUMP]
    tk = t[k6] + (0.012, -0.003, 0)
    di = A(DECK_IN_) - (0, 0.002, 0)
    solid += [[P(zs2[-1], 0), Rg, Rm, P(zs2[-1], 1)], [Rg, e[k6], di, Rm], [Rm, di, tk, P(zs2[-1], 1)]]
    hc = P(HEX['z'], HEX['u']) + (0, 0.0015, 0)
    hx = [hc + HEX['r'] * A((np.cos(q), 0, np.sin(q) * 1.25)) for q in np.linspace(0, 2 * np.pi, 7)[:-1]]
    # ---- Cover panel behind the engine ----
    # From the rear edge of the opening to the front edge of the rear deck lid, with three stepped cross slots in the
    # middle
    st = STEPS
    xs = st['x']
    zA, zB = st['z']
    Y = lambda z: _tab(RIM_Y, z)
    C0 = lambda z: A((0, Y(z) + 0.004, z))
    X_ = lambda x, z: A((x, Y(z) + 0.004 * (1 - x / 0.2), z))
    q0, q1, q2 = C0(O['z1']), X_(O['xc'], O['z1']), _E(O['zc'])
    rear = [
        [q0, q1, X_(xs, zA), C0(zA)],
        [q1, q2, _E(O['z1']), _E(zA), X_(xs, zA)],
        [X_(xs, zA), _E(zA), _E(-1.72), X_(xs, -1.72)],
        [X_(xs, -1.72), _E(-1.72), _E(zB), X_(xs, zB)],
        [C0(zB), X_(xs, zB), R1, R0],
        [X_(xs, zB), _E(zB), Rg, R1],
        [R0, R1, lerp(c[k6], e[k6], R1[0] / e[k6][0]), c[k6]],
        [R1, Rg, e[k6], lerp(c[k6], e[k6], R1[0] / e[k6][0])],
    ]
    ed = st['edge']
    m = st['n']
    tread = []
    riser = []
    dr = A((0, st['drop'], 0))
    for k in range(m):
        z0 = lerp(zA, zB, k / m)
        z1 = lerp(zA, zB, (k + 1) / m) + ed
        i0, o0, i1, o1 = C0(z0), X_(xs - ed, z0), C0(z1), X_(xs - ed, z1)
        # Outer border, crossbar behind each step
        rear += [
            [X_(xs - ed, z0), X_(xs, z0), X_(xs, z1 - ed), X_(xs - ed, z1 - ed)],
            [C0(z1), X_(xs - ed, z1), X_(xs - ed, z1 - ed), C0(z1 - ed)],
        ]
        # Slot floor: sunken at the front edge, back at panel level at the rear edge
        tread.append([i0 - dr, o0 - dr, o1, i1])
        riser += [[i0, o0, o0 - dr, i0 - dr], [o0, o1, o0 - dr]]  # Black rear-facing riser, outer triangle
    s2 = [X_(x, z) + (0, 0.0015, 0) for x, z in SLOT2]
    poly('ec_panel', 'M_carbon', solid + rear + tread, nrm=(0, 1, 0))
    poly('ec_hood', 'M_carbon', hood, nrm=None)
    poly('louver_box', 'M_black', inner + riser, nrm=None)
    poly('ec_hole', 'M_mesh', [hx, s2], nrm=(0, 1, 0))
    # ---- Well walls of the opening ----
    # A carbon fiber frame around the top, upright honeycomb mesh along the rear half and the rear corners, everything
    # else black
    W = [q0, q1, q2, _E(-1.30), _E(O['zmesh']), _E(-0.72), _E(O['z0'])]
    fl = O['floor']
    rim = []
    mesh = []
    wall = []
    for i in range(len(W) - 1):
        p0, p1 = W[i], W[i + 1]
        d1 = up * O['rim']
        d2 = up * (O['rim'] + O['mesh'])
        lo = lambda p_: A((p_[0], fl, p_[2]))
        rim.append([p0, p1, p1 - d1, p0 - d1])
        (mesh if 1 <= i <= 3 else wall).append([p0 - d1, p1 - d1, p1 - d2, p0 - d2])
        wall.append([p0 - d2, p1 - d2, lo(p1), lo(p0)])
    poly('well_rim', 'M_carbon', rim, nrm=(-1, 0, 1))
    poly('well_mesh_s', 'M_honeycomb', mesh, nrm=(-1, 0, 1))
    poly('well_wall', 'M_black', wall, nrm=(-1, 0, 1))
    a_, b_ = W[-1], W[-1] * (-1, 1, 1)
    hy = a_[1] - 0.16
    back = lambda p_, y: A((p_[0], y, p_[2] - (a_[1] - y) * 0.12))
    # The upper half of the front wall is the dark glass of the rear window (visible under the rear wing in photo 30),
    # the lower half is black
    poly('well_win', 'M_glass_tint', [[a_, b_, back(b_, hy), back(a_, hy)]], nrm=(0, 0, -1), mirror=False)
    poly(
        'well_win_b',
        'M_black',
        [[q_ + A((0, 0, 0.012)) for q_ in (a_, b_, back(b_, hy), back(a_, hy))]],
        nrm=(0, 0, -1),
        mirror=False,
    )
    poly(
        'well_front',
        'M_black',
        [[back(a_, hy), back(b_, hy), back(b_, fl), back(a_, fl)]],
        nrm=(0, 0, -1),
        mirror=False,
    )
    # ---------------- Black engine bay lining, rear window ----------------
    # Four corners of the rear window glass
    WIN = [(-0.52, 0.86, -0.60), (0.52, 0.86, -0.60), (0.50, 1.06, -0.68), (-0.50, 1.06, -0.68)]
    poly('rear_window', 'M_glass_tint', [WIN], nrm=(0, 0, -1), mirror=False)
    # The front wall of the bay sits right behind the glass (no gap may show when looking back from the cabin) and
    # continues down to the bay floor; the rear wall reaches up to the underside of the rear cover panel
    poly(
        'bay',
        'M_black',
        [
            [(-0.62, 0.86, -0.615), (0.62, 0.86, -0.615), (0.62, 1.115, -0.70), (-0.62, 1.115, -0.70)],
            [(-0.62, 0.50, -0.615), (0.62, 0.50, -0.615), (0.62, 0.86, -0.615), (-0.62, 0.86, -0.615)],
            [(-0.62, 0.50, -0.615), (0.62, 0.50, -0.615), (0.62, 0.50, -2.0), (-0.62, 0.50, -2.0)],
            [(-0.62, 0.50, -2.0), (0.62, 0.50, -2.0), (0.62, 0.88, -2.0), (-0.62, 0.88, -2.0)],
            [(-0.40, 0.88, -2.0), (0.40, 0.88, -2.0), (0.18, 0.932, -2.0), (-0.18, 0.932, -2.0)],
        ],
        mirror=False,
    )
    for s_ in (1, -1):
        poly(
            f'bay_s{s_}',
            'M_black',
            [
                [
                    (s_ * 0.62, 0.50, -0.615),
                    (s_ * 0.62, 0.50, -2.0),
                    (s_ * 0.62, 0.90, -2.0),
                    (s_ * 0.62, 1.115, -0.70),
                    (s_ * 0.62, 0.86, -0.615),
                ]
            ],
            mirror=False,
        )


BAY_DOUBLE = ['bay', 'bay_s', 'ec_hood', 'louver_box']  # Thin sheets that need both sides
