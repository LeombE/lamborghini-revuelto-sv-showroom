"""Views: first get an exact ID buffer that says which face each pixel shows, then color and label it with numpy.
The same ID buffers also tell which faces are visible from outside, whether they face the right way, where the screens
should go and whether the door skin covers everything.
"""

import atexit, json, os, shutil, subprocess, tempfile
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from ic_geom import compact, unit

NODE = shutil.which('node')
ORTHO = {
    'left': ((9, 0.6, 0), (0, 0.6, 0), (0, 1, 0), 2.0),
    'right': ((-9, 0.6, 0), (0, 0.6, 0), (0, 1, 0), 2.0),
    'front': ((0, 0.6, 9), (0, 0.6, 0), (0, 1, 0), 2.0),
    'rear': ((0, 0.6, -9), (0, 0.6, 0), (0, 1, 0), 2.0),
    'top': ((0, 9, 0), (0, 0, 0), (1, 0, 0), 2.7),
    'bottom': ((0, -9, 0), (0, 0, 0), (1, 0, 0), 2.7),
}
PERSP = {
    'front34': ((3.6, 1.6, 5.0), (0, 0.45, 0.2), 34),
    'rear34': ((-3.7, 1.7, -5.0), (0, 0.5, -0.2), 34),
    'driver': ((0.37, 0.94, 0.02), (0.30, 0.72, 0.74), 80),
    'passenger': ((-0.37, 0.94, 0.02), (-0.22, 0.68, 0.74), 80),
    'console': ((0.22, 0.98, -0.06), (0, 0.47, 0.42), 60),
    'seats': ((0.05, 1.0, 0.60), (0, 0.5, -0.3), 85),
    'doorcard': ((-0.25, 0.88, 0.1), (0.78, 0.5, 0.25), 75),
}
VIEW_NAMES = {
    'left': 'Left side (car faces left)',
    'right': 'Right side (car faces right)',
    'front': 'Front',
    'rear': 'Rear',
    'top': 'Top (car faces right, its left side is up)',
    'bottom': 'Underside (car faces left)',
    'front34': 'Front left',
    'rear34': 'Rear right',
    'driver': "Driver's seat, looking ahead",
    'passenger': 'Passenger seat, looking ahead',
    'console': 'Center console',
    'seats': 'Seats',
    'doorcard': 'Inside of the left door',
    'cut_top': 'From above, roof removed (y < 0.90)',
    'cut_side': 'Cutaway: left half of the cabin (x > 0, skin removed)',
}


def font(size):
    for p in (
        '/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf',
        '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
        'C:/Windows/Fonts/arial.ttf',
        'C:/Windows/Fonts/segoeui.ttf',
        '/System/Library/Fonts/Supplemental/Arial.ttf',
        '/System/Library/Fonts/Helvetica.ttc',
    ):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size)


class Cam:
    """Camera. view: a name from ORTHO/PERSP, or dict(pos, at, up, fov | height)"""

    def __init__(c, view, size):
        if isinstance(view, str):
            view = (
                dict(zip(('pos', 'at', 'up', 'height'), ORTHO[view]))
                if view in ORTHO
                else dict(zip(('pos', 'at', 'fov'), PERSP[view]))
            )
        c.pos, c.at = np.asarray(view['pos'], float), np.asarray(view['at'], float)
        c.w, c.h = size
        c.fov, c.height = view.get('fov'), view.get('height')
        if (
            c.height
            and c.w / c.h * c.height < 5.3
            and view.get('fit', True)
            and abs(c.pos[0]) + abs(c.pos[1]) > 5
            and c.height >= 2
        ):
            c.height = 5.3 * c.h / c.w
        c.f = unit(c.at - c.pos)
        c.r = unit(np.cross(c.f, view.get('up', (0, 1, 0))))
        c.u = np.cross(c.r, c.f)
        c.pano = view.get('pano', False)

    def rays(c, px, py):
        """Rays through the pixel centers (origin, direction)"""
        a, b = (px + 0.5) / c.w * 2 - 1, 1 - (py + 0.5) / c.h * 2
        k = c.w / c.h
        if c.pano:
            d = (
                (np.cos(b * np.pi / 2) * np.sin(a * np.pi))[:, None] * c.r
                + np.sin(b * np.pi / 2)[:, None] * c.u
                + (np.cos(b * np.pi / 2) * np.cos(a * np.pi))[:, None] * c.f
            )
            return np.broadcast_to(c.pos, d.shape), d
        if c.height:
            q = c.height / 2
            o = c.pos + (a * q * k)[:, None] * c.r + (b * q)[:, None] * c.u
            return o, np.broadcast_to(c.f, o.shape)
        t = np.tan(np.radians(c.fov) / 2)
        d = c.f + (a * t * k)[:, None] * c.r + (b * t)[:, None] * c.u
        return np.broadcast_to(c.pos, d.shape), unit(d)

    def project(c, P):
        d = np.asarray(P, float) - c.pos
        x, y, z = d @ c.r, d @ c.u, d @ c.f
        k = c.h / c.height if c.height else c.h / 2 / np.tan(np.radians(c.fov) / 2) / np.maximum(z, 1e-6)
        return np.stack([c.w / 2 + x * k, c.h / 2 - y * k], -1), z


