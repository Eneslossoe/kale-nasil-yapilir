"""Procedural action library for the MakeHuman game-engine rig + path motion.

Poses are authored in armature space relative to the rest pose (A-pose):
    ('fwd', deg)        swing the bone toward the character's front (-Y)
    ('out', deg)        swing toward the character's outside (+X left / -X right)
    ('ax', (x,y,z), deg) rotate about an explicit armature-space axis
and converted to pose-bone quaternions with the bone's rest matrix, so the
same specs work on every worker variant.

Cycles (frames @24fps):
    walk 32, carry_front 32, carry_shoulder 32, push 32, tread 32,
    hammer 20, dig 40, haul 36, pick 30, lift 64, idle 96, survey 96, point 72
"""
import math
import bpy
from mathutils import Matrix, Vector, Quaternion
from . import util

FWD = Vector((0, -1, 0))
UP = Vector((0, 0, 1))

# arms hang naturally (A-pose -> down) : left +Y rot, right -Y rot
ADD = 34.0


def _rot(axis, deg):
    return Matrix.Rotation(math.radians(deg), 3, Vector(axis).normalized())


def _bone_dir(arm, bn):
    b = arm.data.bones[bn]
    return (b.tail_local - b.head_local).normalized()


def _op_matrix(arm, bn, op):
    kind = op[0]
    d = _bone_dir(arm, bn)
    if kind == "fwd":
        ax = d.cross(FWD)
        if ax.length < 1e-4:
            ax = Vector((1, 0, 0))
        return _rot(ax, op[1])
    if kind == "out":
        side = Vector((1, 0, 0)) if bn.endswith("_l") else Vector((-1, 0, 0))
        ax = d.cross(side)
        if ax.length < 1e-4:
            ax = Vector((0, 1, 0))
        return _rot(ax, op[1])
    if kind == "ax":
        return _rot(op[1], op[2])
    if kind == "twist":
        return _rot(d, op[1])
    if kind == "straighten":
        # align a child bone with its parent's rest direction (MakeHuman's
        # rest pose has forearms bent forward ~50 deg)
        par = arm.data.bones[bn].parent
        dp = (par.tail_local - par.head_local).normalized()
        return d.rotation_difference(dp).to_matrix()
    if kind == "flex":
        par = arm.data.bones[bn].parent
        dp = (par.tail_local - par.head_local).normalized()
        ax = dp.cross(FWD)
        if ax.length < 1e-4:
            ax = Vector((1, 0, 0))
        return _rot(ax, op[1])
    raise ValueError(kind)


def apply_pose(arm, spec):
    """spec: {bone: [ops...], '_loc': (x,y,z) pelvis offset}"""
    for bn, ops in spec.items():
        if bn.startswith("_"):
            continue
        R = Matrix.Identity(3)
        for op in ops:
            R = _op_matrix(arm, bn, op) @ R
        Mr = arm.data.bones[bn].matrix_local.to_3x3()
        q = (Mr.inverted() @ R @ Mr).to_quaternion()
        arm.pose.bones[bn].rotation_quaternion = q
    if "_loc" in spec:
        Mr = arm.data.bones["pelvis"].matrix_local.to_3x3()
        arm.pose.bones["pelvis"].location = Mr.inverted() @ Vector(spec["_loc"])


ALL_BONES = ["pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "head",
             "clavicle_l", "clavicle_r", "upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r",
             "hand_l", "hand_r", "thigh_l", "thigh_r", "calf_l", "calf_r", "foot_l", "foot_r"]


def _arm(side, add=ADD, swing=0.0, elbow=10.0, lift_out=0.0, twist=0.0):
    """Upper/lower arm ops. swing>0 = forward, lift_out = abduction."""
    s = 1 if side == "l" else -1
    ua = [("ax", (0, 1, 0), s * (add - lift_out)), ("ax", (1, 0, 0), -swing)]
    if twist:
        ua.append(("ax", (0, 0, 1), s * twist))
    la = [("straighten",), ("flex", elbow)]
    return {f"upperarm_{side}": ua, f"lowerarm_{side}": la}


def _leg(side, hip=0.0, knee=0.0, foot=0.0, out=-3.5):
    ops = [("fwd", hip)]
    if out:
        ops.append(("out", out))
    return {f"thigh_{side}": ops, f"calf_{side}": [("fwd", -knee)], f"foot_{side}": [("ax", (1, 0, 0), -foot)]}


