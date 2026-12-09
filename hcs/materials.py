"""Procedural PBR material library.

All materials are fully procedural (no external textures needed) so the system
runs anywhere. Every material is routed through the shared `HCS_Fog` group which
adds distance-based aerial perspective (haze) — keyframe its colour/density from
the timeline via fog_set().

Per-instance variation: Geometry-Nodes instances carry a `tint` attribute
(0..1) which stone materials read with an Instancer attribute node.
"""
import bpy

_CACHE = {}


def _n(nt, typ, loc=(0, 0), **props):
    n = nt.nodes.new(typ)
    n.location = loc
    for k, v in props.items():
        setattr(n, k, v)
    return n


# ----------------------------------------------------------------- fog group
def fog_group():
    ng = bpy.data.node_groups.get("HCS_Fog")
    if ng:
        return ng
    ng = bpy.data.node_groups.new("HCS_Fog", 'ShaderNodeTree')
    ng.interface.new_socket("Shader", in_out='INPUT', socket_type='NodeSocketShader')
    ng.interface.new_socket("Shader", in_out='OUTPUT', socket_type='NodeSocketShader')
    nt = ng
    L = nt.links.new
    gi = _n(nt, 'NodeGroupInput', (-800, 0))
    go = _n(nt, 'NodeGroupOutput', (600, 0))
    cam = _n(nt, 'ShaderNodeCameraData', (-800, -200))
    start = _n(nt, 'ShaderNodeValue', (-800, -400)); start.name = "FogStart"
    start.outputs[0].default_value = 60.0
    scale = _n(nt, 'ShaderNodeValue', (-800, -500)); scale.name = "FogScale"
    scale.outputs[0].default_value = 700.0
    mx = _n(nt, 'ShaderNodeValue', (-800, -600)); mx.name = "FogMax"
    mx.outputs[0].default_value = 0.85
    sub = _n(nt, 'ShaderNodeMath', (-600, -250), operation='SUBTRACT')
    L(cam.outputs['View Distance'], sub.inputs[0]); L(start.outputs[0], sub.inputs[1])
    mx0 = _n(nt, 'ShaderNodeMath', (-450, -250), operation='MAXIMUM')
    mx0.inputs[1].default_value = 0.0
    L(sub.outputs[0], mx0.inputs[0])
    div = _n(nt, 'ShaderNodeMath', (-300, -250), operation='DIVIDE')
    L(mx0.outputs[0], div.inputs[0]); L(scale.outputs[0], div.inputs[1])
    neg = _n(nt, 'ShaderNodeMath', (-150, -250), operation='MULTIPLY')
    neg.inputs[1].default_value = -1.0
    L(div.outputs[0], neg.inputs[0])
    ex = _n(nt, 'ShaderNodeMath', (0, -250), operation='EXPONENT')
    L(neg.outputs[0], ex.inputs[0])
    one = _n(nt, 'ShaderNodeMath', (150, -250), operation='SUBTRACT')
    one.inputs[0].default_value = 1.0
    L(ex.outputs[0], one.inputs[1])
    fac = _n(nt, 'ShaderNodeMath', (300, -250), operation='MULTIPLY')
    L(one.outputs[0], fac.inputs[0]); L(mx.outputs[0], fac.inputs[1])
    col = _n(nt, 'ShaderNodeRGB', (0, -450)); col.name = "FogColor"
    col.outputs[0].default_value = (0.62, 0.70, 0.82, 1)
    em = _n(nt, 'ShaderNodeEmission', (200, -450))
    L(col.outputs[0], em.inputs['Color'])
    st = _n(nt, 'ShaderNodeValue', (0, -600)); st.name = "FogBright"
    st.outputs[0].default_value = 1.0
    L(st.outputs[0], em.inputs['Strength'])
    mix = _n(nt, 'ShaderNodeMixShader', (420, 0))
    L(fac.outputs[0], mix.inputs[0])
    L(gi.outputs[0], mix.inputs[1])
    L(em.outputs[0], mix.inputs[2])
    L(mix.outputs[0], go.inputs[0])
    return ng


