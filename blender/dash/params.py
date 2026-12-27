"""Parameters and screen frames shared by the three scripts for the front half of the cockpit (dash.py,
dash_steer/steering.py, dash_console/console.py).
"""

import os
from kit import *
from math import sin, cos, radians, pi  # noqa: F401 (the modules that import * from here use pi)

BLENDER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ================= Parameters =================
# Hard points from CONTRACT, screen positions from the solved cameras of photos 50 / 19
OUT = os.path.join(BLENDER, '..', 'assets', 'dash.glb')
# Hard points v2: shift of the whole group. All coordinates below are pre-shift; the shift is added at build time
SHIFT = V(0, 0.035, 0.07)
SW_SCALE = 0.170 / 0.1605  # Steering wheel enlarged to the new radius (rim centerline 0.17, outer radius 0.186)
FLOOR = 0.15 - 0.035  # The floor does not shift: floor height in pre-shift coordinates
EYE = V(0.37, 0.905, -0.05)  # Seated eye position (after the shift: (0.37, 0.94, 0.02))
SW_C, SW_TILT, SW_R = V(0.37, 0.71, 0.37), radians(22), 0.176  # Steering wheel center, tilt, outer radius
# Half-widths of the rim cross-section (radial / axial), distance from the flat bottom to the center
RIM_A, RIM_B, RIM_FLAT = 0.0155, 0.0175, 0.156
# Driver display: center, backward tilt, width and height
SCR_D = dict(c=V(0.37, 0.750, 0.646), tilt=0.13, w=0.292, h=0.110)
SCR_C = dict(c=V(0.0, 0.641, 0.470), tilt=0.72, w=0.112, h=0.180)  # Center touchscreen (portrait)
SCR_P = dict(c=V(-0.43, 0.721, 0.686), tilt=0.45, w=0.225, h=0.060)  # Passenger display
HALF = 0.735  # Half-width of the dashboard (the door trim surface is at 0.74)
START_C, START_A = V(0, 0.437, 0.315), 0.30  # Start button housing: center, rearward tilt
PEDAL = dict(gas=(0.255, FLOOR + 0.015, 1.05), brake=(0.405, FLOOR + 0.015, 1.15), rest=(0.585, FLOOR + 0.015, 1.04))
ALC, LTH, LL, CF, BLK, GLS, MET, BTN, LIT, RED, ST, AMB = (
    'M_alcantara',
    'M_leather',
    'M_leather_light',
    'M_int_carbon',
    'M_int_black',
    'M_int_gloss',
    'M_int_metal',
    'M_btn',
    'M_btn_lit',
    'M_start_red',
    'M_stitch',
    'M_ambient',
)
# The green of the tricolor stripe on the steering wheel
GREEN = 'M_flag_green'


def scr_frame(c, tilt):
    """Frame for the solid parts of a screen: y = screen normal (toward the viewer), z = up along the screen"""
    return (V(*c), np.stack([V(1, 0, 0), V(0, sin(tilt), -cos(tilt)), V(0, cos(tilt), sin(tilt))], 1))


def screen(name, c, tilt, w, h, lift=0.0018):
    """Separate screen plane: UV 0-1, u toward the viewer's right, v up; node orientation as in blockout
    (Ry(π)*Rx(-tilt))
    """
    o = cm.mesh(
        name,
        [(-w / 2, -h / 2, 0), (w / 2, -h / 2, 0), (w / 2, h / 2, 0), (-w / 2, h / 2, 0)],
        [(0, 1, 2, 3)],
        'M_' + name,
        uvs=[(0, 0), (1, 0), (1, 1), (0, 1)],
        smooth=False,
    )
    R = np.stack([V(-1, 0, 0), V(0, cos(tilt), sin(tilt)), V(0, sin(tilt), -cos(tilt))], 1)
    o.location = cm.B(V(*c) + R[:, 2] * lift + SHIFT)
    o.rotation_mode = 'QUATERNION'
    o.rotation_quaternion = Matrix(CM @ R @ CM.T).to_quaternion()
    return o


def match(p, n=36):
    """Resample an outline to n points, always starting at the bottom center, so that two outlines can be joined"""
    p = np.asarray(p, float)
    c = p.mean(0)
    k = int(np.argmin(abs(p[:, 0] - c[0]) + (p[:, 1] > c[1]) * 9))
    return resample(np.roll(p, -k, 0), n, True)
