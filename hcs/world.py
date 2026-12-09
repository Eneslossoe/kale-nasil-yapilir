"""Physical sky + procedural clouds + sun, all driven from the Controller.

Controller custom properties (keyframe them on the timeline):
    sun_el   sun elevation in degrees
    sun_az   sun compass azimuth in degrees (0=N, 90=E, 180=S, 270=W); +Y is north
    sun_pow  sun lamp strength (W/m2)
    sky_pow  world strength
    cloud    cloud coverage 0..1
"""
import math
import bpy
from . import util


def _n(nt, typ, loc=(0, 0), **props):
    n = nt.nodes.new(typ)
    n.location = loc
    for k, v in props.items():
        setattr(n, k, v)
    return n


def build_world(ctrl, name="HCS_World"):
    w = bpy.data.worlds.get(name) or bpy.data.worlds.new(name)
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    L = nt.links.new

    out = _n(nt, 'ShaderNodeOutputWorld', (1400, 0))
    sky = _n(nt, 'ShaderNodeTexSky', (-200, 200), sky_type='MULTIPLE_SCATTERING')
    sky.name = "Sky"
    sky.sun_disc = True
    sky.sun_size = math.radians(1.2)
    sky.sun_intensity = 0.6
    sky.altitude = 300.0
    sky.air_density = 1.0
    sky.aerosol_density = 1.6
    sky.ozone_density = 1.0

    # --- clouds: planar projection of the view direction onto a cloud deck
    tc = _n(nt, 'ShaderNodeTexCoord', (-1400, -200))
    sep = _n(nt, 'ShaderNodeSeparateXYZ', (-1200, -200))
    L(tc.outputs['Generated'], sep.inputs[0])
    zc = _n(nt, 'ShaderNodeMath', (-1000, -350), operation='MAXIMUM')
    zc.inputs[1].default_value = 0.02
    L(sep.outputs['Z'], zc.inputs[0])
    comb = _n(nt, 'ShaderNodeCombineXYZ', (-800, -200))
    dx = _n(nt, 'ShaderNodeMath', (-1000, -100), operation='DIVIDE')
    dy = _n(nt, 'ShaderNodeMath', (-1000, -230), operation='DIVIDE')
    L(sep.outputs['X'], dx.inputs[0]); L(zc.outputs[0], dx.inputs[1])
    L(sep.outputs['Y'], dy.inputs[0]); L(zc.outputs[0], dy.inputs[1])
    L(dx.outputs[0], comb.inputs[0]); L(dy.outputs[0], comb.inputs[1])
    drift = _n(nt, 'ShaderNodeValue', (-1000, -480))
    drift.name = "CloudDrift"
    drift.outputs[0].default_value = 0.0
    L(drift.outputs[0], comb.inputs[2])
    noise = _n(nt, 'ShaderNodeTexNoise', (-600, -200), noise_dimensions='3D')
    noise.inputs['Scale'].default_value = 0.55
    noise.inputs['Detail'].default_value = 7.0
    noise.inputs['Roughness'].default_value = 0.58
    noise.inputs['Lacunarity'].default_value = 2.1
    L(comb.outputs[0], noise.inputs['Vector'])
    cov = _n(nt, 'ShaderNodeValue', (-600, -420))
    cov.name = "CloudCover"
    cov.outputs[0].default_value = 0.45
    # threshold = 0.75 - 0.35*cover
    th = _n(nt, 'ShaderNodeMath', (-400, -420), operation='MULTIPLY_ADD')
    th.inputs[1].default_value = -0.26
    th.inputs[2].default_value = 0.63
    L(cov.outputs[0], th.inputs[0])
    th2 = _n(nt, 'ShaderNodeMath', (-250, -420), operation='ADD')
    th2.inputs[1].default_value = 0.14
    L(th.outputs[0], th2.inputs[0])
    mr = _n(nt, 'ShaderNodeMapRange', (-200, -200))
    L(noise.outputs['Fac'], mr.inputs['Value'])
    L(th.outputs[0], mr.inputs['From Min'])
    L(th2.outputs[0], mr.inputs['From Max'])
    # fade clouds near horizon
    hz = _n(nt, 'ShaderNodeMapRange', (-200, -480))
    hz.inputs['From Min'].default_value = 0.0
    hz.inputs['From Max'].default_value = 0.22
    L(sep.outputs['Z'], hz.inputs['Value'])
    dens = _n(nt, 'ShaderNodeMath', (0, -300), operation='MULTIPLY')
    L(mr.outputs[0], dens.inputs[0]); L(hz.outputs[0], dens.inputs[1])
    dens2 = _n(nt, 'ShaderNodeMath', (150, -300), operation='MULTIPLY')
    dens2.inputs[1].default_value = 0.92
    L(dens.outputs[0], dens2.inputs[0])

    # cloud colour: lit by sky colour, darker underside from noise detail
    shade = _n(nt, 'ShaderNodeMapRange', (0, -520))
    shade.inputs['From Min'].default_value = 0.4
    shade.inputs['From Max'].default_value = 0.8
    shade.inputs['To Min'].default_value = 1.0
    shade.inputs['To Max'].default_value = 0.55
    L(noise.outputs['Fac'], shade.inputs['Value'])
    ccol = _n(nt, 'ShaderNodeRGB', (0, -700))
    ccol.name = "CloudColor"
    ccol.outputs[0].default_value = (1.0, 0.97, 0.93, 1)
    cbr = _n(nt, 'ShaderNodeValue', (0, -820))
    cbr.name = "CloudBright"
    cbr.outputs[0].default_value = 1.25
    # clouds are lit relative to the sky's own luminance so they always read
    # brighter than the surrounding sky (and turn warm/dim at sunset with it)
    bw = _n(nt, 'ShaderNodeRGBToBW', (0, -950))
    L(sky.outputs['Color'], bw.inputs[0])
    lum = _n(nt, 'ShaderNodeMath', (180, -950), operation='MULTIPLY')
    L(bw.outputs[0], lum.inputs[0]); L(cbr.outputs[0], lum.inputs[1])
    cmul = _n(nt, 'ShaderNodeVectorMath', (200, -650), operation='SCALE')
    L(ccol.outputs[0], cmul.inputs[0]); L(shade.outputs[0], cmul.inputs['Scale'])
    cmul2 = _n(nt, 'ShaderNodeVectorMath', (380, -650), operation='SCALE')
    L(cmul.outputs[0], cmul2.inputs[0]); L(lum.outputs[0], cmul2.inputs['Scale'])

    mix = _n(nt, 'ShaderNodeMix', (600, 100), data_type='RGBA', blend_type='MIX')
    L(dens2.outputs[0], mix.inputs['Factor'])
    L(sky.outputs['Color'], mix.inputs['A'])
    L(cmul2.outputs[0], mix.inputs['B'])

    # Separate lighting strength vs camera-visible strength (keeps the ambient
    # light physically plausible while letting the background read nicely)
    bg = _n(nt, 'ShaderNodeBackground', (900, 0))
    bg.name = "Background"
    L(mix.outputs['Result'], bg.inputs['Color'])
    bg.inputs['Strength'].default_value = 0.22
    L(bg.outputs[0], out.inputs['Surface'])

    bpy.context.scene.world = w

    # drivers from controller
    util.add_driver(nt, 'nodes["Sky"].sun_elevation', "radians(el)", [("el", ctrl, '["sun_el"]')])
    # sky texture sun_rotation: 0 = +X (east); compass az: 0=N(+Y)
    util.add_driver(nt, 'nodes["Sky"].sun_rotation', "radians(90 - az)", [("az", ctrl, '["sun_az"]')])
    util.add_driver(nt, 'nodes["Background"].inputs[1].default_value', "s", [("s", ctrl, '["sky_pow"]')])
    util.add_driver(nt, 'nodes["CloudCover"].outputs[0].default_value', "c", [("c", ctrl, '["cloud"]')])
    util.add_driver(nt, 'nodes["CloudDrift"].outputs[0].default_value', "frame*0.0006", [])
    return w


