"""Period props built procedurally (low-poly but correctly proportioned).

Everything returns a root object (Empty or mesh) placed at the origin; the
caller positions it. Animated rigs (treadwheel crane, carts) expose simple
hooks for drivers / keyframes.
"""
import math
import bmesh
import bpy
import numpy as np
from mathutils import Vector, Matrix, Euler
from . import util, materials as M


# ------------------------------------------------------------------ primitives
def _bm_box(bm, c, s, rot=(0, 0, 0)):
    r = bmesh.ops.create_cube(bm, size=1.0)
    mat = Euler(rot).to_matrix()
    for v in r["verts"]:
        v.co = mat @ Vector((v.co.x * s[0], v.co.y * s[1], v.co.z * s[2])) + Vector(c)
    return r["verts"]


def _bm_cyl(bm, p0, p1, r, seg=8, r1=None):
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    res = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r1 if r1 is not None else r,
                                depth=d.length)
    q = d.normalized().to_track_quat('Z', 'Y')
    for v in res["verts"]:
        v.co = q @ v.co + (p0 + p1) / 2
    return res["verts"]


def _mesh(name, col, builders, smooth=False):
    """builders: list of (material, fn(bm)) -> one mesh with material slots."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    mats = []
    for mat, fn in builders:
        if mat not in mats:
            mats.append(mat)
        mi = mats.index(mat)
        before = set(bm.faces)
        fn(bm)
        for f in bm.faces:
            if f not in before:
                f.material_index = mi
                f.smooth = smooth
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    return ob


def lib():
    return M.library()


# ------------------------------------------------------------------ treadwheel crane
def treadwheel_crane(name, col, *, wheel_r=2.2, wheel_w=1.3, jib_len=5.5, jib_h=6.0, drum_r=0.22):
    """Medieval great-wheel crane. Returns dict of parts.

    root   : Empty at ground/deck level (move it / drive its Z)
    wheel  : rotates about local X (driven from hook height)
    hook   : Empty the hook+stone follow (key its local Z)
    rope   : scaled in Z to span jib tip -> hook
    stone  : child of hook (key its scale for pick-up / set-down)
    The treadwheel axle is along X; the jib points along -Y.
    """
    L = lib()
    root = util.empty(name, col, (0, 0, 0), 'ARROWS', 1.0)
    wood, wood_d, rope_m = L["timber"], L["timber_dark"], L["rope"]
    # frame: sills, A-frames holding the axle, mast and jib
    ax_z = wheel_r + 0.35

    def frame(bm):
        for sx in (-1, 1):
            _bm_box(bm, (sx * (wheel_w / 2 + 0.35), 0, 0.12), (0.25, 4.6, 0.25))
            for sy in (-1, 1):
                _bm_cyl(bm, (sx * (wheel_w / 2 + 0.35), sy * 1.8, 0.2), (sx * (wheel_w / 2 + 0.35), 0, ax_z + 0.15), 0.1, 6)
        for sy in (-1.8, 1.8):
            _bm_box(bm, (0, sy, 0.12), (wheel_w + 1.0, 0.25, 0.25))
        # mast & jib (jib leans out over -Y)
        _bm_cyl(bm, (0, -1.6, 0.2), (0, -1.6, jib_h), 0.16, 8)
        _bm_cyl(bm, (0, -1.6, jib_h * 0.55), (0, -1.6 - jib_len, jib_h + 0.6), 0.13, 8)
        _bm_cyl(bm, (0, -1.6, jib_h), (0, -1.6 - jib_len, jib_h + 0.6), 0.07, 6)
        _bm_cyl(bm, (-0.6, 0.6, 0.2), (0, -1.6, jib_h * 0.6), 0.08, 6)
        _bm_cyl(bm, (0.6, 0.6, 0.2), (0, -1.6, jib_h * 0.6), 0.08, 6)
    fr = _mesh(name + "_frame", col, [(wood, frame)])
    fr.parent = root
    # wheel
    def wheel(bm):
        n = 16
        for sx in (-1, 1):
            x = sx * wheel_w / 2
            pts = [Vector((x, wheel_r * math.cos(a), wheel_r * math.sin(a))) for a in np.linspace(0, 2 * math.pi, n + 1)]
            for p, q in zip(pts[:-1], pts[1:]):
                _bm_cyl(bm, p, q, 0.09, 6)
            for i in range(0, n, 2):
                _bm_cyl(bm, (x, 0, 0), pts[i], 0.06, 5)
        # treads
        for a in np.linspace(0, 2 * math.pi, 28, endpoint=False):
            c = (0, (wheel_r - 0.05) * math.cos(a), (wheel_r - 0.05) * math.sin(a))
            _bm_box(bm, c, (wheel_w, 0.12, 0.05), (a + math.pi / 2, 0, 0))
        _bm_cyl(bm, (-wheel_w / 2 - 0.5, 0, 0), (wheel_w / 2 + 0.5, 0, 0), drum_r, 10)
    wh = _mesh(name + "_wheel", col, [(wood_d, wheel)])
    wh.parent = root
    wh.location = (0, 0, ax_z)
    wh.rotation_mode = 'XYZ'
    # hook target + rope + stone
    tip = Vector((0, -1.6 - jib_len, jib_h + 0.6))
    hook = util.empty(name + "_hook", col, (tip.x, tip.y, 1.0), 'PLAIN_AXES', 0.3)
    hook.parent = root
    rope = _mesh(name + "_rope", col, [(rope_m, lambda bm: _bm_cyl(bm, (0, 0, -1), (0, 0, 0), 0.025, 5))])
    rope.parent = root
    rope.location = tip
    stone = _mesh(name + "_stone", col, [(L["ashlar_prop"], lambda bm: _bm_box(bm, (0, 0, -0.35), (0.9, 0.5, 0.42))),
                                         (L["iron"], lambda bm: _bm_box(bm, (0, 0, 0.0), (0.12, 0.12, 0.25)))])
    stone.parent = hook
    # rope length & wheel rotation follow the hook
    util.add_driver(rope, "scale", "max(0.05, tz - hz)", [("tz", root, "location.z"), ("hz", hook, "location.z")], index=2)
    rope.scale = (1, 1, 1)
    # Use local Z of the hook relative to root: rope spans tip(local)->hook(local)
    fc = rope.animation_data.drivers[0]
    fc.driver.expression = f"max(0.05, {tip.z:.3f} - hz)"
    util.add_driver(wh, "rotation_euler", f"-hz / {drum_r}", [("hz", hook, "location.z")], index=0)
    return dict(root=root, wheel=wh, hook=hook, rope=rope, stone=stone, tip=tip, axle_z=ax_z,
                wheel_r=wheel_r)


def animate_crane(cr, f0, f1, period=150, low=-8.0, high=None, phase=0):
    """Hoist loop: hook rises from `low` (local z) to just under the jib with a
    stone, stone is set down (scaled out), empty hook goes back down."""
    hook, stone = cr["hook"], cr["stone"]
    high = high if high is not None else cr["tip"].z - 1.4
    f = f0 - phase
    while f < f1:
        up_end = f + int(period * 0.62)
        hold = up_end + int(period * 0.08)
        hook.location.z = low; hook.keyframe_insert("location", index=2, frame=f)
        stone.scale = (1, 1, 1); stone.keyframe_insert("scale", frame=f)
        hook.location.z = high; hook.keyframe_insert("location", index=2, frame=up_end)
        stone.keyframe_insert("scale", frame=hold)
        stone.scale = (0.001, 0.001, 0.001); stone.keyframe_insert("scale", frame=hold + 1)
        hook.location.z = high; hook.keyframe_insert("location", index=2, frame=hold + 2)
        f += period
        hook.location.z = low; hook.keyframe_insert("location", index=2, frame=f - 1)
        stone.keyframe_insert("scale", frame=f - 1)
    util.set_interp(stone, 'CONSTANT', data_path="scale")


# ------------------------------------------------------------------ carts & barrows
def handcart(name, col, load="stone", seed=0):
    L = lib()
    rng = np.random.default_rng(seed)
    root = util.empty(name, col, (0, 0, 0), 'ARROWS', 0.5)

    def body(bm):
        _bm_box(bm, (0, 0, 0.75), (1.3, 2.2, 0.08))                       # bed
        for sx in (-1, 1):
            _bm_box(bm, (sx * 0.66, 0, 0.88), (0.06, 2.2, 0.28))          # sides
            _bm_cyl(bm, (sx * 0.45, -1.0, 0.75), (sx * 0.45, -2.6, 0.85), 0.045, 6)  # shafts
        _bm_cyl(bm, (-0.9, 0, 0.55), (0.9, 0, 0.55), 0.05, 6)             # axle
    b = _mesh(name + "_body", col, [(L["timber"], body)])
    b.parent = root

    def wheels(bm):
        for sx in (-1, 1):
            x = sx * 0.82
            n = 12
            pts = [Vector((x, 0.55 * math.cos(a), 0.55 + 0.55 * math.sin(a))) for a in np.linspace(0, 2 * math.pi, n + 1)]
            for p, q in zip(pts[:-1], pts[1:]):
                _bm_cyl(bm, p, q, 0.05, 5)
            for i in range(0, n, 2):
                _bm_cyl(bm, (x, 0, 0.55), pts[i], 0.025, 4)
    w = _mesh(name + "_wheels", col, [(L["timber_dark"], wheels)])
    w.parent = root
    if load == "stone":
        def stones(bm):
            for i in range(3):
                _bm_box(bm, (rng.normal(0, 0.1), -0.6 + i * 0.6, 1.02), (rng.uniform(0.7, 1.0), 0.5, 0.42),
                        (0, 0, rng.normal(0, 0.1)))
        s = _mesh(name + "_load", col, [(L["ashlar_prop"], stones)])
        s.parent = root
    elif load == "timber":
        def logs(bm):
            for i in range(5):
                _bm_cyl(bm, (-0.45 + i * 0.22, -1.5, 0.95 + (i % 2) * 0.1), (-0.45 + i * 0.22, 1.5, 0.95 + (i % 2) * 0.1), 0.11, 7)
        s = _mesh(name + "_load", col, [(L["timber_fresh"], logs)])
        s.parent = root
    return root


def wheelbarrow(name, col, load=True):
    L = lib()

    def body(bm):
        _bm_box(bm, (0, 0.05, 0.42), (0.6, 0.8, 0.3))
        for sx in (-1, 1):
            _bm_cyl(bm, (sx * 0.25, -0.65, 0.3), (sx * 0.28, 1.1, 0.62), 0.03, 5)
            _bm_cyl(bm, (sx * 0.25, 0.6, 0.0), (sx * 0.25, 0.55, 0.32), 0.03, 4)
        _bm_cyl(bm, (-0.06, -0.62, 0.22), (0.06, -0.62, 0.22), 0.22, 10)
    parts = [(L["timber"], body)]
    if load:
        parts.append((L["rubble"], lambda bm: _bm_box(bm, (0, 0.05, 0.6), (0.5, 0.7, 0.12))))
    return _mesh(name, col, parts)


def sledge(name, col, seed=0):
    L = lib()

    def body(bm):
        for sx in (-1, 1):
            _bm_box(bm, (sx * 0.5, 0, 0.1), (0.14, 2.4, 0.18))
        _bm_box(bm, (0, 0, 0.24), (1.2, 1.8, 0.08))
    stone = lambda bm: _bm_box(bm, (0, 0, 0.68), (1.0, 1.4, 0.8))
    return _mesh(name, col, [(L["timber"], body), (L["ashlar_prop"], stone)])


# ------------------------------------------------------------------ site props
def stone_pile(name, col, n=14, seed=0, spread=2.0):
    L = lib()
    rng = np.random.default_rng(seed)

    def blocks(bm):
        placed = []
        for i in range(n):
            layer = i // 6
            x, y = rng.uniform(-spread, spread), rng.uniform(-spread * 0.6, spread * 0.6)
            _bm_box(bm, (x, y, 0.22 + layer * 0.42), (rng.uniform(0.6, 1.1), rng.uniform(0.4, 0.6), 0.42),
                    (0, 0, rng.normal(0, 0.25)))
    return _mesh(name, col, [(L["ashlar_prop"], blocks)])


def timber_stack(name, col, seed=0, length=5.0):
    L = lib()
    rng = np.random.default_rng(seed)

    def logs(bm):
        for row in range(3):
            for i in range(5 - row):
                x = (i - (4 - row) / 2) * 0.3
                z = 0.15 + row * 0.26
                _bm_cyl(bm, (x, -length / 2, z), (x + rng.normal(0, 0.03), length / 2, z), 0.14, 8)
    return _mesh(name, col, [(L["timber_fresh"], logs)])


def tent(name, col, w=3.2, l=4.0, h=2.4, mat="canvas"):
    L = lib()

    def canvas(bm):
        verts = [bm.verts.new(v) for v in [(-w / 2, -l / 2, 0), (w / 2, -l / 2, 0), (0, -l / 2, h),
                                           (-w / 2, l / 2, 0), (w / 2, l / 2, 0), (0, l / 2, h)]]
        bm.faces.new([verts[0], verts[3], verts[5], verts[2]])
        bm.faces.new([verts[1], verts[2], verts[5], verts[4]])
        bm.faces.new([verts[3], verts[4], verts[5]])
        bm.faces.new([verts[0], verts[2], verts[1]][::-1])

    def poles(bm):
        _bm_cyl(bm, (0, -l / 2 - 0.1, 0), (0, -l / 2 - 0.1, h + 0.15), 0.04, 6)
        _bm_cyl(bm, (0, l / 2 + 0.1, 0), (0, l / 2 + 0.1, h + 0.15), 0.04, 6)
        _bm_cyl(bm, (0, -l / 2 - 0.1, h + 0.02), (0, l / 2 + 0.1, h + 0.02), 0.035, 6)
    return _mesh(name, col, [(L[mat], canvas), (L["timber"], poles)])


def lodge(name, col, w=10.0, d=5.0, h=2.6):
    """Masons' lodge: open-fronted timber shed, thatched lean-to roof."""
    L = lib()

    def frame(bm):
        for x in np.linspace(-w / 2, w / 2, 5):
            for y, hh in ((-d / 2, h), (d / 2, h + 1.2)):
                _bm_box(bm, (x, y, hh / 2), (0.2, 0.2, hh))
        _bm_box(bm, (0, -d / 2, h), (w + 0.4, 0.22, 0.22))
        _bm_box(bm, (0, d / 2, h + 1.2), (w + 0.4, 0.22, 0.22))
        # benches (bankers)
        for x in np.linspace(-w / 2 + 1.2, w / 2 - 1.2, 4):
            _bm_box(bm, (x, 0.2, 0.45), (1.2, 0.8, 0.9))

    def roof(bm):
        ang = math.atan2(1.2, d)
        _bm_box(bm, (0, 0, h + 0.75), (w + 1.2, d / math.cos(ang) + 1.0, 0.25), (ang, 0, 0))

    def back(bm):
        _bm_box(bm, (0, d / 2 + 0.05, (h + 1.2) / 2), (w, 0.1, h + 1.2))
    return _mesh(name, col, [(L["timber"], frame), (L["thatch"], roof), (M.simple("Wattle_Daub", (0.55, 0.48, 0.38)), back)])


