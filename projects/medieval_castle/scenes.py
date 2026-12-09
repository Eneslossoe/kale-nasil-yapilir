"""The seven documentary scenes: timing, construction time (T), light,
cameras for both deliveries, and what the workers are doing.

Each scene is a function `sN(ctx, f0, L)` that receives the absolute start
frame f0 and its length L (from the narration timings) and registers its
shots. Edit one function to re-cut one scene; everything is keyframed so it
can also be refined by hand in Blender's timeline / Graph Editor.
"""
import math
import numpy as np
from hcs import timeline as TL, world as W, camera as CAM, materials as M, props as P, util, build as BLD
import castle as C
import env as E

FPS = 24
HEAD, TAIL = 0.8, 1.0          # seconds before / after the narration in each scene
TITLE = 4.0                    # extra opening seconds in scene 1


def scene_lengths(timings):
    out = []
    for i, sc in enumerate(timings["long"]):
        L = HEAD + sc["dur"] + TAIL + (TITLE if i == 0 else 0.0) + (3.0 if i == len(timings["long"]) - 1 else 0.0)
        out.append((sc["scene"], int(round(L * FPS))))
    return out


class Ctx:
    def __init__(self, col, ctrl, crowd, objs, env, site_props, cranes):
        self.col, self.ctrl, self.crowd, self.objs, self.env = col, ctrl, crowd, objs, env
        self.props, self.cranes = site_props, cranes
        self.rng = np.random.default_rng(11)

    def cam(self, sid, fmt, lens, fstop=5.6):
        c, a = CAM.camera(f"CAM_{fmt}_{sid}", self.col, lens=lens, fstop=fstop)
        return c

    def shot(self, sid, scene, f0, f1, long_keys, reels_keys=None, lens=(35, 28), reels_range=None, step=1,
             fstop=(5.6, 5.6), label=None):
        cl = self.cam(sid, "long", lens[0], fstop[0])
        CAM.move(cl, [(f0 + k[0] * (f1 - f0), *k[1:]) for k in long_keys])
        cams = {"long": cl, "reels": None}
        rr = None
        if reels_keys:
            cr = self.cam(sid, "reels", lens[1], fstop[1])
            CAM.move(cr, [(f0 + k[0] * (f1 - f0), *k[1:]) for k in reels_keys])
            cams["reels"] = cr
            if reels_range:
                rr = (int(f0 + reels_range[0] * (f1 - f0)), int(f0 + reels_range[1] * (f1 - f0)))
        sh = TL.Shot(sid, scene, int(f0), int(f1) - 1, cams, label=label)
        sh.reels_range = rr
        sh.reels_step = step
        TL.add_shot(sh)
        return sh

    def T(self, f, T, interp='LINEAR'):
        TL.key_T(self.ctrl, int(f), T, interp)

    def light(self, f, el, az, sun=3.0, sky=0.2, cloud=0.45, fog=(0.62, 0.70, 0.82), exposure=-0.7, fog_max=None):
        W.set_time(self.ctrl, int(f), el, az, sun_pow=sun, sky_pow=sky, cloud=cloud)
        M.fog_set(int(f), color=fog, maxf=fog_max)
        import bpy
        sc = bpy.context.scene
        sc.view_settings.exposure = exposure
        sc.view_settings.keyframe_insert("exposure", frame=int(f))


def zf(x, y):
    return E.zf(x, y)


def _line(p0, p1, n):
    return [(p0[0] + (p1[0] - p0[0]) * i / max(1, n - 1), p0[1] + (p1[1] - p0[1]) * i / max(1, n - 1)) for i in range(n)]


VARS_LAB = ["labourer_a", "labourer_b", "quarryman", "carter", "labourer_a", "labourer_b"]


