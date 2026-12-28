"""Shared modeling helpers. Every part script uses them, so coordinates, material names, UVs and export settings stay
consistent.
Coordinate convention: function arguments are always web coordinates (x, y up, z forward) in meters; they are converted
to Blender coordinates (x, -z, y) internally.
"""

import bpy, bmesh, math, os
from mathutils import Vector, Matrix


def B(p):
    """Web coordinates -> Blender coordinates"""
    x, y, z = p
    return Vector((x, -z, y))


def T(v):
    """Blender coordinates -> web coordinates"""
    return (v[0], v[2], -v[1])


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    # Blender names new objects in the language of its interface, and these names end up in the models
    bpy.context.preferences.view.use_translate_new_dataname = False


# Preview material parameters: (color, metalness, roughness, clear coat, alpha, emission strength). The web page swaps
# in better materials by name
MATS = {
    'M_paint': ((0.27, 0.37, 0.42), 0.7, 0.3, 1, 1, 0),
    'M_carbon': ((0.012, 0.013, 0.015), 0.2, 0.3, 1, 1, 0),
    'M_carbon_matte': ((0.014, 0.015, 0.017), 0.1, 0.55, 0, 1, 0),
    'M_carbon_deep': ((0.005, 0.005, 0.006), 0.1, 0.5, 0, 1, 0),
    'M_black': ((0.006, 0.006, 0.007), 0, 0.65, 0, 1, 0),
    'M_gloss': ((0.003, 0.003, 0.003), 0, 0.1, 1, 1, 0),
    'M_glass': ((0.02, 0.03, 0.035), 0, 0.02, 0, 0.35, 0),
    'M_glass_tint': ((0.004, 0.005, 0.006), 0, 0.03, 0, 0.75, 0),
    'M_rim': ((0.01, 0.01, 0.011), 0.9, 0.25, 1, 1, 0),
    'M_rubber': ((0.006, 0.006, 0.006), 0, 0.9, 0, 1, 0),
    'M_caliper': ((0.5, 0.008, 0.006), 0, 0.35, 1, 1, 0),
    'M_disc': ((0.2, 0.2, 0.21), 1, 0.4, 0, 1, 0),
    'M_metal': ((0.32, 0.33, 0.35), 1, 0.35, 0, 1, 0),
    'M_chrome': ((0.8, 0.8, 0.82), 1, 0.08, 0, 1, 0),
    'M_exhaust': ((0.25, 0.24, 0.26), 1, 0.28, 0, 1, 0),
    'M_mesh': ((0.004, 0.004, 0.004), 0, 0.8, 0, 1, 0),
    'M_honeycomb': ((0.013, 0.013, 0.014), 0, 0.45, 0, 1, 0),
    'M_reflector': ((0.09, 0.003, 0.004), 0, 0.1, 1, 1, 0),
    'M_lens': ((0.8, 0.85, 0.9), 0, 0.02, 0, 0.15, 0),
    'M_accent': ((0.5, 0.006, 0.008), 0, 0.35, 1, 1, 0),
    'M_engine': ((0.02, 0.02, 0.022), 0.1, 0.6, 0, 1, 0),
    'M_badge': ((0.55, 0.36, 0.08), 1, 0.3, 0, 1, 0),
    'M_plate': ((0.02, 0.02, 0.02), 0, 0.4, 0, 1, 0),
    'M_light_drl': ((0.8, 0.9, 1), 0, 0.3, 0, 1, 4),
    'M_light_low': ((0.9, 0.9, 0.85), 0, 0.2, 0, 1, 0.2),
    'M_light_tail': ((1, 0.02, 0.01), 0, 0.3, 0, 1, 3),
    'M_light_brake': ((0.5, 0.01, 0.01), 0, 0.3, 0, 1, 0.3),
    'M_light_turn': ((0.9, 0.35, 0.02), 0, 0.3, 0, 1, 0.2),
    'M_rubber_text': ((0.16, 0.16, 0.155), 0, 0.85, 0, 1, 0),
    'M_white': ((0.75, 0.75, 0.74), 0, 0.5, 0, 1, 0),
    'M_flag_green': ((0.01, 0.28, 0.06), 0, 0.5, 0, 1, 0),
    'M_alcantara': ((0.012, 0.012, 0.014), 0, 0.95, 0, 1, 0),
    'M_leather': ((0.014, 0.014, 0.016), 0, 0.5, 0, 1, 0),
    'M_leather_light': ((0.33, 0.4, 0.43), 0, 0.5, 0, 1, 0),
    'M_stitch': ((0.55, 0.01, 0.01), 0, 0.7, 0, 1, 0),
    'M_int_carbon': ((0.01, 0.011, 0.013), 0.1, 0.35, 0.8, 1, 0),
    'M_int_black': ((0.008, 0.008, 0.009), 0, 0.7, 0, 1, 0),
    'M_int_gloss': ((0.003, 0.003, 0.003), 0, 0.1, 1, 1, 0),
    'M_int_metal': ((0.3, 0.31, 0.33), 1, 0.35, 0, 1, 0),
    'M_int_metal_dark': ((0.06, 0.063, 0.069), 1, 0.35, 0, 1, 0),
    'M_knob_red': ((0.33, 0.006, 0.0085), 0.85, 0.3, 0, 1, 0),
    'M_belt': ((0.45, 0.008, 0.01), 0, 0.85, 0, 1, 0),
    'M_carpet': ((0.005, 0.005, 0.006), 0, 1, 0, 1, 0),
    'M_int_accent': ((0.5, 0.008, 0.01), 0, 0.45, 0, 1, 0),
    'M_ambient': ((1, 0.3, 0.05), 0, 0.4, 0, 1, 2),
    'M_btn': ((0.01, 0.01, 0.012), 0, 0.5, 0, 1, 0),
    'M_btn_lit': ((0.9, 0.9, 0.9), 0, 0.5, 0, 1, 0.8),
    'M_start_red': ((0.55, 0.008, 0.006), 0, 0.3, 1, 1, 0),
    'M_mirror': ((0.9, 0.9, 0.92), 1, 0.02, 0, 1, 0),
    'M_headliner': ((0.01, 0.01, 0.012), 0, 1, 0, 1, 0),
    'M_screen_driver': ((0.02, 0.05, 0.08), 0, 0.1, 0, 1, 0.4),
    'M_screen_center': ((0.02, 0.05, 0.08), 0, 0.1, 0, 1, 0.4),
    'M_screen_passenger': ((0.02, 0.05, 0.08), 0, 0.1, 0, 1, 0.4),
}