def lime_kiln(name, col):
    L = lib()

    def kiln(bm):
        _bm_cyl(bm, (0, 0, 0), (0, 0, 3.2), 2.4, 16, r1=1.8)
        _bm_box(bm, (0, -2.2, 0.7), (1.0, 0.8, 1.4))

    def mouth(bm):
        _bm_box(bm, (0, -2.62, 0.6), (0.7, 0.05, 0.9))
    return _mesh(name, col, [(L["rubble"], kiln), (M.emissive("Kiln_Glow", (1.0, 0.35, 0.08), 6.0), mouth)])


def ladder(name, col, length=6.0):
    L = lib()

    def lad(bm):
        for sx in (-0.22, 0.22):
            _bm_cyl(bm, (sx, 0, 0), (sx, 0, length), 0.035, 5)
        for z in np.arange(0.3, length, 0.32):
            _bm_cyl(bm, (-0.22, 0, z), (0.22, 0, z), 0.022, 4)
    return _mesh(name, col, [(L["timber"], lad)])


def mortar_trough(name, col):
    L = lib()
    return _mesh(name, col, [(L["timber"], lambda bm: _bm_box(bm, (0, 0, 0.25), (1.6, 0.9, 0.5))),
                             (L["mortar"], lambda bm: _bm_box(bm, (0, 0, 0.47), (1.45, 0.75, 0.08)))])


