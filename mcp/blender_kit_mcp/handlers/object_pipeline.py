"""
Object pipeline for blender-kit v4.4: sculpt any mesh, give it a theme's look, and animate it.

  kit_sculpt         sculpt strokes as data (draw, clay, inflate, grab, smooth, flatten, pinch, crease, noise)
                     plus remesh, subdivide and symmetrize; runs headless and with the Blender window open
  kit_theme_look     a theme's look on objects: materials (PBR, painted, flat, toon, cel, halftone), outlines
                     (inverted hull), render settings and an optional light rig; action apply | check | remove
  kit_object_motion  object animation presets (spin, bob, float, bounce, squash_stretch, pulse, shake, swing,
                     hinge, orbit, wobble, pop_in, path) with the theme's timing (smooth, snappy, twos, threes, stepped, hold)

Sizes are relative to the object (radius in metres, outline width as a fraction of the object's size), so the
same call works on a coin and on a house. Themes: realistic, stylized, lowpoly, voxel, cartoon, anime, comic, pixel.
"""
import json
import math
from typing import Any, Dict, List, Optional, Tuple

try:
    import bpy
    import bmesh
    from mathutils import Matrix, Vector, noise as mu_noise
    from mathutils.bvhtree import BVHTree as _OpBVH
except ImportError:
    bpy = None
    bmesh = None
    Matrix = None
    Vector = None
    mu_noise = None
    _OpBVH = None

try:
    import numpy as np
except ImportError:
    np = None

try:
    from .modeling_subd import _apply_single_modifier_depsgraph
    from .session_store import linear_rgb, unknown_word
except ImportError:
    from modeling_subd import _apply_single_modifier_depsgraph
    from session_store import linear_rgb, unknown_word

_OP_THEMES = ("realistic", "stylized", "lowpoly", "voxel", "cartoon", "anime", "comic", "pixel")


def _op_mesh_object(obj_name: str):
    ob = bpy.data.objects.get(obj_name)
    if ob is None or ob.type != "MESH":
        return None, {"error": f"Mesh object '{obj_name}' not found"}
    return ob, None


def _op_size(ob) -> float:
    """Largest world dimension of the object (metres), never zero."""
    return max(max(ob.dimensions), 1e-6)


# ----------------------------------------------------------------------------------------------- sculpt

_SCULPT_STROKE_OPS = ("draw", "clay", "inflate", "deflate", "grab", "smooth", "flatten", "pinch", "crease", "noise")
_SCULPT_MESH_OPS = ("remesh", "subdivide", "symmetrize")


def _op_falloff(t, kind: str):
    t = np.clip(t, 0.0, 1.0)
    if kind == "constant":
        return np.where(t < 1.0, 1.0, 0.0)
    if kind == "linear":
        return 1.0 - t
    if kind == "sphere":
        return np.sqrt(np.clip(1.0 - t * t, 0.0, 1.0))
    if kind == "sharp":
        return (1.0 - t) ** 2
    return 1.0 - (3.0 * t * t - 2.0 * t * t * t)  # smooth (smoothstep)


def _op_resample(pts, step: float):
    """Points every `step` along a polyline (the input points always included)."""
    if len(pts) == 1:
        return pts.copy()
    out = [pts[0]]
    for a, b in zip(pts[:-1], pts[1:]):
        seg = b - a
        n = max(1, int(math.ceil(np.linalg.norm(seg) / step)))
        for i in range(1, n + 1):
            out.append(a + seg * (i / n))
    return np.array(out, dtype=np.float64)


def _op_stroke_fields(co, nrm, samples, radius: float, falloff: str):
    """Per vertex: distance to the nearest stroke sample, that sample's index; per sample: area normal, centre."""
    n_v = len(co)
    dmin = np.full(n_v, np.inf)
    idx = np.zeros(n_v, dtype=np.int64)
    k = len(samples)
    area_n = np.zeros((k, 3))
    centre = np.zeros((k, 3))
    co2 = (co * co).sum(1)
    for s0 in range(0, k, 32):
        s = samples[s0:s0 + 32]
        d2 = co2[:, None] + (s * s).sum(1)[None, :] - 2.0 * (co @ s.T)
        d = np.sqrt(np.maximum(d2, 0.0))
        m = d.min(1)
        a = d.argmin(1) + s0
        upd = m < dmin
        dmin[upd] = m[upd]
        idx[upd] = a[upd]
        w = _op_falloff(d / radius, falloff) * (d < radius)
        wsum = w.sum(0)
        an = w.T @ nrm
        ln = np.linalg.norm(an, axis=1)
        area_n[s0:s0 + len(s)] = np.where(ln[:, None] > 1e-12, an / np.maximum(ln, 1e-12)[:, None], 0.0)
        centre[s0:s0 + len(s)] = np.where(wsum[:, None] > 1e-12, (w.T @ co) / np.maximum(wsum, 1e-12)[:, None], s)
    return dmin, idx, area_n, centre


def _op_neighbour_mean(co, edges):
    acc = np.zeros_like(co)
    cnt = np.zeros(len(co))
    np.add.at(acc, edges[:, 0], co[edges[:, 1]])
    np.add.at(acc, edges[:, 1], co[edges[:, 0]])
    np.add.at(cnt, edges[:, 0], 1.0)
    np.add.at(cnt, edges[:, 1], 1.0)
    return np.where(cnt[:, None] > 0, acc / np.maximum(cnt, 1.0)[:, None], co)


def _op_noise3(p, scale: float, seed: int) -> float:
    off = Vector((seed * 17.31, seed * 3.77, seed * 11.13))
    v = Vector(p) * scale + off
    total, amp, freq = 0.0, 1.0, 1.0
    for _ in range(3):
        total += amp * mu_noise.noise(v * freq)
        amp *= 0.5
        freq *= 2.0
    return total / 1.75