def mat(name):
    m = bpy.data.materials.get(name)
    if m:
        return m
    if name not in MATS:
        raise ValueError('material name not in the contract: ' + name)
    c, me, ro, coat, a, em = MATS[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*c, 1)
    b.inputs['Metallic'].default_value = me
    b.inputs['Roughness'].default_value = ro
    b.inputs['Coat Weight'].default_value = coat
    b.inputs['Alpha'].default_value = a
    if em:
        b.inputs['Emission Color'].default_value = (*c, 1)
        b.inputs['Emission Strength'].default_value = em
    return m


def link(o, parent=None):
    bpy.context.scene.collection.objects.link(o)
    if parent:
        o.parent = parent
    return o


def empty(name, pos=(0, 0, 0), parent=None, quat=None):
    """Pivot of a part. pos is in web coordinates (relative to the parent node)"""
    e = bpy.data.objects.new(name, None)
    e.empty_display_size = 0.05
    e.location = B(pos)
    e.rotation_mode = 'QUATERNION'
    if quat:
        e.rotation_quaternion = quat
    return link(e, parent)


def mesh(name, verts, faces, material, parent=None, smooth=True, uvs=None):
    """Build a mesh from points and faces in web coordinates. uvs is optional: one (u, v) per face corner"""
    me = bpy.data.meshes.new(name)
    me.from_pydata([B(v) for v in verts], [], faces)
    me.update()
    if uvs:
        l = me.uv_layers.new(name='UVMap')
        [setattr(l.data[i], 'uv', uv) for i, uv in enumerate(uvs)]
    for p in me.polygons:
        p.use_smooth = smooth
    o = bpy.data.objects.new(name, me)
    me.materials.append(mat(material))
    return link(o, parent)


