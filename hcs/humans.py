"""Rigged medieval workers from the CC0 MakeHuman base mesh.

Source assets (assets/makehuman, CC0 — MakeHuman / MPFB2 project):
    base.obj                      base mesh incl. helper geometry (decimetres, Y-up)
    rig.game_engine.json          53-bone game-engine skeleton (joint-cube based)
    weights.game_engine.json      skin weights for every vertex incl. helpers
    *.target.gz                   macro-detail morph targets

Clothing (13th-c. labourer): knee-length tunic (helper-tights torso +
helper-skirt flared into an A-line), hose, leather turnshoes, belt,
optional hood / linen coif / straw hat / leather apron.
"""
import gzip
import json
import math
import os
import bmesh
import bpy
import numpy as np
from mathutils import Vector, Matrix
from . import util, materials as M

ASSET_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "makehuman")

_BASE = None


def _to_blender(v):
    """MakeHuman decimetres Y-up (+Z front) -> Blender metres Z-up (front = -Y)."""
    v = np.asarray(v, float)
    return np.stack([v[:, 0] * 0.1, -v[:, 2] * 0.1, v[:, 1] * 0.1], 1)


def load_base():
    global _BASE
    if _BASE is not None:
        return _BASE
    verts, faces, fgroup, vgroups = [], [], [], {}
    cur = None
    with open(os.path.join(ASSET_DIR, "base.obj")) as f:
        for line in f:
            if line.startswith("v "):
                verts.append([float(x) for x in line.split()[1:4]])
            elif line.startswith("g "):
                cur = line.split()[1]
            elif line.startswith("f "):
                idx = [int(t.split("/")[0]) - 1 for t in line.split()[1:]]
                faces.append(idx)
                fgroup.append(cur)
                vgroups.setdefault(cur, set()).update(idx)
    V = np.asarray(verts, float)
    rig = json.load(open(os.path.join(ASSET_DIR, "rig.game_engine.json")))
    weights = json.load(open(os.path.join(ASSET_DIR, "weights.game_engine.json")))["weights"]
    _BASE = dict(V=V, faces=faces, fgroup=fgroup, vgroups={k: np.array(sorted(v)) for k, v in vgroups.items()},
                 rig=rig, weights=weights)
    return _BASE


def load_target(name):
    p = os.path.join(ASSET_DIR, name)
    d = np.zeros((19158, 3))
    with gzip.open(p, "rt") as f:
        for line in f:
            parts = line.split()
            if len(parts) == 4:
                d[int(parts[0])] = [float(x) for x in parts[1:]]
    return d


def _vertex_normals(V, faces, idxs):
    """Area-weighted normals for the given faces (obj space)."""
    N = np.zeros_like(V)
    for f in idxs:
        p = V[f]
        n = np.cross(p[1] - p[0], p[2] - p[0])
        if len(f) == 4:
            n += np.cross(p[2] - p[0], p[3] - p[0])
        N[f] += n
    ln = np.linalg.norm(N, axis=1, keepdims=True)
    return N / np.maximum(ln, 1e-9)


# ------------------------------------------------------------------- variants
VARIANTS = [
    # name, tunic, hose, head, apron, muscle, height, skin
    dict(name="mason", tunic="linen", hose="wool_brown", head="coif", apron=True, muscle=0.5, height=1.0, skin=0),
    dict(name="labourer_a", tunic="wool_brown", hose="wool_grey", head="hood", apron=False, muscle=0.7, height=1.02, skin=1),
    dict(name="labourer_b", tunic="wool_green", hose="wool_brown", head="hair", apron=False, muscle=0.6, height=0.97, skin=2),
    dict(name="carter", tunic="wool_red", hose="wool_grey", head="hat", apron=False, muscle=0.4, height=1.0, skin=1),
    dict(name="carpenter", tunic="wool_blue", hose="wool_brown", head="hood_linen", apron=True, muscle=0.5, height=1.03, skin=0),
    dict(name="quarryman", tunic="wool_grey", hose="wool_brown", head="coif", apron=False, muscle=1.0, height=0.99, skin=2),
    dict(name="master", tunic="wool_blue", hose="wool_red", head="hood_red", apron=False, muscle=0.2, height=1.0, skin=0),
]

