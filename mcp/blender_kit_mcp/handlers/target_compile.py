"""
Dual-Target Compiler (game_realtime, film_cinematic, dual_cage), Double-Shell Stripper,
and Smart Quads-to-Triangles Optimizer for blender-kit v3.0.
Snapshots un-triangulated source quad control cages into .kit_cage_<obj_name> before
game_realtime optimization so cages can be non-destructively restored or re-compiled.
"""
import math
import os
import zlib
from array import array
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    import bpy
    import bmesh
    from mathutils import Vector
except ImportError:
    bpy = None
    bmesh = None
    Vector = None

try:
    from .session_store import TARGET_MODES, atomic_context_guard, mirror_state_to_blend, restore_state_from_blend, unknown_word
except ImportError:
    from session_store import TARGET_MODES, atomic_context_guard, mirror_state_to_blend, restore_state_from_blend, unknown_word


def kit_clean_and_strip_shells(
    obj_name: str,
    weld_dist: Optional[float] = None,
    strip_inner_shells: bool = True,
    shell_ray_dist: Optional[float] = None,
    flat_shade: Optional[bool] = None,
) -> Dict[str, Any]:
    """Weld, remove hidden inner skins, faces without area and loose points. Distances are a share of the object's
    size when not given; flat_shade None keeps the shading as it is."""
    obj = bpy.data.objects.get(obj_name)
    if not obj or obj.type != 'MESH':
        return {"error": f"Mesh object '{obj_name}' not found"}
    big, unit = _largest_side(obj), _units_per_metre(obj)
    weld_dist = min(0.0005 * unit, 0.0005 * big) if weld_dist is None else float(weld_dist) * unit
    shell_ray_dist = 0.015 * big if shell_ray_dist is None else float(shell_ray_dist) * unit

    mesh = obj.data
    orig_verts, orig_faces = len(mesh.vertices), len(mesh.polygons)

    bm = bmesh.new()
    bm.from_mesh(mesh)
    if weld_dist > 0:
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=float(weld_dist))
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    bm.normal_update()

    stripped_shells = 0
    if strip_inner_shells:
        from mathutils.bvhtree import BVHTree
        bvh = BVHTree.FromBMesh(bm, epsilon=1e-7 * big)
        visited = set()
        comps = []
        for f in bm.faces:
            if f.index in visited:
                continue
            comp = []
            q = [f]
            visited.add(f.index)
            while q:
                curr = q.pop()
                comp.append(curr)
                for e in curr.edges:
                    for nf in e.link_faces:
                        if nf.index not in visited:
                            visited.add(nf.index)
                            q.append(nf)
            comps.append(comp)

        del_faces = []
        for comp in comps:
            if len(comp) > 60 or len(comp) < 4:
                continue
            comp_indices = {f.index for f in comp}
            buried_count = 0
            for f in comp:
                no = f.normal
                if no.length < 1e-6:
                    continue
                origin = f.calc_center_median() + no * (0.0006 * big)
                loc, norm, idx, dist = bvh.ray_cast(origin, no, shell_ray_dist)
                if loc is not None and idx not in comp_indices:
                    buried_count += 1
            if buried_count >= len(comp) * 0.55:
                del_faces.extend(comp)
                stripped_shells += 1

        if del_faces:
            bmesh.ops.delete(bm, geom=del_faces, context='FACES')

    degen = [f for f in bm.faces if f.calc_area() < 1e-9 * big * big]
    if degen:
        bmesh.ops.delete(bm, geom=degen, context='FACES')

    loose_v = [v for v in bm.verts if not v.link_faces]
    if loose_v:
        bmesh.ops.delete(bm, geom=loose_v, context='VERTS')

    bm.to_mesh(mesh)
    bm.free()

    if "custom_normal" in mesh.attributes:
        mesh.attributes.remove(mesh.attributes["custom_normal"])

    if flat_shade is not None:
        for p in mesh.polygons:
            p.use_smooth = not bool(flat_shade)

    mesh.update()
    return {
        "object": obj.name,
        "orig_verts": orig_verts,
        "orig_faces": orig_faces,
        "verts": len(mesh.vertices),
        "faces": len(mesh.polygons),
        "stripped_inner_shells": stripped_shells,
    }


mesh_clean_and_strip_shells = kit_clean_and_strip_shells


