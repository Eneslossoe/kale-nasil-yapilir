"""Crowd manager: spawns worker copies, gives them activities and tools,
and keys their visibility to frame windows (so each scene only pays for the
people it shows).
"""
import math
import bpy
import numpy as np
from mathutils import Matrix, Vector
from . import util, humans, anim, props

# tool attachment presets: bone, offset in armature rest space relative to bone tail, euler
TOOL_RIG = {
    "hammer": ("hand_r", (0.0, -0.04, -0.02), (math.radians(90), 0, 0)),
    "pick": ("hand_r", (0.0, -0.03, -0.02), (math.radians(90), 0, 0)),
    "shovel": ("hand_r", (0.0, -0.02, -0.05), (math.radians(20), 0, 0)),
    "rod": ("hand_r", (0.0, -0.02, -0.03), (math.radians(80), 0, 0)),
    "stone_carry": ("spine_03", (-0.17, 0.0, 0.28), (0, 0, 0)),
    "basket": ("spine_03", (0.0, -0.32, -0.05), (0, 0, 0)),
    "beam_carry": ("spine_03", (-0.17, 0.0, 0.26), (0, 0, 0)),
}


class Crowd:
    def __init__(self, col, hero_variants=("mason", "master")):
        self.col = col
        # build templates in a visible collection (armature edit mode needs the
        # view layer), then exclude it from rendering
        self.src_col = util.collection("HCS_WorkerSrc")
        self.templates = {}
        for v in humans.VARIANTS:
            lod = 0 if v["name"] in hero_variants else 1
            arm, mesh = humans.build_worker(v, self.src_col, lod=lod)
            self.templates[v["name"]] = (arm, mesh)
        first = self.templates["labourer_a"][0]
        self.actions = anim.build_actions(first)
        util.hidden_collection("HCS_WorkerSrc")
        self.count = 0
        self.tool_src = {}
        self.items = []
        self.z_fn = None        # ground height function (x, y) -> z

    def _tool(self, kind):
        if kind not in self.tool_src:
            self.tool_src[kind] = props.tool(kind, self.src_col)
        src = self.tool_src[kind]
        ob = src.copy()
        self.col.objects.link(ob)
        return ob

    def spawn(self, variant):
        arm, mesh = self.templates[variant]
        self.count += 1
        name = f"P{self.count:03d}_{variant}"
        a2 = arm.copy()
        a2.name = name + "_rig"
        a2.animation_data_clear() if a2.animation_data else None
        self.col.objects.link(a2)
        m2 = mesh.copy()
        m2.name = name
        m2.parent = a2
        m2.modifiers["Armature"].object = a2
        self.col.objects.link(m2)
        kids = [m2]
        for ch in arm.children:
            if ch is mesh:
                continue
            c2 = ch.copy()
            c2.parent = a2
            self.col.objects.link(c2)
            kids.append(c2)
        a2.location = (0, 0, 0)
        a2.rotation_euler = (0, 0, 0)
        return a2, kids

    def attach(self, arm, kind):
        bone, off, rot = TOOL_RIG[kind]
        ob = self._tool(kind)
        bpy.context.view_layer.update()
        b = arm.data.bones[bone]
        tail_world = arm.matrix_world @ b.matrix_local @ Matrix.Translation((0, b.length, 0))
        ob.parent = arm
        ob.parent_type = 'BONE'
        ob.parent_bone = bone
        ob.matrix_parent_inverse = tail_world.inverted()
        if bone.startswith("hand"):
            ref = arm.matrix_world @ b.tail_local
        else:
            ref = arm.matrix_world @ b.head_local
        ob.matrix_basis = Matrix.Translation(ref + Vector(off)) @ Matrix.LocRotScale(None, __import__("mathutils").Euler(rot).to_quaternion(), None)
        return ob

    def _visible(self, objs, f0, f1):
        for ob in objs:
            ob.hide_render = True
            ob.keyframe_insert("hide_render", frame=max(0, f0 - 1))
            ob.hide_render = False
            ob.keyframe_insert("hide_render", frame=f0)
            ob.hide_render = True
            ob.keyframe_insert("hide_render", frame=f1 + 1)
            util.set_interp(ob, 'CONSTANT', data_path="hide_render")
            ob.hide_viewport = False

    def work(self, variant, cycle, pos, yaw_deg, f0, f1, *, tool=None, offset=None, speed=1.0, z=None, rng=None):
        arm, kids = self.spawn(variant)
        if z is None:
            z = self.z_fn(pos[0], pos[1]) if self.z_fn else 0.0
        arm.location = (pos[0], pos[1], z)
        arm.rotation_euler = (0, 0, math.radians(yaw_deg))
        tools = [self.attach(arm, tool)] if tool else []
        rng = rng or np.random.default_rng(self.count)
        off = offset if offset is not None else float(rng.uniform(0, 60))
        anim.assign_cycle(arm, self.actions[cycle], start=f0 - 200, offset=off, speed=speed, end=f1 + 10)
        self._visible(kids + tools, f0, f1)
        self.items.append(dict(arm=arm.name, cycle=cycle, f0=f0, f1=f1))
        return arm

    def walk(self, variant, cycle, path, f0, f1, *, speed=1.05, tool=None, z_fn=None, loop=True, pause=24,
             start_s=None):
        arm, kids = self.spawn(variant)
        tools = [self.attach(arm, tool)] if tool else []
        n = self.actions[cycle]["cycle_len"]
        # stride ~1.4 m per 32-frame cycle at speed 1.05 m/s
        anim.assign_cycle(arm, self.actions[cycle], start=f0 - 200, offset=float(self.count * 7 % n),
                          speed=speed / 1.05, end=f1 + 10)
        anim.follow_path(arm, path, speed, f0 - 2, z_fn=z_fn or self.z_fn, loop=loop, end_frame=f1 + 2,
                         pause_ends=pause)
        self._visible(kids + tools, f0, f1)
        self.items.append(dict(arm=arm.name, cycle=cycle, f0=f0, f1=f1, path=True))
        return arm