class Raster:
    """Resident Node.js helper (ic_raster.cjs) that draws triangles into an ID buffer; 600,000 faces take about 0.1 s
    per image
    """

    one = None

    def __init__(r):
        r.dir = tempfile.mkdtemp(prefix='ic_')
        r.n = 0
        r.p = subprocess.Popen(
            [NODE, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ic_raster.cjs')],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            cwd='/',
        )
        atexit.register(r.stop)

    def ask(self, **q):
        self.p.stdin.write(json.dumps(q) + '\n')
        self.p.stdin.flush()
        a = self.p.stdout.readline().strip()
        if a != 'ok':
            raise RuntimeError('The ID picture helper failed: ' + (a or 'it has exited'))

    def stop(r):
        if r.p.poll() is None:
            r.p.stdin.close()
            r.p.wait(10)
        shutil.rmtree(r.dir, ignore_errors=True)

    @classmethod
    def get(k):
        k.one = k.one if k.one and k.one.p.poll() is None else k()
        return k.one


class Scene:
    """A set of triangles (optionally only some faces of a Soup) that can be shot into an ID buffer from any camera at
    any time
    """

    def __new__(k, *a, **b):
        return object.__new__(k) if NODE else CyclesScene(*a, **b)

    def __init__(g, s, sel=None):
        g.ids = np.arange(len(s)) if sel is None else np.where(sel)[0]
        F = s.F[g.ids]
        u, inv = compact(F, len(s.P))
        r = g.r = Raster.get()
        r.n += 1
        g.id = r.n
        f = os.path.join(r.dir, f'{g.id}.geo')
        with open(f, 'wb') as h:
            h.write(s.P[u].astype('<f4').tobytes())
            h.write(inv.reshape(-1, 3).astype('<u4').tobytes())
        r.ask(op='load', id=g.id, file=f, nv=len(u), nf=len(F))
        os.remove(f)

    def shoot(g, view, size=(1200, 600)):
        """Return (camera, ID buffer h×w with -1 where empty)"""
        c = Cam(view, size) if not isinstance(view, Cam) else view
        f = os.path.join(g.r.dir, 'out.i32')
        v = lambda a: [float(x) for x in a]
        g.r.ask(
            op='shoot',
            id=g.id,
            w=c.w,
            h=c.h,
            pos=v(c.pos),
            r=v(c.r),
            u=v(c.u),
            f=v(c.f),
            height=None if c.pano else c.height,
            fov=None if c.pano else c.fov,
            pano=bool(c.pano),
            out=f,
        )
        k = np.fromfile(f, '<i4').reshape(c.h, c.w)
        return c, np.where(k >= 0, g.ids[np.maximum(k, 0)] if len(g.ids) else -1, -1)

    def close(g):
        g.r.ask(op='free', id=g.id)


class CyclesScene:
    """Fallback without Node.js: Blender's Cycles produces the ID buffer, one ray per pixel. Same result, ten times
    slower.
    """

    n = 0

    def __init__(g, s, sel=None, threads=2):
        import bpy

        g.s, g.bpy = s, bpy
        g.ids = np.arange(len(s)) if sel is None else np.where(sel)[0]
        CyclesScene.n += 1
        sc = bpy.data.scenes.new(f'ic{CyclesScene.n}')
        g.sc = sc
        F = s.F[g.ids]
        u, inv = compact(F, len(s.P))
        P = s.P[u]
        F = inv.reshape(-1, 3)
        me = g.me = bpy.data.meshes.new('ic')
        me.vertices.add(len(P))
        me.vertices.foreach_set('co', np.stack([P[:, 0], -P[:, 2], P[:, 1]], 1).astype('f').ravel())
        me.loops.add(F.size)
        me.loops.foreach_set('vertex_index', F.astype('i').ravel())
        me.polygons.add(len(F))
        me.polygons.foreach_set('loop_start', np.arange(0, F.size, 3, dtype='i'))
        me.update(calc_edges=True)
        k = np.arange(len(F)) + 1
        a = me.attributes.new('ic_id', 'FLOAT_VECTOR', 'FACE')
        a.data.foreach_set('vector', np.stack([k & 255, (k >> 8) & 255, k >> 16], 1).astype('f').ravel())
        g.ob = bpy.data.objects.new('ic', me)
        sc.collection.objects.link(g.ob)
        m = bpy.data.materials.get('ic_id')
        if not m:
            m = bpy.data.materials.new('ic_id')
            m.use_nodes = True
            nt = m.node_tree
            nt.nodes.clear()
            t = nt.nodes.new('ShaderNodeAttribute')
            t.attribute_name = 'ic_id'
            e = nt.nodes.new('ShaderNodeEmission')
            o = nt.nodes.new('ShaderNodeOutputMaterial')
            nt.links.new(t.outputs['Vector'], e.inputs['Color'])
            nt.links.new(e.outputs[0], o.inputs['Surface'])
        me.materials.append(m)
        cd = bpy.data.cameras.new('ic')
        g.cam = bpy.data.objects.new('ic_cam', cd)
        cd.sensor_fit = 'VERTICAL'
        cd.clip_start, cd.clip_end = 0.005, 100
        sc.collection.objects.link(g.cam)
        sc.camera = g.cam
        sc.render.engine = 'CYCLES'
        c = sc.cycles
        c.device = 'CPU'
        c.samples = 1
        c.use_denoising = c.use_adaptive_sampling = False
        c.max_bounces = 0
        c.pixel_filter_type = 'BOX'
        c.filter_width = 0.01
        sc.render.threads_mode = 'FIXED'
        sc.render.threads = threads
        sc.render.use_persistent_data = True
        sc.render.resolution_percentage = 100
        i = sc.render.image_settings
        i.media_type = 'IMAGE'
        i.file_format = 'OPEN_EXR'
        i.color_depth = '32'
        i.color_mode = 'RGB'
        i.exr_codec = 'NONE'

    def shoot(g, view, size=(1200, 600)):
        """Return (camera, ID buffer h×w with -1 where empty)"""
        import tempfile
        from mathutils import Matrix

        c = Cam(view, size) if not isinstance(view, Cam) else view
        R = np.stack([c.r, c.u, -c.f], 1)
        B = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float)
        M = np.eye(4)
        M[:3, :3] = B @ R
        M[:3, 3] = B @ c.pos
        g.cam.matrix_world = Matrix(M.tolist())
        d = g.cam.data
        if c.pano:
            d.type = 'PANO'
            d.panorama_type = 'EQUIRECTANGULAR'
        elif c.height:
            d.type = 'ORTHO'
            d.ortho_scale = c.height
        else:
            d.type = 'PERSP'
            d.angle = np.radians(c.fov)
        r = g.sc.render
        r.resolution_x, r.resolution_y = c.w, c.h
        r.filepath = os.path.join(tempfile.gettempdir(), f'ic_{os.getpid()}.exr')
        g.bpy.ops.render.render(write_still=True, scene=g.sc.name)
        im = g.bpy.data.images.load(r.filepath)
        im.colorspace_settings.name = 'Non-Color'
        b = np.empty(c.w * c.h * 4, 'f')
        im.pixels.foreach_get(b)
        g.bpy.data.images.remove(im)
        os.remove(r.filepath)
        b = np.rint(b.reshape(c.h, c.w, 4)[::-1]).astype(np.int64)
        k = b[..., 0] + b[..., 1] * 256 + b[..., 2] * 65536 - 1
        return c, np.where(k >= 0, g.ids[np.maximum(k, 0)], -1)

    def close(g):
        b = g.bpy
        b.data.objects.remove(g.ob)
        cd = g.cam.data
        b.data.objects.remove(g.cam)
        b.data.meshes.remove(g.me)
        b.data.cameras.remove(cd)
        if len(b.data.scenes) > 1:
            b.data.scenes.remove(g.sc)


