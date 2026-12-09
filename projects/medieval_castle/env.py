"""Landscape for the castle project: hilltop plateau, quarry, road, river,
distant hills, forests, builders' camp."""
import math
import numpy as np
import bpy
import bmesh
from mathutils import Vector
from hcs import terrain as TR, vegetation as VG, materials as M, util, props as P

QUARRY = (-118.0, -96.0)          # quarry face centre
ROAD = [(0.0, -27.0), (0.0, -42.0), (-14.0, -58.0), (-40.0, -76.0), (-72.0, -88.0), (-104.0, -92.0)]
CAMP = (50.0, -44.0)
RIVER_X = 205.0


def _ell(X, Y, ax=34.0, ay=30.0):
    return np.hypot(X / ax, Y / ay)


def height(X, Y):
    X = np.asarray(X, float); Y = np.asarray(Y, float)
    r = np.hypot(X, Y)
    e = _ell(X, Y)                                   # ~1 at castle edge
    h = -15.0 * TR.smooth_mask(-e, -4.6, -1.7)       # hill falls away beyond the plateau
    n = TR.fbm(X, Y, seed=3, octaves=5, freq=0.012)
    amp = 0.15 + 5.0 * (1 - TR.smooth_mask(r, 60, 260))
    h += n * amp
    # quarry hill (rises to the SW) with a flat working floor in front of the face
    qx, qy = QUARRY
    dq = np.hypot(X - (qx - 25), Y - (qy - 22))
    h += 26.0 * np.exp(-(dq / 60.0) ** 2)
    floor = np.hypot(X - (qx + 10), Y - (qy + 8))
    fm = TR.smooth_mask(floor, 16, 34)
    h = h * (1 - fm) + (-13.0) * fm
    # river valley to the east
    rx = RIVER_X + 30 * np.sin(Y / 90.0)
    dv = np.abs(X - rx)
    h -= 22.0 * TR.smooth_mask(dv, 18, 90)
    # distant ridges
    h += 75.0 * (1 - TR.smooth_mask(r, 420, 820)) * (0.55 + 0.45 * TR.fbm(X, Y, seed=9, octaves=3, freq=0.004))
    # road: gently flattened
    rd = TR.polyline_distance(X, Y, ROAD)
    return h


def mask_dirt(X, Y, Z):
    rd = TR.polyline_distance(X, Y, ROAD)
    road = TR.smooth_mask(rd, 1.8, 3.6)
    qx, qy = QUARRY
    quarry = TR.smooth_mask(np.hypot(X - (qx + 10), Y - (qy + 8)), 18, 32)
    camp = TR.smooth_mask(np.hypot(X - CAMP[0], Y - CAMP[1]) / 1.2, 10, 22)
    bank = TR.smooth_mask(np.abs(X - (RIVER_X + 30 * np.sin(Y / 90.0))), 10, 16) * 0.8
    return np.maximum.reduce([road, quarry, camp, bank])


def mask_site(X, Y, Z):
    e = _ell(X, Y, 46, 42)
    return TR.smooth_mask(e, 0.82, 1.08)


def mask_rock(X, Y, Z):
    qx, qy = QUARRY
    d = np.hypot(X - (qx - 6), Y - (qy - 6))
    return TR.smooth_mask(d, 10, 22) * 0.7


def tree_density(X, Y):
    r = np.hypot(X, Y)
    near_clear = 1 - TR.smooth_mask(r, 95, 150)
    rd = TR.polyline_distance(X, Y, ROAD)
    road_clear = 1 - TR.smooth_mask(rd, 6, 12)
    qx, qy = QUARRY
    q_clear = 1 - TR.smooth_mask(np.hypot(X - (qx + 10), Y - (qy + 8)), 36, 50)
    camp_clear = 1 - TR.smooth_mask(np.hypot(X - CAMP[0], Y - CAMP[1]), 30, 45)
    rx = RIVER_X + 30 * np.sin(Y / 90.0)
    river_clear = 1 - TR.smooth_mask(np.abs(X - rx), 12, 20)
    patches = np.clip(TR.fbm(X, Y, seed=21, octaves=3, freq=0.011) * 1.6 + 0.35, 0, 1)
    far = 1 - TR.smooth_mask(r, 700, 790)
    d = patches * near_clear * road_clear * q_clear * camp_clear * river_clear * far
    return np.clip(d, 0, 1) * 0.55


def conifer_bias(X, Y):
    r = np.hypot(X, Y)
    return np.clip(0.25 + 0.6 * (1 - TR.smooth_mask(r, 320, 600)), 0, 0.9)


def zf(x, y):
    return float(height(np.array([[x]]), np.array([[y]]))[0, 0])


def terrain_material_site():
    """Add a keyframable 'SiteClear' factor that reveals the construction
    zone's bare earth once work starts."""
    m = M.terrain()
    nt = m.node_tree
    if "SiteClear" in nt.nodes:
        return nt.nodes["SiteClear"]
    at = nt.nodes.new('ShaderNodeAttribute'); at.attribute_type = 'GEOMETRY'; at.attribute_name = "site"
    at.location = (-1300, 1000)
    v = nt.nodes.new('ShaderNodeValue'); v.name = "SiteClear"; v.location = (-1300, 1150)
    v.outputs[0].default_value = 0.0
    mul = nt.nodes.new('ShaderNodeMath'); mul.operation = 'MULTIPLY'; mul.location = (-1100, 1000)
    nt.links.new(at.outputs['Fac'], mul.inputs[0]); nt.links.new(v.outputs[0], mul.inputs[1])
    dirt = [n for n in nt.nodes if n.type == 'ATTRIBUTE' and n.attribute_name == "dirt"][0]
    mx = nt.nodes.new('ShaderNodeMath'); mx.operation = 'MAXIMUM'; mx.location = (-950, 800)
    nt.links.new(dirt.outputs['Fac'], mx.inputs[0]); nt.links.new(mul.outputs[0], mx.inputs[1])
    for l in list(nt.links):
        if l.from_node == dirt and l.to_node != mx:
            to = l.to_socket
            nt.links.remove(l)
            nt.links.new(mx.outputs[0], to)
    return v


