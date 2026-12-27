"""Project badges, license plates and lettering onto the body surface. The body can be any version of exterior.glb:
    body = Body('assets/exterior.glb')         # read the GLB and build a BVH for ray casts (web coordinates)
    place = draped(body, origin, U, V, N)      # cast plane coordinates (u, v) onto the body along -N
    place = from_camera(body, camera, mirror)  # cast photo pixels (px, py) onto the body along the camera's view rays
Without a body file, a proxy surface assembled from the hard-point table is used, so the script still produces a result.
"""

import bpy, math, os
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import common as C


class Body:
    def __init__(s, path=None):
        s.path = path if path and os.path.exists(path) else None
        verts, polys = [], []
        if s.path:
            bpy.ops.import_scene.gltf(filepath=s.path)
            dg = bpy.context.evaluated_depsgraph_get()
            for o in bpy.context.scene.objects:
                if o.type != 'MESH':
                    continue
                me = o.evaluated_get(dg).to_mesh()
                mw = o.matrix_world
                b = len(verts)
                verts += [Vector(C.T(mw @ v.co)) for v in me.vertices]
                polys += [tuple(b + i for i in p.vertices) for p in me.polygons]
            C.reset()  # The body is only needed for intersection tests and does not stay in the scene
        else:

            def quad(a, b, c, d):
                o = len(verts)
                verts.extend(Vector(p) for p in (a, b, c, d))
                polys.append((o, o + 1, o + 2, o + 3))

            for sx in (1, -1):  # Rear fender shoulder (sloped plane fitted to points measured in photo 33)
                quad((sx * 0.99, 0.70, -2.1), (sx * 0.99, 0.70, -0.8), (sx * 0.86, 1.0, -0.8), (sx * 0.86, 1.0, -2.1))
            quad((-0.7, 0.30, 2.56), (0.7, 0.30, 2.56), (0.7, 0.80, 1.47), (-0.7, 0.80, 1.47))  # Hood
            quad((-0.9, 0.12, 2.588), (0.9, 0.12, 2.588), (0.9, 0.30, 2.56), (-0.9, 0.30, 2.56))  # Front fascia
            quad(
                (-0.9, 0.50, -2.25), (0.9, 0.50, -2.25), (0.9, 0.90, -2.18), (-0.9, 0.90, -2.18)
            )  # Upper half of the tail
            quad(
                (-0.9, 0.15, -2.29), (0.9, 0.15, -2.29), (0.9, 0.50, -2.27), (-0.9, 0.50, -2.27)
            )  # Lower half of the tail
        s.bvh = BVHTree.FromPolygons(verts, polys, epsilon=0.0)
        s.n = len(polys)

    def ray(s, o, d, dist=20.0):
        """Return (hit point, normal, distance) or None"""
        p, n, i, t = s.bvh.ray_cast(Vector(o), Vector(d).normalized(), dist)
        return (p, n, t) if p is not None else None


class Stat:
    """Counts projection hits and misses, printed at the end as a check"""

    def __init__(s, name):
        s.name, s.hit, s.miss, s.last = name, 0, 0, None

    def __str__(s):
        return f'{s.name}: {s.hit} hits, {s.miss} misses' + (
            '' if s.last is None else f', last hit {tuple(round(c, 3) for c in s.last)}'
        )


def planar(origin, U, V, N):
    origin, U, V, N = Vector(origin), Vector(U), Vector(V), Vector(N)
    return lambda u, v, w=0.0: origin + U * u + V * v + N * w


def draped(body, origin, U, V, N, reach=0.4, stat=None, max_dev=0.08):
    """Press the plane of (u, v) onto the body along -N. A point stays on the reference plane if its ray misses, or if
    the hit is more than max_dev away from that plane (the ray went into a hole).
    """
    origin, U, V, N = Vector(origin), Vector(U).normalized(), Vector(V).normalized(), Vector(N).normalized()

    def place(u, v, w=0.0):
        q = origin + U * u + V * v
        r = body.ray(q + N * reach, -N, reach * 2)
        if r and abs((r[0] - q).dot(N)) <= max_dev:
            if stat:
                stat.hit += 1
                stat.last = r[0]
            return r[0] + N * w
        if stat:
            stat.miss += 1
        return q + N * w

    return place


def cam_ray(cam, px, py, size=(1920, 1080)):
    """Photo pixel -> view ray (same camera definition as tools/solve_cam.py)"""
    p, t = Vector(cam['pos']), Vector(cam['at'])
    f = (t - p).normalized()
    r = f.cross(Vector((0, 1, 0))).normalized()
    u = r.cross(f)
    c, s = math.cos(cam.get('roll', 0)), math.sin(cam.get('roll', 0))
    r, u = c * r + s * u, -s * r + c * u
    k = size[1] / 2 / math.tan(math.radians(cam['fov']) / 2)
    return p, (f + r * (px - size[0] / 2) / k - u * (py - size[1] / 2) / k).normalized()


def from_camera(body, cam, mirror=False, stat=None, size=(1920, 1080), fallback=None):
    """Cast photo pixels onto the body along their view rays. mirror=True mirrors the rays left to right (to place parts
    on the left from a photo of the right side).
    fallback(origin, direction) -> substitute point for a ray that misses
    """
    state = {'t': None}

    def place(px, py, w=0.0):
        o, d = cam_ray(cam, px, py, size)
        if mirror:
            o, d = Vector((-o.x, o.y, o.z)), Vector((-d.x, d.y, d.z))
        r = body.ray(o, d)
        if r:
            state['t'] = r[2]
            p = r[0]
            stat and setattr(stat, 'hit', stat.hit + 1)
            stat and setattr(stat, 'last', p)
        else:
            stat and setattr(stat, 'miss', stat.miss + 1)
            p = fallback(o, d) if fallback else o + d * (state['t'] or 7.0)
        return p - d * w

    return place
