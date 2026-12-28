"""Open a downloaded model safely and flatten it into one Soup. Files are always treated as untrusted data:
- Archives are checked for path traversal, symlinks and zip bombs first, then unpacked into a brand-new empty folder;
  only model and texture files are extracted.
- .blend files are opened with automatic script execution disabled; text blocks and driver expressions in them are never
  run and are deleted.
- Only textures inside the archive (or embedded in the model) are accepted; paths pointing anywhere else are not read.
"""

import base64, hashlib, io, json, os, re, shutil, stat, struct, tarfile, warnings, zipfile
import numpy as np
from PIL import Image
from ic_geom import Soup, unit

warnings.filterwarnings('ignore', category=DeprecationWarning)
Image.MAX_IMAGE_PIXELS = 300_000_000
MODEL = ['.glb', '.gltf', '.blend', '.fbx', '.obj', '.usdz', '.usdc', '.usd']  # Earlier entries take precedence
IMAGES = {'.png', '.jpg', '.jpeg', '.webp', '.tga', '.tif', '.tiff', '.bmp', '.dds', '.exr', '.hdr', '.gif'}
OKEXT = set(MODEL) | IMAGES | {'.bin', '.mtl', '.txt', '.zip'}
PIL_FORMATS = ['PNG', 'JPEG', 'WEBP', 'TGA', 'BMP', 'TIFF', 'DDS', 'GIF']


class Refuse(Exception):
    """Something is wrong with the file; processing stops"""


# ---------- Archives ----------
def unpack(path, dest, limit=3 << 30, depth=0):
    """Unpack into a new empty folder. A single path that escapes it gets the whole archive rejected."""
    if os.path.exists(dest):
        shutil.rmtree(dest)
    os.makedirs(dest)
    names, skipped, total = [], [], 0

    def target(name, link):
        n = name.replace('\\', '/')
        parts = [p for p in n.split('/') if p not in ('', '.')]
        if link:
            raise Refuse(f'The archive contains a link ({name[:80]}), not unpacking it')
        if n.startswith('/') or '..' in parts or re.match(r'^[A-Za-z]:', n) or any(ord(c) < 32 for c in n):
            raise Refuse(f'The archive contains a path that leads outside of it ({name[:80]!r}), not unpacking it')
        t = os.path.join(dest, *[p[:120] for p in parts])
        assert os.path.realpath(t).startswith(os.path.realpath(dest) + os.sep)
        return t

    def copy(src, t):
        nonlocal total
        os.makedirs(os.path.dirname(t), exist_ok=True)
        with open(t, 'xb') as f:
            while b := src.read(1 << 20):
                total += len(b)
                f.write(b)
                if total > limit:
                    raise Refuse('More than 3 GB after unpacking, possibly a decompression bomb')
        names.append(os.path.relpath(t, dest))

    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            ii = [i for i in z.infolist() if not i.is_dir()]
            if len(ii) > 5000 or sum(i.file_size for i in ii) > limit:
                raise Refuse('The archive has too many files or is too big')
            if any(i.flag_bits & 1 for i in ii):
                raise Refuse('The archive is password-protected. Unpack it and pack it again without a password')
            # Check everything before extracting anything
            todo = [(i, target(i.filename, stat.S_ISLNK(i.external_attr >> 16))) for i in ii]
            for i, t in todo:
                if os.path.splitext(t)[1].lower() not in OKEXT:
                    skipped.append(i.filename)
                    continue
                with z.open(i) as src:
                    copy(src, t)
    elif tarfile.is_tarfile(path):
        with tarfile.open(path) as z:
            todo = [(i, target(i.name, not i.isfile())) for i in z if not i.isdir()]
            for i, t in todo:
                if os.path.splitext(t)[1].lower() not in OKEXT:
                    skipped.append(i.name)
                    continue
                copy(z.extractfile(i), t)
    else:
        raise Refuse('Unknown archive format. Pack it again as a zip (rar and 7z cannot be opened)')
    if depth < 2:  # Sketchfab's "original format" is often a zip inside a zip
        for n in [x for x in names if x.lower().endswith('.zip')]:
            sub, sk = unpack(os.path.join(dest, n), os.path.join(dest, n + '_unpacked'), limit - total, depth + 1)
            names += [os.path.join(n + '_unpacked', x) for x in sub]
            skipped += sk
    return names, skipped


def locate(path, work, inner=None):
    """Locate the model file. The input can be a model file, an archive or a folder. Returns (model file, root folder
    from which textures may be read, list of notes).
    """
    path = os.path.realpath(path)
    notes = []
    if not os.path.exists(path):
        raise Refuse(f'File not found: {path}')
    if os.path.isdir(path):
        root = path
    elif os.path.splitext(path)[1].lower() in MODEL:
        return path, os.path.dirname(path), notes
    else:
        root = os.path.join(work, 'unpacked')
        names, skipped = unpack(path, root)
        notes.append(
            f'Files unpacked from the archive: {len(names)}'
            + (f', skipped as not needed: {len(skipped)} ({", ".join(skipped[:4])})' if skipped else '')
        )
    found = [
        os.path.join(d, f)
        for d, _, fs in os.walk(root)
        for f in fs
        if os.path.splitext(f)[1].lower() in MODEL and not os.path.islink(os.path.join(d, f))
    ]
    if inner:
        found = [f for f in found if inner in f]
    if not found:
        raise Refuse('No usable model file inside (supported: ' + ' '.join(MODEL) + ')')
    found.sort(key=lambda f: (MODEL.index(os.path.splitext(f)[1].lower()), -os.path.getsize(f)))
    if len(found) > 1:
        notes.append(
            'Several model files, using the first one. To pick another, add --inner <file name>: '
            + ', '.join(f'{os.path.relpath(f, root)} ({os.path.getsize(f) / 1e6:.1f} MB)' for f in found[:8])
        )
    return found[0], root, notes


