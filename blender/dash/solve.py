"""Solve the cameras of photos 50 / 19 (hard points v2). Usage: python blender/dash/solve.py
Known: the centerline of the steering wheel rim is a circle (center, radius 0.17, tilt 22°; the height of the flat
bottom is solved along with the camera). Several points picked along the middle of the rim tube in the photo must land
on the projected rim curve; the red mark at 12 o'clock is one exact point. The sizes of the center touchscreen and the
driver display are known; their positions and tilts are solved along with the camera.
"""

import json, numpy as np
from scipy.optimize import least_squares

W, H = 1920, 1080
C = np.array([0.37, 0.745, 0.44])
t = np.radians(22)
AY = np.array([0, np.sin(t), -np.cos(t)])
AZ = np.array([0, np.cos(t), np.sin(t)])
AX = np.array([1, 0, 0.0])
RC = 0.17


def wl(x, y, z, rho=0.0):
    # rho = rotation angle of the steering wheel, clockwise as seen from the front of the car
    c, s_ = np.cos(rho), np.sin(rho)
    return C + AX * (x * c + z * s_) + AY * y + AZ * (z * c - x * s_)


def rim(flat, n=400, rho=0.0):
    ph = np.linspace(0, 2 * np.pi, n, endpoint=False) + rho
    x, z = RC * np.sin(ph), RC * np.cos(ph)
    z = -flat + np.log1p(np.exp(110 * (z + flat))) / 110
    return C + np.outer(x, AX) + np.outer(z, AZ) + 0.004 * AY


def scr(xc, yc, zc, tilt, w, h, u, v):
    up = np.array([0, np.cos(tilt), np.sin(tilt)])
    return np.array([xc, yc, zc]) + np.array([-1, 0, 0]) * (u - 0.5) * w + up * (v - 0.5) * h


PH = {
    '50': dict(
        knobs=[(430, 545), (880, 540)],
        flag=(765, 912),
        red=(580, 114),
        rim=[
            (400, 186),
            (450, 155),
            (500, 132),
            (700, 116),
            (800, 155),
            (1002, 400),
            (1016, 550),
            (1006, 700),
            (950, 820),
            (765, 945),
            (550, 955),
            (275, 740),
            (202, 640),
            (222, 570),
        ],
        center=[((0, 1), (1099, 381)), ((1, 1), (1267, 370)), ((1, 0), (1395, 660)), ((0, 0), (1220, 695))],
        driver=[((1, 1), (725, 203)), ((1, 0), (739, 386))],
    ),
    '19': dict(
        knobs=[(627, 417), (812, 395)],
        flag=(800, 572),
        red=(661, 205),
        rim=[(539, 410), (870, 430), (750, 612), (661, 205)],
        center=[((0, 1), (875, 335)), ((1, 1), (927, 327)), ((1, 0), (1000, 450)), ((0, 0), (932, 467))],
        driver=[],
    ),
    '37': dict(
        knobs=[(740, 572), (1168, 535)],
        flag=(1085, 927),
        red=(868, 122),
        rim=[(1140, 185), (1305, 560), (1235, 770), (960, 965), (590, 850), (495, 600), (590, 350), (700, 200)],
        center=[((0, 1), (1340, 378)), ((1, 1), (1515, 335)), ((1, 0), (1650, 625)), ((0, 0), (1480, 672))],
        driver=[((1, 1), (975, 235)), ((1, 0), (985, 395))],
    ),
}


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


def run(name, fixed=None):
    P = PH[name]
    R = np.array(P['rim'], float)
    prior0 = (
        np.array([0.688, 0.559, 0.6, 0.793, 0.717, 0.17, 0.148, 0, 0.087, 0.005, 0.133])
        if fixed is None
        else np.array(fixed)
    )
    pw = (
        np.array([40, 40, 30, 40, 40, 30, 300.0, 0, 100, 100, 100])
        if fixed is None
        else np.r_[np.full(7, 3000.0), 0, 3000, 3000, 3000]
    )

    def res(q):
        rho = q[14]
        rp = proj(q, rim(q[13], rho=rho))
        d = np.linalg.norm(R[:, None] - rp[None], axis=2)
        k = d.argmin(1)
        out = [
            (rp[k] - R).ravel(),
            (proj(q, rim(q[13], rho=rho)[:1]) - P['red']).ravel() * 2,
            (
                proj(
                    q, np.array([wl(q[15], 0.02, q[16], rho), wl(-q[15], 0.02, q[16], rho), wl(0, 0.006, -q[17], rho)])
                )
                - np.array(P['knobs'] + [P['flag']], float)
            ).ravel(),
        ]
        X = [scr(0, q[7], q[8], q[9], 0.112, 0.180, *uv) for uv, _ in P['center']] + [
            scr(0.37, q[10], q[11], q[12], 0.292, 0.110, *uv) for uv, _ in P['driver']
        ]
        if X:
            out.append(
                (
                    proj(q, np.array(X)) - np.array([p for _, p in P['center']] + [p for _, p in P['driver']], float)
                ).ravel()
            )
        out.append((q[7:] - prior0) * pw)
        return np.concatenate(out)

    best = None
    for yaw in np.linspace(-1.2, 1.2, 9):
        for dist, fov in ((0.6, 60), (1.0, 40), (1.6, 25)):
            f, *_ = basis(yaw, -0.15, 0)
            q0 = np.r_[C - f * dist, yaw, -0.15, 0, np.log(fov), prior0]
            try:
                s = least_squares(res, q0, loss='soft_l1', f_scale=8, max_nfev=300)
            except Exception:
                continue
            if best is None or s.cost < best.cost:
                best = s
    q = best.x
    r = res(q)
    n = len(R)
    e = np.linalg.norm(r[: 2 * n].reshape(-1, 2), axis=1)
    f, *_ = basis(*q[3:6])
    print(name, 'rim point errors (px)', e.round(1).tolist(), 'others', np.abs(r[2 * n : -7]).round(1).tolist())
    print(
        '  center screen y, z, tilt',
        q[7:10].round(3).tolist(),
        ' driver display y, z, tilt',
        q[10:13].round(3).tolist(),
        ' flat bottom',
        round(q[13], 3),
        ' steering angle (deg)',
        round(float(np.degrees(q[14])), 1),
        ' knob x, z',
        q[15:17].round(3).tolist(),
        ' tricolor strip',
        round(q[17], 3),
    )
    cam = dict(
        pos=q[:3].round(4).tolist(),
        at=(q[:3] + f * 6).round(4).tolist(),
        fov=round(float(np.exp(q[6])), 3),
        roll=round(float(q[5]), 5),
    )
    print("  --cam '" + json.dumps(cam) + "'")
    return q, cam


if __name__ == '__main__':
    q, _ = run('50')
    run('19', q[7:])
    run('37', q[7:])
