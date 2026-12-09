"""Castle plan + construction schedule (in months, the Controller's T).

A late-13th-century enclosure castle in the spirit of the Edwardian castles
(Harlech, Conwy, Beaumaris — Master James of St George, 1280s):
rectangular curtain wall, four round corner towers, a twin-towered
gatehouse, and lean-to / free-standing ranges in the inner ward.

All dimensions in metres. +Y = north, gate faces south.
"""
import math
import numpy as np
import bpy
from hcs import masonry, build, util
from hcs.masonry import Layout

# ---------------------------------------------------------------- plan
CX, CY = 27.0, 21.0            # corner tower centres at (+-CX, +-CY)
WALL_T = 2.6
WALL_H = 10.5
TOWER_R = 5.2
TOWER_T = 2.4
TOWER_H = 15.5
GATE_TX = 6.2                  # gate tower centres x = +-GATE_TX
GATE_TY = -CY - 1.2
GATE_TR = 4.6
GATE_TH = 15.0
GATE_DEPTH = 8.0
GATE_H = 13.0
PASS_W = 3.6
PASS_SPRING = 4.2

# schedule: (start T, end T) in months
SCHEDULE = {
    "survey": (0.0, 1.0),
    "trench": (1.0, 4.0),
    "foundation": (3.5, 8.0),
    "wall_S1": (8.0, 31.0), "wall_S2": (8.5, 31.5), "wall_E": (9.0, 32.0),
    "wall_N": (9.5, 32.5), "wall_W": (10.0, 33.0),
    "tower_SW": (9.0, 39.0), "tower_SE": (9.5, 39.5), "tower_NE": (10.0, 40.0), "tower_NW": (10.5, 40.5),
    "gate": (34.0, 47.0), "gate_tw": (11.0, 43.0), "gate_te": (11.5, 43.5),
    "hall": (40.0, 51.0), "kitchen": (41.0, 51.0), "lodging": (42.0, 52.0),
    "stables": (44.0, 53.0), "well": (40.0, 43.0), "stairs": (30.0, 34.0),
}
STRIKE = {  # scaffold removal (T range)
    "wall": (40.0, 43.0), "tower": (41.0, 44.0), "gate": (47.5, 50.0), "inner": (55.0, 57.5),
}
T_END = 60.0


def corners():
    return [(-CX, -CY), (CX, -CY), (CX, CY), (-CX, CY)]   # SW, SE, NE, NW (CCW)


def outline():
    """Wall centre-line polyline (closed) used for survey lines and trenches."""
    c = corners()
    return c + [c[0]]


def _trim(a, b, ra, rb):
    a = np.asarray(a, float); b = np.asarray(b, float)
    u = (b - a) / np.linalg.norm(b - a)
    return tuple(a + u * ra), tuple(b - u * rb)


