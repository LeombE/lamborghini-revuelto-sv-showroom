"""Small triangulation tool: pick the same feature point once in each of two or more photos with solved cameras -> 3D
coordinates.
  bpy tri.py solve 53 '[[[x,y,z] or "<point name>", [px,py]], ...]'
      solve a camera (coordinates may be null) and write it to cams.json
  bpy tri.py tri
      recompute all feature points from the pixel table in features.py, print the residuals and write points.json
  bpy tri.py overlay 25 [x0 y0 x1 y1 zoom]
      draw the feature points and feature lines on the photo as a check
Coordinates: web coordinates (x left, y up, z forward). Feature points are always stored for the left side (+x); if the
pixel was picked on the right side, add m to the photo number (for example '33m').
"""

import json, os, subprocess, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
CAMS = os.path.join(HERE, 'cams.json')
PTS = os.path.join(HERE, 'points.json')
# Folder for photos and screenshots, see tools/env.sh
WORK = os.environ.get('WORK') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '.work')
REF = f'{WORK}/ref/p/'
W, H = 1920, 1080


def cams():
    return json.load(open(CAMS))


class Cam:
    def __init__(s, c):
        s.p = np.array(c['pos'], float)
        f = np.array(c['at'], float) - s.p
        s.f = f / np.linalg.norm(f)
        r = np.cross(s.f, [0, 1, 0])
        r /= np.linalg.norm(r)
        u = np.cross(r, s.f)
        co, si = np.cos(c.get('roll', 0)), np.sin(c.get('roll', 0))
        s.r = co * r + si * u
        s.u = -si * r + co * u
        s.k = H / 2 / np.tan(np.radians(c["fov"]) / 2)
        s.cx = c.get("cx", 0)
        s.cy = c.get("cy", 0)

    def proj(s, X):
        d = np.asarray(X, float) - s.p
        z = d @ s.f
        return np.stack([W / 2 + s.cx + s.k * (d @ s.r) / z, H / 2 + s.cy - s.k * (d @ s.u) / z], -1)

    def ray(s, px, py):
        d = s.f + s.r * (px - s.cx - W / 2) / s.k - s.u * (py - s.cy - H / 2) / s.k
        return s.p.copy(), d / np.linalg.norm(d)


MIR = np.array([-1.0, 1, 1])


def locate(picks, fix, C):
    """Locate a point in 3D. picks: {'33m': (px,py), '41': (px,py)}; fix: {'x': 0.9} fixes a coordinate. Returns (point,
    residual in pixels for each photo)
    """
    A = []
    b = []
    for k, (px, py) in picks.items():
        m = k.endswith('m')
        o, d = C[k.rstrip('m')].ray(px, py)
        if m:
            o, d = o * MIR, d * MIR
        Pm = np.eye(3) - np.outer(d, d)
        wgt = 1 / max(np.linalg.norm(o), 1)
        A.append(Pm * wgt)
        b.append(Pm @ o * wgt)
    for ax, v in fix.items() if len(picks) < 2 else []:
        e = np.zeros(3)
        e['xyz'.index(ax)] = 1
        A.append(e[None] * 30)
        b.append([v * 30])
    X = np.linalg.lstsq(np.vstack(A), np.concatenate([np.ravel(x) for x in b]), rcond=None)[0]
    res = {}
    for k, (px, py) in picks.items():
        q = C[k.rstrip('m')].proj(X * MIR if k.endswith('m') else X)
        res[k] = float(np.hypot(q[0] - px, q[1] - py))
    return X, res


