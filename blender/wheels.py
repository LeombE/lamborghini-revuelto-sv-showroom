"""The four wheels: tires, forged rims, center locks, carbon-ceramic brake discs, calipers.
Run: python blender/wheels.py   →  assets/wheels.glb
Local coordinates (left wheels): x points outward from the car, y up, z toward the front of the car; the angle θ starts
straight up and increases toward the front: point = (x, r*cosθ, r*sinθ).
Right wheel = left wheel rotated 180° about the vertical axis (the spoke pattern is symmetric, and the sidewall
lettering does not end up mirrored); the calipers are true mirror copies.
"""

import sys, os, math

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, bpy, bmesh
from mathutils import Matrix
from scipy.interpolate import PchipInterpolator
import common as C

# ───────────── Parameters (in meters) ─────────────
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets', 'wheels.glb')
FRONT = dict(
    tag='F',
    center=(0.862, 0.347, 1.3895),
    # Tire radius, half-width
    R=0.347,
    hw=0.1325,
    rim_r=0.254,  # Bead seat radius of a 20-inch rim
    # Outer radius of the rim lip ≈ 0.80 of the tire radius (in the photos, a clearly visible wide gloss black ring)
    rf=0.278,
    dish=0.052,  # Dish depth of the spokes (rim lip step to hub face)
    # Brake disc outer/inner radius
    disc_r=0.207,
    disc_in=0.118,
    # Caliper length factor, position (-1 = behind the wheel center, +1 = ahead of it)
    cal_len=1.0,
    cal_dir=-1,
    grooves=((0.014, 0.0055), (-0.044, 0.0055)),  # Main tread grooves (center x, half-width)
    spec='265/35 ZR20',
)
REAR = dict(
    tag='R',
    center=(0.835, 0.370, -1.3895),
    R=0.370,
    hw=0.1725,
    rim_r=0.2667,
    rf=0.296,
    dish=0.098,
    disc_r=0.207,
    disc_in=0.118,
    cal_len=0.94,
    cal_dir=1,
    grooves=((0.030, 0.0065), (-0.030, 0.0065), (-0.088, 0.005)),
    spec='345/30 ZR21',
)
LIP_IN = 0.012  # How far the outer face of the rim lip is set in from the widest point of the tire
# Seven Y-shaped split spokes: seven large windows + seven fork openings, 14 end points on the rim lip in total
N_SPOKE = 7
SEG = 20  # Circumferential segments per spoke group (rim)
BAR = 0.0180  # Total width of a spoke arm: a narrow flat ridge on the window side, a slope on the fork side
CHAMF = 0.0030  # Bevel along the window edge
SLOPE = 0.0085  # Width of the arm's slope on the fork side
LEDGE = 0.0075  # How far the bottom of the slope is below the front face
# Shape of the large window, measured after rectifying photo 01 (unit = spoke end radius): (across, along the window's
# axis). Window tip → lower waist → shoulder; above the shoulder the two sides run parallel up to the rim lip
WIN_TIP, WIN_LOW, WIN_SH = 0.275, (0.165, 0.435), (0.207, 0.525)
PITCH = 36  # Number of tread pattern pitches
SLIT_W = 0.0036  # Width of the diagonal sipes
SLIT_D = 0.004  # Sipe depth
GROOVE_D = 0.006  # Main groove depth
DISC_X = -0.028  # x of the brake disc center relative to the wheel center
NUT_R = 0.055  # Radius of the center lock nut
NUT_H = 0.040  # How far the nut stands above the hub face
TEXT_RAISE = 0.0014  # Raised height of the sidewall lettering
BIG_TEXT = 'REVUELTO SV'
DRAFT = 0.0030  # How far the spoke side walls taper in (narrower at the back than at the front)
# Bold italic for the sidewall lettering and the raised caliper lettering (OFL)
FONT = '/usr/share/fonts/opentype/inter/Inter-ExtraBoldItalic.otf'
SQUASH = 0.007  # How much the tire is flattened at the contact patch (the wheels do not roll in the showroom)

TAU = 2 * math.pi


def P3(x, r, th):
    return (x, r * math.cos(th), r * math.sin(th))


