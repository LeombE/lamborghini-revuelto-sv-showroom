"""Write GLBs: merge the Soup into meshes by node × material, shrink the textures to the size limit, convert them to a
suitable format and write glTF 2.0 directly.
"""

import io, json, os, re, struct
import numpy as np
from PIL import Image
from ic_geom import unit
from ic_load import LINEAR


def lib_mats():
    import common

    return common.MATS


# ---------- Textures ----------
def normal_direction(im):
    """Tell whether a normal map is OpenGL (green up) or DirectX (green down).
    Real normals come from a height map, so the cross derivatives in the two directions should be equal; if the green
    channel is flipped, they have opposite signs. Returns -1..1: positive = OpenGL, negative = DirectX, near 0 = cannot
    tell.
    """
    a = np.asarray(im.convert('RGB').resize([min(1024, v) for v in im.size], Image.BOX), float) / 127.5 - 1
    z = np.maximum(a[..., 2], 0.2)
    p, q = a[..., 0] / z, a[..., 1] / z
    # Row numbers grow downward but v points up, hence the minus sign
    d = lambda f, ax: (np.roll(f, -1, ax) - np.roll(f, 1, ax))[2:-2, 2:-2]
    pv, qu = -d(p, 0), d(q, 1)
    m = np.hypot(pv, qu)
    k = m > np.quantile(m, 0.5)
    if m.max() < 0.01:
        return 0.0
    pv, qu = pv[k], qu[k]
    return float((pv * qu).sum() / max(np.sqrt((pv**2).sum() * (qu**2).sum()), 1e-12))


def encode(im, kind, quality=88):
    """Return (bytes, mime). Opaque color and roughness use JPEG, images with alpha use WebP, normals use high-quality
    JPEG without chroma subsampling (PNG for small images).
    """
    b = io.BytesIO()
    if im.mode == 'RGBA':
        im.save(b, 'WEBP', quality=quality, method=4)
        return b.getvalue(), 'image/webp'
    if kind == 'normal':
        im.save(b, 'PNG', optimize=False)
        if b.tell() < 400_000:
            return b.getvalue(), 'image/png'
        b = io.BytesIO()
        im.save(b, 'JPEG', quality=max(quality, 92), subsampling=0)
        return b.getvalue(), 'image/jpeg'
    im.save(b, 'JPEG', quality=quality, subsampling=0 if kind == 'orm' else 2)
    return b.getvalue(), 'image/jpeg'