def dot(a, b):
    return np.einsum('ij,ij->i', a, b)


def hits(s, cam, idx):
    """For every non-empty pixel of an ID buffer, return (row, column, face index, hit point, barycentric coordinates,
    ray direction)
    """
    y, x = np.nonzero(idx >= 0)
    f = idx[y, x]
    u, k = compact(f, len(s))
    T = s.P[s.F[u]]
    T0 = T[:, 0]
    e1, e2 = T[:, 1] - T0, T[:, 2] - T0
    n = np.cross(e1, e2)
    safe = lambda v: np.where(np.abs(v) < 1e-14, 1e-14, v)
    a, b, c = dot(e1, e1), dot(e1, e2), dot(e2, e2)
    D = np.maximum(a * c - b * b, 1e-20)[:, None]
    r1, r2 = (c[:, None] * e1 - b[:, None] * e2) / D, (a[:, None] * e2 - b[:, None] * e1) / D
    if cam.pano:
        o, d = cam.rays(x, y)
        N = n[k]
        p = o + ((dot(T0, n)[k] - dot(N, o)) / safe(dot(N, d)))[:, None] * d
        q = p - T0[k]
        v, w = dot(q, r1[k]), dot(q, r2[k])
    else:  # Hit point = pos + A*right + B*up + C*forward: coefficients per face, only basic arithmetic per pixel
        h = cam.height / 2 if cam.height else np.tan(np.radians(cam.fov) / 2)
        A, B = ((x + 0.5) / cam.w * 2 - 1) * h * cam.w / cam.h, (1 - (y + 0.5) / cam.h * 2) * h
        nr, nu, nf, n0 = n @ cam.r, n @ cam.u, n @ cam.f, dot(n, T0 - cam.pos)
        if cam.height:
            C = (n0[k] - A * nr[k] - B * nu[k]) / safe(nf)[k]
            d = np.broadcast_to(cam.f, (len(f), 3))
        else:
            C = n0[k] / safe(nf[k] + A * nr[k] + B * nu[k])
            L = 1 / np.sqrt(1 + A * A + B * B)
            d = np.stack([(cam.f[j] + A * cam.r[j] + B * cam.u[j]) * L for j in range(3)], 1)
            A, B = A * C, B * C
        p = np.stack([cam.pos[j] + A * cam.r[j] + B * cam.u[j] + C * cam.f[j] for j in range(3)], 1)
        v, w = (
            dot(cam.pos - T0, m)[k] + A * (m @ cam.r)[k] + B * (m @ cam.u)[k] + C * (m @ cam.f)[k] for m in (r1, r2)
        )
    v, w = np.clip(v, 0, 1), np.clip(w, 0, 1)
    return y, x, f, p, np.stack([np.clip(1 - v - w, 0, 1), v, w], 1), d