class Geo:
    """Collects vertices and faces, then builds the mesh in one go at the end"""

    def __init__(self):
        self.v = []
        self.f = []

    def add(self, verts, faces):
        o = len(self.v)
        self.v += list(verts)
        self.f += [tuple(i + o for i in f) for f in faces]

    def lathe(self, prof, n=None, thetas=None, closed=False, mod=None):
        """Revolve prof = [(x, r)...] around the wheel axis. The outer surface is on the right-hand side of the
        direction of travel (viewed with x to the right and r up). r=0 collapses into a pole automatically. mod(i, j, x,
        r) can change the radius
        """
        if thetas is None:
            thetas = [TAU * j / n for j in range(n)]
        n = len(thetas)
        idx = []
        for i, (x, r) in enumerate(prof):
            if r <= 1e-9:
                idx.append([len(self.v)] * n)
                self.v.append((x, 0, 0))
            else:
                row = []
                for j, th in enumerate(thetas):
                    rr = mod(i, j, x, r) if mod else r
                    row.append(len(self.v))
                    self.v.append(P3(x, rr, th))
                idx.append(row)
        m = len(prof)
        for i in range(m if closed else m - 1):
            a, b = idx[i], idx[(i + 1) % m]
            for j in range(n):
                k = (j + 1) % n
                q = [a[j], b[j], b[k], a[k]]
                q = [q[t] for t in range(4) if q[t] != q[t - 1]]
                if len(q) >= 3:
                    self.f.append(tuple(q))
        return idx

    def prism(self, pts, x0, x1, cap0=False):
        """Extrude the polygon pts = [(y, z)...] from x0 to x1; the x1 end is capped (facing +x)"""
        pts = list(pts)
        n = len(pts)
        area = sum((-pts[i][1]) * pts[(i + 1) % n][0] - (-pts[(i + 1) % n][1]) * pts[i][0] for i in range(n))
        if area < 0:
            pts.reverse()
        o = len(self.v)
        self.v += [(x0, a, b) for a, b in pts] + [(x1, a, b) for a, b in pts]
        for i in range(n):
            k = (i + 1) % n
            self.f.append((o + i, o + k, o + n + k, o + n + i))
        self.f.append(tuple(o + n + i for i in range(n)))
        if cap0:
            self.f.append(tuple(o + i for i in reversed(range(n))))

    def loft(self, rings, cap0=False):
        """Loft rings = [(polygon [(y, z)...], x), ...] with increasing x and the same number of points in every ring;
        the last ring is capped (facing +x), cap0 = cap the first ring as well
        """
        pts = rings[0][0]
        n = len(pts)
        area = sum((-pts[i][1]) * pts[(i + 1) % n][0] - (-pts[(i + 1) % n][1]) * pts[i][0] for i in range(n))
        o = len(self.v)
        for q, x in rings:
            self.v += [(x, a, b) for a, b in (list(q) if area > 0 else list(q)[::-1])]
        for a in range(len(rings) - 1):
            for i in range(n):
                k = (i + 1) % n
                self.f.append((o + a * n + i, o + a * n + k, o + (a + 1) * n + k, o + (a + 1) * n + i))
        self.f.append(tuple(o + (len(rings) - 1) * n + i for i in range(n)))
        if cap0:
            self.f.append(tuple(o + i for i in reversed(range(n))))

    def cyl(self, c, axis, r, h, n=12, r2=None):
        """Cylinder / truncated cone: base center c, height h along axis, top capped"""
        ax = np.array(axis, float)
        ax /= np.linalg.norm(ax)
        t = np.cross(ax, (0, 1, 0) if abs(ax[1]) < 0.9 else (1, 0, 0))
        t /= np.linalg.norm(t)
        b = np.cross(ax, t)
        c = np.array(c, float)
        r2 = r if r2 is None else r2
        o = len(self.v)
        for rr, hh in ((r, 0), (r2, h)):
            for j in range(n):
                a = TAU * j / n
                self.v.append(tuple(c + ax * hh + rr * (math.cos(a) * t + math.sin(a) * b)))
        for j in range(n):
            k = (j + 1) % n
            self.f.append((o + j, o + k, o + n + k, o + n + j))
        self.f.append(tuple(o + n + j for j in range(n)))

    def obj(self, name, material, parent, angle=35):
        o = C.mesh(name, self.v, self.f, material, parent)
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=2e-6)
        bm.to_mesh(o.data)
        bm.free()
        if angle:
            C.sharp(o, angle)
        return o


# ───────────── Tire ─────────────
def tire_curve(p):
    """Cross-section curve from the outer sidewall to the edge of the tread (densely sampled). Returns x[], r[], arc
    length s[] and the x where the tread begins
    """
    R, hw = p['R'], p['hw']
    rf = p['rf']
    xr = hw - LIP_IN
    sh = R - rf
    xt = hw - 0.036
    # Bead, rim protector ridge
    ctrl = [
        (xr - 0.0085, rf - 0.0048),
        (xr - 0.0065, rf - 0.003),
        (xr - 0.0035, rf + 0.0025),
        (xr - 0.001, rf + 0.009),
        # Sidewall bulge
        (xr + 0.0025, rf + 0.016),
        (hw - 0.0012, rf + 0.36 * sh),
        (hw, rf + 0.52 * sh),
        (hw - 0.0035, rf + 0.74 * sh),
        (hw - 0.012, R - 0.0135),
        (hw - 0.024, R - 0.0062),
        (xt, R - 0.0036),
    ]  # Tire shoulder
    c = np.array(ctrl)
    t = np.r_[0, np.cumsum(np.hypot(*np.diff(c, axis=0).T))]
    tt = np.linspace(0, t[-1], 1500)
    x = PchipInterpolator(t, c[:, 0])(tt)
    r = PchipInterpolator(t, c[:, 1])(tt)
    s = np.r_[0, np.cumsum(np.hypot(np.diff(x), np.diff(r)))]
    return x, r, s, xt


def text_geo(body, height, depth, italic=0.0, widen=1.0, res=6):
    """Build raised lettering with FONT, or Blender's built-in font if that file is missing; returns (vertices [(s, h,
    e)], faces). s runs along the baseline,
    centered; h goes from 0 to height; e is the raised height
    """
    cu = bpy.data.curves.new('txt', 'FONT')
    cu.body = body
    cu.size = 1
    cu.extrude = 0.05
    cu.resolution_u = res
    cu.align_x = 'CENTER'
    cu.space_character = 1.04
    if os.path.exists(FONT):
        cu.font = bpy.data.fonts.load(FONT, check_existing=True)
    ob = bpy.data.objects.new('txt', cu)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.update()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.normal.z < -0.5], context='FACES')  # The back is never visible
    ys = [v.co.y for v in bm.verts]
    y0, y1 = min(ys), max(ys)
    k = height / (y1 - y0)
    for i in range(1, 5):  # Cut across the height a few times so the text follows the curved sidewall
        bmesh.ops.bisect_plane(
            bm,
            geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
            plane_co=(0, y0 + (y1 - y0) * i / 5, 0),
            plane_no=(0, 1, 0),
        )
    bm.verts.index_update()
    v = [
        ((q.co.x * widen + italic * (q.co.y - y0)) * k, (q.co.y - y0) * k, depth if q.co.z > 0 else 0.0)
        for q in bm.verts
    ]
    f = [tuple(q.index for q in face.verts) for face in bm.faces]
    bm.free()
    bpy.data.objects.remove(ob)
    bpy.data.curves.remove(cu)
    bpy.data.meshes.remove(me)
    return v, f


