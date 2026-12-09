"""Procedural trees (deciduous / conifer / bush) and numpy-based scattering.

Scattered vegetation reuses the HCS build node group (fully grown, birth 0),
with its own instance collection, so forests can also be "cleared" by
animating Strike (used for the site-clearing shot).
"""
import math
import bmesh
import bpy
import numpy as np
from mathutils import Vector
from . import util, build


def _blob(bm, center, radius, rng, subdiv=2, squash=0.8, jitter=0.18):
    r = bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=radius)
    for v in r['verts']:
        d = v.co.normalized()
        k = 1.0 + rng.normal(0, jitter)
        v.co = Vector((v.co.x * k, v.co.y * k, v.co.z * k * squash)) + Vector(center)
    return r['verts']


def _cyl(bm, p0, p1, r0, r1, seg=7):
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    res = bmesh.ops.create_cone(bm, cap_ends=False, segments=seg, radius1=r0, radius2=r1, depth=d.length)
    q = d.normalized().to_track_quat('Z', 'Y')
    for v in res['verts']:
        v.co = q @ v.co + (p0 + p1) / 2
    return res['verts']


def deciduous(name, col, bark, leaves, seed, height=11.0, lod=0):
    rng = np.random.default_rng(seed)
    bm_t = bmesh.new()
    trunk_h = height * rng.uniform(0.35, 0.45)
    _cyl(bm_t, (0, 0, -0.3), (0, 0, trunk_h), 0.28 * height / 11, 0.2 * height / 11)
    crown_c = Vector((0, 0, trunk_h + height * 0.28))
    crown_r = height * 0.33
    if lod == 0:
        for i in range(4):
            ang = rng.uniform(0, 2 * math.pi)
            end = crown_c + Vector((math.cos(ang) * crown_r * 0.6, math.sin(ang) * crown_r * 0.6, rng.uniform(-0.5, 1.5)))
            _cyl(bm_t, (0, 0, trunk_h * 0.9), end, 0.13 * height / 11, 0.05, seg=5)
    bm_l = bmesh.new()
    nclump = (16 if lod == 0 else 5)
    for i in range(nclump):
        d = Vector(rng.normal(0, 1, 3)).normalized() * rng.uniform(0.2, 0.85)
        c = crown_c + Vector((d.x * crown_r, d.y * crown_r, d.z * crown_r * 0.7))
        _blob(bm_l, c, crown_r * rng.uniform(0.32, 0.5) * (1.6 if lod else 1.0), rng, subdiv=2 if lod == 0 else 1)
    me_t = bpy.data.meshes.new(name + "_t"); bm_t.to_mesh(me_t); bm_t.free()
    me_l = bpy.data.meshes.new(name + "_l"); bm_l.to_mesh(me_l); bm_l.free()
    me_t.materials.append(bark)
    me_l.materials.append(leaves)
    for p in me_l.polygons:
        p.use_smooth = True
    for p in me_t.polygons:
        p.use_smooth = True
    return _join(name, col, [me_t, me_l])


def conifer(name, col, bark, needles, seed, height=16.0, lod=0):
    rng = np.random.default_rng(seed)
    bm_t = bmesh.new()
    _cyl(bm_t, (0, 0, -0.3), (0, 0, height * 0.95), 0.3 * height / 16, 0.05)
    bm_l = bmesh.new()
    tiers = 9 if lod == 0 else 4
    for i in range(tiers):
        f = i / tiers
        z0 = height * (0.18 + 0.78 * f)
        r = height * 0.24 * (1 - f) ** 0.9 + 0.3
        h = height * (0.22 if lod == 0 else 0.35)
        res = bmesh.ops.create_cone(bm_l, cap_ends=True, segments=10 if lod == 0 else 7, radius1=r, radius2=0.05, depth=h)
        rot = rng.uniform(0, 6.28)
        for v in res['verts']:
            v.co.z += z0 + h / 2 - h * 0.25
            jit = 1 + rng.normal(0, 0.1) if v.co.z < z0 + h * 0.3 else 1
            v.co.x *= jit; v.co.y *= jit
    me_t = bpy.data.meshes.new(name + "_t"); bm_t.to_mesh(me_t); bm_t.free()
    me_l = bpy.data.meshes.new(name + "_l"); bm_l.to_mesh(me_l); bm_l.free()
    me_t.materials.append(bark)
    me_l.materials.append(needles)
    return _join(name, col, [me_t, me_l])


