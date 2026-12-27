"""Camera solver using the same model as tools/solve_cam.py, but also allowing a principal point offset (cx, cy) (needed
when a photo has been cropped).
  bpy solve2.py <photo> '[[[x,y,z],[px,py]],...]' [pp]
pp=1 also solves the principal point. The result goes to cams.json (cx, cy in pixels relative to the image center)
"""

import json, sys, os, numpy as np
from scipy.optimize import least_squares

HERE = os.path.dirname(os.path.abspath(__file__))
W, H = 1920, 1080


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
    return np.stack([W / 2 + q[7] + k * (d @ r) / z, H / 2 + q[8] - k * (d @ u) / z], 1)


def solve(P, pp=False, fov=None):
    U = np.array([p[1] for p in P], float)
    X = np.array([p[0] for p in P], float)
    best = None
    c0 = X.mean(0)
    for yaw in np.linspace(-np.pi, np.pi, 16, endpoint=False):
        for pitch in (-0.05, -0.3, -0.6):
            for dist, fv in ((5, 45), (9, 25), (16, 14)):
                if fov:
                    fv = fov
                f, *_ = basis(yaw, pitch, 0)
                q0 = np.r_[c0 - f * dist, yaw, pitch, 0, np.log(fv), 0, 0]
                e = 1e-6
                lo = np.r_[
                    -60,
                    0.02,
                    -60,
                    yaw - np.pi,
                    -1.4,
                    -0.35,
                    np.log(fv) - e if fov else np.log(6),
                    -600 if pp else -e,
                    -400 if pp else -e,
                ]
                hi = np.r_[
                    60,
                    40,
                    60,
                    yaw + np.pi,
                    1.4,
                    0.35,
                    np.log(fv) + e if fov else np.log(95),
                    600 if pp else e,
                    400 if pp else e,
                ]
                q0[1] = max(q0[1], 0.3)
                try:
                    s = least_squares(
                        lambda q: (proj(q, X) - U).ravel(),
                        q0,
                        bounds=(lo, hi),
                        x_scale=np.r_[1, 1, 1, 0.1, 0.1, 0.1, 0.2, 50, 50],
                        loss='soft_l1',
                        f_scale=6,
                        max_nfev=400,
                    )
                except Exception:
                    continue
                if best is None or s.cost < best.cost:
                    best = s
    q = best.x
    err = np.linalg.norm(proj(q, X) - U, axis=1)
    f, *_ = basis(*q[3:6])
    return dict(
        pos=q[:3].round(4).tolist(),
        at=(q[:3] + f * 6).round(4).tolist(),
        fov=round(float(np.exp(q[6])), 3),
        roll=round(float(q[5]), 5),
        cx=round(float(q[7]), 1),
        cy=round(float(q[8]), 1),
    ), err


if __name__ == '__main__':
    n = sys.argv[1]
    P = json.loads(sys.argv[2])
    pts = json.load(open(HERE + '/points.json')) if os.path.exists(HERE + '/points.json') else {}
    for p in P:
        if isinstance(p[0], str):
            m = p[0].endswith('~')
            q = list(pts[p[0].rstrip('~')])
            p[0] = [-q[0], q[1], q[2]] if m else q
    kw = dict(a.split('=') for a in sys.argv[3:])
    c, err = solve(P, pp=kw.get('pp') == '1', fov=float(kw['fov']) if 'fov' in kw else None)
    print('error', err.round(1).tolist(), 'rms', round(float(np.sqrt((err**2).mean())), 1))
    print(json.dumps(c))
    if kw.get('save', '1') == '1':
        d = json.load(open(HERE + '/cams.json'))
        d[n] = c
        json.dump(d, open(HERE + '/cams.json', 'w'), indent=1)