def build_tire(p, parent):
    R = p['R']
    rf = p['rf']
    sh = R - rf
    cx, cr, cs, xt = tire_curve(p)
    s_of_r = lambda r: float(np.interp(r, cr, cs))
    side_x = lambda r: float(np.interp(r, cr, cx))
    # Sidewall rings: one above and one below the lettering band, plus one at the shoulder
    ribs = [rf + 0.125 * sh, rf + 0.845 * sh, rf + 0.90 * sh]

    def rib(r):
        return sum(0.0008 * float(np.clip((0.0019 - abs(r - rc)) / 0.0009, 0, 1)) for rc in ribs)

    ss = set(np.round(np.arange(0, cs[-1] - 0.002, 0.0066), 5))
    for rc in ribs:
        ss |= {round(s_of_r(rc + d), 5) for d in (-0.0019, -0.001, 0.001, 0.0019)}
    ss = sorted(ss)
    ss = [a for i, a in enumerate(ss) if i == 0 or a - ss[i - 1] > 0.0006]
    out_rows = [
        (float(np.interp(s, cs, cx)) + rib(float(np.interp(s, cs, cr))), float(np.interp(s, cs, cr)), 0.0) for s in ss
    ]
    in_rows = [
        (-float(np.interp(s, cs, cx)), float(np.interp(s, cs, cr)), 0.0) for s in np.arange(0, cs[-1] - 0.004, 0.018)
    ][::-1]
    # Tread: keys = (x, whether it is a groove floor); each row = (x, r, 0)
    crown = lambda x: R - 0.0036 * (x / xt) ** 2
    xa, xb = xt, xt - 0.046  # Outer sipe band
    ia, ib = -xt, -xt + 0.036  # Inner sipe band
    keys = [(xa, 0), (xb, 0), (ib, 0), (ia, 0)]
    for c, gw in p['grooves']:
        keys += [(c + gw, 0), (c + gw - 0.0012, 1), (c - gw + 0.0012, 1), (c - gw, 0)]
    keys.sort(key=lambda k: -k[0])
    tread = []
    for i, (x, g) in enumerate(keys):
        tread.append((x, crown(x) - (GROOVE_D if g else 0), 0.0))
        if i + 1 < len(keys) and not (g and keys[i + 1][1]):
            gap = x - keys[i + 1][0]
            n = int(gap / 0.013)
            for k in range(1, n + 1):
                xx = x - gap * k / (n + 1)
                tread.append((xx, crown(xx), 0.0))
    rows = out_rows + tread + in_rows
    # The diagonal sipes are made by "shearing": each row as a whole is rotated by a small angle, so a sipe is simply
    # one fixed column
    d1 = 0.013 / R

    def shear(x):
        if x >= xa or x <= ia:
            return 0.0
        if x >= xb:
            return d1 * (xa - x) / (xa - xb)
        if x <= ib:
            return d1 * (x - ia) / (ib - ia)
        return d1

    w = SLIT_W / R
    pit = TAU / PITCH
    g = (pit - w) / 2
    th = [k * pit + o for k in range(PITCH) for o in (0, w, w + g)]
    NC = len(th)
    G = Geo()
    top = [[len(G.v) + j for j in range(NC)] for _ in rows]
    for i, (x, r, _) in enumerate(rows):
        top[i] = [len(G.v) + j for j in range(NC)]
        G.v += [P3(x, r, t + shear(x)) for t in th]

    def is_slit(i, j):
        if j % 3 or i < 0 or i + 1 >= len(rows):
            return False
        x0, x1 = rows[i][0], rows[i + 1][0]
        if x0 <= xa + 1e-9 and x1 >= xb - 1e-9:
            return (j // 3) % 2 == 0  # Outer side: one every other pitch
        return x1 >= ia - 1e-9 and x0 <= ib + 1e-9  # Inner side: one per pitch

    floor = {}

    def fl(i, j):
        j %= NC
        if (i, j) not in floor:
            x, r, _ = rows[i]
            floor[(i, j)] = len(G.v)
            G.v.append(P3(x, r - SLIT_D, th[j] + shear(x)))
        return floor[(i, j)]

    for i in range(len(rows) - 1):
        for j in range(NC):
            k = (j + 1) % NC
            ring = [(i, j), (i + 1, j), (i + 1, k), (i, k)]
            if not is_slit(i, j):
                G.f.append(tuple(top[a][b] for a, b in ring))
                continue
            G.f.append(tuple(fl(a, b) for a, b in ring))
            nb = [(i, j - 1), (i + 1, j), (i, j + 1), (i - 1, j)]
            for e in range(4):
                if is_slit(nb[e][0], nb[e][1] % NC):
                    continue
                a, b = ring[e], ring[(e + 1) % 4]
                G.f.append((top[a[0]][a[1]], top[b[0]][b[1]], fl(*b), fl(*a)))
    # Raised sidewall lettering: the large text and the wedge-shaped blocks at both ends use the light gray
    # M_rubber_text
    Gt = Geo()

    def put(g, body, height, r0, thc, italic=0.0, widen=1.0, res=6):
        v, f = text_geo(body, height, TEXT_RAISE, italic, widen, res)
        rm = r0 + height / 2
        g.add([P3(side_x(r0 + h) + e - 0.0002, r0 + h, thc - s / rm) for s, h, e in v], f)
        return max(q[0] for q in v), rm

    def wedge(r0, height, thc, s0, s1, lean):
        n = 6
        o = len(Gt.v)
        rm = r0 + height / 2
        for i in range(n + 1):
            h = height * i / n
            for s_ in (s0 + lean * h, s1 + lean * h):
                Gt.v.append(P3(side_x(r0 + h) + 0.0012, r0 + h, thc - s_ / rm))
        Gt.f += [(o + 2 * i, o + 2 * i + 1, o + 2 * i + 3, o + 2 * i + 2) for i in range(n)]

    # The large text is 24 mm high
    bh = 0.024
    b0 = rf + 0.020
    for k in range(2):
        thc = math.radians(35) + k * math.pi
        half_len, rm = put(Gt, BIG_TEXT, bh, b0, thc, widen=1.06)
        for sg in (-1, 1):
            wedge(
                b0,
                bh,
                thc,
                sg * (half_len + 0.010) + (0 if sg > 0 else -0.022),
                sg * (half_len + 0.010) + (0.022 if sg > 0 else 0),
                0.2,
            )
        put(G, p['spec'], bh * 0.45, b0 + bh * 0.27, math.radians(125) + k * math.pi, widen=1.05, res=3)
    # Contact patch flattening: the lowest part is pressed into a flat plane (still touching the ground at y = -R), and
    # the lower sidewall bulges slightly
    ph0 = math.acos(1 - SQUASH / R)

    def squash(q):
        x, y, z = q
        r = math.hypot(y, z)
        ph = abs(math.atan2(z, -y))
        if ph > ph0 + 1.1:
            return q
        wr = float(np.clip((r - rf) / (R - 0.012 - rf), 0, 1))
        wr = wr * wr * (3 - 2 * wr)
        fall = 1.0 if ph < ph0 else (0.5 + 0.5 * math.cos(math.pi * min(1.0, (ph - ph0) / 1.1)))
        dy = R * (1 - math.cos(min(ph, ph0))) * fall * wr
        wb = math.sin(math.pi * float(np.clip((r - rf) / (R - rf), 0, 1))) ** 1.5 * (
            max(0.0, 1 - ph / (ph0 + 0.45)) ** 2
        )
        return (x + math.copysign(0.0045 * wb, x), y - dy, z)

    G.v = [squash(q) for q in G.v]
    Gt.v = [squash(q) for q in Gt.v]
    Gt.obj('tire_text', 'M_rubber_text', parent, angle=38)
    o = G.obj('tire', 'M_rubber', parent, angle=38)
    return o


# ───────────── Rim ─────────────
def rounded(pts, rad, offset=0.0, seg=4):
    """Round the corners of a polygon. pts may run counterclockwise or clockwise; offset > 0 = expand the whole outline
    outward, and the corner radii grow with it (this keeps the point count the same, which makes bevels easy)
    """
    P = np.array(pts, float)
    n = len(P)
    sgn = 1 if sum(P[i][0] * P[(i + 1) % n][1] - P[(i + 1) % n][0] * P[i][1] for i in range(n)) > 0 else -1
    if offset:
        L = []
        for i in range(n):
            a, b = P[i], P[(i + 1) % n]
            d = (b - a) / np.linalg.norm(b - a)
            nrm = np.array([d[1], -d[0]]) * sgn
            L.append((a + nrm * offset, d))
        Q = []
        for i in range(n):
            (a, d), (b, e) = L[i - 1], L[i]
            den = d[0] * e[1] - d[1] * e[0]
            if abs(den) < 1e-6:
                Q.append(b)
            else:
                t = ((b[0] - a[0]) * e[1] - (b[1] - a[1]) * e[0]) / den
                Q.append(a + d * t)
        P = np.array(Q)
    out = []
    for i in range(n):
        V, A, Bn = P[i], P[i - 1], P[(i + 1) % n]
        r = rad[i] + (offset if rad[i] > 0 else 0)
        u = A - V
        lu = np.linalg.norm(u)
        u /= lu
        v = Bn - V
        lv = np.linalg.norm(v)
        v /= lv
        ang = math.acos(float(np.clip(u @ v, -1, 1)))
        if r <= 1e-6 or ang > math.pi - 0.02:
            out += [V.copy() for _ in range(seg + 1)] if rad[i] > 0 else [V]
            continue
        d = min(r / math.tan(ang / 2), 0.47 * lu, 0.47 * lv)
        r = d * math.tan(ang / 2)
        bis = (u + v) / np.linalg.norm(u + v)
        cen = V + bis * r / math.sin(ang / 2)
        a0 = math.atan2(*(V + u * d - cen)[::-1])
        a1 = math.atan2(*(V + v * d - cen)[::-1])
        da = (a1 - a0 + math.pi) % TAU - math.pi
        out += [cen + r * np.array([math.cos(a0 + da * k / seg), math.sin(a0 + da * k / seg)]) for k in range(seg + 1)]
    return out


def cutter(name, rings, parent=None):
    """Build a cutter for booleans. rings: several rings of 3D points with the same number of points, capped at both
    ends
    """
    v = []
    f = []
    n = len(rings[0])
    for rg in rings:
        v += [tuple(q) for q in rg]
    for a in range(len(rings) - 1):
        for i in range(n):
            k = (i + 1) % n
            f.append((a * n + i, a * n + k, (a + 1) * n + k, (a + 1) * n + i))
    f.append(tuple(range(n))[::-1])
    f.append(tuple((len(rings) - 1) * n + i for i in range(n)))
    o = C.mesh(name, v, f, 'M_rim', parent)
    C.fix_normals(o)
    return o


def build_rim(p, parent):
    hw = p['hw']
    rf = p['rf']
    xr = hw - LIP_IN
    rw = p['rim_r'] - 0.009  # Radius of the barrel's inner wall
    re = rf - 0.016  # Spoke end radius: the ends sit on the raised edge of the rim lip
    xj = xr - 0.005  # Where the spokes meet the rim lip
    rh = re * 0.215  # Radius of the flat hub face
    xh = xj - p['dish']  # Front face of the hub

    def f(r):  # Concave front face of the spokes
        s = float(np.clip((r - rh) / (re - rh), 0, 1))
        return xh + p['dish'] * (0.25 * s + 0.75 * s**2.2)

    def thick(r):
        s = float(np.clip((r - rh) / (re - rh), 0, 1))
        return 0.027 - 0.006 * s

    def back(r):
        return f(r) - thick(r)

    # 1) Barrel + inner and outer rim lips (the outer one is stepped)
    G = Geo()
    prof = [
        (-xr + 0.008, rf - 0.012),
        (-xr + 0.007, rf - 0.003),
        (-xr + 0.0045, rf - 0.0006),
        (-xr + 0.002, rf - 0.0006),
        (-xr, rf - 0.003),
        (-xr, rw + 0.005),
        (-xr + 0.004, rw),
        (-xr + 0.030, rw),
        (-xr + 0.046, rw - 0.008),
        (xj - 0.072, rw - 0.008),
        (xj - 0.054, rw),
        (xj - 0.027, rw),
        (xj - 0.004, re),
        (xj + 0.0015, re),
        (xj + 0.0015, re + 0.0015),
        (xr - 0.001, re + 0.0025),
        (xr, re + 0.0035),
        (xr, rf - 0.003),
        (xr - 0.002, rf - 0.0006),
        (xr - 0.0045, rf - 0.0006),
        (xr - 0.007, rf - 0.003),
        (xr - 0.008, rf - 0.0055),
    ]
    G.lathe(prof, N_SPOKE * SEG)
    G.obj('barrel', 'M_rim', parent, angle=30)
    # 2) Spoke disc: a solid of revolution, with the large windows and fork openings cut out by booleans
    G = Geo()
    rout = re + 0.002
    rs = [0.0, rh * 0.55, rh] + list(np.linspace(rh, re, 22)[1:]) + [rout]
    prof = [(f(r), r) for r in rs] + [(back(r), r) for r in rs[::-1]]
    G.lathe(prof, N_SPOKE * SEG, closed=True)
    web = G.obj('web', 'M_rim', parent, angle=0)
    C.fix_normals(web)
    ro = re - 0.002
    sec = TAU / N_SPOKE
    # Large window: radii of the tip, lower waist and shoulder
    rt, rm, rsh = re * WIN_TIP, re * math.hypot(*WIN_LOW), re * math.hypot(*WIN_SH)
    # Matching half-angles; at the rim lip they follow from "both sides parallel"
    a_m, a_s = math.atan2(*WIN_LOW), math.atan2(*WIN_SH)
    a_e = math.asin(re * WIN_SH[0] / ro)
    pol = lambda r, a: np.array([r * math.cos(a), r * math.sin(a)])
    x_lo, x_hi = xh - 0.08, xr + 0.05
    e = 0.0012

    def ring(pts, xf):
        return [(xf(float(np.hypot(*q))), q[0], q[1]) for q in pts]

    cut1 = []
    cut2 = []
    cut3 = []
    for k in range(N_SPOKE):
        ax = k * sec
        # Large window: a pentagon with its tip toward the wheel center
        S = pol(rsh, ax + a_s)
        E = pol(ro, ax + a_e)
        axd = pol(1, ax)
        # Midpoint of the arm's edge, and its mirror image across the spoke axis
        mid = (S + E) / 2
        mid2 = 2 * (mid @ axd) * axd - mid
        pts = [
            pol(rt, ax),
            pol(rm, ax + a_m),
            S,
            mid,
            E,
            pol(ro, ax + a_e / 2),
            pol(ro, ax),
            pol(ro, ax - a_e / 2),
            pol(ro, ax - a_e),
            mid2,
            pol(rsh, ax - a_s),
            pol(rm, ax - a_m),
        ]
        rad = [0.007, 0.034, 0.034, 0, 0.008, 0, 0, 0, 0.008, 0, 0.034, 0.034]
        A = rounded(pts, rad)
        Bq = rounded(pts, rad, CHAMF + e)
        Dq = rounded(pts, rad, DRAFT)
        Cq = rounded(pts, rad, DRAFT + 0.0012 + e)
        cut1.append(
            cutter(
                'c',
                [
                    ring(Cq, lambda r: x_lo),
                    ring(Cq, lambda r: back(r) - e),
                    ring(Dq, lambda r: back(r) + 0.0012),
                    ring(A, lambda r: f(r) - CHAMF),
                    ring(Bq, lambda r: f(r) + e),
                    ring(Bq, lambda r: x_hi),
                ],
                parent,
            )
        )
        # Fork opening: the triangular opening between two thin spokes. First cut a shallow pocket, then cut all the way
        # through a little farther in, which leaves a narrow ledge around the edge
        gx = ax + sec / 2
        u = pol(1, gx)
        v = pol(1, gx + math.pi / 2)
        S = pol(rsh, ax + a_s)
        E = pol(ro, ax + a_e)
        d = (E - S) / np.linalg.norm(E - S)
        nrm = np.array([-d[1], d[0]])
        if nrm @ (u * ro - S) < 0:
            nrm = -nrm
        S2 = S + nrm * BAR  # Inner edge of the thin spoke
        # Distance from the triangle's apex to the wheel center
        rho_a = S2 @ u - (S2 @ v) / (d @ v) * (d @ u)
        bb = S2 @ d
        t_hit = -bb + math.sqrt(bb * bb - (S2 @ S2 - ro * ro))
        Bp = S2 + d * t_hit
        ang_b = math.atan2(Bp @ v, Bp @ u)
        mL = (u * rho_a + pol(ro, gx - ang_b)) / 2
        mR = 2 * (mL @ u) * u - mL
        tri = [u * rho_a, mL] + [pol(ro, gx + ang_b * q) for q in (-1, -0.5, 0, 0.5, 1)] + [mR]
        rad = [0.011, 0, 0.006, 0, 0, 0, 0.006, 0]
        A = rounded(tri, rad)
        Bq = rounded(tri, rad, SLOPE * (LEDGE + e) / LEDGE)
        fa, fb = f(rho_a), f(ro)
        # How far the concave surface dips below a straight line
        dev = max(fa + (fb - fa) * q - f(rho_a + (ro - rho_a) * q) for q in np.linspace(0, 1, 30))
        dep = LEDGE + dev + 0.0015  # The ledge is slightly lower than the bottom of the slope
        plane = lambda q: fa + (fb - fa) * ((q[0] * u[0] + q[1] * u[1]) - rho_a) / (ro - rho_a) - dep
        cut1.append(
            cutter(
                'c',
                [
                    [(plane(q), q[0], q[1]) for q in A],
                    ring(A, lambda r: f(r) - LEDGE),
                    ring(Bq, lambda r: f(r) + e),
                    ring(Bq, lambda r: x_hi),
                ],
                parent,
            )
        )
        A = rounded(tri, rad, -0.0035)  # Cut through on the inside, leaving a 3.5 mm ledge all around
        cut2.append(cutter('c', [ring(A, lambda r: x_lo), ring(A, lambda r: x_hi)], parent))
        # Groove at the root: it dips between the two ridges and opens toward the wheel center
        k0 = re / 0.262
        ch = [
            u * a_ * k0 + v * b_ * k0
            for a_, b_ in (
                (0.080, -0.0150),
                (0.114, -0.0058),
                (0.141, -0.0052),
                (0.141, 0.0052),
                (0.114, 0.0058),
                (0.080, 0.0150),
            )
        ]
        rad = [0.004, 0.02, 0.0045, 0.0045, 0.02, 0.004]
        A = rounded(ch, rad, -0.0022)
        Bq = rounded(ch, rad, 0.0022 * e / 0.005)
        cut3.append(
            cutter(
                'c', [ring(A, lambda r: f(r) - 0.0055), ring(Bq, lambda r: f(r) + e), ring(Bq, lambda r: x_hi)], parent
            )
        )
    C.boolean(web, C.join(cut1, 'cut1'))
    C.boolean(web, C.join(cut2, 'cut2'))
    C.boolean(web, C.join(cut3, 'cut3'))
    bm = bmesh.new()
    bm.from_mesh(web.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=3e-5)
    bm.to_mesh(web.data)
    bm.free()
    C.sharp(web, 24)
    return dict(rw=rw, xj=xj, rh=rh, xh=xh, xb=xh - thick(0))


# ───────────── Center lock ─────────────
SHIELD = [(0, 0.86), (0.40, 0.835), (0.72, 0.77), (0.80, 0.30), (0.66, -0.22), (0.36, -0.66), (0, -1.0)]


def build_lock(p, parent, info):
    xh = info['xh']
    x0 = xh + NUT_H
    nr = NUT_R
    # Nut body: 10 rounded notches around the side
    G = Geo()
    frac = [0, 0.1, 0.2, 0.35, 0.5, 0.65, 0.8, 0.9]
    mask = [0, 0, 1, 1, 1, 1, 1, 0]
    th = [TAU * (k + q) / 10 for k in range(10) for q in frac]
    prof = [
        (x0 - 0.003, 0.0332),
        (x0, 0.0336),
        (x0, nr - 0.0025),
        (x0 - 0.0025, nr),
        (xh + 0.0335, nr),
        (xh + 0.0305, 9.0),
        (xh + 0.012, 9.0),
        (xh + 0.009, nr),
        (xh + 0.005, nr),
        (xh + 0.0035, nr + 0.004),
        (xh, nr + 0.005),
    ]
    G.lathe(
        [(x, r if r > 0.02 else r) for x, r in prof],
        thetas=th,
        mod=lambda i, j, x, r: (nr - 0.0048 * mask[j % 8]) if r > 1 else r,
    )
    G.obj('nut', 'M_black', parent, angle=28)
    # Red ring: the top face is assembled from "radius bands × angle cells", and the tick marks are simply the black
    # cells (no overlapping faces, so no z-fighting from a distance)
    xt = x0 + 0.0017
    rb = [0.0343, 0.0368, 0.0373, 0.0382, nr - 0.0070, nr - 0.0062, nr - 0.0044, nr - 0.0036]
    # Fine tick marks on the innermost ring
    marks = {
        0: [(TAU * (k + 0.5) / 60 - 0.008, TAU * (k + 0.5) / 60 + 0.008) for k in range(60)],
        1: [(TAU * (k + 0.1) / 4, TAU * (k + 0.9) / 4) for k in range(4)],
        3: [(TAU * (k + 0.5) / 8 - 0.012, TAU * (k + 0.5) / 8 + 0.012) for k in range(8)],
        5: [(TAU * (k + 0.12) / 20, TAU * (k + 0.88) / 20) for k in range(20)],
    }
    uni = [TAU * i / 48 for i in range(48)]
    GR, GB = Geo(), Geo()
    for b in range(7):
        ed = sorted(x for ab in marks.get(b, []) for x in ab)
        ths = sorted(ed + [a for a in uni if not ed or min(abs(a - x) for x in ed) > 0.012])
        n = len(ths)
        for j in range(n):
            a0, a1 = ths[j], ths[j + 1] if j + 1 < n else ths[0] + TAU
            am = (a0 + a1) / 2
            g = GB if b in marks and any(lo <= am <= hi for lo, hi in marks[b]) else GR
            g.add([P3(xt, rb[b], a0), P3(xt, rb[b + 1], a0), P3(xt, rb[b + 1], a1), P3(xt, rb[b], a1)], [(0, 1, 2, 3)])
    ths = uni
    GR.lathe([(x0 - 0.0005, 0.0333), (xt, 0.0343)], thetas=ths)
    GR.lathe([(xt, nr - 0.0036), (x0 + 0.0003, nr - 0.0024)], thetas=ths)
    GR.obj('lock_ring', 'M_accent', parent, angle=30)
    GB.obj('lock_marks', 'M_black', parent, angle=0)
    # Carbon fiber cap in the center + shield shape (without the bull)
    G = Geo()
    G.lathe([(x0 - 0.0026, 0), (x0 - 0.0022, 0.02), (x0 - 0.003, 0.0333)], 40)
    G.obj('lock_cap', 'M_carbon', parent)
    sh = [(a, b) for a, b in SHIELD] + [(-a, b) for a, b in SHIELD[-2:0:-1]]
    sp = lambda k: [(b * k, a * k) for a, b in sh]  # (y, z): vertical axis of the shield = y
    O = [tuple(q) for q in rounded(sp(0.0205), [0.0015] * len(sh), seg=2)]
    I = [tuple(q) for q in rounded(sp(0.0205), [0.0015] * len(sh), -0.0014, seg=2)]
    n = len(O)
    if sum((-O[i][1]) * O[(i + 1) % n][0] - (-O[(i + 1) % n][1]) * O[i][0] for i in range(n)) < 0:
        O.reverse()
        I.reverse()
    # The shield face is at least 1.5 mm above the carbon fiber cap; the gold border and the black base meet in the same
    # plane, with no overlapping faces
    xs = x0 - 0.0007
    G = Geo()
    G.v = [(x0 - 0.003, a, b) for a, b in O] + [(xs, a, b) for a, b in O] + [(xs, a, b) for a, b in I]
    G.f = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)] + [
        (n + i, n + (i + 1) % n, 2 * n + (i + 1) % n, 2 * n + i) for i in range(n)
    ]
    G.obj('shield_edge', 'M_badge', parent, angle=30)
    G = Geo()
    G.v = [(xs, a, b) for a, b in I]
    G.f = [tuple(range(n))]
    G.obj('shield_in', 'M_black', parent, angle=0)


