"""All feature lines and control meshes of the Revuelto SV body (half car, left side x>0). Pure data, no Blender
dependency.
Most points are read as pixels from side photo 33 and converted to 3D with a given x (distance from the centerline):
S((pixel x, pixel y, x), ...).
Each body panel = several "rows" (feature lines running along the length of the car); the rows are lofted into a control
mesh, and crease rows become creases.
"""

import numpy as np
from geo import S, sp, tri, row, lerp, px3
import json, os, re

# Measured 3D points solved jointly from several photos (error mostly 5–15 mm), copied into points.json. PT(name)
# returns one point, PC(prefix) returns a line of points in numeric order
PTS = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'points.json')))


def PT(n):
    return tuple(float(v) for v in PTS[n]['p'])


def PC(pref):
    return [PT(k) for k in sorted(k for k in PTS if re.fullmatch(pref + r'_\d+', k))]


def at_z(pts, z):
    """Point on polyline pts at the given z (linear interpolation/extrapolation)"""
    P = np.array(pts, float)
    o = np.argsort(P[:, 2])
    P = P[o]
    i = int(np.clip(np.searchsorted(P[:, 2], z), 1, len(P) - 1))
    t = (z - P[i - 1, 2]) / (P[i, 2] - P[i - 1, 2])
    return P[i - 1] + t * (P[i] - P[i - 1])


HARD = {'wF': (0.9945, 0.347, 1.3895), 'wR': (1.0075, 0.370, -1.3895)}
N = 9  # Number of control points each feature line is resampled to


def R(*t, n=N, sharp=False):
    return row(S(*t), n, sharp)


# Pixels of the front and rear wheel centers in the side photo
WF = (1383.2, 646.0)
WR = (473.6, 645.0)


def arc(c, r, th, x):
    """Point in the side photo on an arc around a wheel center. th in degrees: 0 = toward the front of the car, 90 =
    straight up, 180 = toward the rear
    """
    t = np.radians(th)
    return sp(c[0] + r * np.cos(t), c[1] - r * np.sin(t), x)


def polar(c, r0, r1, ths, xs, outer, x_out, bulge=0.0, nmid=1):
    """Radial mesh around a wheel arch: ring 0 = arch opening, ring 1 = outer edge of the arch trim (crease), outermost
    ring = panel outline. Returns rows = rings
    """
    rows = [[arc(c, r0, t, x) for t, x in zip(ths, xs)], [arc(c, r1, t, x) for t, x in zip(ths, xs)]]
    out = [sp(px, py, x) for (px, py), x in zip(outer, x_out)]
    for k in range(nmid):
        t = (k + 1) / (nmid + 1)
        m = lerp(rows[1], out, t)
        m[:, 0] += bulge * np.sin(np.pi * t)
        rows.append(m)
    rows.append(np.array(out))
    return [np.array(r) for r in rows]


# ============================== Door skin (door_L) ==============================
# Corner points of the side intake, triangulated from photos 33 + 53 (v3 camera poses). The rear part of the door tucks
# inward by more than 10 cm and slips behind the "wedge tip" of the rear fender; the gap between the two is the intake
IN_T = PT('in_tip')  # Front tip (rear end of the shoulder line crease)
IN_M = PT('in_door_03')  # Midpoint of the front edge (rear edge of the door)
IN_BR = PT('in_door_05')  # Lower front corner
IN_BL = PT('in_rb')  # Lower rear corner (lower tip of the fender wedge)
IN_U = PT('in_qn')  # Upper rear corner (upper tip of the fender wedge)
DOOR_CREASE = 0.9  # Door crease sharpness
# Rear and front ends of the beltline (upper edge of the door)
D1 = (0.775, 0.893, -0.285)
D5 = PT('seam_fr_00')
# Sharp corner on the door's rear edge, where rear shut line seam_rr meets intake front edge in_door (triangulated,
# photos 28 + 44)
SEAM_B = (0.857, 0.4843, -0.300)
# Kink in the rear shut line at the lower character line; below it the line flares out to the side skirt red line
SEAM_F = PT('seam_rr_03')


def seam_flare():
    return lerp(PT('seam_rr_04'), PT('seam_rr_05'), 0.4)


def door():
    """Door skin (from measured points): the shoulder line crease1 is a hard crease; below it the surface tucks in to
    the lower character line crease2 (a rounded edge, the innermost line), then flares out to the side skirt red line
    (x≈1.0).
    This tuck and flare is what produces the bright band on the lower door in photos 33 and 53. There are 6 stations
    along the length of the car. The rear edge runs from the side skirt along the shut line, up and rearward to SEAM_B,
    then turns back along the front edge of the intake to in_tip.
    """
    sill = [PT('dr_rb')] + PC('red_sill')[::-1][5:] + [PT('dr_fb')]
    # Lower edge: follows the side skirt red line
    bottom = np.array([at_z(sill, z) for z in (-0.172, 0.0, 0.2, 0.4, 0.55, 0.683)]) + (0, 0.004, 0)
    # Lower character line (control points sit slightly inboard, so the subdivided surface lands on the measured line)
    c2 = PC('crease2')
    valley = np.array([SEAM_F, c2[1], c2[3], c2[5], c2[6], at_z(c2, 0.76)])
    valley[1:, 0] -= DOOR_VALLEY_IN
    # Shoulder line
    c1 = PC('crease1')
    sh = np.array([PT('in_tip'), c1[1], c1[3], c1[5], lerp(c1[5], PT('dr_ft'), 0.55), PT('dr_ft')])
    # Beltline (upper edge of the door, where silver meets black)
    w = [D1] + [PT('waist_0%d' % k) for k in (3, 4, 5, 7, 9)] + [D5]
    belt = np.array([D1, at_z(w, 0.0), at_z(w, 0.3), at_z(w, 0.6), at_z(w, 0.82), D5])
    # Front edge follows the measured front shut line seam_fr (shoulder surface bulges slightly here)
    up = lerp(sh, belt, 0.5)
    up[-1] = PT('seam_fr_02')
    up[-2, 0] += 0.006
    # Slightly concave between the lower character line and the side skirt
    flare = lerp(bottom, valley, 0.5) + (-0.004, -0.005, 0)
    flare[0] = seam_flare()
    low = lerp(valley, sh, 0.36)
    low[0] = SEAM_B
    high = lerp(valley, sh, 0.70)
    high[0] = lerp(PT('in_door_02'), PT('in_door_01'), 0.4)
    # Front part: silver surface behind the vane, 2–3 cm inboard of the shoulder line (photos 33 + 53)
    low[4:, 0] = 0.950
    high[4:, 0] = (0.956, 0.957)
    G = np.array([bottom, flare, valley, low, high, sh, up, belt])
    # Upper rear tip: the shoulder surface sweeps up and back to the rear shut line (measured seam_du); its lower edge
    # is the top edge of the intake slot (photos 28, 14)
    tip = [
        [SD4, SD2, SD0],
        [lerp(SD4, SLOT_IN[1], 0.55), lerp(SD2, G[6][0], 0.5) + (0.004, 0.003, 0), lerp(SD0, D1, 0.5)],
        [G[5][0], G[6][0], G[7][0]],
    ]
    return dict(mat='M_paint', group='door', patches=[dict(G=G, cr=[5], crv=DOOR_CREASE), dict(G=tip)])