class Images:
    """Texture pool of one GLB: identical content is stored only once. No texture is larger than limit; write() shrinks
    them further when the file is too large.
    """

    def __init__(s, limit=2048):
        s.limit, s.pool, s.key, s.notes = limit, [], {}, []

    def fit(s, im):
        k = s.limit / max(im.size)
        return im if k >= 1 else im.resize([max(1, round(v * k)) for v in im.size], Image.LANCZOS)

    def put(s, key, make, kind):
        key = (key, kind)
        if key not in s.key:
            im = make()
            s.key[key] = None if im is None else len(s.pool)
            im is not None and s.pool.append(
                dict(im=s.fit(im), kind=kind, name=re.sub(r'[^\w\-]+', '_', str(key[0]))[:60])
            )
        return s.key[key]

    def material(s, m, name, inside=False):
        """Convert the unified material description m to a glTF material"""
        g = {'name': name, 'pbrMetallicRoughness': {}}
        p = g['pbrMetallicRoughness']
        T = lambda i: {'index': i}
        ids = lambda *t: '_'.join(x.name if x is not None else '-' for x in t)
        alpha = float(m.alpha)
        blend = m.mode != 'OPAQUE' or m.trans > 0.3 or alpha < 0.98
        base = m.base_tex.image(s.limit) if m.base_tex is not None else None
        at = m.alpha_tex.image(s.limit) if m.alpha_tex is not None and blend else None
        if base is not None:

            def color():
                im = base.convert('RGB')
                if at is not None:
                    a = (
                        at.getchannel('A')
                        if m.alpha_ch == 'A' and at.mode == 'RGBA'
                        else at.convert('RGB').getchannel({'R': 0, 'G': 1, 'B': 2}.get(m.alpha_ch, 0))
                    )
                    im.putalpha(a.resize(im.size, Image.LANCZOS))
                return im

            i = s.put(ids(m.base_tex, m.alpha_tex if at is not None else None), color, 'base')
            p['baseColorTexture'] = T(i)
        p['baseColorFactor'] = [
            round(float(v), 4)
            for v in (
                *np.clip(m.base[:3], 0, 1),
                1.0 if at is not None and alpha > 0.98 else min(alpha, 0.35) if m.trans > 0.5 else alpha,
            )
        ]
        met = m.metal_tex.image(s.limit) if m.metal_tex is not None else None
        rou = m.rough_tex.image(s.limit) if m.rough_tex is not None else None
        sg = getattr(m, 'sg_tex', None)
        if met is not None or rou is not None:

            def orm():
                size = max([i.size for i in (met, rou) if i is not None])
                ch = lambda im, c: im.convert('RGBA').getchannel(c or 'R').resize(size, Image.LANCZOS)
                inv = lambda i, v: Image.eval(i, lambda q: 255 - q) if v else i
                w = Image.new('L', size, 255)
                return Image.merge(
                    'RGB',
                    (
                        w,
                        inv(ch(rou, m.rough_ch), m.rough_inv) if rou is not None else w,
                        inv(ch(met, m.metal_ch), m.metal_inv) if met is not None else w,
                    ),
                )

            p['metallicRoughnessTexture'] = T(
                s.put(ids(m.metal_tex, m.rough_tex) + f'{m.metal_ch}{m.rough_ch}{m.metal_inv}{m.rough_inv}', orm, 'orm')
            )
        elif (
            sg is not None and (im := sg.image(s.limit)) is not None
        ):  # Specular/glossiness: inverted glossiness becomes roughness, bright specular becomes metal

            def orm2():
                a = np.asarray(im.convert('RGBA'), float)
                sp = LINEAR(a[..., :3] / 255).max(-1)
                return Image.fromarray(
                    np.stack(
                        [np.full(sp.shape, 255), 255 - a[..., 3], np.clip((sp - 0.06) / 0.3, 0, 1) * 255], -1
                    ).astype(np.uint8)
                )

            p['metallicRoughnessTexture'] = T(s.put(ids(sg) + 'sg', orm2, 'orm'))
        p['metallicFactor'], p['roughnessFactor'] = (
            round(float(np.clip(m.metal, 0, 1)), 4),
            round(float(np.clip(m.rough, 0.02, 1)), 4),
        )
        if sg is not None and 'metallicRoughnessTexture' in p:
            p['metallicFactor'] = p['roughnessFactor'] = 1.0
        nt = m.normal_tex.image(s.limit) if m.normal_tex is not None else None
        if nt is not None:
            # Grayscale bump map: convert it to normals on the spot
            if m.bump or np.asarray(nt.convert('RGB').resize((16, 16)), float).mean((0, 1))[2] < 140:

                def nrm():
                    h = np.asarray(nt.convert('L'), float) / 255
                    k = 2.5 * min(m.normal_k, 1.5)
                    n = np.stack(
                        [
                            -(np.roll(h, -1, 1) - np.roll(h, 1, 1)) * k,
                            (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * k,
                            np.ones_like(h),
                        ],
                        -1,
                    )
                    return Image.fromarray(((unit(n) * 0.5 + 0.5) * 255).round().astype(np.uint8))

                g['normalTexture'] = {**T(s.put(ids(m.normal_tex) + 'bump', nrm, 'normal')), 'scale': 1.0}
            else:
                d = normal_direction(nt)
                hint = re.search(r'(?<![a-z])(dx|directx)(?![a-z])', m.normal_tex.name.lower())
                gl = re.search(r'(?<![a-z])(gl|opengl)(?![a-z])', m.normal_tex.name.lower())
                dx = d < -0.08 if abs(d) > 0.08 else bool(m.normal_dx or hint) and not gl
                s.notes.append(
                    f'{name} normal map {m.normal_tex.name}: {"DirectX convention, green channel flipped" if dx else "OpenGL convention, left as is"} (test value {d:+.2f}{", too flat to tell, judged by file name and settings" if abs(d) <= 0.08 else ""})'
                )

                def nrm2():
                    r, gg, b = nt.convert('RGB').split()
                    return Image.merge('RGB', (r, Image.eval(gg, lambda q: 255 - q) if dx else gg, b))

                g['normalTexture'] = {
                    **T(s.put(ids(m.normal_tex) + ('dx' if dx else ''), nrm2, 'normal')),
                    'scale': round(float(m.normal_k), 3),
                }
        e = np.asarray(m.emit[:3], float) * m.emit_k
        if e.max() > 0.005:
            et = m.emit_tex.image(s.limit) if m.emit_tex is not None else None
            k = max(float(e.max()), 1.0)
            g['emissiveFactor'] = [round(float(v), 4) for v in np.clip(e / k, 0, 1)]
            if k > 1.001:
                g['extensions'] = {'KHR_materials_emissive_strength': {'emissiveStrength': round(min(k, 12.0), 3)}}
            if et is not None:
                g['emissiveTexture'] = T(s.put(ids(m.emit_tex) + 'e', lambda: et.convert('RGB'), 'base'))
        if blend:
            mask = m.mode == 'MASK'
            g['alphaMode'] = 'MASK' if mask else 'BLEND'
            mask and g.__setitem__('alphaCutoff', m.cutoff)
        if m.double:
            g['doubleSided'] = True
        if m.coat > 0.05:
            g.setdefault('extensions', {})['KHR_materials_clearcoat'] = {
                'clearcoatFactor': round(float(m.coat), 3),
                'clearcoatRoughnessFactor': 0.05,
            }
        return g


def lib_material(name):
    c, me, ro, coat, a, em = lib_mats()[name]
    g = {
        'name': name,
        'pbrMetallicRoughness': {'baseColorFactor': [*c, a], 'metallicFactor': me, 'roughnessFactor': ro},
    }
    if a < 1:
        g['alphaMode'] = 'BLEND'
    if a < 1 or name in ('M_glass', 'M_glass_tint'):
        g['doubleSided'] = True
    if coat:
        g['extensions'] = {'KHR_materials_clearcoat': {'clearcoatFactor': coat, 'clearcoatRoughnessFactor': 0.03}}
    if em:
        g['emissiveFactor'] = [min(1.0, v) for v in c]
        g.setdefault('extensions', {})['KHR_materials_emissive_strength'] = {'emissiveStrength': float(em)}
    return g


# ---------- Meshes ----------
def box_uv(P):
    """1 UV = 1 m, projected according to the direction each face points, same as common.box_uv. P: (n,3,3) triangles in
    whole-car coordinates.
    """
    # Blender's (y,z), (x,z), (x,y) expressed in web coordinates
    n = np.abs(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]))
    k = n.argmax(1)[:, None]
    x, y, z = P[..., 0], P[..., 1], P[..., 2]
    return np.stack([np.where(k == 0, -z, x), np.where(k == 1, -z, y)], -1)