# ───────────── Brake disc ─────────────
def build_disc(p, parent, info):
    rd, ri = p['disc_r'], p['disc_in']
    xd = DISC_X
    c = 0.0012
    plate = lambda a, b: [(b, ri), (b, rd - c), (b - c, rd), (a + c, rd), (a, rd - c), (a, ri)]
    # Outer friction ring
    G = Geo()
    G.lathe(plate(xd + 0.006, xd + 0.019), 84, closed=True)
    outer = G.obj('disc_o', 'M_disc', parent, angle=0)
    C.fix_normals(outer)
    # Drilled holes: real shallow pits
    L = Geo()
    pits = []
    xf = xd + 0.019
    for arm in range(24):
        for k in range(3):
            r = ri + 0.018 + k * (rd - ri - 0.036) / 2
            a = TAU * arm / 24 + k * 0.11
            cy, cz = r * math.cos(a), r * math.sin(a)
            pits.append(
                cutter(
                    'pit',
                    [
                        [(x, cy + rr * math.cos(t), cz + rr * math.sin(t)) for t in [TAU * i / 6 for i in range(6)]]
                        for x, rr in ((xf - 0.0045, 0.0020), (xf - 0.0005, 0.0020), (xf + 0.001, 0.0028))
                    ],
                    parent,
                )
            )
            o = len(L.v)
            L.v += [
                (x, cy + 0.00198 * math.cos(t), cz + 0.00198 * math.sin(t))
                for x in (xf - 0.0004, xf - 0.0044)
                for t in [TAU * i / 6 for i in range(6)]
            ]
            L.f += [(o + i, o + (i + 1) % 6, o + 6 + (i + 1) % 6, o + 6 + i) for i in range(6)] + [
                tuple(o + 6 + i for i in range(6))
            ]
    C.boolean(outer, C.join(pits, 'pits'))
    # Delete the pit walls and floors and keep only the black liner, to avoid z-fighting between coincident faces
    bm = bmesh.new()
    bm.from_mesh(outer.data)
    bmesh.ops.delete(
        bm,
        geom=[
            f_
            for f_ in bm.faces
            if xf - 0.0048 < f_.calc_center_median().x < xf - 0.0003
            and ri + 0.006 < math.hypot(f_.calc_center_median().y, f_.calc_center_median().z) < rd - 0.006
        ],
        context='FACES',
    )
    bm.to_mesh(outer.data)
    bm.free()
    C.sharp(outer, 30)
    L.obj('pit_liner', 'M_black', parent, angle=30)  # Line the pits with matte black so they always read as dark holes
    # Inner friction ring
    G = Geo()
    G.lathe(plate(xd - 0.019, xd - 0.006), 56, closed=True)
    G.lathe([(xd + 0.0065, ri + 0.028), (xd - 0.0065, ri + 0.028)], 48)  # Floor of the ventilation channel
    for k in range(48):  # Ventilation ribs
        a = TAU * k / 48
        d = 0.0016 / rd
        q = [
            P3(xd - 0.0062, ri + 0.028, a - d * 2),
            P3(xd + 0.0062, ri + 0.028, a - d * 2),
            P3(xd + 0.0062, rd - 0.002, a - d),
            P3(xd - 0.0062, rd - 0.002, a - d),
            P3(xd - 0.0062, ri + 0.028, a + d * 2),
            P3(xd + 0.0062, ri + 0.028, a + d * 2),
            P3(xd + 0.0062, rd - 0.002, a + d),
            P3(xd - 0.0062, rd - 0.002, a + d),
        ]
        G.add(q, [(0, 1, 2, 3), (7, 6, 5, 4), (3, 2, 6, 7)])
    G.obj('disc', 'M_disc', parent, angle=30)
    G = Geo()
    # Disc hat + hub mount
    xb = info['xb']
    xhat = xd + 0.034
    G.lathe(
        [
            (xb + 0.012, 0.0),
            (xb + 0.012, 0.078),
            (xhat + 0.004, 0.078),
            (xhat, 0.084),
            (xhat, ri - 0.014),
            (xhat - 0.005, ri - 0.002),
            (xd - 0.0225, ri - 0.002),
            (xd - 0.0225, 0.0),
        ],
        60,
    )
    G.obj('hat', 'M_black', parent, angle=30)
    G = Geo()
    for k in range(10):  # Floating pins of the disc hat
        a = TAU * (k + 0.5) / 10
        G.cyl(P3(xd + 0.019, ri + 0.0015, a), (1, 0, 0), 0.0058, 0.0045, 8)
    G.obj('pins', 'M_metal', parent, angle=30)