def make_layouts(seed=7):
    """Return {name: (masonry Layout, scaffold Layout or None, kind)}."""
    out = {}
    tr = TOWER_R - 1.4
    c = corners()
    # --- curtain walls (outer face on the right when walking CCW)
    walls = {
        "wall_S1": _trim(c[0], (-GATE_TX, -CY), tr, GATE_TR - 1.2),
        "wall_S2": _trim((GATE_TX, -CY), c[1], GATE_TR - 1.2, tr),
        "wall_E": _trim(c[1], c[2], tr, tr),
        "wall_N": _trim(c[2], c[3], tr, tr),
        "wall_W": _trim(c[3], c[0], tr, tr),
    }
    for i, (nm, (a, b)) in enumerate(walls.items()):
        lay = Layout(nm, seed + i)
        L = math.dist(a, b)
        slits = [(s, 4.0, 5.3) for s in np.arange(4.0, L - 3.0, 7.5)] if nm != "wall_N" else []
        masonry.wall(lay, a, b, WALL_T, 0.0, WALL_H, slits=slits)
        sc = Layout(nm + "_scaf", seed + 100 + i)
        masonry.putlog_scaffold(sc, a, b, WALL_T / 2, WALL_H + 1.0, lay, outward=True)
        masonry.putlog_scaffold(sc, a, b, WALL_T / 2, WALL_H + 1.0, lay, outward=False)
        lay.extend(sc)
        out[nm] = (lay, "wall")
    # --- corner towers
    for i, (nm, cc) in enumerate(zip(("tower_SW", "tower_SE", "tower_NE", "tower_NW"), c)):
        lay = Layout(nm, seed + 20 + i)
        # arrow loops facing outward (diagonal + the two wall-flanking directions)
        base_ang = math.atan2(cc[1], cc[0])
        dirs = [base_ang, base_ang + 0.9, base_ang - 0.9]
        masonry.round_tower(lay, cc, TOWER_R, TOWER_T, 0.0, TOWER_H, slit_dirs=dirs,
                            slit_levels=(3.0, 7.0, 11.0))
        sc = Layout(nm + "_scaf", seed + 120 + i)
        masonry.ring_scaffold(sc, cc, TOWER_R + 0.2, TOWER_H + 1.0, lay)
        lay.extend(sc)
        out[nm] = (lay, "tower")
    # --- gatehouse towers
    for i, (nm, gx) in enumerate((("gate_tw", -GATE_TX), ("gate_te", GATE_TX))):
        lay = Layout(nm, seed + 40 + i)
        ang_out = -math.pi / 2
        masonry.round_tower(lay, (gx, GATE_TY), GATE_TR, 2.2, 0.0, GATE_TH,
                            slit_dirs=[ang_out - 0.5, ang_out + 0.5, ang_out + (1.3 if gx < 0 else -1.3) * -1],
                            slit_levels=(3.5, 7.5, 11.0))
        sc = Layout(nm + "_scaf", seed + 140 + i)
        masonry.ring_scaffold(sc, (gx, GATE_TY), GATE_TR + 0.2, GATE_TH + 1.0, lay,
                              skip_arc=(0.0, math.pi) if False else None)
        lay.extend(sc)
        out[nm] = (lay, "gate")
    # --- gate block with passage + arch
    lay = Layout("gate", seed + 50)
    a, b = (-GATE_TX, GATE_TY), (GATE_TX, GATE_TY)
    Lg = 2 * GATE_TX
    half = PASS_W / 2
    masonry.wall(lay, a, b, GATE_DEPTH, 0.0, GATE_H,
                 openings=[(Lg / 2 - half, Lg / 2 + half, 0.0, PASS_SPRING, half)],
                 both_parapets=True, slits=[(Lg / 2 - 3.2, 6.5, 7.8), (Lg / 2 + 3.2, 6.5, 7.8)])
    # arch rings (key ~ course index where the arch springs)
    n_spring = int(PASS_SPRING / 0.42)
    masonry.arch_voussoirs(lay, (0.0, GATE_TY), math.pi / 2, half, 0.5, ring=0.6, zc=PASS_SPRING, n=11,
                           key=n_spring + 0.5, face_off=GATE_DEPTH / 2 - 0.25)
    # barrel vault through the passage
    for j in range(9):
        t = (j + 0.5) / 9 * math.pi
        x = (half + 0.15) * math.cos(t)
        z = PASS_SPRING + (half + 0.15) * math.sin(t)
        lay.add((x, GATE_TY, z), (0.3, GATE_DEPTH - 0.7, 0.62), (0, -(t - math.pi / 2), 0), "block_b",
                key=n_spring + 0.6 + j / 9)
    sc = Layout("gate_scaf", seed + 150)
    masonry.putlog_scaffold(sc, (-2.0, GATE_TY - GATE_DEPTH / 2), (2.0, GATE_TY - GATE_DEPTH / 2), 0.0,
                            GATE_H + 1.0, lay, outward=True)
    masonry.putlog_scaffold(sc, (-2.0, GATE_TY + GATE_DEPTH / 2), (2.0, GATE_TY + GATE_DEPTH / 2), 0.0,
                            GATE_H + 1.0, lay, outward=False)
    lay.extend(sc)
    out["gate"] = (lay, "gate")

    # --- inner ward buildings ------------------------------------------------
    small = dict(face_depth=(0.3, 0.42), course_h=(0.3, 0.38), block_len=(0.45, 0.9), parapet=False)

    def building(nm, x0, x1, y0, y1, h, ridge, axis, cover, windows=(), door=None, seed_=0, lean=False,
                 high_side=1, skip_sides=(), chimney=None):
        lay = Layout(nm, seed + 60 + seed_)
        t = 0.9
        sides = {
            "S": ((x0, y0), (x1, y0)), "E": ((x1, y0), (x1, y1)),
            "N": ((x1, y1), (x0, y1)), "W": ((x0, y1), (x0, y0)),
        }
        cx_, cy_ = (x0 + x1) / 2, (y0 + y1) / 2
        for sd, (p, q) in sides.items():
            if sd in skip_sides:
                continue
            Ls = math.dist(p, q)
            ops = [o[1:] for o in windows if o[0] == sd]
            if door and door[0] == sd:
                ops.append(door[1:])
            # gable ends rise to the ridge
            gable = (axis == "x" and sd in "EW") or (axis == "y" and sd in "NS")
            hh = h + (ridge if gable and not lean else 0.0)

            def clip(s, z, Ls=Ls, sd=sd, gable=gable):
                if not gable or lean:
                    return z > h
                # triangle: z <= h + ridge * (1 - |2s/L - 1|)
                return z > h + ridge * (1 - abs(2 * s / Ls - 1)) - 0.15
            masonry.wall(lay, p, q, t, 0.0, hh, openings=ops, clip=clip, **small)
        rf = Layout(nm + "_roof", seed + 80 + seed_)
        masonry.gable_roof(rf, x0, x1, y0, y1, h, ridge, axis=axis, cover=cover, lean_to=lean, high_side=high_side)
        # roof goes on after the walls: keys shifted past the wall keys
        kmax = max(lay.key) if lay.key else 0
        for i in range(len(rf.key)):
            rf.key[i] += kmax + 1
        lay.extend(rf)
        if chimney:
            chx, chy, chw, chh = chimney
            ch = Layout(nm + "_ch", seed + 90 + seed_)
            masonry.wall(ch, (chx - chw / 2, chy), (chx + chw / 2, chy), chw, 0.0, chh, parapet=False,
                         face_depth=(0.3, 0.4), course_h=(0.3, 0.36), block_len=(0.4, 0.8))
            kmax = max(lay.key)
            for i in range(len(ch.key)):
                ch.key[i] = ch.key[i] * (kmax / max(ch.key)) * 0.9
            lay.extend(ch)
        return lay

    iw = CY - WALL_T / 2   # inner face of N/S walls
    ie = CX - WALL_T / 2
    out["hall"] = (building("hall", -15.0, 9.0, iw - 8.0, iw, 6.5, 4.0, "x", "slate",
                            windows=[("S", s, s + 1.3, 2.4, 4.4, 0.65) for s in (3.0, 8.0, 15.0, 20.0)],
                            door=("S", 11.2, 12.8, 0.0, 2.4, 0.8), seed_=1), "inner")
    out["kitchen"] = (building("kitchen", 12.0, ie - 0.1, iw - 8.5, iw, 5.5, 3.2, "x", "slate",
                               windows=[("S", 2.5, 3.5, 2.0, 3.6, 0.5)], door=("S", 6.0, 7.4, 0.0, 2.3, 0.7),
                               chimney=(ie - 3.0, iw - 4.2, 1.8, 11.5), seed_=2), "inner")
    out["lodging"] = (building("lodging", ie - 7.5, ie - 0.1, -12.0, 4.0, 7.0, 3.2, "y", "slate",
                               windows=[("W", s, s + 1.1, 1.8, 3.4, 0.55) for s in (3.0, 8.0, 12.5)] +
                                       [("W", s, s + 1.1, 4.6, 6.2, 0.55) for s in (3.0, 8.0, 12.5)],
                               door=("W", 5.5, 7.0, 0.0, 2.3, 0.75), seed_=3), "inner")
    # stables: timber lean-to against the west curtain wall
    st = Layout("stables", seed + 70)
    x0, x1, y0, y1 = -ie + 0.05, -ie + 6.5, -13.0, 7.0
    rng = st.rng
    for i, y in enumerate(np.linspace(y0, y1, 8)):
        st.add((x1, y, 0.0), (0.24, 0.24, 3.6), (0, 0, 0), "beam", key=i * 0.1, mode=1)        # posts
        st.add((x1, y, 0.0), (0.26, 0.26, 0.5), (0, 0, 0), "found", key=i * 0.1 - 0.05, mode=1)  # padstone
    st.add((x1, (y0 + y1) / 2, 3.7), (0.26, y1 - y0 + 0.4, 0.26), (0, 0, 0), "beam", key=0.85)   # wall plate
    for i, y in enumerate(np.linspace(y0 + 1, y1 - 1, 7)):                                    # stall partitions
        st.add(((x0 + x1) / 2 + 0.3, y, 0.7), (x1 - x0 - 1.2, 0.12, 1.4), (0, 0, 0), "wattle", key=0.9 + i * 0.01, mode=1)
    for yy in (y0, y1):                                                                        # end walls
        st.add(((x0 + x1) / 2, yy, 0.0), (x1 - x0, 0.15, 3.6), (0, 0, 0), "wattle", key=0.95, mode=1)
    rf = Layout("stables_roof", seed + 71)
    masonry.gable_roof(rf, x0, x1 + 0.3, y0, y1, 3.6, 2.6, axis="y", cover="thatch", lean_to=True, high_side=-1,
                       overhang=0.6)
    for i in range(len(rf.key)):
        rf.key[i] += 1.0
    st.extend(rf)
    out["stables"] = (st, "inner")
    # well
    wl = Layout("well", seed + 75)
    for ci, z in enumerate((0.0, 0.35, 0.7)):
        for i in range(12):
            ang = (i + 0.5 * (ci % 2)) * 2 * math.pi / 12
            wl.add((3.0 + 1.1 * math.cos(ang), -4.0 + 1.1 * math.sin(ang), z + 0.17), (0.6, 0.35, 0.33),
                   (0, 0, ang + math.pi / 2), "block_a", key=ci + i / 12)
    for sx in (-1, 1):
        wl.add((3.0 + sx * 1.3, -4.0, 0.0), (0.16, 0.16, 2.3), (0, 0, 0), "beam", key=3.0, mode=1)
    wl.add((3.0, -4.0, 2.0), (2.8, 0.14, 0.14), (0, 0, 0), "beam", key=3.2)
    out["well"] = (wl, "inner")
    # stairs to the wall-walk along inner faces of E and W walls
    sl = Layout("stairs", seed + 77)
    masonry.stair(sl, (ie - 0.7, -6.0), (0, 1), WALL_H, 30, 1.3)
    masonry.stair(sl, (-ie + 0.7, 16.0), (0, -1), WALL_H, 30, 1.3)
    out["stairs"] = (sl, "inner")
    return out