def build_sun(ctrl, col):
    ld = bpy.data.lights.new("HCS_Sun", 'SUN')
    ld.energy = 4.0
    ld.angle = math.radians(1.0)
    ld.color = (1.0, 0.96, 0.9)
    try:
        ld.use_shadow_jitter = False
    except AttributeError:
        pass
    sun = bpy.data.objects.new("HCS_Sun", ld)
    col.objects.link(sun)
    sun.rotation_mode = 'XYZ'
    util.add_driver(sun, "rotation_euler", "radians(90 - el)", [("el", ctrl, '["sun_el"]')], index=0)
    util.add_driver(sun, "rotation_euler", "radians(180 - az)", [("az", ctrl, '["sun_az"]')], index=2)
    util.add_driver(ld, "energy", "p", [("p", ctrl, '["sun_pow"]')])
    # warm the light at low elevations
    util.add_driver(ld, "color", "min(1, 0.80 + el/60)", [("el", ctrl, '["sun_el"]')], index=1)
    util.add_driver(ld, "color", "min(1, 0.58 + el/45)", [("el", ctrl, '["sun_el"]')], index=2)
    return sun


def set_time(ctrl, frame, el, az, sun_pow=None, sky_pow=None, cloud=None, interp='BEZIER'):
    """Keyframe a lighting state on the controller."""
    ctrl["sun_el"] = float(el)
    ctrl["sun_az"] = float(az)
    ctrl.keyframe_insert('["sun_el"]', frame=frame)
    ctrl.keyframe_insert('["sun_az"]', frame=frame)
    if sun_pow is not None:
        ctrl["sun_pow"] = float(sun_pow)
        ctrl.keyframe_insert('["sun_pow"]', frame=frame)
    if sky_pow is not None:
        ctrl["sky_pow"] = float(sky_pow)
        ctrl.keyframe_insert('["sky_pow"]', frame=frame)
    if cloud is not None:
        ctrl["cloud"] = float(cloud)
        ctrl.keyframe_insert('["cloud"]', frame=frame)