# ───────────── Caliper (does not roll with the wheel) ─────────────
def sweep(G, section, a0, a1, n):
    """Sweep a capped solid along the angle a0→a1. section(t) returns [(x, r)...] (a convex polygon, with the right-hand
    side of the direction of travel facing outward)
    """
    rings = []
    for i in range(n + 1):
        t = i / n
        a = a0 + (a1 - a0) * t
        o = len(G.v)
        sec = section(t)
        G.v += [P3(x, r, a) for x, r in sec]
        rings.append(list(range(o, o + len(sec))))
    m = len(rings[0])
    for i in range(n):
        for j in range(m):
            k = (j + 1) % m
            G.f.append((rings[i][j], rings[i][k], rings[i + 1][k], rings[i + 1][j]))
    G.f.append(tuple(rings[0][::-1]))
    G.f.append(tuple(rings[-1]))


def build_caliper(p, parent, info):
    """Straight-edged block caliper: a rectangular block with both ends cut at an angle and a faceted outer edge; an
    opening in the middle of the bridge shows the brake pads
    """
    rd = p['disc_r']
    xd = DISC_X
    thc = p['cal_dir'] * math.pi / 2
    kl = p['cal_len']
    xo = xd + 0.019 + 0.046
    xi = xd - 0.019 - 0.040
    gp = 0.019 + 0.0035
    cd = np.array([math.cos(thc), math.sin(thc)])
    td = np.array([-math.sin(thc), math.cos(thc)])
    # (distance from the wheel center, position along the caliper's length) → (y, z)
    W = lambda u, w: tuple(u * cd + w * kl * td)
    out = [
        (0.150, -0.125),
        (0.165, -0.152),
        (0.205, -0.100),
        (0.2285, -0.035),
        (0.2285, 0.035),
        (0.205, 0.100),
        (0.165, 0.152),
        (0.150, 0.125),
    ]
    pts = [W(u, w) for u, w in out]
    ins = [tuple(q) for q in rounded(pts, [0] * 8, -0.009)]
    # Outer caliper body, beveled all around
    G = Geo()
    G.loft([(pts, xd + gp), (pts, xo - 0.010), (ins, xo)], cap0=True)
    G.loft([(pts, xi), (pts, xd - gp)], cap0=True)  # Inner caliper body
    for sg in (-1, 1):  # Bridge, with an opening in the middle
        bp = [W(0.211, sg * 0.083), W(0.2285, sg * 0.035), W(0.2285, sg * 0.021), W(0.211, sg * 0.021)]
        G.loft([(bp, xi + 0.004), (bp, xo - 0.012)], cap0=True)
    cal = G.obj('cal_body', 'M_caliper', parent, angle=0)
    C.bevel(cal, 0.0022, 2, 30)
    C.sharp(cal, 30)
    G = Geo()  # Five parallel cooling ribs
    for wv in (-0.084, -0.042, 0, 0.042, 0.084):
        u1 = 0.214 if abs(wv) < 0.02 else 0.207 if abs(wv) < 0.06 else 0.194
        G.loft(
            [
                ([W(0.181, wv - 0.003), W(u1, wv - 0.003), W(u1, wv + 0.003), W(0.181, wv + 0.003)], xo - 0.001),
                (
                    [
                        W(0.182, wv - 0.0022),
                        W(u1 - 0.001, wv - 0.0022),
                        W(u1 - 0.001, wv + 0.0022),
                        W(0.182, wv + 0.0022),
                    ],
                    xo + 0.003,
                ),
            ]
        )
    G.obj('cal_detail', 'M_caliper', parent, angle=30)
    G = Geo()  # Mounting bolts
    for sg in (-1, 1):
        y, z = W(0.168, sg * 0.130)
        G.cyl((xo - 0.003, y, z), (1, 0, 0), 0.0075, 0.0075, 6)
        G.cyl((xo + 0.0045, y, z), (1, 0, 0), 0.0045, 0.002, 10)
        y, z = W(0.170, sg * 0.128)
        G.cyl((xi + 0.004, y, z), (-1, 0, 0), 0.008, 0.01, 6)
    G.obj('cal_bolts', 'M_metal', parent, angle=30)
    # Brake pads + knuckle (so nothing looks missing from the inner side)
    G = Geo()
    hp = 0.50
    sweep(
        G,
        lambda t: [
            (xd + 0.0205, rd - 0.050),
            (xd + 0.0205, rd + 0.001),
            (xd + gp + 0.001, rd + 0.001),
            (xd + gp + 0.001, rd - 0.050),
        ][::-1],
        thc - hp,
        thc + hp,
        12,
    )
    sweep(
        G,
        lambda t: [
            (xd - gp - 0.001, rd - 0.050),
            (xd - gp - 0.001, rd + 0.001),
            (xd - 0.0205, rd + 0.001),
            (xd - 0.0205, rd - 0.050),
        ][::-1],
        thc - hp,
        thc + hp,
        12,
    )
    xe = -p['hw'] + 0.035
    G.lathe([(xd - 0.0245, 0.070), (xd - 0.040, 0.062), (xe, 0.050), (xe, 0.0)], 28)
    # Caliper bracket
    sweep(
        G,
        lambda t: [(xi - 0.012, 0.045), (xi - 0.012, 0.165), (xi + 0.004, 0.165), (xi + 0.004, 0.045)][::-1],
        thc - 0.30,
        thc + 0.30,
        4,
    )
    G.obj('cal_dark', 'M_black', parent, angle=30)