def kit_sculpt(
    obj_name: str,
    op: str = "draw",
    points: Optional[List[List[float]]] = None,
    radius: Optional[float] = None,
    strength: float = 0.5,
    falloff: str = "smooth",
    direction: Optional[List[float]] = None,
    symmetry_x: bool = False,
    iterations: int = 1,
    voxel_size: Optional[float] = None,
    levels: int = 1,
    side: str = "+X",
    noise_scale: Optional[float] = None,
    seed: int = 0,
    snap: bool = True,
) -> Dict[str, Any]:
    """Sculpt with data instead of a mouse. Points are in world space and snap to the nearest surface point;
    radius in metres (default 10% of the size)."""
    ob, err = _op_mesh_object(obj_name)
    if err:
        return err
    if np is None:
        return {"error": "numpy is required (it ships with Blender)"}
    op = (op or "").lower()
    size = _op_size(ob)
    me = ob.data

    if op in _SCULPT_MESH_OPS:
        before = len(me.vertices)
        if op == "remesh":
            vs = float(voxel_size) if voxel_size else size / 64.0
            sc3 = ob.matrix_world.to_scale()
            mod = ob.modifiers.new("KIT_SculptRemesh", "REMESH")
            mod.mode = "VOXEL"
            mod.voxel_size = vs / max((abs(sc3.x) + abs(sc3.y) + abs(sc3.z)) / 3.0, 1e-9)
            mod.adaptivity = 0.0
            mod.use_smooth_shade = True
            _apply_single_modifier_depsgraph(ob, mod)
            return {"object": ob.name, "op": op, "voxel_size": round(vs, 5), "verts_before": before,
                    "verts": len(ob.data.vertices), "note": "voxel remesh: even density for sculpting; retopo afterwards for a game mesh"}
        if op == "subdivide":
            lv = max(1, min(int(levels), 4))
            mod = ob.modifiers.new("KIT_SculptSubdiv", "SUBSURF")
            mod.levels = lv
            mod.render_levels = lv
            _apply_single_modifier_depsgraph(ob, mod)
            return {"object": ob.name, "op": op, "levels": lv, "verts_before": before, "verts": len(ob.data.vertices)}
        bm = bmesh.new()
        bm.from_mesh(me)
        if str(side).upper() not in ("+X", "X", "-X"):
            bm.free()
            return unknown_word("side", side, ("+X", "-X"))
        keep = "X" if side.upper().lstrip("+") == "X" else "-X"
        bmesh.ops.symmetrize(bm, input=list(bm.verts) + list(bm.edges) + list(bm.faces), direction=keep)
        bm.to_mesh(me)
        bm.free()
        me.update()
        return {"object": ob.name, "op": op, "kept_side": "+X" if keep == "X" else "-X",
                "verts_before": before, "verts": len(me.vertices)}

    if op not in _SCULPT_STROKE_OPS:
        return {"error": f"Unknown sculpt op '{op}'", "ops": list(_SCULPT_STROKE_OPS + _SCULPT_MESH_OPS)}
    if op in ("draw", "clay", "flatten", "pinch", "crease", "grab") and not points:
        return {"error": f"{op} needs points (a stroke in world space; for grab the first point is the centre)",
                "whole_mesh_ops": ["inflate", "deflate", "smooth", "noise"]}

    n_v = len(me.vertices)
    co = np.empty(n_v * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    nrm = np.empty(n_v * 3)
    me.vertex_normals.foreach_get("vector", nrm)
    nrm = nrm.reshape(-1, 3)
    edges = np.empty(len(me.edges) * 2, dtype=np.int64)
    me.edges.foreach_get("vertices", edges)
    edges = edges.reshape(-1, 2)

    scale = ob.matrix_world.to_scale()
    mean_scale = max((abs(scale.x) + abs(scale.y) + abs(scale.z)) / 3.0, 1e-9)
    warnings = []
    if max(abs(scale.x), abs(scale.y), abs(scale.z)) - min(abs(scale.x), abs(scale.y), abs(scale.z)) > 1e-4:
        warnings.append("non-uniform object scale: apply scale first for exact radii")
    r_world = float(radius) if radius else size * 0.10
    r = r_world / mean_scale
    strength = float(strength)
    inv = ob.matrix_world.inverted()

    if len(edges):
        el = np.linalg.norm(co[edges[:, 0]] - co[edges[:, 1]], axis=1).mean()
        if el > r * 0.5:
            warnings.append(f"mesh too coarse for this radius (average edge {el * mean_scale:.4f} m): "
                            "run op='remesh' or op='subdivide' first")

    whole_mesh = not points
    if whole_mesh:
        w = np.full(n_v, min(strength, 1.0))
        idx = np.zeros(n_v, dtype=np.int64)
        area_n = np.zeros((1, 3))
        centre = co.mean(0)[None, :]
        samples = centre.copy()
    else:
        pts = np.array([list(inv @ Vector(p)) for p in points], dtype=np.float64)
        samples = _op_resample(pts, max(r * 0.2, 1e-6))
        if snap and _OpBVH is not None and len(me.polygons):
            bvh = _OpBVH.FromPolygons([tuple(c) for c in co], [tuple(pl.vertices) for pl in me.polygons])
            snapped = []
            for s_pt in samples:
                hit = bvh.find_nearest(Vector(s_pt))
                snapped.append(list(hit[0]) if hit[0] is not None else list(s_pt))
            samples = np.array(snapped, dtype=np.float64)
        dmin, idx, area_n, centre = _op_stroke_fields(co, nrm, samples, r, falloff)
        w = _op_falloff(dmin / r, falloff) * (dmin < r) * strength
        if symmetry_x:
            m_samples = samples * np.array([-1.0, 1.0, 1.0])
            d2, i2, an2, c2 = _op_stroke_fields(co, nrm, m_samples, r, falloff)
            w2 = _op_falloff(d2 / r, falloff) * (d2 < r) * strength
            use2 = w2 > w
            off = len(samples)
            samples = np.vstack([samples, m_samples])
            area_n = np.vstack([area_n, an2])
            centre = np.vstack([centre, c2])
            idx = np.where(use2, i2 + off, idx)
            w = np.where(use2, w2, w)

    before = co.copy()
    if op in ("draw", "inflate", "deflate", "crease"):
        if op == "draw":
            dirs = area_n[idx]
            co = co + dirs * (w * r * 0.5)[:, None]
        elif op == "inflate":
            co = co + nrm * (w * r * 0.5)[:, None]
        elif op == "deflate":
            co = co - nrm * (w * r * 0.5)[:, None]
        else:  # crease: cut in along the normal and pull toward the stroke line
            co = co - nrm * (w * r * 0.3)[:, None]
            to_line = samples[idx] - co
            tang = to_line - nrm * (to_line * nrm).sum(1)[:, None]
            co = co + tang * (w * 0.5)[:, None]
    elif op == "clay":
        n_i = area_n[idx]
        plane_pt = centre[idx] + n_i * (r * 0.3 * strength)
        dist = ((co - plane_pt) * n_i).sum(1)
        lift = np.where(dist < 0.0, -dist, 0.0) * np.minimum(w / max(strength, 1e-9), 1.0)
        co = co + n_i * lift[:, None]
    elif op == "flatten":
        n_i = area_n[idx]
        dist = ((co - centre[idx]) * n_i).sum(1)
        co = co - n_i * (dist * np.minimum(w, 1.0))[:, None]
    elif op == "pinch":
        to_line = samples[idx] - co
        tang = to_line - nrm * (to_line * nrm).sum(1)[:, None]
        co = co + tang * (np.minimum(w, 1.0) * 0.5)[:, None]
    elif op == "grab":
        dvec = np.array(direction or [0.0, 0.0, 0.0], dtype=np.float64)
        d_local = np.array(list(inv.to_3x3() @ Vector(dvec)))
        p0 = samples[0]
        d0 = np.linalg.norm(co - p0, axis=1)
        wg = _op_falloff(d0 / r, falloff) * (d0 < r) * strength
        if symmetry_x:
            p0m = p0 * np.array([-1.0, 1.0, 1.0])
            dm = np.linalg.norm(co - p0m, axis=1)
            wm = _op_falloff(dm / r, falloff) * (dm < r) * strength
            dm_local = d_local * np.array([-1.0, 1.0, 1.0])
            co = co + np.where((wm > wg)[:, None], dm_local[None, :] * wm[:, None], d_local[None, :] * wg[:, None])
            w = np.maximum(wg, wm)
        else:
            co = co + d_local[None, :] * wg[:, None]
            w = wg
    elif op == "smooth":
        f = np.minimum(w, 1.0)[:, None]
        for _ in range(max(1, int(iterations))):
            co = co + (_op_neighbour_mean(co, edges) - co) * f
    elif op == "noise":
        if mu_noise is None:
            return {"error": "mathutils.noise not available"}
        sc = 1.0 / (noise_scale / mean_scale) if noise_scale else 4.0 / (size / mean_scale)
        amp = r * 0.5
        vals = np.array([_op_noise3(p, sc, seed) for p in co])
        co = co + nrm * (vals * amp * w)[:, None]

    disp = np.linalg.norm(co - before, axis=1) * mean_scale
    me.vertices.foreach_set("co", co.ravel())
    me.update()
    affected = int((disp > 1e-7).sum())
    out = {
        "object": ob.name, "op": op, "verts": n_v, "affected": affected,
        "radius": round(r_world, 5), "strength": strength, "symmetry_x": bool(symmetry_x),
        "max_offset": round(float(disp.max()) if n_v else 0.0, 6),
        "mean_offset_affected": round(float(disp[disp > 1e-7].mean()) if affected else 0.0, 6),
    }
    if warnings:
        out["warnings"] = warnings
    return out


# ----------------------------------------------------------------------------------------------- theme look

_LOOK = {
    # shader, outline width (fraction of size), view transform, flat shading, ramp steps
    "realistic": {"shader": "pbr", "outline": 0.0, "view": "AgX", "flat": False},
    "stylized": {"shader": "painted", "outline": 0.0, "view": "Standard", "flat": False},
    "lowpoly": {"shader": "flat", "outline": 0.0, "view": "Standard", "flat": True},
    "voxel": {"shader": "flat", "outline": 0.0, "view": "Standard", "flat": True, "nearest": True},
    "cartoon": {"shader": "toon", "steps": 3, "outline": 0.015, "outline_color": (0.02, 0.02, 0.03),
                "view": "Standard", "flat": False, "highlight": True},
    "anime": {"shader": "cel", "steps": 2, "outline": 0.007, "outline_color": None, "view": "Standard",
              "flat": False, "highlight": True, "rim": True},
    "comic": {"shader": "halftone", "steps": 2, "outline": 0.02, "outline_color": (0.0, 0.0, 0.0),
              "view": "Standard", "flat": False},
    "pixel": {"shader": "toon", "steps": 3, "outline": 0.012, "outline_color": (0.04, 0.03, 0.06),
              "view": "Standard", "flat": True, "pixel": True, "nearest": True},
}
_LOOK_PROP = "kit_look"


def _op_bsdf(nt):
    for n in nt.nodes:
        if n.bl_idname == "ShaderNodeBsdfPrincipled":
            return n
    return None


def _op_output(nt):
    outs = [n for n in nt.nodes if n.bl_idname == "ShaderNodeOutputMaterial"]
    for n in outs:
        if getattr(n, "is_active_output", False):
            return n
    return outs[0] if outs else nt.nodes.new("ShaderNodeOutputMaterial")


def _op_base_source(mat) -> Tuple[Optional[Any], Tuple[float, float, float]]:
    """(linked output socket feeding Base Color or None, the default base colour)."""
    nt = mat.node_tree
    col = tuple(mat.diffuse_color[:3])
    bsdf = _op_bsdf(nt) if nt else None
    if bsdf is None:
        return None, col
    sock = bsdf.inputs.get("Base Color") or bsdf.inputs[0]
    if sock.is_linked:
        return sock.links[0].from_socket, tuple(sock.default_value[:3])
    return None, tuple(sock.default_value[:3])


def _op_ramp(nt, stops, x: int, y: int):
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.location = (x, y)
    ramp.color_ramp.interpolation = "CONSTANT"
    els = ramp.color_ramp.elements
    while len(els) > 1:
        els.remove(els[-1])
    els[0].position = stops[0][0]
    els[0].color = (*stops[0][1], 1.0)
    for pos, col in stops[1:]:
        e = els.new(pos)
        e.color = (*col, 1.0)
    return ramp


def _op_base_color_socket(nt, link_src, color, x: int, y: int):
    """A socket carrying the base colour: the original texture link, or an RGB node."""
    if link_src is not None:
        return link_src
    rgb = nt.nodes.new("ShaderNodeRGB")
    rgb.location = (x, y)
    rgb.outputs[0].default_value = (*color, 1.0)
    return rgb.outputs[0]


def _op_mix(nt, blend: str, a_sock, b_sock, x: int, y: int, fac: float = 1.0, fac_sock=None):
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = blend
    mix.location = (x, y)
    mix.inputs["Factor"].default_value = fac
    if fac_sock is not None:
        nt.links.new(fac_sock, mix.inputs["Factor"])
    a_in = [s for s in mix.inputs if s.name == "A" and s.type == "RGBA"][0]
    b_in = [s for s in mix.inputs if s.name == "B" and s.type == "RGBA"][0]
    nt.links.new(a_sock, a_in)
    nt.links.new(b_sock, b_in)
    return [s for s in mix.outputs if s.name == "Result" and s.type == "RGBA"][0]


def _op_light_value(nt, x: int, y: int):
    """Diffuse light as a 0..1 value (Shader to RGB, EEVEE)."""
    diff = nt.nodes.new("ShaderNodeBsdfDiffuse")
    diff.location = (x, y)
    diff.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    s2r = nt.nodes.new("ShaderNodeShaderToRGB")
    s2r.location = (x + 180, y)
    nt.links.new(diff.outputs["BSDF"], s2r.inputs["Shader"])
    bw = nt.nodes.new("ShaderNodeRGBToBW")
    bw.location = (x + 360, y)
    nt.links.new(s2r.outputs["Color"], bw.inputs["Color"])
    return bw.outputs["Val"]


def _op_build_npr(mat, theme: str, cfg: Dict[str, Any], aspect: float) -> None:
    """Rewire a material copy into the theme's shader; the original nodes stay unused for reference."""
    nt = mat.node_tree
    link_src, color = _op_base_source(mat)
    out = _op_output(nt)
    x0, y0 = out.location.x - 1400, out.location.y - 500
    base = _op_base_color_socket(nt, link_src, color, x0, y0 - 200)
    light = _op_light_value(nt, x0, y0)
    shader = cfg["shader"]
    if shader == "toon":
        stops = [(0.0, (0.42, 0.45, 0.62)), (0.33, (0.74, 0.75, 0.82)), (0.66, (1.0, 1.0, 1.0))]
        if cfg.get("steps", 3) == 2:
            stops = [(0.0, (0.55, 0.56, 0.74)), (0.5, (1.0, 1.0, 1.0))]
    elif shader == "cel":
        stops = [(0.0, (0.58, 0.58, 0.78)), (0.45, (1.0, 1.0, 1.0))]
    else:  # halftone base tones
        stops = [(0.0, (0.62, 0.62, 0.62)), (0.45, (1.0, 1.0, 1.0))]
    ramp = _op_ramp(nt, stops, x0 + 560, y0)
    nt.links.new(light, ramp.inputs["Fac"])
    col = _op_mix(nt, "MULTIPLY", ramp.outputs["Color"], base, x0 + 820, y0)
    src_bsdf = _op_bsdf(nt)
    rough = float(src_bsdf.inputs["Roughness"].default_value) if src_bsdf is not None else 0.5
    if cfg.get("highlight") and rough <= 0.6:  # rough surfaces (stone, cloth) get no hard highlight
        gl = nt.nodes.new("ShaderNodeBsdfPrincipled")  # black base: only the specular highlight remains
        gl.location = (x0, y0 + 300)
        gl.inputs["Base Color"].default_value = (0.0, 0.0, 0.0, 1.0)
        gl.inputs["Roughness"].default_value = 0.25
        s2r = nt.nodes.new("ShaderNodeShaderToRGB")
        s2r.location = (x0 + 180, y0 + 300)
        nt.links.new(gl.outputs[0], s2r.inputs["Shader"])
        bw = nt.nodes.new("ShaderNodeRGBToBW")
        bw.location = (x0 + 360, y0 + 300)
        nt.links.new(s2r.outputs["Color"], bw.inputs["Color"])
        hl = _op_ramp(nt, [(0.0, (0.0, 0.0, 0.0)), (0.35, (0.5, 0.5, 0.5))], x0 + 560, y0 + 300)
        nt.links.new(bw.outputs["Val"], hl.inputs["Fac"])
        col = _op_mix(nt, "ADD", col, hl.outputs["Color"], x0 + 1040, y0 + 150)
    if cfg.get("rim"):
        lw = nt.nodes.new("ShaderNodeLayerWeight")
        lw.location = (x0 + 560, y0 + 520)
        lw.inputs["Blend"].default_value = 0.35
        rim = _op_ramp(nt, [(0.0, (0.0, 0.0, 0.0)), (0.72, (0.35, 0.35, 0.38))], x0 + 760, y0 + 520)
        nt.links.new(lw.outputs["Facing"], rim.inputs["Fac"])
        col = _op_mix(nt, "ADD", col, rim.outputs["Color"], x0 + 1100, y0 + 300)
    if shader == "halftone":
        tc = nt.nodes.new("ShaderNodeTexCoord")
        tc.location = (x0, y0 - 450)
        vm = nt.nodes.new("ShaderNodeVectorMath")
        vm.operation = "MULTIPLY"
        vm.location = (x0 + 180, y0 - 450)
        dots = 90.0
        vm.inputs[1].default_value = (dots * aspect, dots, 0.0)
        nt.links.new(tc.outputs["Window"], vm.inputs[0])
        fr = nt.nodes.new("ShaderNodeVectorMath")
        fr.operation = "FRACTION"
        fr.location = (x0 + 360, y0 - 450)
        nt.links.new(vm.outputs["Vector"], fr.inputs[0])
        sub = nt.nodes.new("ShaderNodeVectorMath")
        sub.operation = "SUBTRACT"
        sub.location = (x0 + 540, y0 - 450)
        sub.inputs[1].default_value = (0.5, 0.5, 0.0)
        nt.links.new(fr.outputs["Vector"], sub.inputs[0])
        ln = nt.nodes.new("ShaderNodeVectorMath")
        ln.operation = "LENGTH"
        ln.location = (x0 + 720, y0 - 450)
        nt.links.new(sub.outputs["Vector"], ln.inputs[0])
        dot = nt.nodes.new("ShaderNodeMath")
        dot.operation = "LESS_THAN"
        dot.location = (x0 + 900, y0 - 450)
        dot.inputs[1].default_value = 0.32
        nt.links.new(ln.outputs["Value"], dot.inputs[0])
        shade = nt.nodes.new("ShaderNodeMath")
        shade.operation = "LESS_THAN"
        shade.location = (x0 + 560, y0 - 250)
        shade.inputs[1].default_value = 0.45
        nt.links.new(light, shade.inputs[0])
        both = nt.nodes.new("ShaderNodeMath")
        both.operation = "MULTIPLY"
        both.location = (x0 + 1080, y0 - 350)
        nt.links.new(dot.outputs["Value"], both.inputs[0])
        nt.links.new(shade.outputs["Value"], both.inputs[1])
        ink = nt.nodes.new("ShaderNodeRGB")
        ink.location = (x0 + 1080, y0 - 550)
        ink.outputs[0].default_value = (0.02, 0.02, 0.03, 1.0)
        col = _op_mix(nt, "MIX", col, ink.outputs[0], x0 + 1260, y0 - 200, fac_sock=both.outputs["Value"])
    own = (src_bsdf.inputs.get("Emission Color") or src_bsdf.inputs.get("Emission")) if src_bsdf is not None else None
    power = float(src_bsdf.inputs["Emission Strength"].default_value) if src_bsdf is not None and "Emission Strength" in src_bsdf.inputs else 1.0
    if own is not None and power > 0.0 and (own.is_linked or max(own.default_value[:3]) > 0.001):      # what shines keeps shining
        if own.is_linked:
            glow = own.links[0].from_socket
        else:
            node = nt.nodes.new("ShaderNodeRGB")
            node.location = (x0 + 1080, y0 + 520)
            node.outputs[0].default_value = tuple(min(1.0, c * min(1.0, power)) for c in own.default_value[:3]) + (1.0,)
            glow = node.outputs[0]
        col = _op_mix(nt, "ADD", col, glow, x0 + 1260, y0 + 300)
    emit = nt.nodes.new("ShaderNodeEmission")
    emit.location = (out.location.x - 200, out.location.y - 300)
    emit.inputs["Strength"].default_value = 1.0
    nt.links.new(col, emit.inputs["Color"])
    nt.links.new(emit.outputs["Emission"], out.inputs["Surface"])


def _op_themed_material(src, theme: str, cfg: Dict[str, Any], aspect: float, fallback_color):
    """A themed copy of `src` (or a new material when src is None)."""
    if src is None:
        src = bpy.data.materials.new(f"MAT_Base_{theme}")
        src.use_nodes = True
        bsdf = _op_bsdf(src.node_tree)
        if bsdf is not None:
            bsdf.inputs["Base Color"].default_value = (*fallback_color, 1.0)
        src.diffuse_color = (*fallback_color, 1.0)
    stale = bpy.data.materials.get(f"{src.name}__{theme}")
    if stale is not None and stale.users == 0:
        bpy.data.materials.remove(stale)
    mat = src.copy()
    mat.name = f"{src.name}__{theme}"
    mat[_LOOK_PROP] = theme
    mat["kit_look_source"] = src.name
    if not mat.use_nodes:
        mat.use_nodes = True
    bsdf = _op_bsdf(mat.node_tree)
    shader = cfg["shader"]
    if shader in ("toon", "cel", "halftone"):
        _op_build_npr(mat, theme, cfg, aspect)
    elif bsdf is not None:
        if shader == "painted":
            bsdf.inputs["Roughness"].default_value = 0.8
            spec = bsdf.inputs.get("Specular IOR Level")
            if spec is not None:
                spec.default_value = 0.2
        elif shader == "flat":
            bsdf.inputs["Roughness"].default_value = 1.0
            bsdf.inputs["Metallic"].default_value = 0.0
            spec = bsdf.inputs.get("Specular IOR Level")
            if spec is not None:
                spec.default_value = 0.0
    if cfg.get("nearest"):
        for n in mat.node_tree.nodes:
            if n.bl_idname == "ShaderNodeTexImage":
                n.interpolation = "Closest"
    return mat


def _op_outline_material(color) -> Any:
    key = "MAT_Outline_%02x%02x%02x" % tuple(int(max(0.0, min(1.0, c)) * 255) for c in color)
    mat = bpy.data.materials.get(key)
    if mat is None:
        mat = bpy.data.materials.new(key)
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Color"].default_value = (*color, 1.0)
        nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
        mat.diffuse_color = (*color, 1.0)
        mat[_LOOK_PROP] = "outline"
    mat.use_backface_culling = True
    if hasattr(mat, "use_backface_culling_shadow"):
        mat.use_backface_culling_shadow = True
    return mat


def _op_set_engine(scene, engine: Optional[str]) -> str:
    want = (engine or "EEVEE").upper()
    tries = ["BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"] if "EEVEE" in want else [want]
    for e in tries:
        try:
            scene.render.engine = e
            return e
        except TypeError:
            continue
    return scene.render.engine


def _op_render_settings(scene, theme: str, cfg: Dict[str, Any], engine: Optional[str], pixel_size: int) -> Dict[str, Any]:
    out = {"engine": _op_set_engine(scene, engine)}
    try:
        scene.view_settings.view_transform = cfg["view"]
    except TypeError:
        pass
    for look in (["AgX - Punchy", "AgX - Medium High Contrast", "None"] if cfg["view"] == "AgX" else ["None"]):
        try:
            scene.view_settings.look = look
            break
        except TypeError:
            continue
    out["look"] = scene.view_settings.look
    out["view_transform"] = scene.view_settings.view_transform
    if hasattr(scene.render, "filter_size"):
        scene.render.filter_size = 0.01 if cfg.get("pixel") else (0.75 if cfg["shader"] in ("toon", "cel", "halftone") else 1.5)
        out["filter_size"] = round(scene.render.filter_size, 3)
    if cfg.get("pixel"):
        rx, ry = scene.render.resolution_x, scene.render.resolution_y
        short = max(8, int(pixel_size))
        if rx >= ry:
            scene.render.resolution_y, scene.render.resolution_x = short, max(8, int(round(short * rx / ry)))
        else:
            scene.render.resolution_x, scene.render.resolution_y = short, max(8, int(round(short * ry / rx)))
        scene.render.resolution_percentage = 100
        out["resolution"] = [scene.render.resolution_x, scene.render.resolution_y]
        out["note"] = "pixel theme: render at this size, then scale up with nearest-neighbour only"
    return out


def _op_world_split(scene, ambient: float) -> Optional[str]:
    """Camera rays see the world as it was; lighting gets `ambient` x its strength (toon bands need a dim fill)."""
    world = scene.world
    if world is None or not world.use_nodes or world.get("kit_look_world"):
        return None
    nt = world.node_tree
    out = next((n for n in nt.nodes if n.bl_idname == "ShaderNodeOutputWorld"), None)
    if out is None or not out.inputs["Surface"].is_linked:
        return None
    src = out.inputs["Surface"].links[0].from_socket
    bg = src.node if src.node.bl_idname == "ShaderNodeBackground" else None
    dim = nt.nodes.new("ShaderNodeBackground")
    dim.name = dim.label = "KIT_LookDim"
    dim.location = (out.location.x - 400, out.location.y - 220)
    if bg is not None:
        if bg.inputs["Color"].is_linked:
            nt.links.new(bg.inputs["Color"].links[0].from_socket, dim.inputs["Color"])
        else:
            dim.inputs["Color"].default_value = bg.inputs["Color"].default_value
        dim.inputs["Strength"].default_value = bg.inputs["Strength"].default_value * ambient
    else:
        dim.inputs["Strength"].default_value = ambient
    lp = nt.nodes.new("ShaderNodeLightPath")
    lp.name = lp.label = "KIT_LookPath"
    lp.location = (out.location.x - 400, out.location.y + 220)
    mix = nt.nodes.new("ShaderNodeMixShader")
    mix.name = mix.label = "KIT_LookMix"
    mix.location = (out.location.x - 180, out.location.y)
    nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs["Fac"])
    nt.links.new(dim.outputs["Background"], mix.inputs[1])
    nt.links.new(src, mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    world["kit_look_world"] = True
    return world.name


def _op_world_restore(scene) -> bool:
    world = scene.world
    if world is None or not world.get("kit_look_world") or not world.use_nodes:
        return False
    nt = world.node_tree
    mix = nt.nodes.get("KIT_LookMix")
    out = next((n for n in nt.nodes if n.bl_idname == "ShaderNodeOutputWorld"), None)
    if mix is not None and out is not None and mix.inputs[2].is_linked:
        nt.links.new(mix.inputs[2].links[0].from_socket, out.inputs["Surface"])
    for name in ("KIT_LookMix", "KIT_LookDim", "KIT_LookPath"):
        n = nt.nodes.get(name)
        if n is not None:
            nt.nodes.remove(n)
    del world["kit_look_world"]
    return True


def _op_light_rig(scene, theme: str) -> List[str]:
    made = []
    col = scene.collection
    specs = [("KIT_Key", (math.radians(50), 0.0, math.radians(35)), 4.5 if theme == "realistic" else 3.0)]
    if theme in ("anime", "cartoon", "comic"):
        specs.append(("KIT_Rim", (math.radians(60), 0.0, math.radians(200)), 2.0))
    for name, rot, energy in specs:
        ob = bpy.data.objects.get(name)
        if ob is None:
            ld = bpy.data.lights.new(name, "SUN")
            ob = bpy.data.objects.new(name, ld)
            col.objects.link(ob)
        ob.rotation_euler = rot
        ob.data.energy = energy
        made.append(name)
    return made


def _op_target_objects(obj_names: Optional[List[str]]):
    if obj_names:
        obs = [bpy.data.objects.get(n) for n in obj_names]
        missing = [n for n, o in zip(obj_names, obs) if o is None]
        return [o for o in obs if o is not None and o.type == "MESH"], missing
    return [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.name.startswith("KIT_")], []


def _op_main_color(ob) -> Tuple[float, float, float]:
    for slot in ob.material_slots:
        if slot.material is not None:
            return _op_base_source(slot.material)[1] if slot.material.node_tree else tuple(slot.material.diffuse_color[:3])
    return (0.8, 0.8, 0.8)


def _op_tips(ob, most: float = 2.0) -> bool:
    """An even outline shoots out in long spikes at sharp tips (feathers, blades, star points): a vertex group holds it back
    there, so that the line gets at most twice as wide. Returns whether the mesh has such tips."""
    old = ob.vertex_groups.get("KIT_Outline")
    if old:
        ob.vertex_groups.remove(old)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.normal_update()
    share = {v.index: most / v.calc_shell_factor() for v in bm.verts if v.link_faces and v.calc_shell_factor() > most}
    count = len(bm.verts)
    bm.free()
    if not share:
        return False
    group = ob.vertex_groups.new(name="KIT_Outline")
    group.add([i for i in range(count) if i not in share], 1.0, "REPLACE")
    for i, w in share.items():
        group.add([i], w, "REPLACE")
    return True


def kit_theme_look(
    theme: str = "cartoon",
    obj_names: Optional[List[str]] = None,
    action: str = "apply",
    outline: Optional[bool] = None,
    outline_width: Optional[float] = None,
    outline_color: Optional[List[float]] = None,
    render: bool = True,
    engine: Optional[str] = None,
    pixel_size: int = 128,
    lights: bool = False,
    color: Optional[List[float]] = None,
) -> Dict[str, Any]:
    """Give objects a theme's look (materials, outline, render). action: apply | check | remove."""
    theme = (theme or "").lower()
    action = (action or "apply").lower()
    if action not in ("apply", "check", "remove"):
        return unknown_word("action", action, ("apply", "check", "remove"))
    if engine is not None and str(engine).upper() not in ("EEVEE", "CYCLES", "BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
        return unknown_word("engine", engine, ("EEVEE", "CYCLES"))
    try:
        color = None if color is None else linear_rgb(color)
        outline_color = None if outline_color is None else linear_rgb(outline_color)
    except ValueError as exc:
        return {"error": str(exc)}
    obs, missing = _op_target_objects(obj_names)
    if missing:
        return {"error": f"Objects not found: {missing}"}
    if action == "remove":
        restored = []
        for ob in obs:
            orig = ob.get("kit_look_orig_materials")
            if orig is None:
                continue
            names = json.loads(orig)
            mod = ob.modifiers.get("KIT_Outline")
            if mod is not None:
                ob.modifiers.remove(mod)
            tips = ob.vertex_groups.get("KIT_Outline")
            if tips is not None:
                ob.vertex_groups.remove(tips)
            while len(ob.data.materials) > len(names):
                ob.data.materials.pop()
            for i, n in enumerate(names):
                ob.material_slots[i].material = bpy.data.materials.get(n) if n else None
            if ob.get("kit_look_was_smooth") is not None:
                ob.data.polygons.foreach_set("use_smooth", [bool(ob["kit_look_was_smooth"])] * len(ob.data.polygons))
                ob.data.update()
            for k in ("kit_look_orig_materials", "kit_look_was_smooth", _LOOK_PROP):
                if k in ob:
                    del ob[k]
            restored.append(ob.name)
        world_restored = _op_world_restore(bpy.context.scene) if not obj_names else False
        return {"action": "remove", "restored": restored, "world_restored": world_restored}

    if theme not in _LOOK:
        return {"error": f"Unknown theme '{theme}'. Built-in themes: {list(_LOOK)}. A custom theme: pass its based_on theme."}
    cfg = dict(_LOOK[theme])
    scene = bpy.context.scene

    if action == "check":
        rows = []
        for ob in obs:
            mats = [s.material for s in ob.material_slots if s.material is not None]
            themed = bool(mats) and all(m.get(_LOOK_PROP) in (theme, "outline") for m in mats)
            has_outline = ob.modifiers.get("KIT_Outline") is not None
            want_outline = cfg["outline"] > 0 if outline is None else bool(outline)
            rows.append({"object": ob.name, "materials_themed": themed, "outline": has_outline,
                         "outline_ok": has_outline == want_outline})
        view_ok = scene.view_settings.view_transform == cfg["view"]
        checks = {"materials": all(r["materials_themed"] for r in rows), "outlines": all(r["outline_ok"] for r in rows),
                  "view_transform": view_ok}
        if cfg.get("pixel"):
            checks["pixel_resolution"] = min(scene.render.resolution_x, scene.render.resolution_y) <= 512
        return {"action": "check", "theme": theme, "objects": rows, "view_transform": scene.view_settings.view_transform,
                "checks": checks, "pass": all(checks.values())}

    if outline is not None and not outline:
        cfg["outline"] = 0.0
    if outline_width is not None:
        cfg["outline"] = float(outline_width)
    elif outline and cfg["outline"] <= 0.0:
        cfg["outline"] = 0.01
    aspect = scene.render.resolution_x / max(1, scene.render.resolution_y)
    cache: Dict[str, Any] = {}
    done = []
    for ob in obs:
        if ob.get("kit_look_orig_materials") is not None:
            kit_theme_look(obj_names=[ob.name], action="remove")
        ob["kit_look_orig_materials"] = json.dumps([s.material.name if s.material else "" for s in ob.material_slots])
        polys = ob.data.polygons
        if len(polys):
            sm = [False] * len(polys)
            polys.foreach_get("use_smooth", sm)
            ob["kit_look_was_smooth"] = bool(sum(sm) * 2 >= len(sm))
        fallback = tuple(color[:3]) if color else _op_main_color(ob)
        if not ob.material_slots:
            ob.data.materials.append(None)
        for slot in ob.material_slots:
            src = slot.material
            if color and src is not None:
                src = None  # a new base colour replaces the material
            key = src.name if src is not None else f"__new_{fallback}"
            if key not in cache:
                cache[key] = _op_themed_material(src, theme, cfg, aspect, fallback)
            slot.material = cache[key]
        if cfg.get("flat") and len(polys):
            polys.foreach_set("use_smooth", [False] * len(polys))
            ob.data.update()
        if cfg["outline"] > 0.0:
            oc = outline_color or cfg.get("outline_color")
            if oc is None:  # anime: a darker shade of the object's colour
                base = _op_main_color(ob)
                oc = tuple(c * 0.35 for c in base)
            omat = _op_outline_material(tuple(oc[:3]))
            ob.data.materials.append(omat)
            mod = ob.modifiers.get("KIT_Outline") or ob.modifiers.new("KIT_Outline", "SOLIDIFY")
            scale = ob.matrix_world.to_scale()
            mean_scale = max((abs(scale.x) + abs(scale.y) + abs(scale.z)) / 3.0, 1e-9)
            mod.thickness = cfg["outline"] * _op_size(ob) / mean_scale
            mod.offset = 1.0
            mod.use_flip_normals = True
            mod.use_rim = False
            mod.use_even_offset = True
            mod.material_offset = len(ob.material_slots) - 1
            mod.vertex_group = "KIT_Outline" if _op_tips(ob) else ""
        ob[_LOOK_PROP] = theme
        done.append(ob.name)
    result = {"action": "apply", "theme": theme, "objects": done, "materials": sorted({m.name for m in cache.values()}),
              "outline_width": cfg["outline"]}
    if render:
        result["render"] = _op_render_settings(scene, theme, cfg, engine, pixel_size)
        if cfg["shader"] in ("toon", "cel", "halftone"):
            result["render"]["world_split"] = _op_world_split(scene, 0.25)
        else:
            _op_world_restore(scene)
    if lights:
        result["lights"] = _op_light_rig(scene, theme)
    if cfg["shader"] in ("toon", "cel", "halftone"):
        result["note"] = "toon, cel and halftone shading use Shader to RGB: they show in EEVEE renders and Material Preview, not in Cycles"
    return result


# ----------------------------------------------------------------------------------------------- object motion

_TIMING_BY_THEME = {"realistic": "smooth", "stylized": "snappy", "lowpoly": "snappy", "voxel": "stepped",
                    "cartoon": "snappy", "anime": "twos", "comic": "hold", "pixel": "stepped"}
_MOTIONS = ("spin", "turntable", "bob", "float", "bounce", "squash_stretch", "pulse", "shake", "swing", "hinge",
            "orbit", "wobble", "pop_in", "path")
_AXES = {"X": 0, "Y": 1, "Z": 2}
_MOTION_PATHS = {
    "spin": {"rotation_euler"}, "turntable": {"rotation_euler"}, "orbit": {"rotation_euler"},
    "swing": {"rotation_euler"}, "hinge": {"rotation_euler"}, "wobble": {"rotation_euler"},
    "bob": {"location"}, "shake": {"location"}, "float": {"location", "rotation_euler"},
    "bounce": {"location", "scale"}, "squash_stretch": {"scale"}, "pulse": {"scale"}, "pop_in": {"scale"},
    "path": {"location", "rotation_euler"},
}


def _op_channelbags(act):
    for layer in getattr(act, "layers", []):
        for strip in getattr(layer, "strips", []):
            for cb in getattr(strip, "channelbags", []):
                yield cb


def _op_fcurves(ob):
    ad = ob.animation_data
    if ad is None or ad.action is None:
        return []
    act = ad.action
    if hasattr(act, "fcurves"):
        return list(act.fcurves)
    out = []
    slot = getattr(ad, "action_slot", None)
    for cb in _op_channelbags(act):
        if slot is None or getattr(cb, "slot", None) == slot:
            out.extend(cb.fcurves)
    return out


def _op_clear_paths(ob, paths) -> None:
    ad = ob.animation_data
    if ad is None or ad.action is None:
        return
    act = ad.action
    if hasattr(act, "fcurves"):
        for fc in [f for f in act.fcurves if f.data_path in paths]:
            act.fcurves.remove(fc)
        return
    for cb in _op_channelbags(act):
        for fc in [f for f in cb.fcurves if f.data_path in paths]:
            cb.fcurves.remove(fc)


def _op_key(ob, frame: float, loc=None, rot=None, scl=None) -> None:
    if loc is not None:
        ob.location = loc
        ob.keyframe_insert("location", frame=frame)
    if rot is not None:
        ob.rotation_euler = rot
        ob.keyframe_insert("rotation_euler", frame=frame)
    if scl is not None:
        ob.scale = scl
        ob.keyframe_insert("scale", frame=frame)


def _op_pivot(ob, pivot, name: str):
    """An empty at `pivot` that becomes the object's parent (keeps the world transform)."""
    emp = bpy.data.objects.get(name)
    if emp is None:
        emp = bpy.data.objects.new(name, None)
        emp.empty_display_type = "PLAIN_AXES"
        for col in ob.users_collection:
            col.objects.link(emp)
    emp.location = Vector(pivot)
    if ob.parent is not None and ob.parent is not emp:
        emp.parent = ob.parent
    bpy.context.view_layer.update()
    mw = ob.matrix_world.copy()
    ob.parent = emp
    ob.matrix_parent_inverse = emp.matrix_world.inverted()
    bpy.context.view_layer.update()
    ob.matrix_world = mw
    return emp


def _op_apply_timing(fcs, timing: str, fps: int, motion: str) -> Dict[str, Any]:
    info = {"timing": timing}
    for fc in fcs:
        for kp in fc.keyframe_points:
            if motion in ("spin", "turntable", "orbit") or (motion == "path" and timing != "hold"):
                kp.interpolation = "LINEAR"
            elif timing == "hold":
                kp.interpolation = "CONSTANT"
            elif timing == "snappy":
                kp.interpolation = "BACK"
                kp.easing = "EASE_OUT"
            else:
                kp.interpolation = "BEZIER"
                kp.handle_left_type = "AUTO_CLAMPED"
                kp.handle_right_type = "AUTO_CLAMPED"
        for m in [m for m in fc.modifiers if m.type == "STEPPED"]:
            fc.modifiers.remove(m)
        step = {"twos": 2, "threes": 3, "stepped": max(2, int(round(fps / 10.0)))}.get(timing)
        if step:
            sm = fc.modifiers.new("STEPPED")
            sm.frame_step = step
            info["frame_step"] = step
        fc.update()
    return info


def _op_spline(P, closed: bool, per: int = 24):
    """Catmull-Rom curve through the points, as dense samples and the distance travelled at each."""
    n = len(P)
    if n == 2:
        out = [P[0].lerp(P[1], i / per) for i in range(per + 1)]
    else:
        out = []
        for i in range(n - 1):
            p1, p2 = P[i], P[i + 1]
            p0 = P[i - 1] if i > 0 else (P[-2] if closed else p1 * 2 - p2)
            p3 = P[i + 2] if i + 2 < n else (P[1] if closed else p2 * 2 - p1)
            for k in range(per):
                t = k / per
                out.append(0.5 * ((2 * p1) + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (3 * p1 - p0 - 3 * p2 + p3) * t ** 3))
        out.append(P[-1].copy())
    run = [0.0]
    for a, b in zip(out[:-1], out[1:]):
        run.append(run[-1] + (b - a).length)
    return out, run


def kit_object_motion(
    obj_name: str,
    motion: str = "spin",
    frame_start: int = 1,
    frame_end: int = 48,
    axis: str = "Z",
    amount: Optional[float] = None,
    timing: Optional[str] = None,
    theme: Optional[str] = None,
    pivot: Optional[List[float]] = None,
    loop: Optional[bool] = None,
    cycles: int = 1,
    seed: int = 0,
    clip_name: Optional[str] = None,
    set_scene_range: bool = False,
    points: Optional[List[List[float]]] = None,
    face_travel: bool = True,
    ease: bool = True,
) -> Dict[str, Any]:
    """Animate any object (no rig needed). amount: degrees for turns, metres for moves, a ratio for scale.

    motion "path" sends it along a smooth curve through world points (one point = from here to there), its front
    (-Y) turned into the direction of travel; ease starts and stops softly, off = constant speed."""
    ob = bpy.data.objects.get(obj_name)
    if ob is None:
        return {"error": f"Object '{obj_name}' not found"}
    motion = (motion or "").lower()
    if motion not in _MOTIONS:
        return {"error": f"Unknown motion '{motion}'", "motions": list(_MOTIONS)}
    if str(axis).upper().lstrip("-") not in _AXES:
        return unknown_word("axis", axis, ("X", "Y", "Z", "-X", "-Y", "-Z"))
    if theme and str(theme).lower() not in _TIMING_BY_THEME:
        return {**unknown_word("theme", theme, _TIMING_BY_THEME), "hint": "a theme of your own: give timing= instead (row Animation timing)"}
    ax = _AXES[axis.upper().lstrip("-")]
    sign = -1.0 if axis.startswith("-") else 1.0
    f0, f1 = int(frame_start), int(frame_end)
    if f1 <= f0:
        return {"error": "frame_end must be after frame_start"}
    theme_l = (theme or "").lower()
    timing = (timing or _TIMING_BY_THEME.get(theme_l, "smooth")).lower()
    if timing not in ("smooth", "snappy", "twos", "threes", "stepped", "hold"):
        return {"error": f"Unknown timing '{timing}'", "timings": ["smooth", "snappy", "twos", "threes", "stepped", "hold"]}
    if motion == "path" and not points:
        return {"error": "motion 'path' needs points: [[x, y, z], ...] in world metres"}
    one_shot = motion in ("pop_in", "hinge", "wobble", "path")
    loop = (not one_shot) if loop is None else bool(loop)
    size = max(max(ob.dimensions), 1e-6) if ob.type == "MESH" else 1.0
    scene = bpy.context.scene
    fps = scene.render.fps

    target = ob
    pivot_name = None
    if motion in ("hinge", "orbit") or (pivot is not None and motion in ("swing",)):
        pv = pivot if pivot is not None else list(ob.matrix_world.translation)
        target = _op_pivot(ob, pv, f"PIV_{ob.name}")
        pivot_name = target.name

    paths = _MOTION_PATHS[motion]
    had_action = target.animation_data is not None and target.animation_data.action is not None
    if had_action:
        _op_clear_paths(target, paths)
    loc0 = target.location.copy()
    rot0 = target.rotation_euler.copy()
    scl0 = target.scale.copy()
    span = f1 - f0
    n = max(1, int(cycles))

    def at(t):  # frame at fraction t of the clip
        return f0 + span * t

    def rot_with(delta_deg):
        r = rot0.copy()
        r[ax] = rot0[ax] + math.radians(delta_deg) * sign
        return r

    def loc_with(delta):
        l = loc0.copy()
        l[ax] = loc0[ax] + delta * sign
        return l

    if motion in ("spin", "turntable", "orbit"):
        turn = 360.0 if amount is None else float(amount)
        _op_key(target, at(0.0), rot=rot0)
        _op_key(target, at(1.0), rot=rot_with(turn * n))
    elif motion in ("bob", "float"):
        a = size * 0.08 if amount is None else float(amount)
        for c in range(n):
            base = c / n
            _op_key(target, at(base), loc=loc0)
            _op_key(target, at(base + 0.5 / n), loc=loc_with(a))
        _op_key(target, at(1.0), loc=loc0)
        if motion == "float":
            r = rot0.copy()
            for c in range(n):
                base = c / n
                r1, r2 = rot0.copy(), rot0.copy()
                r1[0] += math.radians(4.0)
                r2[1] += math.radians(4.0)
                _op_key(target, at(base), rot=rot0)
                _op_key(target, at(base + 0.25 / n), rot=r1)
                _op_key(target, at(base + 0.75 / n), rot=r2)
            _op_key(target, at(1.0), rot=rot0)
    elif motion == "bounce":
        h = size * 0.6 if amount is None else float(amount)
        for c in range(n):
            base = c / n
            sq = scl0.copy()
            sq[2] *= 0.75
            sq[0] *= 1.12
            sq[1] *= 1.12
            st = scl0.copy()
            st[2] *= 1.15
            st[0] *= 0.93
            st[1] *= 0.93
            _op_key(target, at(base), loc=loc0, scl=sq)
            _op_key(target, at(base + 0.12 / n), loc=loc_with(h * 0.35), scl=st)
            _op_key(target, at(base + 0.5 / n), loc=loc_with(h), scl=scl0)
            _op_key(target, at(base + 0.88 / n), loc=loc_with(h * 0.35), scl=st)
        sq = scl0.copy()
        sq[2] *= 0.75
        sq[0] *= 1.12
        sq[1] *= 1.12
        _op_key(target, at(1.0), loc=loc0, scl=sq)
    elif motion in ("squash_stretch", "pulse"):
        a = (0.15 if motion == "pulse" else 0.25) if amount is None else float(amount)
        for c in range(n):
            base = c / n
            if motion == "pulse":
                big = scl0 * (1.0 + a)
            else:
                big = scl0.copy()
                big[ax] *= 1.0 + a
                side = 1.0 / math.sqrt(1.0 + a)
                for i in range(3):
                    if i != ax:
                        big[i] *= side
            _op_key(target, at(base), scl=scl0)
            _op_key(target, at(base + 0.5 / n), scl=big)
        _op_key(target, at(1.0), scl=scl0)
    elif motion == "shake":
        a = size * 0.03 if amount is None else float(amount)
        import random
        rnd = random.Random(seed)
        steps = max(4, span // 2)
        for i in range(steps + 1):
            t = i / steps
            if i in (0, steps):
                _op_key(target, at(t), loc=loc0)
            else:
                decay = 1.0 - t * 0.6
                d = Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-0.3, 0.3))) * a * decay
                _op_key(target, at(t), loc=loc0 + d)
    elif motion == "swing":
        a = 25.0 if amount is None else float(amount)
        for c in range(n):
            base = c / n
            _op_key(target, at(base), rot=rot_with(-a))
            _op_key(target, at(base + 0.5 / n), rot=rot_with(a))
        _op_key(target, at(1.0), rot=rot_with(-a))
    elif motion == "hinge":
        a = 100.0 if amount is None else float(amount)
        _op_key(target, at(0.0), rot=rot0)
        _op_key(target, at(0.5 if loop else 1.0), rot=rot_with(a))
        if loop:
            _op_key(target, at(1.0), rot=rot0)
    elif motion == "wobble":
        a = 12.0 if amount is None else float(amount)
        keys = 7
        for i in range(keys + 1):
            t = i / keys
            ang = 0.0 if i in (0, keys) else a * ((-1) ** i) * (1.0 - t)
            _op_key(target, at(t), rot=rot_with(ang))
    elif motion == "path":
        way = [Vector(p) for p in points]
        if len(way) == 1:
            way.insert(0, target.matrix_world.translation.copy())
        closed_way = len(way) > 3 and (way[0] - way[-1]).length < 1e-6
        curve, run = _op_spline(way, closed_way)
        inv = target.parent.matrix_world.inverted() if target.parent else None
        yaw = None
        k = 0
        for f in sorted(set(range(f0, f1 + 1, 2)) | {f1}):
            t = (f - f0) / span
            if ease and not closed_way:
                t = t * t * (3 - 2 * t)
            d = t * run[-1]
            while k < len(run) - 2 and run[k + 1] < d:
                k += 1
            a, b = curve[k], curve[k + 1]
            pos = a.lerp(b, 0.0 if run[k + 1] <= run[k] else (d - run[k]) / (run[k + 1] - run[k]))
            r = rot0.copy()
            flat = Vector((b.x - a.x, b.y - a.y))
            if face_travel and flat.length > 1e-9:
                want = math.atan2(flat.x, -flat.y)
                if yaw is not None:  # never spin the long way round between two keys
                    want = yaw + (want - yaw + math.pi) % (2 * math.pi) - math.pi
                yaw = want
            if yaw is not None:
                r[2] = yaw
            _op_key(target, f, loc=inv @ pos if inv else pos, rot=r)
        path_m = run[-1]
    elif motion == "pop_in":
        o = 0.15 if amount is None else float(amount)
        _op_key(target, at(0.0), scl=scl0 * 0.001)
        _op_key(target, at(0.6), scl=scl0 * (1.0 + o))
        _op_key(target, at(1.0), scl=scl0)

    fcs = [fc for fc in _op_fcurves(target) if fc.data_path in paths]
    tinfo = _op_apply_timing(fcs, timing, fps, motion)
    act = target.animation_data.action
    if clip_name or not had_action:
        act.name = clip_name or f"AN_{ob.name}_{motion}" + ("_loop" if loop else "")
    act.use_fake_user = True
    if set_scene_range:
        scene.frame_start, scene.frame_end = f0, f1
    scene.frame_set(f0)
    start_m = target.matrix_world.copy()
    scene.frame_set(f1)
    end_m = target.matrix_world.copy()
    scene.frame_set(f0)
    closed = all(abs(a - b) < 1e-4 for ra, rb in zip(start_m, end_m) for a, b in zip(ra, rb))
    return {
        "object": ob.name, "animated": target.name, "pivot": pivot_name, "motion": motion, "action": act.name,
        "frames": [f0, f1], "fps": fps, "seconds": round(span / fps, 3), "loop": loop, "loop_closed": closed,
        "keys": sum(len(fc.keyframe_points) for fc in fcs), **tinfo,
        **({"path_m": round(path_m, 3), "speed_mps": round(path_m / (span / fps), 2)} if motion == "path" else {}),
    }