def _largest_side(obj) -> float:
    """Largest side of the mesh in its own units, never zero."""
    return max(max(max(c[i] for c in obj.bound_box) - min(c[i] for c in obj.bound_box) for i in range(3)), 1e-9)


def _units_per_metre(obj) -> float:
    """Units of the mesh in one world metre (an object can still carry a scale)."""
    k = obj.matrix_world.to_scale()
    return 3.0 / max(1e-9, abs(k.x) + abs(k.y) + abs(k.z))


def _resolve_joint_positions(obj, joint_landmarks: Optional[List[List[float]]] = None) -> List[Any]:
    joint_positions = []
    if joint_landmarks:
        inv_obj = obj.matrix_world.inverted()
        for pt in joint_landmarks:
            joint_positions.append(inv_obj @ Vector((float(pt[0]), float(pt[1]), float(pt[2]))))
        return joint_positions

    arm = None
    if obj.parent and obj.parent.type == 'ARMATURE':
        arm = obj.parent
    else:
        for mod in obj.modifiers:
            if mod.type == 'ARMATURE' and getattr(mod, "object", None):
                arm = mod.object
                break

    if arm is not None:
        mat_to_obj = obj.matrix_world.inverted() @ arm.matrix_world
        for bone in arm.data.bones:
            if bone.parent:
                joint_positions.append(mat_to_obj @ bone.head_local)
    return joint_positions


def kit_optimize_quads_to_tris(
    obj_name: str,
    planar_angle_deg: float = 2.5,
    preserve_joint_quads: bool = True,
    joint_radius: Optional[float] = None,
    triangulate_static: bool = True,
    joint_landmarks: Optional[List[List[float]]] = None,
) -> Dict[str, Any]:
    """Merge flat areas and cut the rest into triangles; the quads round joints stay (joint_radius: metres,
    default a tenth of the object's largest side)."""
    obj = bpy.data.objects.get(obj_name)
    if not obj or obj.type != 'MESH':
        return {"error": f"Mesh object '{obj_name}' not found"}
    joint_radius = 0.1 * _largest_side(obj) if joint_radius is None else float(joint_radius) * _units_per_metre(obj)

    mesh = obj.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    joint_positions = _resolve_joint_positions(obj, joint_landmarks) if preserve_joint_quads else []

    def in_joint_zone(co):
        return any((co - jp).length <= joint_radius for jp in joint_positions)

    if planar_angle_deg > 0:
        rad_limit = math.radians(planar_angle_deg)
        dissolve_edges = []
        for e in bm.edges:
            if len(e.link_faces) == 2 and not e.seam and e.smooth:
                if in_joint_zone(e.verts[0].co) or in_joint_zone(e.verts[1].co):
                    continue
                if e.calc_face_angle(999.0) < rad_limit:
                    dissolve_edges.append(e)
        if dissolve_edges:
            bmesh.ops.dissolve_edges(bm, edges=dissolve_edges, use_verts=True, use_face_split=False)

    bm.faces.ensure_lookup_table()
    ngons = [f for f in bm.faces if len(f.verts) > 4]
    if ngons:
        bmesh.ops.triangulate(bm, faces=ngons, quad_method='BEAUTY', ngon_method='BEAUTY')

    if triangulate_static:
        bm.faces.ensure_lookup_table()
        static_quads = [
            f for f in bm.faces
            if len(f.verts) == 4 and not in_joint_zone(f.calc_center_median())
        ]
        if static_quads:
            bmesh.ops.triangulate(bm, faces=static_quads, quad_method='BEAUTY', ngon_method='BEAUTY')

    bm.to_mesh(mesh)
    bm.free()
    mesh.update()

    quads = sum(1 for p in mesh.polygons if len(p.vertices) == 4)
    tris = sum(1 for p in mesh.polygons if len(p.vertices) == 3)
    ngon_cnt = sum(1 for p in mesh.polygons if len(p.vertices) > 4)
    total_tris = sum(len(p.vertices) - 2 for p in mesh.polygons)

    return {
        "object": obj.name,
        "quads": quads,
        "tris": tris,
        "ngons": ngon_cnt,
        "total_triangles": total_tris,
    }


topo_optimize_quads_to_tris = kit_optimize_quads_to_tris


