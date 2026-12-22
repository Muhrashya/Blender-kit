"""
Does the model look like the picture, and the picture as paint on the model, for blender-kit v4.4.

  kit_ref_compare_look    model against picture through the same camera: outline, colours, inner lines, what to fix first
  kit_material_from_ref   one texture for the whole model, drawn from the traced regions or taken from the picture itself

An outline that fits says nothing about what lies inside it: a white figure with the right outline is still the wrong
figure. These two tools close that gap. Detail that is only a colour costs a texture, not triangles.
"""
import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

try:
    import numpy as np
except ImportError:
    np = None
try:
    import bpy
    from mathutils import Vector
except ImportError:
    bpy = None
    Vector = None

try:
    from .session_store import unknown_word
    from .reference_match import _RM_ORDER, _RM_VIEWS, _rm_axes, _rm_box_to_source, _rm_grow, _rm_iou, _rm_load_meta, _rm_px_to_source, _rm_px_to_world, _rm_read_mask, _rm_read_rgba, _rm_ref_dir, _rm_where, _rm_write_png
    from .picture_trace import _pt_box, _pt_calm, _pt_colours, _pt_hex, _pt_lab, _pt_load, _pt_number, _pt_patches, _pt_select
except ImportError:
    from session_store import unknown_word
    from reference_match import _RM_ORDER, _RM_VIEWS, _rm_axes, _rm_box_to_source, _rm_grow, _rm_iou, _rm_load_meta, _rm_px_to_source, _rm_px_to_world, _rm_read_mask, _rm_read_rgba, _rm_ref_dir, _rm_where, _rm_write_png
    from picture_trace import _pt_box, _pt_calm, _pt_colours, _pt_hex, _pt_lab, _pt_load, _pt_number, _pt_patches, _pt_select

_PL_GATES = {"outline": 0.97, "colour": 0.90, "lines": 0.80}
_PL_LIGHTS = ("paint", "scene")
_PL_SOURCES = ("trace", "picture")
_PL_CONTOURS = ("auto", "keep", "drop")
_PL_BACKS = ("auto", "shell", "same", "plain")


# ---------------------------------------------------------------- a small depth-buffer renderer
def _pl_raster(xy, z, tri, w: int, h: int):
    """What a camera sees, pixel by pixel: number of the nearest triangle (-1 = nothing), weights of its corners 0 and 1,
    depth. xy = corners in pixels, z = depth (small = near)."""
    n = w * h
    ids, zb = np.full(n, -1, np.int32), np.full(n, np.inf, np.float32)
    wa, wb = np.zeros(n, np.float32), np.zeros(n, np.float32)
    if len(tri) and n:
        P, Z = xy[tri], z[tri]                                  # (triangles, 3 corners, 2)
        area = (P[:, 1, 0] - P[:, 0, 0]) * (P[:, 2, 1] - P[:, 0, 1]) - (P[:, 1, 1] - P[:, 0, 1]) * (P[:, 2, 0] - P[:, 0, 0])
        r0 = np.maximum(np.ceil(P[..., 1].min(axis=1) - 0.5), 0).astype(np.int64)
        r1 = np.minimum(np.floor(P[..., 1].max(axis=1) - 0.5), h - 1).astype(np.int64)
        good = (np.abs(area) > 1e-9) & (r1 >= r0) & (P[..., 0].max(axis=1) > 0) & (P[..., 0].min(axis=1) < w)
        t = np.flatnonzero(good)
        rows = r1[t] - r0[t] + 1
        tt = np.repeat(t, rows)                                 # one entry per triangle and picture line
        line = np.arange(len(tt)) - np.repeat(np.cumsum(rows) - rows, rows) + r0[tt]
        y = line + 0.5
        left, right = np.full(len(tt), np.inf), np.full(len(tt), -np.inf)
        for i, j in ((0, 1), (1, 2), (2, 0)):
            a, b = P[tt, i], P[tt, j]
            up = a[:, 1] > b[:, 1]                              # always from the upper end: neighbours get the same place
            a, b = np.where(up[:, None], b, a), np.where(up[:, None], a, b)
            cut = (a[:, 1] <= y) & (b[:, 1] > y)
            x = a[:, 0] + (y - a[:, 1]) * (b[:, 0] - a[:, 0]) / np.where(cut, b[:, 1] - a[:, 1], 1.0)
            left, right = np.where(cut, np.minimum(left, x), left), np.where(cut, np.maximum(right, x), right)
        x0 = np.clip(np.ceil(np.where(np.isfinite(left), left, 0) - 0.5), 0, w).astype(np.int64)
        x1 = np.clip(np.ceil(np.where(np.isfinite(right), right, 0) - 0.5), 0, w).astype(np.int64)
        many = np.maximum(x1 - x0, 0)
        keep = many > 0
        tt, line, x0, many = tt[keep], line[keep], x0[keep], many[keep]
        # depth is a plane over the picture
        A, B, C = P[:, 0], P[:, 1], P[:, 2]
        ar = np.where(good, area, 1.0)
        dx = ((Z[:, 1] - Z[:, 0]) * (C[:, 1] - A[:, 1]) - (Z[:, 2] - Z[:, 0]) * (B[:, 1] - A[:, 1])) / ar
        dy = ((Z[:, 2] - Z[:, 0]) * (B[:, 0] - A[:, 0]) - (Z[:, 1] - Z[:, 0]) * (C[:, 0] - A[:, 0])) / ar
        base = Z[tt, 0] + (x0 + 0.5 - A[tt, 0]) * dx[tt] + (line + 0.5 - A[tt, 1]) * dy[tt]
        zlo, zhi = float(Z.min()), float(Z.max())
        scale = 65535.0 / max(zhi - zlo, 1e-12)
        ends = np.cumsum(many)
        k = 0
        while k < len(tt):                                      # a few million pixels at a time
            e = max(k + 1, int(np.searchsorted(ends, (ends[k - 1] if k else 0) + 3000000, "right")))
            m = many[k:e]
            step = np.arange(int(m.sum())) - np.repeat(np.cumsum(m) - m, m)
            cell = np.repeat(line[k:e] * w + x0[k:e], m) + step
            d = (np.repeat(base[k:e], m) + step * np.repeat(dx[tt[k:e]], m)).astype(np.float32)
            who = np.repeat(tt[k:e], m)
            near = d < zb[cell]
            cell, d, who = cell[near], d[near], who[near]
            order = np.argsort(np.clip((zhi - d) * scale, 0, 65535).astype(np.uint16), kind="stable")  # the nearest is written last
            zb[cell[order]], ids[cell[order]] = d[order], who[order]
            k = e
        hit = np.flatnonzero(ids >= 0)
        who = ids[hit]
        px, py = hit % w + 0.5, hit // w + 0.5
        wa[hit] = np.clip(((B[who, 0] - px) * (C[who, 1] - py) - (B[who, 1] - py) * (C[who, 0] - px)) / area[who], 0, 1)
        wb[hit] = np.clip(((C[who, 0] - px) * (A[who, 1] - py) - (C[who, 1] - py) * (A[who, 0] - px)) / area[who], 0, 1)
    return ids.reshape(h, w), wa.reshape(h, w), wb.reshape(h, w), zb.reshape(h, w)