def activate(o):
    bpy.ops.object.select_all(action='DESELECT')
    o.select_set(True)
    bpy.context.view_layer.objects.active = o


def modifier(o, kind, apply=True, **kw):
    m = o.modifiers.new(kind, kind)
    [setattr(m, k, v) for k, v in kw.items()]
    if apply:
        activate(o)
        bpy.ops.object.modifier_apply(modifier=m.name)
    return m


def bevel(o, width=0.003, segments=2, angle=30):
    modifier(
        o,
        'BEVEL',
        width=width,
        segments=segments,
        limit_method='ANGLE',
        angle_limit=math.radians(angle),
        harden_normals=False,
    )
    return o


def subsurf(o, levels=2):
    modifier(o, 'SUBSURF', levels=levels, render_levels=levels)
    return o


def solidify(o, thickness=0.003, offset=-1):
    modifier(o, 'SOLIDIFY', thickness=thickness, offset=offset)
    return o


def boolean(o, cutter, op='DIFFERENCE', remove=True):
    modifier(o, 'BOOLEAN', operation=op, object=cutter, solver='EXACT')
    if remove:
        bpy.data.objects.remove(cutter, do_unlink=True)
    return o


def sharp(o, angle=32):
    """Shade bends smaller than angle smooth and keep larger ones as hard edges"""
    for p in o.data.polygons:
        p.use_smooth = True
    o.data.set_sharp_from_angle(angle=math.radians(angle))
    return o


def fix_normals(o):
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(o.data)
    bm.free()
    return o


def mirrored(o, name=None, parent=None):
    """Make a left/right mirrored copy (x negated) and flip its normals back to the correct side"""
    c = o.copy()
    c.data = o.data.copy()
    c.name = name or o.name.replace('_L', '_R')
    c.data.transform(Matrix.Scale(-1, 4, (1, 0, 0)))
    c.data.flip_normals()
    c.location.x *= -1
    return link(c, parent)


def join(objs, name):
    objs = [o for o in objs if o]
    activate(objs[0])
    [o.select_set(True) for o in objs]
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    objs[0].name = objs[0].data.name = name
    return objs[0]


def box_uv(o):
    """Project UVs along the normal direction, 1 UV unit = 1 m. Repeating textures such as carbon fiber and leather rely
    on this for their scale
    """
    me = o.data
    l = me.uv_layers.get('UVMap') or me.uv_layers.new(name='UVMap')
    mw = o.matrix_world
    for p in me.polygons:
        n = mw.to_3x3() @ p.normal
        ax = max(range(3), key=lambda i: abs(n[i]))
        for li in p.loop_indices:
            c = mw @ me.vertices[me.loops[li].vertex_index].co
            l.data[li].uv = (c.y, c.z) if ax == 0 else (c.x, c.z) if ax == 1 else (c.x, c.y)


def tris():
    n = 0
    for o in bpy.context.scene.objects:
        if o.type == 'MESH':
            o.data.calc_loop_triangles()
            n += len(o.data.loop_triangles)
    return n


def merge_by_material(parent_obj, prefix):
    """Merge static meshes that share a parent and a material, to reduce draw calls. Leave out parts whose names carry
    meaning (btn_, screen_ and so on)
    """
    groups = {}
    for o in list(parent_obj.children):
        if o.type == 'MESH' and len(o.data.materials) == 1:
            groups.setdefault(o.data.materials[0].name, []).append(o)
    return [join(v, f'{prefix}_{k[2:]}') for k, v in groups.items()]


def export(path):
    """Fill in UVs and export the GLB. Meshes whose names start with screen_ or that carry the keep_uv flag keep their
    own UVs
    """
    bpy.context.view_layer.update()
    for o in bpy.context.scene.objects:
        if o.type == 'MESH' and not o.name.startswith('screen_') and not o.get('keep_uv'):
            box_uv(o)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=path,
        export_format='GLB',
        export_yup=True,
        export_apply=True,
        export_animations=False,
        export_cameras=False,
        export_lights=False,
        export_image_format='NONE',
    )
    print(f'exported {path}  {os.path.getsize(path) / 1e6:.2f} MB  {tris()} triangles')
