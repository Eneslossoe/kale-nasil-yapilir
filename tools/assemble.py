"""Edit + encode the final videos with ffmpeg.

    python tools/assemble.py plan   # reels_edit.json (which frames the reel needs) — run before rendering reels
    python tools/assemble.py long   # -> build/<project>/out/<project>_long_16x9.mp4 (+ .srt)
    python tools/assemble.py long --fill  # frames still missing after a progressive (--stride 2)
                                          # render pass are motion-interpolated -> *_long_16x9_interp.mp4
    python tools/assemble.py fill [--shots s3b,s3c]  # pre-compute those fills while rendering
    python tools/assemble.py reels  # -> build/<project>/out/<project>_reels_9x16.mp4

Long: scene-by-scene image sequences, 0.25 s dip-to-black between scenes,
lanczos upscale 720p->1080p + light sharpening, ASS overlays (title, scene
labels, end card), narration/music/ambience mix, YouTube SRT.
Reels: cuts follow the reels narration lines; burned-in captions.
"""
import argparse, importlib.util, json, os, shutil, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONTS = os.path.join(ROOT, "assets", "fonts")
FPS = 24
LOUD = "loudnorm=I=-14:TP=-1.5:LRA=11"     # YouTube / Instagram loudness target


def load(project, mod):
    spec = importlib.util.spec_from_file_location(mod, os.path.join(ROOT, "projects", project, mod + ".py"))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