# Upper part of the rear shut line: window bottom → top edge of the intake slot (photos 28, 33, 53; in open-door photos
# 14, 23, 49 it is the door's upper rear corner)
SD0, SD2, SD4 = PT('seam_du_00'), PT('seam_du_02'), PT('seam_du_04')
# Outline of the black piece at the door's rear end: front tip, top edge of the slot, next to the fender's upper front
# tip, corner tucked behind the fender's front edge, sharp corner on the door's rear edge (triangulated, photos 14, 23,
# 49)
POCKET = [PT('in_tip'), SD4, (0.966, 0.708, -0.340), (0.942, 0.625, -0.388), (0.857, 0.4843, -0.300)]
DOOR_VALLEY_IN = np.array([0.022, 0.018, 0.014, 0.012, 0.012])

# ============================== Rear fender + sail panel ==============================
# RIDGE: shoulder line from the slot above the intake to the front end of the taillight (the crease between the sail
# panel and the side of the fender); PB: inner edge of the paint (black farther in); CREST: the red roof line, all the
# way back to the rear
# wing struts
# This corner of the rear end follows photos 38, 53, 30 (camera pose 33 is off by 5–7 cm lengthwise here): triangulated
# values
# Rear end of the shoulder line; rear end of the inner paint edge (photo 48); middle of the seam between rear deck lid
# and sail panel; middle of the taillight's outer edge; lower rear corner of the fender
SL_END = PT('tl_top')
PB_END = (0.721, 0.888, -1.885)
LID_M = (0.787, 0.895, -1.860)
TL_FRONT = (0.892, 0.826, -1.945)
RS_TOP = PT('q_lo')
# Rear quarter area (triangulated from photos 33 + 53): the front edge of the painted sail panel slopes down from SAIL_T
# to SAIL_B; ahead of it is the black rear quarter window; below the window a painted band continues the door's shoulder
# surface, and below that band is the narrow slot leading to the intake
SAIL_T = PT('q_t')  # Upper front tip of the sail panel (right against the roof side rail)
SAIL_B = PT('q_j')  # Lower end of the sail panel's front edge = end of the narrow slot
# Upper and lower rear corners of the sloped painted ledge with the fuel filler cap (triangulated, photos 28 + 25);
# between it and the sail panel's front edge is an open black air duct
BAND_B, BAND_C = (0.696, 0.9765, -0.602), (0.832, 0.893, -0.795)
RIDGE_P = PT('in_up_03')  # Midpoint of the fender wedge's upper edge
# Rear shoulder (the raised "muscle line" above the SV lettering in photo 53): control points are a least-squares fit to
# 27 measured points along the shoulder, most of them within 5 mm
# Shoulder line from the rear quarter panel's lower front corner to the taillight's upper outer corner; its middle is 5
# cm above a straight line
RIDGE = [
    SAIL_B,
    (0.9346, 0.9013, -1.029),
    (0.9288, 0.9174, -1.155),
    (0.9152, 0.9350, -1.317),
    (0.8987, 0.9417, -1.500),
    (0.8841, 0.9314, -1.690),
    SL_END,
]
# Lower edge of the sail panel (a flat triangle), fading out toward the rear; a narrow upward-facing slope separates it
# from the shoulder line
FOLD = [
    PT('q_front_05'),
    (0.8885, 0.9100, -1.014),
    (0.8613, 0.9345, -1.155),
    (0.8265, 0.9536, -1.296),
    (0.7899, 0.9611, -1.450),
    (0.7650, 0.9496, -1.640),
    LID_M,
]
FENDER_M1 = [
    (1.005, 0.461, -0.9124),
    (1.001, 0.5016, -0.8367),
    (1.0061, 0.6014, -0.8265),
    (1.0085, 0.7107, -0.8091),
    (0.9905, 0.773, -0.9345),
    (0.9748, 0.8238, -1.1067),
    (0.982, 0.8376, -1.1996),
    (0.9764, 0.8482, -1.279),
    (0.971, 0.8577, -1.3719),
    (0.9662, 0.8609, -1.473),
    (0.9628, 0.8538, -1.5771),
    (0.9494, 0.831, -1.6781),
    (0.9659, 0.7851, -1.7454),
    (0.9609, 0.7255, -1.8085),
    (0.997, 0.6355, -1.7411),
]
FENDER_M2 = [
    (1.0007, 0.4515, -0.8945),
    (0.9925, 0.4643, -0.7273),
    (1.001, 0.5719, -0.6601),
    (1.0048, 0.7153, -0.5572),
    (0.9753, 0.7924, -0.7243),
    (0.9507, 0.8625, -0.9762),
    (0.9689, 0.8764, -1.1075),
    (0.9568, 0.889, -1.213),
    (0.9419, 0.8992, -1.3427),
    (0.9272, 0.9011, -1.4871),
    (0.9152, 0.8908, -1.6359),
    (0.8868, 0.8592, -1.7801),
    (0.9206, 0.8039, -1.8499),
    (0.9165, 0.7398, -1.9126),
    (0.9931, 0.6229, -1.732),
]
# Sharpness of the two shoulder lines: crisp at the front, rounder toward the rear
SHOULDER_CREASE = 0.45
SHOULDER_FADE = [1, 1, 0.9, 0.7, 0.45, 0.2, 0]
# Keep 10 points (the rear script relies on that count when pairing points). Inner paint edge = silver upper edge of the
# sail panel (measured q_top); farther in is the black side panel
PB = [px3(p) for p in [PT('q_t')] + PC('q_top') + [tuple(lerp(PT('q_top_06'), PB_END, 0.5)), PB_END]]
# Rear part of the red roof line (measured red_roof)
CREST = [
    px3(p)
    for p in [
        PT('red_roof_06'),
        PT('red_roof_05'),
        PT('red_roof_04'),
        PT('red_roof_03'),
        PT('red_roof_02'),
        PT('red_roof_00'),
    ]
]
# Top edge of the side intake slot (measured in_slot, smoothed): sweeps from the door's upper rear tip up to the sail
# panel's front edge; the slot lies between it and the fender's upper edge
SLOT_IN = [PT('in_tip'), (0.915, 0.745, -0.27), (0.893, 0.80, -0.43), (0.868, 0.862, -0.60), PT('q_front_04')]
BAND_LO = row([SD4, (0.868, 0.862, -0.60), (0.842, 0.880, -0.735), BAND_C], 5)
BAND_HI = row([SD0, PT('waist_01'), PT('waist_00'), BAND_B], 5)
# Crease sharpness of the rear fender's arch trim line and wedge edge (kept lower for softer transitions, less like
# joined flat plates)
FENDER_CREASE = 0.8
SHELF_E = [
    SEAM_B,
    (0.840, 0.4390, -0.3450),
    (0.8285, 0.4040, -0.3780),
    (0.8255, 0.3740, -0.4095),
    (0.8290, 0.3555, -0.4420),
    (0.8455, 0.3440, -0.4820),
    (0.8720, 0.3366, -0.5240),
    (0.9000, 0.3325, -0.5600),
]


