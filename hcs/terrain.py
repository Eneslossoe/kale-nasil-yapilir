"""Heightfield terrain.

The project supplies a height function h(x, y) and mask functions
(dirt / rock / trees) operating on numpy arrays; this module builds a grid
that is dense near the site and coarse at the horizon, evaluates the
functions and stores masks as point attributes for the terrain material and
for vegetation scattering.
"""
import math
import numpy as np
import bpy
from . import util


def fbm(x, y, seed=0, octaves=5, freq=0.01, gain=0.5, lac=2.0):
    """Cheap value-noise fBm on numpy arrays (deterministic)."""
    out = np.zeros_like(x, dtype=np.float64)
    amp = 1.0
    f = freq
    rs = np.random.default_rng(seed)
    for o in range(octaves):
        ph = rs.uniform(0, 1000, 4)
        out += amp * (np.sin(x * f + ph[0]) * np.cos(y * f * 1.13 + ph[1])
                      + 0.5 * np.sin((x * 0.7 - y * 0.9) * f * 1.7 + ph[2])
                      + 0.35 * np.cos((x * 0.4 + y * 1.1) * f * 2.3 + ph[3]))
        amp *= gain
        f *= lac
    return out / 1.85


def grid(extent=900.0, n=280, power=1.7):
    """Grid with vertex density concentrated near the origin."""
    u = np.linspace(-1, 1, n)
    g = np.sign(u) * np.abs(u) ** power * extent
    X, Y = np.meshgrid(g, g, indexing="xy")
    return X, Y


def build(name, col, height_fn, masks, mat, extent=900.0, n=280, power=1.7):
    X, Y = grid(extent, n, power)
    Z = height_fn(X, Y)
    nv = X.size
    verts = np.stack([X.ravel(), Y.ravel(), Z.ravel()], 1)
    idx = np.arange(nv).reshape(n, n)
    a = idx[:-1, :-1].ravel(); b = idx[:-1, 1:].ravel()
    c = idx[1:, 1:].ravel(); d = idx[1:, :-1].ravel()
    faces = np.stack([a, b, c, d], 1)
    me = bpy.data.meshes.new(name)
    me.vertices.add(nv)
    me.vertices.foreach_set("co", verts.astype(np.float32).ravel())
    me.loops.add(faces.size)
    me.loops.foreach_set("vertex_index", faces.astype(np.int32).ravel())
    me.polygons.add(len(faces))
    me.polygons.foreach_set("loop_start", (np.arange(len(faces)) * 4).astype(np.int32))
    me.polygons.foreach_set("loop_total", np.full(len(faces), 4, np.int32))
    me.update(calc_edges=True)
    me.validate()
    me.shade_smooth()
    for mname, fn in masks.items():
        v = np.clip(fn(X, Y, Z), 0, 1).astype(np.float32).ravel()
        at = me.attributes.new(mname, 'FLOAT', 'POINT')
        at.data.foreach_set("value", v)
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    me.materials.append(mat)
    ob["hcs_height_fn"] = True
    return ob


def sample_height(height_fn, x, y):
    return float(height_fn(np.array([[x]], float), np.array([[y]], float))[0, 0])


def smooth_mask(d, r0, r1):
    """1 inside r0, 0 outside r1 (smoothstep)."""
    t = np.clip((r1 - d) / max(1e-6, r1 - r0), 0, 1)
    return t * t * (3 - 2 * t)


def polyline_distance(X, Y, pts):
    """Distance from grid points to a polyline (list of (x,y))."""
    best = np.full(X.shape, 1e9)
    for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
        dx, dy = x1 - x0, y1 - y0
        L2 = dx * dx + dy * dy
        t = np.clip(((X - x0) * dx + (Y - y0) * dy) / L2, 0, 1)
        px, py = x0 + t * dx, y0 + t * dy
        best = np.minimum(best, np.hypot(X - px, Y - py))
    return best
