"""Feature points of the front end (left half of the car, x>0; web coordinates: x left, y up, z forward, in meters).
Pure numpy, no Blender dependency; shared by front.py and chk.py.
How points are taken: T(side photo 33 pixel, front photo 41 pixel) triangulates from the two photos; P33(pixel x, pixel
y, x) uses the side photo + a given x; P41(pixel x, pixel y, z) uses the front photo + a given z.
The points shared with the hood and front fender (P_I P_J P_LOW P_TIP E_HL HOOD_C) come from exterior_body/lines.py and
are
read-only here.
"""

import numpy as np, os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'exterior_body'))
import lines, json
from tri import Cam

A = np.array
HERE = os.path.dirname(os.path.abspath(__file__))
# Camera poses from the joint solve over all photos
CAM = {k: Cam(v) for k, v in json.load(open(os.path.join(HERE, 'cams.json'))).items()}
MIR = A([-1.0, 1, 1])


def _ray(n, px, py):
    # Photo 33 shows the right side, so mirror it to the left
    p, d = CAM[n].ray(px, py)
    return (p * MIR, d * MIR) if n == '33' else (p, d)


def T(s, f, n2='41'):
    """Pixel in side photo 33 + pixel in another photo (front photo 41 by default) → 3D point"""
    M = np.zeros((3, 3))
    b = np.zeros(3)
    for p, d in (_ray('33', *s), _ray(n2, *f)):
        Q = np.eye(3) - np.outer(d, d)
        M += Q
        b += Q @ p
    return np.linalg.solve(M, b)


def P33(px, py, x):
    p, d = _ray('33', px, py)
    return p + d * (x - p[0]) / d[0]


def P41(px, py, z):
    p, d = _ray('41', px, py)
    return p + d * (z - p[2]) / d[2]


def V(x, y, z):
    return A((x, y, z), float)


def shared(theirs, mine, tol=0.015):
    """Choose the value of a shared point. If the value from the large-surface script (lines.py) is within 1.5 cm of the
    one measured here with the v4 camera poses, use it (so the seams line up); otherwise use the measured one and print
    a notice during generation
    """
    theirs, mine = A(theirs, float), A(mine, float)
    ok = np.linalg.norm(theirs - mine) < tol
    if not ok:
        print(
            'WARN front: shared point and measured point differ by %.0f mm' % (np.linalg.norm(theirs - mine) * 1000),
            np.round(theirs, 3),
            np.round(mine, 3),
        )
    return theirs if ok else mine


# Inner corner of the red line (where the hood red line, the fang red line and the headlight lens meet)
I = A(lines.P_I, float)
J = A(lines.P_J, float)  # Lens corner at the junction of the Y-shaped lamp
LOW = A(lines.P_LOW, float)  # End of the lower arm of the Y-shaped lamp
TIP = A(lines.P_TIP, float)  # Rear tip of the headlight
NOSE = A(lines.HOOD_C[-1], float)  # Midpoint of the hood's front edge
E_HL = [A(p, float) for p in lines.E_HL]  # Upper edge of the headlight (outer edge of the fender's top surface)
# Check only, nothing is changed
for _n, _m in (('P_I', T((1685, 608), (1153, 728))), ('P_LOW', T((1575, 668), (1384, 787)))):
    shared(getattr(lines, _n), _m)