# ↑ Lower edge of the black intake opening (triangulated from photos 28 + 44, error 0.3 mm; it also lines up when
# projected onto photo 33): straight down along the front edge → rounded corner → almost level, rearward and outward,
# ending behind the lower tip of the fender
def rear_fender():
    """Rear fender: a flange around the wheel arch + one large, gently curved surface. The sail panel above it is a
    single, almost flat triangular face (upper edge against the black roof band, front edge along the black gap),
    creased on every side
    """
    outer = (
        [(640, 620, 1.0), px3(IN_BL), px3(PT('in_front_03')), px3(IN_U), px3(RIDGE_P)]
        + [px3(p) for p in RIDGE]
        + [px3(TL_FRONT), px3(RS_TOP), px3(PT('red_ra'))]
    )
    ths = [13, 22, 35, 48, 60, 72, 79, 86, 93, 100, 107, 114, 123, 133, 143]
    xs = [1.0, 1.008, 1.015] + [1.017] * 10 + [1.01, 1.0]
    rows = polar(WR, 130, 145, ths, xs, [o[:2] for o in outer], [o[2] for o in outer], bulge=0.003)
    # Arch edge and outer ring of the flat flange follow the measured points: radius and x at the same polar angle
    cy, cz = 0.370, -1.3895
    ar = PC('arch_r')
    fo = PC('flare_o')

    def ring(curve, p, r_end):
        an = lambda q: np.degrees(np.arctan2(q[1] - cy, -(q[2] - cz)))
        A_ = np.array([an(q) for q in curve])
        o_ = np.argsort(A_)
        R_ = np.array([np.hypot(q[1] - cy, q[2] - cz) for q in curve])
        a = an(p)
        r = np.interp(a, A_[o_], R_[o_])
        x = np.interp(a, A_[o_], np.array(curve)[o_, 0])
        return (x, cy + r * np.sin(np.radians(a)), cz - r * np.cos(np.radians(a)))

    for k in range(len(ths)):
        rows[1][k] = ring(fo, rows[1][k], 0.446)
        rows[0][k] = ring(ar, rows[0][k], 0.400)
    rows = [rows[0], rows[1], np.array(FENDER_M1), np.array(FENDER_M2), rows[-1]]
    rows[-1][5:12] = RIDGE
    rr = PT('red_r')
    ss = PC('red_sill')
    ib = PT('in_bot_04')
    # Point on the side skirt red line at z
    RL = lambda z: np.array(at_z([rr] + ss[:4] + [PT('dr_rb')], z)) + (0, 0.002, 0)
    o0 = sp(640, 620, 1.0)
    tip = RL(-0.455)
    # Lower front corner of the fender: narrows from the intake's lower rear tip forward along in_bot to a thin edge
    # that merges into the side skirt red line (upper edge shares control points with the arch patch)
    shelf = [[RL(o0[2]) - (0, 0.004, 0), RL(-0.64), RL(-0.575), RL(-0.51), tip], [o0, IN_BL, PT('in_bot_02'), ib, tip]]
    # Last three columns are welded to the fender's lower edge; the outer border is a rounded edge
    E = np.array(SHELF_E)
    O = np.array([RL(z) for z in (-0.172, -0.23, -0.29, -0.345, -0.40, -0.455, -0.505, -0.555)])
    O[0] = door()['patches'][0]['G'][0][0]
    O[6] = ib
    O[7] = PT('in_bot_02')
    F = np.vstack(
        [[SEAM_F, (0.862, 0.364, -0.285), (0.846, 0.362, -0.345)], [lerp(E[k], O[k], 0.12) for k in range(3, 8)]]
    )
    mf = lerp(O, F, 0.5) + (-0.002, -0.005, 0)
    mf[0] = seam_flare()
    mf[6] = (0.962, 0.334, -0.513)
    mf[7] = (0.966, 0.340, -0.572)
    F[6] = (0.902, 0.335, -0.521)
    F[7] = (0.932, 0.334, -0.567)
    # Silver step below the intake: outer edge = side skirt red line, inner edge = SHELF_E (lower edge of the black
    # opening), front edge = rear shut line of the door
    ramp = [O, mf, F, E]
    # Lower corner of the fender just ahead of the rear wheel: narrow strip between the arch edge and the side skirt red
    # line
    up_ = [np.array(rows[k][0]) for k in range(5)]
    low = [[np.minimum(RL(q[2]) - (0, 0.002, 0), (9, q[1] - 0.001, 9)) for q in up_[:4]] + [shelf[0][0]], up_]
    top = np.array(row(S(*PB), 7))  # Upper edge of the sail panel = measured q_top
    # Sloped painted ledge with the fuel filler cap, below the rear quarter window (continues the door's shoulder
    # surface smoothly up and back); its rear edge is cut at an angle, and a black air duct separates it from the sail
    # panel
    band = [BAND_LO, lerp(BAND_LO, BAND_HI, 0.5) + (0.003, 0.003, 0), BAND_HI]
    return dict(
        mat='M_paint',
        group='body',
        patches=[
            dict(G=rows, cr=[1, 3], crv=FENDER_CREASE),
            dict(G=shelf, cr=[1], crv=0.5, fade=[0, 0, 1, 1, 1]),
            dict(G=ramp),
            dict(G=low),
            dict(G=[top, FOLD, RIDGE], cr=[1, 2], crv=SHOULDER_CREASE, fade=SHOULDER_FADE),
            dict(G=band),
        ],
    )


