"""Pixel table of the feature points on the exterior.
Each point: name -> (note, {photo: (pixel x, pixel y)}, {fixed coordinates})
  - An m after the photo number means the pixel shows the matching point on the car's right side (feature points are
    always stored for the left side, +x). 33 is a side photo of the right side, so its keys are all '33m'.
  - Two or more photos -> triangulation; only one photo + a fixed x (or y/z) -> intersect the view ray with that plane;
    no photo -> use the fixed coordinates directly (contract hard-point table).
Axes: x left, y up, z forward (m). After changing pixels, run
  bpy tri.py tri
to locate the points again; the result is written to points.json. Only tri.py and solve2.py read it: the parts
themselves are built from fpts.py and exterior_body/lines.py.
"""


def S(note, px, py, x):
    return (note, {'33m': (px, py)}, {'x': x})  # Pixel in side photo 33 + estimated x


# 3D coordinates given directly (contract hard-point table v2)
def D(note, x, y, z):
    return (note, {}, {'x': x, 'y': y, 'z': z})


def F(note, px, py, z):
    return (note, {'41': (px, py)}, {'z': z})  # Pixel in front photo 41 + estimated z


P = {
    # ---------- Matching points for solving the cameras ----------
    'hubF': (
        'front wheel, center of the center lock',
        {'33m': (1383.2, 646), '53m': (1574, 665), '25': (1085.4, 663.3)},
        {},
    ),
    'hubR': (
        'rear wheel, center of the center lock',
        {'33m': (473.6, 644.4), '53m': (884, 683.5), '25': (1497, 613.3), '38m': (884, 669.6)},
        {},
    ),
    'dr_rb': (
        'door, lower rear corner (shut line meets red line)',
        {'33m': (872, 673.3), '53m': (1230, 711), '38m': (1224, 620)},
        {'x': 0.97},
    ),
    'dr_fb': ('door, lower front corner', {'33m': (1153, 687), '53m': (1427.5, 717), '25': (1220, 696.7)}, {'x': 0.98}),
    'dr_ft': (
        'door, upper front corner (tip of the black panel behind the front wheel)',
        {'33m': (1286, 568), '53m': (1515, 589)},
        {'x': 0.98},
    ),
    'in_tip': (
        'side intake, front tip B (top of the rear door edge)',
        {'33m': (891, 537.3), '53m': (1232, 555), '38m': (1220, 461.6)},
        {'x': 0.97},
    ),
    'in_rb': (
        'side intake, lower rear tip D (bottom of the front edge of the rear fender)',
        {'33m': (721.7, 623.3), '53m': (1106, 656), '25': (1409.6, 607), '38m': (1100, 594.4)},
        {'x': 0.99},
    ),
    'red_r': (
        'side skirt red line, rear end (ahead of the rear wheel arch)',
        {'33m': (609, 619), '53m': (1020, 652), '25': (1457.5, 599), '38m': (1024, 616)},
        {'x': 1.0},
    ),
    'fin_o': ('outer diffuser fin, rearmost tip', {'33m': (200, 600), '53m': (522, 643), '38m': (538.4, 652)}, {}),
    'sv_f': ('SV mark on the rear fender, front tip', {'33m': (590, 474), '53m': (985, 474), '38m': (980, 448)}, {}),
    'sv_r': (
        'SV mark on the rear fender, rear tip',
        {'33m': (374, 486.5), '53m': (777.5, 487.5), '38m': (780, 508)},
        {},
    ),
    'red_ra': (
        'rear bumper red line meets the rear wheel arch',
        {'33m': (362, 565), '53m': (782.5, 587.5), '38m': (777.6, 622.4)},
        {},
    ),
    'mk_f': ('front side marker light, front tip', {'33m': (1548, 606), '25': (966.7, 625)}, {}),
    'mk_r': ('front side marker light, rear tip', {'33m': (1500, 601), '25': (1016.7, 614.6)}, {}),
    'lip_rr': (
        'lower front bumper red line, rear end (below and ahead of the front wheel arch)',
        {'33m': (1500, 705), '25': (1025, 749)},
        {},
    ),
    # ---------- Front end: headlights, red lines ----------
    'red_in': (
        'front red line, inner corner (hood line meets lower line)',
        {'33m': (1686.5, 612), '25': (640.4, 648), '41': (1153.3, 730)},
        {'x': 0.395},
    ),
    'red_top': ('hood red line, upper end (fender / A-pillar base)', {'41': (1345, 533.3)}, {'z': 1.243}),
    'red_lo': ('lower red line, outer lower corner (bumper corner)', {'33m': (1608, 704), '41': (1416.7, 840)}, {}),
    'drl_y': ('DRL, Y junction', {'33m': (1612, 602.3), '25': (866.7, 633.3), '41': (1360, 700)}, {'x': 0.841}),
    'drl_up': ('DRL, top of the vertical arm', {'33m': (1536, 546), '25': (977, 537.5), '41': (1363.3, 611.7)}, {}),
    'drl_in': (
        'DRL, inner end of the horizontal arm',
        {'33m': (1666.7, 613), '25': (700, 641), '41': (1198.3, 720)},
        {},
    ),
    'drl_lo': ('DRL, bottom of the lower arm', {'33m': (1575, 673), '25': (921, 698), '41': (1390, 796.7)}, {}),
    'hl_top': (
        'headlight, upper outer corner (front end of the fender ridge)',
        {'33m': (1530, 542), '41': (1376.7, 596.7)},
        {},
    ),
    'fd_crest': ('front fender, where the ridge leaves the red line', {'41': (1358, 553)}, {'z': 1.38}),
    # ---------- Taillights / exhaust ----------
    'tl_y': (
        'taillight, Y junction',
        {'38m': (589.6, 525.6), '53m': (578, 503), '30': (535.4, 456.2), '30m': (1400, 456.2)},
        {},
    ),
    'tl_in': (
        'taillight, inner end of the horizontal bar',
        {'38m': (458.4, 509.6), '53m': (452.3, 503), '30': (720, 457.7), '30m': (1200, 457.7)},
        {},
    ),
    'tl_up': (
        'taillight, outer upper tip',
        {'38m': (688, 509.6), '53m': (685.8, 490.4), '30': (466, 430.8), '30m': (1452.3, 432.3)},
        {},
    ),
    'tl_lo': (
        'taillight, outer lower tip',
        {'38m': (652, 557.6), '53m': (647.3, 528.8), '30': (460, 492.3), '30m': (1456, 492.3)},
        {},
    ),
    'exh_c': (
        'hexagonal exhaust tip, center',
        {
            '38m': (384, 500),
            '38': (300, 477.6),
            '53m': (380, 500.8),
            '53': (301.2, 500.8),
            '30': (853.8, 457.7),
            '30m': (1066, 457.7),
        },
        {},
    ),
}


