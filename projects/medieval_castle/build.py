"""Assemble the whole film into one .blend.

    python projects/medieval_castle/build.py [--out build/medieval_castle/castle.blend]

Requires build/medieval_castle/audio/timings.json (tools/tts.py) for scene
lengths; falls back to fixed lengths if missing.
"""
import json, math, os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT); sys.path.insert(0, HERE)
import bpy
from hcs import util, render, world, materials as M, build as BLD, timeline as TL, crowd as CR, props as P
import castle as C
import env as E
import scenes as S

BUILD = os.path.join(ROOT, "build", "medieval_castle")


def step_expr(t0, t1):
    """1 between t0 and t1 (in T), ~0 outside — simple-expression safe."""
    return f"max(0.001, min(1, max(0, (T - {t0}) * 50)) * min(1, max(0, ({t1} - T) * 50)))"


def vis_by_T(ob, ctrl, t0, t1=1e6):
    for i in range(3):
        util.add_driver(ob, "scale", step_expr(t0, t1), [("T", ctrl, '["T"]')], index=i)


def make_cranes(col, ctrl):
    cr = {}
    spec = {
        "N": ((6.0, C.CY), math.radians(180), "wall_N", (9.5, 34.0)),
        "E": ((C.CX, -5.0), math.radians(90), "wall_E", (9.0, 33.5)),
        "G": ((11.0, -37.0), math.radians(180), None, (33.0, 47.5)),
    }
    for k, (xy, yaw, wall, vis) in spec.items():
        c = P.treadwheel_crane(f"Crane_{k}", col)
        r = c["root"]
        r.location = (xy[0], xy[1], 0.0 if wall else E.zf(*xy))
        r.rotation_euler = (0, 0, yaw)
        if wall:
            expr, H = C.wall_height_expr(wall)
            util.add_driver(r, "location", f"min({H:.2f}, {expr.split(' * ')[0]} * {H:.2f})",
                            [("T", ctrl, '["T"]')], index=2)
        vis_by_T(r, ctrl, *vis)
        cr[k] = c
    return cr


def gate_furniture(col, ctrl):
    ce = P.centering("Gate_Centering", col, r=C.PASS_W / 2, depth=C.GATE_DEPTH - 0.6)
    ce.location = (0, C.GATE_TY, C.PASS_SPRING)
    vis_by_T(ce, ctrl, 36.0, 41.5)
    pc = P.portcullis("Portcullis", col, w=C.PASS_W - 0.1, h=C.PASS_SPRING + 0.6)
    pc.location = (0, C.GATE_TY - 2.2, 2.4)          # raised into its slot
    vis_by_T(pc, ctrl, 47.0)
    dr = P.gate_doors("GateDoors", col, w=C.PASS_W - 0.1, h=C.PASS_SPRING + 1.2)
    dr.location = (0, C.GATE_TY + 2.0, 0.0)
    dr.scale = (1, 1, 1)
    vis_by_T(dr, ctrl, 47.5)
    # banners & pennants
    flags = []
    for i, (x, y) in enumerate(C.corners() + [(-C.GATE_TX, C.GATE_TY), (C.GATE_TX, C.GATE_TY)]):
        top = (C.TOWER_H if i < 4 else C.GATE_TH) + 0.1
        pole, fl = P.pennant(f"Pennant_{i}", col, color="banner" if i % 2 == 0 else "banner_gold", pole_h=4.0)
        pole.location = (x, y, top)
        pole.rotation_euler = (0, 0, math.radians(20 + 10 * i))
        vis_by_T(pole, ctrl, 57.5 + 0.3 * i)
        flags.append(pole)
    for i, x in enumerate((-2.6, 2.6)):
        pole, cl = P.banner(f"GateBanner_{i}", col, color="banner", pole_h=0.3, w=1.4, h=3.2)
        pole.location = (x - 0.7, C.GATE_TY - C.GATE_DEPTH / 2 - 0.12, C.GATE_H - 0.6)
        vis_by_T(pole, ctrl, 58.5)
    return dict(centering=ce, portcullis=pc, doors=dr)


def main():
    out = os.path.join(BUILD, "castle.blend")
    if "--out" in sys.argv:
        out = sys.argv[sys.argv.index("--out") + 1]
    os.makedirs(BUILD, exist_ok=True)
    t0 = time.time()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    render.setup(sc, "long", "final")
    c_world = util.collection("00_World")
    c_env = util.collection("10_Environment")
    c_castle = util.collection("20_Castle")
    c_site = util.collection("30_Site")
    c_people = util.collection("40_People")
    c_cams = util.collection("50_Cameras")
    ctrl = TL.controller(c_world)
    world.build_world(ctrl)
    world.build_sun(ctrl, c_world)
    M.fog_group()
    M.fog_set(1, color=(0.62, 0.70, 0.82), start=70.0, scale=650.0, maxf=0.75, bright=1.0)
    mats = M.library()
    inst = BLD.make_instance_parts(mats)
    print("environment..."); envd = E.build(c_env, mats)
    site = E.camp(c_site)
    print("castle..."); objs = C.build_castle(c_castle, inst, ctrl)
    cranes = make_cranes(c_site, ctrl)
    gate_furniture(c_site, ctrl)
    print("people...")
    crowd = CR.Crowd(c_people)
    crowd.z_fn = E.zf
    tpath = os.path.join(BUILD, "audio", "timings.json")
    timings = json.load(open(tpath)) if os.path.exists(tpath) else \
        {"long": [{"scene": s, "dur": d, "cues": []} for s, d in zip("s1 s2 s3 s4 s5 s6 s7".split(), (16, 18, 18, 26, 22, 24, 18))]}
    lens = S.scene_lengths(timings)
    ctx = S.Ctx(c_cams, ctrl, crowd, objs, envd, site, cranes)
    f = 1
    starts = {}
    for (sid, fn), (_, L) in zip(S.SCENES, lens):
        print(f"  scene {sid}: frames {f}-{f + L - 1}")
        starts[sid] = (f, L)
        fn(ctx, f, L)
        f += L
    sc.frame_start, sc.frame_end = 1, f - 1
    # T and light curves: hold flat after last key
    for fc in util.fcurves_of(ctrl):
        fc.extrapolation = 'CONSTANT'
    edit = dict(fps=24, frame_end=f - 1, scenes=starts, shots=[], people=len(crowd.items))
    for s in TL.SHOTS:
        edit["shots"].append(dict(sid=s.sid, scene=s.scene_id, f0=s.f0, f1=s.f1,
                                  cams={k: (v.name if v else None) for k, v in s.cams.items()},
                                  reels_range=getattr(s, "reels_range", None), reels_step=getattr(s, "reels_step", 1),
                                  label=s.label))
    json.dump(edit, open(os.path.join(BUILD, "edit.json"), "w"), indent=1, ensure_ascii=False)
    sc.camera = TL.SHOTS[0].cams["long"]
    bpy.ops.wm.save_as_mainfile(filepath=out, compress=False)
    print(f"saved {out} — {len(TL.SHOTS)} shots, {len(crowd.items)} people, frames 1-{f - 1}, {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