def _pl_scene(objs, normals: bool = False) -> Dict[str, Any]:
    """Corners and triangles of several objects as they are shown (after modifiers and pose), with the place of every
    triangle corner in the UV map and in the vertex colours; with normals also the way it looks when it is shaded."""
    dg = bpy.context.evaluated_depsgraph_get()
    co, tri, obj, mat, uv, col, nrm, mats, base = [], [], [], [], [], [], [], [], 0
    number: Dict[Any, int] = {}
    names = []
    for ob in objs:
        ev = ob.evaluated_get(dg)
        try:
            me = ev.to_mesh()
        except RuntimeError:
            continue
        if me is None:
            continue
        try:
            me.calc_loop_triangles()
            nt = len(me.loop_triangles)
            if not nt:
                continue
            c = np.empty(len(me.vertices) * 3, np.float64)
            me.vertices.foreach_get("co", c)
            t, lp, mi = np.empty(nt * 3, np.int32), np.empty(nt * 3, np.int32), np.empty(nt, np.int32)
            me.loop_triangles.foreach_get("vertices", t)
            me.loop_triangles.foreach_get("loops", lp)
            me.loop_triangles.foreach_get("material_index", mi)
            M = np.array(ob.matrix_world, np.float64)
            co.append(c.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3])
            tri.append(t.reshape(-1, 3) + base)
            base += len(me.vertices)
            obj.append(np.full(nt, len(names), np.int32))
            names.append(ob.name)
            slots = [s.material for s in ev.material_slots] or [None]
            table = []
            for m in slots:
                m = m.original if m is not None and getattr(m, "original", None) else m
                key = m.name if m else None
                if key not in number:
                    number[key] = len(mats)
                    mats.append(m)
                table.append(number[key])
            mat.append(np.array(table, np.int32)[np.clip(mi, 0, len(table) - 1)])
            maps = {}
            for layer in me.uv_layers:
                q = np.empty(len(me.loops) * 2, np.float32)
                layer.data.foreach_get("uv", q)
                maps[layer.name] = q.reshape(-1, 2)[lp].reshape(nt, 3, 2)
                if layer.active_render:
                    maps[""] = maps[layer.name]
            uv.append(maps)
            tint = {}
            for a in me.color_attributes:
                q = np.empty(len(a.data) * 4, np.float32)
                a.data.foreach_get("color", q)
                q = q.reshape(-1, 4)[:, :3]
                tint[a.name] = q[lp if a.domain == "CORNER" else t].reshape(nt, 3, 3)
                if a.name == getattr(me.color_attributes.active_color, "name", None):
                    tint[""] = tint[a.name]
            col.append(tint)
            if normals:
                q = np.empty(len(me.loops) * 3, np.float32)
                if hasattr(me, "calc_normals_split"):           # Blender 4.0 has corner_normals too, but empty
                    me.calc_normals_split()
                    me.loops.foreach_get("normal", q)
                else:
                    me.corner_normals.foreach_get("vector", q)
                q = q.reshape(-1, 3)[lp] @ np.linalg.inv(M[:3, :3]).astype(np.float32)
                nrm.append((q / np.maximum(np.linalg.norm(q, axis=1, keepdims=True), 1e-12)).reshape(nt, 3, 3))
        finally:
            ev.to_mesh_clear()

    def join(rows, name, width):
        return np.concatenate([r.get(name, r.get("", np.zeros((len(o), 3, width), np.float32))) for r, o in zip(rows, obj)]) if obj else np.zeros((0, 3, width), np.float32)
    empty = not co
    return {"co": np.zeros((0, 3)) if empty else np.vstack(co), "tri": np.zeros((0, 3), np.int32) if empty else np.vstack(tri), "obj": np.zeros(0, np.int32) if empty else np.concatenate(obj),
            "mat": np.zeros(0, np.int32) if empty else np.concatenate(mat), "nrm": np.concatenate(nrm) if nrm else None, "names": names, "mats": mats, "uv": lambda n: join(uv, n, 2), "col": lambda n: join(col, n, 3)}


def _pl_project(co, view: str, info, f: float = 1.0):
    """World corners -> pixels of the measured picture (divided by f) and their depth."""
    _, toward, right, up = _rm_axes(view, info.get("turn_deg", 0.0))
    m, (ax, ay) = float(info["m_per_px"]), info["anchor_px"]
    return np.stack([(ax + co @ np.array(right) / m) / f, (ay - co @ np.array(up) / m) / f], axis=1), -(co @ np.array(toward))


# ---------------------------------------------------------------- the colour a material shows without light
def _pl_lin(c):
    c = np.asarray(c, np.float32)
    return np.where(c <= 0.04045, c / 12.92, ((np.maximum(c, 0) + 0.055) / 1.055) ** 2.4)


def _pl_srgb(c):
    c = np.clip(np.asarray(c, np.float32), 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(np.maximum(c, 1e-9), 1 / 2.4) - 0.055)


class _PlPaint:
    """Reads the paint of materials: plain colours, image textures, vertex colours and mixes of these."""

    def __init__(self, scene):
        self.s, self.images, self.guessed = scene, {}, set()

    def image(self, im):
        if im.name not in self.images:
            w, h = im.size
            if not w or not h:
                self.images[im.name] = None
            else:
                px = np.empty(w * h * 4, np.float32)
                im.pixels.foreach_get(px)
                px = px.reshape(h, w, 4)
                rgb = px[..., :3]
                self.images[im.name] = (rgb if im.is_float or im.colorspace_settings.name in ("Non-Color", "Raw") else _pl_lin(rgb), px[..., 3])
        return self.images[im.name]

    def spread(self, per_corner, f):
        t, u, v = f
        return per_corner[t, 0] * u[:, None] + per_corner[t, 1] * v[:, None] + per_corner[t, 2] * (1 - u - v)[:, None]

    def read(self, sock, f, depth=0):
        """Linear colour of a node socket for the fragments f, or None when it cannot be known without rendering."""
        n = len(f[0])
        if depth > 14:
            return None
        if not sock.is_linked:
            v = sock.default_value
            v = list(v)[:3] if hasattr(v, "__len__") else [float(v)] * 3
            return np.tile(np.array(v, np.float32), (n, 1))
        link = sock.links[0]
        nd, out = link.from_node, link.from_socket
        kind = nd.type
        if kind == "TEX_IMAGE" and nd.image:
            pic = self.image(nd.image)
            if pic is None:
                return None
            vec = nd.inputs["Vector"]
            name, scale, move = "", np.ones(2, np.float32), np.zeros(2, np.float32)
            if vec.is_linked:
                src = vec.links[0].from_node
                if src.type == "MAPPING":
                    scale, move = np.array(src.inputs["Scale"].default_value[:2], np.float32), np.array(src.inputs["Location"].default_value[:2], np.float32)
                    src = src.inputs["Vector"].links[0].from_node if src.inputs["Vector"].is_linked else src
                name = src.uv_map if src.type == "UVMAP" else ""
                if src.type not in ("UVMAP", "TEX_COORD", "MAPPING"):
                    return None
            q = self.spread(self.s["uv"](name), f) * scale + move
            rgb, alpha = pic
            h, w = rgb.shape[:2]
            x, y = np.floor((q[:, 0] % 1.0) * w).astype(int) % w, np.floor((q[:, 1] % 1.0) * h).astype(int) % h
            return np.repeat(alpha[y, x][:, None], 3, axis=1) if out.name == "Alpha" else rgb[y, x]
        if kind in ("VERTEX_COLOR", "ATTRIBUTE"):
            return self.spread(self.s["col"](nd.layer_name if kind == "VERTEX_COLOR" else nd.attribute_name), f)
        if kind == "RGB":
            return np.tile(np.array(out.default_value[:3], np.float32), (n, 1))
        if kind in ("REROUTE", "GAMMA", "BRIGHTCONTRAST", "HUE_SAT", "CURVE_RGB", "SHADERTORGB", "RGBTOBW", "SEPARATE_COLOR", "COMBINE_COLOR"):
            first = next((s for s in nd.inputs if s.is_linked and s.type in ("RGBA", "VALUE", "VECTOR")), None)
            return self.read(first, f, depth + 1) if first is not None else None
        if kind in ("MIX", "MIX_RGB"):
            live = [s for s in nd.inputs if s.enabled and s.type == "RGBA"]
            fac = next((s for s in nd.inputs if s.enabled and s.type == "VALUE"), None)
            if len(live) < 2:
                return None
            a, b = self.read(live[0], f, depth + 1), self.read(live[1], f, depth + 1)
            k = self.read(fac, f, depth + 1) if fac is not None else None
            k = np.full((n, 1), 0.5, np.float32) if k is None else np.clip(k[:, :1], 0, 1)
            if a is None or b is None:
                return a if b is None else b
            how = nd.blend_type
            top = {"MULTIPLY": a * b, "ADD": a + b, "SCREEN": 1 - (1 - a) * (1 - b), "SUBTRACT": a - b, "DARKEN": np.minimum(a, b), "LIGHTEN": np.maximum(a, b)}.get(how, b)
            return a * (1 - k) + top * k
        if kind == "VALTORGB":
            return np.tile(np.array(nd.color_ramp.evaluate(0.75)[:3], np.float32), (n, 1))
        return None

    def shader(self, nd, f, depth=0):
        """Paint of a shader node: its colour, and light of its own on top."""
        if nd is None or depth > 14:
            return None
        n, kind = len(f[0]), nd.type
        if kind == "BSDF_PRINCIPLED":
            base = self.read(nd.inputs["Base Color"], f)
            own = nd.inputs.get("Emission Color") or nd.inputs.get("Emission")
            power = nd.inputs.get("Emission Strength")
            k = float(power.default_value) if power is not None and not power.is_linked else 1.0
            if own is not None and k > 0:
                e = self.read(own, f)
                if e is not None and float(e.max(initial=0.0)) > 0:
                    e = e * min(k, 1.0)
                    if base is None:
                        base = e
                    else:                                       # paint and light of one colour count once
                        strong = e.max(axis=1, keepdims=True)
                        twice = (np.abs(base - e).max(axis=1, keepdims=True) < 0.25 * strong) & (strong > 0.02)
                        base = np.where(twice, e, np.clip(base + e, 0, 1))
            return base
        if kind in ("EMISSION", "BACKGROUND"):
            return self.read(nd.inputs["Color"], f)
        if kind == "MIX_SHADER":
            subs = [self.shader(s.links[0].from_node, f, depth + 1) if s.is_linked else None for s in nd.inputs[1:3]]
            k = self.read(nd.inputs[0], f, depth + 1)
            if subs[0] is None or subs[1] is None:
                return subs[0] if subs[1] is None else subs[1]
            k = np.full((n, 1), 0.5, np.float32) if k is None else k[:, :1]
            return subs[0] * (1 - k) + subs[1] * k
        for s in nd.inputs:
            if s.type == "RGBA" and s.name in ("Color", "Base Color"):
                got = self.read(s, f)
                if got is not None:
                    return got
        for s in nd.inputs:
            if s.type == "SHADER" and s.is_linked:
                got = self.shader(s.links[0].from_node, f, depth + 1)
                if got is not None:
                    return got
        return None

    def colours(self, t, u, v):
        """Display colours of the fragments: triangle numbers t with the weights u, v of their first two corners."""
        out = np.full((len(t), 3), 0.8, np.float32)
        which = self.s["mat"][t]
        for k in np.unique(which):
            mine = which == k
            f, m = (t[mine], u[mine], v[mine]), self.s["mats"][k]
            got = None
            if m is None:
                continue
            if m.node_tree is not None and getattr(m, "use_nodes", True):
                end = next((nd for nd in m.node_tree.nodes if nd.type == "OUTPUT_MATERIAL" and nd.is_active_output), None)
                if end is not None and end.inputs["Surface"].is_linked:
                    got = self.shader(end.inputs["Surface"].links[0].from_node, f)
            if got is None:
                got = np.tile(np.array(m.diffuse_color[:3], np.float32), (int(mine.sum()), 1))
                self.guessed.add(m.name)
            out[mine] = _pl_srgb(got)
        return out