# ============================== Front fender ==============================
# Points written as tri((side pixel), (front pixel)) are triangulated from side photo 33 + front photo 41
# Lower end of the A-pillar red line (measured); from here the hood red line runs via red_top and bends toward the front
# of the car
A_BASE = PT('red_a0')
# Shared front-end points: values solved jointly from 9 photos (error about 5 mm)
# Headlight rear tip, DRL junction, inner corner of the red line, inner end of the DRL's horizontal arm
P_TIP = (0.900, 0.671, 1.785)
P_J = (0.811, 0.454, 2.142)
P_I = PT('red_in')
DRL_IN = (0.480, 0.428, 2.331)
P_LOW = tri((1575, 668), (1384, 787))
P_LIP = tri((1560, 705), (1416, 844))
# Red line between the hood and the fender (measured red_hood)
RED_HOOD = [A_BASE, PT('red_top'), PT('hs_e')] + PC('red_hood') + [P_I]
E_HL = [P_TIP, (0.791, 0.634, 1.929), (0.685, 0.590, 2.074), (0.565, 0.532, 2.225), P_I]  # Upper edge of the headlight
# Where the front wheel arch's upper edge meets the fender/cheek gap; the gap runs from here to the headlight's rear tip
# P_TIP (this stretch was once treated as headlight, which left a black triangular hole)
ARCH_J = (0.988, 0.658, 1.584)
NF = 7
# Front wheel arch edge (measured arch_fb / arch_ft): front shut line of the door → top of the arch → junction with the
# cheek (58°)
ARCH_E = [PT('dr_ft'), PT('arch_fb_03'), (0.994, 0.713, 1.39), PT('arch_ft_01'), (0.988, 0.658, 1.584)]
# Soft bulge 7 cm outside the wheel arch edge: distance from the edge, how far it bulges outward
ARCH_SOFT = 0.07
ARCH_BULGE = 0.006


def front_fender():
    """Front fender: red line → ridge (the only hard crease) → large smooth surface → soft bulge 7 cm outside the wheel
    arch → straight to the arch edge (one piece, no separate flange strip).
    There are 8 stations along the length of the car: the first 5 are on the wheel arch, the last 3 follow the
    headlight's upper edge to the inner corner of the front fascia.
    """
    n = 8
    cy, cz = 0.347, 1.3895
    red = row(RED_HOOD, n)
    # Fender ridge (side silhouette)
    ridge = row(
        S(
            (1240, 500, 0.87),
            (1290, 494, 0.89),
            (1335, 489, 0.90),
            (1400, 497, 0.905),
            (1447, 507, 0.89),
            (1500, 521, 0.82),
            (1560, 543, 0.70),
            (1620, 571, 0.56),
        )
        + [P_I],
        n,
    )
    lamp = [P_TIP, E_HL[2], P_I]
    edge = np.array(ARCH_E + lamp)
    soft = edge.copy()
    for k in range(5):
        d = np.array([0, edge[k][1] - cy, edge[k][2] - cz])
        d /= np.linalg.norm(d)
        soft[k] = edge[k] + d * ARCH_SOFT + (ARCH_BULGE, 0, 0)
    soft[0] = PT('seam_fr_04')
    soft[4] = lerp(soft[4], P_TIP, 0.25)
    # Rear edge = front shut line of the door (measured seam_fr), same points as the door's front edge
    ridge[0] = D5
    mid = lerp(ridge, soft, 0.5)
    mid[0] = PT('seam_fr_02')
    # Cheek and fender welded into one part: the ARCH_J → P_TIP edge shares vertices, leaving no wedge-shaped gap
    return dict(
        mat='M_paint',
        group='body',
        patches=[dict(G=[red, lerp(red, ridge, 0.5), ridge, mid, soft, edge], cr=[2], crv=0.85), cheek()['patches'][0]],
    )


# Silver tip of the fender (behind the DRL junction), rear end of the lower red line (calibrated values)
CHEEK_TIP = (0.859, 0.458, 2.094)
RED_LOW_END = (1.002, 0.164, 1.731)


def cheek():
    """Fender cheek: below the headlight, ahead of the front wheel"""
    ths = [58, 45, 32, 18, 5, -8, -24]
    xs = [1.0] * 7
    outer = [(1447, 540), (1500, 559), (1556, 580), (1610, 603), (1594, 634), (1575, 668), (1508, 695)]
    xo = [0.90, 0.90, 0.875, 0.833, 0.875, 0.908, 0.985]
    xs = [0.988] * 7
    G = polar(WF, 124.5, 146, ths, xs, outer, xo, bulge=0.0)
    G[-1][0] = ARCH_J
    G[0][0] = ARCH_J
    G[1][0] = ARCH_J
    G[2][0] = ARCH_J
    G[-1][1] = P_TIP
    G[-1][2] = PT('fd_up_03')
    G[2][1] = lerp(G[1][1], P_TIP, 0.5)
    G[2][2] = lerp(G[1][2], G[-1][2], 0.5)
    G[-1][3] = CHEEK_TIP
    G[-1][4] = PT('fd_lo_03')
    G[-1][5] = PT('fd_bf')
    # The lowest column collapses to the rear corner of the lower edge (the inner rings used to sit lower than the outer
    # ones, folding back and tearing a triangular hole)
    for k in range(len(G)):
        G[k][6] = PT('fd_br')
        # The lower edge is level (pixel y≈681 in photo 33); below it is the black base panel, which belongs to the
        # front end
    return dict(mat='M_paint', group='body', patches=[dict(G=G, cc=[3, 4], crv=0.7)])


