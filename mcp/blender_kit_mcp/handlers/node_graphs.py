"""
Declarative Shader, Geometry Nodes & Compositor DAG Builder, Context-Guarded UV Unwrap,
Map Baking and Gleam/Shimmer VFX Handlers for blender-kit.
"""
import math
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import bpy
    import bmesh
    from mathutils import Vector
except ImportError:
    bpy = None
    bmesh = None
    Vector = None

try:
    from .session_store import atomic_context_guard, linear_rgb, resolve_session_dir, unknown_word
    from .modeling_subd import kit_create_primitive
except ImportError:
    from session_store import atomic_context_guard, linear_rgb, resolve_session_dir, unknown_word
    from modeling_subd import kit_create_primitive


_SOCKET_ALIASES = {
    "base_color": ["Base Color", "Color"],
    "subsurface": ["Subsurface Weight", "Subsurface"],
    "metallic": ["Metallic"],
    "specular": ["Specular IOR Level", "Specular"],
    "roughness": ["Roughness"],
    "transmission": ["Transmission Weight", "Transmission"],
    "coat": ["Coat Weight", "Clearcoat"],
    "emission": ["Emission Color", "Emission"],
    "emission_strength": ["Emission Strength"],
    "alpha": ["Alpha"],
    "normal": ["Normal"],
}


def _resolve_socket(sockets, name_or_alias: str):
    if name_or_alias in sockets:
        return sockets[name_or_alias]
    key = name_or_alias.strip().lower().replace(" ", "_")
    for candidate in _SOCKET_ALIASES.get(key, []):
        if candidate in sockets:
            return sockets[candidate]
    for s in sockets:
        if s.name.lower() == name_or_alias.strip().lower():
            return s
    return None


_UV_METHODS = ("auto_seams", "conformal", "smart_project", "cube_project", "cylinder_project", "sphere_project", "zero_bleed_facet_atlas")


def kit_uv_unwrap(
    obj_name: str,
    method: str = "auto_seams",
    seam_angle_deg: float = 55.0,
    island_margin: float = 0.02,
    texture_size: int = 1024,
    target_density_px_per_m: float = 256.0,
    scale_to_target_density: bool = False,
) -> Dict[str, Any]:
    obj = bpy.data.objects.get(obj_name)
    if not obj or obj.type != 'MESH':
        return {"error": f"Mesh object '{obj_name}' not found"}
    if method not in _UV_METHODS:
        return unknown_word("method", method, _UV_METHODS)

    mesh = obj.data
    if not mesh.uv_layers:
        mesh.uv_layers.new(name="UVMap")

    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.faces.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    uv_lay = bm.loops.layers.uv.active or bm.loops.layers.uv.new("UVMap")

    seams_marked = 0
    if method == "zero_bleed_facet_atlas":
        n_faces = max(1, len(bm.faces))
        grid = max(1, math.ceil(math.sqrt(n_faces)))
        cell_size = 1.0 / grid
        pad_uv = max(6.0 / max(64, int(texture_size)), cell_size * 0.12)
        inner = max(1e-4, cell_size - 2.0 * pad_uv)
        for idx, f in enumerate(bm.faces):
            gx = idx % grid
            gy = idx // grid
            u0 = gx * cell_size + pad_uv
            v0 = gy * cell_size + pad_uv
            n_l = max(1, len(f.loops))
            for li, loop in enumerate(f.loops):
                ang = (2.0 * math.pi * li) / n_l
                loop[uv_lay].uv = (
                    u0 + inner * (0.5 + 0.45 * math.cos(ang)),
                    v0 + inner * (0.5 + 0.45 * math.sin(ang)),
                )
        bm.to_mesh(mesh)
        bm.free()
    else:
        rad = math.radians(float(seam_angle_deg))
        for e in bm.edges:
            if e.is_boundary or (len(e.link_faces) == 2 and e.calc_face_angle(0.0) >= rad):
                e.seam = True
                seams_marked += 1
        bm.to_mesh(mesh)
        bm.free()

        with atomic_context_guard(obj, mode="EDIT"):
            bpy.ops.mesh.select_all(action='SELECT')
            if method == "smart_project":
                bpy.ops.uv.smart_project(angle_limit=math.radians(float(seam_angle_deg)), island_margin=float(island_margin))
            elif method == "cube_project":
                bpy.ops.uv.cube_project(cube_size=1.0)
            elif method == "cylinder_project":
                bpy.ops.uv.cylinder_project(scale_to_bounds=True)
            elif method == "sphere_project":
                bpy.ops.uv.sphere_project(scale_to_bounds=True)
            elif method == "conformal":
                bpy.ops.uv.unwrap(method='CONFORMAL', margin=float(island_margin))
            else:
                bpy.ops.uv.unwrap(method='ANGLE_BASED', margin=float(island_margin))
            bpy.ops.uv.pack_islands(margin=float(island_margin), rotate=True)

    # Measure UV coverage, bounds, and texel density
    bm_m = bmesh.new()
    bm_m.from_mesh(mesh)
    uv_m = bm_m.loops.layers.uv.active
    s = obj.matrix_world.to_scale()
    scale_factor = abs(s.x * s.y * s.z) ** (2.0 / 3.0) if (s.x and s.y and s.z) else 1.0
    world_area = 0.0
    uv_area = 0.0
    out_of_bounds = 0
    if uv_m is not None:
        for f in bm_m.faces:
            world_area += f.calc_area() * scale_factor
            pts = [l[uv_m].uv.copy() for l in f.loops]
            for p in pts:
                if p.x < -1e-3 or p.x > 1.001 or p.y < -1e-3 or p.y > 1.001:
                    out_of_bounds += 1
            a = 0.0
            for i in range(len(pts)):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % len(pts)]
                a += x1 * y2 - x2 * y1
            uv_area += abs(a) * 0.5

        measured_density = float(texture_size) * math.sqrt(uv_area / world_area) if (world_area > 0 and uv_area > 0) else 0.0
        if scale_to_target_density and measured_density > 1e-4 and target_density_px_per_m > 0:
            ratio = float(target_density_px_per_m) / measured_density
            for f in bm_m.faces:
                for l in f.loops:
                    u, v = l[uv_m].uv
                    l[uv_m].uv = (0.5 + (u - 0.5) * ratio, 0.5 + (v - 0.5) * ratio)
            bm_m.to_mesh(mesh)
            uv_area *= ratio * ratio
            measured_density = float(target_density_px_per_m)
            out_of_bounds = sum(1 for f in bm_m.faces for l in f.loops if min(l[uv_m].uv) < -1e-3 or max(l[uv_m].uv) > 1.001)
    else:
        measured_density = 0.0
    bm_m.free()

    grown = scale_to_target_density and out_of_bounds
    return {
        "object": obj.name,
        **({"warning": f"{texture_size} px are too few for {target_density_px_per_m:g} px per metre on this object: the UVs stick out of the picture; "
                       "take a larger texture or a lower density"} if grown else {}),
        "method": method,
        "seams_marked": seams_marked,
        "uv_layer": mesh.uv_layers.active.name if mesh.uv_layers.active else "UVMap",
        "texture_size": texture_size,
        "target_density_px_per_m": target_density_px_per_m if scale_to_target_density else None,
        "measured_texel_density_px_per_m": round(measured_density, 2),
        "uv_area_sum": round(uv_area, 4),
        "world_area_m2": round(world_area, 4),
        "out_of_bounds_uvs": out_of_bounds,
    }


