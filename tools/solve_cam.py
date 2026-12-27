"""Solve the camera of a photo, then convert pixels in the photo to 3D coordinates on the car. Requires numpy and scipy.
1) Solve the camera: --pts '[[[x,y,z],[pixel x,pixel y]], ...]', at least 5 points; the more spread out, the more
   accurate. Write null for an uncertain coordinate and it is solved as well.
2) Measure: --pick '[["name",pixel x,pixel y,"x",-0.37], ...]' = the 3D coordinates of that pixel where it meets the
   plane x=-0.37 (the plane axis can be x/y/z)
3) If the camera is already known, there is no need to solve again: --cam '{"pos":..,"at":..,"fov":..,"roll":..}' --pick
   ...
The printed --cam can be passed straight to tools/glbview.cjs --photo to compare a photo overlay.
"""

import argparse, json, numpy as np
from scipy.optimize import least_squares

ap = argparse.ArgumentParser()
ap.add_argument('--size', default='1920x1080')
ap.add_argument('--pts')
ap.add_argument('--pick')
ap.add_argument('--cam')
a = ap.parse_args()
W, H = map(int, a.size.split('x'))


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


if a.pts:
    P = json.loads(a.pts)
    U = np.array([p[1] for p in P], float)
    X0 = np.array([[np.nan if v is None else v for v in p[0]] for p in P], float)
    free = np.argwhere(np.isnan(X0))
    X0 = np.nan_to_num(X0, nan=0.0)

    def full(v):
        X = X0.copy()
        for (i, j), t in zip(free, v[7:]):
            X[i, j] = t
        return X

    best = None
    solid = X0[[i for i in range(len(P)) if i not in set(free[:, 0])]] if len(free) < len(P) else X0
    c0 = solid.mean(0) if len(solid) else np.array([0, 0.5, 0])
    for yaw in np.linspace(-np.pi, np.pi, 24, endpoint=False):
        for dist, fov in ((5, 45), (9, 25), (16, 14)):
            f, *_ = basis(yaw, -0.08, 0)
            q0 = np.r_[c0 - f * dist, yaw, -0.08, 0, np.log(fov), np.zeros(len(free))]
            q0[1] = max(q0[1], 0.3)
            lo = np.r_[-60, 0.02, -60, yaw - np.pi, -1.3, -0.35, np.log(4), np.full(len(free), -2.7)]
            hi = np.r_[60, 40, 60, yaw + np.pi, 1.3, 0.35, np.log(95), np.full(len(free), 2.7)]
            try:
                s = least_squares(
                    lambda q: (proj(q, full(q)) - U).ravel(),
                    q0,
                    bounds=(lo, hi),
                    x_scale=np.r_[1, 1, 1, 0.1, 0.1, 0.1, 0.2, np.full(len(free), 0.3)],
                    loss='soft_l1',
                    f_scale=8,
                    max_nfev=300,
                )
            except Exception:
                continue
            if best is None or s.cost < best.cost:
                best = s
    q = best.x
    X = full(q)
    err = np.linalg.norm(proj(q, X) - U, axis=1)
    f, *_ = basis(*q[3:6])
    print('error per point (px)', err.round(1).tolist())
    if len(free):
        print('solved coordinates', {f'point {i} {"xyz"[j]}': round(float(X[i, j]), 3) for i, j in free})
    print(
        '--cam \''
        + json.dumps(
            dict(
                pos=q[:3].round(4).tolist(),
                at=(q[:3] + f * 6).round(4).tolist(),
                fov=round(float(np.exp(q[6])), 3),
                roll=round(float(q[5]), 5),
            )
        )
        + "'"
    )
else:
    c = json.loads(a.cam)
    p, t = np.array(c['pos'], float), np.array(c['at'], float)
    d = (t - p) / np.linalg.norm(t - p)
    q = np.r_[p, np.arctan2(d[0], d[2]), np.arcsin(d[1]), c.get('roll', 0), np.log(c['fov'])]
if a.pick:
    f, r, u = basis(*q[3:6])
    k = H / 2 / np.tan(np.radians(np.exp(q[6])) / 2)
    for n, px, py, ax, val in json.loads(a.pick):
        d = f + r * (px - W / 2) / k - u * (py - H / 2) / k
        i = 'xyz'.index(ax)
        t = (val - q[i]) / d[i]
        print(f'{n:<26}', (q[:3] + d * t).round(3).tolist())