def R(note, px, py, z):
    return (note, {'30': (px, py)}, {'z': z})  # Pixel in rear photo 30 + estimated z


P.update(
    {
        # ---------- Windshield / A-pillar / roof (contract hard-point table v2) ----------
        'ws_b0': D('windshield, lower edge, center', 0, 0.805, 1.47),
        'ws_b1': D('windshield, lower edge, halfway', 0.45, 0.818, 1.415),
        'ap0': D('windshield, lower corner = A-pillar base', 0.79, 0.82, 1.28),
        'ap1': D('A-pillar red line', 0.747, 0.88, 1.129),
        'ap2': D('A-pillar red line', 0.715, 0.93, 1.0),
        'ap3': D('A-pillar red line', 0.685, 0.98, 0.86),
        'ap4': D('A-pillar red line', 0.649, 1.03, 0.709),
        'ap5': D('A-pillar red line', 0.617, 1.07, 0.561),
        'ap6': D('A-pillar top = windshield upper corner', 0.593, 1.10, 0.415),
        'rr1': D('roof edge red line', 0.60, 1.118, 0.293),
        'rr2': D('roof edge red line', 0.60, 1.127, 0.133),
        'rr3': D('roof edge red line', 0.60, 1.130, -0.026),
        'rr4': D('roof edge red line', 0.60, 1.125, -0.186),
        'rr5': S('roof edge red line (above the tip of the rear quarter panel)', 790, 399, 0.60),
        'rr6': S('roof, rear corner (end of the black roof)', 723, 405, 0.60),
        'ws_t0': D('windshield, upper edge, center', 0, 1.108, 0.30),
        'ws_t1': D('windshield, upper edge, halfway', 0.32, 1.107, 0.335),
        'rf_c1': D('roof, highest point on the center line', 0, 1.145, 0.10),
        'rf_c2': D('roof, rear part of the center line (slightly concave)', 0, 1.138, -0.30),
        'rf_c3': D('roof, rear edge, center', 0, 1.10, -0.66),
        'rf_m1': D('roof at x=0.32, front', 0.32, 1.146, 0.10),
        'rf_m2': D('roof, raised ridge at the rear', 0.32, 1.165, -0.45),
        'rf_m3': D('roof, rear edge', 0.35, 1.116, -0.655),
        # ---------- Side window daylight opening (contract hard-point table) ----------
        'gw0': D('side window, upper rear', 0.62, 0.984, -0.146),
        'gw1': D('side window, upper edge', 0.605, 0.999, -0.027),
        'gw2': D('side window, highest point', 0.60, 1.004, 0.133),
        'gw3': D('side window, upper edge', 0.605, 1.00, 0.239),
        'gw4': D('side window, upper edge', 0.61, 0.986, 0.345),
        'gw5': D('side window, upper edge', 0.625, 0.964, 0.451),
        'gw6': D('side window, upper edge', 0.65, 0.932, 0.556),
        'gw7': D('side window, upper front', 0.68, 0.889, 0.66),
        'gw8': D('side window, lower front', 0.80, 0.757, 0.661),
        'gw9': D('beltline', 0.81, 0.78, 0.411),
        'gw10': D('beltline', 0.815, 0.80, 0.234),
        'gw11': D('beltline', 0.82, 0.832, -0.025),
        'gw12': D('side window, lower rear', 0.80, 0.871, -0.134),
        # ---------- Door ----------
        'd_top': D('door, top front (side mirror base)', 0.90, 0.748, 0.938),
        'd_rt': D('door, upper rear corner', 0.90, 0.88, -0.295),
        'd_k': S('door, kink K in the rear edge (below the shoulder line)', 803, 504, 0.93),
        'd_a': S(
            'intake, upper rear corner A (rear door edge meets the front edge of the rear fender)', 818.3, 531, 0.965
        ),
        'd_g': S('door, point G where the lower rear edge meets the front edge of the intake', 852, 630, 0.93),
        'in_c': S('intake, lower front corner C', 801.7, 638.3, 0.975),
        'c1_m': S('door, upper crease C1, midpoint', 1090, 556, 0.985),
        'c2_f': S('door, lower crease C2, front end (at the black panel)', 1170, 665, 0.985),
        'c2_m': S('door, lower crease C2, midpoint', 1023, 651.7, 0.995),
        'in_bm': S('intake, midpoint of the front edge (rear door edge), curving inward', 868, 585, 0.885),
        # ---------- Rear quarter area ----------
        # Shoulder strip, upper intake slot, rear quarter window
        'q_t': S('rear quarter panel, front tip T (below the roof red line)', 787, 414, 0.61),
        'q_s1': S('rear quarter panel, lower front kink S1', 690, 453, 0.80),
        'q_j': S('rear quarter panel, point J where the shut line meets the upper intake slot', 645, 476, 0.90),
        'st_k': S('shoulder strip, lower edge, front end', 803, 503, 0.855),
        'st_j': S('shoulder strip, lower edge, rear end', 660, 470, 0.84),
        'f2_k': D('rear fender, front end of the upper edge (upper left of the intake)', 0.92, 0.752, -0.38),
        # ---------- Rear quarter panel ridge ----------
        # Red line, from the rear corner of the roof to the upper outer tip of the taillight
        'q_r2': S('rear quarter panel, ridge', 700, 410, 0.615),
        'q_r3': S('rear quarter panel, ridge', 600, 424, 0.64),
        'q_r4': S('rear quarter panel, ridge', 520, 436, 0.67),
        'q_r5': S('rear quarter panel, ridge', 450, 447, 0.70),
        'q_r6': S('rear quarter panel, ridge', 380, 460, 0.735),
        'q_r7': S('rear quarter panel, ridge (ahead of the taillight)', 323, 473, 0.77),
        # ---------- Rear wheel arch ----------
        'w_t': S('rear wheel arch, bright edge meets the quarter panel shut line', 552, 520, 1.005),
        'q_p1': S('rear quarter panel, midpoint of the shut line', 600, 496, 0.965),
        # ---------- Rear end, from the side ----------
        'rb_1': S('rear bumper red line, kink', 280, 522, 0.87),
        'rb_0': S('rear bumper red line, upper end (lower tip of the taillight)', 252, 501, 0.80),
        'bk_top': S('rear bumper, black side face, rearmost top', 228, 505, 0.72),
        'bk_mid': S('rear bumper, black side face, rear fold', 212, 565, 0.78),
        'fin_t': S('outer fin, upper front', 262, 551, 0.70),
        'fin_b': S('outer fin, lower front', 249, 671, 0.70),
        'df_r': S('diffuser floor, rear edge', 250, 672, 0.60),
        'df_f': S('diffuser floor, front edge (behind the rear wheel)', 340, 687, 0.60),
        'dk_r': S('rear deck, rear edge', 236, 470, 0.45),
        'dk_f': S('rear deck, front edge', 323, 473, 0.45),
        # ---------- Side skirt ----------
        'sk_1': S('side skirt red line', 690, 638, 1.0),
        'sk_2': S('side skirt red line', 800, 661.7, 0.985),
        'sk_3': S('side skirt red line (below the door)', 1056.7, 678.3, 0.975),
        'sk_b0': S('side skirt, black lower edge, rear', 610, 703, 0.99),
        'sk_b1': S('side skirt, black lower edge, front', 1160, 716, 0.98),
        # ---------- Front fender ----------
        'fc_1': S('front fender, ridge', 1300, 495, 0.885),
        'fc_2': S('front fender, ridge, highest point', 1360, 491.5, 0.875),
        'fc_3': S('front fender, ridge', 1420, 498, 0.878),
        'fc_4': S('front fender, ridge', 1467, 511, 0.885),
        'a_fm': S('front wheel arch, bright edge meets fender crease Cm', 1450, 541.7, 0.97),
        'bp_b': S('black panel behind the front wheel, lower rear corner', 1265, 702, 0.97),
        # ---------- Front end ----------
        'nose_c': D('hood, front edge, center', 0, 0.378, 2.575),
        'nose_m': D('hood, front edge, halfway', 0.22, 0.384, 2.555),
        'hood_m': F('hood red line, midpoint', 1249, 631.5, 1.87),
        'bl_t': S('silver blade below the bumper, outer end of the upper edge', 1583, 668, 0.90),
        'lip_c': D('front splitter, front edge, center', 0, 0.13, 2.53),
        'lip_m': D('front splitter, front edge', 0.45, 0.13, 2.50),
        'lip_o': D('front splitter, outer corner', 0.88, 0.13, 2.16),
        'fa_c': D('black front face, lower edge, center (below the license plate)', 0, 0.17, 2.60),
        'fa_m': D('black front face, lower edge', 0.40, 0.19, 2.53),
        # ---------- Rear end, from behind ----------
        'ex_t': R('exhaust surround, outer corner of the upper edge', 814, 411.5, -2.33),
        'ex_s': R('exhaust surround, side tip', 752, 453.8, -2.32),
        'ex_b': R('exhaust surround, outer corner of the lower edge', 790, 492.3, -2.33),
        'tb_t': R('body edge above the taillight (inner)', 721, 442, -2.22),
        'bs_o': R('rear bumper shelf, outer end', 406, 619, -2.05),
        'bs_i': R('rear bumper shelf, inner fold', 690, 611.5, -2.30),
        'pl_t': R('rear license plate, upper outer corner', 802, 650, -2.335),
        'pl_b': R('rear license plate, lower outer corner', 802, 712, -2.335),
        'fin_i': R('inner fin, top', 698.5, 561.5, -2.30),
        'fin_o2': R('outer fin, top', 566, 561.5, -2.28),
    }
)

