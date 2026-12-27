"""Two-view bundle adjustment: with an already solved camera A (default 33) as the reference, each matching point is
picked once in A and once in the new photo; the new camera and the 3D coordinates of all points are then solved
together.
  bpy ba.py <new photo> '[[name, [pxA,pyA], [px,py], x prior or null, "m" (optional)], ...]'
      [ref=33] [pp=1] [fov=..] [save=1]
"m": the new photo shows the other side of the car (the view rays from A are mirrored left/right before use).
"""

import json, sys, os, numpy as np
from scipy.optimize import least_squares

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tri import Cam, cams, CAMS
from solve2 import basis, proj


def run(n, P, ref='33', pp=False, fov=None):
    A = Cam(cams()[ref])
    N = len(P)
    O = []
    D = []
    U = np.array([p[2] for p in P], float)
    pri = [p[3] if len(p) > 3 else None for p in P]
    for p in P:
        o, d = A.ray(*p[1])
        if len(p) > 4 and p[4] == 'm':
            o, d = o * [-1, 1, 1], d * [-1, 1, 1]
        O.append(o)
        D.append(d)
    O = np.array(O)
    D = np.array(D)
    t0 = np.array(
        [
            ((pr if pr is not None else np.sign(O[i][0] + D[i][0] * 7) * -0.9) - O[i][0]) / D[i][0] if True else 7
            for i, pr in enumerate(pri)
        ]
    )
    t0 = np.array([(pri[i] - O[i][0]) / D[i][0] if pri[i] is not None else np.linalg.norm(O[i]) for i in range(N)])

    def res(q):
        X = O + D * q[9:, None]
        r = (proj(q, X) - U).ravel()
        pr = [(X[i, 0] - pri[i]) / 0.03 * 4 for i in range(N) if pri[i] is not None]
        return np.r_[r, pr]

    best = None
    c0 = (O + D * t0[:, None]).mean(0)
    for yaw in np.linspace(-np.pi, np.pi, 16, endpoint=False):
        for pitch in (-0.05, -0.35):
            for dist, fv in ((6, 40), (9, 25), (14, 15)):
                if fov:
                    fv = fov
                f, *_ = basis(yaw, pitch, 0)
                q0 = np.r_[c0 - f * dist, yaw, pitch, 0, np.log(fv), 0, 0, t0]
                q0[1] = max(q0[1], 0.3)
                e = 1e-6
                lo = np.r_[
                    -60,
                    0.02,
                    -60,
                    yaw - np.pi,
                    -1.4,
                    -0.35,
                    np.log(fv) - e if fov else np.log(8),
                    -600 if pp else -e,
                    -400 if pp else -e,
                    t0 - 1.5,
                ]
                hi = np.r_[
                    60,
                    40,
                    60,
                    yaw + np.pi,
                    1.4,
                    0.35,
                    np.log(fv) + e if fov else np.log(90),
                    600 if pp else e,
                    400 if pp else e,
                    t0 + 1.5,
                ]
                try:
                    s = least_squares(
                        res,
                        q0,
                        bounds=(lo, hi),
                        x_scale=np.r_[1, 1, 1, 0.1, 0.1, 0.1, 0.2, 50, 50, np.full(N, 0.1)],
                        loss='soft_l1',
                        f_scale=5,
                        max_nfev=300,
                    )
                except Exception:
                    continue
                if best is None or s.cost < best.cost:
                    best = s
    q = best.x
    X = O + D * q[9:, None]
    err = np.linalg.norm(proj(q, X) - U, axis=1)
    f, *_ = basis(*q[3:6])
    c = dict(
        pos=q[:3].round(4).tolist(),
        at=(q[:3] + f * 6).round(4).tolist(),
        fov=round(float(np.exp(q[6])), 3),
        roll=round(float(q[5]), 5),
    )
    if pp:
        c.update(cx=round(float(q[7]), 1), cy=round(float(q[8]), 1))
    for i, p in enumerate(P):
        print(
            f'{p[0]:<14} {X[i].round(3).tolist()}  error {err[i]:.1f}px'
            + (f'  x prior {pri[i]}' if pri[i] is not None else '')
        )
    print('rms', round(float(np.sqrt((err**2).mean())), 2), json.dumps(c))
    return c


if __name__ == '__main__':
    kw = dict(a.split('=') for a in sys.argv[3:])
    n = sys.argv[1]
    c = run(
        n, json.loads(sys.argv[2]), kw.get('ref', '33'), kw.get('pp') == '1', float(kw['fov']) if 'fov' in kw else None
    )
    if kw.get('save', '1') == '1':
        d = cams()
        d[n] = c
        json.dump(d, open(CAMS, 'w'), indent=1)