def all_points(verbose=False):
    sys.path.insert(0, HERE)
    import features

    C = {k: Cam(v) for k, v in cams().items()}
    out = {}
    for name, (note, picks, fix) in features.P.items():
        picks = {k: v for k, v in picks.items() if k.rstrip('m') in C}
        if not picks:
            out[name] = [fix.get(a, 0) for a in 'xyz']
            continue
        if len(picks) + len(fix) < 2:
            print('!! not enough constraints:', name)
            continue
        X, res = locate(picks, fix, C)
        out[name] = [round(float(v), 4) for v in X]
        if verbose:
            print(
                f'{name:<22}{str(out[name]):<28}',
                ' '.join(f'{k}:{v:.0f}' for k, v in res.items()),
                '  <-- large residual' if max(res.values()) > 8 else '',
                ' ',
                note,
            )
    return out


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'solve':
        n = sys.argv[2]
        P = json.loads(sys.argv[3])
        known = json.load(open(PTS)) if os.path.exists(PTS) else {}
        for p in P:
            # A ~ after the name means the mirrored point on the right side
            if isinstance(p[0], str):
                m = p[0].endswith('~')
                q = list(known[p[0].rstrip('~')])
                p[0] = [-q[0], q[1], q[2]] if m else q
        o = subprocess.run(
            [sys.executable, os.path.join(HERE, '../../tools/solve_cam.py'), '--pts', json.dumps(P)],
            capture_output=True,
            text=True,
        ).stdout
        print(o)
        c = json.loads(o.split("--cam '")[1].split("'")[0])
        d = cams() if os.path.exists(CAMS) else {}
        d[n] = c
        json.dump(d, open(CAMS, 'w'), indent=1)
    elif cmd == 'ba':
        # Bundle adjustment: bpy tri.py ba 53 [fov=26] [pp=1] - solve this photo's camera; all feature points picked in
        # this photo are unknowns too, all other cameras stay fixed
        from scipy.optimize import least_squares
        import features

        n = sys.argv[2]
        kw = dict(a.split('=') for a in sys.argv[3:])
        fov = float(kw['fov']) if 'fov' in kw else None
        pp = kw.get('pp') == '1'
        cd = cams()
        C = {k: Cam(v) for k, v in cd.items() if k != n and ('use' not in kw or k in kw['use'].split(','))}
        names = [
            k
            for k, v in features.P.items()
            if any(q.rstrip('m') == n for q in v[1])
            and (v[2] or any(q.rstrip('m') in C for q in v[1]) or sum(q.rstrip('m') == n for q in v[1]) > 1)
        ]
        obsF = []
        obsN = []
        pri = []
        X0 = []
        for i, k in enumerate(names):
            note, picks, fix = features.P[k]
            oth = {q: v for q, v in picks.items() if q.rstrip('m') in C}
            for q, v in picks.items():
                (obsN if q.rstrip('m') == n else obsF).append((i, q, v)) if q.rstrip('m') in C or q.rstrip(
                    'm'
                ) == n else None
            for a, v in fix.items():
                pri.append((i, 'xyz'.index(a), v))
            if len(oth) + len(fix) >= 2:
                X0.append(locate(oth, fix, C)[0])
            elif oth:
                q, v = next(iter(oth.items()))
                o, d = C[q.rstrip('m')].ray(*v)
                o, d = (o * MIR, d * MIR) if q.endswith('m') else (o, d)
                X0.append(o + d * ((0.9 - o[0]) / d[0] if abs(d[0]) > 0.5 else np.linalg.norm(o)))
            else:
                X0.append(np.array([fix.get(a, 0.5) for a in 'xyz']))
        names1 = names
        X0 = np.array(X0)
        N = len(names)

        def camq(q):
            f = np.array([np.sin(q[3]) * np.cos(q[4]), np.sin(q[4]), np.cos(q[3]) * np.cos(q[4])])
            return Cam(dict(pos=q[:3], at=q[:3] + f * 6, fov=float(np.exp(q[6])), roll=q[5], cx=q[7], cy=q[8]))

        iN = np.array([i for i, k, v in obsN])
        mN = np.array([MIR if k.endswith('m') else [1, 1, 1] for i, k, v in obsN])
        uN = np.array([v for i, k, v in obsN], float)
        grp = {}
        for i, k, v in obsF:
            grp.setdefault(k, []).append((i, v))
        grp = [
            (
                C[k.rstrip('m')],
                MIR if k.endswith('m') else np.ones(3),
                np.array([i for i, v in g]),
                np.array([v for i, v in g], float),
            )
            for k, g in grp.items()
        ]
        iP = np.array([i for i, a, v in pri], int)
        aP = np.array([a for i, a, v in pri], int)
        vP = np.array([v for i, a, v in pri], float)

        def res(q):
            c = camq(q)
            X = q[9:].reshape(N, 3)
            r = [(c.proj(X[iN] * mN) - uN).ravel()]
            for cc, m, ii, uu in grp:
                r.append((cc.proj(X[ii] * m) - uu).ravel())
            if len(iP):
                r.append((X[iP, aP] - vP) / 0.02 * 4)
            return np.concatenate(r)

        # Step 1: solve the camera from several starting points on a reduced problem (each point has only one unknown,
        # its depth along the reference photo's view ray). Step 2: refine the full problem
        import ba

        ref = kw.get('ref', '33')
        P1 = []
        for i, k in enumerate(names):
            note, picks, fix = features.P[k]
            mine = [(q, v) for q, v in picks.items() if q.rstrip('m') == n][0]
            r_ = [(q, v) for q, v in picks.items() if q.rstrip('m') == ref]
            if not r_:
                continue
            flip = r_[0][0].endswith('m') != mine[0].endswith('m')
            sg = -1 if (mine[0].endswith('m')) else 1
            P1.append(
                [
                    k,
                    list(r_[0][1]),
                    list(mine[1]),
                    (abs(fix['x']) * sg if 'x' in fix else None),
                    'm' if (not mine[0].endswith('m')) != (not r_[0][0].endswith('m')) or True else '',
                ]
            )
            P1[-1][4] = (
                'm'
                if (r_[0][0].endswith('m') and not mine[0].endswith('m'))
                or (not r_[0][0].endswith('m') and mine[0].endswith('m'))
                else ''
            )
        c1 = ba.run(n, P1, ref, pp, fov)
        d = np.array(c1['at']) - c1['pos']
        d /= np.linalg.norm(d)
        e = 1e-6
        fv = c1['fov']
        xs = np.r_[1, 1, 1, 0.1, 0.1, 0.1, 0.2, 50, 50, np.full(N * 3, 0.1)]
        C1 = dict(C)
        C1[n] = Cam(c1)
        for i, k in enumerate(names):
            X0[i] = locate({q: v for q, v in features.P[k][1].items() if q.rstrip('m') in C1}, features.P[k][2], C1)[0]
        q0 = np.r_[
            c1['pos'],
            np.arctan2(d[0], d[2]),
            np.arcsin(d[1]),
            c1['roll'],
            np.log(fv),
            c1.get('cx', 0),
            c1.get('cy', 0),
            X0.ravel(),
        ]
        lo = np.r_[
            -60,
            0.02,
            -60,
            q0[3] - 1,
            -1.4,
            -0.35,
            np.log(fv) - e if fov else np.log(8),
            -600 if pp else -e,
            -400 if pp else -e,
            X0.ravel() - 1.5,
        ]
        hi = np.r_[
            60,
            40,
            60,
            q0[3] + 1,
            1.4,
            0.35,
            np.log(fv) + e if fov else np.log(90),
            600 if pp else e,
            400 if pp else e,
            X0.ravel() + 1.5,
        ]
        best = least_squares(
            res,
            np.clip(q0, lo + 1e-9, hi - 1e-9),
            bounds=(lo - 1e-8, hi + 1e-8),
            x_scale=xs,
            loss='soft_l1',
            f_scale=5,
            max_nfev=300,
        )
        q = best.x
        c = camq(q)
        X = q[9:].reshape(N, 3)
        f = c.f
        out = dict(
            pos=q[:3].round(4).tolist(),
            at=(q[:3] + f * 6).round(4).tolist(),
            fov=round(float(np.exp(q[6])), 3),
            roll=round(float(q[5]), 5),
        )
        if pp:
            out.update(cx=round(float(q[7]), 1), cy=round(float(q[8]), 1))
        for i, k in enumerate(names):
            print(
                f'{k:<10}{X[i].round(3).tolist()}',
                ' '.join(
                    f'{kk}:{np.linalg.norm(c.proj(X[i] * MIR if kk.endswith("m") else X[i]) - v):.0f}'
                    for ii, kk, v in obsN
                    if ii == i
                ),
            )
        print('cost', round(best.cost, 1), json.dumps(out))
        if kw.get('save', '1') == '1':
            cd[n] = out
            json.dump(cd, open(CAMS, 'w'), indent=1)
    elif cmd == 'tri':
        json.dump(all_points(True), open(PTS, 'w'), indent=0)
    elif cmd == 'overlay':
        from PIL import Image, ImageDraw
        import features

        n = sys.argv[2]
        C = Cam(cams()[n])
        pts = all_points()
        im = Image.open(REF + n + '.jpg').convert('RGB')
        box = list(map(float, sys.argv[3:8])) if len(sys.argv) > 7 else [0, 0, W, H, 1]
        k = box[4]
        im = im.crop(tuple(map(int, box[:4]))).resize((int((box[2] - box[0]) * k), int((box[3] - box[1]) * k)))
        d = ImageDraw.Draw(im)

        def pj(X):
            q = C.proj(X)
            return ((q[0] - box[0]) * k, (q[1] - box[1]) * k)

        for sgn, col in ((1, (0, 255, 0)), (-1, (255, 0, 255))):
            for line in getattr(features, 'LINES', []):
                xs = [pj(np.array(pts[a]) * [sgn, 1, 1]) for a in line if a in pts]
                d.line(xs, fill=col, width=1)
            for a, X in pts.items():
                x, y = pj(np.array(X) * [sgn, 1, 1])
                d.ellipse([x - 2, y - 2, x + 2, y + 2], outline=col)
        o = f'{WORK}/shots/front/g/ov_{n}.jpg'
        im.save(o, quality=88)
        print(o)