_BAKE_SLOTS = {"DIFFUSE": "BaseColor", "NORMAL": "Normal", "AO": "AO", "ROUGHNESS": "Roughness", "METALLIC": "Metallic", "EMIT": "Emission"}


def _bake_show(mats, what: str):
    """Let every material show one of its values as plain light, so it bakes without lighting or metal turning it black.
    Returns a function that puts everything back, or None when a material has no Principled shader to read."""
    undo = []

    def restore():
        for nt, em, out, src in reversed(undo):
            nt.nodes.remove(em)
            if src is not None:
                nt.links.new(src, out.inputs["Surface"])

    for mat in mats:
        nt = mat.node_tree
        bsdf = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
        outs = [n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL']
        out = next((n for n in outs if n.is_active_output), outs[0] if outs else None)
        if bsdf is None or out is None:
            restore()
            return None
        sock = _resolve_socket(bsdf.inputs, {"DIFFUSE": "base_color", "ROUGHNESS": "roughness", "METALLIC": "metallic", "EMIT": "emission"}[what])
        src = out.inputs["Surface"].links[0].from_socket if out.inputs["Surface"].is_linked else None
        em = nt.nodes.new("ShaderNodeEmission")
        if sock.is_linked:
            nt.links.new(sock.links[0].from_socket, em.inputs["Color"])
        else:
            v = sock.default_value
            em.inputs["Color"].default_value = (v, v, v, 1.0) if isinstance(v, float) else tuple(v)
        if what == "EMIT":
            power = _resolve_socket(bsdf.inputs, "emission_strength")
            if power is not None and power.is_linked:
                nt.links.new(power.links[0].from_socket, em.inputs["Strength"])
            else:
                em.inputs["Strength"].default_value = float(power.default_value) if power is not None else 1.0
        nt.links.new(em.outputs[0], out.inputs["Surface"])
        undo.append((nt, em, out, src))
    return restore


def _bake_material(name: str, files: List[Dict[str, Any]]):
    """Principled shader with the baked pictures: what every exporter understands."""
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out, bsdf = nt.nodes.new("ShaderNodeOutputMaterial"), nt.nodes.new("ShaderNodeBsdfPrincipled")
    out.location, bsdf.location = (300, 0), (0, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    for i, f in enumerate(files):
        if f["map"] == "AO":
            continue
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images[f["image"]]
        tex.location = (-700, 400 - 300 * i)
        if f["map"] == "NORMAL":
            nm = nt.nodes.new("ShaderNodeNormalMap")
            nm.location = (-300, 400 - 300 * i)
            nt.links.new(tex.outputs["Color"], nm.inputs["Color"])
            nt.links.new(nm.outputs["Normal"], _resolve_socket(bsdf.inputs, "normal"))
            continue
        alias = {"DIFFUSE": "base_color", "ROUGHNESS": "roughness", "METALLIC": "metallic", "EMIT": "emission"}.get(f["map"])
        if alias:
            nt.links.new(tex.outputs["Color"], _resolve_socket(bsdf.inputs, alias))
        if f["map"] == "EMIT":
            _resolve_socket(bsdf.inputs, "emission_strength").default_value = f.get("strength", 1.0)
    return mat


def _bake_ready(obj):
    """Every slot needs a node material, or Blender refuses to bake."""
    if not obj.data.materials:
        obj.data.materials.append(None)
    for i, mat in enumerate(obj.data.materials):
        if mat is None:
            mat = bpy.data.materials.new(name=f"MAT_{obj.name}_Bake")
            obj.data.materials[i] = mat
        if not mat.node_tree or not getattr(mat, "use_nodes", True):
            mat.use_nodes = True
    return list(dict.fromkeys(obj.data.materials))


_PALETTE_PX, _PALETTE_MAX, _PALETTE_UV = 4, 256, "UV_Palette"  # pixels per colour, colours at most, name of the UV map


def _bake_palette(objs, asset: str, tex_dir: Path, samples: int, apply: bool) -> Dict[str, Any]:
    """One flat colour per face, read from the materials as they look, all in one tiny picture for all objects."""
    import numpy as np

    def coded(lin):
        lin = np.clip(lin, 0.0, 1.0)
        return np.where(lin <= 0.0031308, lin * 12.92, 1.055 * np.power(np.maximum(lin, 1e-9), 1 / 2.4) - 0.055)

    sc = bpy.context.scene
    keep = {k: getattr(sc.cycles, k) for k in ("samples", "device", "use_denoising")} if hasattr(sc, "cycles") else {}
    engine, s2a = sc.render.engine, sc.render.bake.use_selected_to_active
    faces: Dict[str, List[Any]] = {k: [] for k in ("DIFFUSE", "EMIT", "ROUGHNESS", "METALLIC", "AREA")}
    clear, live = [], {}
    try:
        sc.render.engine = "CYCLES"
        if keep:
            sc.cycles.samples, sc.cycles.device, sc.cycles.use_denoising = max(1, int(samples)), "CPU", False
        sc.render.bake.use_selected_to_active = False
        for ob in objs:
            me = ob.data
            mats = _bake_ready(ob)
            live[ob.name] = [m.name for m in ob.data.materials]
            for m in mats:
                b = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
                glassy = [_resolve_socket(b.inputs, k) for k in ("transmission",)] if b else []
                if any(s is not None and not s.is_linked and s.default_value > 0.3 for s in glassy) and m.name not in clear:
                    clear.append(m.name)
            off = [m for m in ob.modifiers if m.show_render]  # colours belong to the faces of the mesh itself
            for m in off:
                m.show_render = False
            me.color_attributes.new("_KIT_BAKE", "FLOAT_COLOR", "CORNER")
            starts = np.empty(len(me.polygons), dtype=np.int64)
            totals = np.empty(len(me.polygons), dtype=np.int64)
            area = np.empty(len(me.polygons), dtype=np.float32)
            me.polygons.foreach_get("loop_start", starts)
            me.polygons.foreach_get("loop_total", totals)
            me.polygons.foreach_get("area", area)
            faces["AREA"].append(area)
            try:
                with atomic_context_guard(ob, mode="OBJECT"):
                    for what in ("DIFFUSE", "EMIT", "ROUGHNESS", "METALLIC"):
                        me.color_attributes.active_color = me.color_attributes["_KIT_BAKE"]
                        put_back = _bake_show(mats, what)
                        if put_back is None and what == "METALLIC":
                            faces[what].append(np.zeros((len(starts), 3), dtype=np.float32))
                            continue
                        how: Dict[str, Any] = {"type": "EMIT" if put_back else what}
                        if how["type"] == "DIFFUSE":
                            how["pass_filter"] = {"COLOR"}
                        try:
                            bpy.ops.object.bake(target="VERTEX_COLORS", use_clear=True, **how)
                        finally:
                            if put_back:
                                put_back()
                        buf = np.empty(len(me.loops) * 4, dtype=np.float32)
                        me.color_attributes["_KIT_BAKE"].data.foreach_get("color", buf)
                        faces[what].append(np.add.reduceat(buf.reshape(-1, 4)[:, :3], starts, axis=0) / totals[:, None])
            finally:
                for m in off:
                    m.show_render = True
                att = me.color_attributes.get("_KIT_BAKE")
                if att is not None:
                    me.color_attributes.remove(att)
    finally:
        sc.render.engine, sc.render.bake.use_selected_to_active = engine, s2a
        for k, v in keep.items():
            setattr(sc.cycles, k, v)

    base, emit, rough, metal = (np.concatenate(faces[k]) for k in ("DIFFUSE", "EMIT", "ROUGHNESS", "METALLIC"))
    area = np.maximum(np.concatenate(faces["AREA"]), 1e-12)
    peak = max(1.0, float(emit.max()))
    look = np.concatenate([coded(base), coded(emit / peak), rough[:, :1] * 0.5, metal[:, :1] * 0.5], axis=1) * 255
    for step in (3, 5, 8, 12, 18, 27, 40, 60, 90, 140):  # near colours become one until they fit
        cells, which = np.unique(np.round(look / step), axis=0, return_inverse=True)
        which = np.asarray(which).reshape(-1)
        if len(cells) <= _PALETTE_MAX:
            break
    n = len(cells)
    weight = np.bincount(which, weights=area, minlength=n)

    def mean(v):
        return np.stack([np.bincount(which, weights=area * v[:, i], minlength=n) / weight for i in range(v.shape[1])], axis=1)

    side = 16
    while (side // _PALETTE_PX) ** 2 < n:
        side *= 2
    row = side // _PALETTE_PX
    files: List[Dict[str, Any]] = []
    fixed: Dict[str, float] = {}
    for what, val in (("DIFFUSE", coded(mean(base))), ("ROUGHNESS", mean(rough)), ("METALLIC", mean(metal)), ("EMIT", coded(mean(emit) / peak))):
        if what in ("ROUGHNESS", "METALLIC") and float(np.ptp(val)) < 0.02:
            fixed[what] = float(val.mean())
            continue
        if what == "EMIT" and float(val.max()) < 0.01:
            continue
        name = f"T_{asset}_{_BAKE_SLOTS[what]}"
        old = bpy.data.images.get(name)
        if old is not None:
            bpy.data.images.remove(old)
        px = np.zeros((side, side, 4), dtype=np.float32)
        px[..., 3] = 1.0
        for i in range(n):
            y, x = divmod(i, row)
            px[y * _PALETTE_PX:(y + 1) * _PALETTE_PX, x * _PALETTE_PX:(x + 1) * _PALETTE_PX, :3] = np.clip(val[i], 0, 1)
        img = bpy.data.images.new(name=name, width=side, height=side, alpha=False)
        img.colorspace_settings.name = "sRGB" if what in ("DIFFUSE", "EMIT") else "Non-Color"
        img.pixels.foreach_set(px.reshape(-1))
        img.update()
        out_file = tex_dir / f"{name}.png"
        img.filepath_raw, img.file_format = str(out_file), "PNG"
        img.save()
        try:
            img.pack()
        except Exception:
            pass
        files.append({"map": what, "image": img.name, "color_space": img.colorspace_settings.name, "path": str(out_file),
                      "bytes": out_file.stat().st_size if out_file.exists() else 0, **({"strength": round(peak, 3)} if what == "EMIT" else {})})
    out: Dict[str, Any] = {"objects": [o.name for o in objs], "palette": True, "colours": n, "texture_size": side, "maps": files,
                           "pass": bool(files) and all(f["bytes"] > 0 for f in files)}
    if clear:
        out["warning"] = f"a palette has no see-through colours: {clear} became solid; keep such parts out and export them with their own material"
    if not apply:
        out["next"] = "apply=True puts the one palette material on the objects (needed before an export)"
        return out
    mat = _bake_material(f"MAT_{asset}_Palette", files)
    nt = mat.node_tree
    bsdf = next(k for k in nt.nodes if k.type == "BSDF_PRINCIPLED")
    uv = nt.nodes.new("ShaderNodeUVMap")
    uv.uv_map, uv.location = _PALETTE_UV, (-950, 0)
    for k in nt.nodes:
        if k.type == "TEX_IMAGE":
            k.interpolation = "Closest"
            nt.links.new(uv.outputs[0], k.inputs["Vector"])
    for what, v in fixed.items():
        _resolve_socket(bsdf.inputs, what.lower()).default_value = v
    at = 0
    for ob in objs:
        me = ob.data
        mine = which[at:at + len(me.polygons)]
        at += len(me.polygons)
        others = []
        for lay in list(me.uv_layers):
            if lay.name != _PALETTE_UV:
                buf = np.empty(len(me.loops) * 2, dtype=np.float32)
                lay.data.foreach_get("uv", buf)
                others.append((lay.name, buf))
        while me.uv_layers:
            me.uv_layers.remove(me.uv_layers[0])
        uvs = np.empty((len(me.loops), 2), dtype=np.float32)
        for p in me.polygons:  # every face lies as a small figure in the middle of its colour
            y, x = divmod(int(mine[p.index]), row)
            for i, li in enumerate(p.loop_indices):
                a = 2 * math.pi * i / p.loop_total
                uvs[li] = ((x + 0.5 + 0.2 * math.cos(a)) / row, (y + 0.5 + 0.2 * math.sin(a)) / row)
        for name, buf in [(_PALETTE_UV, uvs.reshape(-1)), *others]:  # the first map is the one other programs take
            lay = me.uv_layers.new(name=name, do_init=False)
            lay.data.foreach_set("uv", buf)
        me.uv_layers.active_index = 0
        me.uv_layers[0].active_render = True
        for m in _bake_ready(ob):
            if m is not mat:
                m.use_fake_user = True  # the live version stays in the file
        ob["kit_live_materials"] = live[ob.name]
        me.materials.clear()
        me.materials.append(mat)
        me.polygons.foreach_set("material_index", [0] * len(me.polygons))
        me.update()
    out["material"], out["live_materials_kept"] = mat.name, sorted({m for v in live.values() for m in v if m != mat.name})
    return out


def kit_bake_maps(
    lp_obj_name: Any,
    hp_obj_name: Optional[str] = None,
    maps: Optional[List[str]] = None,
    texture_size: int = 1024,
    cage_extrusion: float = 0.02,
    max_ray_distance: float = 0.0,
    margin: int = 8,
    samples: int = 16,
    asset_name: Optional[str] = None,
    output_dir: Optional[str] = None,
    apply: bool = False,
    palette: bool = False,
) -> Dict[str, Any]:
    """Turn materials (or a detailed mesh) into pictures on the UVs of lp_obj_name.

    palette=True: one flat colour per face, read from the materials, all in one tiny picture and one material; lp_obj_name
    may then be a list of objects that share it. maps: DIFFUSE (base colour, also right for metal), ROUGHNESS, METALLIC, NORMAL, AO, EMIT. apply=True puts one
    material made of these pictures on the object, ready for any exporter; the old materials stay in the file."""
    if isinstance(lp_obj_name, (list, tuple)) or palette:
        names = list(lp_obj_name) if isinstance(lp_obj_name, (list, tuple)) else [lp_obj_name]
        missing = [n for n in names if getattr(bpy.data.objects.get(n), "type", None) != "MESH"]
        if missing or not names:
            return {"error": f"Mesh objects {missing} not found"}
        if not palette:
            return {"error": "several objects at once only with palette=True; bake detailed pictures one object at a time"}
        if hp_obj_name:
            return {"error": "palette=True takes flat colours; relief of a detailed mesh needs maps=[\"NORMAL\"] without palette"}
        objs = [bpy.data.objects[n] for n in names]
        shared = [o.name for o in objs if len(o.data.polygons) == 0]
        if shared:
            return {"error": f"{shared} have no faces"}
        asset = asset_name or names[0]
        tex_dir = Path(output_dir) if output_dir else Path(resolve_session_dir(asset)) / "textures"
        tex_dir.mkdir(parents=True, exist_ok=True)
        for o in objs:
            if o.data.users > 1:  # linked copies would take the colours of the first one
                o.data = o.data.copy()
        return _bake_palette(objs, asset, tex_dir, int(samples), bool(apply))
    lp_obj = bpy.data.objects.get(lp_obj_name)
    if not lp_obj or lp_obj.type != 'MESH':
        return {"error": f"Low-poly mesh '{lp_obj_name}' not found"}
    hp_obj = bpy.data.objects.get(hp_obj_name) if hp_obj_name else None
    if hp_obj_name and (not hp_obj or hp_obj.type != 'MESH'):
        return {"error": f"High-poly mesh '{hp_obj_name}' not found"}
    req_maps = [str(m).upper().replace(" ", "") for m in (maps or (["NORMAL", "AO"] if hp_obj else ["DIFFUSE", "ROUGHNESS"]))]
    req_maps = [{"BASECOLOR": "DIFFUSE", "COLOR": "DIFFUSE", "EMISSION": "EMIT", "METAL": "METALLIC"}.get(m, m) for m in req_maps]
    unknown = [m for m in req_maps if m not in _BAKE_SLOTS]
    if unknown:
        return {"error": f"unknown maps {unknown}", "maps": list(_BAKE_SLOTS)}

    if not lp_obj.data.uv_layers:
        kit_uv_unwrap(lp_obj.name, method="auto_seams", texture_size=int(texture_size))

    lp_mats = _bake_ready(lp_obj)
    src_mats = _bake_ready(hp_obj) if hp_obj else lp_mats
    asset = asset_name or lp_obj.name
    if output_dir:
        tex_dir = Path(output_dir)
    else:
        tex_dir = Path(resolve_session_dir(asset)) / "textures"
    tex_dir.mkdir(parents=True, exist_ok=True)

    sc = bpy.context.scene
    prev_engine = sc.render.engine
    prev_samples = getattr(sc.cycles, "samples", 64) if hasattr(sc, "cycles") else 64
    prev_device = getattr(sc.cycles, "device", "CPU") if hasattr(sc, "cycles") else "CPU"
    prev_denoise = getattr(sc.cycles, "use_denoising", False) if hasattr(sc, "cycles") else False
    prev_s2a = sc.render.bake.use_selected_to_active
    prev_cage = sc.render.bake.cage_extrusion
    prev_ray = sc.render.bake.max_ray_distance
    prev_margin = sc.render.bake.margin

    baked_files: List[Dict[str, Any]] = []
    try:
        sc.render.engine = 'CYCLES'
        if hasattr(sc, "cycles"):
            sc.cycles.device = 'CPU'
            sc.cycles.use_denoising = False  # a Blender built without a denoiser bakes black pictures with it
        b = sc.render.bake
        b.use_selected_to_active = bool(hp_obj is not None)
        b.cage_extrusion = float(cage_extrusion)
        b.max_ray_distance = float(max_ray_distance)
        b.margin = int(margin)
        if hasattr(b, "normal_space"):
            b.normal_space = 'TANGENT'

        extra_sel = [hp_obj] if hp_obj is not None else None
        with atomic_context_guard(lp_obj, mode="OBJECT", extra_selected=extra_sel):
            for map_type in req_maps:
                slot_label = _BAKE_SLOTS[map_type]
                if hasattr(sc, "cycles"):  # only shadows are noisy
                    sc.cycles.samples = max(64, int(samples)) if map_type == "AO" else max(1, int(samples))
                img_name = f"T_{asset}_{slot_label}"
                img = bpy.data.images.get(img_name)
                if img is not None:
                    bpy.data.images.remove(img)
                is_color = map_type in ("DIFFUSE", "EMIT")
                img = bpy.data.images.new(name=img_name, width=int(texture_size), height=int(texture_size), alpha=False,
                                          float_buffer=map_type == "EMIT")
                img.colorspace_settings.name = 'sRGB' if is_color and map_type != "EMIT" else 'Non-Color'

                holders = []
                for mat in lp_mats:
                    nt = mat.node_tree
                    tex_node = nt.nodes.new("ShaderNodeTexImage")
                    tex_node.name = f"_KIT_BAKE_{slot_label}"
                    tex_node.image = img
                    for n in nt.nodes:
                        n.select = False
                    tex_node.select = True
                    holders.append((nt, tex_node, nt.nodes.active))
                    nt.nodes.active = tex_node

                put_back = _bake_show(src_mats, map_type) if map_type in ("DIFFUSE", "METALLIC", "EMIT") else None
                bake_kwargs: Dict[str, Any] = {"type": "EMIT" if put_back else map_type, "use_clear": True}
                if map_type == "METALLIC" and put_back is None:
                    for nt, tex_node, _ in holders:
                        nt.nodes.remove(tex_node)
                    bpy.data.images.remove(img)
                    continue
                if map_type == "DIFFUSE" and put_back is None:
                    bake_kwargs["pass_filter"] = {'COLOR'}
                try:
                    bpy.ops.object.bake(**bake_kwargs)
                finally:
                    if put_back:
                        put_back()
                    for nt, tex_node, was in holders:
                        nt.nodes.remove(tex_node)
                        if was is not None:
                            nt.nodes.active = was

                row: Dict[str, Any] = {"map": map_type}
                if map_type == "EMIT":  # lamps are brighter than a picture can hold: keep the colour, note the strength
                    import numpy as np
                    px = np.empty(len(img.pixels), dtype=np.float32)
                    img.pixels.foreach_get(px)
                    rgb = px.reshape(-1, 4)
                    peak = max(1.0, float(rgb[:, :3].max()))
                    lin = np.clip(rgb[:, :3] / peak, 0.0, 1.0)
                    rgb[:, :3] = np.where(lin <= 0.0031308, lin * 12.92, 1.055 * np.power(np.maximum(lin, 1e-9), 1 / 2.4) - 0.055)
                    rgb[:, 3] = 1.0
                    bpy.data.images.remove(img)
                    img = bpy.data.images.new(name=img_name, width=int(texture_size), height=int(texture_size), alpha=False)
                    img.colorspace_settings.name = 'sRGB'
                    img.pixels.foreach_set(rgb.reshape(-1))
                    img.update()
                    row["strength"] = round(peak, 3)

                out_file = tex_dir / f"{img_name}.png"
                img.filepath_raw = str(out_file)
                img.file_format = 'PNG'
                img.save()
                try:
                    img.pack()
                except Exception:
                    pass

                baked_files.append({
                    **row,
                    "image": img.name,
                    "color_space": img.colorspace_settings.name,
                    "path": str(out_file),
                    "bytes": out_file.stat().st_size if out_file.exists() else 0,
                })
    finally:
        sc.render.engine = prev_engine
        if hasattr(sc, "cycles"):
            sc.cycles.samples = prev_samples
            sc.cycles.device = prev_device
            sc.cycles.use_denoising = prev_denoise
        sc.render.bake.use_selected_to_active = prev_s2a
        sc.render.bake.cage_extrusion = prev_cage
        sc.render.bake.max_ray_distance = prev_ray
        sc.render.bake.margin = prev_margin

    out = {
        "lp_object": lp_obj.name,
        "hp_object": hp_obj.name if hp_obj else None,
        "texture_size": int(texture_size),
        "maps": baked_files,
        "pass": bool(baked_files) and all(f["bytes"] > 0 for f in baked_files),
    }
    if apply and out["pass"]:
        mat = _bake_material(f"MAT_{asset}_Baked", baked_files)
        for old in lp_mats:
            if old is not mat:
                old.use_fake_user = True  # the live version stays in the file
        lp_obj["kit_live_materials"] = [m.name for m in lp_obj.data.materials if m is not None and m is not mat]
        lp_obj.data.materials.clear()
        lp_obj.data.materials.append(mat)
        lp_obj.data.polygons.foreach_set("material_index", [0] * len(lp_obj.data.polygons))
        out["material"], out["live_materials_kept"] = mat.name, list(lp_obj["kit_live_materials"])
    elif not apply:
        out["next"] = "apply=True puts a material made of these pictures on the object (needed before an export)"
    return out


def kit_add_gleam_effect(
    obj_name: Optional[str] = None,
    mode: str = "shader_sweep",
    gleam_color: Any = (0.85, 0.98, 1.0),
    strength: float = 3.5,
    frame_start: int = 1,
    frame_end: int = 60,
    material_name: Optional[str] = None,
) -> Dict[str, Any]:
    """A band of light that runs over a surface (shader_sweep) or a star that flashes at its edge (starburst_mesh)."""
    if mode not in ("shader_sweep", "starburst_mesh"):
        return unknown_word("mode", mode, ("shader_sweep", "starburst_mesh"))
    obj = bpy.data.objects.get(obj_name) if obj_name else None
    if obj_name and obj is None:
        return {"error": f"object '{obj_name}' not found"}
    if int(frame_end) <= int(frame_start):
        return {"error": "frame_end must be after frame_start"}
    try:
        gleam_color = linear_rgb(gleam_color)
    except ValueError as exc:
        return {"error": str(exc)}
    if mode == "shader_sweep":
        if material_name:
            mat = bpy.data.materials.get(material_name)
            if mat is None:
                return {"error": f"material '{material_name}' not found", "valid": [m.name for m in obj.data.materials if m] if obj else sorted(m.name for m in bpy.data.materials)[:40]}
            mat.use_nodes = True
        elif obj is not None:
            if not obj.data.materials:
                mat = bpy.data.materials.new(name=f"MAT_{obj.name}_Gleam")
                mat.use_nodes = True
                obj.data.materials.append(mat)
            else:
                mat = obj.data.materials[0]
                mat.use_nodes = True
        else:
            return {"error": "Either obj_name or material_name must be provided for shader_sweep"}

        nt = mat.node_tree
        bsdf = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
        if not bsdf:
            return {"error": f"{mat.name} has no Principled shader to light up (a toon or cel look): use mode='starburst_mesh'"}
        for old in [n for n in nt.nodes if n.name.startswith("GleamSweep")]:  # a second call replaces the first sweep
            nt.nodes.remove(old)

        tex_coord = nt.nodes.new("ShaderNodeTexCoord")
        tex_coord.name = "GleamSweepCoord"
        mapping = nt.nodes.new("ShaderNodeMapping")
        mapping.name = "GleamSweepMapping"
        mapping.inputs["Rotation"].default_value = (0.0, math.radians(35.0), math.radians(25.0))

        sep_xyz = nt.nodes.new("ShaderNodeSeparateXYZ")
        sep_xyz.name = "GleamSweepAxis"
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.name = "GleamSweepBand"
        ramp.color_ramp.interpolation = 'EASE'
        ramp.color_ramp.elements[0].position = 0.42
        ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
        mid_el = ramp.color_ramp.elements.new(0.50)
        mid_el.color = (gleam_color[0], gleam_color[1], gleam_color[2], 1.0)
        ramp.color_ramp.elements[1].position = 0.58
        ramp.color_ramp.elements[1].color = (0.0, 0.0, 0.0, 1.0)

        nt.links.new(tex_coord.outputs["Generated"], mapping.inputs["Vector"])
        nt.links.new(mapping.outputs["Vector"], sep_xyz.inputs["Vector"])
        nt.links.new(sep_xyz.outputs["X"], ramp.inputs["Fac"])

        em_col_sock = _resolve_socket(bsdf.inputs, "emission")
        em_str_sock = _resolve_socket(bsdf.inputs, "emission_strength")
        if em_col_sock:
            nt.links.new(ramp.outputs["Color"], em_col_sock)
        if em_str_sock:
            em_str_sock.default_value = float(strength)

        mapping.inputs["Location"].default_value = (-1.2, 0.0, 0.0)
        mapping.inputs["Location"].keyframe_insert(data_path="default_value", frame=int(frame_start))
        mapping.inputs["Location"].default_value = (1.2, 0.0, 0.0)
        mapping.inputs["Location"].keyframe_insert(data_path="default_value", frame=int(frame_end))

        return {"object": obj.name if obj else None, "material": mat.name, "mode": "shader_sweep", "frames": [frame_start, frame_end]}

    elif mode == "starburst_mesh":
        if obj is None:
            return {"error": "starburst_mesh needs obj_name: the star sits at that object's upper front edge"}
        bpy.context.view_layer.update()
        corners = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
        lo = Vector([min(c[i] for c in corners) for i in range(3)])
        hi = Vector([max(c[i] for c in corners) for i in range(3)])
        dims = hi - lo
        big = max(max(dims), 1e-4)
        name = f"FX_{obj.name}_GleamStar"
        old = bpy.data.objects.get(name)
        if old is not None:
            bpy.data.objects.remove(old, do_unlink=True)
        res = kit_create_primitive(
            name=name,
            shape="starburst_glint",
            location=(hi.x - 0.18 * dims.x, lo.y - 0.06 * big, hi.z - 0.18 * dims.z),
            size=(0.4 * big, 0.035 * big, 0.4 * big),
            segments=4,
            origin_at_bottom=False,
            parent_name=obj.name,
        )
        star_obj = bpy.data.objects.get(res["object"])
        mat = bpy.data.materials.new(name=f"MAT_{star_obj.name}")
        mat.use_nodes = True
        bsdf = next((n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
        if bsdf:
            _resolve_socket(bsdf.inputs, "base_color").default_value = (*gleam_color, 1.0)
            em_col = _resolve_socket(bsdf.inputs, "emission")
            if em_col:
                em_col.default_value = (*gleam_color, 1.0)
            em_str = _resolve_socket(bsdf.inputs, "emission_strength")
            if em_str:
                em_str.default_value = float(strength) * 1.5
        star_obj.data.materials.append(mat)

        mid_f = (int(frame_start) + int(frame_end)) // 2
        star_obj.scale = (0.01, 0.01, 0.01)
        star_obj.keyframe_insert(data_path="scale", frame=int(frame_start))
        star_obj.scale = (1.0, 1.0, 1.0)
        star_obj.rotation_euler = (0.0, math.radians(90.0), 0.0)
        star_obj.keyframe_insert(data_path="scale", frame=mid_f)
        star_obj.keyframe_insert(data_path="rotation_euler", frame=mid_f)
        star_obj.scale = (0.01, 0.01, 0.01)
        star_obj.rotation_euler = (0.0, math.radians(180.0), 0.0)
        star_obj.keyframe_insert(data_path="scale", frame=int(frame_end))
        star_obj.keyframe_insert(data_path="rotation_euler", frame=int(frame_end))
        return {"object": star_obj.name, "mode": "starburst_mesh", "frames": [frame_start, mid_f, frame_end]}


surface_add_gleam_effect = kit_add_gleam_effect


def _expand_macro_preset(macro: str) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    if macro == "triplanar_pbr":
        return (
            [
                {"id": "coord", "type": "ShaderNodeTexCoord"},
                {"id": "noise", "type": "ShaderNodeTexNoise", "inputs": {"Scale": 12.0, "Detail": 6.0}},
                {"id": "ramp", "type": "ShaderNodeValToRGB"},
                {"id": "bump", "type": "ShaderNodeBump", "inputs": {"Strength": 0.15}},
                {"id": "bsdf", "type": "ShaderNodeBsdfPrincipled", "inputs": {"roughness": 0.55}},
                {"id": "out", "type": "ShaderNodeOutputMaterial"},
            ],
            [
                {"from_node": "coord", "from_socket": "Object", "to_node": "noise", "to_socket": "Vector"},
                {"from_node": "noise", "from_socket": "Fac", "to_node": "ramp", "to_socket": "Fac"},
                {"from_node": "ramp", "from_socket": "Color", "to_node": "bsdf", "to_socket": "base_color"},
                {"from_node": "noise", "from_socket": "Fac", "to_node": "bump", "to_socket": "Height"},
                {"from_node": "bump", "from_socket": "Normal", "to_node": "bsdf", "to_socket": "normal"},
                {"from_node": "bsdf", "from_socket": "BSDF", "to_node": "out", "to_socket": "Surface"},
            ],
        )
    elif macro == "edge_cavity_wear":
        return (
            [
                {"id": "geom", "type": "ShaderNodeNewGeometry"},
                {"id": "ramp", "type": "ShaderNodeValToRGB"},
                {"id": "bsdf", "type": "ShaderNodeBsdfPrincipled", "inputs": {"metallic": 0.85, "roughness": 0.35}},
                {"id": "out", "type": "ShaderNodeOutputMaterial"},
            ],
            [
                {"from_node": "geom", "from_socket": "Pointiness", "to_node": "ramp", "to_socket": "Fac"},
                {"from_node": "ramp", "from_socket": "Color", "to_node": "bsdf", "to_socket": "base_color"},
                {"from_node": "bsdf", "from_socket": "BSDF", "to_node": "out", "to_socket": "Surface"},
            ],
        )
    elif macro == "subd_micro_displacement":
        return (
            [
                {"id": "voronoi", "type": "ShaderNodeTexVoronoi", "inputs": {"Scale": 24.0}},
                {"id": "disp", "type": "ShaderNodeDisplacement", "inputs": {"Scale": 0.04}},
                {"id": "bsdf", "type": "ShaderNodeBsdfPrincipled"},
                {"id": "out", "type": "ShaderNodeOutputMaterial"},
            ],
            [
                {"from_node": "voronoi", "from_socket": "Distance", "to_node": "disp", "to_socket": "Height"},
                {"from_node": "bsdf", "from_socket": "BSDF", "to_node": "out", "to_socket": "Surface"},
                {"from_node": "disp", "from_socket": "Displacement", "to_node": "out", "to_socket": "Displacement"},
            ],
        )
    elif macro == "gn_surface_scatter":
        return (
            [
                {"id": "in", "type": "NodeGroupInput"},
                {"id": "dist", "type": "GeometryNodeDistributePointsOnFaces", "inputs": {"Density": 12.0}},
                {"id": "ico", "type": "GeometryNodeMeshIcoSphere", "inputs": {"Radius": 0.12, "Subdivisions": 2}},
                {"id": "inst", "type": "GeometryNodeInstanceOnPoints"},
                {"id": "join", "type": "GeometryNodeJoinGeometry"},
                {"id": "out", "type": "NodeGroupOutput"},
            ],
            [
                {"from_node": "in", "from_socket": "Geometry", "to_node": "dist", "to_socket": "Mesh"},
                {"from_node": "dist", "from_socket": "Points", "to_node": "inst", "to_socket": "Points"},
                {"from_node": "dist", "from_socket": "Rotation", "to_node": "inst", "to_socket": "Rotation"},
                {"from_node": "ico", "from_socket": "Mesh", "to_node": "inst", "to_socket": "Instance"},
                {"from_node": "in", "from_socket": "Geometry", "to_node": "join", "to_socket": "Geometry"},
                {"from_node": "inst", "from_socket": "Instances", "to_node": "join", "to_socket": "Geometry"},
                {"from_node": "join", "from_socket": "Geometry", "to_node": "out", "to_socket": "Geometry"},
            ],
        )
    elif macro == "gn_curve_profile_sweep":
        return (
            [
                {"id": "in", "type": "NodeGroupInput"},
                {"id": "prof", "type": "GeometryNodeCurvePrimitiveCircle", "inputs": {"Resolution": 12, "Radius": 0.08}},
                {"id": "c2m", "type": "GeometryNodeCurveToMesh", "inputs": {"Fill Caps": True}},
                {"id": "smooth", "type": "GeometryNodeSetShadeSmooth", "inputs": {"Shade Smooth": True}},
                {"id": "out", "type": "NodeGroupOutput"},
            ],
            [
                {"from_node": "in", "from_socket": "Geometry", "to_node": "c2m", "to_socket": "Curve"},
                {"from_node": "prof", "from_socket": "Curve", "to_node": "c2m", "to_socket": "Profile Curve"},
                {"from_node": "c2m", "from_socket": "Mesh", "to_node": "smooth", "to_socket": "Geometry"},
                {"from_node": "smooth", "from_socket": "Geometry", "to_node": "out", "to_socket": "Geometry"},
            ],
        )
    elif macro == "comp_cinematic_glare_grade":
        return (
            [
                {"id": "rl", "type": "CompositorNodeRLayers"},
                {"id": "glare", "type": "CompositorNodeGlare", "properties": {"glare_type": "FOG_GLOW", "quality": "HIGH"}},
                {"id": "comp", "type": "CompositorNodeComposite"},
            ],
            [
                {"from_node": "rl", "from_socket": "Image", "to_node": "glare", "to_socket": "Image"},
                {"from_node": "glare", "from_socket": "Image", "to_node": "comp", "to_socket": "Image"},
            ],
        )
    return ([], [])


def kit_node_graph_build(
    tree_type: str = "SHADER",
    target_name: str = "MAT_Default",
    nodes: Optional[List[Dict[str, Any]]] = None,
    links: Optional[List[Dict[str, Any]]] = None,
    interface_sockets: Optional[List[Dict[str, Any]]] = None,
    macro: Optional[str] = None,
    clear_existing: bool = True,
    attach_object: Optional[str] = None,
) -> Dict[str, Any]:
    ttype = tree_type.upper()
    if macro:
        m_nodes, m_links = _expand_macro_preset(macro)
        nodes = m_nodes if not nodes else nodes
        links = m_links if not links else links

    nodes = nodes or []
    links = links or []

    # 1. Resolve or create target NodeTree
    attached_to = None
    if ttype == "SHADER":
        mat = bpy.data.materials.get(target_name) or bpy.data.materials.new(name=target_name)
        mat.use_nodes = True
        nt = mat.node_tree
    elif ttype == "GEOMETRY":
        nt = bpy.data.node_groups.get(target_name) or bpy.data.node_groups.new(name=target_name, type='GeometryNodeTree')
        if hasattr(nt, "interface"):
            existing_names = {item.name for item in nt.interface.items_tree}
            if "Geometry" not in existing_names:
                nt.interface.new_socket(name="Geometry", in_out='INPUT', socket_type='NodeSocketGeometry')
                nt.interface.new_socket(name="Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry')
            for isock in (interface_sockets or []):
                nt.interface.new_socket(
                    name=isock["name"],
                    in_out=isock.get("in_out", "INPUT").upper(),
                    socket_type=isock.get("socket_type", "NodeSocketFloat"),
                )
        bind_name = attach_object or target_name
        obj = bpy.data.objects.get(bind_name)
        if obj and obj.type in ('MESH', 'CURVE'):
            mod = obj.modifiers.get("KIT_GEONODES") or obj.modifiers.new(name="KIT_GEONODES", type="NODES")
            mod.node_group = nt
            attached_to = obj.name
    elif ttype == "COMPOSITOR":
        scene = bpy.data.scenes.get(target_name) or bpy.context.scene
        if hasattr(scene, "compositing_node_group"):
            # Blender 5.x: compositor is a CompositorNodeTree node group with an Image output.
            nt = scene.compositing_node_group
            if nt is None:
                nt = bpy.data.node_groups.new(name=f"KIT_Compositor_{scene.name}", type="CompositorNodeTree")
                scene.compositing_node_group = nt
            if not any(i.item_type == "SOCKET" and i.in_out == "OUTPUT" and i.name == "Image"
                       for i in nt.interface.items_tree):
                nt.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        else:
            scene.use_nodes = True
            nt = scene.node_tree
    else:
        return {"error": f"Unsupported tree_type '{tree_type}'"}

    if clear_existing:
        nt.nodes.clear()

    created_nodes: Dict[str, Any] = {}
    for nspec in nodes:
        nid = nspec["id"]
        ntype = nspec["type"]
        if ntype == "CompositorNodeComposite" and ttype == "COMPOSITOR" and not hasattr(bpy.types, "CompositorNodeComposite"):
            ntype = "NodeGroupOutput"  # Blender 5.x replacement for the Composite output node
        try:
            node = nt.nodes.new(ntype)
        except Exception as exc:
            return {"error": f"Invalid node type '{ntype}' in {ttype} tree: {exc}"}
        node.name = nid
        if "label" in nspec:
            node.label = str(nspec["label"])
        if "location" in nspec and len(nspec["location"]) >= 2:
            node.location = (float(nspec["location"][0]), float(nspec["location"][1]))
        for prop_k, prop_v in (nspec.get("properties") or {}).items():
            if hasattr(node, prop_k):
                setattr(node, prop_k, prop_v)
                continue
            # Blender 5.x moved many node enums to MENU input sockets (e.g. Glare 'glare_type' -> 'Type').
            sock_name = prop_k.split("_")[-1].title() if prop_k.endswith("_type") else prop_k.replace("_", " ").title()
            sock = node.inputs.get(sock_name)
            if sock is not None:
                val = prop_v.replace("_", " ").title() if (getattr(sock, "type", "") == "MENU" and isinstance(prop_v, str)) else prop_v
                try:
                    sock.default_value = val
                except (TypeError, ValueError):
                    pass
        for inp_k, inp_v in (nspec.get("inputs") or {}).items():
            sock = _resolve_socket(node.inputs, inp_k)
            if sock is None:
                valid_in = [s.name for s in node.inputs]
                return {"error": f"Unknown input socket '{inp_k}' on node '{ntype}'. Valid inputs: {valid_in}"}
            sock.default_value = inp_v
        created_nodes[nid] = node

    for lspec in links:
        fn = created_nodes.get(lspec["from_node"]) or nt.nodes.get(lspec["from_node"])
        tn = created_nodes.get(lspec["to_node"]) or nt.nodes.get(lspec["to_node"])
        if not fn or not tn:
            return {"error": f"Link references missing node: {lspec}"}
        out_sock = _resolve_socket(fn.outputs, lspec["from_socket"])
        if out_sock is None:
            return {"error": f"Unknown output socket '{lspec['from_socket']}' on '{fn.bl_idname}'. Valid: {[s.name for s in fn.outputs]}"}
        in_sock = _resolve_socket(tn.inputs, lspec["to_socket"])
        if in_sock is None:
            return {"error": f"Unknown input socket '{lspec['to_socket']}' on '{tn.bl_idname}'. Valid: {[s.name for s in tn.inputs]}"}
        nt.links.new(out_sock, in_sock)

    return {
        "tree_type": ttype,
        "target_name": target_name,
        "attached_object": attached_to,
        "macro": macro,
        "nodes_created": len(created_nodes),
        "links_created": len(links),
    }