def well_bucket(name, col):
    L = lib()
    return _mesh(name, col, [(L["timber_dark"], lambda bm: _bm_cyl(bm, (0, 0, 0), (0, 0, 0.35), 0.18, 10, r1=0.2))])


def banner(name, col, color="banner", pole_h=4.0, w=1.6, h=2.4):
    """Hanging banner on a pole with a Wave modifier (animated cloth look)."""
    L = lib()
    pole = _mesh(name + "_pole", col, [(L["timber_dark"], lambda bm: _bm_cyl(bm, (0, 0, 0), (0, 0, pole_h), 0.05, 6))])
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=12, y_segments=16, size=0.5)
    for v in bm.verts:
        v.co = Vector(((v.co.x + 0.5) * w, 0, pole_h - 0.1 - (v.co.y + 0.5) * h))
    me = bpy.data.meshes.new(name + "_cloth")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(L[color])
    cl = bpy.data.objects.new(name + "_cloth", me)
    col.objects.link(cl)
    cl.parent = pole
    wv = cl.modifiers.new("Wave", 'WAVE')
    wv.use_x = True; wv.use_y = False
    wv.use_normal = False
    wv.height = 0.12; wv.width = 0.9; wv.speed = 0.04; wv.narrowness = 1.2
    wv.start_position_x = 0.0
    wv.falloff_radius = 0.0
    so = cl.modifiers.new("Solid", 'SOLIDIFY')
    so.thickness = 0.01
    return pole, cl