SKIN_TONES = [(0.60, 0.42, 0.32), (0.52, 0.35, 0.25), (0.66, 0.48, 0.38)]


def _materials(v):
    lib = M.library()
    skin = M.skin(f"Skin_{v['skin']}", SKIN_TONES[v["skin"]])
    head_mat = {
        "coif": lib["linen"], "hood": lib["wool_brown"], "hood_linen": lib["linen"], "hood_red": lib["wool_red"],
        "hair": lib["hair"], "hat": lib["straw"],
    }[v["head"]]
    return [skin, lib[v["tunic"]], lib[v["hose"]], lib["leather"], head_mat, lib["hair"],
            M.simple("Eye", (0.05, 0.04, 0.03), rough=0.2, noise=0.0)]


# material slots
SKIN, TUNIC, HOSE, LEATHER, HEAD, HAIR, EYE = range(7)


def build_worker(vdef, col, lod=1):
    """Return (armature_object, mesh_object) for one worker variant.

    lod 0 = full resolution (~16k verts), lod 1 = crowd (decimated ~30%).
    """
    B = load_base()
    V = B["V"].copy()
    if vdef.get("muscle", 0) > 0:
        V += load_target("universal-male-young-maxmuscle-averageweight.target.gz") * vdef["muscle"]
    faces, fgroup, vg = B["faces"], B["fgroup"], B["vgroups"]
    keep = []                       # (face, material, offset_mode)
    body_n = _vertex_normals(V, faces, [f for f, g in zip(faces, fgroup) if g == "body"])
    tights_n = _vertex_normals(V, faces, [f for f, g in zip(faces, fgroup) if g == "helper-tights"])
    skirt_n = _vertex_normals(V, faces, [f for f, g in zip(faces, fgroup) if g == "helper-skirt"])
    hair_n = _vertex_normals(V, faces, [f for f, g in zip(faces, fgroup) if g == "helper-hair"])

    # ---- loose tunic: push the torso part of the tights helper toward a
    # straight, boxy silhouette (hides the waist / chest of the base mesh)
    Tl = V.copy()
    tix = vg["helper-tights"]
    P = V[tix]
    torso = (np.abs(P[:, 0]) < 1.9) & (P[:, 1] > -0.3) & (P[:, 1] < 4.8)
    zc = 0.15
    ang = np.arctan2(P[:, 2] - zc, P[:, 0])
    rad = np.hypot(P[:, 0], P[:, 2] - zc)
    bins = ((ang + np.pi) / (2 * np.pi) * 24).astype(int) % 24
    rmax = np.zeros(24)
    for b in range(24):
        m = torso & (bins == b) & (P[:, 1] > 2.0)
        rmax[b] = rad[m].max() if m.any() else 0
    tgt = rmax[bins]
    newr = np.where(torso & (tgt > rad), rad + 0.65 * (tgt - rad), rad)
    Tl[tix, 0] = np.where(torso, newr * np.cos(ang), P[:, 0])
    Tl[tix, 2] = np.where(torso, zc + newr * np.sin(ang), P[:, 2])

    # ---- choose faces per part (positions in obj decimetres, y up, +z front)
    def cen(f):
        return V[f].mean(0)

    new_V, new_src, new_faces, new_mat = [], [], [], []
    remap = {}

    def add_face(f, mat, part, offset):
        out = []
        for vi in f:
            key = (vi, part)
            if key not in remap:
                remap[key] = len(new_V)
                new_V.append(offset(vi))
                new_src.append(vi)
            out.append(remap[key])
        new_faces.append(out)
        new_mat.append(mat)

    head_kind = vdef["head"]
    sleeve_x = 3.3 if vdef["name"] != "master" else 4.3
    for f, g in zip(faces, fgroup):
        c = cen(f)
        if g == "body":
            ax = abs(c[0])
            if c[1] > 6.05 or (ax > 4.0 and c[1] < 3.2 and c[1] > -2.0):
                m = SKIN                                   # head/neck, hands
            elif ax > sleeve_x and c[1] < 4.5 and c[1] > -2.0:
                m = SKIN                                   # forearms (rolled sleeves)
            elif c[1] < -7.35:
                m = LEATHER                                # turnshoes
            elif c[1] < 1.0:
                m = HOSE
            else:
                m = TUNIC
            add_face(f, m, "body", lambda vi: V[vi])
        elif g == "helper-tights":
            # tunic torso + sleeves (to above the elbow / wrist for the master)
            if c[1] > -0.2 and c[1] < 6.1 and abs(c[0]) < sleeve_x:
                add_face(f, TUNIC, "tunic", lambda vi: Tl[vi] + tights_n[vi] * 0.16)
            if 0.75 < c[1] < 1.45 and abs(c[0]) < 1.95:
                add_face(f, LEATHER, "belt", lambda vi: Tl[vi] + tights_n[vi] * 0.34)
        elif g == "helper-skirt":
            # A-line flare: push outward more toward the hem
            def flare(vi):
                p = V[vi].copy()
                t = np.clip((1.8 - p[1]) / 6.0, 0, 1)
                p[0] *= 1.0 + 0.07 * t
                p[2] = (p[2] - 0.25) * (1.0 + 0.10 * t) + 0.25
                p += skirt_n[vi] * 0.10
                return p
            hem = -3.9 if vdef["name"] != "master" else -6.4
            if c[1] < 1.85 and c[1] > hem:
                add_face(f, TUNIC, "skirt", flare)
                # belt band near the waist
            if vdef.get("apron") and c[2] > 0.15 and c[1] < 1.4 and c[1] > -3.6:
                add_face(f, LEATHER, "apron",
                         lambda vi: (lambda p: p + skirt_n[vi] * 0.3 + np.array([0, 0, 0.12]))(flare(vi)))
        elif g == "helper-hair":
            if head_kind in ("hood", "hood_linen", "hood_red"):
                if c[1] > 6.3 and (c[2] < 0.7 or c[1] > 8.0):
                    add_face(f, HEAD, "head", lambda vi: V[vi] + hair_n[vi] * 0.16)
            elif head_kind == "coif":
                if c[1] > 7.0 and (c[2] < 0.5 or c[1] > 8.1):
                    add_face(f, HEAD, "head", lambda vi: V[vi] + hair_n[vi] * 0.05)
            elif head_kind in ("hair", "hat"):
                if c[1] > 6.9 and (c[2] < 0.6 or c[1] > 8.1):
                    add_face(f, HAIR, "head", lambda vi: V[vi] + hair_n[vi] * 0.03)
        elif g in ("helper-l-eye", "helper-r-eye"):
            add_face(f, EYE, "eye", lambda vi: V[vi])

    NV = _to_blender(np.asarray(new_V))
    zmin = _to_blender(V[vg["body"]])[:, 2].min()
    NV[:, 2] -= zmin
    NV *= vdef.get("height", 1.0)

    me = bpy.data.meshes.new(f"W_{vdef['name']}")
    me.from_pydata(NV.tolist(), [], new_faces)
    for m in _materials(vdef):
        me.materials.append(m)
    me.polygons.foreach_set("material_index", np.asarray(new_mat, np.int32))
    me.shade_smooth()
    ob = bpy.data.objects.new(f"W_{vdef['name']}_mesh", me)
    col.objects.link(ob)

    # ---- vertex groups from the CC0 weights (indexed on original vertices)
    src = np.asarray(new_src)
    inv = {}
    for ni, oi in enumerate(src):
        inv.setdefault(oi, []).append(ni)
    for bone, lst in B["weights"].items():
        if not lst:
            continue
        g = ob.vertex_groups.new(name=bone)
        by_w = {}
        for oi, w in lst:
            for ni in inv.get(oi, ()):
                by_w.setdefault(round(w, 3), []).append(ni)
        for w, ids in by_w.items():
            g.add(ids, w, 'REPLACE')

    # ---- armature
    arm = build_armature(f"W_{vdef['name']}", V, zmin, vdef.get("height", 1.0), col)
    ob.parent = arm
    mod = ob.modifiers.new("Armature", 'ARMATURE')
    mod.object = arm
    mod.use_deform_preserve_volume = False

    # ---- straw hat for carters (rigid on head bone)
    if head_kind == "hat":
        hat = _straw_hat(col, M.library()["straw"])
        hat.parent = arm
        hat.parent_type = 'BONE'
        hat.parent_bone = "head"
        bpy.context.view_layer.update()
        hat.matrix_world = Matrix.Translation(Vector((0, -0.01, NV[:, 2].max() - 0.075)))
    if lod >= 1:
        dec = ob.modifiers.new("Decimate", 'DECIMATE')
        dec.ratio = 0.32
        ob.modifiers.move(1, 0)
        bpy.context.view_layer.update()
        with bpy.context.temp_override(object=ob, active_object=ob):
            bpy.ops.object.modifier_apply(modifier="Decimate")
    return arm, ob