def fog_set(frame, color=None, start=None, scale=None, maxf=None, bright=None):
    ng = fog_group()
    nodes = ng.nodes
    if color is not None:
        nodes["FogColor"].outputs[0].default_value = (*color[:3], 1)
        nodes["FogColor"].outputs[0].keyframe_insert("default_value", frame=frame)
    for name, val in (("FogStart", start), ("FogScale", scale), ("FogMax", maxf), ("FogBright", bright)):
        if val is not None:
            nodes[name].outputs[0].default_value = val
            nodes[name].outputs[0].keyframe_insert("default_value", frame=frame)


# ----------------------------------------------------------------- builder
class MatBuilder:
    def __init__(self, name):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        self.m = m
        self.nt = m.node_tree
        self.nt.nodes.clear()
        self.L = self.nt.links.new
        self.out = _n(self.nt, 'ShaderNodeOutputMaterial', (1200, 0))
        self.fog = _n(self.nt, 'ShaderNodeGroup', (1000, 0))
        self.fog.node_tree = fog_group()
        self.bsdf = _n(self.nt, 'ShaderNodeBsdfPrincipled', (700, 0))
        self.L(self.bsdf.outputs[0], self.fog.inputs[0])
        self.L(self.fog.outputs[0], self.out.inputs['Surface'])

    def node(self, typ, loc=(0, 0), **props):
        return _n(self.nt, typ, loc, **props)

    def coord(self, kind='Object', loc=(-1400, 0)):
        tc = self.node('ShaderNodeTexCoord', loc)
        return tc.outputs[kind]

    def noise(self, vec, scale=5.0, detail=3.0, rough=0.5, loc=(-900, 0), dims='3D'):
        n = self.node('ShaderNodeTexNoise', loc, noise_dimensions=dims)
        n.inputs['Scale'].default_value = scale
        n.inputs['Detail'].default_value = detail
        n.inputs['Roughness'].default_value = rough
        if vec is not None:
            self.L(vec, n.inputs['Vector'])
        return n

    def voronoi(self, vec, scale=5.0, feature='F1', loc=(-900, 0), dist='EUCLIDEAN'):
        n = self.node('ShaderNodeTexVoronoi', loc, feature=feature, distance=dist)
        n.inputs['Scale'].default_value = scale
        if vec is not None:
            self.L(vec, n.inputs['Vector'])
        return n

    def ramp(self, fac, stops, loc=(-400, 0)):
        r = self.node('ShaderNodeValToRGB', loc)
        el = r.color_ramp.elements
        while len(el) > 1:
            el.remove(el[-1])
        el[0].position, el[0].color = stops[0][0], (*stops[0][1], 1)
        for p, c in stops[1:]:
            e = el.new(p)
            e.color = (*c, 1)
        self.L(fac, r.inputs['Fac'])
        return r

    def mixc(self, fac, a, b, loc=(-200, 0), blend='MIX'):
        m = self.node('ShaderNodeMix', loc, data_type='RGBA', blend_type=blend)
        if isinstance(fac, (int, float)):
            m.inputs['Factor'].default_value = fac
        else:
            self.L(fac, m.inputs['Factor'])
        for sock, v in (('A', a), ('B', b)):
            if isinstance(v, tuple):
                m.inputs[sock].default_value = (*v[:3], 1)
            else:
                self.L(v, m.inputs[sock])
        return m.outputs['Result']

    def bump(self, height, strength=0.3, dist=0.02, loc=(400, -400)):
        b = self.node('ShaderNodeBump', loc)
        b.inputs['Strength'].default_value = strength
        b.inputs['Distance'].default_value = dist
        self.L(height, b.inputs['Height'])
        self.L(b.outputs['Normal'], self.bsdf.inputs['Normal'])
        return b

    def set(self, **kw):
        names = {'base': 'Base Color', 'rough': 'Roughness', 'metal': 'Metallic',
                 'spec': 'Specular IOR Level', 'sss': 'Subsurface Weight',
                 'sss_r': 'Subsurface Radius', 'trans': 'Transmission Weight',
                 'alpha': 'Alpha', 'emit': 'Emission Color', 'emit_s': 'Emission Strength',
                 'coat': 'Coat Weight', 'sheen': 'Sheen Weight'}
        for k, v in kw.items():
            sock = self.bsdf.inputs[names[k]]
            if isinstance(v, bpy.types.NodeSocket):
                self.L(v, sock)
            elif isinstance(v, tuple) and len(v) == 3 and k in ('base', 'emit'):
                sock.default_value = (*v, 1)
            else:
                sock.default_value = v
        return self