# Chinese, Japanese and Korean characters with their punctuation
EAST_ASIAN = ((0x2E80, 0xD7FF), (0xF900, 0xFAFF), (0xFE30, 0xFE4F), (0xFF00, 0xFFEF), (0x20000, 0x3FFFF))


def clean_text(t, n=200):
    """Text that comes from a file: strip angle brackets and control characters, so that it cannot cause trouble when
    shown in the web page later. East Asian characters go as well, because the page and the reports are in English
    """
    t = re.sub(r'[<>\x00-\x1f\x7f]', ' ', str(t))
    return ''.join(c for c in t if not any(a <= ord(c) <= b for a, b in EAST_ASIAN)).strip()[:n]


def read_license(root, gltf=None, deep=True):
    """Read the author and license, which Sketchfab stores in asset.extras for a GLB and in license.txt for a zip"""
    out = {}
    ex = ((gltf or {}).get('asset') or {}).get('extras') or {}
    if isinstance(ex, dict):
        for k in ('title', 'author', 'license', 'source'):
            if ex.get(k):
                out[k] = clean_text(ex[k])
    for d, _, fs in os.walk(root):
        for f in fs:
            if (
                re.search(r'licen[sc]e|credit|readme', f, re.I)
                and f.lower().endswith('.txt')
                and os.path.getsize(os.path.join(d, f)) < 100_000
            ):
                t = open(os.path.join(d, f), errors='replace').read()
                for k, pat in (
                    ('title', r'\btitle:\s*(.+)'),
                    ('author', r'\bauthor:\s*(.+)'),
                    ('license', r'license type:\s*(.+)'),
                    ('source', r'\bsource:\s*(.+)'),
                    ('requirements', r'requirements:\s*(.+)'),
                ):
                    if m := re.search(pat, t, re.I):
                        out.setdefault(k, clean_text(m[1]))
        # For a model file given directly, look only next to it, not through the whole downloads folder
        if not deep or len(d.split(os.sep)) - len(root.split(os.sep)) > 3:
            break
    return out


# ---------- Textures and materials ----------
class Tex:
    """A texture. Decoded only when needed, then kept at no more than 2048 px."""

    def __init__(s, name, data=None, path=None, bimg=None):
        s.name = clean_text(name, 80) or 'unnamed'
        s.data, s.path, s.bimg, s._im, s.size, s.err = data, path, bimg, None, None, None

    def _open(s):
        im = Image.open(io.BytesIO(s.data) if s.data is not None else s.path, formats=PIL_FORMATS)
        s.size = s.size or im.size
        return im

    def info(s):
        if s.size is None:
            try:
                s._open()
            except Exception:
                s.image()
        return s.size or (0, 0)

    def image(s, most=2048):
        """PIL image, RGB or RGBA. Returns None if it cannot be opened."""
        if s._im is None and s.err is None:
            try:
                im = s._open()
                im.draft('RGB', (most, most))
                im.load()
                if im.mode in ('I;16', 'I;16B', 'I', 'F'):
                    a = np.asarray(im, float)
                    im = Image.fromarray((a / max(a.max(), 1) * 255).astype(np.uint8))
                im = im.convert('RGBA' if im.mode in ('RGBA', 'LA', 'PA') or 'transparency' in im.info else 'RGB')
            except Exception:
                im = None
                if s.bimg is not None:  # Formats PIL cannot read (EXR etc.) are read by Blender
                    try:
                        w, h = s.bimg.size
                        a = np.empty(w * h * 4, 'f')
                        s.bimg.pixels.foreach_get(a)
                        im = Image.fromarray((np.clip(a.reshape(h, w, 4)[::-1], 0, 1) * 255).astype(np.uint8))
                        s.size = (w, h)
                    except Exception as e2:
                        e = e2
                if im is None:
                    s.err = clean_text(e, 120)
                    return None
            if max(im.size) > most:
                im = im.resize([max(1, round(v * most / max(im.size))) for v in im.size], Image.LANCZOS)
            if im.mode == 'RGBA' and np.asarray(im.getchannel('A')).min() >= 250:
                im = im.convert('RGB')
            s._im = im
        return s._im

    def drop(s):
        s._im = None

    def key(s):
        """Content fingerprint: recognizes the same image even when it was saved many times"""
        if not hasattr(s, '_key'):
            try:
                b = s.data if s.data is not None else open(s.path, 'rb').read() if s.path else b''
                s._key = hashlib.sha1(b).hexdigest() if b else s.name
            except OSError:
                s._key = s.name
        return s._key


SRGB = lambda c: np.where(
    np.asarray(c, float) <= 0.0031308,
    np.asarray(c, float) * 12.92,
    1.055 * np.maximum(np.asarray(c, float), 1e-9) ** (1 / 2.4) - 0.055,
)
LINEAR = lambda c: np.where(
    np.asarray(c, float) <= 0.04045, np.asarray(c, float) / 12.92, ((np.asarray(c, float) + 0.055) / 1.055) ** 2.4
)