def _merge(*ds):
    out = {}
    for d in ds:
        for k, v in d.items():
            if k.startswith("_"):
                out[k] = v
            else:
                out.setdefault(k, []).extend(v)
    return out


def _spine(fwd=0.0, twist=0.0, side=0.0):
    out = {}
    for bn, f in (("spine_01", 0.3), ("spine_02", 0.35), ("spine_03", 0.35)):
        ops = [("fwd", fwd * f)]
        if twist:
            ops.append(("ax", (0, 0, 1), twist * f))
        if side:
            ops.append(("ax", (0, 1, 0), side * f))
        out[bn] = ops
    return out


# ------------------------------------------------------------------ cycles
def walk_pose(t, arms=True, stride=1.0, bob=0.025):
    p = 2 * math.pi * t
    legs = {}
    for side, ph in (("l", 0.0), ("r", math.pi)):
        a = p + ph
        hip = (24 * math.cos(a) + 4) * stride
        knee = 6 + 55 * max(0.0, -math.sin(a)) ** 1.3 * stride + 8 * max(0.0, math.sin(a)) * stride
        foot = 12 * math.cos(a) - 14 * max(0.0, -math.cos(a + 0.6)) * stride
        legs = _merge(legs, _leg(side, hip, knee, foot))
    spec = _merge(legs, _spine(fwd=4, twist=-5 * math.cos(p)), {"head": [("fwd", -4)]},
                  {"pelvis": [("ax", (0, 0, 1), 5 * math.cos(p))], "_loc": (0, 0, -bob * math.cos(2 * p) - 0.015)})
    if arms:
        spec = _merge(spec, _arm("l", swing=-17 * math.cos(p), elbow=14 + 8 * max(0, -math.cos(p))),
                      _arm("r", swing=17 * math.cos(p), elbow=14 + 8 * max(0, math.cos(p))))
    return spec


def carry_front_pose(t):
    s = walk_pose(t, arms=False, stride=0.8)
    s = _merge(s, _spine(fwd=-6), _arm("l", swing=38, elbow=78, add=ADD - 8), _arm("r", swing=38, elbow=78, add=ADD - 8))
    return s


def carry_shoulder_pose(t):
    p = 2 * math.pi * t
    s = walk_pose(t, arms=False, stride=0.85)
    s = _merge(s, _arm("l", swing=-14 * math.cos(p), elbow=16),
               _arm("r", add=ADD, swing=25, lift_out=62, elbow=125),
               {"neck_01": [("ax", (0, 1, 0), 8)]}, _spine(side=-3))
    return s


def push_pose(t):
    s = walk_pose(t, arms=False, stride=0.75)
    s = _merge(s, _spine(fwd=22), _arm("l", swing=22, elbow=18, add=ADD - 10), _arm("r", swing=22, elbow=18, add=ADD - 10),
               {"head": [("fwd", -15)]})
    return s


def hammer_pose(t):
    # 0 raised -> 0.45 strike -> 0.55 rebound -> 1 raised
    if t < 0.45:
        k = (t / 0.45) ** 2.2
    elif t < 0.55:
        k = 1.0 - (t - 0.45) / 0.1 * 0.15
    else:
        k = 0.85 * (1 - (t - 0.55) / 0.45)
    swing = 115 - 80 * k
    elbow = 105 - 70 * k
    return _merge(_spine(fwd=24 + 4 * k), {"head": [("fwd", 18)]},
                  _leg("l", 14, 18, 4), _leg("r", -4, 10, -2),
                  _arm("l", swing=55, elbow=55, add=ADD - 12),
                  _arm("r", swing=swing, elbow=elbow, add=ADD - 15),
                  {"_loc": (0, 0, -0.04)})


def dig_pose(t):
    p = 2 * math.pi * t
    # bend & scoop (0..0.5), lift & toss (0.5..1)
    bend = 30 + 20 * math.sin(p)
    return _merge(_spine(fwd=bend, twist=12 * math.sin(p + 1.2)), {"head": [("fwd", -bend * 0.3)]},
                  _leg("l", 25 + 10 * math.sin(p), 35 + 15 * math.sin(p), 6), _leg("r", -8, 12, -4),
                  _arm("l", swing=45 + 25 * math.sin(p), elbow=35, add=ADD - 15),
                  _arm("r", swing=20 + 30 * math.sin(p), elbow=55, add=ADD - 5),
                  {"_loc": (0, 0, -0.06 - 0.05 * max(0, math.sin(p)))})