def instancer_attr(mb, name, loc=(-1200, 300)):
    a = mb.node('ShaderNodeAttribute', loc, attribute_type='INSTANCER', attribute_name=name)
    return a


# ----------------------------------------------------------------- materials
def stone(name="Stone_Ashlar", base=(0.46, 0.42, 0.355), dark=(0.30, 0.27, 0.225),
          light=(0.58, 0.54, 0.46), scale=1.0, instanced=True, moss=0.0, edges=True):
    """Dressed limestone / sandstone ashlar.

    Noise is sampled in world space (unique per block); the instance's local
    (Object) coordinates give a chamfer/edge mask so every block gets darker,
    slightly eroded arrises and the joints read like lime mortar lines.
    Per-instance colour shift comes from the GN `tint` attribute.
    """
    key = name
    if key in _CACHE:
        return _CACHE[key]
    mb = MatBuilder(name)
    geo = mb.node('ShaderNodeNewGeometry', (-1500, 0))
    pos = geo.outputs['Position']
    obj = mb.coord('Object', (-1500, -500))
    n1 = mb.noise(pos, scale=1.6 * scale, detail=3, rough=0.55, loc=(-1000, 200))
    n2 = mb.noise(pos, scale=14 * scale, detail=2, rough=0.6, loc=(-1000, -100))
    if instanced:
        tint = instancer_attr(mb, "tint").outputs['Fac']
    else:
        tint = mb.noise(pos, scale=0.7, detail=1, loc=(-1200, 400)).outputs['Fac']
    c_ramp = mb.ramp(tint, [(0.0, dark), (0.45, base), (1.0, light)], loc=(-600, 300))
    c_noise = mb.ramp(n1.outputs['Fac'], [(0.3, (0.74, 0.74, 0.74)), (0.7, (1.1, 1.07, 1.02))], loc=(-600, 100))
    col = mb.mixc(1.0, c_ramp.outputs[0], c_noise.outputs[0], loc=(-300, 250), blend='MULTIPLY')
    pit = mb.ramp(n2.outputs['Fac'], [(0.35, (0.80, 0.80, 0.80)), (0.65, (1.0, 1.0, 1.0))], loc=(-600, -100))
    col = mb.mixc(1.0, col, pit.outputs[0], loc=(-100, 150), blend='MULTIPLY')
    # edge mask from local unit-cube coordinates (x = length, z = height)
    sep = mb.node('ShaderNodeSeparateXYZ', (-1300, -500))
    mb.L(obj, sep.inputs[0])
    ax = mb.node('ShaderNodeMath', (-1100, -450), operation='ABSOLUTE')
    az = mb.node('ShaderNodeMath', (-1100, -600), operation='ABSOLUTE')
    mb.L(sep.outputs['X'], ax.inputs[0]); mb.L(sep.outputs['Z'], az.inputs[0])
    mxe = mb.node('ShaderNodeMath', (-950, -520), operation='MAXIMUM')
    mb.L(ax.outputs[0], mxe.inputs[0]); mb.L(az.outputs[0], mxe.inputs[1])
    # break the edge with noise so arrises look worn
    en = mb.node('ShaderNodeMath', (-800, -520), operation='MULTIPLY_ADD')
    mb.L(n2.outputs['Fac'], en.inputs[0]); en.inputs[1].default_value = 0.06
    mb.L(mxe.outputs[0], en.inputs[2])
    edge = mb.node('ShaderNodeMapRange', (-650, -520))
    edge.inputs['From Min'].default_value = 0.43
    edge.inputs['From Max'].default_value = 0.53
    mb.L(en.outputs[0], edge.inputs['Value'])
    if edges:
        col = mb.mixc(edge.outputs[0], col, (0.17, 0.15, 0.13), loc=(100, 100))
    else:   # props: arbitrary object coordinates -> no unit-cube edge mask
        edge.inputs['From Min'].default_value = 50.0
        edge.inputs['From Max'].default_value = 51.0
    if moss > 0:
        mn = mb.noise(pos, scale=1.3, detail=4, loc=(-1000, -800))
        mm = mb.ramp(mn.outputs['Fac'], [(0.55, (0, 0, 0)), (0.75, (1, 1, 1))], loc=(-600, -800))
        mf = mb.node('ShaderNodeMath', (-300, -800), operation='MULTIPLY')
        mf.inputs[1].default_value = moss
        mb.L(mm.outputs[0], mf.inputs[0])
        col = mb.mixc(mf.outputs[0], col, (0.20, 0.24, 0.12), loc=(250, 150))
    mb.set(base=col, rough=0.88, spec=0.3)
    h = mb.node('ShaderNodeMath', (100, -300), operation='MULTIPLY_ADD')
    mb.L(n2.outputs['Fac'], h.inputs[0]); h.inputs[1].default_value = 0.5
    mb.L(n1.outputs['Fac'], h.inputs[2])
    h2 = mb.node('ShaderNodeMath', (250, -300), operation='MULTIPLY_ADD')
    mb.L(edge.outputs[0], h2.inputs[0]); h2.inputs[1].default_value = -1.2
    mb.L(h.outputs[0], h2.inputs[2])
    mb.bump(h2.outputs[0], strength=0.4, dist=0.02)
    _CACHE[key] = mb.m
    return mb.m


