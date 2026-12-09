"""Geometry-Nodes construction system.

Every structure is one object: a point cloud (one point per stone / beam /
scaffold part, see masonry.Layout) + the `HCS_Build` GN modifier.

Modifier inputs (all animatable, driven from the Controller's `T` by default):
    Progress  0..1  how much of the structure is built (stones appear in
                    construction order and are lowered into place)
    Strike    0..1  removal of temporary works (scaffold, centering) — top down
    Drop      m     how far a fresh stone is lowered (crane hoist effect)
    Window    0..1  fraction of Progress over which a stone animates in

Because Progress is an ordinary animatable value, the construction can be
retimed in the Graph Editor / Dope Sheet, or re-driven per scene.
"""
import math
import bmesh
import bpy
import numpy as np
from mathutils import Vector
from . import util, materials as M
from .masonry import INST, INST_NAMES

GN_NAME = "HCS_Build"


# ------------------------------------------------------------- instance parts
def _bevel_block(name, col, mat, seed, rough=0.012, bevel=0.06):
    """Unit (1x1x1) ashlar block, chamfered edges, slight hand-dressed irregularity."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.bevel(bm, geom=bm.verts[:] + bm.edges[:], offset=bevel, segments=1, affect='EDGES',
                    profile=0.5)
    r = np.random.default_rng(seed)
    for v in bm.verts:
        v.co += Vector(r.normal(0, rough, 3))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = False
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    me.materials.append(mat)
    return ob


def _box(name, col, mat, origin_bottom=False):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    if origin_bottom:
        for v in bm.verts:
            v.co.z += 0.5
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    me.materials.append(mat)
    return ob


def _pole(name, col, mat, verts=8):
    """Unit pole: radius 0.5, Z 0..1 (origin at bottom)."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=verts, radius1=0.5, radius2=0.46, depth=1.0)
    for v in bm.verts:
        v.co.z += 0.5
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    me.materials.append(mat)
    return ob


def _trench(name, col, soil_dark, soil):
    """Unit trench segment: dark cut floor flush with ground plus raw edges."""
    verts, faces = [], []
    # floor (slightly above terrain so it reads), x -0.5..0.5, y -0.5..0.5
    w = 0.5
    verts += [(-0.5, -w * 0.8, 0.6), (0.5, -w * 0.8, 0.6), (0.5, w * 0.8, 0.6), (-0.5, w * 0.8, 0.6)]
    faces.append((0, 1, 2, 3))
    # sloped lips
    verts += [(-0.5, -w, 1.0), (0.5, -w, 1.0), (0.5, w, 1.0), (-0.5, w, 1.0)]
    faces.append((4, 5, 1, 0))
    faces.append((3, 2, 6, 7))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.materials.append(soil_dark)
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    return ob


def _mound(name, col, mat):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=6, radius=0.5)
    r = np.random.default_rng(3)
    for v in bm.verts:
        if v.co.z < 0:
            v.co.z = 0
        v.co.z *= 2.0
        v.co += Vector((r.normal(0, 0.04), r.normal(0, 0.04), r.normal(0, 0.03) if v.co.z > 0 else 0))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    me.materials.append(mat)
    return ob


def make_instance_parts(mats):
    """Create the shared instance collection (names sorted = INST order)."""
    col = util.hidden_collection("HCS_Inst")
    if len(col.objects) == len(INST):
        return col
    src = {
        "block_a": lambda n: _bevel_block(n, col, mats["ashlar"], 1),
        "block_b": lambda n: _bevel_block(n, col, mats["ashlar"], 2, rough=0.016),
        "block_c": lambda n: _bevel_block(n, col, mats["ashlar"], 3, rough=0.02, bevel=0.08),
        "rubble": lambda n: _box(n, col, mats["rubble"]),
        "slit": lambda n: _box(n, col, M.simple("Slit_Dark", (0.01, 0.01, 0.01), rough=1.0, noise=0.0)),
        "pole": lambda n: _pole(n, col, mats["timber"]),
        "plank": lambda n: _box(n, col, mats["timber_fresh"]),
        "trench": lambda n: _trench(n, col, mats["soil_dark"], mats["soil"]),
        "mound": lambda n: _mound(n, col, mats["soil"]),
        "slab": lambda n: _bevel_block(n, col, mats["ashlar_dark"], 4, rough=0.006, bevel=0.03),
        "beam": lambda n: _box(n, col, mats["timber"]),
        "slate": lambda n: _box(n, col, mats["slate"]),
        "thatch": lambda n: _box(n, col, mats["thatch"]),
        "wattle": lambda n: _box(n, col, M.wattle()),
        "mortar": lambda n: _box(n, col, mats["mortar"]),
        "found": lambda n: _bevel_block(n, col, mats["rubble"], 5, rough=0.03, bevel=0.1),
    }
    for nm in INST_NAMES:
        idx = INST[nm]
        ob = src[nm](f"I{idx:02d}_{nm}")
        ob.location = (0, 0, -1000)  # keep sources out of sight
    return col


