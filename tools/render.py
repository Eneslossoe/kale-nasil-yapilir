"""Render a built film .blend.

Stills (one frame per shot, for review):
    python tools/render.py stills --fmt long [--quality preview] [--shots s1a,s2b] [--at 0.5]
Frames (image sequence per shot, resumable — existing PNGs are skipped):
    python tools/render.py frames --fmt long --worker 0 --workers 2 [--quality final]

Output: build/<project>/frames/<fmt>/<sid>/####.png and .../stills/<fmt>/<sid>.png
Each shot's camera comes from edit.json; reels shots render only their
reels_range, every reels_step frames (the editor retimes them).
"""
import argparse, json, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import bpy
from hcs import render as R


def args():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["stills", "frames"])
    ap.add_argument("--project", default="medieval_castle")
    ap.add_argument("--fmt", default="long", choices=["long", "reels", "long_hd", "reels_hd"])
    ap.add_argument("--quality", default="final")
    ap.add_argument("--shots", default="")
    ap.add_argument("--at", default="0.5", help="stills: comma list of fractions within the shot")
    ap.add_argument("--worker", type=int, default=0)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--shadow", type=float, default=0.5)
    ap.add_argument("--samples", type=int, default=0)
    ap.add_argument("--max", type=int, default=0, help="render at most N frames then exit (3 = more remain)")
    ap.add_argument("--stride", type=int, default=1, help="frames mode: only frames with f %% stride == phase")
    ap.add_argument("--phase", type=int, default=0)
    ap.add_argument("--persistent", type=int, default=1, help="keep render data between frames (~10%% faster)")
    return ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:])


def shot_frames(s, fmt):
    if fmt.startswith("reels"):
        if not s["cams"].get("reels"):
            return []
        a, b = s["reels_range"]
        return list(range(a, b + 1, s.get("reels_step", 1)))
    return list(range(s["f0"], s["f1"] + 1))


def main():
    a = args()
    build = os.path.join(ROOT, "build", a.project)
    edit = json.load(open(os.path.join(build, "edit.json")))
    bpy.ops.wm.open_mainfile(filepath=os.path.join(build, "castle.blend" if a.project == "medieval_castle" else "film.blend"))
    sc = bpy.context.scene
    exposure_keys = sc.animation_data  # keep keyed exposure; setup() resets static value only
    R.setup(sc, a.fmt, a.quality)
    sc.eevee.shadow_resolution_scale = a.shadow
    if a.samples:
        sc.eevee.taa_render_samples = a.samples
    sc.render.use_persistent_data = bool(a.persistent)
    kind = "reels" if a.fmt.startswith("reels") else "long"
    want = set(x for x in a.shots.split(",") if x)
    shots = [s for s in edit["shots"] if (not want or s["sid"] in want) and s["cams"].get(kind)]
    jobs = []
    if kind == "reels" and a.mode == "frames":
        re_ = json.load(open(os.path.join(build, "reels_edit.json")))
        seen = set()
        for g in re_["segments"]:
            if want and g["sid"] not in want:
                continue
            cam = bpy.data.objects[g["cam"]]
            for f in g["frames"]:
                if (g["sid"], f) not in seen:
                    seen.add((g["sid"], f))
                    jobs.append((cam, f, os.path.join(build, "frames", a.fmt, g["sid"], f"{f:05d}.png")))
        shots = []
    for s in shots:
        cam = bpy.data.objects[s["cams"][kind]]
        if a.mode == "stills":
            fr = shot_frames(s, a.fmt)
            for t in [float(x) for x in a.at.split(",")]:
                f = fr[min(len(fr) - 1, int(t * (len(fr) - 1)))]
                jobs.append((cam, f, os.path.join(build, "stills", a.fmt, f"{s['sid']}_{int(t*100):02d}.png")))
        else:
            for f in shot_frames(s, a.fmt):
                jobs.append((cam, f, os.path.join(build, "frames", a.fmt, s["sid"], f"{f:05d}.png")))
    if a.mode == "frames":
        # optional progressive pass (e.g. --stride 2 --phase 0 renders even frames first)
        jobs = [j for j in jobs if j[1] % a.stride == a.phase]
        # interleaved split: balanced however the missing frames are distributed, and
        # stable across the chunked restarts of tools/render_all.sh
        jobs = jobs[a.worker::a.workers]
    todo = [j for j in jobs if not os.path.exists(j[2])]
    print(f"{len(jobs)} jobs, {len(todo)} to render", flush=True)
    more = False
    if a.max and len(todo) > a.max:
        todo, more = todo[:a.max], True
    t0 = time.time()
    for i, (cam, f, out) in enumerate(todo):
        os.makedirs(os.path.dirname(out), exist_ok=True)
        sc.camera = cam
        sc.frame_set(f)
        sc.render.filepath = out + ".tmp.png"
        bpy.ops.render.render(write_still=True)
        os.replace(out + ".tmp.png", out)
        if i % 10 == 0 or a.mode == "stills":
            el = time.time() - t0
            print(f"[{i + 1}/{len(todo)}] {os.path.relpath(out, build)}  {el / (i + 1):.1f}s/frame", flush=True)
    if more:
        sys.exit(3)


if __name__ == "__main__":
    main()