def indexed(tri, nrm, uv):
    """Triangle corners -> deduplicated vertex arrays and indices"""
    p = tri.reshape(-1, 3).astype(np.float32)
    n = nrm.reshape(-1, 3).astype(np.float32)
    t = np.stack([uv[..., 0], 1 - uv[..., 1]], -1).reshape(-1, 2).astype(np.float32)
    key = np.concatenate([np.round(p * 2e5), np.round(n * 500), np.round(t * 2e4)], 1).astype(np.int32)
    v = np.ascontiguousarray(key).view(np.dtype((np.void, key.dtype.itemsize * key.shape[1]))).ravel()
    _, first, inv = np.unique(v, return_index=True, return_inverse=True)
    inv = inv.ravel()
    order = np.argsort(first)
    rank = np.empty(len(order), int)
    rank[order] = np.arange(len(order))
    return p[first[order]], n[first[order]], t[first[order]], rank[inv].astype(np.uint32)


class Glb:
    def __init__(g):
        g.nodes, g.meshes, g.acc, g.views, g.buf, g.mats, g.matkey, g.tris, g.size = [], [], [], [], [], [], {}, 0, 0

    def node(g, name, parent=None, pos=None, quat=None):
        n = {'name': name}
        if pos is not None and np.abs(pos).max() > 1e-9:
            n['translation'] = [round(float(v), 6) for v in pos]
        if quat is not None:
            n['rotation'] = [round(float(v), 7) for v in quat]
        g.nodes.append(n)
        i = len(g.nodes) - 1
        if parent is not None:
            g.nodes[parent].setdefault('children', []).append(i)
        else:
            n['_root'] = True
        return i

    def view(g, b, target=None):
        pad = -g.size % 4
        g.buf.append(b'\0' * pad + b)
        g.size += pad
        v = {'buffer': 0, 'byteOffset': g.size, 'byteLength': len(b)}
        g.size += len(b)
        if target:
            v['target'] = target
        g.views.append(v)
        return len(g.views) - 1

    def array(g, a, kind, comp, target):
        d = {'bufferView': g.view(a.tobytes(), target), 'componentType': comp, 'count': len(a), 'type': kind}
        if kind == 'VEC3' and target == 34962 and a.shape[1] == 3:
            d['min'], d['max'] = [float(v) for v in a.min(0)], [float(v) for v in a.max(0)]
        g.acc.append(d)
        return len(g.acc) - 1

    def mesh(g, node, tri, nrm, uv, mat, own=False, name=None):
        """Add a mesh. With own=True it sits directly on this node (the screens need that), otherwise on a new child
        node.
        """
        p, n, t, i = indexed(tri, nrm, uv)
        ix = i.astype(np.uint16) if len(p) < 65535 else i
        pr = {
            'attributes': {
                'POSITION': g.array(p, 'VEC3', 5126, 34962),
                'NORMAL': g.array(n, 'VEC3', 5126, 34962),
                'TEXCOORD_0': g.array(t, 'VEC2', 5126, 34962),
            },
            'indices': g.array(ix, 'SCALAR', 5123 if ix.dtype == np.uint16 else 5125, 34963),
            'material': mat,
        }
        k = node if own else g.node(name, node)
        g.meshes.append({'name': g.nodes[k]['name'], 'primitives': [pr]})
        g.nodes[k]['mesh'] = len(g.meshes) - 1
        g.tris += len(tri)

    def material(g, key, make):
        if key not in g.matkey:
            g.matkey[key] = len(g.mats)
            g.mats.append(make())
        return g.matkey[key]

    def write(g, path, images=None, extras=None, limit=20e6):
        """Write the file. If the textures push it over the size limit, first lower the quality, then shrink the
        textures until it fits.
        """
        pool = images.pool if images else []
        q, k, base = 88, 1.0, (list(g.buf), list(g.views), g.size)
        for step in range(9):
            g.buf, g.views, g.size = list(base[0]), list(base[1]), base[2]
            imgs, tex, webp = [], [], False
            for x in pool:
                im = x['im'] if k == 1 else x['im'].resize([max(4, round(v * k)) for v in x['im'].size], Image.LANCZOS)
                b, mime = encode(im, x['kind'], q)
                w = mime == 'image/webp'
                webp |= w
                imgs.append({'bufferView': g.view(b), 'mimeType': mime, 'name': x['name']})
                tex.append(
                    {
                        'sampler': 0,
                        **(
                            {'extensions': {'EXT_texture_webp': {'source': len(imgs) - 1}}}
                            if w
                            else {'source': len(imgs) - 1}
                        ),
                    }
                )
            if g.size < limit * 0.97 or not pool:
                break
            q, k = (78, k) if q == 88 else (q, k * 0.75)
        ext = {e for m in g.mats for e in m.get('extensions', {})} | ({'EXT_texture_webp'} if webp else set())
        nodes = [{a: b for a, b in n.items() if a != '_root'} for n in g.nodes]
        j = {
            'asset': {'version': '2.0', 'generator': 'revuelto import_car', **({'extras': extras} if extras else {})},
            'scene': 0,
            'scenes': [{'nodes': [i for i, n in enumerate(g.nodes) if n.get('_root')]}],
            'nodes': nodes,
            'meshes': g.meshes,
            'accessors': g.acc,
            'materials': g.mats,
        }
        if imgs:
            j |= {
                'images': imgs,
                'textures': tex,
                'samplers': [{'magFilter': 9729, 'minFilter': 9987, 'wrapS': 10497, 'wrapT': 10497}],
            }
        if ext:
            j['extensionsUsed'] = sorted(ext)
        if webp:
            j['extensionsRequired'] = ['EXT_texture_webp']
        if not g.meshes:
            j.pop('meshes')
            j.pop('accessors')
            j.pop('materials')
        g.buf.append(b'\0' * (-g.size % 4))
        g.size += len(g.buf[-1])
        j |= {'bufferViews': g.views, 'buffers': [{'byteLength': g.size}]}
        s = json.dumps(j, ensure_ascii=False, separators=(',', ':')).encode()
        s += b' ' * (-len(s) % 4)
        tmp = path + '.tmp~'
        with open(tmp, 'wb') as f:
            f.write(
                b'glTF'
                + struct.pack('<II', 2, 28 + len(s) + g.size)
                + struct.pack('<I', len(s))
                + b'JSON'
                + s
                + struct.pack('<I', g.size)
                + b'BIN\0'
            )
            [f.write(b) for b in g.buf]
        os.replace(tmp, path)
        return os.path.getsize(path), k, q