class Mat:
    """Unified material description. Colors are in linear space; *_tex is a Tex, *_ch says which channel to use."""

    def __init__(s, name):
        s.name = clean_text(name, 100) or 'unnamed'
        s.base = [0.8, 0.8, 0.8]
        s.metal, s.rough, s.alpha, s.emit, s.emit_k, s.coat, s.trans, s.normal_k, s.cutoff = (
            0.0,
            0.5,
            1.0,
            [0, 0, 0],
            1.0,
            0.0,
            0.0,
            1.0,
            0.5,
        )
        s.base_tex = s.metal_tex = s.rough_tex = s.normal_tex = s.emit_tex = s.alpha_tex = None
        s.metal_ch, s.rough_ch, s.alpha_ch = 'B', 'G', 'A'
        s.rough_inv = s.metal_inv = False
        s.mode, s.double, s.uv, s.notes = 'OPAQUE', True, 0, []
        s.normal_dx = None
        s.bump = False

    def texs(s):
        return {
            k: getattr(s, k + '_tex')
            for k in ('base', 'metal', 'rough', 'normal', 'emit', 'alpha')
            if getattr(s, k + '_tex') is not None
        }

    def mean(s):
        """Average color (linear); with a texture, the average of the texture"""
        k = tuple(s.base[:3])
        if getattr(s, '_mean', (None,))[0] != k:
            v = np.asarray(s.base[:3], float)
            im = s.base_tex.image() if s.base_tex is not None else None
            # Transparent areas do not count
            if im is not None:
                a = np.asarray(im.convert('RGBA').resize((64, 64), Image.BOX), float) / 255
                w = a[..., 3:] * (a[..., 3:] > 0.1) + 1e-6
                v = (LINEAR(a[..., :3]) * w).sum((0, 1)) / w.sum() * v
            s._mean = (k, v)
        return s._mean[1]

    def glow(s):
        """Average emission of the whole material (linear), emissive map included: if the map is mostly black, the
        material does not count as emissive
        """
        e = np.asarray(s.emit[:3], float) * s.emit_k
        if s.emit_tex is None or e.max() <= 0:
            return e
        if not hasattr(s, '_glow'):
            im = s.emit_tex.image()
            s._glow = (
                LINEAR(np.asarray(im.convert('RGB').resize((64, 64), Image.BOX), float) / 255).mean((0, 1))
                if im is not None
                else np.ones(3)
            )
        return e * s._glow


def gltf_materials(j, blob, buffers):
    """Read the glTF materials directly, which is more accurate than going through Blender"""

    def image(i):
        im = j['images'][i]
        if 'bufferView' in im:
            v = j['bufferViews'][im['bufferView']]
            o = v.get('byteOffset', 0)
            return Tex(im.get('name') or f'image{i}', data=bytes(buffers[v['buffer']][o : o + v['byteLength']]))
        d = blob(im['uri'])
        return Tex(
            im.get('name') or os.path.basename(im['uri'])[:60] if not im['uri'].startswith('data:') else f'image{i}',
            data=d,
        )

    images = []
    for i in range(len(j.get('images', []))):
        try:
            images.append(image(i))
        except Exception:
            images.append(None)

    def tex(t, m):
        if not t:
            return None
        tx = j['textures'][t['index']]
        src = tx.get('source')
        e = tx.get('extensions') or {}
        src = (e.get('EXT_texture_webp') or {}).get('source', src)
        if 'KHR_texture_basisu' in e and src is None:
            m.notes.append('KTX2 texture cannot be read')
            return None
        tr = (t.get('extensions') or {}).get('KHR_texture_transform')
        if tr:
            m.uvt = tr
        if t.get('texCoord', 0):
            m.uv = t['texCoord']
        return images[src] if src is not None else None

    out = []
    for i, g in enumerate(j.get('materials', [])):
        m = Mat(g.get('name') or f'material {i}')
        m.uvt = None
        p = g.get('pbrMetallicRoughness') or {}
        e = g.get('extensions') or {}
        m.double = bool(g.get('doubleSided'))
        m.mode = g.get('alphaMode', 'OPAQUE')
        m.cutoff = g.get('alphaCutoff', 0.5)
        c = p.get('baseColorFactor', [1, 1, 1, 1])
        m.base, m.alpha = list(c[:3]), c[3]
        m.base_tex = tex(p.get('baseColorTexture'), m)
        m.metal, m.rough = p.get('metallicFactor', 1.0), p.get('roughnessFactor', 1.0)
        m.metal_tex = m.rough_tex = tex(p.get('metallicRoughnessTexture'), m)
        sg = e.get('KHR_materials_pbrSpecularGlossiness')
        if sg:  # Specular/glossiness workflow of older Sketchfab files, converted approximately
            c = sg.get('diffuseFactor', [1, 1, 1, 1])
            sp = np.asarray(sg.get('specularFactor', [1, 1, 1]), float)
            m.base, m.alpha = list(c[:3]), c[3]
            m.base_tex = tex(sg.get('diffuseTexture'), m)
            m.rough = 1 - sg.get('glossinessFactor', 1.0)
            m.metal = 0.0
            m.metal_tex = m.rough_tex = None
            t = tex(sg.get('specularGlossinessTexture'), m)
            if t is not None:
                m.sg_tex = t
                m.notes.append('specular/glossiness workflow, converted approximately to metallic/roughness')
            if sp.max() > 0.35 and t is None:
                m.metal = 1.0
                m.base = [float(max(a, b)) for a, b in zip(m.base, sp)]
        m.normal_tex = tex(g.get('normalTexture'), m)
        m.normal_k = (g.get('normalTexture') or {}).get('scale', 1.0)
        m.emit = g.get('emissiveFactor', [0, 0, 0])
        m.emit_tex = tex(g.get('emissiveTexture'), m)
        m.emit_k = (e.get('KHR_materials_emissive_strength') or {}).get('emissiveStrength', 1.0)
        m.coat = (e.get('KHR_materials_clearcoat') or {}).get('clearcoatFactor', 0.0)
        m.trans = (e.get('KHR_materials_transmission') or {}).get('transmissionFactor', 0.0)
        m.normal_dx = False
        if m.base_tex is not None and m.mode != 'OPAQUE':
            m.alpha_tex, m.alpha_ch = m.base_tex, 'A'
        out.append(m)
    return out