def haul_pose(t):
    p = 2 * math.pi * t
    lean = -14 + 6 * math.sin(p)
    return _merge(_spine(fwd=lean), {"head": [("fwd", 8)]},
                  _leg("l", 30, 30, 8), _leg("r", -12, 8, -4),
                  _arm("l", swing=75 - 25 * max(0, math.sin(p)), elbow=25 + 20 * max(0, math.sin(p)), add=ADD - 5),
                  _arm("r", swing=75 - 25 * max(0, -math.sin(p)), elbow=25 + 20 * max(0, -math.sin(p)), add=ADD - 5),
                  {"_loc": (0, 0.05, -0.08)})


def pick_pose(t):
    if t < 0.5:
        k = math.sin(t / 0.5 * math.pi / 2)        # raise
        swing, bend = 40 + 120 * k, 10
    elif t < 0.65:
        k = (t - 0.5) / 0.15
        swing, bend = 160 - 135 * k, 10 + 30 * k  # strike
    else:
        k = (t - 0.65) / 0.35
        swing, bend = 25 + 15 * k, 40 - 30 * k
    return _merge(_spine(fwd=bend), {"head": [("fwd", 10)]}, _leg("l", 20, 22, 5), _leg("r", -8, 10, -3),
                  _arm("l", swing=swing, elbow=30, add=ADD - 30), _arm("r", swing=swing, elbow=30, add=ADD - 30),
                  {"_loc": (0, 0, -0.04)})


def lift_pose(t):
    # crouch & grip (0-0.3), rise (0.3-0.55), step/place (0.55-0.8), return (0.8-1)
    if t < 0.3:
        k = math.sin(t / 0.3 * math.pi / 2)
    elif t < 0.55:
        k = 1 - (t - 0.3) / 0.25 * 0.85
    elif t < 0.8:
        k = 0.15 + 0.4 * math.sin((t - 0.55) / 0.25 * math.pi)
    else:
        k = 0.15 * (1 - (t - 0.8) / 0.2)
    return _merge(_spine(fwd=10 + 35 * k), {"head": [("fwd", -10 * k)]},
                  _leg("l", 15 + 60 * k, 20 + 95 * k, 10 + 15 * k), _leg("r", 10 + 55 * k, 15 + 90 * k, 8 + 12 * k),
                  _arm("l", swing=20 + 45 * k, elbow=30 + 20 * k, add=ADD - 12),
                  _arm("r", swing=20 + 45 * k, elbow=30 + 20 * k, add=ADD - 12),
                  {"_loc": (0, 0.04 * k, -0.42 * k)})


def idle_pose(t):
    p = 2 * math.pi * t
    return _merge(_spine(fwd=2 + 1.5 * math.sin(p), twist=3 * math.sin(p * 0.5)),
                  {"head": [("fwd", 3 * math.sin(p)), ("ax", (0, 0, 1), 10 * math.sin(p * 0.5 + 1))]},
                  _leg("l", 2, 3, 0, out=3), _leg("r", -1, 2, 0, out=3),
                  _arm("l", swing=4, elbow=12), _arm("r", swing=4, elbow=12))


def survey_pose(t):
    """Master mason holding a measuring rod / pointing at the plan."""
    p = 2 * math.pi * t
    return _merge(_spine(fwd=4, twist=12 * math.sin(p * 0.5)), {"head": [("fwd", 8 + 6 * math.sin(p))]},
                  _leg("l", 6, 6, 1), _leg("r", -3, 3, 0),
                  _arm("l", swing=30, elbow=75, add=ADD - 10),
                  _arm("r", swing=55 + 25 * max(0, math.sin(p)), elbow=15, add=ADD - 20))


def tread_pose(t):
    s = walk_pose(t, arms=False, stride=0.7, bob=0.015)
    return _merge(s, _spine(fwd=12), _arm("l", swing=70, elbow=35, add=ADD - 15), _arm("r", swing=70, elbow=35, add=ADD - 15))


CYCLES = {
    "walk": (walk_pose, 32), "carry_front": (carry_front_pose, 32), "carry_shoulder": (carry_shoulder_pose, 32),
    "push": (push_pose, 32), "tread": (tread_pose, 36), "hammer": (hammer_pose, 20), "dig": (dig_pose, 40),
    "haul": (haul_pose, 36), "pick": (pick_pose, 30), "lift": (lift_pose, 64), "idle": (idle_pose, 96),
    "survey": (survey_pose, 96),
}