def pennant(name, col, color="banner", pole_h=3.5, l=3.0):
    """Flag flying horizontally from a pole on a tower top."""
    L = lib()
    pole = _mesh(name + "_pole", col, [(L["timber_dark"], lambda bm: _bm_cyl(bm, (0, 0, 0), (0, 0, pole_h), 0.05, 6))])
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=16, y_segments=6, size=0.5)
    for v in bm.verts:
        t = v.co.x + 0.5
        v.co = Vector((t * l, 0, pole_h - 0.15 - (v.co.y + 0.5) * 1.4 * (1 - 0.55 * t)))
    me = bpy.data.meshes.new(name + "_flag")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(L[color])
    fl = bpy.data.objects.new(name + "_flag", me)
    col.objects.link(fl)
    fl.parent = pole
    wv = fl.modifiers.new("Wave", 'WAVE')
    wv.use_x = True; wv.use_y = False
    wv.height = 0.18; wv.width = 1.1; wv.speed = 0.06; wv.narrowness = 1.0
    wv.use_normal = False
    so = fl.modifiers.new("Solid", 'SOLIDIFY')
    so.thickness = 0.01
    return pole, fl


def portcullis(name, col, w=3.5, h=4.4):
    L = lib()

    def grid(bm):
        for x in np.linspace(-w / 2 + 0.15, w / 2 - 0.15, 7):
            _bm_box(bm, (x, 0, h / 2), (0.14, 0.14, h))
        for z in np.linspace(0.6, h - 0.3, 6):
            _bm_box(bm, (0, 0, z), (w, 0.12, 0.12))
    spikes = lambda bm: [_bm_cyl(bm, (x, 0, 0.02), (x, 0, -0.25), 0.07, 4, r1=0.0) for x in np.linspace(-w / 2 + 0.15, w / 2 - 0.15, 7)]
    return _mesh(name, col, [(L["timber_dark"], grid), (L["iron"], spikes)])