# ============================== Hood, windshield, roof ==============================
# Symmetric parts: sym=True mirrors them and welds the halves together
# Hood centerline: rear edge = measured hood_r, front edge = measured nose_up (same height as the red line's inner
# corner; the front edge is level)
HOOD_C = [(0, 0.774, 1.748), (0, 0.700, 1.95), (0, 0.615, 2.178), (0, 0.485, 2.42), (0, 0.403, 2.548)]
# The two hood creases: x of the starting point, how far the crease is raised; bulge of the rear outer corner (between
# windshield corner and red line)
HOOD_FOLD_X = 0.318
HOOD_FOLD_H = 0.016
HOOD_CORNER_H = 0.007
HOOD_V = 1.0  # Crease sharpness of the V-shaped rise in the middle of the hood (a shallow one)


def hood_grid():
    return hood(full=True)


def hood(full=False):
    # Rear edge of the hood (measured hood_r); its outer corner is red_top
    hr = [(0, 0.774, 1.748)] + PC('hood_r') + [PT('red_top')]
    nu = [(0, 0.403, 2.548)] + PC('nose_up') + [P_I]

    def on(curve, x):
        return min(
            (
                [abs(a[0] * (1 - t) + b[0] * t - x), tuple(lerp(a, b, t))]
                for a, b in zip(curve[:-1], curve[1:])
                for t in np.linspace(0, 1, 11)
            ),
            key=lambda e: e[0],
        )[1]

    # Front and rear edges land on the measured lines
    c = row(HOOD_C, N)
    r = row(RED_HOOD[1:], N)
    t = np.linspace(0, 1, N)
    m = c + (r - c) * np.interp(t, [0, 0.5, 1], [0.66, 0.74, 0.80])[:, None]
    m[-1] = on(nu, m[-1][0])
    m[0] = on(hr, m[0][0])
    # Two creases: from x≈±0.32 at the windshield's lower edge forward and slightly outward (measured in photo 31: .363
    # at z=1.87, .395 at 1.99, .418 at 2.19); placed first on the straight line from centerline to outer side (no fold
    # at all); always inside m, otherwise the faces at the front corner fold over themselves
    xv = np.minimum(
        np.interp(t, [0, 0.5, 1], [HOOD_FOLD_X, HOOD_FOLD_X + 0.098, 0.32]),
        m[:, 0] * np.interp(t, [0, 0.5, 1], [0.9, 0.84, 0.6]),
    )
    v = c + (m - c) * (xv / m[:, 0])[:, None]
    # Raise the crease a little over the rear half; it fades out halfway along the hood
    v[:, 1] += HOOD_FOLD_H * np.clip(1 - t / 0.55, 0, 1)
    v[0] = on(hr, v[0][0]) + np.array([0, HOOD_FOLD_H * 0.5, 0])
    # Slight bulge at the rear outer corner (between the windshield corner and the red line)
    m[1:, 1] += HOOD_CORNER_H * np.clip(1 - t[1:] / 0.3, 0, 1)
    if full:
        return [c, v, m, r]
    return dict(
        mat='M_gloss',
        group='body',
        sym=True,
        patches=[dict(G=[c, v, m, r], cr=[1], crv=HOOD_V, fade=[1, 0.95, 0.8, 0.45, 0.12, 0, 0, 0])],
    )


# A-pillar red line = side edge of the windshield (measured red_ap; 2.8 cm outboard of and 1.2 cm above the v2 contract
# hard points)
APIL = [PT('red_a0')] + PC('red_ap') + [(0.612, 1.118, 0.42)]
# Red line on the roof side rail (measured red_mid → outer end of the rear roof seam → red_roof_07)
ROOF_RAIL = PC('red_mid') + [PT('rs_o'), PT('red_roof_07')]
# Where the roof's rear edge meets the red line (the engine cover runs rearward from here)
ROOF_CORNER = PT('red_roof_06')


def smooth_rail(P, w, lam=1e-3, g=np.linspace(1.29, -0.67, 197)):
    """Smooth a series of points as two curves x(z) and y(z) (least squares with a second-difference penalty). Each
    measured point is off by a few mm, so connecting them directly gives a wavy line, most visible from straight
    ahead
    """
    P = np.array(P, float)
    h = g[0] - g[1]
    n = len(g)
    D = np.zeros((n - 2, n))
    M = np.zeros((len(P), n))
    for i in range(n - 2):
        D[i, i : i + 3] = np.array([1, -2, 1]) / h**2
    for k, z in enumerate(P[:, 2]):
        t = (g[0] - z) / h
        i = min(int(t), n - 2)
        M[k, i], M[k, i + 1] = 1 - t + i, t - i
    K = M.T @ (np.array(w, float)[:, None] * M) + lam * h * D.T @ D
    f = [np.linalg.solve(K, M.T @ (np.array(w) * P[:, c])) for c in (0, 1)]
    return [(float(np.interp(-z, -g, f[0])), float(np.interp(-z, -g, f[1])), float(z)) for z in P[:, 2]]


# At most 8 mm from the measured points; both ends stay fixed
_rail = smooth_rail(APIL + ROOF_RAIL + [ROOF_CORNER], [30] + [3] * 5 + [0.05] + [1] * len(ROOF_RAIL) + [30])
APIL, ROOF_RAIL = [APIL[0]] + _rail[1:7], _rail[7:-1]
# Lower edge of the windshield (measured cowl_g)
WS_BASE = [(0, 0.805, 1.623), (0.34, 0.81, 1.61), (0.60, 0.803, 1.46), APIL[0]]
# Upper edge of the windshield (measured ws_top: y≈1.127 in the middle, not lower than the sides)
WS_TOP = [(0, 1.128, 0.513), (0.187, 1.127, 0.506), (0.42, 1.122, 0.47), APIL[-1]]