def survey_and_earthworks(seed=3):
    """Survey stakes/strings, trench and foundation layouts."""
    c = corners()
    ol = outline()
    # survey: stakes every ~4 m along the outline + strings
    sv = Layout("survey", seed)
    pts = []
    for p, q in zip(ol[:-1], ol[1:]):
        L = math.dist(p, q)
        n = int(L // 4)
        for i in range(n):
            f = i / n
            pts.append((p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f))
    for i, (x, y) in enumerate(pts):
        for off in (-WALL_T / 2 - 0.4, WALL_T / 2 + 0.4):
            sv.add((x + off * 0.0, y, 0.0), (0.06, 0.06, 0.9), (0, 0, 0), "pole", key=i / len(pts), mode=1)
    for p, q in zip(ol[:-1], ol[1:]):
        L = math.dist(p, q)
        yaw = math.atan2(q[1] - p[1], q[0] - p[0])
        sv.add(((p[0] + q[0]) / 2, (p[1] + q[1]) / 2, 0.75), (0.015, 0.015, L), (0, math.pi / 2, yaw), "pole",
               key=0.5 + 0.5 * ol.index(q) / len(ol) if q in ol else 1.0, mode=2)
    # tower circles marked with stakes
    for cc in c + [(-GATE_TX, GATE_TY), (GATE_TX, GATE_TY)]:
        for i in range(10):
            ang = i * 2 * math.pi / 10
            r = TOWER_R + 0.8
            sv.add((cc[0] + r * math.cos(ang), cc[1] + r * math.sin(ang), 0.0), (0.06, 0.06, 0.9), (0, 0, 0),
                   "pole", key=0.6 + 0.4 * i / 10, mode=1)
    sv.death = list(np.random.default_rng(seed).uniform(0.05, 0.95, len(sv.death)))
    # trench (wall lines + tower rings)
    tr = Layout("trench", seed + 1)
    masonry.trench(tr, ol, WALL_T + 1.2)
    for k, cc in enumerate(c):
        ring = [(cc[0] + (TOWER_R + 0.6) * math.cos(a), cc[1] + (TOWER_R + 0.6) * math.sin(a))
                for a in np.linspace(0, 2 * math.pi, 14)]
        masonry.trench(tr, ring, 2.8, key_offset=0.05 * k)
    for k, gx in enumerate((-GATE_TX, GATE_TX)):
        ring = [(gx + (GATE_TR + 0.5) * math.cos(a), GATE_TY + (GATE_TR + 0.5) * math.sin(a))
                for a in np.linspace(0, 2 * math.pi, 12)]
        masonry.trench(tr, ring, 2.6, key_offset=0.3 + 0.05 * k)
    tr.death = list(np.random.default_rng(seed + 1).uniform(0.05, 0.95, len(tr.death)))
    # foundations
    fd = Layout("foundation", seed + 2)
    masonry.foundation(fd, ol, WALL_T + 0.8)
    for k, cc in enumerate(list(c) + [(-GATE_TX, GATE_TY), (GATE_TX, GATE_TY)]):
        R = TOWER_R if k < 4 else GATE_TR
        ring = [(cc[0] + (R + 0.4) * math.cos(a), cc[1] + (R + 0.4) * math.sin(a))
                for a in np.linspace(0, 2 * math.pi, 16)]
        masonry.foundation(fd, ring, 2.6, key_offset=0.02 * k)
    return sv, tr, fd


def build_castle(col, inst, ctrl):
    """Create all structure objects and drive them from the controller's T."""
    objs = {}
    sv, tr, fd = survey_and_earthworks()
    for nm, lay, sch, kw in (("survey", sv, "survey", dict(drop=0.0)),
                             ("trench", tr, "trench", dict(drop=0.0)),
                             ("foundation", fd, "foundation", dict(drop=0.4))):
        ob = build.structure("C_" + nm, lay, col, inst, **kw)
        t0, t1 = SCHEDULE[sch]
        build.drive_progress(ob, ctrl, t0, t1)
        objs[nm] = ob
    # survey stakes are pulled up when the trench is dug; trench disappears under foundations
    build.drive_progress(objs["survey"], ctrl, 1.2, 3.5, socket="Strike")
    build.drive_progress(objs["trench"], ctrl, 7.0, 9.0, socket="Strike")
    for nm, (lay, kind) in make_layouts().items():
        ob = build.structure("C_" + nm, lay, col, inst)
        t0, t1 = SCHEDULE[nm]
        build.drive_progress(ob, ctrl, t0, t1)
        s0, s1 = STRIKE[kind]
        build.drive_progress(ob, ctrl, s0, s1, socket="Strike")
        ob["hcs_kind"] = kind
        objs[nm] = ob
        print(f"  {nm:10s} {len(lay):6d} parts  T {t0}-{t1}")
    total = sum(o["hcs_count"] for o in objs.values() if "hcs_count" in o)
    print("  total parts", total)
    return objs


def wall_height_expr(nm):
    """Driver expression: current masonry height of a structure from T."""
    t0, t1 = SCHEDULE[nm]
    H = WALL_H if nm.startswith("wall") else (TOWER_H if nm.startswith("tower") else GATE_H)
    return f"clamp((T - {t0}) / {t1 - t0}, 0, 1) * {H * 1.12:.2f}", H
