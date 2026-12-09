"""HCS — Historical Construction System.

Blender Python (bpy) toolkit for building historically grounded,
stage-by-stage construction animations (castles, temples, shipyards...).

Modules
-------
util        collections, keyframes, drivers, mesh helpers
render      render / color-management presets for long (16:9) and reels (9:16)
world       physical sky, sun and time-of-day controller
materials   procedural PBR material library (stone, mortar, timber, soil...)
terrain     heightfield terrain with plateau / roads / dirt masks
masonry     course-by-course block layout generators (walls, towers, arches)
build       Geometry-Nodes construction modifier (progress driven, timeline editable)
props       period props: treadwheel crane, scaffolding, carts, tools, tents
vegetation  instanced trees
humans      CC0 MakeHuman base mesh -> rigged medieval workers
anim        procedural action cycles (walk, carry, hammer, dig, haul...)
camera      cinematic camera moves
timeline    controller object, schedule mapping, shot list / markers
"""

__all__ = [
    "util", "render", "world", "materials", "terrain", "masonry", "build",
    "props", "vegetation", "humans", "anim", "camera", "timeline",
]
