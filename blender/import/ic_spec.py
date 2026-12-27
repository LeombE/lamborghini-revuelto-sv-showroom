"""Hard points from the contract (docs/CONTRACT.md, section 3), kept in this one place for the whole tool.
Wheels, door hinge axis and opening angle, steering wheel and the front and rear extremes are read straight from
js/config.js and follow contract changes automatically; everything else is changed here. All coordinates are web
coordinates (x left, y up, z forward).
"""

import os, re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
NUM = r'(-?[\d.]+)'
try:
    _js = open(os.path.join(ROOT, 'js', 'config.js'), encoding='utf-8').read()
except OSError:
    _js = ''


def _get(pat, default):
    m = re.search(pat, _js, re.S)
    return tuple(float(x) for x in m.groups()) if m else default


_w = {
    k: _get(rf'{k}:\s*\{{\s*x:\s*{NUM},\s*z:\s*{NUM},\s*r:\s*{NUM},\s*w:\s*{NUM}', d)
    for k, d in (('FL', (0.862, 1.3895, 0.347, 0.265)), ('RL', (0.835, -1.3895, 0.370, 0.345)))
}
W4 = ('FL', 'FR', 'RL', 'RR')
# Name -> (x, y, z, radius, width)
WHEELS = {k: ((1 if k[1] == 'L' else -1) * _w[k[0] + 'L'][0], _w[k[0] + 'L'][2], *_w[k[0] + 'L'][1:]) for k in W4}
WHEELBASE, LENGTH, WIDTH, HEIGHT, ZF, ZR = (
    _get(rf'{n}:\s*{NUM}', (d,))[0]
    for n, d in (
        ('wheelbase', 2.779),
        ('length', 4.947),
        ('width', 2.033),
        ('height', 1.16),
        ('zFront', 2.60),
        ('zRear', -2.335),
    )
)
_p = _get(rf'pivot:\s*\{{\s*L:\s*\[{NUM},\s*{NUM},\s*{NUM}', (0.9163, 0.6845, 1.0396))
PIVOT = {'L': _p, 'R': (-_p[0], *_p[1:])}
# Slanted axis the door opens about, right-handed; mirrored for the right door
_a = _get(rf'pivot:.*?axis:\s*\[{NUM},\s*{NUM},\s*{NUM}\]', (0.8627, -0.4884, 0.1312))
_n = sum(v * v for v in _a) ** 0.5
_a = tuple(v / _n for v in _a)
AXIS = {'L': _a, 'R': (_a[0], -_a[1], -_a[2])}
OPEN = _get(rf'pivot:.*?angle:\s*{NUM}', (1.0783,))[0]  # Fully open angle in rad
STEER = _get(rf'steering:\s*\{{\s*center:\s*\[{NUM},\s*{NUM},\s*{NUM}', (0.37, 0.745, 0.44))
STEER_TILT = _get(rf'tiltDeg:\s*{NUM}', (22.0,))[0]
EYE = _get(rf'eye:\s*\{{\s*L:\s*\[{NUM},\s*{NUM},\s*{NUM}', (0.37, 0.94, 0.02))