# ============================================================ S1 site intro
def s1(cx, f0, L):
    f1 = f0 + L
    cx.T(f0, 0.0); cx.T(f1, 0.35)
    cx.light(f0, 3.0, 92, sun=2.0, sky=0.16, cloud=0.5, fog=(0.86, 0.72, 0.58), exposure=-0.4, fog_max=0.5)
    cx.light(f0 + 0.4 * L, 9.0, 100, sun=2.6, sky=0.18, cloud=0.5, fog=(0.80, 0.74, 0.66), exposure=-0.55, fog_max=0.65)
    cx.light(f1, 16.0, 108, sun=3.0, sky=0.2, cloud=0.45, fog=(0.70, 0.72, 0.76), exposure=-0.65, fog_max=0.75)
    a, b = f0, f0 + int(0.42 * L)
    cx.shot("s1a", "s1", a, b,
            [(0, (-190, -250, 78), (0, 0, 6), 30), (1, (-120, -165, 46), (0, 0, 3), 30)],
            [(0, (-120, -150, 40), (0, 0, 8), 26), (1, (-80, -105, 28), (0, 0, 4), 26)],
            reels_range=(0.35, 0.78), label="Orta Çağ — Kale İnşası")
    a, b = b, f0 + int(0.73 * L)
    cx.shot("s1b", "s1", a, b,
            [(0, (-22, -44, 1.7), (-6, -18, 1.4), 45), (1, (-8, -46, 1.9), (-2, -18, 1.4), 45)],
            None, fstop=(2.8, 2.8))
    a, b = b, f1
    cx.shot("s1c", "s1", a, b,
            [(0, (60, -120, 46), (-20, -10, 0), 28), (0.5, (110, -60, 52), (-30, -20, 0), 28),
             (1, (130, 20, 58), (-40, -30, -4), 28)], None)
    # people: master mason + helpers pacing the hilltop with measuring rods
    cr = cx.crowd
    cr.walk("master", "walk", [(-14, -6), (-4, -22), (6, -24)], f0, f1, speed=0.9, loop=True)
    cr.walk("mason", "walk", [(-17, -5), (-7, -22), (3, -25)], f0, f1, speed=0.9, tool="rod", loop=True)
    cr.walk("labourer_b", "walk", [(-12, -9), (-2, -24), (8, -26)], f0, f1, speed=0.88, loop=True)
    for i in range(5):
        x, y = E.CAMP[0] + i * 4.0 - 6, E.CAMP[1] + 9 + (i % 2) * 3
        cr.work(VARS_LAB[i], "idle", (x, y), cx.rng.uniform(0, 360), f0, f1, z=zf(x, y))