def rubble(name="Stone_Rubble"):
    """Rubble core / foundation: irregular stones bedded in lime mortar."""
    if name in _CACHE:
        return _CACHE[name]
    mb = MatBuilder(name)
    co = mb.node('ShaderNodeNewGeometry', (-1400, 0)).outputs['Position']
    vor = mb.voronoi(co, scale=3.2, feature='DISTANCE_TO_EDGE', loc=(-1000, 0))
    vcol = mb.voronoi(co, scale=3.2, feature='F1', loc=(-1000, 300))
    edge = mb.ramp(vor.outputs['Distance'], [(0.0, (0, 0, 0)), (0.06, (1, 1, 1))], loc=(-700, 0))
    stc = mb.ramp(vcol.outputs['Color'], [(0.0, (0.30, 0.28, 0.25)), (0.5, (0.47, 0.44, 0.39)), (1.0, (0.58, 0.55, 0.49))], loc=(-700, 300))
    n = mb.noise(co, scale=12, detail=2, loc=(-1000, -300))
    col = mb.mixc(edge.outputs[0], (0.66, 0.63, 0.57), stc.outputs[0], loc=(-300, 200))
    nm = mb.ramp(n.outputs['Fac'], [(0.3, (0.85, 0.85, 0.85)), (0.7, (1.05, 1.05, 1.05))], loc=(-700, -300))
    col = mb.mixc(1.0, col, nm.outputs[0], loc=(-100, 100), blend='MULTIPLY')
    mb.set(base=col, rough=0.92, spec=0.3)
    mb.bump(edge.outputs[0], strength=0.5, dist=0.03)
    _CACHE[name] = mb.m
    return mb.m


def rock(name="Rock_Quarry"):
    """Natural bedrock with horizontal strata (quarry faces, outcrops)."""
    if name in _CACHE:
        return _CACHE[name]
    mb = MatBuilder(name)
    co = mb.coord('Object')
    n = mb.noise(co, scale=0.8, detail=5, rough=0.6, loc=(-1200, 100))
    wave = mb.node('ShaderNodeTexWave', (-900, 300), wave_type='BANDS', bands_direction='Z')
    wave.inputs['Scale'].default_value = 1.4
    wave.inputs['Distortion'].default_value = 4.0
    wave.inputs['Detail'].default_value = 2.0
    mb.L(co, wave.inputs['Vector'])
    strata = mb.ramp(wave.outputs['Fac'], [(0.0, (0.30, 0.27, 0.22)), (0.5, (0.44, 0.40, 0.33)), (1.0, (0.37, 0.34, 0.29))], loc=(-600, 300))
    nm = mb.ramp(n.outputs['Fac'], [(0.3, (0.7, 0.7, 0.7)), (0.75, (1.1, 1.08, 1.04))], loc=(-600, 0))
    col = mb.mixc(1.0, strata.outputs[0], nm.outputs[0], loc=(-300, 200), blend='MULTIPLY')
    mb.set(base=col, rough=0.9, spec=0.3)
    mb.bump(n.outputs['Fac'], strength=0.6, dist=0.08)
    _CACHE[name] = mb.m
    return mb.m


