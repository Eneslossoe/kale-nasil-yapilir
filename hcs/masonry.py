"""Course-by-course masonry layout generators.

A `Layout` is a list of placed elements (stone blocks, rubble core, scaffold
parts, timber, roof strips...). Each element stores:

    pos    centre (or base for grow-mode parts) in world metres
    size   x/y/z dimensions of the unit instance
    rot    euler XYZ
    itype  instance index (see INST below)
    tint   0..1 random colour variation
    key    construction order key (lower = earlier). Normalised to `birth`
           0..1 by rank when the layout is finalised, so a structure's
           progress parameter lays a constant number of stones per unit time.
    death  removal order for temporary works (scaffolding, centering); 2 = never
    mode   0 = lowered into place from above (crane), 1 = grows in Z
           (posts, trenches), 2 = scales in (planks, roof strips)

Historical notes baked into the generators
------------------------------------------
* Curtain walls: two faces of dressed ashlar with a rubble-and-lime-mortar
  core (Edwardian castles: 2.5–4.5 m thick, 9–12 m high).
* Work proceeds in horizontal "lifts": sections of wall rise a few courses
  at a time, giving a stepped/racked top edge rather than a perfectly
  level one.
* Round towers have a battered (splayed) plinth to resist undermining and
  arrow loops at several levels.
* Putlog scaffolding: standards (vertical poles) outside the wall, ledgers,
  and putlogs bedded into the masonry, decked with hurdles/planks.
"""
import math
import numpy as np

# instance indices -> object names in the instance collection (sorted by name)
INST = {
    "block_a": 0, "block_b": 1, "block_c": 2, "rubble": 3, "slit": 4,
    "pole": 5, "plank": 6, "trench": 7, "mound": 8, "slab": 9, "beam": 10,
    "slate": 11, "thatch": 12, "wattle": 13, "mortar": 14, "found": 15,
}
INST_NAMES = sorted(INST, key=lambda k: INST[k])

GAP = 0.014           # mortar joint (visible as thin dark line)


class Layout:
    def __init__(self, name, seed=0):
        self.name = name
        self.rng = np.random.default_rng(seed)
        self.pos, self.size, self.rot = [], [], []
        self.itype, self.tint, self.key, self.death, self.mode = [], [], [], [], []
        self.absolute = []
        self._cache = None

    def add(self, pos, size, rot=(0, 0, 0), itype="block_a", key=0.0, death=2.0, mode=0, tint=None,
            absolute=False):
        self._cache = None
        self.absolute.append(bool(absolute))
        self.pos.append(pos)
        self.size.append(size)
        self.rot.append(rot)
        self.itype.append(INST[itype] if isinstance(itype, str) else itype)
        self.tint.append(self.rng.random() if tint is None else tint)
        self.key.append(key)
        self.death.append(death)
        self.mode.append(mode)

    def __len__(self):
        return len(self.pos)

    def extend(self, other):
        self._cache = None
        for a in ("pos", "size", "rot", "itype", "tint", "key", "death", "mode", "absolute"):
            getattr(self, a).extend(getattr(other, a))

    def arrays(self, normalise=True):
        if self._cache is not None:
            return self._cache
        key = np.asarray(self.key, dtype=np.float64)
        absm = np.asarray(self.absolute, dtype=bool)
        birth = key.copy()
        rel = np.where(~absm)[0]
        if normalise and len(rel):
            order = rel[np.argsort(key[rel], kind="stable")]
            birth[order] = (np.arange(len(rel)) + 1) / len(rel)
        self._cache = dict(
            pos=np.asarray(self.pos, dtype=np.float32),
            attrs=dict(
                size=np.asarray(self.size, dtype=np.float32),
                rot=np.asarray(self.rot, dtype=np.float32),
                itype=np.asarray(self.itype, dtype=np.int32),
                tint=np.asarray(self.tint, dtype=np.float32),
                birth=birth.astype(np.float32),
                death=np.asarray(self.death, dtype=np.float32),
                mode=np.asarray(self.mode, dtype=np.int32),
            ),
        )
        return self._cache

    def height_progress(self, x, y, z, radius=6.0):
        """Normalised progress at which the masonry near (x,y) first reaches z."""
        a = self.arrays()
        p = a["pos"]
        b = a["attrs"]["birth"]
        it = a["attrs"]["itype"]
        rel = ~np.asarray(self.absolute, dtype=bool)
        m = rel & ((it <= 3) | (it == 9)) & (np.hypot(p[:, 0] - x, p[:, 1] - y) < radius) & (p[:, 2] >= z)
        if not m.any():
            return 1.0
        return float(b[m].min())


