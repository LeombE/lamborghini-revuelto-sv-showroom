"""Cameras solved from the reference photos, one per photo (web coordinates). The photos are $WORK/ref/p/<number>.jpg,
1920×1080.
"""

import numpy as np

W, H = 1920, 1080
CAMS = {
    # Joint calibration v3 (several photos solved together)
    '25': {"pos": [4.81329, 0.79082, 8.48352], "at": [1.75436, 0.68997, 3.32282], "fov": 18.8099, "roll": 0.00579},
    # Joint calibration v3 (several photos solved together)
    '38': {"pos": [-6.74988, 2.79072, -6.86647], "at": [-2.627, 1.27772, -2.77835], "fov": 18.0556, "roll": 0.00602},
    # Joint calibration v3 (several photos solved together)
    '53': {"pos": [-6.87287, 0.75035, -6.73665], "at": [-2.5182, 0.7344, -2.60911], "fov": 18.5713, "roll": 0.00331},
    # Joint calibration v3 (several photos solved together)
    '30': {"pos": [-0.00763, 1.21117, -11.8321], "at": [-0.00262, 0.88157, -5.84116], "fov": 10.5604, "roll": -0.00019},
    # Joint calibration v3 (several photos solved together)
    '33': {"pos": [-10.46705, 0.75482, 0.11491], "at": [-4.46724, 0.70776, 0.10321], "fov": 19.68, "roll": -0.00562},
    # Joint calibration v3 (several photos solved together)
    '41': {"pos": [-0.02846, 0.70418, 10.0378], "at": [-0.00328, 0.77267, 4.03824], "fov": 15.9165, "roll": -0.00932},
    # Joint calibration v3 (several photos solved together)
    '06': {"pos": [5.14829, 0.79824, 6.18181], "at": [1.1467, 0.67336, 1.71285], "fov": 23.8882, "roll": 0.00115},
    # Joint calibration v3 (several photos solved together)
    '45': {"pos": [-2.70037, 3.09668, -5.24662], "at": [0.06573, 0.3126, -0.70816], "fov": 28.0172, "roll": -0.00111},
    # Side view with the door open, same camera pose as 33
    '14': {"pos": [-10.46705, 0.75482, 0.11491], "at": [-4.46724, 0.70776, 0.10321], "fov": 19.68, "roll": -0.00562},
}


def basis(c):
    p, t = np.array(c['pos'], float), np.array(c['at'], float)
    f = (t - p) / np.linalg.norm(t - p)
    r = np.cross(f, [0, 1, 0])
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    cs, sn = np.cos(c.get('roll', 0)), np.sin(c.get('roll', 0))
    return p, f, cs * r + sn * u, -sn * r + cs * u, H / 2 / np.tan(np.radians(c['fov']) / 2)


def project(c, X):
    """3D points (N×3, web coordinates) → pixels (N×2)"""
    p, f, r, u, k = basis(c)
    d = np.atleast_2d(np.array(X, float)) - p
    z = np.maximum(d @ f, 1e-3)
    return np.stack([W / 2 + k * (d @ r) / z, H / 2 - k * (d @ u) / z], 1)


def ray(c, px, py):
    p, f, r, u, k = basis(c)
    d = f + r * (px - W / 2) / k - u * (py - H / 2) / k
    return p, d / np.linalg.norm(d)


def on_plane(c, px, py, axis, val):
    """Intersection of a pixel's view ray with the plane x/y/z = val"""
    p, d = ray(c, px, py)
    i = 'xyz'.index(axis)
    return p + d * (val - p[i]) / d[i]


def triangulate(obs):
    """Return the 3D point closest to all the view rays. obs = [(camera, pixel x, pixel y), ...]"""
    A = np.zeros((3, 3))
    b = np.zeros(3)
    for c, px, py in obs:
        p, d = ray(c, px, py)
        M = np.eye(3) - np.outer(d, d)
        A += M
        b += M @ p
    return np.linalg.solve(A, b)
