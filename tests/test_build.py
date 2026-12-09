"""Smoke test: one wall + one tower with scaffolding, rendered at 3 progress states."""
import sys, os, time, math
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bpy
from hcs import util, render, world, materials as M, masonry, build, timeline

OUT = sys.argv[-1] if len(sys.argv) > 1 and sys.argv[-1].endswith("/") else "/tmp/hcs_test/"
os.makedirs(OUT, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
render.setup(sc, "long", "preview")
root = util.collection("HCS")
ctrl = timeline.controller(root)
world.build_world(ctrl)
world.build_sun(ctrl, root)
ctrl["sun_el"] = 28.0; ctrl["sun_az"] = 250.0; ctrl["sun_pow"] = 3.0; ctrl["sky_pow"] = 0.18; ctrl["cloud"] = 0.5; sc.view_settings.exposure = -0.7
mats = M.library()
inst = build.make_instance_parts(mats)

t0 = time.time()
lay = masonry.Layout("test", seed=1)
masonry.wall(lay, (-14, 0), (6, 0), 2.4, 0.0, 9.0, slits=[(5, 3, 4.2), (12, 3, 4.2)])
masonry.round_tower(lay, (10.5, 0.5), 4.8, 2.4, 0.0, 13.0)
scaf = masonry.Layout("scaf", seed=2)
masonry.putlog_scaffold(scaf, (-14, 0), (6, 0), 1.2, 11.0, lay)
masonry.ring_scaffold(scaf, (10.5, 0.5), 5.0, 14.0, lay)
lay.extend(scaf)
print("blocks", len(lay), "layout s", time.time() - t0)
ob = build.structure("Test_Wall", lay, root, inst)

bpy.ops.mesh.primitive_plane_add(size=400)
g = bpy.context.active_object
g.data.materials.append(mats["terrain"])

cam_d = bpy.data.cameras.new("Cam"); cam_d.lens = 35
cam = bpy.data.objects.new("Cam", cam_d); root.objects.link(cam); sc.camera = cam
cam.location = (-24, -26, 4)
cam.rotation_euler = util.look_at_euler(cam.location, (2, 0, 5))
cam_d.dof.use_dof = True; cam_d.dof.focus_distance = 30; cam_d.dof.aperture_fstop = 8

for i, p in enumerate((0.3, 0.65)):
    build.set_progress(ob, p)
    build.set_progress(ob, 0.0 if p < 1 else 0.0, socket="Strike")
    sc.render.filepath = f"{OUT}build_{i}.png"
    t = time.time()
    bpy.ops.render.render(write_still=True)
    print("render", i, time.time() - t)
build.set_progress(ob, 1.0, socket="Strike")
sc.render.filepath = f"{OUT}build_3.png"
bpy.ops.render.render(write_still=True)
bpy.ops.wm.save_as_mainfile(filepath=f"{OUT}test_build.blend")