def caliper_text(p, parent, side):
    """Raised SV lettering on the outer flat face of the caliper. Built separately for left and right (mirroring would
    reverse the letters)
    """
    xo = DISC_X + 0.019 + 0.046
    zc = p['cal_dir'] * 0.1655 * 1.0
    sg = 1 if side == 'L' else -1
    v, f = text_geo('SV', 0.019, 0.0014)
    G = Geo()
    G.add([(sg * (xo - 0.0004 + e), h - 0.0095, zc - sg * s_) for s_, h, e in v], f)
    G.obj('cal_text', 'M_caliper', parent, angle=30)


# ───────────── Assembly ─────────────
def build_axle(p):
    cx, cy, cz = p['center']
    t = p['tag']
    hubL = C.empty(f'hub_{t}L', (cx, cy, cz))
    whL = C.empty(f'wheel_{t}L', (0, 0, 0), hubL)
    caL = C.empty(f'caliper_{t}L', (0, 0, 0), hubL)
    build_tire(p, whL)
    info = build_rim(p, whL)
    build_lock(p, whL, info)
    build_disc(p, whL, info)
    build_caliper(p, caL, info)
    C.merge_by_material(whL, f'wheel{t}L')
    C.merge_by_material(caL, f'caliper{t}L')
    hubR = C.empty(f'hub_{t}R', (-cx, cy, cz))
    whR = C.empty(f'wheel_{t}R', (0, 0, 0), hubR)
    caR = C.empty(f'caliper_{t}R', (0, 0, 0), hubR)
    rot = Matrix.Rotation(math.pi, 4, 'Z')  # Blender's Z = the vertical axis in web coordinates
    for o in list(whL.children):
        c = o.copy()
        c.data = o.data.copy()
        c.name = c.data.name = o.name.replace(f'{t}L', f'{t}R')
        c.data.transform(rot)
        C.link(c, whR)
    for o in list(caL.children):
        c = C.mirrored(o, o.name.replace(f'{t}L', f'{t}R'), caR)
        c.data.name = c.name
    caliper_text(p, caL, 'L')
    C.merge_by_material(caL, f'caliper{t}L')
    caliper_text(p, caR, 'R')
    C.merge_by_material(caR, f'caliper{t}R')


def main():
    C.reset()
    build_axle(FRONT)
    build_axle(REAR)
    for o in bpy.context.scene.objects:
        if o.type == 'MESH':
            o.data.update()
    C.export(OUT)


if __name__ == '__main__':
    main()