def blender_material(bm, tex_of):
    """Follow the Blender material nodes to find constants and textures. Procedural textures cannot be carried over and
    are only noted.
    """
    m = Mat(bm.name)
    m.uvt = None
    m.double = not bm.use_backface_culling
    nt = bm.node_tree
    if not nt:
        c = bm.diffuse_color
        m.base, m.alpha, m.metal, m.rough = list(c[:3]), c[3], bm.metallic, bm.roughness
        return m

    def follow(sock, groups, depth=0):
        """Return {'v': constant or None, 'tex': Tex, 'ch': channel, 'inv': inverted, 'k': color multiplier, 'n': normal
        strength, 'uv': name}
        """
        v = getattr(sock, 'default_value', None)
        v = list(v) if hasattr(v, '__len__') else v
        r = dict(v=v, tex=None, ch=None, inv=False, k=None, n=1.0, uv=None, dx=None, bump=False)
        if not sock.is_linked or depth > 24:
            return r
        l = sock.links[0]
        n, o = l.from_node, l.from_socket
        t = n.bl_idname
        go = lambda s, g=groups: follow(s, g, depth + 1)
        if t == 'NodeReroute':
            return go(n.inputs[0])
        if t == 'ShaderNodeTexImage':
            r['tex'] = tex_of(n.image) if n.image else None
            r['ch'] = 'A' if o.name == 'Alpha' else None
            if n.inputs['Vector'].is_linked:
                q = n.inputs['Vector'].links[0].from_node
                while q.bl_idname == 'NodeReroute' and q.inputs[0].is_linked:
                    q = q.inputs[0].links[0].from_node
                if q.bl_idname == 'ShaderNodeMapping':
                    r['map'] = (
                        list(q.inputs['Location'].default_value),
                        list(q.inputs['Rotation'].default_value),
                        list(q.inputs['Scale'].default_value),
                    )
                    q = q.inputs['Vector'].links[0].from_node if q.inputs['Vector'].is_linked else q
                if q.bl_idname == 'ShaderNodeUVMap':
                    r['uv'] = q.uv_map
                elif q.bl_idname == 'ShaderNodeTexCoord' and not any(x.is_linked for x in q.outputs if x.name == 'UV'):
                    m.notes.append('texture is not mapped by UV, its position may be off')
            return r
        if t == 'ShaderNodeRGB' or t == 'ShaderNodeValue':
            d = n.outputs[0].default_value
            r['v'] = list(d) if hasattr(d, '__len__') else d
            return r
        if t in ('ShaderNodeSeparateColor', 'ShaderNodeSeparateRGB', 'ShaderNodeSeparateXYZ'):
            q = go(n.inputs[0])
            q['ch'] = {
                'Red': 'R',
                'R': 'R',
                'X': 'R',
                'Green': 'G',
                'G': 'G',
                'Y': 'G',
                'Blue': 'B',
                'B': 'B',
                'Z': 'B',
            }.get(o.name, 'R')
            return q
        if t == 'ShaderNodeInvert':
            q = go(n.inputs['Color'])
            q['inv'] = not q['inv']
            return q
        if t in ('ShaderNodeMix', 'ShaderNodeMixRGB'):
            ins = [s for s in n.inputs if s.enabled]
            f = [s for s in ins if s.name in ('Factor', 'Fac')][:1]
            ab = [s for s in ins if s.name in ('A', 'B', 'Color1', 'Color2')][:2]
            if len(ab) < 2:
                return r
            a, b = go(ab[0]), go(ab[1])
            fac = f[0].default_value if f and not f[0].is_linked else 0.5
            fac = fac if isinstance(fac, float) else 0.5
            mul = n.blend_type == 'MULTIPLY'
            if not mul:
                return (b if fac > 0.5 else a) if a['tex'] is None or b['tex'] is not None else a if fac < 0.9 else b
            q, c = (a, b) if a['tex'] is not None else (b, a)
            if q['tex'] is not None and c['tex'] is None and isinstance(c['v'], list):
                q['k'] = [x * y for x, y in zip(q['k'] or [1, 1, 1], c['v'][:3])]
            return q
        if t == 'ShaderNodeMath':
            q = go(n.inputs[0])
            w = go(n.inputs[1])
            if q['tex'] is None and w['tex'] is not None:
                q, w = w, q
                q['inv'] ^= n.operation == 'SUBTRACT'
            if n.operation == 'MULTIPLY' and q['tex'] is not None and isinstance(w['v'], float):
                q['k'] = [w['v'] * x for x in (q['k'] or [1, 1, 1])]
            return q
        if t == 'ShaderNodeNormalMap':
            q = go(n.inputs['Color'])
            s = n.inputs['Strength']
            q['n'] = 1.0 if s.is_linked else s.default_value
            q['dx'] = getattr(n, 'convention', '') == 'DIRECTX'
            q['uv'] = n.uv_map or q['uv']
            return q
        if t == 'ShaderNodeBump':
            if n.inputs['Normal'].is_linked:
                return go(n.inputs['Normal'])
            q = go(n.inputs['Height'])
            q['bump'] = True
            q['n'] = n.inputs['Strength'].default_value
            return q
        if t == 'ShaderNodeGroup' and n.node_tree:
            for x in n.node_tree.nodes:
                if x.bl_idname == 'NodeGroupOutput' and x.is_active_output:
                    for s in x.inputs:
                        if s.identifier == o.identifier:
                            return follow(s, groups + [n], depth + 1)
        if t == 'NodeGroupInput' and groups:
            for s in groups[-1].inputs:
                if s.identifier == o.identifier:
                    return follow(s, groups[:-1], depth + 1)
        # Color adjustment nodes: pass through them and ignore their effect
        for nm in ('Color', 'Image', 'Fac', 'Factor', 'Value', 'Vector'):
            if nm in n.inputs and n.inputs[nm].is_linked:
                m.notes.append(f'ignored node {n.bl_label}')
                return go(n.inputs[nm])
        m.notes.append(f'procedural texture {n.bl_label} cannot be carried over')
        return r

    def color(q, d=(0.8, 0.8, 0.8)):
        v = q['v'] if isinstance(q['v'], list) else [q['v']] * 3 if isinstance(q['v'], float) else list(d)
        return [float(x) for x in (q['k'] or ([1, 1, 1] if q['tex'] is not None else v))[:3]]

    def num(q, d=0.5):
        v = q['v']
        k = q['k'][0] if q['k'] else 1.0
        return (
            k
            if q['tex'] is not None
            else float(v)
            if isinstance(v, (int, float))
            else float(np.mean(v[:3]))
            if isinstance(v, list)
            else d
        )

    def use(q, attr):
        setattr(m, attr + '_tex', q['tex'])
        if q['tex'] is not None and q['uv']:
            m.uv = q['uv']
        if q.get('map') and q['tex'] is not None:
            loc, rot, sc = q['map']
            m.uvt = dict(blender=True, offset=loc[:2], rotation=rot[2], scale=sc[:2])

    def shader(n, groups, depth=0):
        t = n.bl_idname
        f = lambda name: follow(n.inputs[name], groups) if name in n.inputs else None
        if t == 'NodeReroute' and n.inputs[0].is_linked:
            return shader(n.inputs[0].links[0].from_node, groups, depth + 1)
        if t == 'ShaderNodeGroup' and n.node_tree:
            for x in n.node_tree.nodes:
                if x.bl_idname == 'NodeGroupOutput' and x.is_active_output and len(x.inputs) and x.inputs[0].is_linked:
                    return shader(x.inputs[0].links[0].from_node, groups + [n], depth + 1)
            return
        if t == 'ShaderNodeBsdfPrincipled':
            q = f('Base Color')
            m.base = color(q)
            use(q, 'base')
            q = f('Metallic')
            m.metal = num(q)
            use(q, 'metal')
            m.metal_ch, m.metal_inv = q['ch'] or 'R', q['inv']
            q = f('Roughness')
            m.rough = num(q)
            use(q, 'rough')
            m.rough_ch, m.rough_inv = q['ch'] or 'R', q['inv']
            q = f('Alpha')
            m.alpha = num(q, 1.0)
            use(q, 'alpha')
            m.alpha_ch = q['ch'] or 'R'
            q = f('Transmission Weight')
            m.trans = num(q, 0.0) if q['tex'] is None else 0.5
            q = f('Coat Weight')
            m.coat = num(q, 0.0) if q['tex'] is None else 0.5
            q = f('Emission Color')
            k = f('Emission Strength')
            m.emit_k = num(k, 0.0) if k['tex'] is None else 1.0
            m.emit = color(q, (0, 0, 0)) if m.emit_k > 0 else [0, 0, 0]
            if m.emit_k > 0:
                use(q, 'emit')
            q = f('Normal')
            use(q, 'normal')
            m.normal_k, m.normal_dx, m.bump = q['n'], q['dx'], q['bump']
            return
        if t == 'ShaderNodeMixShader':
            sh = [s.links[0].from_node if s.is_linked else None for s in n.inputs[1:3]]
            k = follow(n.inputs[0], groups)
            a = num(k)
            tp = [x is not None and x.bl_idname == 'ShaderNodeBsdfTransparent' for x in sh]
            if tp[0] != tp[1]:
                i = 1 if tp[0] else 0
                if sh[i]:
                    shader(sh[i], groups, depth + 1)
                m.alpha_tex, m.alpha_ch = k['tex'], k['ch'] or 'R'
                m.alpha = (a if i else 1 - a) if k['tex'] is None else 1.0
                m.mode = 'BLEND'
                return
            i = 1 if a > 0.5 else 0
            i = i if sh[i] else 1 - i
            if sh[i]:
                shader(sh[i], groups, depth + 1)
                m.notes.append('mix of two materials, only the main one is used')
            return
        if t == 'ShaderNodeAddShader':
            for s in n.inputs[:2]:
                if s.is_linked:
                    shader(s.links[0].from_node, groups, depth + 1)
            return
        c = f('Color')
        if t == 'ShaderNodeEmission':
            m.emit = color(c)
            m.emit_k = num(f('Strength'), 1.0)
            use(c, 'emit')
            m.base = [0, 0, 0] if m.base == [0.8] * 3 else m.base
            return
        if c is not None:
            m.base = color(c)
            use(c, 'base')
        if (r := f('Roughness')) is not None:
            m.rough = num(r)
            use(r, 'rough')
            m.rough_ch = r['ch'] or 'R'
        if t in ('ShaderNodeBsdfGlossy', 'ShaderNodeBsdfAnisotropic', 'ShaderNodeBsdfMetallic'):
            m.metal = 1.0
        if t in ('ShaderNodeBsdfGlass', 'ShaderNodeBsdfRefraction'):
            m.trans = 1.0
        if t == 'ShaderNodeBsdfTransparent':
            m.alpha = 0.0
            m.mode = 'BLEND'

    outs = [n for n in nt.nodes if n.bl_idname == 'ShaderNodeOutputMaterial' and n.inputs['Surface'].is_linked]
    out = next((n for n in outs if n.is_active_output), outs[0] if outs else None)
    if out:
        shader(out.inputs['Surface'].links[0].from_node, [])
    else:
        m.notes.append('no material nodes')
    if m.alpha_tex is not None or m.alpha < 0.99:
        m.mode = 'BLEND'
    m.notes = list(dict.fromkeys(m.notes))[:4]
    return m