def soil(name="Soil", base=(0.24, 0.17, 0.11), wet=0.0):
    if name in _CACHE:
        return _CACHE[name]
    mb = MatBuilder(name)
    co = mb.coord('Object')
    n = mb.noise(co, scale=3.0, detail=4, loc=(-1000, 100))
    n2 = mb.noise(co, scale=40.0, detail=2, loc=(-1000, -200))
    r = mb.ramp(n.outputs['Fac'], [(0.3, tuple(c * 0.7 for c in base)), (0.7, tuple(min(1, c * 1.35) for c in base))], loc=(-600, 100))
    mb.set(base=r.outputs[0], rough=0.95 - wet * 0.4, spec=0.3)
    h = mb.node('ShaderNodeMath', (-400, -200), operation='ADD')
    mb.L(n.outputs['Fac'], h.inputs[0]); mb.L(n2.outputs['Fac'], h.inputs[1])
    mb.bump(h.outputs[0], strength=0.5, dist=0.03)
    _CACHE[name] = mb.m
    return mb.m


def terrain(name="Terrain"):
    """Grass/meadow blended with bare earth by vertex attribute `dirt` (0..1)
    and `rock` (0..1)."""
    if name in _CACHE:
        return _CACHE[name]
    mb = MatBuilder(name)
    co = mb.coord('Object')
    at = mb.node('ShaderNodeAttribute', (-1300, 600), attribute_type='GEOMETRY', attribute_name="dirt")
    atr = mb.node('ShaderNodeAttribute', (-1300, 800), attribute_type='GEOMETRY', attribute_name="rockm")
    nbig = mb.noise(co, scale=0.035, detail=4, rough=0.55, loc=(-1100, 300))
    nmid = mb.noise(co, scale=0.6, detail=3, loc=(-1100, 0))
    nfine = mb.noise(co, scale=9.0, detail=2, loc=(-1100, -300))
    grass = mb.ramp(nbig.outputs['Fac'], [(0.30, (0.075, 0.115, 0.030)), (0.52, (0.135, 0.175, 0.050)), (0.72, (0.21, 0.21, 0.085))], loc=(-700, 300))
    gmod = mb.ramp(nmid.outputs['Fac'], [(0.35, (0.80, 0.80, 0.80)), (0.65, (1.12, 1.10, 1.0))], loc=(-700, 100))
    gcol = mb.mixc(1.0, grass.outputs[0], gmod.outputs[0], loc=(-450, 250), blend='MULTIPLY')
    dirtc = mb.ramp(nmid.outputs['Fac'], [(0.3, (0.20, 0.145, 0.095)), (0.7, (0.33, 0.25, 0.17))], loc=(-700, -100))
    # dirt mask: attribute + noise breakup
    dm = mb.node('ShaderNodeMath', (-700, 600), operation='MULTIPLY_ADD')
    mb.L(nfine.outputs['Fac'], dm.inputs[0]); dm.inputs[1].default_value = 0.6
    mb.L(at.outputs['Fac'], dm.inputs[2])
    dmr = mb.node('ShaderNodeMapRange', (-500, 600))
    dmr.inputs['From Min'].default_value = 0.55
    dmr.inputs['From Max'].default_value = 0.95
    mb.L(dm.outputs[0], dmr.inputs['Value'])
    col = mb.mixc(dmr.outputs[0], gcol, dirtc.outputs[0], loc=(-250, 300))
    rockc = mb.ramp(nmid.outputs['Fac'], [(0.3, (0.36, 0.34, 0.31)), (0.7, (0.55, 0.52, 0.47))], loc=(-700, -350))
    col = mb.mixc(atr.outputs['Fac'], col, rockc.outputs[0], loc=(-50, 300))
    fine = mb.ramp(nfine.outputs['Fac'], [(0.3, (0.85, 0.85, 0.85)), (0.7, (1.08, 1.08, 1.08))], loc=(-450, -500))
    col = mb.mixc(1.0, col, fine.outputs[0], loc=(150, 300), blend='MULTIPLY')
    rough = mb.node('ShaderNodeMapRange', (200, -100))
    rough.inputs['To Min'].default_value = 0.88
    rough.inputs['To Max'].default_value = 0.97
    mb.L(dmr.outputs[0], rough.inputs['Value'])
    mb.set(base=col, rough=rough.outputs[0], spec=0.15)
    h = mb.node('ShaderNodeMath', (200, -400), operation='ADD')
    mb.L(nfine.outputs['Fac'], h.inputs[0]); mb.L(nmid.outputs['Fac'], h.inputs[1])
    mb.bump(h.outputs[0], strength=0.45, dist=0.05)
    _CACHE[name] = mb.m
    return mb.m