def gate_doors(name, col, w=3.6, h=4.2):
    L = lib()

    def doors(bm):
        for sx in (-1, 1):
            for i in range(5):
                x = sx * (0.18 + i * 0.35)
                _bm_box(bm, (x, 0, h / 2 - 0.2), (0.34, 0.12, h - 0.4))
    straps = lambda bm: [_bm_box(bm, (sx * w / 4, -0.07, z), (w / 2 - 0.1, 0.02, 0.1)) for sx in (-1, 1) for z in (0.8, 2.0, 3.2)]
    return _mesh(name, col, [(L["timber_dark"], doors), (L["iron"], straps)])


def centering(name, col, r=1.8, depth=7.0):
    """Timber arch centering (formwork) used while the gate arch is turned."""
    L = lib()

    def ribs(bm):
        for y in np.linspace(-depth / 2, depth / 2, 4):
            pts = [Vector((r * math.cos(a), y, r * math.sin(a))) for a in np.linspace(0, math.pi, 10)]
            for p, q in zip(pts[:-1], pts[1:]):
                _bm_cyl(bm, p, q, 0.08, 5)
            _bm_cyl(bm, (-r, y, 0), (r, y, 0), 0.09, 5)
            _bm_cyl(bm, (0, y, 0), (0, y, r), 0.07, 5)
            for sx in (-1, 1):
                _bm_cyl(bm, (sx * (r - 0.1), y, -4.2), (sx * (r - 0.1), y, 0), 0.1, 6)

    def lagging(bm):
        for a in np.linspace(0.1, math.pi - 0.1, 14):
            c = (r * math.cos(a) * 1.04, 0, r * math.sin(a) * 1.04)
            _bm_box(bm, c, (0.22, depth + 0.3, 0.05), (0, -(a - math.pi / 2), 0))
    return _mesh(name, col, [(L["timber_fresh"], ribs), (L["timber"], lagging)])