# ---------- Opening ----------
def read_gltf(path, root):
    """Read the JSON and binary data of a glTF/GLB; returns (json, buffers, function that fetches external files)"""
    b = open(path, 'rb').read()
    bin_ = b''
    if b[:4] == b'glTF':
        n = struct.unpack('<I', b[12:16])[0]
        j = json.loads(b[20 : 20 + n])
        o = 20 + n
        if o + 8 <= len(b):
            k = struct.unpack('<I', b[o : o + 4])[0]
            bin_ = b[o + 8 : o + 8 + k]
    else:
        j = json.loads(b)
    base = os.path.dirname(path)

    def blob(uri):
        if uri.startswith('data:'):
            return base64.b64decode(uri.split(',', 1)[1])
        from urllib.parse import unquote

        p = os.path.realpath(os.path.join(base, unquote(uri).replace('\\', '/')))
        if re.match(r'^[a-z]+:', uri, re.I) or not p.startswith(os.path.realpath(root) + os.sep):
            raise Refuse(f'The model refers to an external file {uri[:80]!r}, not reading it')
        return open(p, 'rb').read()

    bufs = [blob(x['uri']) if 'uri' in x else bin_ for x in j.get('buffers', [])]
    return j, bufs, blob


def strip_gltf(j, bufs, out):
    """Make a GLB for Blender to import, without textures or animations and with materials reduced to numbers: it is
    fast, and no image goes through Blender
    """
    k = {x: j[x] for x in j if x not in ('images', 'textures', 'samplers', 'animations', 'materials')}
    k['materials'] = [{'name': f'__m{i}'} for i in range(len(j.get('materials', [])))]
    k['nodes'] = [{**n, 'name': f'__n{i}'} for i, n in enumerate(j.get('nodes', []))]
    off, data = [], b''
    parts = []
    total = 0
    for x in bufs:
        off.append(total)
        x = bytes(x) + b'\0' * (-len(x) % 4)
        parts.append(x)
        total += len(x)
    data = b''.join(parts)
    k['bufferViews'] = [
        {**v, 'buffer': 0, 'byteOffset': v.get('byteOffset', 0) + off[v['buffer']]} for v in j.get('bufferViews', [])
    ]
    for v in k['bufferViews']:
        for e in (v.get('extensions') or {}).values():
            if isinstance(e, dict) and 'buffer' in e:
                e['byteOffset'] = e.get('byteOffset', 0) + off[e['buffer']]
                e['buffer'] = 0
    k['buffers'] = [{'byteLength': total}]
    drop = {'KHR_texture_basisu', 'EXT_texture_webp', 'KHR_texture_transform'}
    for f in ('extensionsUsed', 'extensionsRequired'):
        if f in k:
            k[f] = [e for e in k[f] if e not in drop and not e.startswith('KHR_materials')]
            k[f] or k.pop(f)
    s = json.dumps(k).encode()
    s += b' ' * (-len(s) % 4)
    with open(out, 'wb') as f:
        f.write(
            b'glTF'
            + struct.pack('<II', 2, 12 + 8 + len(s) + 8 + total)
            + struct.pack('<I', len(s))
            + b'JSON'
            + s
            + struct.pack('<I', total)
            + b'BIN\0'
            + data
        )