def _reset(arm):
    for pb in arm.pose.bones:
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.location = (0, 0, 0)


def build_actions(template_arm, step=2):
    """Bake every cycle into an Action (on the template armature's slot)."""
    acts = {}
    for name, (fn, n) in CYCLES.items():
        _reset(template_arm)
        if template_arm.animation_data:
            template_arm.animation_data_clear()
        for f in range(0, n + 1, step):
            spec = fn((f % n) / n)
            _reset(template_arm)
            apply_pose(template_arm, spec)
            for bn in ALL_BONES:
                pb = template_arm.pose.bones[bn]
                pb.keyframe_insert("rotation_quaternion", frame=f + 1, group=bn)
                if bn == "pelvis":
                    pb.keyframe_insert("location", frame=f + 1, group=bn)
        act = template_arm.animation_data.action
        act.name = "A_" + name
        act.use_fake_user = True
        act["cycle_len"] = n
        util.make_cyclic(template_arm)
        acts[name] = act
        template_arm.animation_data_clear()
    _reset(template_arm)
    return acts


def assign_cycle(arm, act, start=1, offset=0.0, speed=1.0, end=None):
    """Play a cyclic action on an armature via an NLA strip (offset in frames)."""
    ad = arm.animation_data or arm.animation_data_create()
    tr = ad.nla_tracks.new()
    tr.name = act.name
    n = act["cycle_len"]
    st = tr.strips.new(act.name, int(start), act)
    try:
        st.action_slot = act.slots[0]
    except Exception:
        pass
    st.action_frame_start = 1 + (offset % n)
    st.action_frame_end = 1 + (offset % n) + n
    st.scale = 1.0 / speed
    total = (end or 6000) - start
    st.repeat = max(1.0, total / (n / speed))
    st.extrapolation = 'HOLD'
    st.blend_type = 'REPLACE'
    return st


def follow_path(ob, pts, speed, start_frame, *, fps=24, z_fn=None, step=4, loop=False, turn_ahead=0.8,
                end_frame=None, pause_ends=0):
    """Key location/yaw so the object walks along a polyline at `speed` m/s.

    loop: walk back and forth until end_frame (ping-pong) with pause_ends
    frames standing at each end. Characters face -Y in rest, so yaw is
    atan2(dir) + 90deg.
    """
    import numpy as np
    P = [Vector((p[0], p[1], 0)) for p in pts]
    seg = [(P[i + 1] - P[i]).length for i in range(len(P) - 1)]
    total = sum(seg)
    dur = total / speed * fps

    def at(s):
        s = max(0.0, min(total, s))
        acc = 0.0
        for i, l in enumerate(seg):
            if acc + l >= s or i == len(seg) - 1:
                f = (s - acc) / max(l, 1e-6)
                p = P[i].lerp(P[i + 1], f)
                d = (P[i + 1] - P[i]).normalized()
                return p, d
            acc += l
        return P[-1], (P[-1] - P[-2]).normalized()

    end_frame = end_frame or int(start_frame + dur)
    f = start_frame
    direction = 1
    s = 0.0
    prev_yaw = None
    while f <= end_frame:
        p, d = at(s)
        if direction < 0:
            d = -d
        yaw = math.atan2(d.y, d.x) + math.pi / 2
        if prev_yaw is not None:
            while yaw - prev_yaw > math.pi:
                yaw -= 2 * math.pi
            while yaw - prev_yaw < -math.pi:
                yaw += 2 * math.pi
        prev_yaw = yaw
        z = z_fn(p.x, p.y) if z_fn else 0.0
        ob.location = (p.x, p.y, z)
        ob.rotation_euler = (0, 0, yaw)
        ob.keyframe_insert("location", frame=f)
        ob.keyframe_insert("rotation_euler", frame=f)
        s += direction * speed * step / fps
        if s >= total or s <= 0:
            if not loop:
                break
            s = min(max(s, 0.0), total)
            if pause_ends:
                p, _ = at(s)
                ob.location = (p.x, p.y, z_fn(p.x, p.y) if z_fn else 0)
                ob.keyframe_insert("location", frame=f + pause_ends)
                ob.rotation_euler = (0, 0, yaw)
                ob.keyframe_insert("rotation_euler", frame=f + pause_ends)
                f += pause_ends
            direction *= -1
        f += step
    util.set_interp(ob, 'LINEAR')
    return dur