def windshield():
    b = row(WS_BASE, 7)
    t = row(WS_TOP, 7)
    G = [lerp(b, t, k) for k in np.linspace(0, 1, 7)]
    side = row(APIL, 7)
    for i in range(7):
        G[i][-1] = side[i]
        G[i][:, 1] += 0.018 * np.sin(np.pi * i / 6) * np.linspace(1, 0, 7) ** 0.5
    return dict(mat='M_glass', group='body', sym=True, gap=0.0, depth=0, patches=[dict(G=G)])


def cowl():
    """Gloss black cover panel between the hood's rear edge and the windshield's lower edge (photos 31, 34, 41: most of
    it, toward the front, is flat and as glossy as the hood; near the windshield it dips to make room for the wipers)
    """
    h = row([HOOD_C[0]] + PC('hood_r') + [PT('red_top'), A_BASE], 7)
    b = row(WS_BASE, 7)
    m1, m2 = lerp(h, b, 0.58), lerp(h, b, 0.66)
    m1[:, 1] += 0.002
    m2[:, 1] -= 0.020
    return dict(mat='M_gloss', group='body', sym=True, gap=0, depth=0, patches=[dict(G=[h, m1, m2, b], cr=[1])])


DLO = [
    (0.62, 0.984, -0.146),
    (0.605, 0.999, -0.027),
    (0.60, 1.004, 0.133),
    (0.605, 1.00, 0.239),
    (0.61, 0.986, 0.345),
    (0.625, 0.964, 0.451),
    (0.65, 0.932, 0.556),
    (0.68, 0.889, 0.66),
    # Side window daylight opening (clockwise from upper rear to lower rear): upper edge = GL_LINE, lower edge =
    # measured beltline waist
    (0.881, 0.764, 0.661),
    (0.864, 0.789, 0.411),
    (0.852, 0.807, 0.234),
    (0.827, 0.839, -0.025),
    (0.803, 0.862, -0.134),
]
# Lower front corner of the side window: in photos 53 and 14 the glass reaches the mirror foot
GLASS_F = (0.893, 0.752, 0.823)
# Upper rear corner of the door opening (measured hard point) = upper rear corner of the door glass; behind it is the
# fixed rear quarter window
DOOR_TOP_R = (0.62, 1.006, -0.234)
GL_LINE = [
    PT('gl_rt'),
    PT('gl_top_01'),
    PT('gl_top_02'),
    PT('gl_top_03'),
    PT('gl_top_04'),
    PT('gl_top_05'),
    PT('gl_top_06'),
    PT('gl_top_07'),
    PT('gl_top_08'),
    PT('gl_top_09'),
    (0.7125, 0.9890, 0.6800),
    PT('gl_ap_02'),
    PT('gl_ap_03'),
    PT('gl_ap_04'),
    PT('gl_ap_05'),
    PT('gl_ap_06'),
    (0.8170, 0.8372, 1.1100),
    (0.8385, 0.8035, 1.2000),
]
# ↑ Upper edge of the side window glass = lower edge of the black trim strip (measured gl_top + gl_ap), rear → front, up
# to the fender's upper edge. The glass outline triangulated from open-door photos 14 + 23 differs from it by 1 cm (the
# glass drops slightly by itself when the door opens)
# Stations of the black side rail (z on the glass line)
FR_Z = [1.200, 1.130, 1.019, 0.898, 0.774, 0.640, 0.501, 0.366, 0.229, 0.091, -0.046, -0.140]


def gl(z):
    return np.array(at_z(GL_LINE, z))


def frame():
    """Black side rail: red roof line → center seam of the trim strip → upper edge of the side window glass (the two
    gray bands in photos 33 and 53). The front end closes at the fender's upper edge, the rear end above the rear
    quarter window
    """
    red = [A_BASE] + APIL[1:] + ROOF_RAIL
    g = np.array([gl(z) for z in FR_Z] + [GL_LINE[0], lerp(GL_LINE[0], SAIL_T, 0.5), SAIL_T, SAIL_T])
    a = np.array(
        [A_BASE]
        + [
            at_z(red, z)
            for z in (1.185, 1.063, 0.930, 0.800, 0.662, 0.520, 0.384, 0.245, 0.105, -0.034, -0.130, -0.236, -0.340)
        ]
        + [ROOF_RAIL[-1], ROOF_CORNER]
    )
    up = np.array([0.45, 0.75, 1] + [1] * 10 + [0.8, 0.3, 0.3])[:, None]
    t = g + up * (-0.004, 0.0145, 0)
    t[-2:] = lerp(g[-2:], a[-2:], 0.2)
    m = lerp(a, t, 0.5) + (0.004, 0.004, 0)
    m[-1] = lerp(a[-1], t[-1], 0.5)
    return dict(mat='M_gloss', group='body', patches=[dict(G=[a, m, t, g], cr=[2], crv=0.8)])


# Lower edge of the interior trim strip (same as Lw in cabin/trim.py): front → rear
LW = (
    [(0.7533, 0.830, 1.060), (0.740, 0.838, 0.980), (0.722, 0.853, 0.890), (0.705, 0.868, 0.800)]
    + DLO[7::-1]
    + [DOOR_TOP_R]
)


def frame_in():
    """Black window frame behind the glass: runs inward from the glass's upper edge to the interior trim strip (with the
    door closed it shows through the glass as a black border; with the door open it is the top of the door opening)
    """
    lo = np.array(LW)
    hi = np.array([gl(z + 0.035) for z in lo[:-1, 2]] + [GL_LINE[0]]) - (0.012, 0.004, 0)
    hi[-1, 2] = lo[-1, 2]
    return dict(mat='M_black', group='body', gap=0, depth=0, level=1, patches=[dict(G=[hi, lerp(hi, lo, 0.5), lo])])


SAIL_Z = 1.060  # z of the front end of the triangular mirror panel; the small black piece ahead of it stays on the body


def sail_panel():
    """Black triangular panel that carries the side mirror: front edge of the glass → upper front corner of the door.
    Rises with the door (photos 23, 46)
    """
    hi = np.array([gl(z) for z in (0.768, 0.860, 0.960, SAIL_Z)]) - (0.003, 0.004, 0)
    lo = np.array([GLASS_F, lerp(GLASS_F, D5, 0.35), lerp(GLASS_F, D5, 0.7), D5]) - (0.003, 0, 0)
    return dict(
        mat='M_gloss',
        group='door',
        gap=0.001,
        depth=0.006,
        chamfer=0.0015,
        level=1,
        patches=[dict(G=[hi, lerp(hi, lo, 0.5) + (0.003, 0.002, 0), lo])],
    )