def _block_type(rng):
    return ("block_a", "block_b", "block_c")[rng.integers(0, 3)]


def _course_heights(rng, z0, z1, hmin=0.36, hmax=0.48):
    zs = []
    z = z0
    while z < z1 - 0.15:
        h = min(rng.uniform(hmin, hmax), z1 - z)
        zs.append((z, h))
        z += h
    return zs


# ---------------------------------------------------------------- straight wall
def wall(lay, a, b, thick, z0, height, *, lift_len=7.0, parapet=True, merlon_w=1.5,
         crenel_w=0.75, parapet_h=0.95, merlon_h=1.05, parapet_t=0.6, key_offset=0.0,
         both_parapets=False, openings=(), face_depth=(0.34, 0.55), course_h=(0.36, 0.48),
         block_len=(0.55, 1.15), core=True, slits=(), clip=None):
    """Ashlar-faced wall with rubble core from 2D point a to b.

    openings: list of (s0, s1, z0, z1, arch_r) in wall-local coordinates
              (s along wall, z absolute). arch_r>0 makes a round head.
    slits:    list of (s, z0, z1) arrow loops on the outer face.
    The outer face is on the right-hand side of a->b (looking from a to b).
    """
    rng = lay.rng
    a = np.asarray(a, float); b = np.asarray(b, float)
    d = b - a
    L = float(np.linalg.norm(d))
    u = d / L                                  # along
    n = np.array([u[1], -u[0]])                # outward normal (right side)
    yaw = math.atan2(u[1], u[0])
    n_lifts = max(1, int(round(L / lift_len)))
    phase = rng.uniform(0, 2.2, n_lifts + 1)
    phase = np.convolve(phase, [0.25, 0.5, 0.25], mode="same")

    def lift_phase(s):
        f = s / L * n_lifts
        i = min(int(f), n_lifts - 1)
        return phase[i]

    def in_opening(s, z, half):
        if clip is not None and clip(s, z):
            return True
        for (s0, s1, oz0, oz1, ar) in openings:
            if s + half > s0 and s - half < s1 and z + 0.01 >= oz0:
                if z < oz1:
                    return True
                if ar and z < oz1 + ar:
                    cs = 0.5 * (s0 + s1)
                    if abs(s - cs) < math.sqrt(max(0.0, ar * ar - (z - oz1) ** 2)) + half:
                        return True
        return False

    def spans(zm):
        """Horizontal intervals cut out of the course whose mid-height is zm (dressed jambs)."""
        out = []
        for (s0, s1, oz0, oz1, ar) in openings:
            if zm + 0.01 < oz0:
                continue
            if zm < oz1:
                out.append((s0, s1))
            elif ar and zm < oz1 + ar:
                cs = 0.5 * (s0 + s1)
                hw = min(math.sqrt(max(0.0, ar * ar - (zm - oz1) ** 2)), 0.5 * (s1 - s0))
                if hw > 0.12:
                    out.append((cs - hw, cs + hw))
        return sorted(out)

    def place_face(side, zc, h, ci, depth_off, extra_key=0.0):
        # side: +1 outer, -1 inner
        s = 0.0
        off = rng.uniform(0, 0.5) if ci % 2 else rng.uniform(0.3, 0.8)
        first = True
        sp = spans(zc + h / 2)
        while s < L - 0.05:
            hole = next(((a0, a1) for a0, a1 in sp if a0 - 0.01 <= s < a1), None)
            if hole:
                s = hole[1]
                first = False
                continue
            l = rng.uniform(*block_len)
            if first:
                l = off + 0.25
                first = False
            nxt = min([a0 for a0, a1 in sp if a0 > s] + [L])
            if s + l > nxt - 0.2:
                l = nxt - s                      # stop at the jamb, absorb small leftovers
            l = min(l, L - s)
            if l < 0.12:
                s += max(l, 0.01)
                continue
            dep = rng.uniform(*face_depth)
            sc = s + l / 2
            if not (clip is not None and clip(sc, zc + h / 2)):
                cen = a + u * sc + n * side * (thick / 2 - dep / 2 - depth_off)
                k = ci + lift_phase(sc) + 0.8 * sc / L + extra_key
                lay.add((cen[0], cen[1], zc + h / 2), (l - GAP, dep, h - GAP), (0, 0, yaw),
                        _block_type(rng), key=k + key_offset)
            s += l

    courses = _course_heights(rng, z0, z0 + height, *course_h)
    for ci, (zc, h) in enumerate(courses):
        place_face(+1, zc, h, ci, 0.0)
        place_face(-1, zc, h, ci, 0.0)
        if core:
            # rubble & mortar core between the faces, recessed a few cm
            cw = thick - 2 * face_depth[0] - 0.02
            if cw > 0.1:
                s = 0.0
                while s < L - 0.1:
                    l = min(rng.uniform(1.6, 2.4), L - s)
                    sc = s + l / 2
                    if not in_opening(sc, zc + h / 2, l / 2 - 0.05):
                        cen = a + u * sc
                        k = ci + lift_phase(sc) + 0.8 * sc / L + 0.15
                        lay.add((cen[0], cen[1], zc + h / 2 - 0.01), (l, cw, h - 0.02), (0, 0, yaw),
                                "rubble", key=k + key_offset)
                    s += l
    n_main = len(courses)
    top = z0 + height
    for (ss, sz0, sz1) in slits:
        cen = a + u * ss + n * (thick / 2 + 0.005)
        zc = 0.5 * (sz0 + sz1)
        lay.add((cen[0], cen[1], zc), (0.13, 0.03, sz1 - sz0), (0, 0, yaw), "slit",
                key=n_main * (zc - z0) / height + key_offset + 0.5, mode=2)
    if not parapet:
        return top
    # wall-walk paving
    s = 0.0
    while s < L - 0.1:
        l = min(rng.uniform(0.8, 1.2), L - s)
        cen = a + u * (s + l / 2) - n * (parapet_t / 2 if not both_parapets else 0)
        ww = thick - parapet_t - (parapet_t if both_parapets else 0)
        lay.add((cen[0], cen[1], top + 0.06), (l - GAP, ww, 0.12), (0, 0, yaw), "slab",
                key=n_main + lift_phase(s) + 0.3 + key_offset)
        s += l
    sides = (+1, -1) if both_parapets else (+1,)
    for side in sides:
        # solid parapet
        pc = _course_heights(rng, top, top + parapet_h, 0.4, 0.5)
        for j, (zc, h) in enumerate(pc):
            s = 0.0
            first = True
            while s < L - 0.05:
                l = rng.uniform(0.6, 1.1) if not first else rng.uniform(0.3, 0.7)
                first = False
                l = min(l, L - s)
                cen = a + u * (s + l / 2) + n * side * (thick / 2 - parapet_t / 2)
                lay.add((cen[0], cen[1], zc + h / 2), (l - GAP, parapet_t, h - GAP), (0, 0, yaw),
                        _block_type(rng), key=n_main + 1 + j + lift_phase(s) + 0.8 * s / L + key_offset)
                s += l
        # merlons
        period = merlon_w + crenel_w
        nm = int(L // period)
        start = (L - nm * period + crenel_w) / 2
        mc = _course_heights(rng, top + parapet_h, top + parapet_h + merlon_h, 0.33, 0.4)
        for m in range(nm):
            s0 = start + m * period
            for j, (zc, h) in enumerate(mc):
                cen = a + u * (s0 + merlon_w / 2) + n * side * (thick / 2 - parapet_t / 2)
                # alternate joint per course inside merlon
                if j % 2 == 0:
                    lay.add((cen[0], cen[1], zc + h / 2), (merlon_w - GAP, parapet_t, h - GAP), (0, 0, yaw),
                            _block_type(rng), key=n_main + 4 + j + lift_phase(s0) + 0.8 * s0 / L + key_offset)
                else:
                    for q in (-1, 1):
                        c2 = cen + u * q * merlon_w / 4
                        lay.add((c2[0], c2[1], zc + h / 2), (merlon_w / 2 - GAP, parapet_t, h - GAP), (0, 0, yaw),
                                _block_type(rng), key=n_main + 4 + j + lift_phase(s0) + 0.8 * s0 / L + key_offset)
            # cap stone
            cen = a + u * (s0 + merlon_w / 2) + n * side * (thick / 2 - parapet_t / 2)
            lay.add((cen[0], cen[1], top + parapet_h + merlon_h + 0.06), (merlon_w + 0.06, parapet_t + 0.06, 0.12),
                    (0, 0, yaw), "slab", key=n_main + 7 + lift_phase(s0) + key_offset)
    return top


# ---------------------------------------------------------------- round tower
def round_tower(lay, c, radius, thick, z0, height, *, batter=0.9, batter_h=2.8,
                parapet_h=0.95, merlon_h=1.05, parapet_t=0.6, n_merlons=None,
                slit_levels=(3.0, 6.5, 10.0), slit_dirs=None, key_offset=0.0,
                skip_arc=None, face_depth=(0.34, 0.5)):
    """Hollow round tower with battered plinth and crenellated top.

    skip_arc: (a0, a1) radians - arc not built (where the tower merges into a
              gatehouse block). Angles measured CCW from +X.
    """
    rng = lay.rng
    cx, cy = c

    def skipped(ang):
        if not skip_arc:
            return False
        a0, a1 = skip_arc
        ang = (ang - a0) % (2 * math.pi)
        return ang < (a1 - a0) % (2 * math.pi)

    courses = _course_heights(rng, z0, z0 + height)
    for ci, (zc, h) in enumerate(courses):
        zm = zc + h / 2 - z0
        R = radius + batter * max(0.0, 1.0 - zm / batter_h)
        r_in = radius - thick
        for side, rad in ((+1, R), (-1, r_in)):
            circ = 2 * math.pi * rad
            nb = max(8, int(round(circ / rng.uniform(0.75, 0.95))))
            da = 2 * math.pi / nb
            a0 = (0.5 * da) * (ci % 2) + rng.uniform(-0.1, 0.1) * da
            for i in range(nb):
                ang = a0 + i * da
                if skipped(ang):
                    continue
                dep = rng.uniform(*face_depth)
                rr = rad - dep / 2 if side > 0 else rad + dep / 2
                l = 2 * math.pi * rr / nb
                x, y = cx + rr * math.cos(ang), cy + rr * math.sin(ang)
                k = ci + 0.8 * ((ang - a0) % (2 * math.pi)) / (2 * math.pi)
                lay.add((x, y, zc + h / 2), (l * 1.02 - GAP, dep, h - GAP), (0, 0, ang + math.pi / 2),
                        _block_type(rng), key=k + key_offset)
        # core ring
        rc = 0.5 * (R - face_depth[0] + r_in + face_depth[0])
        cw = (R - face_depth[0]) - (r_in + face_depth[0]) - 0.02
        nb = max(6, int(2 * math.pi * rc / 1.8))
        for i in range(nb):
            ang = i * 2 * math.pi / nb
            if skipped(ang):
                continue
            x, y = cx + rc * math.cos(ang), cy + rc * math.sin(ang)
            lay.add((x, y, zc + h / 2 - 0.01), (2 * math.pi * rc / nb * 1.05, cw, h - 0.02),
                    (0, 0, ang + math.pi / 2), "rubble", key=ci + 0.8 * i / nb + 0.15 + key_offset)
    n_main = len(courses)
    top = z0 + height
    # arrow loops
    dirs = slit_dirs if slit_dirs is not None else [i * math.pi / 2 + math.pi / 4 for i in range(4)]
    for zl in slit_levels:
        if zl > height - 1.5:
            continue
        for ang in dirs:
            if skipped(ang):
                continue
            R = radius + batter * max(0.0, 1.0 - zl / batter_h) + 0.004
            x, y = cx + R * math.cos(ang), cy + R * math.sin(ang)
            lay.add((x, y, z0 + zl + 0.6), (0.13, 0.03, 1.25), (0, 0, ang + math.pi / 2), "slit",
                    key=n_main * zl / height + 0.6 + key_offset, mode=2)
    # roof deck (timber & lead roof / stone slabs) inside
    r_in = radius - thick
    nd = 10
    for i in range(nd):
        y0 = -r_in + (i + 0.5) * 2 * r_in / nd
        w = 2 * math.sqrt(max(0.01, r_in * r_in - y0 * y0))
        lay.add((cx, cy + y0, top - 0.1), (w + 0.4, 2 * r_in / nd - 0.02, 0.2), (0, 0, 0), "slab",
                key=n_main - 0.5 + i * 0.05 + key_offset)
    # wall-walk ring
    rw = radius - (thick - parapet_t) / 2 - parapet_t
    nb = max(10, int(2 * math.pi * rw / 1.0))
    for i in range(nb):
        ang = i * 2 * math.pi / nb
        if skipped(ang):
            continue
        lay.add((cx + rw * math.cos(ang), cy + rw * math.sin(ang), top + 0.06),
                (2 * math.pi * rw / nb * 1.04, thick - parapet_t, 0.12), (0, 0, ang + math.pi / 2), "slab",
                key=n_main + 0.3 + 0.5 * i / nb + key_offset)
    # parapet + merlons
    rp = radius - parapet_t / 2
    pc = _course_heights(rng, top, top + parapet_h, 0.4, 0.5)
    for j, (zc, h) in enumerate(pc):
        nb = max(10, int(2 * math.pi * rp / 0.85))
        a0 = (math.pi / nb) * (j % 2)
        for i in range(nb):
            ang = a0 + i * 2 * math.pi / nb
            if skipped(ang):
                continue
            lay.add((cx + rp * math.cos(ang), cy + rp * math.sin(ang), zc + h / 2),
                    (2 * math.pi * rp / nb * 1.03 - GAP, parapet_t, h - GAP), (0, 0, ang + math.pi / 2),
                    _block_type(rng), key=n_main + 1 + j + 0.8 * i / nb + key_offset)
    nm = n_merlons or max(6, int(2 * math.pi * radius / 2.3))
    mw_ang = 2 * math.pi / nm * 0.64
    mc = _course_heights(rng, top + parapet_h, top + parapet_h + merlon_h, 0.33, 0.4)
    for m in range(nm):
        ang = m * 2 * math.pi / nm
        if skipped(ang):
            continue
        for j, (zc, h) in enumerate(mc):
            for q in ((0,) if j % 2 == 0 else (-0.25, 0.25)):
                aa = ang + q * mw_ang
                l = rp * mw_ang * (1.0 if j % 2 == 0 else 0.5)
                lay.add((cx + rp * math.cos(aa), cy + rp * math.sin(aa), zc + h / 2),
                        (l - GAP, parapet_t, h - GAP), (0, 0, aa + math.pi / 2), _block_type(rng),
                        key=n_main + 4 + j + 0.8 * m / nm + key_offset)
        lay.add((cx + rp * math.cos(ang), cy + rp * math.sin(ang), top + parapet_h + merlon_h + 0.06),
                (rp * mw_ang + 0.08, parapet_t + 0.06, 0.12), (0, 0, ang + math.pi / 2), "slab",
                key=n_main + 7 + 0.8 * m / nm + key_offset)
    return top


# ---------------------------------------------------------------- arch ring
def arch_voussoirs(lay, center, axis_yaw, span_r, depth, ring=0.55, zc=0.0, n=13, key=0.0, faces=(-1, 1),
                   face_off=0.0):
    """Semicircular arch of voussoirs at both faces of a passage.

    center: (x, y) of the passage axis; axis_yaw: direction of the passage.
    """
    rng = lay.rng
    cx, cy = center
    ux, uy = math.cos(axis_yaw), math.sin(axis_yaw)   # passage direction
    px, py = -uy, ux                                   # across passage
    for f in faces:
        ox, oy = cx + ux * f * face_off, cy + uy * f * face_off
        for i in range(n):
            t = (i + 0.5) / n * math.pi
            r = span_r + ring / 2
            x = ox + px * r * math.cos(t)
            y = oy + py * r * math.cos(t)
            z = zc + r * math.sin(t)
            l = span_r * math.pi / n * 1.25
            # block local X runs along the arch (tangent), local Y along the passage
            lay.add((x, y, z), (l - GAP, depth, ring), _arch_rot(axis_yaw, t), _block_type(rng),
                    key=key + 2.0 * i / n)


def _arch_rot(axis_yaw, t):
    # build rotation: local X = tangent (across * -sin t, z * cos t), local Y = passage dir
    from mathutils import Matrix, Vector
    ux, uy = math.cos(axis_yaw), math.sin(axis_yaw)
    px, py = -uy, ux
    tx = Vector((-px * math.sin(t), -py * math.sin(t), math.cos(t)))
    ty = Vector((ux, uy, 0.0))
    tz = tx.cross(ty)
    m = Matrix((tx, ty, tz)).transposed()
    e = m.to_euler('XYZ')
    return (e.x, e.y, e.z)


# ---------------------------------------------------------------- scaffolding
def putlog_scaffold(lay, a, b, face_offset, height, masonry, *, z0=0.0, bay=2.4, lift=1.6,
                    dist=1.35, death_base=0.0, outward=True, key_lead=0.0):
    """Putlog scaffold along a wall face; erected as the masonry rises.

    masonry: Layout used to look up the progress at which the wall reaches
             each lift height (so the scaffold always leads the masonry).
    The scaffold elements get births in the *masonry* progress space and so
    must be added to the same structure layout (keys are births directly).
    """
    rng = lay.rng
    a = np.asarray(a, float); b = np.asarray(b, float)
    d = b - a
    L = float(np.linalg.norm(d))
    u = d / L
    n = np.array([u[1], -u[0]]) * (1 if outward else -1)
    yaw = math.atan2(u[1], u[0])
    nbay = max(1, int(L // bay))
    levels = int(height // lift)
    for i in range(nbay + 1):
        s = min(L, i * bay + (L - nbay * bay) / 2)
        base = a + u * s + n * (face_offset + dist)
        for k in range(levels + 1):
            zl = z0 + k * lift
            p_reach = masonry.height_progress(*(a + u * s), max(z0, zl - 0.6), radius=bay * 1.6)
            birth = max(0.0, p_reach - 0.004) + key_lead
            death = min(0.985, 1.0 - (zl - z0) / (height + 2.0) + rng.uniform(-0.02, 0.02))
            # standard (vertical pole segment of one lift)
            lay.add((base[0] + rng.normal(0, 0.03), base[1] + rng.normal(0, 0.03), zl),
                    (0.11, 0.11, lift + 0.25), (rng.normal(0, 0.012), rng.normal(0, 0.012), 0), "pole",
                    key=birth, death=death, mode=1, absolute=True)
            if k == 0:
                continue
            # ledger (horizontal, along wall) to next standard
            if i < nbay:
                lay.add((base[0], base[1], zl - 0.05), (0.09, 0.09, bay + 0.3), (0, math.pi / 2, yaw), "pole",
                        key=birth + 0.001, death=death, mode=2, absolute=True)
            # putlog into the wall
            pl = a + u * s + n * (face_offset - 0.25)
            lay.add((pl[0], pl[1], zl - 0.12), (0.09, 0.09, dist + 0.45), (0, math.pi / 2, yaw - math.pi / 2 if outward else yaw + math.pi / 2), "pole",
                    key=birth + 0.002, death=death, mode=2, absolute=True)
            # decking: 2-3 loose boards per bay (not every bay is decked)
            if i < nbay and rng.random() < 0.8:
                nbd = int(rng.integers(2, 4))
                for bd in range(nbd):
                    off = face_offset + 0.25 + (bd + 0.5) * (dist - 0.2) / nbd + rng.normal(0, 0.03)
                    c = a + u * (s + bay / 2 + rng.normal(0, 0.08)) + n * off
                    lay.add((c[0], c[1], zl + 0.02), (bay * rng.uniform(0.9, 1.05), 0.24, 0.045),
                            (0, 0, yaw + rng.normal(0, 0.015)), "plank",
                            key=birth + 0.003, death=death - 0.005, mode=2, absolute=True)
    return lay


def ring_scaffold(lay, c, radius, height, masonry, *, z0=0.0, lift=1.6, dist=1.3, n=None, skip_arc=None):
    rng = lay.rng
    cx, cy = c
    R = radius + dist
    nb = n or max(8, int(2 * math.pi * R / 2.4))
    levels = int(height // lift)

    def skipped(ang):
        if not skip_arc:
            return False
        a0, a1 = skip_arc
        return ((ang - a0) % (2 * math.pi)) < ((a1 - a0) % (2 * math.pi))

    for i in range(nb):
        ang = i * 2 * math.pi / nb
        if skipped(ang):
            continue
        x, y = cx + R * math.cos(ang), cy + R * math.sin(ang)
        a2 = (i + 1) * 2 * math.pi / nb
        x2, y2 = cx + R * math.cos(a2), cy + R * math.sin(a2)
        seg = math.hypot(x2 - x, y2 - y)
        yaw = math.atan2(y2 - y, x2 - x)
        for k in range(levels + 1):
            zl = z0 + k * lift
            p_reach = masonry.height_progress(cx + radius * math.cos(ang), cy + radius * math.sin(ang),
                                              max(z0, zl - 0.6), radius=3.0)
            birth = max(0.0, p_reach - 0.004)
            death = min(0.985, 1.0 - (zl - z0) / (height + 2.0) + rng.uniform(-0.02, 0.02))
            lay.add((x, y, zl), (0.11, 0.11, lift + 0.25), (0, 0, 0), "pole", key=birth, death=death, mode=1,
                    absolute=True)
            if k == 0:
                continue
            if not skipped(a2):
                lay.add((x, y, zl - 0.05), (0.09, 0.09, seg + 0.2), (0, math.pi / 2, yaw), "pole",
                        key=birth + 0.001, death=death, mode=2, absolute=True)
                mx, my = (x + x2) / 2, (y + y2) / 2
                if rng.random() < 0.8:
                    for bd in range(2):
                        rr = radius + 0.35 + (bd + 0.5) * (dist - 0.3) / 2
                        rx, ry = cx + rr * math.cos(ang + math.pi / nb), cy + rr * math.sin(ang + math.pi / nb)
                        lay.add((rx, ry, zl + 0.02), (seg * 0.9, 0.24, 0.045), (0, 0, yaw), "plank",
                                key=birth + 0.003, death=death - 0.005, mode=2, absolute=True)
            px, py = cx + (radius - 0.3) * math.cos(ang), cy + (radius - 0.3) * math.sin(ang)
            lay.add((px, py, zl - 0.12), (0.09, 0.09, dist + 0.4), (0, math.pi / 2, ang), "pole",
                    key=birth + 0.002, death=death, mode=2, absolute=True)
    return lay


# ---------------------------------------------------------------- earthworks
def trench(lay, pts, width, *, seg=1.2, key_offset=0.0, mound_side=1):
    """Foundation trench along a polyline: dark cut + spoil mounds beside it."""
    rng = lay.rng
    pts = [np.asarray(p, float) for p in pts]
    total = 0.0
    segs = []
    for p, q in zip(pts[:-1], pts[1:]):
        l = float(np.linalg.norm(q - p))
        segs.append((p, q, l, total))
        total += l
    for p, q, l, s0 in segs:
        u = (q - p) / l
        n = np.array([u[1], -u[0]])
        yaw = math.atan2(u[1], u[0])
        m = max(1, int(l // seg))
        for i in range(m):
            s = (i + 0.5) * l / m
            c = p + u * s
            k = (s0 + s) / total + key_offset
            lay.add((c[0], c[1], -0.02), (l / m + 0.05, width, 0.06), (0, 0, yaw), "trench", key=k, mode=1)
            mc = c + n * mound_side * (width / 2 + 0.9 + rng.uniform(-0.2, 0.3))
            lay.add((mc[0], mc[1], -0.05), (l / m * rng.uniform(1.0, 1.5), rng.uniform(1.2, 1.8), rng.uniform(0.5, 0.9)),
                    (0, 0, yaw + rng.normal(0, 0.15)), "mound", key=k + 0.002, mode=1)
    return total


def foundation(lay, pts, width, depth=1.2, *, key_offset=0.0, above=0.25):
    """Large rough-dressed footing stones filling the trench (two courses)."""
    rng = lay.rng
    pts = [np.asarray(p, float) for p in pts]
    total = sum(float(np.linalg.norm(q - p)) for p, q in zip(pts[:-1], pts[1:]))
    acc = 0.0
    for p, q in zip(pts[:-1], pts[1:]):
        l = float(np.linalg.norm(q - p))
        u = (q - p) / l
        n = np.array([u[1], -u[0]])
        yaw = math.atan2(u[1], u[0])
        for ci, (zc, h) in enumerate(((-depth, depth * 0.55), (-depth * 0.45, depth * 0.45 + above))):
            s = 0.0
            while s < l - 0.1:
                bl = min(rng.uniform(1.0, 1.6), l - s)
                for w in (-1, 1):
                    c = p + u * (s + bl / 2) + n * w * width / 4
                    lay.add((c[0], c[1], zc + h / 2), (bl - 0.03, width / 2 - 0.03, h - 0.02),
                            (0, 0, yaw + rng.normal(0, 0.01)), "found",
                            key=ci * 0.5 + 0.5 * (acc + s) / total + key_offset)
                s += bl
        acc += l
    return total


# ---------------------------------------------------------------- roofs
def gable_roof(lay, x0, x1, y0, y1, eave_z, ridge_h, *, axis="x", cover="slate", overhang=0.5,
               truss_step=0.9, key_offset=0.0, lean_to=False, high_side=1):
    """Timber roof: trusses first, then covering laid in rows from eave to ridge.

    axis: ridge direction. lean_to: single pitch rising toward high_side (+1/-1).
    Keys: trusses 0..1, covering 1..2 (+key_offset) — use relative keys.
    """
    rng = lay.rng
    if axis == "x":
        L0, L1, W0, W1 = x0 - overhang, x1 + overhang, y0, y1
    else:
        L0, L1, W0, W1 = y0 - overhang, y1 + overhang, x0, x1
    span = W1 - W0
    cw = 0.5 * (W0 + W1)

    def P(l, w, z):
        return (l, w, z) if axis == "x" else (w, l, z)

    yaw = 0.0 if axis == "x" else math.pi / 2
    slopes = []
    if lean_to:
        run = span + overhang
        ang = math.atan2(ridge_h, run)
        lo = W0 - overhang if high_side > 0 else W1 + overhang
        slopes.append((lo, high_side, run, ang))
    else:
        run = span / 2 + overhang
        ang = math.atan2(ridge_h, span / 2)
        slopes.append((W0 - overhang, +1, run, ang))
        slopes.append((W1 + overhang, -1, run, ang))
    # trusses / rafters
    n_tr = max(2, int((L1 - L0) / truss_step))
    for i in range(n_tr + 1):
        l = L0 + overhang * 0.6 + i * (L1 - L0 - overhang * 1.2) / n_tr
        k = i / n_tr * 0.9
        for (w_lo, sgn, run, ang) in slopes:
            rl = run / math.cos(ang)
            wm = w_lo + sgn * run / 2
            zm = eave_z + (run / 2 - overhang) * math.tan(ang) if not lean_to else eave_z + (run / 2 - overhang) * math.tan(ang)
            rot = (sgn * ang, 0, yaw) if axis == "x" else (0, -sgn * ang, 0)
            # rafter: beam along W direction tilted
            size = (0.14, rl, 0.18) if axis == "x" else (rl, 0.14, 0.18)
            lay.add(P(l, wm, zm), size, rot, "beam", key=k + key_offset)
        if not lean_to:
            # tie beam
            size = (0.2, span, 0.22) if axis == "x" else (span, 0.2, 0.22)
            lay.add(P(l, cw, eave_z + 0.1), size, (0, 0, 0), "beam", key=k + key_offset + 0.01)
    # ridge beam / wall plates
    size = (L1 - L0, 0.2, 0.2) if axis == "x" else (0.2, L1 - L0, 0.2)
    top_w = cw if not lean_to else (W1 if high_side > 0 else W0)
    lay.add(P(0.5 * (L0 + L1), top_w, eave_z + ridge_h), size, (0, 0, 0), "beam", key=0.95 + key_offset)
    # covering rows
    for (w_lo, sgn, run, ang) in slopes:
        rl = run / math.cos(ang)
        rows = max(3, int(rl / (0.32 if cover == "slate" else 0.6)))
        for r in range(rows):
            f = (r + 0.5) / rows
            w = w_lo + sgn * f * run
            z = eave_z - overhang * math.tan(ang) + f * run * math.tan(ang) + 0.14
            seg_n = max(1, int((L1 - L0) / 3.0))
            for sgi in range(seg_n):
                l = L0 + (sgi + 0.5) * (L1 - L0) / seg_n
                th = 0.05 if cover == "slate" else 0.28
                size = ((L1 - L0) / seg_n + 0.02, rl / rows * 1.25, th) if axis == "x" else (rl / rows * 1.25, (L1 - L0) / seg_n + 0.02, th)
                rot = (sgn * ang, 0, 0) if axis == "x" else (0, -sgn * ang, 0)
                lay.add(P(l, w, z), size, rot, cover, key=1.0 + f + 0.15 * sgi / seg_n + key_offset, mode=2,
                        tint=None)
    return lay


def stair(lay, start, direction, rise, n_steps, width, *, key_offset=0.0, step_run=None):
    """Straight stone stair (e.g. up the inner face of a curtain wall)."""
    rng = lay.rng
    sx, sy = start
    dx, dy = direction
    run = step_run or 0.32
    h = rise / n_steps
    yaw = math.atan2(dy, dx)
    for i in range(n_steps):
        cx, cy = sx + dx * (i + 0.5) * run, sy + dy * (i + 0.5) * run
        # solid stair mass below each tread
        zt = (i + 1) * h
        lay.add((cx, cy, zt / 2), (run - GAP, width, zt), (0, 0, yaw), "rubble", key=key_offset + i / n_steps)
        lay.add((cx, cy, zt - 0.06), (run + 0.02, width + 0.04, 0.12), (0, 0, yaw), "slab",
                key=key_offset + i / n_steps + 0.01)
    return lay
