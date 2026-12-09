"""Generic bpy helpers shared by every HCS module."""
import math
import bpy
import numpy as np
from mathutils import Vector, Matrix, Euler


# ---------------------------------------------------------------- collections
def collection(name, parent=None):
    """Get or create a collection linked under parent (default: scene root)."""
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
    parent = parent or bpy.context.scene.collection
    if col.name not in [c.name for c in parent.children]:
        parent.children.link(col)
    return col


def hidden_collection(name):
    """Collection that holds instance sources: excluded from view layer render."""
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(col)
    for vl in bpy.context.scene.view_layers:
        lc = _find_layer_collection(vl.layer_collection, col.name)
        if lc:
            lc.exclude = True
    col.hide_render = True
    return col


def _find_layer_collection(lc, name):
    if lc.collection.name == name:
        return lc
    for ch in lc.children:
        r = _find_layer_collection(ch, name)
        if r:
            return r
    return None


def link(ob, col):
    for c in list(ob.users_collection):
        c.objects.unlink(ob)
    col.objects.link(ob)
    return ob


# ---------------------------------------------------------------- objects
def mesh_object(name, verts, faces, col, edges=(), smooth=False, mat=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], list(edges), [tuple(f) for f in faces])
    me.update()
    if smooth:
        me.shade_smooth()
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    if mat is not None:
        me.materials.append(mat)
    return ob


def point_cloud_object(name, positions, attrs, col):
    """Vertex-only mesh carrying per-point attributes (for GN instancing).

    attrs: dict name -> np.ndarray ; float (N,), vec (N,3) or int (N,) arrays.
    """
    positions = np.asarray(positions, dtype=np.float32).reshape(-1, 3)
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(positions))
    me.vertices.foreach_set("co", positions.ravel())
    for an, arr in attrs.items():
        arr = np.asarray(arr)
        if arr.ndim == 2 and arr.shape[1] == 3:
            a = me.attributes.new(an, 'FLOAT_VECTOR', 'POINT')
            a.data.foreach_set("vector", arr.astype(np.float32).ravel())
        elif np.issubdtype(arr.dtype, np.integer):
            a = me.attributes.new(an, 'INT', 'POINT')
            a.data.foreach_set("value", arr.astype(np.int32).ravel())
        else:
            a = me.attributes.new(an, 'FLOAT', 'POINT')
            a.data.foreach_set("value", arr.astype(np.float32).ravel())
    me.update()
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    return ob


def empty(name, col, loc=(0, 0, 0), kind='PLAIN_AXES', size=1.0):
    ob = bpy.data.objects.new(name, None)
    ob.empty_display_type = kind
    ob.empty_display_size = size
    ob.location = loc
    col.objects.link(ob)
    return ob


def apply_modifiers(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = bpy.data.meshes.new_from_object(ev)
    old = ob.data
    ob.modifiers.clear()
    ob.data = me
    if old.users == 0:
        bpy.data.meshes.remove(old)


def set_origin_bottom(ob):
    me = ob.data
    zs = [v.co.z for v in me.vertices]
    mz = min(zs)
    for v in me.vertices:
        v.co.z -= mz


# ---------------------------------------------------------------- animation
def key(obj, path, frame, value=None, index=-1, interp=None):
    if value is not None:
        if index >= 0:
            getattr(obj, path)[index] = value
        else:
            _assign(obj, path, value)
    obj.keyframe_insert(data_path=path, frame=frame, index=index)
    if interp:
        set_last_interp(obj, path, interp)


def _assign(obj, path, value):
    if path.startswith('["'):
        obj[path[2:-2]] = value
    else:
        setattr(obj, path, value)


def fcurves_of(id_data):
    """All F-curves of an ID's action (Blender 4.4+ layered actions aware)."""
    ad = id_data.animation_data
    if not ad or not ad.action:
        return []
    act = ad.action
    if hasattr(act, "layers") and len(act.layers):
        out = []
        slot = ad.action_slot
        for layer in act.layers:
            for strip in layer.strips:
                cb = strip.channelbag(slot) if slot else None
                if cb:
                    out.extend(cb.fcurves)
        return out
    return list(getattr(act, "fcurves", []))


def set_last_interp(obj, path, interp):
    for fc in fcurves_of(obj):
        if fc.data_path == path:
            for kp in fc.keyframe_points:
                kp.interpolation = interp


def set_interp(id_data, interp='BEZIER', easing=None, data_path=None):
    for fc in fcurves_of(id_data):
        if data_path and fc.data_path != data_path:
            continue
        for kp in fc.keyframe_points:
            kp.interpolation = interp
            if easing:
                kp.easing = easing


def make_cyclic(id_data):
    for fc in fcurves_of(id_data):
        if not any(m.type == 'CYCLES' for m in fc.modifiers):
            fc.modifiers.new('CYCLES')


def add_driver(target_id, data_path, expr, variables, index=-1):
    """variables: list of (name, id, data_path)"""
    if index >= 0:
        fc = target_id.driver_add(data_path, index)
    else:
        fc = target_id.driver_add(data_path)
    drv = fc.driver
    drv.type = 'SCRIPTED'
    for v in list(drv.variables):
        drv.variables.remove(v)
    for name, idb, path in variables:
        var = drv.variables.new()
        var.name = name
        var.type = 'SINGLE_PROP'
        var.targets[0].id_type = 'OBJECT' if isinstance(idb, bpy.types.Object) else var.targets[0].id_type
        var.targets[0].id = idb
        var.targets[0].data_path = path
    drv.expression = expr
    drv.use_self = False
    return fc


def smoothstep(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


def look_at_euler(src, dst, roll=0.0):
    d = Vector(dst) - Vector(src)
    q = d.to_track_quat('-Z', 'Y')
    e = q.to_euler()
    if roll:
        e.rotate_axis('Z', roll)
    return e


def rng(seed):
    return np.random.default_rng(seed)