def ts_ass(t):
    t = max(0.0, t); h = int(t // 3600); m = int(t % 3600 // 60); s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def ts_srt(t):
    ms = int(round(t * 1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def tr_upper(s):
    """Turkish-aware upper case (i -> İ, ı -> I). Cinzel is a capitals-only face,
    so lower-case Turkish i would otherwise render as a dotless capital."""
    return s.replace("i", "İ").replace("ı", "I").upper()


def wrap(text, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > width and cur:
            lines.append(cur); cur = w
        else:
            cur = (cur + " " + w).strip()
    lines.append(cur)
    return lines


def run(cmd):
    print(" ".join(cmd[:6]), "...", flush=True)
    subprocess.run(cmd, check=True)


# ------------------------------------------------------------------ reels plan
def plan(project):
    B = os.path.join(ROOT, "build", project)
    edit = json.load(open(os.path.join(B, "edit.json")))
    tim = json.load(open(os.path.join(B, "audio", "timings.json")))
    nar = load(project, "narration")
    shots = {s["sid"]: s for s in edit["shots"]}
    cues = tim["reels"]["cues"]
    NS = 0.3
    bounds = [0.0] + [NS + c["start"] - 0.15 for c in cues[1:]] + [NS + cues[-1]["end"] + 2.4]
    segs, t_acc_frames = [], 0
    for i, group in enumerate(nar.REELS_SHOTS):
        t0, t1 = bounds[i], bounds[i + 1]
        for j, sid in enumerate(group):
            a = t0 + (t1 - t0) * j / len(group); b = t0 + (t1 - t0) * (j + 1) / len(group)
            n = int(round(b * FPS)) - int(round(a * FPS))
            s = shots[sid]
            ra, rb = s["reels_range"]; st = s.get("reels_step", 1)
            lo, hi = s["f0"], s["f1"]
            if rb - ra + 1 < n * st:
                st = 1
            span = (n - 1) * st
            c = (ra + rb) / 2
            start = int(round(c - span / 2))
            start = max(lo, min(start, hi - span))
            frames = [min(hi, start + k * st) for k in range(n)]
            segs.append(dict(sid=sid, scene=s["scene"], cam=s["cams"]["reels"], t=round(a, 3), dur=round(n / FPS, 3),
                             frames=frames, step=st, cue=i))
            t_acc_frames += n
    out = dict(fps=FPS, duration=round(t_acc_frames / FPS, 3), narration_start=NS,
               finale_t=round(bounds[-2], 3), segments=segs,
               captions=[dict(text=c["text"], start=round(NS + c["start"], 3), end=round(NS + c["end"] + 0.1, 3)) for c in cues])
    json.dump(out, open(os.path.join(B, "reels_edit.json"), "w"), indent=1, ensure_ascii=False)
    print(f"reels: {len(segs)} segments, {t_acc_frames} frames ({out['duration']} s)")
    for s in segs:
        print(f"  {s['sid']:4s} t={s['t']:6.2f} dur={s['dur']:5.2f} frames {s['frames'][0]}-{s['frames'][-1]} step {s['step']}")


# ------------------------------------------------------------------ ASS
ASS_HEAD = """[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
{styles}

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def style(name, font, size, align, mv, outline=0, shadow=2, color="&H00FFFFFF", spacing=0, ml=60, mr=60, back="&H80000000",
          bold=0):
    return (f"Style: {name},{font},{size},{color},&H000000FF,&H00101010,{back},{bold},0,0,0,100,100,{spacing},0,1,"
            f"{outline},{shadow},{align},{ml},{mr},{mv},1")


def ev(t0, t1, st, text, layer=0):
    return f"Dialogue: {layer},{ts_ass(t0)},{ts_ass(t1)},{st},,0,0,0,,{text}"


def long_ass(project, edit, tim, path):
    nar = load(project, "narration")
    st = [style("Title", "Cinzel", 96, 5, 0, outline=0, shadow=3, spacing=6, bold=1),
          style("Sub", "Cinzel", 46, 5, 0, outline=0, shadow=2, spacing=2),
          style("Kicker", "Cinzel", 28, 1, 120, outline=0, shadow=2, spacing=5, ml=90, color="&H00B8D8E8"),
          style("Label", "Cinzel", 52, 1, 70, outline=0, shadow=3, spacing=2, ml=90, bold=1),
          style("Note", "Montserrat SemiBold", 24, 3, 40, outline=0, shadow=1, mr=50, color="&H00DDDDDD"),
          style("End", "Cinzel", 64, 5, 0, outline=0, shadow=3, spacing=2, bold=1)]
    L = [ASS_HEAD.format(w=1920, h=1080, styles="\n".join(st))]
    t1, t2 = nar.TITLE
    L.append(ev(0.6, 4.5, "Title", r"{\fad(700,600)\pos(960,470)}" + tr_upper(t1)))
    L.append(ev(1.1, 4.5, "Sub", r"{\fad(700,600)\pos(960,580)}" + tr_upper(t2)))
    L.append(ev(0.6, 8.0, "Note", r"{\fad(500,500)}Temsili 3D canlandırma"))
    for i, sc in enumerate(tim["long"]):
        f0, _ = edit["scenes"][sc["scene"]]
        t = (f0 - 1) / FPS + (4.8 if i == 0 else 0.45)
        L.append(ev(t, t + 3.6, "Kicker", r"{\fad(400,500)\an1\pos(92,948)}" + f"BÖLÜM {i + 1}"))
        L.append(ev(t + 0.1, t + 3.6, "Label", r"{\fad(400,500)\an1\pos(90,1010)}" + tr_upper(sc["title"])))
    end = edit["frame_end"] / FPS
    L.append(ev(end - 3.4, end - 0.3, "End", r"{\fad(600,500)\pos(960,540)}" + tr_upper(nar.END_CARD)))
    open(path, "w").write("\n".join(L) + "\n")


def reels_ass(project, re_, path):
    nar = load(project, "narration")
    st = [style("Hook", "Montserrat ExtraBold", 76, 8, 300, outline=7, shadow=0, color="&H00FFFFFF", ml=70, mr=70),
          style("Cap", "Montserrat ExtraBold", 62, 2, 560, outline=6, shadow=0, ml=80, mr=80),
          style("End", "Montserrat ExtraBold", 70, 5, 0, outline=7, shadow=0, ml=70, mr=70, color="&H0040D8FF")]
    L = [ASS_HEAD.format(w=1080, h=1920, styles="\n".join(st))]
    L.append(ev(0.0, 2.6, "Hook", r"{\fad(0,250)}" + nar.REELS_HOOK.replace("\n", r"\N")))
    for c in re_["captions"][1:]:
        L.append(ev(c["start"], c["end"], "Cap", r"{\fad(80,80)}" + r"\N".join(wrap(c["text"], 26))))
    d = re_["duration"]
    L.append(ev(max(d - 2.4, re_["captions"][-1]["end"] + 0.05), d, "End", r"{\fad(250,0)\pos(540,900)}" + nar.REELS_END.replace("\n", r"\N")))
    open(path, "w").write("\n".join(L) + "\n")


def srt(tim, edit, path):
    out, k = [], 1
    for i, sc in enumerate(tim["long"]):
        f0, _ = edit["scenes"][sc["scene"]]
        t0 = (f0 - 1) / FPS + 0.8 + (4.0 if i == 0 else 0.0)
        for c in sc["cues"]:
            out.append(f"{k}\n{ts_srt(t0 + c['start'])} --> {ts_srt(t0 + c['end'] + 0.2)}\n" + "\n".join(wrap(c["text"], 48)) + "\n")
            k += 1
    open(path, "w").write("\n".join(out))


# ------------------------------------------------------------------ encode
def link_seq(dst, frames):
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    os.makedirs(dst)
    for i, src in enumerate(frames):
        os.symlink(src, os.path.join(dst, f"{i:05d}.png"))


def fill_missing(B, shot):
    """Motion-interpolate the frames of a shot that a progressive render pass left out.

    Consecutive real frames with the same gap g > 1 (e.g. f, f+2, f+4 ... from a --stride 2
    pass, or f, f+4 ... from --stride 4) form a chain that ffmpeg minterpolate
    (motion-compensated, bidirectional) resamples from 24/g fps to 24 fps; the in-between
    outputs become the missing frames.  Tested against fully rendered frames at g=2:
    ~29-33 dB PSNR vs ~19-22 dB for plain frame blending.  Frames outside any chain
    (shot edges) repeat the nearest real frame.  Existing fills are reused.
    Returns ({frame: path}, n_interpolated, n_repeated)."""
    sid, f0, f1 = shot["sid"], shot["f0"], shot["f1"]
    real_dir = os.path.join(B, "frames", "long", sid)
    fill_dir = os.path.join(B, "frames", "long_fill", sid); os.makedirs(fill_dir, exist_ok=True)
    rp = lambda f: os.path.join(real_dir, f"{f:05d}.png")
    fp = lambda f, g: os.path.join(fill_dir, f"{f:05d}_g{g}.png")
    real = [f for f in range(f0, f1 + 1) if os.path.exists(rp(f))]
    if not real:
        sys.exit(f"shot {sid}: no rendered frames at all")
    chains = []                      # (gap, [real frames])
    for x, y in zip(real, real[1:]):
        g = y - x
        if g == 1:
            continue
        if chains and chains[-1][0] == g and chains[-1][1][-1] == x:
            chains[-1][1].append(y)
        else:
            chains.append((g, [x, y]))
    out, n_interp, n_dup = {}, 0, 0
    for g, ch in chains:
        targets = [(c + m, k * g + m) for k, c in enumerate(ch[:-1]) for m in range(1, g)]
        if not all(os.path.exists(fp(f, g)) for f, _ in targets):
            tmp = os.path.join(B, "seq", "fill_tmp"); link_seq(tmp, [rp(f) for f in ch] + [rp(ch[-1])] * 2)
            res = os.path.join(B, "seq", "fill_out")
            if os.path.isdir(res):
                shutil.rmtree(res)
            os.makedirs(res)
            run(["nice", "-n", "10", "ffmpeg", "-y", "-loglevel", "error", "-framerate", f"{FPS / g:g}",
                 "-i", os.path.join(tmp, "%05d.png"),
                 "-vf", f"minterpolate=fps={FPS}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1:scd=none",
                 "-start_number", "0", os.path.join(res, "%05d.png")])
            for f, j in targets:
                src = os.path.join(res, f"{j:05d}.png")
                if os.path.exists(src):
                    shutil.move(src, fp(f, g))
        for f, _ in targets:
            if os.path.exists(fp(f, g)):
                out[f] = fp(f, g); n_interp += 1
    have = set(real)
    for f in range(f0, f1 + 1):
        if f not in have and f not in out:
            near = min(real, key=lambda r: (abs(r - f), r))
            out[f] = rp(near); n_dup += 1
    return out, n_interp, n_dup


def encode_long(project, fill=False):
    B = os.path.join(ROOT, "build", project)
    edit = json.load(open(os.path.join(B, "edit.json")))
    tim = json.load(open(os.path.join(B, "audio", "timings.json")))
    out = os.path.join(B, "out"); os.makedirs(out, exist_ok=True)
    frames, missing, n_interp, n_dup = [], 0, 0, 0
    for s in edit["shots"]:
        sub = {}
        if fill and any(not os.path.exists(os.path.join(B, "frames", "long", s["sid"], f"{f:05d}.png"))
                        for f in range(s["f0"], s["f1"] + 1)):
            sub, a, b = fill_missing(B, s); n_interp += a; n_dup += b
        for f in range(s["f0"], s["f1"] + 1):
            p = os.path.join(B, "frames", "long", s["sid"], f"{f:05d}.png")
            if not os.path.exists(p):
                if f in sub:
                    p = sub[f]
                else:
                    missing += 1
            frames.append(p)
    if missing:
        sys.exit(f"{missing} long frames missing — render first (or assemble with --fill)")
    if fill:
        print(f"fill: {n_interp} interpolated, {n_dup} repeated of {len(frames)} frames")
    seq = os.path.join(B, "seq", "long"); link_seq(seq, frames)
    ass = os.path.join(B, "long_overlay.ass"); long_ass(project, edit, tim, ass)
    srt(tim, edit, os.path.join(out, f"{project}_long_tr.srt"))
    # dip to black at scene boundaries (brightness curve via geq would be slow; use per-scene fades + concat)
    parts, flt = [], []
    for i, (sid, (f0, L)) in enumerate(edit["scenes"].items()):
        fi = 24 if i == 0 else 6
        fo = 36 if i == len(edit["scenes"]) - 1 else 6
        parts += ["-framerate", str(FPS), "-start_number", str(f0 - 1), "-i", os.path.join(seq, "%05d.png")]
        flt.append(f"[{i}:v]trim=start_frame=0:end_frame={L},setpts=PTS-STARTPTS,"
                   f"fade=t=in:st=0:d={fi / FPS:.3f},fade=t=out:st={(L - fo) / FPS:.3f}:d={fo / FPS:.3f}[v{i}]")
    n = len(edit["scenes"])
    flt.append("".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[cat]")
    flt.append(f"[cat]scale=1920:1080:flags=lanczos,unsharp=5:5:0.55:5:5:0.0,"
               f"ass={ass}:fontsdir={FONTS},format=yuv420p[vout]")
    dst = os.path.join(out, f"{project}_long_16x9{'_interp' if fill and (n_interp or n_dup) else ''}.mp4")
    run(["ffmpeg", "-y", "-loglevel", "error"] + parts +
        ["-i", os.path.join(B, "audio", "mix_long.wav"), "-filter_complex", ";".join(flt),
         "-map", "[vout]", "-map", f"{n}:a", "-c:v", "libx264", "-preset", "slow", "-crf", "17",
         "-profile:v", "high", "-r", str(FPS), "-af", LOUD, "-ar", "48000", "-c:a", "aac", "-b:a", "192k",
         "-shortest", "-movflags", "+faststart", dst])
    print("->", dst)


def encode_reels(project):
    B = os.path.join(ROOT, "build", project)
    re_ = json.load(open(os.path.join(B, "reels_edit.json")))
    out = os.path.join(B, "out"); os.makedirs(out, exist_ok=True)
    frames = []
    for s in re_["segments"]:
        for f in s["frames"]:
            p = os.path.join(B, "frames", "reels", s["sid"], f"{f:05d}.png")
            if not os.path.exists(p):
                sys.exit(f"missing {p}")
            frames.append(p)
    seq = os.path.join(B, "seq", "reels"); link_seq(seq, frames)
    ass = os.path.join(B, "reels_overlay.ass"); reels_ass(project, re_, ass)
    d = len(frames) / FPS
    vf = (f"scale=1080:1920:flags=lanczos,unsharp=5:5:0.55:5:5:0.0,fade=t=out:st={d - 0.4:.3f}:d=0.4,"
          f"ass={ass}:fontsdir={FONTS},format=yuv420p")
    dst = os.path.join(out, f"{project}_reels_9x16.mp4")
    run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", os.path.join(seq, "%05d.png"),
         "-i", os.path.join(B, "audio", "mix_reels.wav"), "-vf", vf, "-map", "0:v", "-map", "1:a",
         "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-profile:v", "high", "-r", str(FPS),
         "-af", LOUD, "-ar", "48000", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", dst])
    print("->", dst)


def thumbnail(project, sid="s7b", at=0.4):
    """YouTube thumbnail (1280x720 JPG) from a finished long frame + bold title."""
    B = os.path.join(ROOT, "build", project)
    edit = json.load(open(os.path.join(B, "edit.json")))
    nar = load(project, "narration")
    s = next(x for x in edit["shots"] if x["sid"] == sid)
    f = int(s["f0"] + at * (s["f1"] - s["f0"]))
    real = [g for g in range(s["f0"], s["f1"] + 1) if os.path.exists(os.path.join(B, "frames", "long", sid, f"{g:05d}.png"))]
    f = min(real, key=lambda g: abs(g - f))          # a real rendered frame (never an interpolated one)
    src = os.path.join(B, "frames", "long", sid, f"{f:05d}.png")
    lines = getattr(nar, "THUMB", ("KALE NASIL", "YAPILIRDI?", "5 YIL · BİNLERCE İŞÇİ"))
    st = [style("Big", "Montserrat ExtraBold", 150, 4, 0, outline=10, shadow=0, ml=80, color="&H0040D8FF"),
          style("Big2", "Montserrat ExtraBold", 150, 4, 0, outline=10, shadow=0, ml=80),
          style("Small", "Montserrat ExtraBold", 54, 4, 0, outline=6, shadow=0, ml=86)]
    L = [ASS_HEAD.format(w=1920, h=1080, styles="\n".join(st)),
         ev(0, 5, "Big", r"{\an4\pos(80,330)}" + lines[0]),
         ev(0, 5, "Big2", r"{\an4\pos(80,500)}" + lines[1]),
         ev(0, 5, "Small", r"{\an4\pos(88,650)}" + lines[2])]
    ass = os.path.join(B, "thumb.ass"); open(ass, "w").write("\n".join(L) + "\n")
    out = os.path.join(B, "out"); os.makedirs(out, exist_ok=True)
    dst = os.path.join(out, f"{project}_thumbnail.jpg")
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-vf",
         f"scale=1920:1080:flags=lanczos,eq=contrast=1.08:saturation=1.15,unsharp=5:5:0.6,"
         f"ass={ass}:fontsdir={FONTS},scale=1280:720:flags=lanczos", "-frames:v", "1", "-q:v", "2", dst])
    print("->", dst)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["plan", "long", "reels", "thumb", "fill"])
    ap.add_argument("--shots", default="")
    ap.add_argument("--project", default="medieval_castle")
    ap.add_argument("--fill", action="store_true", help="long: motion-interpolate frames a progressive pass skipped")
    a = ap.parse_args()
    if a.what == "long":
        encode_long(a.project, fill=a.fill)
    elif a.what == "fill":
        B = os.path.join(ROOT, "build", a.project)
        want = set(x for x in a.shots.split(",") if x)
        for sh in json.load(open(os.path.join(B, "edit.json")))["shots"]:
            if not want or sh["sid"] in want:
                _, ni, nd = fill_missing(B, sh)
                print(f"{sh['sid']}: {ni} interpolated, {nd} repeated", flush=True)
    else:
        {"plan": plan, "reels": encode_reels, "thumb": thumbnail}[a.what](a.project)
