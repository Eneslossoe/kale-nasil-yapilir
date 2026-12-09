"""Cinematic camera rigs.

A shot camera = Camera object + "aim" Empty (Track-To). Both are keyframed
with eased Bezier curves, so moves are dolly / crane / orbit combinations.
Depth of field focuses on the aim empty.
"""
import math
import bpy
from mathutils import Vector
from . import util


def camera(name, col, lens=35.0, fstop=5.6, sensor=36.0, dof=True):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.sensor_width = sensor
    cd.sensor_fit = 'AUTO'
    cd.clip_start = 0.2
    cd.clip_end = 3000.0
    cd.dof.use_dof = dof
    cd.dof.aperture_fstop = fstop
    cam = bpy.data.objects.new(name, cd)
    col.objects.link(cam)
    aim = util.empty(name + "_aim", col, (0, 0, 0), 'SPHERE', 0.3)
    tc = cam.constraints.new('TRACK_TO')
    tc.target = aim
    tc.track_axis = 'TRACK_NEGATIVE_Z'
    tc.up_axis = 'UP_Y'
    cd.dof.focus_object = aim
    cam["aim"] = aim.name
    return cam, aim


def move(cam, keys, ease='EASE_IN_OUT', interp='BEZIER'):
    """keys: list of (frame, cam_loc, aim_loc[, lens])"""
    aim = bpy.data.objects[cam["aim"]]
    for k in keys:
        f, cl, al = k[0], k[1], k[2]
        cam.location = cl
        cam.keyframe_insert("location", frame=f)
        aim.location = al
        aim.keyframe_insert("location", frame=f)
        if len(k) > 3 and k[3]:
            cam.data.lens = k[3]
            cam.data.keyframe_insert("lens", frame=f)
    for ob in (cam, aim, cam.data):
        for fc in util.fcurves_of(ob):
            for kp in fc.keyframe_points:
                kp.interpolation = interp
                kp.easing = ease
                kp.handle_left_type = 'AUTO_CLAMPED'
                kp.handle_right_type = 'AUTO_CLAMPED'
    return cam


def orbit(cam, center, radius, height, a0, a1, f0, f1, aim_h=None, n=8, lens=None):
    keys = []
    for i in range(n + 1):
        t = i / n
        a = math.radians(a0 + (a1 - a0) * t)
        f = f0 + (f1 - f0) * t
        keys.append((round(f), (center[0] + radius * math.cos(a), center[1] + radius * math.sin(a), height),
                     (center[0], center[1], aim_h if aim_h is not None else center[2]), lens))
    move(cam, keys, ease='AUTO', interp='BEZIER')
    # constant angular speed inside the orbit, eased only at the ends
    return cam


def add_shake(cam, strength=0.02, scale=40.0):
    """Subtle handheld noise on rotation (F-curve noise modifiers)."""
    cam.rotation_mode = 'XYZ'
    for i in range(3):
        fc = cam.driver_add("delta_rotation_euler", i)
        fc.driver.expression = "0"
        m = fc.modifiers.new('NOISE')
        m.strength = strength
        m.scale = scale
        m.phase = i * 13.0