def quarry_face(col, mats):
    """Stepped, displaced rock face cut into the quarry hill, facing the castle."""
    qx, qy = QUARRY
    fx, fy = qx + 10, qy + 8                       # quarry floor centre
    nu, nv = 44, 18
    verts, faces = [], []
    rng = np.random.default_rng(4)
    face_dir = math.degrees(math.atan2(-fy, -fx)) + 180.0   # opposite the castle
    for j in range(nv + 1):
        v = j / nv
        z = -13.5 + v * 22.0
        bench = math.floor(v * 3) / 3.0
        for i in range(nu + 1):
            u = i / nu
            ang = math.radians(face_dir - 70 + 140 * u)
            R = 20.0 + bench * 9.0 + v * 3.0 + 1.5 * math.sin(u * 11 + v * 5)
            verts.append((fx + R * math.cos(ang) + rng.normal(0, 0.3), fy + R * math.sin(ang) + rng.normal(0, 0.3),
                          z + rng.normal(0, 0.12)))
    for j in range(nv):
        for i in range(nu):
            a = j * (nu + 1) + i
            faces.append((a, a + nu + 1, a + nu + 2, a + 1))
    ob = util.mesh_object("QuarryFace", verts, faces, col, mat=mats["rock"], smooth=True)
    return ob


def build(col, mats):
    site_val = terrain_material_site()
    ter = TR.build("Terrain", col, height, dict(dirt=mask_dirt, rockm=mask_rock, site=mask_site), mats["terrain"],
                   extent=1000.0, n=300, power=1.9)
    # river water
    bm = bmesh.new()
    pts = []
    for y in np.linspace(-1000, 1000, 60):
        rx = RIVER_X + 30 * math.sin(y / 90.0)
        pts.append((rx, y))
    vs = []
    for (x, y) in pts:
        vs.append((bm.verts.new((x - 22, y, -20.5)), bm.verts.new((x + 22, y, -20.5))))
    for (a0, b0), (a1, b1) in zip(vs[:-1], vs[1:]):
        bm.faces.new((a0, b0, b1, a1))
    me = bpy.data.meshes.new("River"); bm.to_mesh(me); bm.free()
    me.materials.append(mats["water"])
    riv = bpy.data.objects.new("River", me); col.objects.link(riv)
    qf = quarry_face(col, mats)
    VG.make_tree_parts(mats)
    trees = VG.scatter("Forest", col, height, tree_density, extent=820, n_try=60000, seed=5,
                       conifer_bias_fn=conifer_bias)
    print("  trees:", len(trees.data.vertices))
    return dict(terrain=ter, river=riv, quarry=qf, trees=trees, site_clear=site_val)


def camp(col):
    """Builders' camp: tents, masons' lodge, lime kiln, timber & stone stores."""
    out = {}
    cx, cy = CAMP
    rng = np.random.default_rng(8)
    for i in range(6):
        x, y = cx + (i % 3) * 7.5 + rng.normal(0, 0.8), cy + (i // 3) * 8.0 + rng.normal(0, 0.8)
        t = P.tent(f"Tent_{i}", col, mat="canvas" if i % 3 else "canvas_stripe")
        t.location = (x, y, zf(x, y)); t.rotation_euler = (0, 0, rng.normal(0.3, 0.2))
    lg = P.lodge("MasonsLodge", col)
    lg.location = (36.0, -40.0, zf(36, -40)); lg.rotation_euler = (0, 0, math.radians(-15))
    out["lodge"] = lg
    kl = P.lime_kiln("LimeKiln", col)
    kl.location = (-52.0, 38.0, zf(-52, 38)); kl.rotation_euler = (0, 0, math.radians(200))
    for i, (x, y) in enumerate(((44.0, 30.0), (48.0, 24.0))):
        ts = P.timber_stack(f"TimberStack_{i}", col, seed=i)
        ts.location = (x, y, zf(x, y)); ts.rotation_euler = (0, 0, math.radians(70))
    # stone stores beside the lodge and the quarry
    for i, (x, y) in enumerate(((28.0, -36.0), (24.0, -42.0), (31.0, -46.0), (-100.0, -84.0), (-94.0, -90.0))):
        sp = P.stone_pile(f"StonePile_{i}", col, n=16, seed=i)
        sp.location = (x, y, zf(x, y)); sp.rotation_euler = (0, 0, rng.uniform(0, 3))
    for i, (x, y, a) in enumerate(((-34.0, -12.0, 90), (34.0, 8.0, 90), (-8.0, 27.0, 0))):
        mt = P.mortar_trough(f"Mortar_{i}", col)
        mt.location = (x, y, zf(x, y)); mt.rotation_euler = (0, 0, math.radians(a))
    for i, (x, y) in enumerate(((-90.0, -78.0), (-96.0, -74.0))):
        sl = P.sledge(f"Sledge_{i}", col, seed=i)
        sl.location = (x, y, zf(x, y)); sl.rotation_euler = (0, 0, math.radians(40 + 20 * i))
    return out