# ------------------------------------------------------------------ hand tools
def tool(kind, col, name=None):
    """Small hand tools (built along +Z = handle direction, grip at origin)."""
    L = lib()
    name = name or "Tool_" + kind
    if kind == "hammer":
        return _mesh(name, col, [(L["timber"], lambda bm: _bm_cyl(bm, (0, 0, -0.08), (0, 0, 0.32), 0.016, 6)),
                                 (L["iron"], lambda bm: _bm_box(bm, (0, 0, 0.32), (0.14, 0.05, 0.05)))])
    if kind == "pick":
        return _mesh(name, col, [(L["timber"], lambda bm: _bm_cyl(bm, (0, 0, -0.15), (0, 0, 0.75), 0.02, 6)),
                                 (L["iron"], lambda bm: _bm_box(bm, (0, 0, 0.75), (0.55, 0.05, 0.05)))])
    if kind == "shovel":
        return _mesh(name, col, [(L["timber"], lambda bm: _bm_cyl(bm, (0, 0, -0.35), (0, 0, 0.75), 0.02, 6)),
                                 (L["timber_dark"], lambda bm: _bm_box(bm, (0, 0, -0.5), (0.2, 0.03, 0.3)))])
    if kind == "rod":
        return _mesh(name, col, [(L["timber_fresh"], lambda bm: _bm_cyl(bm, (0, 0, -1.0), (0, 0, 1.0), 0.015, 5))])
    if kind == "stone_carry":
        return _mesh(name, col, [(L["ashlar_prop"], lambda bm: _bm_box(bm, (0, 0, 0), (0.45, 0.32, 0.28)))])
    if kind == "basket":
        return _mesh(name, col, [(L["straw"], lambda bm: _bm_cyl(bm, (0, 0, -0.18), (0, 0, 0.18), 0.22, 10, r1=0.27)),
                                 (L["rubble"], lambda bm: _bm_cyl(bm, (0, 0, 0.1), (0, 0, 0.17), 0.23, 10))])
    if kind == "beam_carry":
        return _mesh(name, col, [(L["timber_fresh"], lambda bm: _bm_box(bm, (0, 0, 0), (0.16, 3.0, 0.16)))])
    raise ValueError(kind)