# ------------------------------------------------------------- GN node group
def build_group(name=GN_NAME, collection="HCS_Inst"):
    ng = bpy.data.node_groups.get(name)
    if ng:
        return ng
    ng = bpy.data.node_groups.new(name, 'GeometryNodeTree')
    itf = ng.interface
    itf.new_socket("Geometry", in_out='INPUT', socket_type='NodeSocketGeometry')
    s_p = itf.new_socket("Progress", in_out='INPUT', socket_type='NodeSocketFloat')
    s_p.default_value = 1.0; s_p.min_value = 0.0; s_p.max_value = 1.0
    s_s = itf.new_socket("Strike", in_out='INPUT', socket_type='NodeSocketFloat')
    s_s.default_value = 0.0
    s_d = itf.new_socket("Drop", in_out='INPUT', socket_type='NodeSocketFloat')
    s_d.default_value = 1.6
    s_w = itf.new_socket("Window", in_out='INPUT', socket_type='NodeSocketFloat')
    s_w.default_value = 0.012
    itf.new_socket("Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry')

    N = ng.nodes
    L = ng.links.new

    def node(t, x, y, **kw):
        n = N.new(t)
        n.location = (x, y)
        for k, v in kw.items():
            setattr(n, k, v)
        return n

    def attr(name, dtype, x, y):
        n = node('GeometryNodeInputNamedAttribute', x, y, data_type=dtype)
        n.inputs['Name'].default_value = name
        return n.outputs['Attribute']

    def math_(op, a, b, x, y, clamp=False):
        n = node('ShaderNodeMath', x, y, operation=op, use_clamp=clamp)
        for i, v in enumerate((a, b)):
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                L(v, n.inputs[i])
        return n.outputs[0]

    gi = node('NodeGroupInput', -1600, 0)
    go = node('NodeGroupOutput', 1400, 0)

    birth = attr("birth", 'FLOAT', -1400, 300)
    death = attr("death", 'FLOAT', -1400, 150)
    mode = attr("mode", 'INT', -1400, 0)
    size = attr("size", 'FLOAT_VECTOR', -1400, -150)
    rot = attr("rot", 'FLOAT_VECTOR', -1400, -300)
    itype = attr("itype", 'INT', -1400, -450)

    # visibility: birth <= progress  and  death > strike
    born = math_('LESS_THAN', birth, gi.outputs['Progress'], -1100, 300)  # birth < progress
    alive = math_('GREATER_THAN', death, gi.outputs['Strike'], -1100, 150)
    vis = math_('MULTIPLY', born, alive, -900, 250)
    inv = math_('SUBTRACT', 1.0, vis, -700, 250)
    dele = node('GeometryNodeDeleteGeometry', -500, 500, domain='POINT')
    L(gi.outputs['Geometry'], dele.inputs['Geometry'])
    L(inv, dele.inputs['Selection'])

    # animation factor e = smoothstep((progress - birth)/window)
    dp = math_('SUBTRACT', gi.outputs['Progress'], birth, -1100, -650)
    t = math_('DIVIDE', dp, gi.outputs['Window'], -900, -650, clamp=True)
    mr = node('ShaderNodeMapRange', -700, -650, interpolation_type='SMOOTHERSTEP')
    L(t, mr.inputs['Value'])
    e = mr.outputs['Result']
    one_m_e = math_('SUBTRACT', 1.0, e, -500, -650)

    # strike shrink: s = clamp((death - strike)/0.01)
    ds = math_('SUBTRACT', death, gi.outputs['Strike'], -1100, -850)
    sf = math_('DIVIDE', ds, 0.012, -900, -850, clamp=True)

    # mode flags
    m0 = node('FunctionNodeCompare', -1100, -1050, data_type='INT', operation='EQUAL')
    L(mode, m0.inputs[0]); m0.inputs[1].default_value = 0
    m1 = node('FunctionNodeCompare', -1100, -1200, data_type='INT', operation='EQUAL')
    L(mode, m1.inputs[0]); m1.inputs[1].default_value = 1
    m2 = node('FunctionNodeCompare', -1100, -1350, data_type='INT', operation='EQUAL')
    L(mode, m2.inputs[0]); m2.inputs[1].default_value = 2

    # z offset (mode 0): (1-e)*drop
    offz = math_('MULTIPLY', one_m_e, gi.outputs['Drop'], -300, -650)
    offz2 = math_('MULTIPLY', offz, m0.outputs[0], -100, -650)
    off = node('ShaderNodeCombineXYZ', 100, -650)
    L(offz2, off.inputs['Z'])
    setp = node('GeometryNodeSetPosition', -100, 500)
    L(dele.outputs['Geometry'], setp.inputs['Geometry'])
    L(off.outputs[0], setp.inputs['Offset'])

    # scale factors
    # zf = mode1 ? max(e,0.01) : 1
    emax = math_('MAXIMUM', e, 0.01, -300, -900)
    zf_sw = node('GeometryNodeSwitch', -100, -900, input_type='FLOAT')
    L(m1.outputs[0], zf_sw.inputs['Switch'])
    zf_sw.inputs['False'].default_value = 1.0
    L(emax, zf_sw.inputs['True'])
    pf_sw = node('GeometryNodeSwitch', -100, -1100, input_type='FLOAT')
    L(m2.outputs[0], pf_sw.inputs['Switch'])
    pf_sw.inputs['False'].default_value = 1.0
    L(emax, pf_sw.inputs['True'])
    pf = math_('MULTIPLY', pf_sw.outputs[0], sf, 100, -1100)
    sxyz = node('ShaderNodeCombineXYZ', 300, -1000)
    L(pf, sxyz.inputs['X']); L(pf, sxyz.inputs['Y'])
    zz = math_('MULTIPLY', zf_sw.outputs[0], pf, 100, -900)
    L(zz, sxyz.inputs['Z'])
    scl = node('ShaderNodeVectorMath', 500, -800, operation='MULTIPLY')
    L(size, scl.inputs[0]); L(sxyz.outputs[0], scl.inputs[1])

    ci = node('GeometryNodeCollectionInfo', 100, 200, transform_space='ORIGINAL')
    ci.inputs['Collection'].default_value = bpy.data.collections[collection]
    ci.inputs['Separate Children'].default_value = True
    ci.inputs['Reset Children'].default_value = True

    e2r = node('FunctionNodeEulerToRotation', 500, -400)
    L(rot, e2r.inputs[0])

    iop = node('GeometryNodeInstanceOnPoints', 800, 300)
    L(setp.outputs['Geometry'], iop.inputs['Points'])
    L(ci.outputs[0], iop.inputs['Instance'])
    iop.inputs['Pick Instance'].default_value = True
    L(itype, iop.inputs['Instance Index'])
    L(e2r.outputs[0], iop.inputs['Rotation'])
    L(scl.outputs[0], iop.inputs['Scale'])

    L(iop.outputs['Instances'], go.inputs['Geometry'])
    return ng


# ------------------------------------------------------------- structures
def structure(name, layout, col, inst_col, drop=0.55, window=None):
    """Create a buildable structure object from a masonry Layout."""
    a = layout.arrays()
    ob = util.point_cloud_object(name, a["pos"], a["attrs"], col)
    mod = ob.modifiers.new("Build", 'NODES')
    mod.node_group = build_group()
    ids = {s.name: s.identifier for s in mod.node_group.interface.items_tree
           if getattr(s, "in_out", None) == 'INPUT'}
    inp = mod.properties.inputs
    getattr(inp, ids["Drop"]).value = drop
    n = max(1, len(layout))
    getattr(inp, ids["Window"]).value = window if window is not None else min(0.05, max(0.0015, 25.0 / n))
    ob["hcs_ids"] = ids
    ob["hcs_count"] = n
    return ob


def socket_path(ob, socket_name):
    # Blender 5.x GN modifier input path
    return f'modifiers["Build"].properties.inputs.{ob["hcs_ids"][socket_name]}.value'


def drive_progress(ob, ctrl, t0, t1, socket="Progress", ease=False):
    """Progress = clamp((T - t0)/(t1 - t0)) driven by the controller's T."""
    if ease:
        expr = f"smoothstep({t0}, {t1}, T)"
    else:
        expr = f"clamp((T - {t0}) / {t1 - t0}, 0, 1)"
    util.add_driver(ob, socket_path(ob, socket), expr, [("T", ctrl, '["T"]')])


def set_progress(ob, value, frame=None, socket="Progress"):
    path = socket_path(ob, socket)
    getattr(ob.modifiers["Build"].properties.inputs, ob["hcs_ids"][socket]).value = value
    if frame is not None:
        ob.keyframe_insert(path, frame=frame)