def _mesh_stamp(mesh) -> str:
    """Short fingerprint of a mesh's points and faces, to see whether somebody changed it."""
    co = array("f", [0.0]) * (len(mesh.vertices) * 3)
    mesh.vertices.foreach_get("co", co)
    return f"{len(mesh.vertices)}:{len(mesh.polygons)}:{zlib.crc32(co.tobytes())}"


def _backup_or_restore_quad_cage(obj, restore: bool = False, notes: Optional[List[str]] = None) -> str:
    """The quad mesh from before the first compile is kept, so a second compile starts from it and not from triangles.
    A mesh that was edited after the last compile is newer than that copy: then it becomes the kept one."""
    cage_name = f".kit_cage_{obj.name}"
    existing_cage = bpy.data.meshes.get(cage_name)
    if existing_cage is not None and obj.get("kit_compiled") != _mesh_stamp(obj.data):
        bpy.data.meshes.remove(existing_cage)
        existing_cage = None
        if notes is not None:
            notes.append(f"{obj.name} was edited since the last compile: this version is the new cage")
    if restore and existing_cage is not None:
        old_mesh = obj.data
        obj.data = existing_cage.copy()
        obj.data.name = f"{obj.name}_Mesh"
        if old_mesh.users == 0 and old_mesh != existing_cage:
            bpy.data.meshes.remove(old_mesh)
        return cage_name

    if existing_cage is None:
        backup = obj.data.copy()
        backup.name = cage_name
        backup.use_fake_user = True
    return cage_name


def kit_compile_target(
    obj_name: str,
    target_mode: str = "game_realtime",
    tri_budget: int = 0,
    subd_levels: int = 2,
    render_levels: int = 3,
    preserve_joint_quads: bool = True,
    joint_radius: Optional[float] = None,
    joint_landmarks: Optional[List[List[float]]] = None,
) -> Dict[str, Any]:
    obj = bpy.data.objects.get(obj_name)
    if not obj or obj.type != 'MESH':
        return {"error": f"Mesh object '{obj_name}' not found"}
    notes: List[str] = []

    if target_mode == "film_cinematic":
        _backup_or_restore_quad_cage(obj, restore=True, notes=notes)
        for p in obj.data.polygons:
            p.use_smooth = True

        # Add weight-driven holding-loop bevel + Catmull-Clark SUBSURF if not present
        bev = obj.modifiers.get("KIT_SUBD_BEVEL") or obj.modifiers.new(name="KIT_SUBD_BEVEL", type="BEVEL")
        bev.limit_method = 'WEIGHT'
        bev.segments = 2
        bev.profile = 1.0
        bev.use_clamp_overlap = True

        sub = obj.modifiers.get("KIT_SUBSURF") or obj.modifiers.new(name="KIT_SUBSURF", type="SUBSURF")
        sub.subdivision_type = 'CATMULL_CLARK'
        sub.levels = int(subd_levels)
        sub.render_levels = int(render_levels)
        sub.use_creases = True
        if hasattr(sub, "uv_smooth"):
            sub.uv_smooth = 'PRESERVE_BOUNDARIES'

        quads = sum(1 for p in obj.data.polygons if len(p.vertices) == 4)
        tris = sum(1 for p in obj.data.polygons if len(p.vertices) == 3)
        ngons = sum(1 for p in obj.data.polygons if len(p.vertices) > 4)
        obj["kit_compiled"] = _mesh_stamp(obj.data)
        return {
            "object": obj.name,
            **({"notes": notes} if notes else {}),
            "target_mode": "film_cinematic",
            "cage_quads": quads,
            "cage_tris": tris,
            "cage_ngons": ngons,
            "subd_levels": subd_levels,
            "pass": ngons == 0,
        }

    elif target_mode == "game_realtime":
        cage_name = _backup_or_restore_quad_cage(obj, restore=True, notes=notes)
        for m in list(obj.modifiers):  # only what the film version of this tool added; a bevel you made yourself stays
            if m.name in ("KIT_SUBD_BEVEL", "KIT_SUBSURF"):
                obj.modifiers.remove(m)

        clean_res = kit_clean_and_strip_shells(obj.name)
        opt_res = kit_optimize_quads_to_tris(
            obj.name,
            planar_angle_deg=2.5,
            preserve_joint_quads=preserve_joint_quads,
            joint_radius=joint_radius,
            triangulate_static=True,
            joint_landmarks=joint_landmarks,
        )
        total_tris = opt_res["total_triangles"]
        live = [m.name for m in obj.modifiers if m.type != "ARMATURE" and m.show_viewport]
        if live:  # they are in the exported file, so they count
            bpy.context.view_layer.update()
            ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
            total_tris = sum(len(p.vertices) - 2 for p in ev.data.polygons)
            notes.append(f"live modifiers {live} make {total_tris} triangles; mesh_modifier(action='apply_all') before UVs and baking")
        budget_ok = (tri_budget <= 0) or (total_tris <= tri_budget)
        obj["kit_compiled"] = _mesh_stamp(obj.data)
        return {
            "object": obj.name,
            **({"notes": notes} if notes else {}),
            "target_mode": "game_realtime",
            "backup_cage": cage_name,
            "stripped_inner_shells": clean_res["stripped_inner_shells"],
            "quads": opt_res["quads"],
            "tris": opt_res["tris"],
            "ngons": opt_res["ngons"],
            "total_triangles": total_tris,
            "tri_budget": tri_budget or None,
            "pass": opt_res["ngons"] == 0 and budget_ok,
        }

    elif target_mode == "dual_cage":
        base_stem = obj.name.removesuffix("_HP").removesuffix("_LP")
        hp_name = f"{base_stem}_HP"
        lp_name = f"{base_stem}_LP"

        def twin(name):
            """The _HP or _LP object, made again from the source mesh unless it was edited by hand since."""
            tw = bpy.data.objects.get(name)
            if tw is None:
                tw = bpy.data.objects.new(name, obj.data.copy())
                for c in obj.users_collection:
                    c.objects.link(tw)
            elif tw != obj:
                if tw.get("kit_compiled") != _mesh_stamp(tw.data):
                    notes.append(f"{name} was edited by hand: kept as it is, delete it to build it from {obj.name} again")
                    return tw
                old = tw.data
                tw.data = obj.data.copy()
                if old.users == 0:
                    bpy.data.meshes.remove(old)
            tw.data.name = f"{name}_Mesh"
            tw.matrix_world = obj.matrix_world.copy()
            return tw

        hp_obj, lp_obj = twin(hp_name), twin(lp_name)
        hp_res = kit_compile_target(hp_obj.name, target_mode="film_cinematic", subd_levels=subd_levels, render_levels=render_levels)
        lp_res = kit_compile_target(
            lp_obj.name,
            target_mode="game_realtime",
            tri_budget=tri_budget,
            preserve_joint_quads=preserve_joint_quads,
            joint_radius=joint_radius,
            joint_landmarks=joint_landmarks,
        )
        return {
            **({"notes": notes} if notes else {}),
            "target_mode": "dual_cage",
            "hp": hp_res,
            "lp": lp_res,
            "pass": hp_res.get("pass", False) and lp_res.get("pass", False),
        }

    return unknown_word("target_mode", target_mode, TARGET_MODES)