def timber(name="Timber", base=(0.24, 0.16, 0.095), weathered=0.3):
    """Hewn oak / pine with grain along local X."""
    if name in _CACHE:
        return _CACHE[name]
    mb = MatBuilder(name)
    co = mb.coord('Object')
    mp = mb.node('ShaderNodeMapping', (-1200, 0))
    mp.inputs['Scale'].default_value = (0.15, 1.0, 1.0)
    mb.L(co, mp.inputs['Vector'])
    wave = mb.node('ShaderNodeTexWave', (-950, 100), wave_type='RINGS')
    wave.inputs['Scale'].default_value = 6.0
    wave.inputs['Distortion'].default_value = 6.0
    wave.inputs['Detail'].default_value = 2.0
    mb.L(mp.outputs[0], wave.inputs['Vector'])
    n = mb.noise(co, scale=4.0, detail=3, loc=(-950, -200))
    dark = tuple(c * 0.55 for c in base)
    lite = tuple(min(1, c * 1.35 + weathered * 0.12) for c in base)
    r = mb.ramp(wave.outputs['Fac'], [(0.0, dark), (0.5, base), (1.0, lite)], loc=(-600, 100))
    nm = mb.ramp(n.outputs['Fac'], [(0.3, (0.8, 0.8, 0.8)), (0.7, (1.1, 1.1, 1.1))], loc=(-600, -150))
    col = mb.mixc(1.0, r.outputs[0], nm.outputs[0], loc=(-300, 50), blend='MULTIPLY')
    if weathered > 0:
        col = mb.mixc(weathered * 0.5, col, (0.42, 0.40, 0.36), loc=(-100, 50))
    mb.set(base=col, rough=0.8, spec=0.3)
    mb.bump(wave.outputs['Fac'], strength=0.25, dist=0.01)
    _CACHE[name] = mb.m
    return mb.m


def simple(name, color, rough=0.8, metal=0.0, noise=0.15, nscale=8.0, sheen=0.0, sss=0.0):
    """Generic noisy dielectric (cloth, rope, iron, leather...)."""
    if name in _CACHE:
        return _CACHE[name]
    mb = MatBuilder(name)
    co = mb.coord('Object')
    n = mb.noise(co, scale=nscale, detail=3, loc=(-900, 0))
    lo = tuple(c * (1 - noise) for c in color)
    hi = tuple(min(1, c * (1 + noise)) for c in color)
    r = mb.ramp(n.outputs['Fac'], [(0.3, lo), (0.7, hi)], loc=(-600, 0))
    mb.set(base=r.outputs[0], rough=rough, metal=metal, sheen=sheen)
    if sss:
        mb.set(sss=sss, sss_r=(1.0, 0.35, 0.2))
    mb.bump(n.outputs['Fac'], strength=0.15, dist=0.005)
    _CACHE[name] = mb.m
    return mb.m


def skin(name="Skin", tone=(0.62, 0.43, 0.33)):
    if name in _CACHE:
        return _CACHE[name]
    mb = MatBuilder(name)
    co = mb.coord('Object')
    n = mb.noise(co, scale=40, detail=2, loc=(-900, 0))
    r = mb.ramp(n.outputs['Fac'], [(0.3, tuple(c * 0.92 for c in tone)), (0.7, tone)], loc=(-600, 0))
    mb.set(base=r.outputs[0], rough=0.55, sss=0.12, sss_r=(1.0, 0.35, 0.2), spec=0.4)
    _CACHE[name] = mb.m
    return mb.m