def facing(s, cam, u):
    """Whether these faces show their front to the camera"""
    n = s.normals(u, True)
    return (n @ cam.f if cam.height and not cam.pano else dot(n, s.P[s.F[u, 0]] - cam.pos)) < 0


def palette(n):
    """n colors that are easy to tell apart"""
    i = np.arange(max(n, 1))
    h = (i * 0.61803398875) % 1
    v = np.array([0.98, 0.78, 0.6])[i % 3]
    sa = np.array([0.62, 0.85, 0.5, 0.75])[i % 4]
    k = (h[:, None] * 6 + np.array([5, 3, 1])) % 6
    return v[:, None] * (1 - sa[:, None] * np.clip(np.minimum(k, 4 - k), 0, 1))


def paint(s, cam, idx, color, label=None, text=None, scale=2, title='', edges=True, minpx=90, fs=15):
    """Color and label an ID buffer. color: color of each face, (m,3) 0..1. label: group index of each face, used for
    outlines and labels; text: group index -> label text.
    """
    H, W = idx.shape
    bg = np.array([0.93, 0.94, 0.95])
    img = np.broadcast_to(bg, (H, W, 3)).copy()
    ok = idx >= 0
    f = idx[ok]
    if len(f):
        u, inv = compact(f, len(s))
        v = np.abs(s.normals(u) @ cam.f) if cam.height else np.abs(dot(s.normals(u), unit(cam.pos - s.centers(u))))
        img[ok] = color[f] * (0.45 + 0.55 * v[inv])[:, None]
    if label is not None and edges:
        g = np.where(ok, label[np.maximum(idx, 0)], -1)
        e = np.zeros((H, W), bool)
        e[:, 1:] |= g[:, 1:] != g[:, :-1]
        e[1:] |= g[1:] != g[:-1]
        img[e] *= 0.35
    im = Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).resize((W // scale, H // scale), Image.BOX)
    d = ImageDraw.Draw(im)
    if label is not None and text:
        from scipy import ndimage

        g = np.where(ok, label[np.maximum(idx, 0)], -1)[::scale, ::scale]
        fo = font(fs)
        spots = []
        for i, sl in enumerate(ndimage.find_objects((g + 1).astype(np.int32))):
            if sl is None or i - 1 < 0 or i - 1 not in text and i not in text:
                pass
            if sl is None or (i) not in text:
                continue
            m = np.pad(g[sl] == i, 1)
            n = int(m.sum())
            if n < minpx:
                continue
            dt = ndimage.distance_transform_edt(m)
            y, x = np.unravel_index(np.argmax(dt), dt.shape)
            spots.append((n, x - 1 + sl[1].start, y - 1 + sl[0].start, text[i]))
        used = []
        for n, x, y, t in sorted(spots, reverse=True):
            b = d.textbbox((x, y), t, font=fo, anchor='mm')
            b = (b[0] - 2, b[1] - 1, b[2] + 2, b[3] + 1)
            if any(b[0] < u[2] and b[2] > u[0] and b[1] < u[3] and b[3] > u[1] for u in used):
                continue
            used.append(b)
            d.rectangle(b, fill=(255, 255, 255), outline=(0, 0, 0))
            d.text((x, y), t, font=fo, fill=(0, 0, 0), anchor='mm')
    if title:
        d.text((8, 6), title, font=font(17), fill=(20, 20, 20), stroke_width=2, stroke_fill=(255, 255, 255))
    return im


# Linear -> display brightness; a lookup table is faster than computing each value
TONE = np.linspace(0, 1, 16384)
TONE = np.where(TONE <= 0.0031308, TONE * 12.92, 1.055 * np.maximum(TONE, 1e-9) ** (1 / 2.4) - 0.055)


def look(s, mats, cam, idx, scale=2, title=''):
    """The model with its original textures and simple lighting, for judging how good it is"""
    H, W = idx.shape
    img = np.broadcast_to(np.array([0.80, 0.82, 0.84]), (H, W, 3)).copy()
    y, x, f, p, w, d = hits(s, cam, idx)
    if len(f):
        n = unit(np.einsum('ijk,ij->ik', s.N[f], w))
        n[dot(n, d) > 0] *= -1
        m = s.mat[f]
        base = np.array([np.asarray(M.base[:3], float) for M in mats])
        glow = np.array([np.asarray(M.emit[:3], float) * min(M.emit_k, 1.0) for M in mats])
        gloss = np.array([(1 - min(M.rough, 1)) * (0.25 + 0.6 * M.metal) + 0.25 * M.coat for M in mats])
        col, light = base[m], glow[m]
        for i in np.unique(m):
            if mats[i].base_tex is None and mats[i].emit_tex is None:
                continue
            q = np.flatnonzero(m == i)
            uv = np.einsum('ijk,ij->ik', s.UV[f[q]][:, :, :2], w[q])
            pick = lambda im: (
                lambda a: np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)[
                    ((1 - uv[:, 1]) % 1 * a.shape[0]).astype(int) % a.shape[0],
                    (uv[:, 0] % 1 * a.shape[1]).astype(int) % a.shape[1],
                ]
            )(np.asarray(im.convert('RGB').resize([min(512, v) for v in im.size]), float) / 255)
            for tex, v in ((mats[i].base_tex, col), (mats[i].emit_tex, light)):
                if tex is not None and (im := tex.image()) is not None:
                    v[q] *= pick(im)
        L = unit([0.4, 0.85, 0.35])
        hv = np.clip(dot(n, unit(L - d)), 0, 1)
        h2 = hv * hv
        h4 = h2 * h2
        h8 = h4 * h4
        h32 = (h8 * h8) ** 2
        sh = 0.475 + 0.175 * n[:, 1] + 0.6 * np.clip(n @ L, 0, 1)
        col = (col + light) * sh[:, None] + (gloss[m] * (h32 * h8 * 0.9 + 0.10 * np.clip(n[:, 1], 0, 1)))[:, None]
        img[y, x] = TONE[(np.clip(col, 0, 1) * (len(TONE) - 1)).astype(np.int32)]
    im = Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).resize((W // scale, H // scale), Image.BOX)
    if title:
        ImageDraw.Draw(im).text(
            (8, 6), title, font=font(17), fill=(20, 20, 20), stroke_width=2, stroke_fill=(255, 255, 255)
        )
    return im


def grid(im, cam, outlines=(), step=0.1, scale=2):
    """Draw a coordinate grid on an orthographic view (web coordinates, meters) so that numbers can be read off it.
    outlines: [(color, [(z,y)...])]
    """
    d = ImageDraw.Draw(im, 'RGBA')
    fo = font(12)
    k = im.height / cam.height
    cx, cy = im.width / 2, im.height / 2
    ax = [int(np.argmax(np.abs(v))) for v in (cam.r, cam.u)]
    sg = [np.sign(v[a]) for v, a in zip((cam.r, cam.u), ax)]
    c0 = [cam.pos[a] for a in ax]
    nm = 'xyz'
    for q in (0, 1):
        half = (im.width if q == 0 else im.height) / 2 / k
        for i in range(int(np.floor((c0[q] - half) / step)), int(np.ceil((c0[q] + half) / step)) + 1):
            v = i * step
            t = (v - c0[q]) * sg[q] * k
            big = i % 5 == 0
            col = (0, 60, 160, 110 if big else 45)
            if q == 0:
                d.line([(cx + t, 0), (cx + t, im.height)], fill=col)
                d.text(
                    (cx + t + 2, im.height - 15), f'{v:.1f}', font=fo, fill=(0, 50, 140, 255)
                ) if i % 2 == 0 else None
            else:
                d.line([(0, cy - t), (im.width, cy - t)], fill=col)
                d.text((2, cy - t - 14), f'{v:.1f}', font=fo, fill=(0, 50, 140, 255)) if i % 2 == 0 else None
    d.text((im.width - 150, 6), f'across: {nm[ax[0]]}, up: {nm[ax[1]]} (m)', font=fo, fill=(0, 50, 140, 255))
    for col, pts in outlines:
        P = np.zeros((len(pts), 3))
        P[:, 2], P[:, 1] = np.asarray(pts)[:, 0], np.asarray(pts)[:, 1]
        q = [(cx + (v[ax[0]] - c0[0]) * sg[0] * k, cy - (v[ax[1]] - c0[1]) * sg[1] * k) for v in P]
        d.line(q, fill=col, width=2)
        for i, a in enumerate(q[:-1] if q[0] == q[-1] else q):
            d.ellipse([a[0] - 3, a[1] - 3, a[0] + 3, a[1] + 3], fill=col)
            d.text((a[0] + 5, a[1] - 14), str(i), font=fo, fill=col)
    return im


def sheet(ims, cols, path, pad=6, bg=(60, 62, 66)):
    w = max(i.width for i in ims)
    h = max(i.height for i in ims)
    rows = -(-len(ims) // cols)
    o = Image.new('RGB', (cols * (w + pad) + pad, rows * (h + pad) + pad), bg)
    for k, i in enumerate(ims):
        o.paste(i, (pad + (k % cols) * (w + pad), pad + (k // cols) * (h + pad)))
    o.save(path)
    return path


def legend(rows, path_or_none=None, width=900, title=''):
    """Draw a legend. rows: [(color or None, text)]"""
    fo = font(15)
    h = 22
    im = Image.new('RGB', (width, h * len(rows) + 40), (250, 250, 250))
    d = ImageDraw.Draw(im)
    d.text((10, 8), title, font=font(18), fill=(0, 0, 0))
    for i, (c, t) in enumerate(rows):
        y = 36 + i * h
        if c is not None:
            d.rectangle([10, y + 2, 34, y + 18], fill=tuple(int(v * 255) for v in c), outline=(0, 0, 0))
        d.text((42, y), t, font=fo, fill=(0, 0, 0))
    if path_or_none:
        im.save(path_or_none)
    return im