def _first_operator(*paths: str):
    """The first operator of these that exists in this Blender (bpy.ops hands out a wrapper for any name)."""
    for path in paths:
        mod, name = path.split(".")
        op = getattr(getattr(bpy.ops, mod, None), name, None)
        try:
            op.get_rna_type()
            return op
        except Exception:
            continue
    return None


def kit_export_asset(
    objects: List[str],
    asset_name: str = "Asset",
    fmt: str = "GLB",
    output_path: Optional[str] = None,
    options: Optional[Dict[str, Any]] = None,
    require_ship: bool = True,
) -> Dict[str, Any]:
    if require_ship:
        state = restore_state_from_blend()
        if state.get("last_qa_verdict") != "SHIP":
            return {
                "error": "Export blocked: QA verdict is not SHIP. Run audit_run_isolated(audit_type='all') first.",
                "last_qa_verdict": state.get("last_qa_verdict"),
                "export_ok": False,
            }

    if not objects:
        return {"error": "No object names provided for export", "export_ok": False}

    missing = [n for n in objects if n not in bpy.data.objects]
    if missing:
        return {"error": f"Objects not found: {missing}", "export_ok": False}

    fmt_u = fmt.upper()
    op_map = {
        "GLB": (getattr(bpy.ops.export_scene, "gltf", None), ".glb", {"export_format": "GLB", "export_yup": True, "export_apply": True}),
        "GLTF": (getattr(bpy.ops.export_scene, "gltf", None), ".gltf", {"export_format": "GLTF_SEPARATE", "export_yup": True, "export_apply": True}),
        "FBX": (getattr(bpy.ops.export_scene, "fbx", None), ".fbx", {"apply_scale_options": "FBX_SCALE_ALL", "add_leaf_bones": False}),
        "USD": (getattr(bpy.ops.wm, "usd_export", None), ".usd", {"selected_objects_only": True}),
        "ALEMBIC": (getattr(bpy.ops.wm, "alembic_export", None), ".abc", {"selected": True}),
        "OBJ": (getattr(bpy.ops.wm, "obj_export", None), ".obj", {"apply_modifiers": True}),
        "STL": (_first_operator("wm.stl_export", "export_mesh.stl"), ".stl",
                {"apply_modifiers": True, "use_mesh_modifiers": True, "global_scale": 1000.0}),
        "PLY": (getattr(bpy.ops.wm, "ply_export", None), ".ply", {"apply_modifiers": True}),
    }
    if fmt_u not in op_map:
        return {"error": f"Unsupported export format '{fmt}'. Valid: {sorted(op_map.keys())}", "export_ok": False}

    op, ext, default_opts = op_map[fmt_u]
    if op is None:
        return {"error": f"Exporter operator for '{fmt_u}' is unavailable in this Blender build", "export_ok": False}

    if output_path:
        out_file = Path(bpy.path.abspath(output_path))
    else:
        out_file = Path.cwd() / "blender-out" / asset_name / "export" / f"{asset_name}{ext}"
    out_file.parent.mkdir(parents=True, exist_ok=True)

    try:
        props = {p.identifier for p in op.get_rna_type().properties}
    except Exception:  # bpy.ops hands out a wrapper for any name; only a real operator has an RNA type
        return {"error": f"Exporter operator for '{fmt_u}' is unavailable in this Blender build", "export_ok": False}
    merged_opts = dict(default_opts)
    # Applying modifiers on export drops every shape key (faces, baked cloth) without a word, so keep them off then.
    keyed = [n for n in objects if getattr(bpy.data.objects[n].data, "shape_keys", None)]
    notes = []
    if fmt_u == "STL" and "global_scale" not in (options or {}):
        notes.append("STL has no unit: written in millimetres, as 3D printing programs expect (options={'global_scale': 1} for metres)")
    apply_key = next((k for k in ("export_apply", "use_mesh_modifiers") if k in default_opts or k in props), None)
    if keyed and apply_key and apply_key not in (options or {}):
        merged_opts[apply_key] = False
        left = sorted({m.name for n in keyed for m in bpy.data.objects[n].modifiers if m.type != "ARMATURE" and m.show_viewport})
        notes.append(f"shape keys on {keyed[:6]}: modifiers were not applied, or the keys would be lost"
                     + (f"; not in the file: {left[:6]} (apply them before the keys are made)" if left else ""))
    merged_opts.update(options or {})
    merged_opts["filepath"] = str(out_file)
    if "use_selection" in props:
        merged_opts["use_selection"] = True
    elif "selected_objects_only" in props:
        merged_opts["selected_objects_only"] = True
    elif "selected" in props:
        merged_opts["selected"] = True
    elif "export_selected_objects" in props:
        merged_opts["export_selected_objects"] = True

    kept = {k: v for k, v in merged_opts.items() if k in props}
    dropped = sorted(set(merged_opts.keys()) - set(kept.keys()))

    objs = [bpy.data.objects[n] for n in objects]
    with atomic_context_guard(objs[0], mode="OBJECT", extra_selected=objs[1:]):
        op_res = op(**kept)

    ok = out_file.exists() and out_file.stat().st_size > 0
    size_bytes = out_file.stat().st_size if ok else 0
    if ok:
        mirror_state_to_blend({"last_export_path": str(out_file), "last_export_format": fmt_u, "last_export_bytes": size_bytes})

    return {
        "format": fmt_u,
        "operator_result": list(op_res),
        "file": str(out_file),
        "exists_nonempty": ok,
        "bytes": size_bytes,
        "options_used": {k: (list(v) if isinstance(v, set) else v) for k, v in kept.items()},
        "options_dropped_unsupported": dropped,
        "blender_version": bpy.app.version_string,
        "export_ok": ok,
        **({"notes": notes} if notes else {}),
    }