def wattle(name="Wattle"):
    """Woven hazel rods (stall partitions, fences): horizontal bands, brown."""
    if name in _CACHE:
        return _CACHE[name]
    mb = MatBuilder(name)
    co = mb.coord('Object')
    wave = mb.node('ShaderNodeTexWave', (-900, 300), wave_type='BANDS', bands_direction='Z')
    wave.inputs['Scale'].default_value = 9.0
    wave.inputs['Distortion'].default_value = 1.5
    mb.L(co, wave.inputs['Vector'])
    n = mb.noise(co, scale=25.0, detail=3, loc=(-900, 0))
    r = mb.ramp(wave.outputs['Fac'], [(0.0, (0.07, 0.05, 0.03)), (0.35, (0.24, 0.17, 0.10)), (1.0, (0.33, 0.24, 0.14))], loc=(-600, 300))
    nm = mb.ramp(n.outputs['Fac'], [(0.3, (0.8, 0.8, 0.8)), (0.7, (1.1, 1.1, 1.1))], loc=(-600, 0))
    col = mb.mixc(1.0, r.outputs[0], nm.outputs[0], loc=(-300, 200), blend='MULTIPLY')
    mb.set(base=col, rough=0.9, spec=0.25)
    mb.bump(wave.outputs['Fac'], strength=0.6, dist=0.02)
    _CACHE[name] = mb.m
    return mb.m


def thatch(name="Thatch"):
    if name in _CACHE:
        return _CACHE[name]
    mb = MatBuilder(name)
    co = mb.coord('Object')
    mp = mb.node('ShaderNodeMapping', (-1200, 0))
    mp.inputs['Scale'].default_value = (40.0, 40.0, 1.2)
    mb.L(co, mp.inputs['Vector'])
    n = mb.noise(mp.outputs[0], scale=3.0, detail=4, rough=0.7, loc=(-900, 0))
    r = mb.ramp(n.outputs['Fac'], [(0.25, (0.20, 0.12, 0.05)), (0.55, (0.44, 0.29, 0.12)), (0.8, (0.56, 0.41, 0.21))], loc=(-600, 0))
    mb.set(base=r.outputs[0], rough=0.95, spec=0.2)
    mb.bump(n.outputs['Fac'], strength=0.8, dist=0.03)
    _CACHE[name] = mb.m
    return mb.m


def slate(name="Slate_Roof"):
    if name in _CACHE:
        return _CACHE[name]
    mb = MatBuilder(name)
    co = mb.coord('Object')
    # rows of slates: brick texture
    br = mb.node('ShaderNodeTexBrick', (-900, 0))
    br.inputs['Scale'].default_value = 1.0
    br.inputs['Mortar Size'].default_value = 0.012
    br.inputs['Brick Width'].default_value = 0.30
    br.inputs['Row Height'].default_value = 0.16
    br.inputs['Color1'].default_value = (0.13, 0.14, 0.16, 1)
    br.inputs['Color2'].default_value = (0.20, 0.21, 0.23, 1)
    br.inputs['Mortar'].default_value = (0.05, 0.05, 0.05, 1)
    mb.L(co, br.inputs['Vector'])
    mb.set(base=br.outputs['Color'], rough=0.55, spec=0.5)
    mb.bump(br.outputs['Fac'], strength=0.6, dist=0.01)
    _CACHE[name] = mb.m
    return mb.m


def leaves(name="Leaves", base=(0.10, 0.17, 0.05)):
    if name in _CACHE:
        return _CACHE[name]
    mb = MatBuilder(name)
    co = mb.coord('Object')
    tint = instancer_attr(mb, "tint", loc=(-1200, 400)).outputs['Fac']
    n = mb.noise(co, scale=3.0, detail=3, loc=(-900, 0))
    vor = mb.voronoi(co, scale=9.0, loc=(-900, -300))
    r = mb.ramp(n.outputs['Fac'], [(0.3, tuple(c * 0.55 for c in base)), (0.7, tuple(min(1, c * 1.5) for c in base))], loc=(-600, 0))
    tr = mb.ramp(tint, [(0.0, (0.80, 0.85, 0.75)), (1.0, (1.15, 1.05, 0.85))], loc=(-600, 300))
    col = mb.mixc(1.0, r.outputs[0], tr.outputs[0], loc=(-300, 100), blend='MULTIPLY')
    mb.set(base=col, rough=0.75, sss=0.15, sss_r=(0.4, 1.0, 0.2), sheen=0.3)
    mb.bump(vor.outputs['Distance'], strength=0.9, dist=0.08)
    _CACHE[name] = mb.m
    return mb.m