def load(path, work, inner=None, subsurf=None, hidden=False, log=print):
    """Open a model. Returns (Soup, object list, material list, info). Coordinates stay as Blender imported them;
    nothing is aligned yet.
    """
    import bpy

    os.makedirs(work, exist_ok=True)
    model, root, notes = locate(path, work, inner)
    ext = os.path.splitext(model)[1].lower()
    info = dict(
        model=model,
        format=ext[1:],
        notes=notes,
        sha1=hashlib.sha1(open(model, 'rb').read()).hexdigest()[:12],
        mb=round(os.path.getsize(model) / 1e6, 2),
    )
    bpy.app.debug_value = 3
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.view.use_translate_new_dataname = False
    fp = bpy.context.preferences.filepaths
    fp.use_scripts_auto_execute = False
    gj = None
    if ext in ('.glb', '.gltf'):
        gj, bufs, blob = read_gltf(model, root)
        packed = [
            e
            for e in ('KHR_draco_mesh_compression', 'EXT_meshopt_compression', 'KHR_meshopt_compression')
            if e in json.dumps([gj.get(k) for k in ('extensionsRequired', 'meshes', 'bufferViews')])
        ]
        if packed:
            raise Refuse(
                f'The mesh in this GLB is compressed ({"Draco" if "draco" in packed[0] else "meshopt"}) and cannot be unpacked here. Pick another format on the download page (FBX, OBJ, .blend or uncompressed glTF), or open it in Blender and export a new GLB (with Compression unchecked)'
            )
        tmp = os.path.join(work, '_geo.glb')
        strip_gltf(gj, bufs, tmp)
        mats = gltf_materials(gj, blob, bufs)
        bpy.ops.import_scene.gltf(
            filepath=tmp,
            merge_vertices=False,
            import_shading='NORMALS',
            disable_bone_shape=True,
            import_scene_as_collection=False,
            loglevel=50,
        )
        os.remove(tmp)
        nn = gj.get('nodes', [])
        an = {c['target'].get('node') for a in gj.get('animations', []) for c in a.get('channels', [])}
        info['animations'] = [clean_text(a.get('name', '?'), 40) for a in gj.get('animations', [])]
        info['animated'] = sorted({clean_text(nn[i].get('name', f'node {i}'), 60) for i in an if i is not None})
        for o in bpy.data.objects:
            m = re.match(r'^__n(\d+)', o.name)
            if m:
                o['orig'] = nn[int(m[1])].get('name') or f'node {m[1]}'
        for c in list(bpy.data.collections):
            if 'not_exported' in c.name:
                [bpy.data.objects.remove(o, do_unlink=True) for o in list(c.objects)]
    elif ext == '.fbx':
        try:
            bpy.ops.wm.fbx_import(filepath=model, use_anim=False, mtl_name_collision_mode='MAKE_UNIQUE')
        except Exception as e:
            notes.append(f'The new FBX importer failed, trying the old one ({clean_text(e, 80)})')
            bpy.ops.import_scene.fbx(filepath=model, use_anim=False)
    elif ext == '.obj':
        bpy.ops.wm.obj_import(filepath=model)
    elif ext == '.blend':
        bpy.ops.wm.open_mainfile(filepath=model, load_ui=False, use_scripts=False)
        bpy.context.preferences.filepaths.use_scripts_auto_execute = False
        n = len(bpy.data.texts)
        [bpy.data.texts.remove(t) for t in list(bpy.data.texts)]
        if n:
            notes.append(f'Text/script blocks in the .blend: {n}. They were not run and have been removed')
        dr = 0
        for coll in (
            'objects',
            'meshes',
            'materials',
            'node_groups',
            'shape_keys',
            'scenes',
            'worlds',
            'curves',
            'armatures',
            'lights',
            'cameras',
        ):
            for d in getattr(bpy.data, coll):
                for idb in (d, getattr(d, 'node_tree', None)):
                    if idb is not None and getattr(idb, 'animation_data', None):
                        ad = idb.animation_data
                        dr += len(ad.drivers)
                        [ad.drivers.remove(x) for x in list(ad.drivers)]
        if dr:
            notes.append(f'Driver expressions in the .blend: {dr}. They were not run and have been removed')
        out = [
            l
            for l in bpy.data.libraries
            if not os.path.realpath(bpy.path.abspath(l.filepath)).startswith(os.path.realpath(root) + os.sep)
        ]
        if out:
            notes.append(
                f'The .blend links to external files, not read: {", ".join(clean_text(l.filepath, 60) for l in out[:3])}'
            )
            [bpy.data.libraries.remove(l) for l in out]
        if hasattr(bpy.context.scene, 'frame_set'):
            pass
    else:
        bpy.ops.wm.usd_import(filepath=model, import_cameras=False, import_lights=False)
    acts = {o.name for o in bpy.data.objects if o.animation_data and o.animation_data.action}
    if acts and 'animated' not in info:
        info['animations'] = [clean_text(a.name, 40) for a in bpy.data.actions][:10]
        info['animated'] = sorted(clean_text(a, 60) for a in acts)
    for o in bpy.data.objects:
        if o.type == 'ARMATURE':
            o.data.pose_position = 'REST'
    scene = bpy.context.scene
    vis = {o.name for o in bpy.context.view_layer.objects if o.visible_get()}
    hid = [
        o
        for o in scene.objects
        if o.type == 'MESH' and o.name not in vis and len(o.data.polygons) and not o.get('gltf_hidden')
    ]
    if hid:
        info['hidden'] = [clean_text(o.name, 60) for o in hid]
        if hidden:
            for o in hid:
                o.hide_viewport = False
                o.hide_set(False)
        notes.append(
            f'Hidden objects: {len(hid)}, '
            + ('included as requested' if hidden else 'left out (add --hidden to include them)')
            + ': '
            + ', '.join(info['hidden'][:6])
        )
    for o in bpy.data.objects:
        for md in o.modifiers:
            if md.type == 'SUBSURF' and subsurf is not None:
                md.levels = subsurf
    bpy.context.view_layer.update()
    imgs = {}

    def tex_of(im):
        if im.name not in imgs:
            p = (
                os.path.realpath(bpy.path.abspath(im.filepath_raw or im.filepath or '', library=im.library))
                if (im.filepath_raw or im.filepath)
                else ''
            )
            t = None
            nm = os.path.basename(p) or im.name
            if im.packed_file:
                t = Tex(nm, data=bytes(im.packed_file.data), bimg=im)
            elif p and os.path.isfile(p) and p.startswith(os.path.realpath(root) + os.sep):
                t = Tex(nm, path=p, bimg=im)
            else:  # The path is from the author's computer: look for a file of the same name in the unpacked folder
                b = re.split(r'[\\/]', im.filepath_raw or im.filepath or im.name)[-1].lower()
                hit = (
                    [
                        os.path.join(d, f)
                        for d, _, fs in os.walk(root)
                        for f in fs
                        if f.lower() == b and os.path.splitext(f)[1].lower() in IMAGES
                    ][:1]
                    if b and root != '/'
                    else []
                )
                if hit:
                    t = Tex(nm, path=hit[0])
                else:
                    info.setdefault('missing', []).append(clean_text(im.filepath_raw or im.name, 80))
            imgs[im.name] = t
        return imgs[im.name]

    if gj is None:
        mats = []
        key = {}
    objs, Ps, Fs, Ns, Us, Ms, Os = [], [], [], [], [], [], []
    n0 = 0
    dg = bpy.context.evaluated_depsgraph_get()
    for inst in dg.object_instances:
        ob = inst.object
        if ob.type not in ('MESH', 'CURVE', 'SURFACE', 'FONT', 'META') or (
            inst.is_instance is False and ob.original.name not in vis and not hidden
        ):
            continue
        try:
            me = ob.to_mesh()
        except Exception:
            continue
        if me is None or not len(me.polygons):
            ob.to_mesh_clear()
            continue
        me.calc_loop_triangles()
        nl, nt = len(me.loops), len(me.loop_triangles)
        co = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get('co', co)
        lv = np.empty(nt * 3, 'i')
        me.loop_triangles.foreach_get('loops', lv)
        vi = np.empty(nt * 3, 'i')
        me.loop_triangles.foreach_get('vertices', vi)
        mi = np.empty(nt, 'i')
        me.loop_triangles.foreach_get('material_index', mi)
        cn = np.empty(nl * 3, 'f')
        me.corner_normals.foreach_get('vector', cn)
        layers = list(me.uv_layers)[:3]
        uv = np.zeros((nl, 6))
        act = [i for i, l in enumerate(layers) if l.active_render]
        for i, l in enumerate(layers):
            a = np.empty(nl * 2, 'f')
            l.uv.foreach_get('vector', a)
            uv[:, 2 * i : 2 * i + 2] = a.reshape(-1, 2)
        M = np.array(inst.matrix_world)
        A = M[:3, :3]
        P = co.reshape(-1, 3) @ A.T + M[:3, 3]
        lv = lv.reshape(-1, 3)
        vi = vi.reshape(-1, 3)
        det = np.linalg.det(A)
        if abs(det) < 1e-30:
            ob.to_mesh_clear()
            continue
        N = unit(cn.reshape(-1, 3)[lv] @ np.linalg.inv(A))
        if det < 0:
            lv, vi, N = lv[:, ::-1], vi[:, ::-1], N[:, ::-1]
        slots = [s.material for s in ob.material_slots] or [None]
        sm = []
        for bm in slots:
            if gj is not None:
                k = re.match(r'^__m(\d+)', bm.name) if bm else None
                sm.append(int(k[1]) if k else -1)
                continue
            nm = bm.name if bm else None
            if nm not in key:
                key[nm] = len(mats)
                mats.append(blender_material(bm.original if bm else bm, tex_of) if bm else Mat('no material'))
            sm.append(key[nm])
        g = np.array(sm)[np.clip(mi, 0, len(sm) - 1)]
        orig = ob.original
        name = clean_text(orig.get('orig', orig.name), 100) or 'unnamed'
        chain = []
        p = inst.parent.original if inst.is_instance and inst.parent else orig.parent
        while p is not None and len(chain) < 12:
            chain.append(clean_text(p.get('orig', p.name), 60))
            p = p.parent
        objs.append(
            dict(
                name=name,
                path=chain[::-1],
                tris=nt,
                up=orig.parent.name if orig.parent else '',
                nv=len(me.vertices),
                uvs=[l.name for l in layers],
                uvact=act[0] if act else 0,
            )
        )
        Ps.append(P)
        Fs.append(vi + n0)
        n0 += len(P)
        Ns.append(N)
        Us.append(uv[lv])
        Ms.append(g)
        Os.append(np.full(nt, len(objs) - 1))
        ob.to_mesh_clear()
    if not objs:
        raise Refuse('The file contains no usable mesh')
    mat = np.concatenate(Ms)
    if (mat < 0).any():
        mats.append(Mat('no material'))
        mat[mat < 0] = len(mats) - 1
    s = Soup(
        np.concatenate(Ps),
        np.concatenate(Fs).astype(np.int32),
        np.concatenate(Ns).astype(np.float64),
        np.concatenate(Us),
        mat.astype(np.int16),
        np.concatenate(Os).astype(np.int32),
    )
    ok = np.isfinite(s.P).all(1)
    bad = ~ok[s.F].all(1)
    if bad.any():
        notes.append(f'Faces dropped because their coordinates are not numbers: {int(bad.sum())}')
        s.keep(~bad)
        s.P[~ok] = 0
    pick_uv(s, objs, mats)
    k = rejoin(s, objs)
    if k:
        notes.append(f'Chunks that the download site had cut from larger meshes, joined again: {k}')
    info['license'] = read_license(root, gj, model != os.path.realpath(path))
    info['tris'] = len(s)
    if info.get('missing'):
        notes.append(f'Missing textures ({len(info["missing"])}): ' + ', '.join(info['missing'][:4]))
    return s, objs, mats, info