# ---------------- Measured points from the joint solve ----------------
# 9 photos, error mostly 5–15 mm; copied here as control lines
PV = dict(
    # DRL: junction, end of the upper arm, end of the lower arm, centerline of the horizontal arm
    drl_y=(0.820, 0.454, 2.141),
    drl_u=(0.870, 0.620, 1.896),
    drl_l=(0.873, 0.310, 2.015),
    drl_h=[(0.507, 0.429, 2.307), (0.628, 0.440, 2.260), (0.737, 0.451, 2.195)],
    cfin=[(0.398, 0.262, 2.394), (0.398, 0.190, 2.435)],  # Red edge of the fin: top end, bottom end
    # Black license plate backing: upper/lower outer corner; white frame: upper/lower outer corner
    pb=[(0.258, 0.329, 2.497), (0.258, 0.216, 2.498)],
    fpl=[(0.174, 0.321, 2.507), (0.174, 0.223, 2.506)],
    # Splitter front edge: middle section (centerline to first bend), first bend, second bend
    lip_mid=[(0, 0.171, 2.562), (0.111, 0.171, 2.540), (0.198, 0.171, 2.518), (0.287, 0.172, 2.494)],
    lip_a=(0.391, 0.172, 2.473),
    lip_b=(0.500, 0.146, 2.442),
    # Upper front edge of the splitter's outer section
    lip_lo=[
        (0.525, 0.145, 2.426),
        (0.587, 0.145, 2.385),
        (0.650, 0.143, 2.336),
        (0.714, 0.144, 2.291),
        (0.778, 0.145, 2.244),
        (0.843, 0.146, 2.200),
        (0.905, 0.149, 2.169),
    ],
    # Front edge of the splitter's upper carbon fiber panel
    lip_up=[
        (0.524, 0.182, 2.321),
        (0.546, 0.178, 2.303),
        (0.621, 0.179, 2.257),
        (0.698, 0.179, 2.208),
        (0.780, 0.169, 2.119),
    ],
    # Side marker: front tip/upper front/lower front; upper rear corner of the fang's wing tip
    mk=[(0.945, 0.465, 1.911), (0.943, 0.476, 1.903), (0.954, 0.442, 1.885)],
    bl_tip=(0.977, 0.236, 1.756),
)
PV = {k: (A(v, float) if not isinstance(v, list) else [A(p, float) for p in v]) for k, v in PV.items()}
# ---------------- Fang (silver sloped panel) ----------------
# An upward-facing shelf with its front edge on the red line
# Front outer corner of the red line (where the fang's front edge turns toward the side of the car)
RC = T((1616, 702), (1416, 840))
# Rear end of the red line (lower front corner of the front wheel arch)
RE = shared(lines.RED_LOW_END, T((1500, 706), (1026, 750), '25'))
# Outer corner of the blade's rear (upper) edge, extrapolated from measured points blade_top_05/06 (from above, the
# blade is a silver shelf 10 cm deep, photo 36); old value: photo 41 pixel P41(1383,817, RC.z-.04)
BC = V(0.872, 0.226, 2.022)
BE = PV['bl_tip']  # Rear end of the wing tip's upper edge (ahead of the wheel arch)
# ---------------- Y-shaped DRL ----------------
DIN = shared(lines.DRL_IN, T((1663, 616), (1197, 719)))  # Inner end of the horizontal arm
UP = PV['drl_u']  # End of the upper arm (a stretch of black lamp housing continues behind it to the lens tip TIP)
JC = PV['drl_y']  # Junction of the three arm centerlines
LOWC = PV['drl_l']  # End of the lower arm (centerline of the light bar)
# ---------------- Center: license plate, nose bar ----------------
# Front face of the black license plate backing (the white frame is about 1 cm in front of it)
ZP = float(PV['pb'][0][2])
PL = PV['fpl']  # White license plate frame: upper outer corner, lower outer corner
BAR_T = [NOSE, P41(1060, 737, ZP - 0.03), I]  # Upper edge of the nose bar = front edge of the hood
# Lower edge of the nose bar (triangulated from photos 41, 31), farther back than the upper edge: 7 cm in the middle, 1
# cm toward the ends
BAR_B = [A((0.0, 0.3670, 2.4800)), A((0.195, 0.3695, 2.4560)), A((0.300, 0.3730, 2.4170)), P41(1147, 757, 2.402)]
FIN_RED = PV['cfin']  # Red edge along the front of the fin: top end, bottom end
# Front edge of the fin between the center and the front side intake: bottom end, top end
FIN_B = FIN_RED[1] + (FIN_RED[1] - FIN_RED[0]) * 0.05
FIN_T = P41(1157, 742, FIN_RED[0][2] - 0.03)
# ---------------- Front splitter ----------------
# Front edge polyline (higher in the middle, lower at the sides; the outer end tucks in below the red line's front outer
# corner, then runs along the side of the car to just ahead of the wheel arch)
LIP = (
    [PV['lip_mid'][0] * [0, 1, 1]]
    + PV['lip_mid'][1:]
    + [PV['lip_a'], PV['lip_b']]
    + PV['lip_lo'][1::2]
    + [PV['lip_lo'][-1], V(RC[0] + 0.025, 0.152, RC[2] - 0.03), V(RE[0] - 0.002, 0.155, RE[2] + 0.06)]
)
# Indices of the bends in LIP: first bend, second bend, outer end, turn toward the side of the car
LIP_KNEE = [4, 5, 9, 10]
CURVES = dict(
    blade=[I, RC, RE, BE, BC, I],
    drl_h=[JC, DIN],
    drl_u=[JC, UP],
    drl_l=[JC, LOW],
    lens=[TIP, J, I],
    hl=E_HL,
    plate=[PL[0], PL[1], PL[1] * [0, 1, 1], PL[0] * [0, 1, 1], PL[0]],
    bar_t=BAR_T,
    bar_b=BAR_B,
    fin=[FIN_T, FIN_B],
    lip=LIP,
    lowint=[FIN_T, RC, FIN_B],
)
if __name__ == '__main__':
    for k in 'I J LOW TIP NOSE RC RE BC BE DIN UP JC FIN_T FIN_B'.split():
        print(k, np.round(globals()[k], 3))
    print('PL', np.round(PL, 3))
    print('LIP', np.round(LIP, 3).tolist())
