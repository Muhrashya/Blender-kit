"""
Standalone Scene Introspection, Multi-Angle & Frame-Strip Vision (`kit_look`),
and Lease-Gated Code Execution for blender-kit v4.3.
Works across Blender 4.x and 5.x in both GUI and --background headless sessions.
"""
import contextlib
import io
import math
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    import bpy
    from mathutils import Vector
except ImportError:
    bpy = None
    Vector = None

try:
    from .session_store import resolve_session_dir, _DATABLOCK_LEASES, _SWARM_BOARD
except ImportError:
    from session_store import resolve_session_dir, _DATABLOCK_LEASES, _SWARM_BOARD


def _eval_tri_count(obj) -> int:
    try:
        dg = bpy.context.evaluated_depsgraph_get()
        ev = obj.evaluated_get(dg)
        me = ev.to_mesh()
        me.calc_loop_triangles()
        n = len(me.loop_triangles)
        ev.to_mesh_clear()
        return n
    except Exception:
        return sum(max(0, len(p.vertices) - 2) for p in obj.data.polygons) if obj.type == "MESH" else 0


def kit_get_scene_info() -> Dict[str, Any]:
    sc = bpy.context.scene
    engines = [i.identifier for i in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
    objs_out = []
    for o in bpy.data.objects:
        row: Dict[str, Any] = {
            "name": o.name,
            "type": o.type,
            "parent": o.parent.name if o.parent else None,
            "location": [round(v, 4) for v in o.location],
            "dims_m": [round(v, 4) for v in o.dimensions],
            "scale": [round(v, 4) for v in o.scale],
            "modifiers": [m.type for m in o.modifiers],
        }
        if o.type == "MESH":
            row["tris_evaluated"] = _eval_tri_count(o)
            row["materials"] = [s.material.name if s.material else None for s in o.material_slots]
            row["uv_layers"] = [u.name for u in o.data.uv_layers]
        elif o.type == "ARMATURE":
            row["bones"] = len(o.data.bones)
        objs_out.append(row)

    return {
        "blender_version": bpy.app.version_string,
        "file_path": bpy.data.filepath or "UNSAVED",
        "file_dirty": bpy.data.is_dirty,
        "scene": sc.name,
        "unit_system": sc.unit_settings.system,
        "unit_scale": sc.unit_settings.scale_length,
        "fps": sc.render.fps,
        "frame_range": [sc.frame_start, sc.frame_end],
        "render_engine": sc.render.engine,
        "render_engine_choices": engines,
        "collections": [c.name for c in bpy.data.collections],
        "objects": objs_out,
        "actions": [{"name": a.name, "frame_range": list(a.frame_range)} for a in bpy.data.actions],
        "images": [i.name for i in bpy.data.images],
        "active_leases": {k: v["prefixes"] for k, v in _DATABLOCK_LEASES.items()},
        "enforce_tokens": bool(_SWARM_BOARD.get("enforce_tokens")),
    }


def kit_get_object_info(obj_name: str) -> Dict[str, Any]:
    obj = bpy.data.objects.get(obj_name)
    if not obj:
        return {"error": f"Object '{obj_name}' not found"}

    bbox = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    xs, ys, zs = [v.x for v in bbox], [v.y for v in bbox], [v.z for v in bbox]
    info: Dict[str, Any] = {
        "name": obj.name,
        "type": obj.type,
        "parent": obj.parent.name if obj.parent else None,
        "collections": [c.name for c in obj.users_collection],
        "location": [round(v, 4) for v in obj.location],
        "rotation_deg": [round(math.degrees(v), 2) for v in obj.rotation_euler],
        "scale": [round(v, 4) for v in obj.scale],
        "dimensions_m": [round(v, 4) for v in obj.dimensions],
        "bbox_min": [round(min(xs), 4), round(min(ys), 4), round(min(zs), 4)],
        "bbox_max": [round(max(xs), 4), round(max(ys), 4), round(max(zs), 4)],
        "modifiers": [{"name": m.name, "type": m.type, "show_viewport": m.show_viewport} for m in obj.modifiers],
        "vertex_groups": [g.name for g in obj.vertex_groups],
    }
    if obj.type == "MESH":
        me = obj.data
        info.update({
            "verts": len(me.vertices),
            "edges": len(me.edges),
            "faces": len(me.polygons),
            "quads": sum(1 for p in me.polygons if len(p.vertices) == 4),
            "tris_faces": sum(1 for p in me.polygons if len(p.vertices) == 3),
            "ngons": sum(1 for p in me.polygons if len(p.vertices) > 4),
            "tris_evaluated": _eval_tri_count(obj),
            "uv_layers": [u.name for u in me.uv_layers],
            "materials": [s.material.name if s.material else None for s in obj.material_slots],
        })
    elif obj.type == "ARMATURE":
        info["bones"] = [
            {"name": b.name, "parent": b.parent.name if b.parent else None, "use_deform": b.use_deform}
            for b in obj.data.bones
        ]
    return info


def _compute_bounds(targets: List[Any]):
    pts = []
    for o in targets:
        for c in o.bound_box:
            pts.append(o.matrix_world @ Vector(c))
    if not pts:
        return Vector((0.0, 0.0, 0.5)), 1.0
    xs, ys, zs = [p.x for p in pts], [p.y for p in pts], [p.z for p in pts]
    center = Vector((0.5 * (min(xs) + max(xs)), 0.5 * (min(ys) + max(ys)), 0.5 * (min(zs) + max(zs))))
    radius = max(0.25, max((p - center).length for p in pts))
    return center, radius


def _pick_render_engine(shading: str) -> str:
    available = {i.identifier for i in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items}
    if bpy.app.background or shading == "rendered":
        if "CYCLES" in available:
            return "CYCLES"
    for cand in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT", "BLENDER_WORKBENCH", "CYCLES"):
        if cand in available:
            return cand
    return next(iter(available), "CYCLES")


def kit_look(
    mode: str = "angles",
    target: Optional[List[str]] = None,
    views: Optional[List[str]] = None,
    shading: str = "material",
    frame_count: int = 4,
    resolution: int = 384,
    asset_name: str = "Scene",
) -> Dict[str, Any]:
    if target:
        objs = [bpy.data.objects[n] for n in target if n in bpy.data.objects]
    else:
        objs = [o for o in bpy.context.scene.objects if o.type in ("MESH", "ARMATURE") and o.visible_get()]

    center, radius = _compute_bounds(objs)
    dist = radius * 2.8

    view_dirs = {
        "front": Vector((0.0, -1.0, 0.15)),
        "back": Vector((0.0, 1.0, 0.15)),
        "right": Vector((1.0, 0.0, 0.15)),
        "left": Vector((-1.0, 0.0, 0.15)),
        "top": Vector((0.0, -0.1, 1.0)),
        "three_quarter": Vector((0.75, -0.85, 0.45)),
    }

    sc = bpy.context.scene
    screens_dir = Path(resolve_session_dir(asset_name)) / "screens"
    screens_dir.mkdir(parents=True, exist_ok=True)

    prev_cam = sc.camera
    prev_engine = sc.render.engine
    prev_rx = sc.render.resolution_x
    prev_ry = sc.render.resolution_y
    prev_pct = sc.render.resolution_percentage
    prev_fp = sc.render.filepath
    prev_fmt = sc.render.image_settings.file_format
    prev_frame = sc.frame_current
    prev_samples = getattr(sc.cycles, "samples", 32) if hasattr(sc, "cycles") else 32
    prev_device = getattr(sc.cycles, "device", "CPU") if hasattr(sc, "cycles") else "CPU"

    cam_data = bpy.data.cameras.new("_KIT_LOOK_CAM")
    cam_data.lens = 50.0
    cam_obj = bpy.data.objects.new("_KIT_LOOK_CAM", cam_data)
    sc.collection.objects.link(cam_obj)

    tmp_light = None
    has_light = any(o.type == "LIGHT" for o in sc.objects)
    if not has_light:
        ldata = bpy.data.lights.new("_KIT_LOOK_SUN", type="SUN")
        ldata.energy = 2.5
        tmp_light = bpy.data.objects.new("_KIT_LOOK_SUN", ldata)
        tmp_light.location = center + Vector((dist, -dist, dist * 1.4))
        tmp_light.rotation_euler = (center - tmp_light.location).to_track_quat("-Z", "Y").to_euler()
        sc.collection.objects.link(tmp_light)

    captured: List[Dict[str, Any]] = []
    try:
        sc.camera = cam_obj
        engine_use = _pick_render_engine(shading)
        try:
            sc.render.engine = engine_use
        except Exception:
            if "CYCLES" in {i.identifier for i in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items}:
                sc.render.engine = "CYCLES"
        if sc.render.engine == "CYCLES" and hasattr(sc, "cycles"):
            sc.cycles.device = "CPU"
            sc.cycles.samples = 4 if shading != "rendered" else 16
        sc.render.resolution_x = max(128, int(resolution))
        sc.render.resolution_y = max(128, int(resolution))
        sc.render.resolution_percentage = 100
        sc.render.image_settings.file_format = "PNG"

        def _aim_and_render(direction: Vector, label: str):
            d = direction.normalized()
            cam_obj.location = center + d * dist
            cam_obj.rotation_euler = (center - cam_obj.location).to_track_quat("-Z", "Y").to_euler()
            out_path = screens_dir / f"look_{mode}_{label}.png"
            sc.render.filepath = str(out_path)
            bpy.ops.render.render(write_still=True)
            captured.append({
                "label": label,
                "path": str(out_path),
                "bytes": out_path.stat().st_size if out_path.exists() else 0,
            })

        if mode == "frames":
            f0, f1 = sc.frame_start, max(sc.frame_start + 1, sc.frame_end)
            cnt = max(2, int(frame_count))
            for i in range(cnt):
                f = int(round(f0 + (f1 - f0) * i / (cnt - 1)))
                sc.frame_set(f)
                _aim_and_render(view_dirs["three_quarter"], f"f{f:04d}")
        else:
            req_views = views or ["front", "three_quarter"]
            for vname in req_views:
                vec = view_dirs.get(vname.lower(), view_dirs["three_quarter"])
                _aim_and_render(vec, vname.lower())
    finally:
        sc.camera = prev_cam
        sc.render.engine = prev_engine
        sc.render.resolution_x = prev_rx
        sc.render.resolution_y = prev_ry
        sc.render.resolution_percentage = prev_pct
        sc.render.filepath = prev_fp
        sc.render.image_settings.file_format = prev_fmt
        sc.frame_set(prev_frame)
        if hasattr(sc, "cycles"):
            sc.cycles.samples = prev_samples
            sc.cycles.device = prev_device
        bpy.data.objects.remove(cam_obj, do_unlink=True)
        bpy.data.cameras.remove(cam_data)
        if tmp_light is not None:
            ld = tmp_light.data
            bpy.data.objects.remove(tmp_light, do_unlink=True)
            bpy.data.lights.remove(ld)

    return {
        "mode": mode,
        "shading": shading,
        "engine_used": engine_use,
        "images": captured,
        "pass": bool(captured) and all(c["bytes"] > 0 for c in captured),
    }


def kit_execute_code(code: str) -> Dict[str, Any]:
    buf = io.StringIO()
    ns: Dict[str, Any] = {"bpy": bpy}
    with contextlib.redirect_stdout(buf):
        exec(code, ns)  # noqa: S102
    return {"executed": True, "stdout": buf.getvalue()}