def rejoin(s, objs):
    """Sketchfab cuts meshes with more than 65535 points into chunks, and the cut may run right through the middle of a
    door. Chunks that have the same parent, the same material, names of the form Object_<number> (or identical names)
    and more points in total than the limit are joined back into one object. Returns how many fewer objects there
    are.
    """
    group = {}
    m0 = np.full(len(objs), -1)
    m0[s.obj] = s.mat
    mix = np.zeros(len(objs), bool)
    mix[s.obj[s.mat != m0[s.obj]]] = True
    for i, o in enumerate(objs):
        if not mix[i]:
            group.setdefault(
                (o['up'], int(m0[i]), 'Object_' if re.fullmatch(r'Object_\d+', o['name']) else o['name']), []
            ).append(i)
    to = np.arange(len(objs))
    for g in group.values():
        if len(g) > 1 and sum(objs[i]['nv'] for i in g) > 65535:
            to[g] = g[0]
            objs[g[0]]['tris'] = sum(objs[i]['tris'] for i in g)
    keep = np.unique(to)
    s.obj = np.searchsorted(keep, to[s.obj]).astype(s.obj.dtype)
    n = len(objs) - len(keep)
    objs[:] = [objs[i] for i in keep]
    return n


def pick_uv(s, objs, mats):
    """Keep only the UV set each material actually uses, and bake the texture offset and scale into the UVs"""
    out = np.zeros((len(s), 3, 2))
    for o, ob in enumerate(objs):
        fo = s.obj == o
        if not fo.any():
            continue
        for m in np.unique(s.mat[fo]):
            f = fo & (s.mat == m)
            u = mats[m].uv
            i = u if isinstance(u, int) else ob['uvs'].index(u) if u in ob['uvs'] else ob['uvact']
            i = min(i, 2) if isinstance(u, int) else i
            uv = s.UV[f][:, :, 2 * i : 2 * i + 2]
            t = getattr(mats[m], 'uvt', None)
            if t:
                sc, r, of = (
                    np.asarray(t.get('scale', [1, 1]), float),
                    float(t.get('rotation', 0)),
                    np.asarray(t.get('offset', [0, 0]), float),
                )
                if t.get('blender'):
                    q = uv * sc
                    uv = (
                        np.stack(
                            [
                                np.cos(r) * q[..., 0] - np.sin(r) * q[..., 1],
                                np.sin(r) * q[..., 0] + np.cos(r) * q[..., 1],
                            ],
                            -1,
                        )
                        + of
                    )
                else:
                    q = np.stack([uv[..., 0], 1 - uv[..., 1]], -1) * sc
                    q = (
                        np.stack(
                            [
                                np.cos(r) * q[..., 0] + np.sin(r) * q[..., 1],
                                -np.sin(r) * q[..., 0] + np.cos(r) * q[..., 1],
                            ],
                            -1,
                        )
                        + of
                    )
                    uv = np.stack([q[..., 0], 1 - q[..., 1]], -1)
            out[f] = uv
    s.UV = out