def water(name="Water"):
    if name in _CACHE:
        return _CACHE[name]
    mb = MatBuilder(name)
    co = mb.coord('Object')
    n = mb.noise(co, scale=0.6, detail=3, loc=(-900, 0))
    mb.set(base=(0.03, 0.06, 0.06), rough=0.06, spec=0.6)
    mb.bump(n.outputs['Fac'], strength=0.15, dist=0.1)
    _CACHE[name] = mb.m
    return mb.m


def emissive(name, color, strength=1.0):
    if name in _CACHE:
        return _CACHE[name]
    mb = MatBuilder(name)
    mb.set(base=(0, 0, 0), emit=color, emit_s=strength)
    _CACHE[name] = mb.m
    return mb.m


def library():
    """Instantiate the standard palette (cached)."""
    return dict(
        ashlar=stone(),
        ashlar_prop=stone("Stone_Ashlar_Prop", instanced=False, edges=False),
        ashlar_dark=stone("Stone_Ashlar_Dark", base=(0.46, 0.43, 0.38), dark=(0.30, 0.28, 0.25), light=(0.58, 0.54, 0.48)),
        rubble=rubble(),
        rock=rock(),
        soil=soil(),
        soil_dark=soil("Soil_Dark", base=(0.14, 0.10, 0.07)),
        mortar=simple("Lime_Mortar", (0.74, 0.71, 0.64), rough=0.95, noise=0.1, nscale=30),
        timber=timber(),
        timber_fresh=timber("Timber_Fresh", base=(0.40, 0.28, 0.16), weathered=0.1),
        timber_dark=timber("Timber_Dark", base=(0.22, 0.15, 0.09), weathered=0.4),
        rope=simple("Rope", (0.52, 0.42, 0.28), rough=0.9, noise=0.25, nscale=60),
        iron=simple("Iron", (0.16, 0.16, 0.17), rough=0.55, metal=1.0, noise=0.3),
        leather=simple("Leather", (0.13, 0.08, 0.045), rough=0.6, noise=0.2),
        linen=simple("Cloth_Linen", (0.58, 0.53, 0.43), rough=0.9, sheen=0.12, nscale=60),
        wool_brown=simple("Cloth_WoolBrown", (0.28, 0.19, 0.11), rough=0.95, sheen=0.12, nscale=60),
        wool_red=simple("Cloth_WoolRed", (0.42, 0.11, 0.07), rough=0.95, sheen=0.12, nscale=60),
        wool_green=simple("Cloth_WoolGreen", (0.18, 0.24, 0.12), rough=0.95, sheen=0.12, nscale=60),
        wool_blue=simple("Cloth_WoolBlue", (0.13, 0.18, 0.30), rough=0.95, sheen=0.12, nscale=60),
        wool_grey=simple("Cloth_WoolGrey", (0.24, 0.23, 0.21), rough=0.95, sheen=0.12, nscale=60),
        canvas=simple("Canvas", (0.72, 0.67, 0.56), rough=0.9, noise=0.12, nscale=20),
        canvas_stripe=simple("Canvas_Red", (0.55, 0.16, 0.10), rough=0.9, noise=0.12, nscale=20),
        hair=simple("Hair", (0.08, 0.05, 0.03), rough=0.6, noise=0.3, nscale=200),
        straw=simple("Straw", (0.56, 0.45, 0.24), rough=0.9, noise=0.3, nscale=50),
        thatch=thatch(),
        slate=slate(),
        leaves=leaves(),
        leaves_conifer=leaves("Leaves_Conifer", base=(0.05, 0.10, 0.05)),
        bark=simple("Bark", (0.16, 0.12, 0.09), rough=0.95, noise=0.35, nscale=12),
        water=water(),
        banner=simple("Banner_Red", (0.36, 0.025, 0.02), rough=0.8, sheen=0.05, noise=0.1),
        banner_gold=simple("Banner_Gold", (0.80, 0.55, 0.12), rough=0.6, noise=0.1),
        terrain=terrain(),
    )
