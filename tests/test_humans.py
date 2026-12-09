"""Build every worker variant, bake action cycles, render a line-up."""
import sys, os, time, math
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bpy
from hcs import util, render, world, materials as M, humans, anim, timeline

OUT = sys.argv[-1] if sys.argv[-1].endswith("/") else "/tmp/hcs_test/"
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
render.setup(sc, "long", "preview")
sc.view_settings.exposure = -0.7
root = util.collection("HCS")
ctrl = timeline.controller(root)
world.build_world(ctrl); world.build_sun(ctrl, root)
ctrl["sun_el"] = 35.0; ctrl["sun_az"] = 200.0; ctrl["sun_pow"] = 3.0; ctrl["sky_pow"] = 0.2
mats = M.library()
bpy.ops.mesh.primitive_plane_add(size=60); bpy.context.active_object.data.materials.append(mats["soil"])
t = time.time()
rigs = []
for i, v in enumerate(humans.VARIANTS):
    arm, mesh = humans.build_worker(v, root, lod=1 if i else 0)
    arm.location = (i * 1.1 - 3.3, 0, 0)
    rigs.append(arm)
    print(v["name"], len(mesh.data.vertices), "verts")
print("build s", time.time() - t)
acts = anim.build_actions(rigs[0])
print("actions", list(acts))
cyc = ["hammer", "walk", "carry_shoulder", "dig", "haul", "pick", "survey"]
for arm, c in zip(rigs, cyc):
    anim.assign_cycle(arm, acts[c], start=1)
cd = bpy.data.cameras.new("Cam"); cd.lens = 50
cam = bpy.data.objects.new("Cam", cd); root.objects.link(cam); sc.camera = cam
cam.location = (0, -9.5, 1.6); cam.rotation_euler = util.look_at_euler(cam.location, (0, 0, 0.95))
for f in (1, 8):
    sc.frame_set(f)
    sc.render.filepath = f"{OUT}humans_{f}.png"
    bpy.ops.render.render(write_still=True)
cam.location = (6.5, -5.5, 1.4); cam.rotation_euler = util.look_at_euler(cam.location, (0, 0, 0.9))
sc.frame_set(4); sc.render.filepath = f"{OUT}humans_close.png"; bpy.ops.render.render(write_still=True)
bpy.ops.wm.save_as_mainfile(filepath=f"{OUT}humans.blend")
