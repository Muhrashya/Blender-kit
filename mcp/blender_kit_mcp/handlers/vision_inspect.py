"""
Standalone Scene Introspection, Multi-Angle & Frame-Strip Vision (`kit_look`),
and Lease-Gated Code Execution for blender-kit v4.4.
Works across Blender 4.x and 5.x in both GUI and --background headless sessions.
"""
import contextlib
import io
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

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
    engines = _engine_ids()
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
    radius = max(1e-4, max((p - center).length for p in pts))  # a ring fills the picture like a house does
    return center, radius


def _engine_ids() -> List[str]:
    """Render engines in this Blender. The enum on RenderSettings lists only EEVEE: Workbench is built in without
    being listed, and Cycles and add-on engines are Python classes registered at run time."""
    out = [i.identifier for i in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
    out += [c.bl_idname for c in bpy.types.RenderEngine.__subclasses__() if getattr(c, "bl_idname", None)]
    out.append("BLENDER_WORKBENCH")
    return list(dict.fromkeys(out))


def _can_denoise() -> bool:
    """Some builds (Linux distributions) come without the denoiser and stop with an error when it is on."""
    return bool(getattr(bpy.app.build_options, "openimagedenoise", True))


def _needs_eevee() -> bool:
    """Toon, cel and halftone materials use Shader to RGB, which Cycles renders black."""
    return any(n.bl_idname == "ShaderNodeShaderToRGB" for m in bpy.data.materials if m.users and m.node_tree
               for n in m.node_tree.nodes)


def _pick_render_engine(shading: str) -> str:
    have = _engine_ids()
    eevee = next((e for e in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT") if e in have), None)
    if shading in ("solid", "wireframe", "xray") and "BLENDER_WORKBENCH" in have:
        return "BLENDER_WORKBENCH"
    if shading == "rendered":  # what the final render will use
        now = bpy.context.scene.render.engine
        return now if now != "BLENDER_WORKBENCH" else (eevee or now)
    # no window: Cycles needs no graphics card, EEVEE may take minutes or fail there
    if bpy.app.background and "CYCLES" in have and not _needs_eevee():
        return "CYCLES"
    return eevee or have[0]


_LOOK_VIEWS = {
    "front": (0.0, -1.0, 0.15), "back": (0.0, 1.0, 0.15), "right": (1.0, 0.0, 0.15), "left": (-1.0, 0.0, 0.15),
    "top": (0.0, -0.1, 1.0), "bottom": (0.0, -0.1, -1.0), "three_quarter": (0.75, -0.85, 0.45),
    "back_three_quarter": (-0.75, 0.85, 0.45),
}
_LOOK_SHADING = ("material", "rendered", "solid", "wireframe", "xray")
_LOOK_NOT_SUBJECT = ("FOG_", "SKY_", "ENV_", "GRD_", "SEA_", "SCT_", "REF_", "CUT_", "FX_")  # set, helpers and weather


def _only_air(ob) -> bool:
    """Fog and smoke are a volume in a box: the quick engine would draw the box."""
    outs = [next((n for n in s.material.node_tree.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output), None)
            for s in getattr(ob, "material_slots", []) if s.material and s.material.node_tree]
    return bool(outs) and all(o and o.inputs["Volume"].is_linked and not o.inputs["Surface"].is_linked for o in outs)


def _look_wires(objs, radius: float, made: List[Any]) -> Optional[str]:
    """Temporary dark wires on top of every mesh, SubD switched off, so the edge flow of the cage shows."""
    note = None
    for o in objs:
        if o.type != "MESH":
            continue
        if len(o.data.edges) > 120000:
            note = "meshes over 120,000 edges are drawn without wires"
            continue
        c = o.copy()
        c.data = o.data.copy()
        c.name = f"_KIT_WIRE_{o.name}"
        bpy.context.scene.collection.objects.link(c)
        c.matrix_world = o.matrix_world.copy()
        for m in c.modifiers:
            if m.type in ("SUBSURF", "MULTIRES"):
                m.show_render = m.show_viewport = False
                note = "SubD is off in this picture: it shows the cage"
        n = max(1, len(o.data.edges))
        co = [v.co for v in o.data.vertices]
        step = max(1, n // 200)
        mean = sum((co[e.vertices[0]] - co[e.vertices[1]]).length for e in list(o.data.edges)[::step]) / len(range(0, n, step))
        s = max(1e-9, max(abs(v) for v in o.matrix_world.to_scale()))
        w = c.modifiers.new("_KIT_WIRE", "WIREFRAME")
        w.thickness = max(1e-6, min(0.010 * radius / s, 0.16 * mean))
        w.use_replace, w.use_even_offset, w.offset = True, False, 0.0
        c.color = (0.02, 0.03, 0.05, 1.0)
        made.append(c)
    return note


def _look_bones(made: List[Any]) -> int:
    """Temporary sticks for every deform bone: a render never shows bones, and an x-ray view needs them."""
    import bmesh
    n = 0
    for arm in [o for o in bpy.context.scene.objects if o.type == "ARMATURE" and o.visible_get()]:
        me = bpy.data.meshes.new("_KIT_BONES")
        bm = bmesh.new()
        for pb in arm.pose.bones:
            h, t = pb.head, pb.tail
            v = t - h
            if v.length < 1e-6:
                continue
            r = v.length * 0.07
            q = v.to_track_quat("Z", "Y")
            ring = [bm.verts.new(h + q @ Vector((r * math.cos(a), r * math.sin(a), v.length * 0.12))) for a in (0, math.pi / 2, math.pi, 1.5 * math.pi)]
            a, b = bm.verts.new(h), bm.verts.new(t)
            for i in range(4):
                bm.faces.new((ring[i], ring[(i + 1) % 4], b))
                bm.faces.new((ring[(i + 1) % 4], ring[i], a))
            n += 1
        bm.to_mesh(me)
        bm.free()
        ob = bpy.data.objects.new("_KIT_BONES", me)
        ob.color = (1.0, 0.45, 0.05, 1.0)
        bpy.context.scene.collection.objects.link(ob)
        ob.matrix_world = arm.matrix_world.copy()
        made.append(ob)
    return n


def _look_stats(path: str) -> Tuple[Optional[Any], Dict[str, Any]]:
    """Pixels (row 0 = top) and how bright the picture is, so a black or blown-out shot is caught without eyes."""
    try:
        import numpy as np
        img = bpy.data.images.load(path, check_existing=False)
        w, h = img.size
        px = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        bpy.data.images.remove(img)
    except Exception:
        return None, {}
    px = px.reshape(h, w, 4)[::-1]
    lum = px[..., 0] * 0.2126 + px[..., 1] * 0.7152 + px[..., 2] * 0.0722
    st: Dict[str, Any] = {"mean": round(float(lum.mean()), 3), "dark_pct": round(100.0 * float((lum < 0.02).mean()), 1),
                          "clipped_pct": round(100.0 * float((lum > 0.985).mean()), 1)}
    if st["mean"] < 0.02:
        st["warning"] = "almost black: no light reaches this view, or something covers the camera"
    elif st["mean"] > 0.97:
        st["warning"] = "almost white: lower the light or the exposure"
    elif float(lum.std()) < 0.004:
        st["warning"] = "one flat colour: the camera may look at nothing or stand inside an object"
    return px, st


def _look_sheet(tiles: List[Any], path: Path) -> Optional[str]:
    """All pictures side by side in one file, so one glance is enough."""
    try:
        import numpy as np
    except ImportError:
        return None
    tiles = [t for t in tiles if t is not None]
    if len(tiles) < 2:
        return None
    cols = min(len(tiles), 4)
    rows = (len(tiles) + cols - 1) // cols
    h, w = max(t.shape[0] for t in tiles), max(t.shape[1] for t in tiles)
    gap = 6
    sheet = np.ones((rows * (h + gap) - gap, cols * (w + gap) - gap, 4), dtype=np.float32)
    for i, t in enumerate(tiles):
        y, x = (i // cols) * (h + gap), (i % cols) * (w + gap)
        sheet[y: y + t.shape[0], x: x + t.shape[1]] = t
    img = bpy.data.images.new("_KIT_SHEET", width=sheet.shape[1], height=sheet.shape[0], alpha=True)
    try:
        img.pixels.foreach_set(np.ascontiguousarray(sheet[::-1]).ravel())
        img.filepath_raw, img.file_format = str(path), "PNG"
        img.save()
    finally:
        bpy.data.images.remove(img)
    return str(path)


def kit_look(
    mode: str = "angles",
    target: Optional[List[str]] = None,
    views: Optional[List[str]] = None,
    shading: str = "material",
    frame_count: int = 4,
    resolution: int = 384,
    asset_name: str = "Scene",
    camera: Optional[str] = None,
    frames: Optional[List[int]] = None,
) -> Dict[str, Any]:
    """Pictures for checking the work.

    mode "angles": views around the target, or through cameras (views may hold camera names, and "camera" for the
    active one). "frames": one view over time (camera= to look through a shot). "shots": a storyboard, frame_count
    pictures of every shot camera on the timeline. shading: material (quick, lit), rendered (the scene's own
    engine), solid, wireframe (edge flow), xray (bones show through)."""
    mode = str(mode or "angles").lower()
    shading = str(shading or "material").lower()
    if mode not in ("angles", "frames", "shots"):
        return {"error": f"mode must be angles, frames or shots, not '{mode}'"}
    if shading not in _LOOK_SHADING:
        return {"error": f"shading must be one of {list(_LOOK_SHADING)}, not '{shading}'"}
    sc = bpy.context.scene
    missing = [n for n in (target or []) if n not in bpy.data.objects]
    if missing:
        return {"error": f"target objects not found: {missing}"}

    def camera_named(n: str):
        if n.lower() == "camera":
            return sc.camera
        ob = bpy.data.objects.get(n)
        return ob if ob is not None and ob.type == "CAMERA" else None

    # work out every picture first, so a wrong name fails before anything renders
    jobs: List[Dict[str, Any]] = []
    if mode == "shots":
        marks = sorted((m.frame, m.camera) for m in sc.timeline_markers if m.camera is not None) if any(
            m.camera for m in sc.timeline_markers) else []
        if not marks:
            return {"error": "no shots: make them with camera_shot, which puts a camera marker on the timeline"}
        for i, (f0, cam) in enumerate(marks):
            f1 = (marks[i + 1][0] - 1) if i + 1 < len(marks) else max(f0, sc.frame_end)
            n = 1 if frame_count == 4 else max(1, int(frame_count))
            for k in range(n):
                f = (f0 + f1) // 2 if n == 1 else round(f0 + (f1 - f0) * k / (n - 1))
                jobs.append({"cam": cam, "frame": int(f), "label": f"{cam.name}_f{int(f):04d}"})
    elif mode == "frames":
        cam = camera_named(camera) if camera else None
        if camera and cam is None:
            return {"error": f"camera '{camera}' not found"}
        f0, f1 = sc.frame_start, max(sc.frame_start + 1, sc.frame_end)
        cnt = max(2, int(frame_count))
        for f in (frames or [int(round(f0 + (f1 - f0) * i / (cnt - 1))) for i in range(cnt)]):
            jobs.append({"cam": cam, "active": str(camera or "").lower() == "camera", "dir": _LOOK_VIEWS["three_quarter"],
                         "frame": int(f), "label": f"f{int(f):04d}"})
    else:
        for v in ([camera] if camera and not views else views or ["front", "three_quarter"]):
            if str(v).lower() in _LOOK_VIEWS:
                jobs.append({"cam": None, "dir": _LOOK_VIEWS[str(v).lower()], "label": str(v).lower()})
                continue
            cam = camera_named(str(v))
            if cam is None:
                cams = [o.name for o in sc.objects if o.type == "CAMERA"]
                return {"error": f"unknown view '{v}'", "views": list(_LOOK_VIEWS) + ["camera"], "cameras": cams}
            jobs.append({"cam": cam, "label": cam.name})

    if target:
        objs = [bpy.data.objects[n] for n in target]
    else:
        solid = [o for o in sc.objects if o.type in ("MESH", "ARMATURE", "CURVE", "CURVES", "FONT") and o.visible_get()]
        objs = [o for o in solid if not o.name.startswith(_LOOK_NOT_SUBJECT)] or solid
    center, radius = _compute_bounds(objs)
    if mode == "frames" and any(j["cam"] is None and not j["active"] for j in jobs):  # keep the whole way in the picture
        now, balls = sc.frame_current, []
        for j in jobs:
            sc.frame_set(j["frame"])
            balls.append(_compute_bounds(objs))
        sc.frame_set(now)
        lo = Vector([min(c[i] - s for c, s in balls) for i in range(3)])
        hi = Vector([max(c[i] + s for c, s in balls) for i in range(3)])
        center = (lo + hi) / 2
        radius = max((c - center).length + s for c, s in balls)
    dist = radius * 2.8
    screens_dir = Path(resolve_session_dir(asset_name)) / "screens"
    screens_dir.mkdir(parents=True, exist_ok=True)

    r = sc.render
    keep = {k: getattr(r, k) for k in ("engine", "resolution_x", "resolution_y", "resolution_percentage", "filepath", "film_transparent")}
    img_set = r.image_settings
    keep_media = getattr(img_set, "media_type", None)
    keep_fmt = img_set.file_format
    prev_cam, prev_frame = sc.camera, sc.frame_current
    marks_on = [(m, m.camera) for m in sc.timeline_markers if m.camera is not None]
    cyc = getattr(sc, "cycles", None)
    keep_cyc = {k: getattr(cyc, k) for k in ("samples", "device", "use_denoising") if cyc is not None and hasattr(cyc, k)}
    shade = sc.display.shading
    keep_shade = {k: getattr(shade, k) for k in ("type", "light", "color_type", "show_xray", "xray_alpha", "show_cavity") if hasattr(shade, k)}
    ev = getattr(sc, "eevee", None)
    keep_ev = {k: getattr(ev, k) for k in ("taa_render_samples",) if ev is not None and hasattr(ev, k)}
    aspect = max(1, r.resolution_x) / max(1, r.resolution_y)
    side = max(128, int(resolution))

    cam_data = bpy.data.cameras.new("_KIT_LOOK_CAM")
    cam_data.lens = 50.0
    cam_data.clip_start, cam_data.clip_end = max(1e-4, dist * 0.005), dist * 20.0 + 100.0
    cam_obj = bpy.data.objects.new("_KIT_LOOK_CAM", cam_data)
    sc.collection.objects.link(cam_obj)
    temps: List[Any] = []
    notes: List[str] = []
    hidden: List[Any] = []
    recolored: List[Any] = []
    captured: List[Dict[str, Any]] = []
    tiles: List[Any] = []
    engine_use = _pick_render_engine(shading)
    workbench = engine_use == "BLENDER_WORKBENCH"
    try:
        if not workbench and not any(o.type == "LIGHT" and o.visible_get() for o in sc.objects):
            ld = bpy.data.lights.new("_KIT_LOOK_SUN", type="SUN")
            ld.energy = 2.5
            sun = bpy.data.objects.new("_KIT_LOOK_SUN", ld)
            at = center + Vector((dist, -dist, dist * 1.4))
            sun.location, sun.rotation_euler = at, (center - at).to_track_quat("-Z", "Y").to_euler()
            sc.collection.objects.link(sun)
            temps.append(sun)
            notes.append("the scene has no light: a temporary sun lit this picture")
        r.engine = engine_use
        if engine_use == "CYCLES" and cyc is not None:
            if shading != "rendered" or bpy.app.background:
                cyc.device = "CPU"
            cyc.samples = min(cyc.samples, 48) if shading == "rendered" else 8
            cyc.use_denoising = _can_denoise()
        elif shading == "rendered" and "taa_render_samples" in keep_ev:
            ev.taa_render_samples = min(ev.taa_render_samples, 32)
        elif "taa_render_samples" in keep_ev:
            ev.taa_render_samples = 16
        if workbench:
            shade.light = "STUDIO"
            meshes = [o for o in objs if o.type == "MESH"]
            if shading == "wireframe":
                shade.color_type = "OBJECT"
                for o in meshes:
                    recolored.append((o, tuple(o.color)))
                    o.color = (0.72, 0.74, 0.77, 1.0)
                    for m in o.modifiers:
                        if m.type in ("SUBSURF", "MULTIRES") and m.show_render:
                            m.show_render = False
                            hidden.append(m)
                n = _look_wires(meshes, radius, temps)
                if n:
                    notes.append(n)
            elif shading == "xray":
                shade.color_type = "OBJECT"
                shade.show_xray, shade.xray_alpha = True, 0.35
                for o in meshes:
                    recolored.append((o, tuple(o.color)))
                    o.color = (0.55, 0.62, 0.72, 1.0)
                if not _look_bones(temps):
                    notes.append("no armature in the scene: only the mesh is see-through")
            else:
                shade.color_type = "SINGLE"
                shade.show_cavity = True
        r.resolution_percentage = 100
        if keep_media is not None:
            img_set.media_type = "IMAGE"
        img_set.file_format = "PNG"
        if shading != "rendered":  # fog hides what a checking picture is for
            for o in sc.objects:
                if (o.name.startswith("FOG_") or workbench and _only_air(o)) and not o.hide_render:
                    o.hide_render = True
                    hidden.append(o)
        for job in jobs:  # "the active camera" is the one of the shot at that frame
            if job.get("active"):
                before = [c for m, c in sorted(marks_on, key=lambda x: x[0].frame) if m.frame <= job["frame"]]
                job["cam"] = before[-1] if before else prev_cam
        for m, _ in marks_on:  # a camera marker would switch this picture back to the shot
            m.camera = None
        for job in jobs:
            if "frame" in job:
                sc.frame_set(job["frame"])
                if shading == "xray" and temps:  # bones move, so draw them again
                    for t in [t for t in temps if t.name.startswith("_KIT_BONES")]:
                        temps.remove(t)
                        me = t.data
                        bpy.data.objects.remove(t, do_unlink=True)
                        bpy.data.meshes.remove(me)
                    _look_bones(temps)
            cam = job["cam"]
            if cam is not None:
                sc.camera = cam
                r.resolution_x, r.resolution_y = (side, max(16, round(side / aspect))) if aspect >= 1 else (max(16, round(side * aspect)), side)
            else:
                d = Vector(job["dir"]).normalized()
                cam_obj.location = center + d * dist
                cam_obj.rotation_euler = (center - cam_obj.location).to_track_quat("-Z", "Y").to_euler()
                sc.camera = cam_obj
                r.resolution_x = r.resolution_y = side
            path = screens_dir / f"look_{mode}_{shading}_{job['label']}.png"
            r.filepath = str(path)
            try:
                bpy.ops.render.render(write_still=True)
            except RuntimeError as exc:
                if cyc is None or "enois" not in str(exc):
                    raise
                cyc.use_denoising = False
                bpy.ops.render.render(write_still=True)
            px, st = _look_stats(str(path)) if path.exists() else (None, {"warning": "no file was written"})
            tiles.append(px)
            row = {"label": job["label"], "path": str(path), "bytes": path.stat().st_size if path.exists() else 0, "brightness": st}
            if "frame" in job:
                row["frame"] = job["frame"]
            captured.append(row)
        sheet = _look_sheet(tiles, screens_dir / f"look_{mode}_{shading}_sheet.png")
    finally:
        for o, col in recolored:
            o.color = col
        for m in hidden:
            if hasattr(m, "show_render"):
                m.show_render = True
            else:
                m.hide_render = False
        for m, c in marks_on:
            m.camera = c
        for t in temps:
            data = t.data
            store = bpy.data.lights if t.type == "LIGHT" else bpy.data.meshes
            bpy.data.objects.remove(t, do_unlink=True)
            store.remove(data)
        bpy.data.objects.remove(cam_obj, do_unlink=True)
        bpy.data.cameras.remove(cam_data)
        for k, v in keep.items():
            setattr(r, k, v)
        if keep_media is not None:
            img_set.media_type = keep_media
        img_set.file_format = keep_fmt
        for holder, vals in ((cyc, keep_cyc), (shade, keep_shade), (ev, keep_ev)):
            for k, v in vals.items():
                setattr(holder, k, v)
        sc.frame_set(prev_frame)
        sc.camera = prev_cam

    out = {
        "mode": mode, "shading": shading, "engine_used": engine_use, "images": captured,
        "pass": bool(captured) and all(c["bytes"] > 0 for c in captured),
    }
    if sheet:
        out["sheet"] = sheet
    if notes:
        out["notes"] = notes
    return out


def kit_execute_code(code: str) -> Dict[str, Any]:
    buf = io.StringIO()
    ns: Dict[str, Any] = {"bpy": bpy}
    with contextlib.redirect_stdout(buf):
        exec(code, ns)  # noqa: S102
    return {"executed": True, "stdout": buf.getvalue()}