# Side outline of the door (z, y), following the shut line measured from photos in blender/exterior_body/lines.py. SKIN is
# the part below the beltline: the tip at the upper rear corner and the black piece inside the intake also move with the
# door, so the rear shut line first runs rearward and then comes back in.
SKIN = [
    (-0.285, 0.893),
    (-0.304, 0.891),
    (-0.346, 0.846),
    (-0.386, 0.800),
    (-0.342, 0.708),
    (-0.389, 0.625),
    (-0.301, 0.484),
    (-0.225, 0.365),
    (-0.196, 0.314),
    (-0.170, 0.264),
    (-0.150, 0.235),
    (0.683, 0.220),
    (0.722, 0.244),
    (0.880, 0.380),
    (0.995, 0.486),
    (1.097, 0.580),
    (0.998, 0.690),
    (0.957, 0.738),
]
# Above the beltline: the black triangular panel at the side mirror and the true edge of the glass (7 cm higher than the
# see-through area)
OUTLINE = SKIN + [
    (1.064, 0.853),
    (0.959, 0.901),
    (0.836, 0.950),
    (0.774, 0.972),
    (0.680, 0.991),
    (0.590, 1.013),
    (0.501, 1.034),
    (0.411, 1.051),
    (0.320, 1.062),
    (0.229, 1.069),
    (0.137, 1.072),
    (0.045, 1.072),
    (-0.047, 1.069),
    (-0.138, 1.063),
    (-0.247, 1.060),
    (-0.238, 0.887),
]
# Beltline: glass above, door skin below
BELT = [
    (1.10, 0.730),
    (0.957, 0.738),
    (0.820, 0.750),
    (0.600, 0.770),
    (0.300, 0.800),
    (0, 0.834),
    (-0.141, 0.861),
    (-0.274, 0.8925),
    (-0.406, 0.925),
]
# Vane behind the front wheel: on cars that have it, it moves with the door
VANE = [
    (0.683, 0.220),
    (0.707, 0.165),
    (1.026, 0.165),
    (1.028, 0.425),
    (1.050, 0.520),
    (1.062, 0.564),
    (0.995, 0.564),
    (0.945, 0.545),
    (0.900, 0.478),
    (0.780, 0.340),
]
# Cabin space: (z, roof height), (y, rear wall z), floor, front limit
ROOF, BACK, FLOOR, CABIN_FRONT = (
    [(-0.70, 1.08), (-0.2, 1.135), (0.28, 1.112), (0.9, 0.953), (1.45, 0.812)],
    [(0.2, -0.45), (0.95, -0.58)],
    0.15,
    1.35,
)
WING, EXHAUST = (0, 0.95, -2.10), (0, 0.755, -2.24)

# Where to put the empty nodes when no matching part is found, and which way the buttons face (tilt about X toward the
# rear, in rad)
SPOTS = {
    'btn_start': ((0, 0.473, 0.385), -0.30),
    'btn_lights': ((0.60, 0.659, 0.744), -1.45),
    'btn_hazard': ((0, 0.4685, 0.472), -0.25),
    'btn_ambient': ((-0.05, 0.4685, 0.472), -0.25),
    'btn_wing': ((0.05, 0.4685, 0.472), -0.25),
    'btn_R': ((0, 0.5015, 0.292), -0.45),
    'btn_P': ((0.022, 0.470, 0.205), 0.0),
    'btn_M': ((-0.022, 0.470, 0.205), 0.0),
}
HINGE = ((0, 0.498, 0.415), 0.30)  # Hinge of the start button's red flip cover (start_hinge): position, backward tilt
PEDALS = {'pedal_brake': (0.405, 0.165, 1.22), 'pedal_gas': (0.255, 0.165, 1.12)}
# Relative to the steering wheel center, in the wheel's own coordinates
ON_WHEEL = {
    'knob_drive': (-0.087, 0.009, -0.003),
    'knob_ev': (0.087, 0.009, -0.003),
    'paddle_L': (0.104, -0.044, -0.018),
    'paddle_R': (-0.104, -0.044, -0.018),
}
# (width, height), center, forward lean of the top edge
SCREEN = {
    'driver': ((0.292, 0.110), (0.37, 0.793, 0.717), -0.17),
    'center': ((0.112, 0.180), (0, 0.688, 0.559), -0.60),
    'passenger': ((0.225, 0.060), (-0.40, 0.756, 0.772), -0.45),
}
OTHER = {
    'mirror_L': (1.01, 0.81, 0.70),
    'mirror_R': (-1.01, 0.81, 0.70),
    'exhaust': EXHAUST,
    'engine': (0, 0.86, -1.21),
    'handle_L': (0.965, 0.70, -0.12),
    'handle_R': (-0.965, 0.70, -0.12),
    'handle_in_L': (0.749, 0.602, 0.655),
    'handle_in_R': (-0.749, 0.602, 0.655),
    'mirror_int': (0, 1.06, 0.36),
    'headliner': (0, 0, 0),
    'carpet': (0, 0, 0),
}
SEAT_X = 0.37
BUDGET = {'exterior': 380000, 'wheels': 260000, 'details': 200000, 'dash': 240000, 'cabin': 240000}