def sail_rest():
    """Small black piece ahead of the triangular panel that stays on the body, between the door's upper front corner,
    the side rail and the fender's upper edge
    """
    e = lerp(D5, A_BASE, np.array([0, 0.4, 0.77])[:, None])
    h = np.array([gl(z) for z in (SAIL_Z + 0.003, 1.130, 1.200)]) - (0.003, 0.004, 0)
    return dict(mat='M_gloss', group='body', gap=0, depth=0, level=1, patches=[dict(G=[h, e])])


def quarter():
    """Small fixed quarter window behind the side window (tinted glass)"""
    # Front edge against the rear edge of the door glass, lower edge on the painted band below the window
    f = np.array(GL_LINE[0]) - (0, 0.001, 0.008)
    q = [[f, lerp(f, SAIL_T, 0.5), SAIL_T], [SD0, PT('waist_00'), BAND_B]]
    return dict(mat='M_glass_tint', group='body', gap=0, depth=0, level=1, patches=[dict(G=q)])


def roof():
    """Roof (gloss black, from measurements): a flat-bottomed channel in the center; from the inner edge ch_in at its
    floor a slope rises to the outer edge ch_out (2–3 cm higher), then the surface falls gently to the red line on the
    side rail. The two edges are crisp, everything else is smooth
    """
    n = 7
    ci = [(0.292, 1.126, 0.50)] + PC('ch_in')[::-1] + [PT('re_i')]
    co = [(0.330, 1.125, 0.49), (0.318, 1.160, 0.36), (0.316, 1.173, 0.19)] + PC('ch_out')[::-1] + [PT('re_o')]
    la = row(ci, n)
    lb = row(co, n)
    l0 = la.copy()
    l0[:, 0] = 0
    l0[0] = WS_TOP[0]
    l2 = row([APIL[-1]] + ROOF_RAIL + [ROOF_CORNER], n)
    lm = lerp(lb, l2, 0.5)
    lm[:, 1] += 0.003
    return dict(mat='M_gloss', group='body', sym=True, patches=[dict(G=[l0, la, lb, lm, l2], cr=[1, 2])])


# ============================== Engine cover, rear deck, rear end ==============================
CR_END = (0.402, 0.912, -2.025)
# ============================== Side skirt, vane behind the front wheel ==============================
# Side skirt red line (measured red_sill, front → rear)
SK_TOP = [px3(p) for p in [PT('dr_fb')] + PC('red_sill')[::-1] + [PT('red_r')]]
# How far the lower half of the side skirt tucks inward (it faces the ground, so it looks very dark in photos)
SKIRT_IN = 0.075
SKIRT_LIP = 0.008  # Width of the upward-facing surface on the side skirt's lower lip
# 3D points of the side skirt red line as (z, x, y), rear → front
RED_LOW = sorted((p[2], p[0], p[1]) for p in [PT('dr_fb')] + PC('red_sill') + [PT('red_r')])
red_low = lambda z: np.array(
    [float(np.interp(z, [p[0] for p in RED_LOW], [p[k] for p in RED_LOW])) for k in (1, 2)] + [z]
)
# Height of the door's lower edge / the sill's outer edge (photo 14: .232 at z=0, .225 at z=.66); below the red line, by
# 4 cm at the rear end and almost flush at the front end
SILL_Y = lambda z: 0.232 - 0.0107 * z
# z of the door's rear shut line at the red line and at the sill's outer edge (photo 33: it crosses the red line and
# keeps running diagonally down)
DOOR_CUT = (-0.172, -0.150)
SKIRT_Z = [0.683, 0.560, 0.420, 0.280, 0.140, 0, DOOR_CUT[1], -0.300, -0.450, -0.620, -0.800, -0.972]


def skirt():
    """Side skirt: a short vertical face right below the red line (the stretch under the door moves with the door, see
    door_low), then it tucks inward on the way down, with a protruding carbon fiber blade at the very bottom
    """
    # Along the door, the upper edge is the sill's outer edge
    r = np.array([red_low(z) for z in SKIRT_Z])
    a = r - (0.006, 0.022, 0)
    k = 7
    a[:k, 1] = np.minimum(a[:k, 1], [SILL_Y(z) for z in SKIRT_Z[:k]])
    # Black slope tucking inward (faces down, no reflections)
    b = a.copy()
    b[:, 0] -= SKIRT_IN
    b[:, 1] = np.maximum(r[:, 1] - 0.132, 0.160)
    # Narrow upward-facing surface on the lower lip (only a thin bright line in the photos)
    c = b.copy()
    c[:, 0] += SKIRT_LIP
    c[:, 1] = 0.152
    # The outer face is vertical, then folds under the car
    d = c.copy()
    d[:, 1] = 0.122
    e = d.copy()
    e[:, 0] -= 0.09
    t = r[k - 1 :].copy()
    t[0] = red_low(DOOR_CUT[0])
    return dict(mat='M_carbon', group='body', patches=[dict(G=[a, b, c, d, e], cr=[1, 2, 3]), dict(G=[t, a[k - 1 :]])])


def door_low():
    """Black border at the very bottom of the door, below the red line: the lower edge is flat; it is 4 cm tall at the
    rear end and gets narrower toward the front
    """
    r = np.array([red_low(z) for z in SKIRT_Z[:7]])
    r[-1] = red_low(DOOR_CUT[0])
    a = np.array([(red_low(z)[0] - 0.0055, min(SILL_Y(z) + 0.0015, red_low(z)[1] - 0.004), z) for z in SKIRT_Z[:7]])
    return dict(
        mat='M_carbon', group='door', gap=0, depth=0.030, chamfer=0.001, patches=[dict(G=[r - (0.001, 0.001, 0), a])]
    )


