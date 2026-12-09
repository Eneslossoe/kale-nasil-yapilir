"""Controller object, construction schedule and shot list.

The Controller (an Empty named "HCS_Controller") carries the animatable
custom properties that drive the whole film:

    T        construction time in months since groundbreaking
    sun_el / sun_az / sun_pow / sky_pow / cloud   lighting (see world.py)

Structures map T to their own Progress with drivers
(build.drive_progress), so retiming the film = editing T's F-curve.

Shots are registered with add_shot(): each shot has a frame range, a camera
per delivery format (long / reels) and a narration id. Timeline markers are
created and bound to cameras so the Dope Sheet shows the edit.
"""
import bpy
from . import util

CTRL = "HCS_Controller"


def controller(col):
    ob = bpy.data.objects.get(CTRL)
    if ob:
        return ob
    ob = util.empty(CTRL, col, (0, 0, 0), 'SPHERE', 1.0)
    defaults = dict(T=0.0, sun_el=35.0, sun_az=160.0, sun_pow=4.0, sky_pow=0.22, cloud=0.4)
    for k, v in defaults.items():
        ob[k] = v
        ui = ob.id_properties_ui(k)
        ui.update(min=-1000.0, max=1000.0)
    return ob


def key_T(ctrl, frame, T, interp='LINEAR'):
    ctrl["T"] = float(T)
    ctrl.keyframe_insert('["T"]', frame=frame)
    for fc in util.fcurves_of(ctrl):
        if fc.data_path == '["T"]':
            for kp in fc.keyframe_points:
                if abs(kp.co[0] - frame) < 0.5:
                    kp.interpolation = interp


class Shot:
    def __init__(self, sid, scene_id, f0, f1, cams, narration=None, label=None, speed=1):
        self.sid, self.scene_id, self.f0, self.f1 = sid, scene_id, f0, f1
        self.cams = cams            # {"long": cam_obj, "reels": cam_obj}
        self.narration = narration
        self.label = label
        self.speed = speed


SHOTS = []


def add_shot(shot):
    SHOTS.append(shot)
    sc = bpy.context.scene
    for fmt, cam in shot.cams.items():
        if cam is None:
            continue
        m = sc.timeline_markers.new(f"{fmt}:{shot.sid}", frame=shot.f0)
        if fmt == "long":
            m.camera = cam
    return shot


def shots_json():
    return [dict(sid=s.sid, scene=s.scene_id, f0=s.f0, f1=s.f1,
                 cams={k: (v.name if v else None) for k, v in s.cams.items()},
                 narration=s.narration, label=s.label, speed=s.speed) for s in SHOTS]