# ---------------------------------------------------------------- helpers for the comparison
def _pl_shrink(a, f: int):
    if f == 1:
        return a
    h, w = a.shape[0] // f * f, a.shape[1] // f * f
    return a[:h, :w].reshape(h // f, f, w // f, f, *a.shape[2:]).mean(axis=(1, 3))


def _pl_closest(P, M, r: int):
    """Colour distance of every place of M to the most similar place of P within r pixels, so soft edges do not count."""
    best = ((P - M) ** 2).sum(axis=2)
    h, w = best.shape
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if (dx or dy) and dx * dx + dy * dy <= r * r + 1:
                y0, y1, x0, x1 = max(0, -dy), min(h, h - dy), max(0, -dx), min(w, w - dx)
                d = ((P[y0 + dy:y1 + dy, x0 + dx:x1 + dx] - M[y0:y1, x0:x1]) ** 2).sum(axis=2)
                np.minimum(best[y0:y1, x0:x1], d, out=best[y0:y1, x0:x1])
    return np.sqrt(best)


def _pl_lines(lab, inside, r: int):
    """Where the colour changes quickly: the drawn and painted lines inside the outline."""
    a = np.stack([_pt_box(lab[..., k], max(1, r // 2)) for k in range(3)], axis=-1)
    s = max(1, r)
    gx, gy = np.zeros(a.shape[:2], np.float32), np.zeros(a.shape[:2], np.float32)
    gx[:, s:-s] = np.sqrt(((a[:, 2 * s:] - a[:, :-2 * s]) ** 2).sum(axis=2))
    gy[s:-s] = np.sqrt(((a[2 * s:] - a[:-2 * s]) ** 2).sum(axis=2))
    g = np.maximum(gx, gy)
    crest = (g > 13) & (((gx >= gy) & (g >= np.maximum(np.roll(g, 1, 1), np.roll(g, -1, 1)))) | ((gy > gx) & (g >= np.maximum(np.roll(g, 1, 0), np.roll(g, -1, 0)))))
    return crest & (_pt_box(inside.astype(np.float32), 2 * r) > 0.999)


def _pl_wide(mask, r: int):
    return _pt_box(mask.astype(np.float32), r) > 1e-6


def _pl_objects(objects):
    if objects:
        objs = [bpy.data.objects.get(n) for n in ([objects] if isinstance(objects, str) else objects)]
        missing = [n for n, o in zip([objects] if isinstance(objects, str) else objects, objs) if o is None]
        return objs, ({"error": f"objects not found: {missing}"} if missing else None)
    return [o for o in bpy.context.scene.objects if o.type in {"MESH", "CURVE", "SURFACE", "META", "FONT"} and o.visible_get() and not o.hide_render
            and not o.name.startswith(("REF_", "_kit_", "CUT_"))], None


def _pl_photo(objs, view: str, info, w: int, h: int, f: float, samples: int):
    """A real render of these objects from the place of the picture, on nothing. Everything it changes is put back."""
    sc = bpy.context.scene
    r = sc.render
    rot, toward, right, up = _rm_axes(view, info.get("turn_deg", 0.0))
    m, (ax, ay) = float(info["m_per_px"]), info["anchor_px"]
    centre = Vector(right) * ((w * f / 2 - ax) * m) + Vector(up) * ((ay - h * f / 2) * m)
    reach = max(max((o.matrix_world @ Vector(c)).length for c in o.bound_box) for o in objs) * 2 + 10
    cam = bpy.data.cameras.new("_kit_look")
    cam.type, cam.ortho_scale, cam.clip_end = "ORTHO", max(w, h) * f * m, reach * 4
    ob = bpy.data.objects.new("_kit_look", cam)
    sc.collection.objects.link(ob)
    ob.location, ob.rotation_mode, ob.rotation_euler = centre + Vector(toward) * reach, "XYZ", [math.radians(a) for a in rot]
    path = str(Path(bpy.app.tempdir) / "kit_look.png")
    keep = {(o, a): getattr(o, a) for o, a in ((r, "engine"), (r, "resolution_x"), (r, "resolution_y"), (r, "resolution_percentage"), (r, "filepath"), (r, "film_transparent"), (r, "use_border"),
                                              (r, "use_compositing"), (r, "use_sequencer"), (sc, "camera"), (sc.view_settings, "view_transform"), (sc.view_settings, "look"),
                                              (sc.view_settings, "exposure"), (sc.view_settings, "gamma"), (r.image_settings, "file_format"), (r.image_settings, "color_mode"))}
    hidden = [o for o in sc.objects if o.type in {"MESH", "CURVE", "SURFACE", "META", "FONT", "VOLUME"} and o not in objs and not o.hide_render]
    try:
        r.engine = "CYCLES"
        cy = getattr(sc, "cycles", None)
        if cy is not None:
            keep[(cy, "samples")], keep[(cy, "use_denoising")] = cy.samples, cy.use_denoising
            cy.samples, cy.use_denoising = int(samples), True
        for o in hidden:
            o.hide_render = True
        r.resolution_x, r.resolution_y, r.resolution_percentage = w, h, 100
        r.film_transparent, r.use_border, r.use_compositing, r.use_sequencer = True, False, False, False
        sc.camera, r.filepath = ob, path
        r.image_settings.file_format, r.image_settings.color_mode = "PNG", "RGBA"
        bpy.ops.render.render(write_still=True)
        return _rm_read_rgba(path)
    finally:
        for (o, a), val in keep.items():
            try:
                setattr(o, a, val)
            except (TypeError, AttributeError):
                pass
        for o in hidden:
            o.hide_render = False
        bpy.data.objects.remove(ob, do_unlink=True)
        bpy.data.cameras.remove(cam)


# ---------------------------------------------------------------- tool: compare the look
def _pl_zoom(asset_name: str, view: str, info, objs, box) -> Dict[str, Any]:
    """One place of the picture enlarged, with its pixel numbers, and beside it the model as far as it stands."""
    if info.get("quarter_turns") or info.get("flipped"):
        return {"error": "zoom_px works for pictures that were measured upright and not mirrored"}
    ds, (cx, cy) = float(info.get("downsample", 1)), info.get("crop_px", [0, 0])[:2]
    try:
        x0, y0, x1, y1 = (float(v) for v in box)
    except (TypeError, ValueError):
        return {"error": "zoom_px: [left, top, right, bottom] in pixels of your picture"}
    x0, y0, x1, y1 = min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)
    if x1 - x0 < 4 or y1 - y0 < 4:
        return {"error": "zoom_px: the box is smaller than 4 pixels"}
    k = max(0.25, min(24.0, 720.0 / max(x1 - x0, y1 - y0)))     # points per pixel of the picture
    W, H = int(round((x1 - x0) * k)), int(round((y1 - y0) * k))
    source, rgba = Path(str(info.get("source_image", ""))), None
    if ds > 1 and source.is_file():                             # a large photo was made smaller for measuring: look at the original
        rgba, add, by = _rm_read_rgba(str(source)), (0.0, 0.0), 1.0
    if rgba is None:
        rgba, add, by = _rm_read_rgba(info["image"]), (cx, cy), ds
    u = np.floor((x0 + (np.arange(W) + 0.5) / k) / by - add[0]).astype(int)
    v = np.floor((y0 + (np.arange(H) + 0.5) / k) / by - add[1]).astype(int)
    h, w = rgba.shape[:2]
    inside = ((v >= 0) & (v < h))[:, None] & ((u >= 0) & (u < w))[None]
    cut = rgba[np.clip(v, 0, h - 1)][:, np.clip(u, 0, w - 1)]
    left = np.where(inside[..., None], cut[..., :3] * cut[..., 3:4] + 1 - cut[..., 3:4], 0.94).astype(np.float32)
    show = [left]
    if objs:
        scene = _pl_scene(objs)
        xy, z = _pl_project(scene["co"], view, info, 1.0)
        xy = ((xy + (cx, cy)) * ds - (x0, y0)) * k * 2
        ids, wa, wb, _ = _pl_raster(xy, z, scene["tri"], W * 2, H * 2)
        right = np.ones((H * 2 * W * 2, 3), np.float32)
        cell = np.flatnonzero(ids.ravel() >= 0)
        if len(cell):
            right[cell] = _PlPaint(scene).colours(ids.ravel()[cell], wa.ravel()[cell], wb.ravel()[cell])
        show.append(_pl_shrink(right.reshape(H * 2, W * 2, 3), 2))
    step = next(q for q in (2, 5, 10, 20, 50, 100, 200, 500, 1000, 5000) if q * k >= 34)
    for a in show:                                              # pixel numbers on the edge, faint lines across
        for c in range(int(math.ceil(x0 / step)) * step, int(x1) + 1, step):
            i = int(round((c - x0) * k))
            if 0 <= i < W:
                a[:, i] = 0.72 * a[:, i] + 0.28 * np.array([0.9, 0.1, 0.1], np.float32)
                if 14 < i < W - 14:
                    _pt_number(a, i, 9, str(c), 2)
        for c in range(int(math.ceil(y0 / step)) * step, int(y1) + 1, step):
            i = int(round((c - y0) * k))
            if 0 <= i < H:
                a[i] = 0.72 * a[i] + 0.28 * np.array([0.9, 0.1, 0.1], np.float32)
                if 24 < i < H - 8:
                    _pt_number(a, 16, i, str(c), 2)
    out = np.zeros((H, sum(a.shape[1] for a in show) + 8 * (len(show) - 1), 4), np.float32)
    out[..., 3] = 1.0
    x = 0
    for a in show:
        out[:, x:x + a.shape[1], :3] = a
        x += a.shape[1] + 8
    return {"asset": asset_name, "view": view, "box_px": [x0, y0, x1, y1], "enlarged": round(k, 1), "zoom": _rm_write_png(_rm_ref_dir(asset_name) / f"zoom_{view.lower()}.png", out),
            "legend": "left: the picture, right: the model in its paint" if objs else "the picture; no model yet",
            "next": "the red numbers are pixels of your picture: read corners there for points_px"}


def kit_ref_compare_look(
    asset_name: str,
    view: str = "FRONT",
    objects: Optional[List[str]] = None,
    light: str = "paint",
    gates: Optional[Dict[str, float]] = None,
    limit: int = 10,
    max_px: int = 900,
    samples: int = 24,
    zoom_px: Optional[List[float]] = None,
) -> Dict[str, Any]:
    """Outline, colours and inner lines of the model against the picture, and the largest differences first."""
    if bpy is None or np is None:
        return {"error": "ref_compare_look needs Blender's Python with numpy"}
    view = str(view or "FRONT").upper()
    if view not in _RM_VIEWS:
        return unknown_word("view", view, _RM_ORDER)
    light = str(light or "paint").lower()
    if light not in _PL_LIGHTS:
        return unknown_word("light", light, _PL_LIGHTS)
    info = _rm_load_meta(asset_name)["views"].get(view)
    if not info:
        return {"error": f"the {view} picture of '{asset_name}' is not measured yet: ref_measure first"}
    objs, err = _pl_objects(objects)
    if err:
        return err
    if zoom_px:
        return _pl_zoom(asset_name, view, info, objs, zoom_px)
    if not objs:
        return {"error": "nothing to compare: no visible model in the scene"}
    rgba = _rm_read_rgba(info["image"])
    data = _pt_load(asset_name, view)
    own_mask = Path(data["mask"]) if data and data.get("mask") else None
    mask = _rm_read_mask(str(own_mask) if own_mask and own_mask.is_file() else info["mask"])
    f = max(1, int(math.ceil(max(mask.shape) / float(max(64, int(max_px))))))
    pic = _pl_shrink((rgba[..., :3] * rgba[..., 3:4] + (1 - rgba[..., 3:4])).astype(np.float32), f)
    ref = _pl_shrink(mask.astype(np.float32), f) >= 0.5
    h, w = ref.shape
    scene = _pl_scene(objs)
    grown, info = _rm_grow(scene["co"], view, info, f, w, h)
    if any(grown):
        left, top, rest, low = grown
        pic, ref = np.pad(pic, ((top, low), (left, rest), (0, 0)), constant_values=1.0), np.pad(ref, ((top, low), (left, rest)))
        h, w = ref.shape
    xy, z = _pl_project(scene["co"], view, info, f)
    ids, wa, wb, depth = _pl_raster(xy, z, scene["tri"], w, h)
    sil = ids >= 0
    shown = np.ones((h, w, 3), np.float32)
    res: Dict[str, Any] = {"asset": asset_name, "view": view}
    reader = _PlPaint(scene)
    if light == "paint":
        cell = np.flatnonzero(sil.ravel())
        shown.reshape(-1, 3)[cell] = reader.colours(ids.ravel()[cell], wa.ravel()[cell], wb.ravel()[cell])
        if reader.guessed:
            res["note"] = f"these materials are procedural, compared by their viewport colour: {sorted(reader.guessed)[:6]}. light=\"scene\" compares a real render"
    else:
        got = _pl_photo(objs, view, info, w, h, f, samples)
        shown = got[:h, :w, :3] * got[:h, :w, 3:4] + (1 - got[:h, :w, 3:4])
    both, union = ref & sil, ref | sil
    if not both.any():
        return {**res, "pass": False, "outline": 0.0, "error": "the model does not stand where the picture shows the object: check position, scale and view"}
    r = max(1, int(round(0.0028 * max(mask.shape) / f)))
    P = _pt_lab(_pt_calm(pic, 1, 0.06))
    if light == "scene":                                        # how much brighter or darker the whole render is
        y = lambda c: float(np.median((_pl_lin(c[both]) @ np.array([0.2126, 0.7152, 0.0722], np.float32))))
        gain = max(1e-3, y(pic)) / max(1e-3, y(shown))
        res["render_brightness"] = round(1 / gain, 2)
        if not 0.87 < gain < 1.15:
            res["brightness_fix"] = f"the render is {'darker' if gain > 1 else 'brighter'} than the picture: exposure {math.log2(gain):+.2f}, or change the lights"
    M = _pt_lab(shown)
    tol = 12.0 if light == "paint" else 18.0
    dist = _pl_closest(P, M, r)
    fits = both & (dist < tol)
    lp, lm = _pl_lines(P, ref & sil, r), _pl_lines(M, ref & sil, r)
    reach = max(2, 2 * r)
    found = float((lp & _pl_wide(lm, reach)).sum()) / max(1, int(lp.sum()))
    right = float((lm & _pl_wide(lp, reach)).sum()) / max(1, int(lm.sum()))
    lines = 2 * found * right / max(1e-6, found + right) if lp.sum() > 30 else 1.0
    g = {**_PL_GATES, **{str(k).lower(): float(v) for k, v in (gates or {}).items()}}
    # a thin, jagged figure is nearly all outline: what lies within r pixels of it is rounding, not a mistake
    seam = _pl_wide(ref, r) & _pl_wide(~ref, r)
    off = (ref ^ sil) & ~seam
    outline, colour = 1.0 - float(off.sum()) / max(1, int(union.sum())), float(fits.sum()) / max(1, int(both.sum()))
    look = 1.0 - float((off | (both & ~fits)).sum()) / max(1, int(union.sum()))
    res.update(outline=round(outline, 3), colour=round(colour, 3), lines=round(lines, 3), look=round(look, 3), outline_iou=round(_rm_iou(ref, sil), 3), tolerance_px=r * f, colour_distance=round(float(dist[both].mean()), 1),
               lines_found=round(found, 3), lines_right=round(right, 3), gates=g, light=light)
    res["pass"] = bool(outline >= g["outline"] and colour >= g["colour"] and lines >= g["lines"])
    # the largest patches that are wrong, each with its place, its object and both colours
    wrong = union & ~fits
    wrong &= _pt_box(wrong.astype(np.float32), 1) > 0.55
    centres = _pt_colours(P[ref], 12, 0.01)
    fam = ((P[..., None, :] - centres[None, None]) ** 2).sum(axis=-1).argmin(axis=-1)
    who = np.where(sil, scene["obj"][np.maximum(ids, 0)], len(scene["names"]))
    state = np.where(ref & ~sil, 0, np.where(sil & ~ref, 1, 2))
    key = np.where(wrong, 1 + state + 3 * (np.where(state == 1, 0, fam) + 13 * who), 0).astype(np.int64)
    patch, n = _pt_patches(key)
    size = np.bincount(patch.ravel(), minlength=n)
    size[np.unique(patch[key == 0])] = 0
    fixes = []
    for i in np.argsort(-size)[:max(1, int(limit))]:
        if size[i] < max(6, 0.0004 * ref.sum()):
            break
        ys, xs = np.nonzero(patch == i)
        cx, cy = float(xs.mean()), float(ys.mean())
        k = int(((xs - cx) ** 2 + (ys - cy) ** 2).argmin())
        px, py = int(xs[k]), int(ys[k])
        kind = int(state[py, px])
        ax, ay = (px + 0.5) * f, (py + 0.5) * f
        place = _rm_px_to_world(view, ax, ay, float(info["m_per_px"]), info["anchor_px"], info.get("turn_deg", 0.0))
        fix = {"what": ("nothing there: the picture shows a part", "sticks out of the picture's outline", "wrong colour")[kind], "px": int(size[i]), "share": round(float(size[i]) / float(ref.sum()), 3),
               "at_px": [round(v, 1) for v in _rm_px_to_source(info, ax, ay)], "box_px": _rm_box_to_source(info, (int(xs.min()) * f, int(ys.min()) * f, (int(xs.max()) + 1) * f, (int(ys.max()) + 1) * f)), "at_m": [round(float(c), 3) for c in place],
               "where": _rm_where(view, patch == i)}
        if kind != 1:
            fix["picture"] = _pt_hex(np.median(pic[ys, xs], axis=0))
        if kind != 0:
            fix["model"], fix["object"] = _pt_hex(np.median(shown[ys, xs], axis=0)), scene["names"][int(who[py, px])]
        if data and kind != 1:
            cx, cy = ax - grown[0] * f, ay - grown[1] * f
            fix["region"] = next((p["id"] for p in data["parts"] if p["box_px"][0] <= cx <= p["box_px"][2] and p["box_px"][1] <= cy <= p["box_px"][3]
                                  and _pl_in_part(p, cx, cy)), None)
        fixes.append({k: v for k, v in fix.items() if v is not None})
    res["fix"] = fixes
    # picture | model | what is wrong
    heat = np.ones((h, w, 3), np.float32)
    heat[both] = 0.86
    grade = np.clip((dist - 0.5 * tol) / (3 * tol), 0, 1)[..., None]
    heat = np.where((both & ~fits)[..., None], (1 - grade) * np.array([1.0, 0.80, 0.25], np.float32) + grade * np.array([0.85, 0.10, 0.05], np.float32), heat)
    heat[ref & ~sil], heat[sil & ~ref] = (0.15, 0.35, 0.95), (0.70, 0.15, 0.85)
    show = np.ones((h, w * 3 + 16, 4), np.float32)
    show[:, :w, :3], show[:, w + 8:2 * w + 8, :3], show[:, 2 * w + 16:, :3] = pic, shown, heat
    res["picture"] = _rm_write_png(_rm_ref_dir(asset_name) / f"look_{view.lower()}.png", show)
    res["legend"] = "left: the picture, middle: the model, right: grey fits, yellow to red = wrong colour, blue = part missing, violet = sticks out"
    if not res["pass"]:
        low = min((("outline", outline), ("colour", colour), ("lines", lines)), key=lambda q: q[1] - g[q[0]])[0]
        res["next"] = {"outline": "the outline is furthest off: move or rebuild the parts named under fix, blue and violet first",
                       "colour": "the colours are furthest off: material_from_ref paints the parts from the picture, or set the colours named under fix",
                       "lines": "the drawing inside is missing: ref_trace, then material_from_ref (details as paint), or build the parts named under fix"}[low]
    return res


def _pl_in_part(p, x: float, y: float) -> bool:
    hit = False
    for lp in [p["outline_px"]] + p["holes_px"]:
        for (x1, y1), (x2, y2) in zip(lp, lp[1:] + lp[:1]):
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                hit = not hit
    return hit


# ---------------------------------------------------------------- the picture as paint
def _pl_fill_polys(loops, w: int, h: int, x0: float, y0: float, k: float):
    """Even-odd filled polygons on a w x h grid; k = grid pixels per picture pixel, x0, y0 = picture place of its corner."""
    out = np.zeros((h, w), bool)
    P = [(np.asarray(lp, np.float64) - (x0, y0)) * k for lp in loops]
    lo = np.floor(np.min([p.min(axis=0) for p in P], axis=0)).astype(int)
    hi = np.ceil(np.max([p.max(axis=0) for p in P], axis=0)).astype(int)
    a, b, c, d = max(0, lo[0]), max(0, lo[1]), min(w, hi[0] + 1), min(h, hi[1] + 1)
    if a >= c or b >= d:
        return out
    flips = np.zeros((d - b, c - a + 1), np.int32)
    ys = np.arange(b, d) + 0.5
    for p in P:
        q = np.roll(p, -1, axis=0)
        for (x1, y1), (x2, y2) in zip(p, q):
            if y1 == y2:
                continue
            i0, i1 = np.searchsorted(ys, min(y1, y2), "left"), np.searchsorted(ys, max(y1, y2), "left")
            if i0 >= i1:
                continue
            x = x1 + (ys[i0:i1] - y1) * (x2 - x1) / (y2 - y1)
            j = np.clip(np.ceil(x - 0.5).astype(int) - a, 0, c - a)
            np.add.at(flips, (np.arange(i0, i1), j), 1)
    out[b:d, a:c] = np.cumsum(flips, axis=1)[:, :-1] % 2 == 1
    return out


def _pl_lost(pic, parts, colours, label):
    """Where flat regions leave something out (a pattern, a soft shade, lines thinner than two pixels): how much of the
    picture itself belongs there, 0-1 for every pixel. Along the outline never: there the background shines through."""
    H, W = label.shape
    z = 3 if max(H, W) <= 1100 else 2 if max(H, W) <= 2200 else 1
    big = np.full((H * z, W * z), -1, np.int32)
    for i, p in enumerate(parts):
        if not p.get("see_through"):
            big[_pl_fill_polys([p["outline_px"]] + p["holes_px"], W * z, H * z, 0.0, 0.0, float(z))] = i
    own = np.repeat(np.repeat(pic, z, axis=0), z, axis=1)
    flat = np.where((big >= 0)[..., None], colours[np.maximum(big, 0)], own).astype(np.float32)
    flat = _pl_shrink(flat, z) if z > 1 else flat
    soft = lambda a: np.dstack([_pt_box(a[..., c].astype(np.float32), 1) for c in range(3)])
    off = np.sqrt(((_pt_lab(soft(flat)) - _pt_lab(soft(pic))) ** 2).sum(axis=2))
    w = np.clip((off - 11.0) / 8.0, 0, 1)
    w = _pt_box(np.where(_pl_wide(w > 0.5, 1), np.maximum(w, 0.7), w).astype(np.float32), 1)
    w[_pl_wide(label < 0, 2)] = 0.0
    return w


def _pl_spread(label, reach: Optional[float] = None, else_: int = 0):
    """Every empty place (-1) takes the number of the nearest filled one; farther than reach away it takes else_."""
    h, w = label.shape
    if (label >= 0).all() or not (label >= 0).any():
        return label
    yy, xx = np.mgrid[0:h, 0:w].astype(np.int32)
    sy, sx = np.where(label >= 0, yy, -10 ** 6), np.where(label >= 0, xx, -10 ** 6)
    best = np.where(label >= 0, 0, np.iinfo(np.int64).max).astype(np.int64)
    step = 1 << max(0, int(math.ceil(math.log2(max(h, w)))) - 1)
    steps = []
    while step >= 1:
        steps.append(step)
        step //= 2
    for s in steps + [1]:
        for dy in (-s, 0, s):
            for dx in (-s, 0, s):
                if not (dx or dy):
                    continue
                y0, y1, x0, x1 = max(0, -dy), min(h, h - dy), max(0, -dx), min(w, w - dx)
                if y0 >= y1 or x0 >= x1:
                    continue
                cy, cx = sy[y0 + dy:y1 + dy, x0 + dx:x1 + dx], sx[y0 + dy:y1 + dy, x0 + dx:x1 + dx]
                d = (cy.astype(np.int64) - yy[y0:y1, x0:x1]) ** 2 + (cx.astype(np.int64) - xx[y0:y1, x0:x1]) ** 2
                near = d < best[y0:y1, x0:x1]
                if near.any():
                    best[y0:y1, x0:x1][near] = d[near]
                    sy[y0:y1, x0:x1][near], sx[y0:y1, x0:x1][near] = cy[near], cx[near]
    out = label[sy, sx]
    if reach is not None:
        out[best > reach * reach] = else_
    return out


def _pl_contour(seen, light, most: int):
    """The dark line a cartoon has round every part: how many pixels wide it is on this one, 0 when there is none, and
    the strip along the edge in which it lies. light = lightness of the picture; a part that is dark all over has no line."""
    ys, xs = np.nonzero(seen)
    if not len(ys):
        return 0, None
    y0, y1, x0, x1 = max(0, ys.min() - 1), ys.max() + 2, max(0, xs.min() - 1), xs.max() + 2
    here = np.pad(seen[y0:y1, x0:x1], 1)
    dark = np.pad(light[y0:y1, x0:x1] < 42.0, 1)
    out, rings = ~here, []
    for _ in range(most + 2):                                   # ring by ring from the edge inwards: how much of it is dark
        wider = _pl_wide(out, 1)
        ring = wider & ~out
        rings.append(float(dark[ring].mean()) if ring.any() else 1.0)
        out = wider
    start = next((i for i in range(min(3, len(rings))) if rings[i] >= 0.5), None)     # the outermost pixel is half background: it may look pale
    end = next((i for i in range(start, len(rings)) if rings[i] < 0.5), None) if start is not None else None
    if end is None:
        return 0, None
    return end, _pl_wide(~seen, end + 3)


def _pl_between(a, u, v):
    """Values of a picture at the places u (across) x v (down), mixed from the four pixels round each."""
    iu, iv = u.astype(int), v.astype(int)
    fu, fv = (u - iu)[None, :, None].astype(np.float32), (v - iv)[:, None, None].astype(np.float32)
    return (a[iv][:, iu] * (1 - fu) + a[iv][:, iu + 1] * fu) * (1 - fv) + (a[iv + 1][:, iu] * (1 - fu) + a[iv + 1][:, iu + 1] * fu) * fv


def _pl_pack(sizes, side: int, gap: int):
    """Places for rectangles (picture pixels) on a square texture: the largest scale at which all fit, in rows."""
    order = sorted(range(len(sizes)), key=lambda i: -sizes[i][1])

    def rows(k):
        x = y = tall = 0
        out = {}
        for i in order:
            w, h = int(math.ceil(sizes[i][0] * k)) + 2 * gap, int(math.ceil(sizes[i][1] * k)) + 2 * gap
            if w > side or h > side:
                return None
            if x + w > side:
                x, y, tall = 0, y + tall, 0
            if y + h > side:
                return None
            out[i] = (x + gap, y + gap)
            x, tall = x + w, max(tall, h)
        return out
    lo, hi, best = 0.0, side / max(1e-6, max(max(s) for s in sizes)), None
    for _ in range(26):
        k = (lo + hi) / 2
        got = rows(k)
        if got:
            lo, best = k, (k, got)
        else:
            hi = k
    return best


def kit_material_from_ref(
    objects: List[str],
    asset_name: str,
    view: str = "FRONT",
    source: str = "trace",
    texture_px: int = 1024,
    back: Any = "auto",
    regions: Optional[Dict[str, List[str]]] = None,
    glow: Any = None,
    glow_strength: float = 1.0,
    roughness: float = 0.6,
    metallic: float = 0.0,
    name: Optional[str] = None,
    keep_materials: bool = False,
    patch: bool = True,
    contour: str = "auto",
) -> Dict[str, Any]:
    """Paint objects with what the picture shows of them: one texture for all, one material."""
    if bpy is None or np is None:
        return {"error": "material_from_ref needs Blender's Python with numpy"}
    view = str(view or "FRONT").upper()
    if view not in _RM_VIEWS:
        return unknown_word("view", view, _RM_ORDER)
    source = str(source or "trace").lower()
    if source not in _PL_SOURCES:
        return unknown_word("source", source, _PL_SOURCES)
    contour = str(contour or "auto").lower()
    if contour not in _PL_CONTOURS:
        return unknown_word("contour", contour, _PL_CONTOURS)
    backs = back if isinstance(back, dict) else {"": back}
    for b in backs.values():
        if str(b).lower() not in _PL_BACKS and not (isinstance(b, str) and b.startswith("#") and len(b) == 7):
            return unknown_word("back", b, _PL_BACKS + ("#RRGGBB",))
    info = _rm_load_meta(asset_name)["views"].get(view)
    if not info:
        return {"error": f"the {view} picture of '{asset_name}' is not measured yet: ref_measure first"}
    objs, err = _pl_objects([objects] if isinstance(objects, str) else objects)
    if err:
        return err
    if any(o.type != "MESH" for o in objs):
        return {"error": f"only meshes can take a texture: convert {[o.name for o in objs if o.type != 'MESH']} first"}
    side = int(texture_px)
    if not 64 <= side <= 8192:
        return {"error": "texture_px must be 64-8192"}
    data = _pt_load(asset_name, view)
    if source == "trace" and data is None:
        return {"error": f"source \"trace\" needs a traced picture: ref_trace(asset_name=..., view=\"{view}\", shades=\"keep\") first, or source=\"picture\""}
    parts = data["parts"] if data else []
    number = {p["id"]: i for i, p in enumerate(parts)}
    rgba = _rm_read_rgba(info["image"])
    mask = _rm_read_mask(data["mask"] if data and data.get("mask") and Path(data["mask"]).is_file() else info["mask"])
    H, W = mask.shape
    # what the picture shows of each object: seen by the picture's camera, in front of all the others
    scene = _pl_scene(objs + [o for o in _pl_objects(None)[0] if o not in objs])
    xy, z = _pl_project(scene["co"], view, info)
    ids, _, _, _ = _pl_raster(xy, z, scene["tri"], W, H)
    who = np.where(ids >= 0, scene["obj"][np.maximum(ids, 0)], -1)
    at = {n: i for i, n in enumerate(scene["names"])}
    label = np.full((H, W), -1, np.int32)
    if source == "trace":
        for i, p in enumerate(parts):
            if not p.get("see_through"):
                label[_pl_fill_polys([p["outline_px"]] + p["holes_px"], W, H, 0.0, 0.0, 1.0)] = i
    given = {k: [r.upper() for r in ([v] if isinstance(v, str) else v)] for k, v in (regions or {}).items()}
    wrong = sorted({r for v in given.values() for r in v if r not in number and not any(p["paint"] == r for p in parts)})
    if wrong or any(k not in at for k in given):
        return {"error": f"regions: unknown {wrong or [k for k in given if k not in at]}"}
    jobs, warn, mine_of = [], [], {}
    for ob in objs:
        tag = {}
        try:
            tag = json.loads(ob.get("kit_trace", "{}"))
        except (TypeError, ValueError):
            pass
        mirrored = tag.get("side", 1) < 0
        if ob.name in given:
            mine = {number[p["id"]] for p in parts if p["id"] in given[ob.name] or p["paint"] in given[ob.name]}
        elif tag.get("asset") == asset_name and tag.get("view") == view and source == "trace" and tag.get("stamp") == data.get("stamp") and all(r in number for r in tag.get("regions", ["?"])):
            mine = {number[r] for r in tag["regions"]}
        else:
            mine = None                                         # what is seen of it (also when the picture was traced again since)
        mine_of[ob.name] = (mine, mirrored)
    tiles: List[Dict[str, Any]] = []
    light_of = _pt_lab(_pt_calm((rgba[..., :3] * rgba[..., 3:4] + (1 - rgba[..., 3:4])).astype(np.float32), 1, 0.05))[..., 0]
    tones = _pt_lab(np.array([[int(p["color"][q:q + 2], 16) / 255 for q in (1, 3, 5)] for p in parts], np.float32))[:, 0] if parts else np.zeros(0, np.float32)
    lines_px: List[int] = []
    M = {o.name: np.array(o.matrix_world, np.float64) for o in objs}
    for ob in objs:
        mine, mirrored = mine_of[ob.name]
        me = ob.data
        c = np.empty(len(me.vertices) * 3, np.float64)
        me.vertices.foreach_get("co", c)
        world = c.reshape(-1, 3) @ M[ob.name][:3, :3].T + M[ob.name][:3, 3]
        if mirrored:
            world = world * np.array([-1.0, 1.0, 1.0])
        px, _ = _pl_project(world, view, info)
        normal = np.empty(len(me.polygons) * 3, np.float64)
        me.polygons.foreach_get("normal", normal)
        nw = normal.reshape(-1, 3) @ np.linalg.inv(M[ob.name][:3, :3])
        if mirrored:
            nw = nw * np.array([-1.0, 1.0, 1.0])
        nw /= np.maximum(np.linalg.norm(nw, axis=1, keepdims=True), 1e-12)
        toward = np.array(_rm_axes(view, info.get("turn_deg", 0.0))[1])
        away = nw @ toward < -0.05
        seen = who == at.get(ob.name, -2)
        lo, hi = px.min(axis=0) - 0.5, px.max(axis=0) + 0.5
        how = str(backs.get(ob.name, backs.get("", "auto")))
        if how.lower() == "auto":                               # a flat plate shows its drawing on both sides, a body only what reaches its outline
            box = sorted(ob.dimensions)
            form = ob.get("kit_form") or ("plate" if box[0] < 0.18 * box[1] else "round")
            how = "same" if form == "plate" else "shell"
        if how.lower() == "plain":                              # the colour that covers most of what is seen of it
            here = label[np.isin(label, list(mine)) if mine is not None else seen & (label >= 0)]
            if len(here):
                how = parts[int(np.bincount(here).argmax())]["color"]
            else:
                how = _pt_hex(np.median(rgba[seen & mask][:, :3], axis=0)) if (seen & mask).any() else "same"
        width, band = (0, None) if contour == "keep" else _pl_contour(seen & mask, light_of, max(3, int(0.022 * max(H, W))))
        jobs.append({"ob": ob, "px": px, "away": away, "seen": seen, "line": width, "band": band, "mine": mine, "lo": lo, "hi": hi, "back": how if how.startswith("#") else how.lower(), "mirrored": mirrored})
    # a cartoon line runs round nearly every part; a dark rim on one of them alone is its design
    area = [int(j["seen"].sum()) for j in jobs]
    if sum(a for a, j in zip(area, jobs) if j["line"]) > 0.4 * max(1, sum(area)):
        lines_px = [j["line"] for j in jobs if j["line"]]
        for j in jobs:
            here = j["seen"] & mask
            if not j["line"] and here.any() and float((light_of[here] < 42.0).mean()) < 0.6:      # partly hidden: too little of its line shows
                j["band"] = _pl_wide(~j["seen"], int(np.median(lines_px)) + 3)
    else:
        for j in jobs:
            j["band"] = None
    # one tile per object for its front, twins share it, one more for the back where that differs
    def same_tile(a, b):
        return a["mine"] is not None and a["mine"] == b["mine"] and np.abs(a["lo"] - b["lo"]).max() < 1.5 and np.abs(a["hi"] - b["hi"]).max() < 1.5
    for j in jobs:
        twin = next((k for k in jobs if k is not j and "tile" in k and same_tile(k, j)), None)
        if twin is not None:
            j["tile"] = twin["tile"]
            if j["back"] == "shell" and j["away"].any() and "back_tile" not in twin:
                twin["back_tile"] = len(tiles)
                tiles.append({"job": twin, "kind": "shell"})
            j["back_tile"] = twin.get("back_tile", j["tile"])
            continue
        j["tile"] = len(tiles)
        tiles.append({"job": j, "kind": "front"})
        if j["away"].any() and j["back"] == "shell":
            j["back_tile"] = len(tiles)
            tiles.append({"job": j, "kind": "shell"})
    plain = sorted({j["back"] for j in jobs if j["back"].startswith("#")})
    # what each tile shows
    for t in tiles:
        j = t["job"]
        x0, y0, x1, y1 = (int(v) for v in (math.floor(j["lo"][0]) - 1, math.floor(j["lo"][1]) - 1, math.ceil(j["hi"][0]) + 1, math.ceil(j["hi"][1]) + 1))
        t["box"] = (x0, y0, x1, y1)
        if source == "trace":
            if j["mine"] is None:
                clear = j["seen"] & ~_pl_wide((who >= 0) & ~j["seen"], 1)
                j["clear"] = clear if clear.sum() > 0.3 * j["seen"].sum() else j["seen"]
                got = np.bincount(label[j["clear"] & (label >= 0)], minlength=len(parts))
                whole = np.bincount(label[(who >= 0) & (label >= 0)], minlength=len(parts))
                use = set()
                for i in np.flatnonzero(got).tolist():
                    if got[i] < 0.5 * whole[i]:                 # shown mostly by another object: is this only what spills over the border?
                        here = j["clear"] & (label == i)
                        spill = here & _pl_wide((label == i) & (who >= 0) & ~j["seen"], 3)
                        if spill.sum() > 0.85 * here.sum():
                            continue
                    use.add(i)
                t["cut"] = True                                 # a region that runs on over a neighbour ends where the object ends
            else:
                use = set(j["mine"])
            t["use"] = use
    if not tiles:
        return {"error": "nothing to paint"}
    empty = [t["job"]["ob"].name for t in tiles if source == "trace" and not t["use"]]
    if empty:
        warn.append(f"the picture shows nothing of {sorted(set(empty))[:8]} (hidden behind other parts): they get the nearest colour")
    sizes = [(t["box"][2] - t["box"][0], t["box"][3] - t["box"][1]) for t in tiles]
    gap = max(2, side // 256)
    extra = (gap * 4) if plain else 0
    packed = _pl_pack(sizes + ([(1e-3, 1e-3)] * len(plain)), side - extra, gap)
    if packed is None:
        return {"error": f"{len(tiles)} parts do not fit on {side} px: texture_px={side * 2}"}
    k, spots = packed
    paint = np.zeros((side, side, 3), np.float32)
    light_map = np.zeros((side, side, 3), np.float32)
    done = np.zeros((side, side), bool)
    colours = np.array([[int(p["color"][q:q + 2], 16) / 255 for q in (1, 3, 5)] for p in parts], np.float32) if parts else np.zeros((0, 3), np.float32)
    shine = {str(g).upper() for g in ([glow] if isinstance(glow, str) else glow or [])}
    lit = np.array([p["id"] in shine or p["paint"] in shine for p in parts], bool) if parts else np.zeros(0, bool)
    if shine and not lit.any():
        return {"error": f"glow: no such region or paint: {sorted(shine)}", "paints": [c["paint"] for c in data["paints"]] if data else []}
    ss = 2 if side <= 2048 else 1                               # drawn finer, then averaged: smooth edges
    lost = shown_pic = None
    if source == "trace" and patch:
        shown_pic = _pt_calm((rgba[..., :3] * rgba[..., 3:4] + (1 - rgba[..., 3:4])).astype(np.float32), 1, 0.03)
        lost = _pl_lost(shown_pic, parts, colours, label)
    seen_label = np.where(mask, 0, -1)
    for i, t in enumerate(tiles):
        x0, y0, x1, y1 = t["box"]
        tw, th = int(math.ceil((x1 - x0) * k)) + 2 * gap, int(math.ceil((y1 - y0) * k)) + 2 * gap
        ox, oy = spots[i][0] - gap, spots[i][1] - gap
        fx, fy = x0 - gap / k, y0 - gap / k                     # picture place of the tile's corner
        j = t["job"]
        if source == "trace":
            lab = np.full((th * ss, tw * ss), -1, np.int32)
            for r in sorted(t["use"], key=lambda r: -parts[r]["area_px"]):
                p = parts[r]
                lab[_pl_fill_polys([p["outline_px"]] + p["holes_px"], tw * ss, th * ss, fx, fy, k * ss)] = r
            gx = np.clip(np.floor(fx + (np.arange(tw * ss) + 0.5) / (k * ss)).astype(int), 0, W - 1)
            gy = np.clip(np.floor(fy + (np.arange(th * ss) + 0.5) / (k * ss)).astype(int), 0, H - 1)
            if t.get("cut"):                                    # only where the object itself is seen, a pixel away from what covers it
                lab[~j["clear"][gy][:, gx]] = -1
            if j["band"] is not None and (t["kind"] == "shell" or contour == "drop"):       # the drawn line round the part belongs to this one view
                bare = np.where(j["band"][gy][:, gx] & (tones[np.maximum(lab, 0)] < 45.0), -1, lab)
                lab = bare if (bare >= 0).any() else lab
            if t["kind"] == "shell" and (lab >= 0).any():       # without what lies inside: only regions that reach the outline
                rim = _pl_wide(~(lab >= 0), max(1, int(1.6 * k * ss))) & (lab >= 0)
                edge = np.bincount(lab[rim], minlength=len(parts))
                whole = np.bincount(lab[lab >= 0], minlength=len(parts))
                keep = (edge > 0.10 * np.sqrt(np.maximum(whole, 1)) * k * ss) & (edge > 0)
                if keep.any():
                    lab[(lab >= 0) & ~keep[np.maximum(lab, 0)]] = -1
            if not (lab >= 0).any():                            # nothing seen: the colour of the nearest region
                mid = (j["lo"] + j["hi"]) / 2
                near = min(range(len(parts)), key=lambda r: math.dist(parts[r]["mid_px"], mid))
                lab[:] = near
            real = (lab >= 0) & ~lit[np.maximum(lab, 0)]
            most = int(np.bincount(lab[lab >= 0], minlength=len(parts)).argmax())   # far from anything seen: its main colour, no streaks
            lab = _pl_spread(lab, 0.09 * math.hypot(*lab.shape), most)
            fine = colours[lab]
            if lost is not None and t["kind"] == "front":       # what the regions leave out comes from the picture itself
                u = np.clip(fx + (np.arange(tw * ss) + 0.5) / (k * ss) - 0.5, 0, W - 1.001)
                v = np.clip(fy + (np.arange(th * ss) + 0.5) / (k * ss) - 0.5, 0, H - 1.001)
                share = (_pl_between(lost[..., None], u, v)[..., 0] * real)[..., None]
                if share.max() > 0.02:
                    fine = fine * (1 - share) + _pl_between(shown_pic, u, v) * share
            fine = _pl_lin(fine)
            if lit.any():                                       # what glows brings its own light: little of the lamps' light on top
                light_map[oy:oy + th, ox:ox + tw] = _pl_srgb(_pl_shrink(fine * lit[lab][..., None], ss))
                fine = fine * np.where(lit[lab], 0.12, 1.0)[..., None].astype(np.float32)
            tile = _pl_srgb(_pl_shrink(fine, ss))
        else:
            own = j["seen"] & mask if j["mine"] is None else np.isin(label, list(j["mine"]))
            if j["band"] is not None and (t["kind"] == "shell" or contour == "drop"):
                bare = own & ~_pl_wide(j["band"] & (light_of < 62.0) & own, 1)
                own = bare if bare.any() else own
            calm_own = own & (_pt_box((~mask).astype(np.float32), 1) < 1e-6)
            own = calm_own if calm_own.sum() > 8 else own
            if not own.any():
                own = seen_label >= 0
            a, b = max(0, x0 - 2), max(0, y0 - 2)
            c, d = min(W, x1 + 2), min(H, y1 + 2)
            idx = np.where(own[b:d, a:c], np.arange((d - b) * (c - a)).reshape(d - b, c - a), -1).astype(np.int32)
            if not (idx >= 0).any():
                idx = np.arange(idx.size).reshape(idx.shape).astype(np.int32)
            src = rgba[b:d, a:c, :3].reshape(-1, 3)[_pl_spread(idx)]
            u = np.clip(fx + (np.arange(tw) + 0.5) / k - a - 0.5, 0, c - a - 1.001)
            v = np.clip(fy + (np.arange(th) + 0.5) / k - b - 0.5, 0, d - b - 1.001)
            tile = _pl_between(src, u, v)
        paint[oy:oy + th, ox:ox + tw] = tile
        done[oy:oy + th, ox:ox + tw] = True
        t["uv"] = lambda q, ox=ox, oy=oy, fx=fx, fy=fy: np.stack([(ox + (q[:, 0] - fx) * k) / side, 1 - (oy + (q[:, 1] - fy) * k) / side], axis=1)
    swatch = {}
    for i, c in enumerate(plain):
        x, y = side - extra + gap // 2, min(side - 1, i * gap * 4)
        paint[y:y + gap * 4, side - extra:] = [int(c[q:q + 2], 16) / 255 for q in (1, 3, 5)]
        swatch[c] = ((x + gap) / side, 1 - (y + gap * 2) / side)
    if not done.all():                                          # no black between the tiles: small pictures of it stay clean
        fill = np.median(paint[done], axis=0) if done.any() else 0.5
        rest = ~done
        if extra:
            rest[:, side - extra:] = False
        paint[rest] = fill
    # texture, material, UV maps
    label_name = name or f"MAT_{asset_name}_Paint"
    base = label_name[4:] if label_name.startswith("MAT_") else label_name

    def to_image(title, rgb):
        im = bpy.data.images.get(title)
        if im is not None and tuple(im.size) != (side, side):
            bpy.data.images.remove(im)
            im = None
        if im is None:
            im = bpy.data.images.new(title, width=side, height=side, alpha=False)
        px = np.ones((side, side, 4), np.float32)
        px[..., :3] = np.clip(rgb[::-1], 0, 1)
        im.pixels.foreach_set(px.ravel())
        im.update()
        path = _rm_ref_dir(asset_name) / f"{title}.png"
        im.filepath_raw, im.file_format = str(path), "PNG"
        im.save()
        if im.packed_file:                                      # painted a second time: the .blend would keep the first paint
            im.unpack(method="REMOVE")
        im.pack()
        return im, str(path)
    im, path = to_image(f"T_{base}_Color", paint)
    mat = bpy.data.materials.get(label_name) or bpy.data.materials.new(label_name)
    if hasattr(mat, "use_nodes") and not mat.use_nodes:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image, tex.location, bsdf.location, out.location = im, (-620, 200), (-260, 200), (60, 200)
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    bsdf.inputs["Roughness"].default_value, bsdf.inputs["Metallic"].default_value = float(roughness), float(metallic)
    gloss = bsdf.inputs.get("Specular IOR Level") or bsdf.inputs.get("Specular")
    if gloss is not None:                                       # shine lies in the drawing already; more would wash the colours out
        gloss.default_value = 0.5 if float(metallic) > 0 or float(roughness) < 0.4 else 0.08
    files = {"color": path}
    if lit.any() and source == "trace":
        im2, files["glow"] = to_image(f"T_{base}_Glow", light_map)
        tex2 = nt.nodes.new("ShaderNodeTexImage")
        tex2.image, tex2.location = im2, (-620, -160)
        nt.links.new(tex2.outputs["Color"], bsdf.inputs.get("Emission Color") or bsdf.inputs["Emission"])
        bsdf.inputs["Emission Strength"].default_value = float(glow_strength)
        try:
            mat.cycles.emission_sampling = "NONE"               # it shines for the eye and does not colour its neighbours; faster too
        except (AttributeError, TypeError):
            pass
    mat.diffuse_color = (*[float(v) for v in _pl_lin(np.median(paint[done], axis=0))], 1.0)
    for j in jobs:
        me = j["ob"].data
        if me.users > 1:
            me = j["ob"].data = me.copy()
        layer = me.uv_layers.get("UVMap") or (me.uv_layers[0] if me.uv_layers else me.uv_layers.new(name="UVMap"))
        layer.active = layer.active_render = True
        starts, totals, corners = (np.empty(n, np.int32) for n in (len(me.polygons), len(me.polygons), len(me.loops)))
        me.polygons.foreach_get("loop_start", starts)
        me.polygons.foreach_get("loop_total", totals)
        me.loops.foreach_get("vertex_index", corners)
        behind = np.zeros(len(me.loops), bool)
        order = np.argsort(starts)
        behind[:] = np.repeat(j["away"][order], totals[order])
        uv = tiles[j["tile"]]["uv"](j["px"][corners])
        if j["back"].startswith("#"):
            uv[behind] = swatch[j["back"]]
        elif j.get("back_tile", j["tile"]) != j["tile"]:
            uv[behind] = tiles[j["back_tile"]]["uv"](j["px"][corners[behind]])
        layer.data.foreach_set("uv", uv.astype(np.float32).ravel())
        if not keep_materials or not me.materials:
            me.materials.clear()
            me.materials.append(mat)
            me.polygons.foreach_set("material_index", np.zeros(len(me.polygons), np.int32))
        else:
            slot = next((i for i, m in enumerate(me.materials) if m == mat), None)
            if slot is None:
                me.materials.append(mat)
        me.update()
    res = {"material": mat.name, "texture": files, "texture_px": side, "texels_per_picture_px": round(k, 2), "objects": [o.name for o in objs], "tiles": len(tiles), "source": source,
           "next": f"ref_compare_look(asset_name=\"{asset_name}\", view=\"{view}\") shows what still differs"}
    if lost is not None:
        res["from_the_picture_itself"] = round(float((lost > 0.5)[label >= 0].mean()), 3)
    if lines_px:
        res["contour"] = {"parts": len(lines_px), "width_px": int(np.median(lines_px)), "left_out": "everywhere" if contour == "drop" else "on the back"}
        if contour == "auto" and any(j["back"] == "shell" for j in jobs):
            res["contour"]["note"] = ("the picture draws a dark line round its parts; painted on a round body it becomes a dark band from the side. For a model seen from all sides: "
                                      "contour=\"drop\", then look_apply_theme(theme=\"cartoon\", outline=true) draws such a line in 3D")
    if source == "picture" and k > 2.2:
        res["note"] = "the texture is finer than the picture: soft close up. source=\"trace\" draws crisp edges at any size"
    if warn:
        res["warning"] = "; ".join(warn)
    return res