def bush(name, col, leaves, seed):
    rng = np.random.default_rng(seed)
    bm = bmesh.new()
    for i in range(5):
        _blob(bm, (rng.normal(0, 0.6), rng.normal(0, 0.6), 0.5 + rng.uniform(0, 0.4)), rng.uniform(0.6, 1.0), rng, subdiv=1)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    me.materials.append(leaves)
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    return ob


def _join(name, col, meshes):
    bm = bmesh.new()
    me = bpy.data.meshes.new(name)
    mats = []
    for m in meshes:
        offset = len(mats)
        for mat in m.materials:
            mats.append(mat)
        tmp = bmesh.new()
        tmp.from_mesh(m)
        for f in tmp.faces:
            f.material_index += offset
        tmp.to_mesh(m)
        tmp.free()
        bm.from_mesh(m)
        bpy.data.meshes.remove(m)
    bm.to_mesh(me)
    bm.free()
    for mt in mats:
        me.materials.append(mt)
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    return ob


def make_tree_parts(mats):
    """Instance collection for vegetation, in index order."""
    col = util.hidden_collection("HCS_Trees")
    if len(col.objects):
        return col
    parts = [
        lambda n: deciduous(n, col, mats["bark"], mats["leaves"], 11, 11.0),
        lambda n: deciduous(n, col, mats["bark"], mats["leaves"], 12, 13.0),
        lambda n: deciduous(n, col, mats["bark"], mats["leaves"], 13, 9.0),
        lambda n: conifer(n, col, mats["bark"], mats["leaves_conifer"], 21, 16.0),
        lambda n: conifer(n, col, mats["bark"], mats["leaves_conifer"], 22, 19.0),
        lambda n: bush(n, col, mats["leaves"], 31),
        lambda n: deciduous(n, col, mats["bark"], mats["leaves"], 14, 11.0, lod=1),
        lambda n: conifer(n, col, mats["bark"], mats["leaves_conifer"], 23, 17.0, lod=1),
    ]
    for i, f in enumerate(parts):
        ob = f(f"T{i:02d}")
        ob.location = (0, 0, -1000)
    return col


NEAR_TYPES = (0, 1, 2, 3, 4, 5)
FAR_TYPES = (6, 7)


def scatter(name, col, height_fn, density_fn, *, extent=800.0, n_try=40000, seed=5,
            near=260.0, conifer_bias_fn=None):
    """Rejection-sample tree positions; returns a fully grown structure-like object."""
    rng = np.random.default_rng(seed)
    pts = rng.uniform(-extent, extent, (n_try, 2))
    X = pts[:, 0:1]; Y = pts[:, 1:2]
    dens = density_fn(X, Y).ravel()
    keep = rng.random(n_try) < dens
    P = pts[keep]
    n = len(P)
    Z = height_fn(P[:, 0:1], P[:, 1:2]).ravel()
    dist = np.hypot(P[:, 0], P[:, 1])
    cb = conifer_bias_fn(P[:, 0:1], P[:, 1:2]).ravel() if conifer_bias_fn else np.full(n, 0.3)
    itype = np.zeros(n, np.int32)
    r = rng.random(n)
    for i in range(n):
        if dist[i] < near:
            if r[i] < 0.12:
                itype[i] = 5
            elif rng.random() < cb[i]:
                itype[i] = 3 + rng.integers(0, 2)
            else:
                itype[i] = rng.integers(0, 3)
        else:
            itype[i] = 7 if rng.random() < cb[i] else 6
    scale = rng.uniform(0.75, 1.3, n)
    size = np.stack([scale, scale, scale * rng.uniform(0.9, 1.15, n)], 1)
    rot = np.stack([np.zeros(n), np.zeros(n), rng.uniform(0, 6.28, n)], 1)
    pos = np.stack([P[:, 0], P[:, 1], Z], 1)
    attrs = dict(size=size, rot=rot, itype=itype, tint=rng.random(n), birth=np.zeros(n),
                 death=np.full(n, 2.0), mode=np.zeros(n, np.int32))
    ob = util.point_cloud_object(name, pos, attrs, col)
    mod = ob.modifiers.new("Build", 'NODES')
    mod.node_group = build.build_group("HCS_Scatter_Trees", "HCS_Trees")
    ids = {s.name: s.identifier for s in mod.node_group.interface.items_tree
           if getattr(s, "in_out", None) == 'INPUT'}
    ob["hcs_ids"] = ids
    return ob