# ============================================================ S2 ground & foundations
def s2(cx, f0, L):
    f1 = f0 + L
    sa, sb, sc_ = f0, f0 + int(0.32 * L), f0 + int(0.66 * L)
    cx.T(f0, 0.35); cx.T(sb, 1.0); cx.T(sc_, 4.2); cx.T(f1, 8.0)
    cx.light(f0, 24.0, 118, sun=3.0, sky=0.2, cloud=0.4)
    cx.light(f1, 36.0, 140, sun=3.1, sky=0.2, cloud=0.45)
    # site clearing: bare earth appears
    sv = cx.env["site_clear"]
    sv.outputs[0].default_value = 0.0; sv.outputs[0].keyframe_insert("default_value", frame=f0 - 1)
    sv.outputs[0].default_value = 1.0; sv.outputs[0].keyframe_insert("default_value", frame=sb)
    cx.shot("s2a", "s2", sa, sb,
            [(0, (-38, -36, 1.4), (-26, -22, 0.5), 32), (1, (-33, -38, 1.9), (-25, -21, 0.5), 32)],
            [(0, (-36, -33, 1.6), (-26, -22, 0.8), 24), (1, (-33, -35, 2.0), (-25, -21, 0.6), 24)],
            reels_range=(0.15, 0.75), fstop=(4.0, 4.0))
    cx.shot("s2b", "s2", sb, sc_,
            [(0, (62, -74, 42), (0, -6, 0), 30), (1, (46, -62, 32), (-2, -4, 0), 30)],
            [(0, (40, -50, 26), (-5, -10, 0), 22), (1, (30, -45, 20), (-8, -10, 0), 22)],
            reels_range=(0.1, 0.9), step=2)
    cx.shot("s2c", "s2", sc_, f1,
            [(0, (-14, -42, 9), (-10, -21, 0), 35), (1, (-9, -32, 3.2), (-11, -21, -0.2), 35)],
            None, fstop=(4.0, 4.0))
    cr = cx.crowd
    # stake-out crew at the SW corner
    cr.work("master", "survey", (-30, -27), 20, sa, sb, tool="rod")
    cr.work("labourer_a", "hammer", (-27.5, -27.6), 180, sa, sb, tool="hammer")
    cr.work("labourer_b", "hammer", (-33.0, -22.0), 250, sa, sb, tool="hammer")
    cr.walk("mason", "walk", [(-36, -21), (-30, -15)], sa, sb, speed=0.7, tool="rod")
    # trench diggers along the outline
    ol = C.outline()
    pts = []
    for p, q in zip(ol[:-1], ol[1:]):
        n = int(math.dist(p, q) // 7)
        pts += _line(p, q, n)[:-1]
    for i, (x, y) in enumerate(pts):
        side = 1.7 if i % 2 else -1.7
        nx, ny = (0, side) if abs(y) > 20 else (side, 0)
        cr.work(VARS_LAB[i % 6], "dig", (x + nx * 0.9, y + ny * 0.9), cx.rng.uniform(0, 360), sb, f1,
                tool="shovel")
    for i in range(6):
        p0 = ol[i % 4]
        path = [(p0[0] * 1.25, p0[1] * 1.25), (p0[0] * 0.75, p0[1] * 0.75)]
        cr.walk(VARS_LAB[(i + 2) % 6], "carry_front", path, sb, f1, speed=0.8, tool="basket")
    # foundation layers near the south wall
    for i, x in enumerate(np.linspace(-20, -2, 5)):
        cr.work(VARS_LAB[i], "lift", (x, -23.6 + (i % 2) * 0.6), 0 if i % 2 else 180, sc_, f1)
    for i, x in enumerate((-16, -9)):
        cr.work("mason", "hammer", (x, -25.5), 10, sc_, f1, tool="hammer")


# ============================================================ S3 quarry & transport
def s3(cx, f0, L):
    f1 = f0 + L
    sa, sb, sc_ = f0, f0 + int(0.36 * L), f0 + int(0.68 * L)
    cx.T(f0, 8.0); cx.T(f1, 10.5)
    # morning sun from the ESE rakes across the NE-facing quarry face
    cx.light(f0, 30.0, 100, sun=3.0, sky=0.2, cloud=0.4, exposure=-1.0)
    cx.light(sb, 33.0, 106, sun=3.0, sky=0.2, cloud=0.4, exposure=-0.8)
    cx.light(f1, 36.0, 114, sun=3.0, sky=0.2, cloud=0.4, exposure=-0.75)
    qx, qy = E.QUARRY
    fx, fy = qx + 10, qy + 8
    zq = zf(fx, fy)
    cx.shot("s3a", "s3", sa, sb,
            [(0, (fx + 20, fy + 12, zq + 3.5), (fx - 14, fy - 10, zq + 3.0), 30),
             (1, (fx + 13, fy + 6, zq + 2.6), (fx - 14, fy - 11, zq + 2.5), 30)],
            [(0, (fx + 14, fy + 9, zq + 2.2), (fx - 12, fy - 9, zq + 4.0), 22),
             (1, (fx + 10, fy + 5, zq + 2.0), (fx - 12, fy - 10, zq + 4.0), 22)],
            reels_range=(0.1, 0.65))
    # road tracking shot: carts, pushers and carriers are placed by arc length so
    # they pass the camera's watch point (s_cam metres from the quarry) mid-shot
    road = [(p[0], p[1]) for p in E.ROAD[::-1]]
    s_cam = 50.0
    (px, py), (dx, dy) = road_point(road, s_cam)
    nx, ny = -dy, dx
    def rp(a, b, h):
        x, y = px + dx * a + nx * b, py + dy * a + ny * b
        return (x, y, zf(x, y) + h)
    cx.shot("s3b", "s3", sb, sc_,
            [(0, rp(-7, 9, 2.6), rp(-2, 0, 1.0), 32), (1, rp(3, 8, 2.4), rp(6, 0, 1.0), 32)],
            [(0, rp(-4, 5.5, 1.8), rp(-1, 0, 1.1), 24), (1, rp(2, 5, 1.7), rp(4, 0, 1.1), 24)],
            reels_range=(0.15, 0.8))
    lg = cx.props["lodge"]
    lx, ly = lg.location.x, lg.location.y
    cx.shot("s3c", "s3", sc_, f1,
            [(0, (lx - 9, ly - 12, zf(lx, ly) + 2.3), (lx, ly, zf(lx, ly) + 1.0), 35),
             (1, (lx - 5, ly - 11, zf(lx, ly) + 2.0), (lx + 1, ly, zf(lx, ly) + 1.0), 35)],
            None, fstop=(3.5, 3.5))
    cr = cx.crowd
    # quarrymen at the face (pick / wedge-and-hammer)
    import math as _m
    face_dir = _m.degrees(_m.atan2(-fy, -fx)) + 180.0
    for i in range(9):
        ang = _m.radians(face_dir - 45 + 90 * i / 8)
        R = 18.5
        x, y = fx + R * _m.cos(ang), fy + R * _m.sin(ang)
        yaw = _m.degrees(ang) + 90 + 180
        cyc, tl = ("pick", "pick") if i % 3 else ("hammer", "hammer")
        cr.work("quarryman" if i % 2 else "labourer_a", cyc, (x, y), yaw, sa, sb + 20, tool=tl, z=zf(x, y))
    for i in range(2):
        x, y = fx + 4 + i * 1.6, fy + 2 + i
        cr.work("labourer_b", "haul", (x, y), 40, sa, sb + 20, z=zf(x, y))
    # a cart being loaded at the face (s3a)
    qc = P.handcart("Cart_Q", cx.col, load="stone", seed=9)
    qc.location = (fx + 7, fy + 3, zf(fx + 7, fy + 3)); qc.rotation_euler = (0, 0, math.radians(130))
    _vis_window([qc] + list(qc.children), sa, sb)
    # carts on the road (pushed by a worker) and stone carriers beside them
    fa = sb - 30
    mid = (sb + sc_) / 2
    for k in range(3):
        s0 = s_cam + 4 - 10 * k - (mid - fa) / FPS
        cart = P.handcart(f"Cart_{k}", cx.col, load="stone" if k != 1 else "timber", seed=k)
        _cart_along(cart, road_from(road, s0), fa, fa, f1, 1.0)
        cr.walk("carter" if k % 2 else "labourer_a", "push", road_from(road, s0 - 1.7), fa, f1, speed=1.0, loop=False)
    side = [(p[0] + nx * 1.6, p[1] + ny * 1.6) for p in road]
    for i in range(4):
        s0 = s_cam - 2 - 6.5 * i - (mid - fa) / FPS
        cr.walk(VARS_LAB[i], "carry_shoulder", road_from(side, s0), fa, f1, speed=1.0, tool="stone_carry",
                loop=False, z_fn=zf)
    # banker masons at the lodge
    for i, dx in enumerate(np.linspace(-3.6, 3.6, 4)):
        x, y = lx + dx, ly - 0.9
        cr.work("mason", "hammer", (x, y), -15, sc_, f1, tool="hammer", z=zf(x, y))
    for i in range(3):
        cr.walk(VARS_LAB[i + 1], "carry_front", [(lx - 10 + i * 2, ly - 6), (lx - 2 + i, ly - 2)], sc_, f1,
                speed=0.8, tool="stone_carry", z_fn=zf)


def road_point(road, s):
    """Point and unit direction at arc length s along a 2-D polyline."""
    acc = 0.0
    for i in range(len(road) - 1):
        (x0, y0), (x1, y1) = road[i], road[i + 1]
        l = math.hypot(x1 - x0, y1 - y0)
        if acc + l >= s or i == len(road) - 2:
            f = max(0.0, min(1.0, (s - acc) / l))
            return (x0 + (x1 - x0) * f, y0 + (y1 - y0) * f), ((x1 - x0) / l, (y1 - y0) / l)
        acc += l


def road_from(road, s):
    """The polyline starting at arc length s."""
    s = max(0.0, s)
    acc = 0.0
    for i in range(len(road) - 1):
        (x0, y0), (x1, y1) = road[i], road[i + 1]
        l = math.hypot(x1 - x0, y1 - y0)
        if acc + l > s:
            f = (s - acc) / l
            return [(x0 + (x1 - x0) * f, y0 + (y1 - y0) * f)] + list(road[i + 1:])
        acc += l
    return list(road[-2:])


def _vis_window(objs, f0, f1):
    for o in objs:
        o.hide_render = True; o.keyframe_insert("hide_render", frame=max(0, f0 - 1))
        o.hide_render = False; o.keyframe_insert("hide_render", frame=f0)
        o.hide_render = True; o.keyframe_insert("hide_render", frame=f1 + 1)
        util.set_interp(o, 'CONSTANT', data_path="hide_render")


def _cart_along(cart, road, f_anim, f_vis, f1, speed):
    """Cart follows the road with its handles trailing (the pusher walks behind)."""
    from hcs import anim
    drv = util.empty(cart.name + "_drive", cart.users_collection[0], (0, 0, 0), 'PLAIN_AXES', 0.5)
    cart.parent = drv
    cart.location = (0, 0, 0)
    cart.rotation_euler = (0, 0, math.pi)
    anim.follow_path(drv, road, speed, f_anim, z_fn=zf, loop=False, end_frame=f1)
    _vis_window([cart] + list(cart.children), f_vis, f1)


# ============================================================ S4 curtain walls
def s4(cx, f0, L):
    f1 = f0 + L
    a, b, c, d = f0, f0 + int(0.30 * L), f0 + int(0.58 * L), f0 + int(0.80 * L)
    cx.T(a, 10.5); cx.T(b, 20.0); cx.T(c, 21.2); cx.T(d, 26.0); cx.T(f1, 32.0)
    # time-lapse day over the first shot, then steady light
    cx.light(a, 18.0, 100, sun=2.8, sky=0.18, cloud=0.5)
    cx.light(a + 0.5 * (b - a), 50.0, 170, sun=3.2, sky=0.2, cloud=0.55)
    cx.light(b, 34.0, 228, sun=3.1, sky=0.2, cloud=0.45)
    cx.light(c, 38.0, 215, sun=3.1, sky=0.2, cloud=0.45)
    cx.light(f1, 30.0, 240, sun=3.0, sky=0.2, cloud=0.5)
    cx.shot("s4a", "s4", a, b,
            [(0, (-44, 52, 5), (0, 21, 5), 30), (1, (-34, 50, 7), (2, 21, 6), 30)],
            [(0, (-30, 40, 3), (-6, 21, 7), 22), (1, (-26, 38, 4), (-4, 21, 7), 22)],
            reels_range=(0.0, 1.0), step=2)
    crn = cx.cranes["N"]
    cxp, cyp = crn["root"].location.x, crn["root"].location.y
    cx.shot("s4b", "s4", b, c,
            [(0, (cxp + 10, cyp + 17, 3.5), (cxp, cyp + 2, 8.0), 32), (1, (cxp + 6, cyp + 15, 5.0), (cxp, cyp + 2, 8.5), 32)],
            [(0, (cxp + 7, cyp + 12, 2.5), (cxp, cyp + 3, 9.0), 22), (1, (cxp + 5, cyp + 11, 3.5), (cxp, cyp + 3, 9.0), 22)],
            reels_range=(0.1, 0.8), fstop=(4.0, 4.0))
    cx.shot("s4c", "s4", c, d,
            [(0, (38, -9, 15), (27, 0, 6), 32), (1, (36, 6, 14), (27, 2, 6.5), 32)], None)
    cx.shot("s4d", "s4", d, f1,
            [(0, (-95, -78, 62), (0, 0, 4), 28), (1, (-78, -100, 56), (0, 0, 5), 28)], None)
    cr = cx.crowd
    # masons working on the wall tops (follow the rising courses)
    for wall, pts in (("wall_N", _line((-18, 21), (16, 21), 6)), ("wall_E", _line((27, -12), (27, 12), 4)),
                      ("wall_W", _line((-27, 12), (-27, -12), 4)), ("wall_S1", _line((-20, -21), (-12, -21), 2)),
                      ("wall_S2", _line((12, -21), (20, -21), 2))):
        expr, H = C.wall_height_expr(wall)
        for i, (x, y) in enumerate(pts):
            arm = cr.work("mason" if i % 2 else "labourer_a", "lift" if i % 3 else "hammer", (x, y),
                          cx.rng.uniform(0, 360), a, f1, tool=None if i % 3 else "hammer")
            util.add_driver(arm, "location", f"min({H - 0.1:.2f}, {expr.split(' * ')[0]} * {H:.2f}) - 0.05",
                            [("T", cx.ctrl, '["T"]')], index=2)
    # ground crew: mortar mixing and carriers
    for i, (x, y) in enumerate(((-34, -12), (34, 8), (-8, 27))):
        cr.work("labourer_b", "dig", (x + 1.2, y), 90, a, f1, tool="shovel")
    for i in range(6):
        p0 = (-40 + i * 14, 36 + (i % 2) * 4)
        cr.walk(VARS_LAB[i], "carry_shoulder", [p0, (p0[0] + 3, 25)], a, f1, speed=0.9, tool="stone_carry", z_fn=zf)
    # treadwheel walker inside the N crane wheel
    tw = cr.work("labourer_a", "tread", (0, 0), 0, a, f1)
    tw.parent = crn["root"]
    tw.location = (0, 0.0, crn["axle_z"] - crn["wheel_r"] + 0.1)
    tw.rotation_euler = (0, 0, 0)
    # crane hoisting loop
    P.animate_crane(crn, b - 40, c + 40, period=110, low=-9.0)
    P.animate_crane(cx.cranes["E"], a, f1, period=140, low=-9.0, phase=30)
    P.animate_crane(cx.cranes["G"], a, f1, period=160, low=-9.0, phase=60)


# ============================================================ S5 towers & gate
def s5(cx, f0, L):
    f1 = f0 + L
    a, b, c = f0, f0 + int(0.33 * L), f0 + int(0.68 * L)
    cx.T(a, 32.0); cx.T(b, 37.0); cx.T(c, 42.0); cx.T(f1, 46.5)
    cx.light(a, 36.0, 225, sun=3.1, sky=0.2, cloud=0.45)
    cx.light(f1, 30.0, 238, sun=3.0, sky=0.2, cloud=0.4)
    cx.shot("s5a", "s5", a, b,
            [(0, (-43, -38, 1.0), (-27, -21, 11), 22), (1, (-39, -35, 0.8), (-27, -21, 13), 22)],
            [(0, (-37, -32, 0.8), (-27, -21, 12), 18), (1, (-35, -31, 0.8), (-27, -21, 14), 18)],
            reels_range=(0.0, 1.0), step=2)
    cx.shot("s5b", "s5", b, c,
            [(0, (3, -50, 2.5), (0, -24, 5.5), 30), (1, (-1, -43, 3.0), (0, -24, 6.0), 30)],
            [(0, (2, -42, 2.0), (0, -24, 7.5), 22), (1, (0, -38, 2.2), (0, -24, 8.0), 22)],
            reels_range=(0.0, 1.0), step=2)
    cx.shot("s5c", "s5", c, f1,
            [(0, (34, -46, 24), (18, -21, 11), 30), (1, (-30, -46, 24), (-18, -21, 11), 30)], None)
    cr = cx.crowd
    # carpenters at the arch centering and masons at the gate
    for i, x in enumerate((-2.6, 2.6)):
        cr.work("carpenter", "hammer", (x, -29.5), 0, b, c, tool="hammer")
    for i, x in enumerate((-4.5, 4.5)):
        cr.work("labourer_a", "haul", (x, -33), 180, b, c)
    cr.work("master", "survey", (6, -34), 200, b, c, tool="rod")
    for i in range(4):
        cr.walk(VARS_LAB[i], "carry_shoulder", [(-10 + i * 6, -45), (-6 + i * 3, -30)], a, f1, speed=0.9,
                tool="stone_carry", z_fn=zf)
    for i in range(3):
        x, y = -34 + i * 2.2, -30 + i * 1.5
        cr.work(VARS_LAB[i], "lift" if i % 2 else "dig", (x, y), 40, a, b, tool=None if i % 2 else "shovel")


# ============================================================ S6 inner ward
def s6(cx, f0, L):
    f1 = f0 + L
    a, b, c = f0, f0 + int(0.33 * L), f0 + int(0.66 * L)
    cx.T(a, 46.5); cx.T(b, 50.5); cx.T(c, 53.0); cx.T(f1, 56.0)
    cx.light(a, 30.0, 238, sun=3.0, sky=0.2, cloud=0.4)
    cx.light(f1, 24.0, 248, sun=2.9, sky=0.2, cloud=0.4)
    cx.shot("s6a", "s6", a, b,
            [(0, (4, -36, 34), (0, 10, 2), 28), (1, (-3, -24, 27), (0, 12, 3), 28)],
            [(0, (0, -26, 26), (0, 10, 2), 20), (1, (-2, -20, 23), (0, 12, 3), 20)],
            reels_range=(0.0, 1.0), step=2)
    cx.shot("s6b", "s6", b, c,
            [(0, (-7, -18, 2.2), (-21, -4, 2.0), 30), (1, (-9, -10, 2.4), (-21, -2, 2.0), 30)],
            [(0, (-9, -12, 1.8), (-21, -3, 2.5), 22), (1, (-10, -8, 2.0), (-21, -2, 2.5), 22)],
            reels_range=(0.1, 0.7), fstop=(4.0, 4.0))
    cx.shot("s6c", "s6", c, f1,
            [(0, (0, -15, 6.5), (20, -4, 4), 30), (1, (6, -16, 5.0), (21, -2, 4), 30)], None)
    cr = cx.crowd
    for i, y in enumerate((-10, -4, 2)):
        cr.work("carpenter", "hammer", (-17.6, y), 90, a, f1, tool="hammer")
    for i in range(4):
        cr.walk(VARS_LAB[i], "carry_shoulder", [(-6 + i, -22), (-15 + i, -6 + i * 2)], a, f1, speed=0.85,
                tool="beam_carry" if i % 2 else "stone_carry")
    for i, x in enumerate((-10, -2, 6)):
        cr.work("mason", "lift", (x, 9.0), 180, a, b)
    cr.work("labourer_b", "haul", (3.0, -6.2), 0, b, f1)
    cr.work("master", "survey", (8, -8), 120, a, f1, tool="rod")
    for i in range(3):
        cr.work(VARS_LAB[i], "hammer" if i % 2 else "lift", (17.6, -9 + i * 5), -90, c, f1,
                tool="hammer" if i % 2 else None)


# ============================================================ S7 finale
def s7(cx, f0, L):
    f1 = f0 + L
    a, b = f0, f0 + int(0.30 * L)
    cx.T(a, 56.0); cx.T(b, 60.0); cx.T(f1, 60.0)
    cx.light(a, 14.0, 258, sun=2.8, sky=0.19, cloud=0.4, fog=(0.82, 0.72, 0.62), exposure=-0.55, fog_max=0.7)
    cx.light(f1, 5.0, 268, sun=2.2, sky=0.17, cloud=0.35, fog=(0.90, 0.66, 0.48), exposure=-0.4, fog_max=0.5)
    cx.shot("s7a", "s7", a, b,
            [(0, (-8, -44, 1.6), (0, -23, 11), 26), (1, (7, -43, 1.7), (0, -23, 12), 26)], None)
    cx.shot("s7b", "s7", b, f1,
            [(0, (75, -70, 34), (0, 0, 4), 28), (0.35, (98, -10, 30), (0, 0, 5), 28),
             (0.7, (80, 55, 26), (0, 0, 5), 28), (1, (40, 92, 24), (0, 2, 5), 28)],
            [(0, (-40, -48, 3.0), (-6, -10, 13), 20), (1, (-28, -50, 5.0), (-2, -8, 11), 20)],
            reels_range=(0.0, 0.45))
    cr = cx.crowd
    for i in range(6):
        cr.walk(VARS_LAB[i], "walk", [(-4 + i * 1.6, -40 - i), (-1 + i * 0.4, -10)], a, f1, speed=0.9, z_fn=zf)
    cr.work("master", "idle", (2, -30), 180, a, f1)
    for i in range(5):
        cr.work(VARS_LAB[i], "idle", (-8 + i * 3.5, 2 + (i % 2) * 2), cx.rng.uniform(0, 360), a, f1)


SCENES = [("s1", s1), ("s2", s2), ("s3", s3), ("s4", s4), ("s5", s5), ("s6", s6), ("s7", s7)]