P.update(
    {
        # ---------- Red line on the hood ----------
        # Located from the silver/black boundary in side photo 33 together with the red line in front photo 41
        'red_c': D('hood red line, highest point = start of the fender ridge', 0.872, 0.81, 1.378),
        'rl_1': D('hood red line', 0.853, 0.789, 1.527),
        'rl_2': D('hood red line', 0.806, 0.749, 1.682),
        'rl_3': D('hood red line', 0.718, 0.673, 1.907),
        'rl_4': D('hood red line', 0.573, 0.538, 2.154),
        'rl_5': D('hood red line', 0.477, 0.451, 2.34),
        'hl_tip': D('headlight, inner tip (on the red line)', 0.445, 0.425, 2.41),
        'fe_1': D('fender, outer edge of the upper slope', 0.884, 0.762, 1.53),
        'fe_2': D('fender, outer edge of the upper slope', 0.896, 0.71, 1.70),
        # ---------- Hood centerline profile (upper black outline in side photo 33) ----------
        'hc_1': D('hood, center line', 0, 0.80, 1.56),
        'hc_2': D('hood, center line', 0, 0.748, 1.836),
        'hc_3': D('hood, center line', 0, 0.616, 2.18),
        'hc_4': D('hood, center line', 0, 0.50, 2.405),
    }
)
LINES = [
    ['red_top', 'red_in', 'red_lo', 'lip_rr'],
    ['drl_up', 'drl_y', 'drl_in'],
    ['drl_y', 'drl_lo'],
    ['tl_up', 'tl_y', 'tl_lo'],
    ['tl_y', 'tl_in'],
    ['dr_rb', 'dr_fb', 'dr_ft'],
    ['in_tip', 'in_rb', 'red_r'],
]
