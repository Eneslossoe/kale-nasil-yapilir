"""Render presets.

FORMATS  : output geometry per delivery target (long YouTube 16:9, reels 9:16).
QUALITY  : sampling presets. 'final' is tuned for CPU-only (llvmpipe) EEVEE; on a
           real GPU raise samples (e.g. 64) and enable raytracing for better GI.
"""
import bpy

FORMATS = {
    # name: (render_x, render_y, delivery_x, delivery_y)
    "long": (1280, 720, 1920, 1080),
    "reels": (720, 1280, 1080, 1920),
    "long_hd": (1920, 1080, 1920, 1080),     # use on GPU machines
    "reels_hd": (1080, 1920, 1080, 1920),
}

QUALITY = {
    "draft": dict(samples=1, shadow_rays=1, shadow_steps=2, res_pct=50),
    "preview": dict(samples=4, shadow_rays=1, shadow_steps=4, res_pct=100),
    "final": dict(samples=8, shadow_rays=1, shadow_steps=6, res_pct=100),
    "gpu": dict(samples=64, shadow_rays=2, shadow_steps=8, res_pct=100),
}

FPS = 24


def setup(scene=None, fmt="long", quality="final", engine="BLENDER_EEVEE"):
    s = scene or bpy.context.scene
    rx, ry, _, _ = FORMATS[fmt]
    q = QUALITY[quality]
    r = s.render
    r.engine = engine
    r.resolution_x, r.resolution_y = rx, ry
    r.resolution_percentage = q["res_pct"]
    r.fps = FPS
    r.fps_base = 1.0
    r.film_transparent = False
    r.use_motion_blur = False
    r.image_settings.file_format = 'PNG'
    r.image_settings.color_mode = 'RGB'
    r.image_settings.color_depth = '8'
    r.use_persistent_data = True

    if engine == "BLENDER_EEVEE":
        e = s.eevee
        e.taa_render_samples = q["samples"]
        e.taa_samples = 4
        e.use_shadows = True
        e.shadow_ray_count = q["shadow_rays"]
        e.shadow_step_count = q["shadow_steps"]
        e.shadow_resolution_scale = 1.0
        e.use_raytracing = quality == "gpu"
        e.use_fast_gi = True
        e.fast_gi_method = 'GLOBAL_ILLUMINATION'
        e.use_volumetric_shadows = False
        e.volumetric_tile_size = '16'
        e.volumetric_samples = 32
        e.gi_diffuse_bounces = 2
    else:
        c = s.cycles
        c.device = 'CPU'
        c.samples = 32
        c.use_denoising = True
        c.max_bounces = 4

    # colour management: AgX filmic response, slightly punchy for documentary look
    vs = s.view_settings
    vs.view_transform = 'AgX'
    try:
        vs.look = 'AgX - Medium High Contrast'
    except TypeError:
        pass
    vs.exposure = 0.0
    vs.gamma = 1.0
    s.display_settings.display_device = 'sRGB'
    return s


def mist_settings(scene, start=40.0, depth=600.0):
    w = scene.world
    if w and w.mist_settings:
        w.mist_settings.start = start
        w.mist_settings.depth = depth
        w.mist_settings.falloff = 'QUADRATIC'
    for vl in scene.view_layers:
        vl.use_pass_mist = True