def _straw_hat(col, mat):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=0.21, radius2=0.2, depth=0.012)
    r = bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=0.11, radius2=0.07, depth=0.1)
    for v in r["verts"]:
        v.co.z += 0.05
    me = bpy.data.meshes.new("StrawHat")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    ob = bpy.data.objects.new("StrawHat", me)
    col.objects.link(ob)
    return ob


def build_armature(name, V, zmin, height, col):
    B = load_base()
    rig = B["rig"]
    vg = B["vgroups"]

    def pos(spec):
        st = spec.get("strategy")
        if st == "CUBE":
            ix = vg.get(spec["cube_name"])
            if ix is None:
                p = np.array([spec["default_position"]])
                return p[0]
            return _to_blender(V[ix]).mean(0)
        if st in ("MEAN", "VERTEX"):
            ix = spec.get("vertex_indices") or [spec.get("vertex_index")]
            return _to_blender(V[np.asarray(ix)]).mean(0)
        return np.asarray(spec["default_position"], float)

    ad = bpy.data.armatures.new(name + "_rig")
    ad.display_type = 'STICK'
    arm = bpy.data.objects.new(name + "_rig", ad)
    col.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    arm.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    ebs = {}
    for bn, bd in rig.items():
        eb = ad.edit_bones.new(bn)
        h = pos(bd["head"]); t = pos(bd["tail"])
        h[2] -= zmin; t[2] -= zmin
        h *= height; t *= height
        if np.linalg.norm(t - h) < 1e-4:
            t = h + np.array([0, 0, 0.05])
        eb.head = Vector(h); eb.tail = Vector(t)
        eb.roll = bd.get("roll", 0.0)
        ebs[bn] = eb
    for bn, bd in rig.items():
        if bd.get("parent"):
            ebs[bn].parent = ebs[bd["parent"]]
            ebs[bn].use_connect = False
    bpy.ops.object.mode_set(mode='OBJECT')
    for pb in arm.pose.bones:
        pb.rotation_mode = 'QUATERNION'
    return arm


def duplicate_worker(arm, mesh, col, name):
    """Linked copy sharing mesh data (cheap crowd instance)."""
    a2 = arm.copy()
    a2.data = arm.data            # shared armature data is fine (pose is per object)
    a2.name = name + "_rig"
    col.objects.link(a2)
    m2 = mesh.copy()
    m2.name = name + "_mesh"
    m2.parent = a2
    m2.modifiers["Armature"].object = a2
    col.objects.link(m2)
    for ch in arm.children:
        if ch is mesh:
            continue
        c2 = ch.copy()
        c2.parent = a2
        col.objects.link(c2)
    if a2.animation_data:
        a2.animation_data_clear()
    return a2, m2