# Rear edge of the vane (top → bottom)
VANE_R = [
    (0.979, 0.559, 1.000),
    (0.977, 0.5585, 0.970),
    (0.977, 0.5530, 0.9545),
    (0.978, 0.539, 0.9455),
    (0.978, 0.520, 0.939),
    (0.9785, 0.475, 0.898),
    (0.980, 0.431, 0.857),
    (0.984, 0.385, 0.818),
    (0.987, 0.338, 0.779),
    (0.990, 0.292, 0.740),
    (0.990, 0.227, 0.684),
    (0.990, 0.2076, 0.6857),
    (0.986, 0.171, 0.7047),
]
# Front edge (along the front wheel arch)
VANE_F = [
    (0.9825, 0.5585, 1.058),
    (0.982, 0.554, 1.0565),
    (0.981, 0.547, 1.0545),
    (0.979, 0.536, 1.0515),
    (0.977, 0.5195, 1.047),
    (0.9745, 0.4718, 1.036),
    (0.9724, 0.4225, 1.025),
    (0.9725, 0.3734, 1.022),
    (0.969, 0.3247, 1.022),
    (0.9645, 0.2761, 1.024),
    (0.960, 0.2285, 1.024),
    (0.958, 0.2076, 1.024),
    (0.955, 0.169, 1.022),
]
# Line where the edge wall behind the vane meets the door's silver surface (y, z)
VANE_S = [
    (0.560, 0.960),
    (0.549, 0.944),
    (0.526, 0.9192),
    (0.4854, 0.8829),
    (0.4454, 0.8458),
    (0.4041, 0.8103),
    (0.3616, 0.7763),
    (0.3178, 0.7439),
    (0.2718, 0.7149),
    (0.2386, 0.6813),
]


def vane():
    """Carbon fiber vane behind the front wheel: a flat plate standing 2–5 cm off the door, with a flat top and rounded
    corners (triangulated from photos 33, 53, 25, 06). It is part of the door and rises with it (photo 14)
    """
    f, a = np.array(VANE_R), np.array(VANE_F)
    return dict(
        mat='M_carbon',
        group='door',
        gap=0,
        depth=0.007,
        chamfer=0.0015,
        patches=[dict(G=[f, lerp(f, a, 0.33), lerp(f, a, 0.67), a])],
    )


def vane_x(y, z):
    """x of the vane's outer surface at (y, z)"""
    f, a = np.array(VANE_R)[::-1], np.array(VANE_F)[::-1]
    g = lambda P: np.array([np.interp(y, P[:, 1], P[:, k]) for k in (0, 2)])
    p, q = g(f), g(a)
    return float(p[0] + (q[0] - p[0]) * (z - p[1]) / (q[1] - p[1]))


# ============================== Side window glass ==============================
# Moves with the door
# Stations along the glass's upper edge; the lower edge matches the bottom edge of DLO
GLASS_Z = [-0.244, -0.140, -0.027, 0.133, 0.290, 0.450, 0.610, 0.768]


def door_glass():
    """Frameless glass: the upper edge follows the measurements (tucked a few mm behind the side rail trim strip), the
    rear edge is straight, the front edge slopes down to the mirror foot; the middle bulges outward by 8 mm
    """
    top = np.array([gl(z) for z in GLASS_Z]) - (0.005, 0.002, 0)
    b = [(0.786, 0.8805, -0.236)] + DLO[12:8:-1] + [DLO[8], GLASS_F]
    b.insert(4, lerp(DLO[10], DLO[9], 0.55))
    bot = np.array(b)
    f = lambda k: lerp(top, bot, k) + np.array([0.0065, 0.0045, 0]) * 4 * k * (1 - k)
    return dict(
        mat='M_glass',
        group='door',
        gap=0,
        depth=0,
        level=1,
        patches=[dict(G=[top, f(0.33), f(0.67), bot, bot + (0.012, -0.05, 0)])],
    )


def belt_seal():
    """Black seal along the bottom of the window: fills the space between the upper edge of the paint and the glass"""
    p = np.array(door()['patches'][0]['G'][-1])
    g = np.array(
        [at_z([(0.786, 0.8805, -0.236)] + DLO[12:7:-1] + [GLASS_F, lerp(GLASS_F, D5, 0.5), D5], z) for z in p[:, 2]]
    )
    p[0] = SD0
    g[0] = (0.783, 0.884, -0.252)
    return dict(
        mat='M_black',
        group='door',
        gap=0,
        depth=0,
        level=2,
        patches=[dict(G=[p - (0.004, 0.004, 0), lerp(p, g, 0.5) + (0, 0.001, 0), g + (0.003, 0.001, 0)])],
    )


# The panels of the front end (exterior_front/front.py) and of the rear end and engine cover (exterior_rear/rear.py) are
# registered by those two scripts
PANELS = dict(
    door=door,
    rear_fender=rear_fender,
    front_fender=front_fender,
    hood=hood,
    windshield=windshield,
    cowl=cowl,
    frame=frame,
    roof=roof,
    skirt=skirt,
    door_low=door_low,
    vane=vane,
    door_glass=door_glass,
    belt_seal=belt_seal,
    sail_panel=sail_panel,
    sail_rest=sail_rest,
    frame_in=frame_in,
    quarter=quarter,
)
DOUBLE = ['vane', 'door_low', 'sail_panel', 'frame_in', 'belt_seal']  # Thin sheets that need both sides
# Parts whose back is visible from inside or through an opening: add a black backing
BACKED = ['roof', 'frame', 'hood', 'rear_fender', 'front_fender']
# These large surfaces get 3 levels of subdivision, the rest default to 2
L3 = ['door', 'rear_fender', 'front_fender', 'hood', 'roof', 'windshield', 'frame']


def register(panels, double=(), backed=(), level3=()):
    PANELS.update(panels)
    DOUBLE.extend(double)
    BACKED.extend(backed)
    L3.extend(level3)


def panels():
    d = {k: f() for k, f in PANELS.items()}
    for k in L3:
        d[k].setdefault('level', 3)
    return d


def all_curves():
    out = {}
    for name, p in panels().items():
        for i, pa in enumerate(p['patches']):
            G = np.asarray(pa['G'], float)
            for r in range(len(G)):
                out[f'{name}{i}r{r}'] = G[r]
            out[f'{name}{i}c0'] = G[:, 0]
            out[f'{name}{i}c1'] = G[:, -1]
    return out
