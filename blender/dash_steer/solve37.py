"""Solve the camera of photo b37 (the whole steering wheel). Usage: python blender/dash_steer/solve37.py
Known: the circles of the rim centerline (radius 0.17) and of the outer contour (0.187), the red mark at 12 o'clock, the
two screws on the left of the instrument binnacle, the four corners of the center touchscreen. The steering wheel angle
rho is solved along with the camera.
"""

import json, numpy as np
from scipy.optimize import least_squares

W, H = 1920, 1080
C = np.array([0.37, 0.745, 0.44])
t = np.radians(22)
AY = np.array([0, np.sin(t), -np.cos(t)])
AZ = np.array([0, np.cos(t), np.sin(t)])
AX = np.array([1, 0, 0.0])


def circ(r, rho, n=720, y=0.0):
    ph = np.linspace(0, 2 * np.pi, n, endpoint=False) + rho
    return C + np.outer(r * np.sin(ph), AX) + np.outer(r * np.cos(ph), AZ) + y * AY


OUT = [
    (750, 118),
    (700, 147),
    (650, 185),
    (600, 235),
    (455, 500),
    (448, 600),
    (455, 700),
    (495, 800),
    (1050, 100),
    (1100, 125),
    (1150, 160),
    (1300, 330),
    (1335, 420),
    (1352, 500),
    (1357, 570),
    (1340, 700),
]
CEN = [(745, 165), (675, 218), (625, 272), (1000, 130), (1090, 160)]
RED = (870, 128)
# Symmetric material seams (upper carbon/grip, grip/lower corner, lower corner/flat bottom); angles, radius solved too
SEAM = [((600, 320), (1160, 175)), ((750, 970), (1290, 735)), ((975, 975), (1200, 880))]


def pt(r, ang):
    return C + r * np.sin(ang) * AX + r * np.cos(ang) * AZ


# Binnacle screws as modeled when this photo was solved: Fb-local (±0.1985, 0.0185, ±0.029 - 0.003), where Fb is the
# screen center (0.37, 0.785, 0.716) tilted back by 0.13. dash.py has moved them by a few mm since
tl = 0.13
FB = np.stack([[1, 0, 0], [0, np.sin(tl), -np.cos(tl)], [0, np.cos(tl), np.sin(tl)]], 1)
FO = np.array([0.37, 0.785, 0.716])
SCREW = [
    (FO + FB @ np.array([0.1985, 0.0185, 0.026]), (322, 382)),
    (FO + FB @ np.array([0.1985, 0.0185, -0.032]), (322, 478)),
]
tc = 0.72
cc = np.array([0, 0.676, 0.540])
up = np.array([0, np.cos(tc), np.sin(tc)])
CS = [
    (cc + np.array([-1, 0, 0]) * (u - 0.5) * 0.112 + up * (v - 0.5) * 0.180, p)
    for (u, v), p in (((0, 1), (1336, 332)), ((1, 1), (1500, 312)), ((1, 0), (1650, 640)), ((0, 0), (1490, 690)))
]


def basis(yaw, pitch, roll):
    f = np.array([np.sin(yaw) * np.cos(pitch), np.sin(pitch), np.cos(yaw) * np.cos(pitch)])
    r = np.cross(f, [0, 1, 0])
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    c, s = np.cos(roll), np.sin(roll)
    return f, c * r + s * u, -s * r + c * u


def proj(q, X):
    f, r, u = basis(*q[3:6])
    d = X - q[:3]
    z = np.maximum(d @ f, 1e-3)
    k = H / 2 / np.tan(np.radians(np.exp(q[6])) / 2)
    return np.stack([W / 2 + k * (d @ r) / z, H / 2 - k * (d @ u) / z], 1)


def near(q, curve, pts):
    rp = proj(q, curve)
    P = np.array(pts, float)
    k = np.linalg.norm(P[:, None] - rp[None], axis=2).argmin(1)
    return (rp[k] - P).ravel()


def res(q):
    rho = q[7]
    return np.concatenate(
        [
            near(q, circ(0.187, 0), OUT),
            near(q, circ(0.17, 0), CEN),
            (proj(q, circ(0.17, rho, 1)) - RED).ravel() * 2,
            (
                proj(
                    q, np.array([pt(0.17 if i < 2 else q[11], rho + sg * q[8 + i]) for i in range(3) for sg in (1, -1)])
                )
                - np.array(SEAM, float).reshape(-1, 2)
            ).ravel(),
            (proj(q, np.array([x for x, _ in SCREW])) - np.array([p for _, p in SCREW], float)).ravel() * 1.0,
            (proj(q, np.array([x for x, _ in CS])) - np.array([p for _, p in CS], float)).ravel() * 0.4,
        ]
    )


def run():
    best = None
    for yaw in np.linspace(-1.2, 1.2, 9):
        for dist, fov in ((0.5, 60), (0.8, 40), (1.3, 25)):
            f, *_ = basis(yaw, -0.2, 0)
            q0 = np.r_[C - f * dist, yaw, -0.2, 0, np.log(fov), 0, 0.8, 2.3, 2.8, 0.16]
            try:
                s = least_squares(res, q0, loss='soft_l1', f_scale=8, max_nfev=400)
            except Exception:
                continue
            if best is None or s.cost < best.cost:
                best = s
    q = best.x
    r = res(q)
    f, *_ = basis(*q[3:6])
    n = 2 * (len(OUT) + len(CEN))
    print('seam angles (deg)', np.degrees(q[8:11]).round(1).tolist(), 'radius at the flat bottom', round(q[11], 3))
    print(
        'rim errors (px)',
        np.linalg.norm(r[:n].reshape(-1, 2), axis=1).round(1).tolist(),
        'red mark / screw / center screen',
        np.abs(r[n:]).round(1).tolist(),
        'steering angle (deg)',
        round(float(np.degrees(q[7])), 1),
    )
    cam = dict(
        pos=q[:3].round(4).tolist(),
        at=(q[:3] + f * 6).round(4).tolist(),
        fov=round(float(np.exp(q[6])), 3),
        roll=round(float(q[5]), 5),
    )
    print("--cam '" + json.dumps(cam) + "'")
    return q, cam


if __name__ == '__main__':
    run()
