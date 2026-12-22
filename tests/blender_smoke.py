"""Headless smoke test: calls every kit_* handler inside a real Blender.
Run:  blender --background --factory-startup --python tests/blender_smoke.py
Prints one PASS/FAIL line per call and SMOKE_SUMMARY at the end. Not collected by unittest.
"""
import os, sys, json, tempfile, traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "mcp", "blender_kit_mcp"))
os.environ.setdefault("LOCALAPPDATA", tempfile.mkdtemp(prefix="bk_smoke_"))

import bpy
import math
from mathutils import Vector
from handlers import NATIVE_HANDLER_MAP as H
from handlers import session_store

for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)

results = []

def run(label, fn, check=None, **kw):
    try:
        res = H[fn](**kw)
        ok = not (isinstance(res, dict) and res.get("error"))
        if ok and check:
            ok = bool(check(res))
        results.append((label, ok, res if not ok else ""))
        print(("PASS " if ok else "FAIL ") + label + ("" if ok else "  -> " + json.dumps(res, default=str)[:400]))
        return res
    except Exception as exc:
        results.append((label, False, repr(exc)))
        print("FAIL " + label + "  -> EXCEPTION " + repr(exc))
        traceback.print_exc(limit=3)
        return None

print("Blender", bpy.app.version_string)

# Session
run("session init", "kit_session_manage", action="init", asset_name="Smoke")
run("session get_state", "kit_session_manage", action="get_state", asset_name="Smoke")

# Primitives (every shape)
for shape in ["box", "cylinder", "cone", "pyramid", "sphere", "icosphere", "capsule", "torus",
              "blade_foil", "arch", "crystal_shard", "starburst_glint", "fang", "spike"]:
    run(f"primitive {shape}", "kit_create_primitive", name=f"SM_{shape}", shape=shape,
        check=lambda r, s=shape: f"SM_{s}" in bpy.data.objects)

# BMesh ops
for op, extra in [("bevel", {}), ("extrude", {"along_normal": 0.1, "selector": "top"}),
                  ("inset", {"selector": "top"}), ("subdivide_edges", {"selector": "all"}),
                  ("bisect", {}), ("taper_twist", {"taper_factor": 0.2, "twist_deg": 15}),
                  ("symmetrize", {})]:
    run(f"bmesh {op}", "kit_bmesh_edit", obj_name="SM_box", operation=op, **extra)
run("bmesh spin_lathe", "kit_bmesh_edit", obj_name="SM_cylinder", operation="spin_lathe",
    lathe_profile_pts=[[0.2, 0, 0], [0.3, 0, 0.5], [0.1, 0, 1.0]])

# SubD
run("primitive SM_Sub", "kit_create_primitive", name="SM_Sub", shape="box", target_mode="film_cinematic")
for act in ["add_holding_loops", "set_crease", "set_bevel_weight", "setup_subsurf"]:
    run(f"subd {act}", "kit_subd_and_loops", obj_name="SM_Sub", action=act)
run("subd grid_fill", "kit_subd_and_loops", obj_name="SM_cylinder", action="grid_fill", selector="boundary")

# v4.1: default holding loops are a percent of the adjacent edge, so a 10 cm and a 4.6 m cube match
import bmesh as _bmesh

def _cube(name, size):
    me = bpy.data.meshes.new(name); bm = _bmesh.new()
    _bmesh.ops.create_cube(bm, size=size); bm.to_mesh(me); bm.free()
    bpy.context.scene.collection.objects.link(bpy.data.objects.new(name, me))

def _loop_gap_pct(name, size):
    xs = sorted({round(v.co.x / size, 5) for v in bpy.data.objects[name].data.vertices})
    return round((xs[1] - xs[0]) * 100, 2)

for _size, _name in [(0.1, "SM_LoopSmall"), (4.6, "SM_LoopLarge")]:
    _cube(_name, _size)
    run(f"holding loops relative ({_size} m)", "kit_subd_and_loops", obj_name=_name, action="add_holding_loops",
        check=lambda r, n=_name, sz=_size: r.get("holding_loop_offset", {}).get("mode") == "percent_of_adjacent_edge"
        and _loop_gap_pct(n, sz) == 8.0)
_cube("SM_LoopMetres", 1.0)
run("holding loops explicit metres", "kit_subd_and_loops", obj_name="SM_LoopMetres", action="add_holding_loops",
    offset=0.05, check=lambda r: r.get("holding_loop_offset", {}).get("mode") == "metres"
    and _loop_gap_pct("SM_LoopMetres", 1.0) == 5.0)
_bad = H["kit_bmesh_edit"](obj_name="SM_LoopMetres", operation="bevel", offset_type="BOGUS")
_ok = isinstance(_bad, dict) and "offset_type" in str(_bad.get("error", ""))
results.append(("bmesh bevel rejects bad offset_type", _ok, "" if _ok else _bad))
print(("PASS " if _ok else "FAIL ") + "bmesh bevel rejects bad offset_type")

# Modifiers
run("modifier add BEVEL", "kit_modifier", obj_name="SM_sphere", action="add", mod_type="BEVEL")
run("modifier apply BEVEL", "kit_modifier", obj_name="SM_sphere", action="apply", mod_type="BEVEL",
    check=lambda r: not any(m.type == "BEVEL" for m in bpy.data.objects["SM_sphere"].modifiers))
run("modifier add+apply SHRINKWRAP", "kit_modifier", obj_name="SM_icosphere", action="add",
    mod_type="SHRINKWRAP", apply_now=True, settings={"target": "SM_sphere"})

run("curve tube", "kit_curve_tube", name="SM_Tube", points=[[0, 0, 0], [0, 1, 1], [0, 2, 0]],
    check=lambda r: "SM_Tube" in bpy.data.objects and bpy.data.objects["SM_Tube"].type == "MESH")
run("transform/assemble", "kit_transform_and_assemble", obj_name="SM_cone", set_origin="BOTTOM_CENTER")
run("join preserve mats+vgs A", "kit_create_primitive", name="SM_JoinA", shape="box", location=[0, 0, 0], bone_name="boneA")
run("join preserve mats+vgs B", "kit_create_primitive", name="SM_JoinB", shape="box", location=[2, 0, 0], bone_name="boneB")
run("mat JoinA", "kit_material_preset", obj_name="SM_JoinA", preset="metal_steel", material_name="MAT_JoinA")
run("mat JoinB", "kit_material_preset", obj_name="SM_JoinB", preset="gold_trim", material_name="MAT_JoinB")
run("join A+B", "kit_transform_and_assemble", obj_name="SM_JoinA", join_objects=["SM_JoinB"],
    check=lambda r: len(bpy.data.objects["SM_JoinA"].data.materials) == 2 and len(bpy.data.objects["SM_JoinA"].vertex_groups) == 2)

# Topology
run("clean shells", "kit_clean_and_strip_shells", obj_name="SM_torus")
run("quads->tris", "kit_optimize_quads_to_tris", obj_name="SM_capsule")
for mode in ["game_realtime", "film_cinematic", "dual_cage"]:
    run(f"primitive SM_T_{mode}", "kit_create_primitive", name=f"SM_T_{mode}", shape="box")
    run(f"compile {mode}", "kit_compile_target", obj_name=f"SM_T_{mode}", target_mode=mode)

# UV - every method
for m in ["auto_seams", "conformal", "smart_project", "cube_project", "cylinder_project",
          "sphere_project", "zero_bleed_facet_atlas"]:
    run(f"primitive SM_UV_{m}", "kit_create_primitive", name=f"SM_UV_{m}", shape="box")
    run(f"uv {m}", "kit_uv_unwrap", obj_name=f"SM_UV_{m}", method=m,
        check=lambda r: r.get("out_of_bounds_uvs", 1) == 0 and r.get("uv_area_sum", 0) > 0)
run("uv density scale", "kit_uv_unwrap", obj_name="SM_UV_auto_seams", scale_to_target_density=True,
    texture_size=1024, target_density_px_per_m=256,
    check=lambda r: abs(r["measured_texel_density_px_per_m"] - 256) < 1)

# Materials / nodes
for p in ["stylized_pbr", "metal_steel", "crystal_glow"]:
    run(f"material {p}", "kit_material_preset", obj_name="SM_box", preset=p)
run("gleam shader_sweep", "kit_add_gleam_effect", obj_name="SM_crystal_shard", mode="shader_sweep")
run("gleam starburst_mesh", "kit_add_gleam_effect", obj_name="SM_crystal_shard", mode="starburst_mesh")
for macro, tt, target in [("triplanar_pbr", "SHADER", "MAT_Tri"), ("edge_cavity_wear", "SHADER", "MAT_Wear"),
                          ("subd_micro_displacement", "SHADER", "MAT_Disp"),
                          ("gn_surface_scatter", "GEOMETRY", "GN_Arch_Scatter"),
                          ("gn_curve_profile_sweep", "GEOMETRY", "GN_Fang_Sweep"),
                          ("comp_cinematic_glare_grade", "COMPOSITOR", "Scene")]:
    extra = {"attach_object": "SM_arch"} if macro == "gn_surface_scatter" else ({"attach_object": "SM_fang"} if macro == "gn_curve_profile_sweep" else {})
    run(f"node macro {macro}", "kit_node_graph_build", tree_type=tt, target_name=target, macro=macro, **extra,
        check=lambda r, m=macro: r.get("nodes_created", 0) >= 3 and (not extra or r.get("attached_object") == extra["attach_object"]))

run("bake maps procedural", "kit_bake_maps", lp_obj_name="SM_UV_auto_seams", maps=["DIFFUSE"],
    texture_size=128, samples=4, asset_name="SmokeBake",
    check=lambda r: r.get("pass") is True and len(r.get("maps", [])) == 1 and r["maps"][0]["bytes"] > 0)

def _comp_ok(_r):
    sc = bpy.context.scene
    nt = getattr(sc, "compositing_node_group", None) or getattr(sc, "node_tree", None)
    g = nt.nodes.get("glare")
    gt = getattr(g, "glare_type", None) or g.inputs["Type"].default_value
    return len(nt.links) == 2 and str(gt).upper().replace(" ", "_") == "FOG_GLOW"
run("compositor graph wired + glare=FOG_GLOW", "kit_node_graph_build", tree_type="COMPOSITOR",
    target_name="Scene", macro="comp_cinematic_glare_grade", check=_comp_ok)
run("node custom shader", "kit_node_graph_build", tree_type="SHADER", target_name="MAT_Custom",
    nodes=[{"id": "n", "type": "ShaderNodeTexNoise"}, {"id": "b", "type": "ShaderNodeBsdfPrincipled"},
           {"id": "o", "type": "ShaderNodeOutputMaterial"}],
    links=[{"from_node": "n", "from_socket": "Color", "to_node": "b", "to_socket": "base_color"},
           {"from_node": "b", "from_socket": "BSDF", "to_node": "o", "to_socket": "Surface"}])

# Rig + anim
run("primitive SK_Arm", "kit_create_primitive", name="SK_Arm", shape="cylinder", size=[0.3, 0.3, 2.0], segments=8)
run("subdivide SK_Arm", "kit_bmesh_edit", obj_name="SK_Arm", operation="subdivide_edges", selector="vertical", segments=6)
bones = [{"name": "root", "head": [0, 0, 0], "tail": [0, 0, 0.7]},
         {"name": "mid", "head": [0, 0, 0.7], "tail": [0, 0, 1.4], "parent": "root", "use_connect": True},
         {"name": "tip", "head": [0, 0, 1.4], "tail": [0, 0, 2.0], "parent": "mid", "use_connect": True}]
for bm_mode in ["ENVELOPE_KDTREE", "RIGID_BONE", "AUTO_HEAT"]:
    run(f"rig {bm_mode}", "kit_rig_build_armature", armature_name=f"ARM_{bm_mode}", bones=bones,
        constraints=[{"bone": "tip", "type": "IK", "chain_count": 2}],
        bind_meshes=[{"mesh_name": "SK_Arm", "bind_mode": bm_mode}])
for mt in ["overlapping_wave", "floating_idle", "attack_anticipation"]:
    run(f"motion {mt}", "kit_pro_motion", armature_name="ARM_ENVELOPE_KDTREE",
        clip_name=f"AN_Arm_{mt}_loop" if mt != "attack_anticipation" else "AN_Arm_attack", motion_type=mt)

# Audits
for at in ["mesh", "topology", "uv", "visual_match", "anim", "naming", "all"]:
    run(f"audit {at}", "kit_audit_run_isolated", audit_type=at, target_objects=["SM_UV_auto_seams", "SK_Arm"],
        check=lambda r: "results" in r and r["results"])
run("audit rig", "kit_audit_run_isolated", audit_type="rig", target_objects=["SK_Arm"],
    armature_name="ARM_ENVELOPE_KDTREE")

# Export SHIP gate + actual GLB export
session_store.mirror_state_to_blend({"last_qa_verdict": "NO-SHIP"})
exp_blocked = H["kit_export_asset"](objects=["SM_UV_auto_seams"], asset_name="SmokeExp", fmt="GLB", require_ship=True)
ok_blk = bool(exp_blocked.get("error")) and not exp_blocked.get("export_ok")
results.append(("export blocked without SHIP", ok_blk, exp_blocked if not ok_blk else ""))
print(("PASS " if ok_blk else "FAIL ") + "export blocked without SHIP")

run("audit all SHIP", "kit_audit_run_isolated", audit_type="all", target_objects=["SM_UV_auto_seams"],
    asset_name="SmokeExp", check=lambda r: r.get("verdict") == "SHIP")
exp_out = os.path.join(tempfile.mkdtemp(), "SmokeExp.glb")
run("export GLB after SHIP", "kit_export_asset", objects=["SM_UV_auto_seams"], asset_name="SmokeExp",
    fmt="GLB", output_path=exp_out, require_ship=True,
    check=lambda r: r.get("export_ok") is True and r.get("bytes", 0) > 0)

# v4.0 Standalone Vision, Introspection, AI Extensions & Add-on UI Registration
run("scene_info", "kit_get_scene_info", check=lambda r: "blender_version" in r and len(r.get("objects", [])) > 5)
run("object_info", "kit_get_object_info", obj_name="SM_UV_auto_seams", check=lambda r: r.get("verts", 0) == 8)
run("look angles", "kit_look", mode="angles", target=["SM_UV_auto_seams"], views=["front", "three_quarter"],
    resolution=128, asset_name="SmokeLook", check=lambda r: r.get("pass") is True and len(r.get("images", [])) == 2)
run("look frames", "kit_look", mode="frames", target=["SK_Arm"], frame_count=2,
    resolution=128, asset_name="SmokeLook", check=lambda r: r.get("pass") is True and len(r.get("images", [])) == 2)
run("ai_status disabled by default", "kit_ai_status",
    check=lambda r: r["meshy"]["enabled"] is False and r["tripo"]["enabled"] is False)
run("ai_import local GLB + auto_clean", "kit_generate_3d_import", provider="meshy", model_url=exp_out,
    asset_name="AI_Imported", auto_clean=True,
    check=lambda r: len(r.get("imported_meshes", [])) >= 1 and r.get("auto_cleaned") is True)
run("execute_code escape hatch", "kit_execute_code", code="print('KIT_EXEC_OK')",
    check=lambda r: "KIT_EXEC_OK" in r.get("stdout", ""))

import addon as kit_addon
try:
    kit_addon.register()
    reg_ok = hasattr(bpy.types.Scene, "kit_meshy_enabled") and hasattr(bpy.types.Scene, "kit_gateway_mode")
    kit_addon.unregister()
    reg_ok = reg_ok and (not hasattr(bpy.types.Scene, "kit_meshy_enabled"))
except Exception as exc:
    reg_ok = False
    print("FAIL addon register/unregister ->", repr(exc))
results.append(("addon UI register/unregister", reg_ok, ""))
print(("PASS " if reg_ok else "FAIL ") + "addon UI register/unregister")

# v4.2 reference match: three synthetic orthographic pictures of a box car (body + cabin + wheels)
import numpy as _np

def _pic(path, w, h, m, anchor, rects, circles, alpha=True):
    """Draw world-space rectangles (u0, v0, u1, v1) and circles (u, v, r) into a w x h picture."""
    img = _np.zeros((h, w, 4), _np.float32) if alpha else _np.ones((h, w, 4), _np.float32)
    yy, xx = _np.mgrid[0:h, 0:w]
    u = (xx + 0.5 - anchor[0]) * m
    v = (anchor[1] - (yy + 0.5)) * m
    for u0, v0, u1, v1 in rects:
        img[(u >= u0) & (u <= u1) & (v >= v0) & (v <= v1)] = (0.2, 0.3, 0.7, 1.0)
    for cu, cv, r in circles:
        img[(u - cu) ** 2 + (v - cv) ** 2 <= r * r] = (0.05, 0.05, 0.05, 1.0)
    bi = bpy.data.images.new("smoke_pic", w, h, alpha=True)
    bi.colorspace_settings.name = 'Non-Color'
    bi.pixels.foreach_set(_np.ascontiguousarray(img[::-1]).ravel())
    bi.filepath_raw, bi.file_format = path, 'PNG'
    bi.save()
    bpy.data.images.remove(bi)

_pd = tempfile.mkdtemp(prefix="bk_ref_")
_m = 0.01
# side: front at image left (-Y), wheels at Y = -1.3 / +1.3, r = 0.3
_pic(os.path.join(_pd, "side.png"), 460, 180, _m, (230, 160),
     [(-2.0, 0.2, 2.0, 1.0), (-0.9, 1.0, 1.0, 1.4)], [(-1.3, 0.3, 0.3), (1.3, 0.3, 0.3)])
_pic(os.path.join(_pd, "front.png"), 240, 180, _m, (120, 160),
     [(-0.9, 0.2, 0.9, 1.0), (-0.7, 1.0, 0.7, 1.4), (-0.85, 0.0, -0.6, 0.6), (0.6, 0.0, 0.85, 0.6)], [], alpha=False)
_pic(os.path.join(_pd, "top.png"), 240, 460, _m, (120, 230), [(-0.9, -2.0, 0.9, 2.0)], [], alpha=False)
_lm = {"wheel_front": [230 - 130, 160 - 30], "wheel_rear": [230 + 130, 160 - 30], "tyre_radius": 30}
run("ref_measure SIDE (alpha)", "kit_ref_measure", asset_name="SmokeRef", view="SIDE",
    image_path=os.path.join(_pd, "side.png"), length_m=4.0, landmarks_px=_lm,
    check=lambda r: abs(r["m_per_px"] - 0.01) < 2e-4 and abs(r["landmarks"]["wheel_front"]["world"][1] + 1.3) < 0.02
    and abs(r["extent_m"]["height"] - 1.4) < 0.03)
run("ref_measure FRONT (background colour)", "kit_ref_measure", asset_name="SmokeRef", view="FRONT",
    image_path=os.path.join(_pd, "front.png"), check=lambda r: r["mask_source"] == "background_colour"
    and abs(r["extent_m"]["width"] - 1.8) < 0.03)
run("ref_measure TOP (polygon)", "kit_ref_measure", asset_name="SmokeRef", view="TOP",
    image_path=os.path.join(_pd, "top.png"), polygon_px=[[30, 30], [210, 30], [210, 430], [30, 430]],
    check=lambda r: r["mask_source"] == "polygon" and abs(r["extent_m"]["width"] - 1.8) < 0.03)
run("ref_setup", "kit_ref_setup", asset_name="SmokeRef",
    check=lambda r: len(r["views"]) == 3 and bpy.data.objects["CAM_Ref_Side"].data.type == 'ORTHO'
    and bpy.data.objects["REF_Side"].empty_display_type == 'IMAGE')
_arches = [{"center": [0, -1.3, 0.3], "radius": 0.33}, {"center": [0, 1.3, 0.3], "radius": 0.33}]
_hull = run("mesh_from_silhouettes + wheels", "kit_mesh_from_silhouettes", asset_name="SmokeRef", cutouts=_arches,
            wheels=[{"y": -1.3, "z": 0.3, "radius": 0.3, "width": 0.25, "track": 1.45},
                    {"y": 1.3, "z": 0.3, "radius": 0.3, "width": 0.25, "track": 1.45}],
            check=lambda r: len(r["round_parts"]) == 4 and abs(r["dimensions_m"][1] - 4.0) < 0.05)
_parts = ([_hull["object"]] + _hull["round_parts"]) if _hull else []
run("render_mask_compare blockout passes gates", "kit_render_mask_compare", asset_name="SmokeRef", objects=_parts,
    check=lambda r: r["pass"] and min(v["iou"] for v in r["views"].values()) > 0.95)
run("mesh_from_silhouettes arch-free", "kit_mesh_from_silhouettes", asset_name="SmokeRef", name="SM_SmokeRef_Full",
    cutouts=_arches, fill_cutouts=True)
_loft = run("mesh_loft_sections fit + arches", "kit_loft_sections", name="SM_SmokeRef_Body", source_obj="SM_SmokeRef_Full",
            stations=24, ring_points=16, cutouts=_arches, check=lambda r: r["quads_pct"] == 100.0 and len(r["cutters"]) == 2)
if _loft and _hull:
    bpy.data.objects["SM_SmokeRef_Full"].hide_render = True
    run("render_mask_compare smooth body passes gates", "kit_render_mask_compare", asset_name="SmokeRef",
        objects=[_loft["object"]] + _hull["round_parts"], check=lambda r: r["pass"])
_ai = bpy.data.objects.new("SM_AIdense", bpy.data.meshes.new("SM_AIdense"))
bpy.context.scene.collection.objects.link(_ai)
_bm = _bmesh.new(); _bmesh.ops.create_icosphere(_bm, subdivisions=5, radius=1.0); _bm.to_mesh(_ai.data); _bm.free()
run("mesh_reduce_to_budget", "kit_reduce_to_budget", obj_name="SM_AIdense", target_tris=1500,
    check=lambda r: r["under_budget"] and r["outline_ok"] and "SM_AIdense_AIsrc" in bpy.data.objects)
_mat = bpy.data.materials.new("MAT_SmokeRecolor"); _mat.use_nodes = True; _ai.data.materials.append(_mat)
run("material_recolor replace", "kit_material_recolor", obj_name="SM_AIdense", mode="replace", color=[1.0, 0.0, 0.0],
    check=lambda r: abs(_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value[0] - 1.0) < 1e-4)
run("material_recolor hsv", "kit_material_recolor", obj_name="SM_AIdense", mode="hsv", hue_shift=0.33)
_e = H["kit_material_recolor"](obj_name="SM_AIdense", mode="split_by_color")
_ok = isinstance(_e, dict) and "error" in _e
results.append(("material_recolor split_by_color needs a texture", _ok, "" if _ok else _e))
print(("PASS " if _ok else "FAIL ") + "material_recolor split_by_color needs a texture")

# Checkpoint (needs a saved file path)
tmp_blend = os.path.join(tempfile.mkdtemp(), "smoke.blend")
bpy.ops.wm.save_as_mainfile(filepath=tmp_blend)
run("checkpoint", "kit_checkpoint", asset_name="Smoke", tag="smoke")

# Leases
run("lease acquire modeler", "kit_session_manage", action="acquire_lease", agent_role="modeler", lease_prefixes=["SM_"])
v1 = session_store.verify_lease({"type": "kit_bmesh_edit", "params": {"obj_name": "SK_Arm", "agent_role": "modeler"}})
v2 = session_store.verify_lease({"type": "kit_bmesh_edit", "params": {"obj_name": "SM_box", "agent_role": "modeler"}})
v3 = session_store.verify_lease({"type": "kit_bmesh_edit", "params": {"obj_name": "SM_box", "agent_role": "auditor"}})
for label, ok in [("lease blocks foreign prefix", v1 is not None), ("lease allows own prefix", v2 is None),
                  ("auditor blocked from writes", v3 is not None)]:
    results.append((label, ok, "")); print(("PASS " if ok else "FAIL ") + label)
run("lease reset", "kit_session_manage", action="reset_leases")
v4 = session_store.verify_lease({"type": "kit_bmesh_edit", "params": {"obj_name": "SM_box", "agent_role": "auditor"}})
v5 = session_store.verify_lease({"type": "kit_session_manage", "params": {"action": "reset_leases", "agent_role": "auditor"}})
v6 = session_store.verify_lease({"type": "kit_session_manage", "params": {"action": "get_state", "agent_role": "auditor"}})
for label, ok in [("auditor read-only with no leases", v4 is not None),
                  ("auditor cannot reset leases", v5 is not None),
                  ("auditor may read state", v6 is None)]:
    results.append((label, ok, "")); print(("PASS " if ok else "FAIL ") + label)

# v4.3: session configs get theme.md; the FX theme audit runs for every theme preset in real Blender
import re as _re, io as _io, contextlib as _ctx, numpy as _np
_sd = session_store._seed_session_config(__import__("pathlib").Path(tempfile.mkdtemp()), target_mode="game_realtime")
_ok = (_sd / "theme.md").is_file() and "theme: lowpoly" in (_sd / "theme.md").read_text()
results.append(("session config has theme.md", _ok, "")); print(("PASS " if _ok else "FAIL ") + "session config has theme.md")

def _sheet(path, cols=4, rows=2, fpx=64):
    """8 frames of a hard-edged two-colour disc: peak at frame 2, last frame empty."""
    radii = [8, 16, 24, 20, 14, 9, 5, 0]
    w, h = cols * fpx, rows * fpx
    px = _np.zeros((h, w, 4), dtype=_np.float32)
    yy, xx = _np.mgrid[0:fpx, 0:fpx]
    d = _np.hypot(xx - fpx / 2 + 0.5, yy - fpx / 2 + 0.5)
    for i, r in enumerate(radii):
        c, rr = i % cols, i // cols
        y0 = h - (rr + 1) * fpx
        f = px[y0:y0 + fpx, c * fpx:(c + 1) * fpx]
        f[d < r] = (1.0, 0.55, 0.0, 1.0)
        f[d < r / 2] = (1.0, 1.0, 1.0, 1.0)
    img = bpy.data.images.new("FX_Sheet", w, h, alpha=True)
    img.pixels.foreach_set(px.ravel())
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)

_sheet_path = os.path.join(tempfile.mkdtemp(), "T_FX_Test_FB_4x2.png")
_sheet(_sheet_path)
_src = open(os.path.join(HERE, "..", "skills", "blender-setup", "templates", "scripts", "audit_fx_style.py")).read()

def _audit(theme, based_on=None):
    code = _re.sub(r'(?m)^PATH = .*$', f"PATH = {_sheet_path!r}", _src)
    code = _re.sub(r'(?m)^COLS, ROWS = .*$', "COLS, ROWS = 4, 2", code)
    code = _re.sub(r'(?m)^THEME = .*$', f"THEME = {theme!r}", code)
    code = _re.sub(r'(?m)^BASED_ON = .*$', f"BASED_ON = {based_on!r}", code)
    buf = _io.StringIO()
    try:
        with _ctx.redirect_stdout(buf):
            exec(compile(code, "audit_fx_style.py", "exec"), {"__name__": "__main__"})
    except SystemExit as e:
        return json.loads(str(e.code))
    return json.loads(buf.getvalue().split("AUDIT_PASS=")[0])

# 8 frames, hard alpha, 2 colours: every preset passes except realistic (needs 16-64 frames)
for _theme in ["realistic", "stylized", "lowpoly", "voxel", "cartoon", "anime", "comic", "pixel"]:
    _r = _audit(_theme)
    _want = _theme != "realistic"
    _ok = _r.get("theme") == _theme and _r.get("pass") is _want and _r["peak_frame"] == 2 and _r["end_energy_ratio"] == 0
    results.append((f"audit_fx_style {_theme}", _ok, "" if _ok else _r))
    print(("PASS " if _ok else "FAIL ") + f"audit_fx_style {_theme}" + ("" if _ok else f"  -> {_r}"))
_r = _audit("neon-noir", "cartoon")
_ok = _r.get("preset") == "cartoon" and _r.get("pass") is True
results.append(("audit_fx_style custom theme uses BASED_ON", _ok, "" if _ok else _r))
print(("PASS " if _ok else "FAIL ") + "audit_fx_style custom theme uses BASED_ON")
_r = _audit("neon-noir")
_ok = "error" in _r
results.append(("audit_fx_style custom theme without BASED_ON errors", _ok, "" if _ok else _r))
print(("PASS " if _ok else "FAIL ") + "audit_fx_style custom theme without BASED_ON errors")

# v4.3: object pipeline - modifier recipes, sculpt strokes, theme looks, object motion
import bmesh as _bm2
from handlers import object_pipeline as _op


def _ok(label, cond, info=""):
    results.append((label, bool(cond), "" if cond else info))
    print(("PASS " if cond else "FAIL ") + label + ("" if cond else f"  -> {str(info)[:300]}"))


def _mk(name, kind="sphere", loc=(0.0, 0.0, 0.0)):
    me = bpy.data.meshes.new(name)
    b = _bm2.new()
    if kind == "sphere":
        _bm2.ops.create_uvsphere(b, u_segments=24, v_segments=12, radius=1.0)
    else:
        _bm2.ops.create_cube(b, size=1.0)
    b.to_mesh(me)
    b.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    ob.location = loc
    return ob


def _co(ob):
    a = _np.empty(len(ob.data.vertices) * 3)
    ob.data.vertices.foreach_get("co", a)
    return a.reshape(-1, 3)


_mk("SM_PipeBox", "cube", (20, 0, 0))
run("modifier recipe hard_surface", "kit_modifier", obj_name="SM_PipeBox", action="recipe", recipe="hard_surface",
    check=lambda r: [m.type for m in bpy.data.objects["SM_PipeBox"].modifiers] == ["BEVEL", "WEIGHTED_NORMAL"])
run("modifier set (degrees)", "kit_modifier", obj_name="SM_PipeBox", action="set", mod_name="KIT_Bevel",
    settings={"angle_limit_deg": 40},
    check=lambda r: abs(bpy.data.objects["SM_PipeBox"].modifiers["KIT_Bevel"].angle_limit - math.radians(40)) < 1e-6)
run("modifier move", "kit_modifier", obj_name="SM_PipeBox", action="move", mod_name="KIT_WeightedNormal", index=0,
    check=lambda r: bpy.data.objects["SM_PipeBox"].modifiers[0].name == "KIT_WeightedNormal")
run("modifier apply_all", "kit_modifier", obj_name="SM_PipeBox", action="apply_all",
    check=lambda r: len(bpy.data.objects["SM_PipeBox"].modifiers) == 0 and len(bpy.data.objects["SM_PipeBox"].data.polygons) > 6)
_mk("SM_PipeFin", "cube", (20.6, 0, 0)).scale = (0.2, 0.2, 0.2)
bpy.context.view_layer.update()
run("modifier recipe array_ring", "kit_modifier", obj_name="SM_PipeFin", action="recipe", recipe="array_ring", count=6,
    center=[20, 0, 0],
    check=lambda r: len(bpy.data.objects["SM_PipeFin"].evaluated_get(bpy.context.evaluated_depsgraph_get()).data.vertices) == 48)
_mk("SM_PipeVox", "sphere", (24, 0, 0))
run("modifier recipe voxelize", "kit_modifier", obj_name="SM_PipeVox", action="recipe", recipe="voxelize", count=16,
    apply_now=True, check=lambda r: (_np.abs(_np.array([list(p.normal) for p in bpy.data.objects["SM_PipeVox"].data.polygons])).max(1) > 0.999).mean() > 0.99)
_e = H["kit_modifier"](obj_name="SM_PipeVox", action="recipe", recipe="nope")
_ok("modifier unknown recipe lists recipes", "recipes" in _e, _e)

_mk("SM_PipeHead", "sphere", (28, 0, 0))
run("sculpt remesh", "kit_sculpt", obj_name="SM_PipeHead", op="remesh", voxel_size=0.05,
    check=lambda r: r["verts"] > r["verts_before"] * 4)
_c0 = _co(bpy.data.objects["SM_PipeHead"])
run("sculpt draw stroke (snapped)", "kit_sculpt", obj_name="SM_PipeHead", op="draw",
    points=[[27.5, 0, 1.3], [28.5, 0, 1.3]], radius=0.3, strength=0.6, check=lambda r: r["affected"] > 0)
_d = _np.linalg.norm(_co(bpy.data.objects["SM_PipeHead"]) - _c0, axis=1)
_ok("sculpt draw moves only the stroke area", _d[_c0[:, 2] > 0.8].max() > 0.05 and _d[_c0[:, 2] < -0.5].max() < 1e-9)
run("sculpt inflate with symmetry", "kit_sculpt", obj_name="SM_PipeHead", op="inflate", points=[[28.7, 0, 0.6]],
    radius=0.25, symmetry_x=True, check=lambda r: r["affected"] > 0)
run("sculpt smooth whole mesh", "kit_sculpt", obj_name="SM_PipeHead", op="smooth", iterations=2,
    check=lambda r: r["affected"] > 0)
run("sculpt symmetrize", "kit_sculpt", obj_name="SM_PipeHead", op="symmetrize", side="+X",
    check=lambda r: r["kept_side"] == "+X")
_e = H["kit_sculpt"](obj_name="SM_PipeHead", op="draw")
_ok("sculpt stroke op without points is an error", "error" in _e, _e)

_toy = _mk("SM_PipeToy", "cube", (32, 0, 0))
_m = bpy.data.materials.new("MAT_PipeToy")
_m.use_nodes = True
_tex = _m.node_tree.nodes.new("ShaderNodeTexImage")
_tex.image = bpy.data.images.new("T_PipeToy", 4, 4)
_bsdf = [n for n in _m.node_tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled"][0]
_m.node_tree.links.new(_tex.outputs["Color"], _bsdf.inputs["Base Color"])
_toy.data.materials.append(_m)
run("look cartoon apply", "kit_theme_look", theme="cartoon", obj_names=["SM_PipeToy"],
    check=lambda r: _toy.modifiers.get("KIT_Outline") is not None and _toy.material_slots[0].material.name == "MAT_PipeToy__cartoon")
_tm = _toy.material_slots[0].material
_ok("look keeps the texture", any(l.from_node.bl_idname == "ShaderNodeTexImage" and l.to_node.bl_idname == "ShaderNodeMix"
                                   for l in _tm.node_tree.links))
run("look check passes", "kit_theme_look", theme="cartoon", obj_names=["SM_PipeToy"], action="check",
    check=lambda r: r["pass"] is True)
run("look pixel resolution", "kit_theme_look", theme="pixel", obj_names=["SM_PipeToy"], pixel_size=96,
    check=lambda r: min(bpy.context.scene.render.resolution_x, bpy.context.scene.render.resolution_y) == 96)
run("look remove restores", "kit_theme_look", obj_names=["SM_PipeToy"], action="remove",
    check=lambda r: [s.material.name for s in _toy.material_slots] == ["MAT_PipeToy"] and _toy.modifiers.get("KIT_Outline") is None)

_coin = _mk("SM_PipeCoin", "cube", (36, 0, 0))
run("motion spin loop", "kit_object_motion", obj_name="SM_PipeCoin", motion="spin", frame_start=1, frame_end=24,
    check=lambda r: r["loop_closed"] and r["action"].endswith("_loop"))
run("motion bob on twos stacks", "kit_object_motion", obj_name="SM_PipeCoin", motion="bob", theme="anime",
    frame_start=1, frame_end=24,
    check=lambda r: r["frame_step"] == 2 and sorted({f.data_path for f in _op._op_fcurves(_coin)}) == ["location", "rotation_euler"])
_lid = _mk("SM_PipeLid", "cube", (40, 0, 1))
_hinge = H["kit_object_motion"](obj_name="SM_PipeLid", motion="hinge", pivot=[40, 0.5, 1.5], axis="X", amount=90,
                                frame_start=1, frame_end=12, loop=False)
_pts = []
for _f in (1, 6, 12):
    bpy.context.scene.frame_set(_f)
    _pts.append((_lid.matrix_world @ Vector((0.5, 0.5, 0.5))).copy())
_ok("motion hinge turns about the pivot", all((p - _pts[0]).length < 1e-4 for p in _pts), (_hinge, _pts))
run("motion pop_in held poses", "kit_object_motion", obj_name="SM_PipeLid", motion="pop_in", theme="comic",
    frame_start=1, frame_end=12, check=lambda r: r["timing"] == "hold" and r["loop"] is False)
bpy.context.scene.frame_set(1)

# ---------------------------------------------------------------- 4.4: any object, scenes, film, bodies, surfaces
for _o in list(bpy.data.objects):
    bpy.data.objects.remove(_o, do_unlink=True)
_sc = bpy.context.scene
_sc.timeline_markers.clear()
_sc.render.fps = 24


def _refused(label, fn, **kw):
    r = H[fn](**kw)
    _ok(label, "error" in r, r)


# Reference: a mug keeps the hole of its handle, a vase becomes round, unknown words are refused
_mug = _np.zeros((160, 200), bool)
_yy, _xx = _np.mgrid[0:160, 0:200]
_mug[20:150, 20:130] = True
_ring = _np.hypot((_xx - 130) / 45.0, (_yy - 85) / 45.0)
_mug |= (_ring < 1.0) & (_xx > 125)
_mug &= ~((_ring < 0.62) & (_xx > 129))
_pix = _np.zeros((160, 200, 4), _np.float32)
_pix[_mug] = (0.7, 0.2, 0.1, 1.0)
_img = bpy.data.images.new("smoke_mug", 200, 160, alpha=True)
_img.pixels.foreach_set(_np.ascontiguousarray(_pix[::-1]).ravel())
_img.filepath_raw, _img.file_format = os.path.join(_pd, "mug.png"), 'PNG'
_img.save()
bpy.data.images.remove(_img)
run("ref_measure keeps an opening", "kit_ref_measure", asset_name="Mug", view="SIDE", image_path=os.path.join(_pd, "mug.png"), height_m=0.1,
    check=lambda r: r["holes"]["kept"] == 1)
run("ref_measure fills it when asked", "kit_ref_measure", asset_name="Mug2", view="SIDE", image_path=os.path.join(_pd, "mug.png"), height_m=0.1, holes="fill",
    check=lambda r: r["holes"]["kept"] == 0)
_refused("audit refuses an unknown type", "kit_audit_run_isolated", audit_type="everything")
_refused("look refuses an unknown view", "kit_look", views=["frunt"])

# Surfaces and baking
_mk("SM_Surf", "cube", (0, 0, 0))
for _p in ("wood_warm", "brick", "glass", "window", "skin", "iron_rusty", "denim", "water", "lava", "hologram", "car_paint", "marble"):
    run(f"surface {_p}", "kit_material_preset", obj_name="SM_Surf", preset=_p, wear=0.4, dirt=0.4)
_refused("an unknown surface is an error, not a brown box", "kit_material_preset", obj_name="SM_Surf", preset="glas")
run("surface gold", "kit_material_preset", obj_name="SM_Surf", preset="gold_trim")
_b = run("bake a metal and apply it", "kit_bake_maps", lp_obj_name="SM_Surf", maps=["DIFFUSE", "ROUGHNESS", "METALLIC", "NORMAL"], texture_size=64, samples=1, apply=True,
         check=lambda r: r["pass"] and len(r["maps"]) == 4)
if _b:
    _px = _np.array(bpy.data.images["T_SM_Surf_BaseColor"].pixels[:]).reshape(-1, 4)[:, :3]
    _ok("baked gold is gold, not black", _px.max() > 0.7, float(_px.max()))
    _ok("baked material has pictures only", {n.type for n in bpy.data.objects["SM_Surf"].data.materials[0].node_tree.nodes}
        == {"BSDF_PRINCIPLED", "NORMAL_MAP", "OUTPUT_MATERIAL", "TEX_IMAGE"})

# A figure: skeleton by measuring, walk without sliding, poses, a cup in the hand
for _o in list(bpy.data.objects):
    bpy.data.objects.remove(_o, do_unlink=True)


def _figure(name):
    bm = _bmesh.new()

    def seg(a, b, r1, r2):
        a, b = Vector(a), Vector(b)
        d = b - a
        m = Matrix.Translation((a + b) / 2) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4()
        _bmesh.ops.create_cone(bm, cap_ends=True, segments=10, radius1=r1, radius2=r2, depth=d.length, matrix=m)
    for s in (1, -1):
        seg((0.09 * s, 0, 0.95), (0.095 * s, 0, 0.5), 0.075, 0.055)
        seg((0.095 * s, 0, 0.5), (0.1 * s, 0.01, 0.07), 0.052, 0.036)
        seg((0.1 * s, 0.05, 0.035), (0.1 * s, -0.16, 0.03), 0.04, 0.03)
        seg((0.16 * s, 0, 1.42), (0.39 * s, 0, 1.18), 0.05, 0.04)
        seg((0.39 * s, 0, 1.18), (0.6 * s, 0, 0.96), 0.04, 0.025)
        seg((0, 0, 1.4), (0.17 * s, 0, 1.42), 0.08, 0.05)
    seg((0, 0, 0.9), (0, 0, 1.45), 0.14, 0.14)
    seg((0, 0, 1.44), (0, 0, 1.56), 0.05, 0.05)
    _bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=10, radius=0.115, matrix=Matrix.Translation((0, 0, 1.64)))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


from mathutils import Matrix
_figure("SK_Hero")
_rig = run("rig preset humanoid", "kit_rig_build_armature", armature_name="ARM_Hero", preset="humanoid", bind_meshes=["SK_Hero"],
           check=lambda r: r["total_bones"] == 23 and abs(r["measured"]["height_m"] - 1.755) < 0.05)
_arm = bpy.data.objects.get("ARM_Hero")


def _bone(name, frame):
    _sc.frame_set(frame)
    return (_arm.matrix_world @ _arm.pose.bones[name].head).copy()


if _rig:
    _w = run("walk to a place", "kit_pro_motion", armature_name="ARM_Hero", motion_type="walk", to=[0, -3, 0], start=[0, 0, 0], check=lambda r: r["travel_m"] == 3.0)
    if _w:
        _rest = _arm.data.bones["toe.L"].head_local.z
        _p = [_bone("toe.L", f) for f in range(_w["frames"][0], _w["frames"][1] + 1)]
        _slip = max([(b - a).to_2d().length for a, b in zip(_p[:-1], _p[1:]) if a.z < _rest + 0.002 and b.z < _rest + 0.002] or [9])
        _ok("a standing foot does not slide", _slip < 0.012, _slip)
    run("run on the spot closes", "kit_pro_motion", armature_name="ARM_Hero", motion_type="run", check=lambda r: r["loop_closed"])
    run("primitive cup", "kit_create_primitive", name="SM_Cup", shape="cylinder", size=(0.08, 0.08, 0.1), location=(-0.22, -0.34, 0.98))
    _arm.location = (0, 0, 0)
    _arm.rotation_euler = (0, 0, 0)
    run("poses: take the cup", "kit_pro_motion", armature_name="ARM_Hero", motion_type="poses",
        poses=[{"frame": 1}, {"frame": 20, "hand_R": "SM_Cup", "look_at": "SM_Cup", "lean": 12, "take_R": "SM_Cup"}, {"frame": 40, "hand_R": "chest", "lean": 0}],
        check=lambda r: "warning" not in r and r["holds"][0]["object"] == "SM_Cup")
    _ok("the hand is at the cup", (_bone("hand.R", 20) - Vector((-0.22, -0.34, 1.03))).length < 0.01, _bone("hand.R", 20))
    _sc.frame_set(40)
    _cup = bpy.data.objects["SM_Cup"].evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world.translation
    _ok("the cup went along", _cup.z > 1.15, tuple(_cup))
    _refused("an unknown motion is an error", "kit_pro_motion", armature_name="ARM_Hero", motion_type="moonwalk")
    _sc.frame_set(1)

# Hair and face on a head
run("primitive head", "kit_create_primitive", name="SM_Head", shape="sphere", size=(0.22, 0.24, 0.28), location=(3, 0, 1.5), segments=24)
run("hair strands", "kit_hair", surface="SM_Head", style="short", count=400, check=lambda r: r.get("strands") or r.get("count"))
run("hair locks", "kit_hair", surface="SM_Head", style="spiky", output="locks", count=20, name="HAIR_Locks")

# Scene: ground, scatter, light, shots, audit
run("ground", "kit_create_primitive", name="GRD_Ground", shape="box", size=(30, 30, 0.1), location=(0, 0, -0.1))
run("primitive stone", "kit_create_primitive", name="SM_Stone", shape="icosphere", size=(0.2, 0.2, 0.15), location=(0, 0, -5))
run("scatter instances", "kit_scene_scatter", surface="GRD_Ground", objects=["SM_Stone"], count=150, avoid=["SK_Hero"], clearance=0.5, check=lambda r: r["placed"] == 150)
run("light golden hour", "kit_light_rig", preset="golden_hour", target=["SK_Hero"])
_refused("light refuses an unknown preset", "kit_light_rig", preset="studio")
run("render setup", "kit_render_output", action="setup", resolution="16:9", fps=24, quality="final", grade="cinematic", check=lambda r: r["size"] == [1920, 1080])
run("shot one", "kit_camera_shot", name="Shot01", subject="SK_Hero", size="wide", move="push_in", frames=[1, 24], place="left", check=lambda r: r["audit"]["pass"])
run("shot two", "kit_camera_shot", name="Shot02", subject="SK_Hero", size="medium_close", move="arc", frames=[25, 48], fstop=2.8, check=lambda r: r["audit"]["pass"])
run("shots audit", "kit_camera_shot", action="audit", name="all", check=lambda r: r["pass"] and len(r["shots"]) == 2)
run("scene audit", "kit_audit_run_isolated", audit_type="scene", check=lambda r: "scene" in r["results"])

# Physics
_flag = bpy.data.meshes.new("SM_Flag")
_bm = _bmesh.new()
_bmesh.ops.create_grid(_bm, x_segments=10, y_segments=8, size=0.5, matrix=Matrix.Translation((5, 0, 2)) @ Matrix.Rotation(math.pi / 2, 4, "X"))
_bm.to_mesh(_flag)
_bm.free()
bpy.context.scene.collection.objects.link(bpy.data.objects.new("SM_Flag", _flag))
_cloth = run("sim cloth to shape keys", "kit_sim", kind="cloth", objects=["SM_Flag"], pin="left", wind=300, frames=[1, 12], shape_keys=True, check=lambda r: "error" not in r)
_mk("SM_Vase", "cube", (7, 0, 0.5))
run("sim fracture", "kit_sim", kind="fracture", objects=["SM_Vase"], pieces=6, frames=[1, 12], check=lambda r: r["count"] == 6 and abs(r["volume_kept"] - 1) < 0.02)
run("sim rain", "kit_sim", kind="rain", count=200, frames=[1, 24])
run("sim fire", "kit_sim", kind="fire", size=0.5, location=[9, 0, 0])
run("sim list", "kit_sim", kind="list")

# A picture and a sprite sheet, rendered by the second Blender
_sc.render.resolution_x, _sc.render.resolution_y = 160, 90
run("render a still", "kit_render_output", action="start", name="smoke_still", frame=1, engine="cycles", samples=1, wait_s=75,
    check=lambda r: r["state"] == "done" and os.path.getsize(r["last_picture"]) > 1000)
run("render sprites", "kit_render_output", action="sprites", name="smoke_sprites", subject="SM_Cup", directions=4, frames=[1, 1], cell_px=32, engine="cycles", samples=1, wait_s=75,
    check=lambda r: r["state"] == "done" and os.path.isfile(r["sheet"]))
_refused("render refuses an unknown grade", "kit_render_output", action="setup", grade="pink")

# Files: shape keys survive, metres stay metres, STL in millimetres
_moving = _cloth["objects"]["SM_Flag"]["export"]["object"] if _cloth else "SM_Flag"
run("export keeps shape keys", "kit_export_asset", objects=[_moving], asset_name="Flag", fmt="GLB", output_path=os.path.join(_pd, "flag.glb"), require_ship=False,
    check=lambda r: r["export_ok"] and b'"targets"' in open(r["file"], "rb").read())
run("export STL in millimetres", "kit_export_asset", objects=["SM_Cup"], asset_name="Cup", fmt="STL", output_path=os.path.join(_pd, "cup.stl"), require_ship=False,
    check=lambda r: r["export_ok"] and any("millimetres" in n for n in r["notes"]))

# ---------------------------------------------------------------- 4.4: the basic tools tell the truth
def _clear():
    for _o in list(bpy.data.objects):
        bpy.data.objects.remove(_o, do_unlink=True)
    for _m in list(_sc.timeline_markers):
        _sc.timeline_markers.remove(_m)
    _sc.frame_set(1)


def _pts(name):
    bpy.context.view_layer.update()
    _ev = bpy.data.objects[name].evaluated_get(bpy.context.evaluated_depsgraph_get())
    return [_ev.matrix_world @ v.co for v in _ev.data.vertices]


# a word that no tool knows must be an error with the words that work, never a silent default
_nonsense = [
    ("kit_create_primitive", "shape", {"name": "SM_N"}), ("kit_create_primitive", "target_mode", {"name": "SM_N"}),
    ("kit_create_primitive", "parent_name", {"name": "SM_N"}), ("kit_bmesh_edit", "operation", {"obj_name": "SM_A"}),
    ("kit_bmesh_edit", "selector", {"obj_name": "SM_A"}), ("kit_bmesh_edit", "axis", {"obj_name": "SM_A", "operation": "taper_twist"}),
    ("kit_bmesh_edit", "offset_type", {"obj_name": "SM_A"}), ("kit_subd_and_loops", "action", {"obj_name": "SM_A"}),
    ("kit_subd_and_loops", "selector", {"obj_name": "SM_A"}), ("kit_modifier", "recipe", {"obj_name": "SM_A"}),
    ("kit_modifier", "mod_type", {"obj_name": "SM_A"}), ("kit_modifier", "axis", {"obj_name": "SM_A", "recipe": "bend"}),
    ("kit_transform_and_assemble", "set_origin", {"obj_name": "SM_A"}), ("kit_transform_and_assemble", "stand_on", {"obj_name": "SM_A"}),
    ("kit_mesh_from_outline", "profile", {"name": "SM_N", "points": [[0, 0], [1, 0], [0, 1]]}), ("kit_mesh_from_outline", "view", {"name": "SM_N", "points": [[0, 0], [1, 0], [0, 1]]}),
    ("kit_curve_tube", "target_mode", {"name": "SM_N", "points": [[0, 0, 0], [0, 0, 1]]}), ("kit_compile_target", "target_mode", {"obj_name": "SM_A"}),
    ("kit_uv_unwrap", "method", {"obj_name": "SM_A"}), ("kit_material_preset", "preset", {"obj_name": "SM_A"}),
    ("kit_material_recolor", "color", {"obj_name": "SM_A", "mode": "tint"}), ("kit_add_gleam_effect", "mode", {"obj_name": "SM_A"}),
    ("kit_add_gleam_effect", "gleam_color", {"obj_name": "SM_A"}), ("kit_sculpt", "op", {"obj_name": "SM_A"}),
    ("kit_sculpt", "side", {"obj_name": "SM_A", "op": "symmetrize"}), ("kit_theme_look", "theme", {"obj_names": ["SM_A"]}),
    ("kit_theme_look", "action", {"obj_names": ["SM_A"]}), ("kit_theme_look", "engine", {"obj_names": ["SM_A"]}),
    ("kit_object_motion", "motion", {"obj_name": "SM_A"}), ("kit_object_motion", "axis", {"obj_name": "SM_A"}),
    ("kit_object_motion", "theme", {"obj_name": "SM_A"}), ("kit_object_motion", "timing", {"obj_name": "SM_A"}),
    ("kit_audit_run_isolated", "audit_type", {}), ("kit_audit_run_isolated", "target_mode", {}), ("kit_session_manage", "target_mode", {}),
    ("kit_loft_sections", "shrinkwrap", {"name": "SM_N", "source_obj": "SM_A"}), ("kit_scene_scatter", "align", {"surface": "SM_A", "objects": ["SM_B"]}),
    ("kit_light_rig", "preset", {}), ("kit_light_rig", "key_color", {}), ("kit_light_rig", "hdri", {}), ("kit_camera_shot", "move", {"subject": "SM_A"}),
    ("kit_camera_shot", "size", {"subject": "SM_A"}), ("kit_camera_shot", "place", {"subject": "SM_A"}), ("kit_sim", "kind", {}),
    ("kit_sim", "preset", {"kind": "cloth", "objects": ["SM_A"], "bake": False}), ("kit_hair", "style", {"surface": "SM_A"}),
    ("kit_hair", "output", {"surface": "SM_A"}), ("kit_face", "expression", {"obj_name": "SM_A"}), ("kit_look", "shading", {}), ("kit_look", "views", {}),
    ("kit_render_output", "quality", {"action": "setup"}), ("kit_render_output", "grade", {"action": "setup"}), ("kit_export_asset", "fmt", {"objects": ["SM_A"], "require_ship": False}),
]
_silent = []
for _fn, _key, _kw in _nonsense:
    _clear()
    for _i, _n in enumerate(("SM_A", "SM_B")):
        H["kit_create_primitive"](name=_n, shape="box", location=(2 * _i, 0, 0))
    try:
        _r = H[_fn](**{**_kw, _key: ["zzz"] if _key == "views" else "zzz"})
        _good = "error" in _r and "not found" not in str(_r["error"]).replace("'zzz' not found", "")
    except ValueError as _exc:
        _good = "zzz" in str(_exc)
    except Exception as _exc:
        _good = False
        _r = repr(_exc)
    if not _good:
        _silent.append(f"{_fn}({_key})")
_ok(f"unknown words are refused in {len(_nonsense)} places", not _silent, _silent)

# every basic shape has the size that was asked for, stands on its location and is closed
_wrong = []
for _shape in ("box", "cylinder", "cone", "pyramid", "sphere", "capsule", "torus", "arch", "crystal_shard", "blade_foil", "figure"):
    _clear()
    _want = (0.8, 0.8, 0.2) if _shape == "torus" else (0.8, 0.5, 1.6)
    _b = H["kit_create_primitive"](name="SM_A", shape=_shape, size=_want, location=(3, 1, 0.5), segments=24)["bounds_m"]
    _bm = _bmesh.new()
    _bm.from_mesh(bpy.data.objects["SM_A"].data)
    if any(abs(_b["max"][i] - _b["min"][i] - _want[i]) > 0.02 * _want[i] for i in range(3)) or abs(_b["min"][2] - 0.5) > 1e-4 \
            or any(not e.is_manifold for e in _bm.edges):
        _wrong.append((_shape, _b))
    _bm.free()
_ok("basic shapes: asked size, on their place, closed", not _wrong, _wrong)

# a ring, a crate and a ship: the same call gives the same result
def _same_at_all_sizes(label, build):
    got = []
    for _s in (0.02, 1.0, 100.0):
        _clear()
        H["kit_create_primitive"](name="SM_A", shape="box", size=(_s, 0.6 * _s, 0.8 * _s))
        build(_s)
        got.append(sorted(tuple(round(c / _s, 2) for c in p) for p in _pts("SM_A")))
    _ok(f"{label}: the same at 2 cm, 1 m and 100 m", len({len(g) for g in got}) == 1 and all(
        max(abs(x - y) for x, y in zip(a, b)) < 0.021 for a, b in zip(got[0], got[2])), [len(g) for g in got])


_same_at_all_sizes("bevel of the top edges", lambda s: H["kit_bmesh_edit"](obj_name="SM_A", operation="bevel", selector="top"))
_same_at_all_sizes("inset", lambda s: H["kit_bmesh_edit"](obj_name="SM_A", operation="inset", selector="top"))
_same_at_all_sizes("lathe", lambda s: H["kit_bmesh_edit"](obj_name="SM_A", operation="spin_lathe", lathe_profile_pts=[[0, 0], [.4 * s, 0], [.42 * s, .02 * s], [.3 * s, .5 * s], [.02 * s, .8 * s], [0, .8 * s]]))
_same_at_all_sizes("cleaning", lambda s: H["kit_clean_and_strip_shells"](obj_name="SM_A"))
_same_at_all_sizes("tube", lambda s: (bpy.data.objects.remove(bpy.data.objects["SM_A"]), H["kit_curve_tube"](name="SM_A", points=[[0, 0, 0], [0, 0, s], [.5 * s, 0, s]], smooth=True)))

# place, resize, copy, set down, delete; the surface never moves when transforms are applied
_clear()
run("place: a table", "kit_create_primitive", name="SM_Table", shape="box", size=(1, 0.5, 0.7))
run("place: a cup", "kit_create_primitive", name="SM_Cup2", shape="cylinder", size=(0.08, 0.08, 0.1), location=(3, 3, 3))
run("place: put it on the table", "kit_transform_and_assemble", obj_name="SM_Cup2", location=[0.2, 0.1, 5], stand_on="SM_Table", check=lambda r: abs(r["bounds_m"]["min"][2] - 0.7) < 1e-4)
run("place: a new height keeps the proportions", "kit_transform_and_assemble", obj_name="SM_Cup2", size=[None, None, 0.2], check=lambda r: abs(r["bounds_m"]["max"][0] - r["bounds_m"]["min"][0] - 0.16) < 2e-3)
run("place: a copy", "kit_transform_and_assemble", obj_name="SM_Cup2", copy_as="SM_Cup3", move=[0.2, 0, 0], check=lambda r: r["object"] == "SM_Cup3" and "SM_Cup2" in bpy.data.objects)
run("place: delete", "kit_transform_and_assemble", obj_name="SM_Cup3", delete=True, check=lambda r: "SM_Cup3" not in bpy.data.objects)
_cone = bpy.data.objects[H["kit_create_primitive"](name="SM_Cone2", shape="cone", size=(1, 1, 2))["object"]]
_cone.location, _cone.rotation_euler, _cone.scale = (1, 2, 3), (0.3, 0.5, 0.9), (1, 2, 0.5)
_was = _pts("SM_Cone2")
H["kit_transform_and_assemble"](obj_name="SM_Cone2", apply_location=True, set_origin="GEOMETRY_CENTER")
_ok("applying transforms does not move the surface", max((a - b).length for a, b in zip(_was, _pts("SM_Cone2"))) < 1e-4)
run("a hole: the cutter hides itself", "kit_modifier", obj_name="SM_Table", mod_type="BOOLEAN", settings={"object": "SM_Cup2", "operation": "DIFFERENCE"},
    check=lambda r: bpy.data.objects["SM_Cup2"].hide_render and "cutter" in r)

# an edit after a compile must survive the next compile
_clear()
H["kit_create_primitive"](name="SM_A", shape="box")
H["kit_compile_target"](obj_name="SM_A", target_mode="game_realtime")
H["kit_bmesh_edit"](obj_name="SM_A", operation="extrude", selector="top", along_normal=1.0)
run("compile twice keeps the edit in between", "kit_compile_target", obj_name="SM_A", target_mode="game_realtime", check=lambda r: "notes" in r and abs(max(p.z for p in _pts("SM_A")) - 2) < 1e-4)

# lamps that stand in the picture
_clear()
H["kit_create_primitive"](name="SM_Hero", shape="figure", size=1.75)
H["kit_create_primitive"](name="SM_Bulb", shape="sphere", size=0.1, location=(-0.6, -0.4, 2.2))
_sc.frame_start, _sc.frame_end = 1, 48
run("a lamp that comes on", "kit_light_rig", preset="night", target=["SM_Hero"], practicals=[{"at": "SM_Bulb", "color": 2700, "on": 20, "flicker": "broken"}], check=lambda r: r["practicals"][0]["on"] == 20)
def _watts(f):
    _sc.frame_set(f)
    return bpy.data.objects["LGT_Bulb"].data.energy
_ok("dark before, bright after", _watts(19) == 0 and _watts(20) > 1, (_watts(19), _watts(20)))
_refused("a lamp at nothing", "kit_light_rig", preset="none", practicals=[{"at": "SM_Nothing"}])

# shots on the timeline must not take over the check pictures
H["kit_camera_shot"](name="Shot01", subject="SM_Hero", size="close", side="front", frames=[1, 48])
_seen = run("look from two sides while a shot exists", "kit_look", views=["front", "right"], shading="solid", resolution=128)
_px = []
for _im in (_seen or {}).get("images", []):
    _i = bpy.data.images.load(_im["path"], check_existing=False)
    _px.append(list(_i.pixels)[::4])
    bpy.data.images.remove(_i)
_ok("two sides, two pictures, the shot is still there", len(_px) == 2 and sum(abs(a - b) for a, b in zip(*_px)) / len(_px[0]) > 0.005
    and [m.camera.name for m in _sc.timeline_markers if m.camera] == ["CAM_Shot01"])

# the skin sits on the bones wherever the figure goes, stiff parts stay stiff, a big turn moves the feet
run("skeleton for the stand-in", "kit_rig_build_armature", armature_name="ARM_Hero", preset="humanoid", bind_meshes=["SM_Hero"],
    check=lambda r: r["bound_meshes"][0].get("stiff_parts", {}).get("forearm.L") and bpy.data.objects["SM_Hero"].parent.name == "ARM_Hero")
_arm, _ob = bpy.data.objects["ARM_Hero"], bpy.data.objects["SM_Hero"]
_names = {g.index: g.name for g in _ob.vertex_groups}
_rest = [v.co.copy() for v in _ob.data.vertices]
_follows = [[_names[g.group] for g in v.groups if g.weight > 0.99] for v in _ob.data.vertices]
run("walk to a place", "kit_pro_motion", armature_name="ARM_Hero", motion_type="walk", to=[2, -2, 0])
_off = 0.0
for _f in (5, 14, 23, 40):
    _sc.frame_set(_f)
    _now = _pts("SM_Hero")
    for _v, _c, _b in zip(_now, _rest, _follows):
        if _b:
            _off = max(_off, (_v - _arm.matrix_world @ _arm.pose.bones[_b[0]].matrix @ _arm.data.bones[_b[0]].matrix_local.inverted() @ _c).length)
_ok("the skin stays on the bones while it travels", _off < 2e-3, _off)
_clear()
H["kit_create_primitive"](name="SM_Hero", shape="figure", size=1.75)
H["kit_rig_build_armature"](armature_name="ARM_Hero", preset="humanoid", bind_meshes=["SM_Hero"])
run("something behind is told", "kit_pro_motion", armature_name="ARM_Hero", motion_type="poses", poses=[{"frame": 1}, {"frame": 30, "look_at": [0.3, 3, 1.6]}], check=lambda r: '"turn"' in r["warning"])
run("turn round", "kit_pro_motion", armature_name="ARM_Hero", motion_type="poses", poses=[{"frame": 1}, {"frame": 30, "turn": 160, "hold": 4}], check=lambda r: "warning" not in r)
_air = 0
for _f in range(1, 31):
    _sc.frame_set(_f)
    _z = [(bpy.data.objects["ARM_Hero"].matrix_world @ bpy.data.objects["ARM_Hero"].pose.bones[b].tail).z for b in ("foot.L", "foot.R")]
    _air = max(_air, min(_z)) if _f > 1 else min(_z)
    _low = _air if _f == 1 else _low
_ok("one foot is always on the ground", _air < _low + 2e-3, (_low, _air))

# ---------------------------------------------------------------- 4.4: figures made of plates, wings, glow, one colour picture
def _solid(name):
    """(open edges, volume, faces with more than four corners)"""
    _bm = _bmesh.new()
    _bm.from_mesh(bpy.data.objects[name].data)
    _out = sum(len(e.link_faces) != 2 for e in _bm.edges), _bm.calc_volume(signed=True), sum(len(f.verts) > 4 for f in _bm.faces)
    _bm.free()
    return _out


_clear()
_star = [[0, .2], [.05, .05], [.16, 0], [.05, -.05], [0, -.24]]
_leaf = [[0, 0], [.3, .05], [.62, -.02], [.5, -.16], [.3, -.2], [.12, -.12]]
_holes = []
for _prof in ("flat", "gem", "ridge", "open"):
    for _both in (False, True):
        for _nm, _pt, _sym in (("Star", _star, True), ("Leaf", _leaf, False)):
            _r = H["kit_mesh_from_outline"](name="SM_P", points=_pt, symmetric=_sym, profile=_prof, rim=.02, both_sides=_both)
            _s = _solid("SM_P") if not _r.get("error") else (_r, 0, 0)
            if _s[0] or _s[1] <= 0 or _s[2]:
                _holes.append((_prof, _nm, _both, _s))
_ok("plates from corners are closed and look outwards", not _holes, _holes)
run("plate: place, frame in its own material, twin", "kit_mesh_from_outline", name="SM_Pad_L", points=[[.2, 0], [1, 0], [1, .5]], at=.3, thickness=.1, rim=.03, mirror=True, materials=["MAT_In", "MAT_Rim"],
    check=lambda r: r["objects"] == ["SM_Pad_L", "SM_Pad_R"] and .18 < r["bounds_m"]["min"][1] < .2 and abs(r["bounds_m"]["max"][1] - .3) < 1e-4
    and [m.name for m in bpy.data.objects["SM_Pad_R"].data.materials] == ["MAT_In", "MAT_Rim"] and {p.material_index for p in bpy.data.objects["SM_Pad_L"].data.polygons} == {0, 1})
run("plate: bent round a body", "kit_mesh_from_outline", name="SM_Belt", points=[[-.4, 0], [.4, 0], [.4, .2], [-.4, .2]], thickness=.02, wrap_radius=.5, check=lambda r: abs(r["bounds_m"]["max"][1] - .2) < 5e-3)
run("a leg from three rings", "kit_curve_tube", name="SM_Leg", points=[[0, 0, .9], [0, .02, .5], [0, 0, .1]], sizes=[[.2, .22], [.13, .14], [.1, .12]], sides=8,
    check=lambda r: _solid("SM_Leg")[0] == 0 and _solid("SM_Leg")[1] > 0 and abs(r["bounds_m"]["max"][0] - .1) < 5e-3)
_same_at_all_sizes("plate", lambda s: (bpy.data.objects.remove(bpy.data.objects["SM_A"]), H["kit_mesh_from_outline"](name="SM_A", points=[[a * s, b * s] for a, b in _leaf], profile="gem", rim=.03 * s)))

# one picture tells depth: things on both sides of a figure that stands turned a little
_clear()
_t, _k = math.radians(12), 100
_at = lambda x, y, z: [200 + (x * math.cos(_t) + y * math.sin(_t)) * _k, 390 - z * _k]
_poly = [_at(*p) for p in ((-1, 0, 0), (1, 0, 0), (1, 0, 3), (-1, 0, 3))]
_pairs = {"star": [_at(-.3, -.4, 2), _at(.3, -.4, 2)], "shoulder": [_at(-.6, 0, 2.5), _at(.6, 0, 2.5)], "wing": [_at(-1.5, .5, 2.8), _at(1.5, .5, 2.8)]}
_im = bpy.data.images.new("turned_ref", 400, 400)
_im.filepath_raw = os.path.join(tempfile.gettempdir(), "bk_turned_ref.png")
_im.file_format = "PNG"
_im.save()
run("pairs tell that the figure is turned", "kit_ref_measure", asset_name="Turned", view="FRONT", image_path=_im.filepath_raw, height_m=3, polygon_px=_poly, axis_px=200, pairs_px=_pairs, check=lambda r: "turn_deg" in str(r.get("turned")))
run("pairs give width and depth", "kit_ref_measure", asset_name="Turned", view="FRONT", image_path=_im.filepath_raw, height_m=3, polygon_px=_poly, axis_px=200, turn_deg=12, pairs_px=_pairs,
    check=lambda r: all(abs(r["pairs"][k]["x"] - x) < .02 and abs(r["pairs"][k]["y"] - y) < .05 for k, x, y in (("star", .3, -.4), ("shoulder", .6, 0), ("wing", 1.5, .5))))
run("a plate from the pixels of that picture", "kit_mesh_from_outline", name="SM_Wing_L", points_px=[_at(.4, .5, 1), _at(1.5, .5, 2.8), _at(.4, .5, 2.2)], asset_name="Turned", at=.55, thickness=.05, mirror=True,
    check=lambda r: max(abs(a - b) for a, b in zip(r["bounds_m"]["min"] + r["bounds_m"]["max"], [.4, .5, 1, 1.5, .55, 2.8])) < .03)

# a gap with a slightly tinted background (the glow inside a halo) is closed, but told
_yy, _xx = _np.mgrid[0:200, 0:200]
_rr = _np.hypot(_xx - 99.5, _yy - 99.5)
_pix = _np.ones((200, 200, 4), _np.float32)
_pix[_rr <= 90] = (.1, .2, .5, 1)
_pix[_rr <= 60] = (1, 1, .94, 1)
_im = bpy.data.images.new("halo_ref", 200, 200)
_im.colorspace_settings.name = "Non-Color"
_im.pixels.foreach_set(_np.ascontiguousarray(_pix).ravel())
_im.filepath_raw, _im.file_format = os.path.join(tempfile.gettempdir(), "bk_halo_ref.png"), "PNG"
_im.save()
run("a tinted gap is closed and told", "kit_ref_measure", asset_name="Halo", view="FRONT", image_path=_im.filepath_raw, width_m=1.8, check=lambda r: r["holes"]["kept"] == 0 and "closed" in r["holes"]["decide"])
run("holes=keep opens it", "kit_ref_measure", asset_name="Halo", view="FRONT", image_path=_im.filepath_raw, width_m=1.8, holes="keep", check=lambda r: r["holes"]["kept"] == 1)

# wings: both beat together, the loop closes, a wrong style lists the right ones
_clear()
_wing = [{"name": "spine_01", "head": [0, 0, 1], "tail": [0, 0, 1.4]}]
for _sd, _x in (("L", 1), ("R", -1)):
    _wing += [{"name": f"wing_01.{_sd}", "head": [_x * .1, .1, 1.3], "tail": [_x * .7, .1, 1.6], "parent": "spine_01"},
              {"name": f"wing_02.{_sd}", "head": [_x * .7, .1, 1.6], "tail": [_x * 1.4, .1, 1.5], "parent": f"wing_01.{_sd}"}]
run("skeleton with wings", "kit_rig_build_armature", armature_name="ARM_Bird", bones=_wing)
run("wings beat", "kit_pro_motion", armature_name="ARM_Bird", motion_type="fly", style="hover", frame_end=97, check=lambda r: r["loop_closed"] and r["frames"] == [1, 97])
_tips = []
for _f in range(1, 98, 3):
    _sc.frame_set(_f)
    _tips.append([bpy.data.objects["ARM_Bird"].pose.bones[f"wing_02.{s}"].tail.z for s in "LR"])
_ok("both wings together, far enough", max(abs(a - b) for a, b in _tips) < 1e-3 and max(a for a, b in _tips) - min(a for a, b in _tips) > .3, _tips[:4])
_ok("a wrong wing style lists the right ones", "hover" in str(H["kit_pro_motion"](armature_name="ARM_Bird", motion_type="fly", style="proud")))

# a wheel that turned once is a closed loop, a quarter turn is not
_clear()
H["kit_create_primitive"](name="SM_Wheel", shape="cylinder", size=1)
_closes = []
for _deg in (360, 90):
    for _a in list(bpy.data.actions):
        bpy.data.actions.remove(_a)
    _w = bpy.data.objects["SM_Wheel"]
    _w.animation_data_clear()
    for _f, _v in ((1, 0), (49, _deg)):
        _w.rotation_euler = (0, 0, math.radians(_v))
        _w.keyframe_insert("rotation_euler", frame=_f)
    _w.animation_data.action.name = "AN_Wheel_loop"
    _closes.append(H["kit_audit_run_isolated"](audit_type="anim")["results"]["anim"]["pass"])
_ok("whole turns are loops, quarter turns are not", _closes == [True, False], _closes)
for _a in list(bpy.data.actions):
    bpy.data.actions.remove(_a)

# all colours of a model in one tiny picture, glow included; the shine round it is a render setting
_clear()
for _nm, _c, _pre in (("MAT_Gold", "#D9A020", "stylized_pbr"), ("MAT_Glow", "#FFE94A", "glow"), ("MAT_Red", "#C0392B", "stylized_pbr")):
    H["kit_material_preset"](material_name=_nm, preset=_pre, base_color=_c, secondary_color=_c)
H["kit_mesh_from_outline"](name="SM_Badge", points=_star, symmetric=True, rim=.03, materials=["MAT_Glow", "MAT_Gold"])
H["kit_create_primitive"](name="SM_Base", shape="box", size=1, location=(0, 2, 0))
bpy.data.objects["SM_Base"].data.materials.append(bpy.data.materials["MAT_Red"])
run("palette: three colours, one picture, one material", "kit_bake_maps", lp_obj_name=["SM_Badge", "SM_Base"], palette=True, apply=True, asset_name="Badge",
    check=lambda r: r["colours"] == 3 and r["texture_size"] == 16 and {m.name for o in ("SM_Badge", "SM_Base") for m in bpy.data.objects[o].data.materials} == {"MAT_Badge_Palette"})
run("glow round shining things", "kit_render_output", action="setup", glow=0.5, check=lambda r: r["glow"] == 0.5)
run("glow off again", "kit_render_output", action="setup", glow=0, check=lambda r: r["glow"] == 0)

# ---------------------------------------------------------------- 4.4: the same design as the picture, with the fewest triangles
import numpy as _np
_clear()
_badge_dir = tempfile.mkdtemp(prefix="bk_badge_")


def _paint_badge(path):
    """A drawn badge on white: grey body with a slanted corner, red field, yellow triangle, dark band."""
    k, n = 4, 320
    y, x = _np.mgrid[0:n * k, 0:n * k] / k + 0.5 / k
    img = _np.ones((n * k, n * k, 3), _np.float32)
    body = (x > 60) & (x < 260) & (y > 40) & (y < 280) & (x + y > 140)
    img[body] = (0.62, 0.62, 0.66)
    img[body & (x > 100) & (x < 220) & (y > 80) & (y < 140)] = (0.78, 0.16, 0.13)
    img[body & (y > 170) & (y < 250) & (abs(x - 160) < (y - 170) * 0.6)] = (0.98, 0.90, 0.20)
    img[body & (y > 150) & (y < 160)] = (0.10, 0.11, 0.20)
    img = img.reshape(n, k, n, k, 3).mean(axis=(1, 3))
    im = bpy.data.images.new("badge", width=n, height=n)
    px = _np.ones((n, n, 4), _np.float32)
    px[..., :3] = img[::-1]
    im.pixels.foreach_set(px.ravel())
    im.filepath_raw, im.file_format = path, "PNG"
    im.save()
    bpy.data.images.remove(im)


_badge_png = os.path.join(_badge_dir, "badge.png")
_paint_badge(_badge_png)
run("measure the drawn badge", "kit_ref_measure", asset_name="Badge2", view="FRONT", image_path=_badge_png, height_m=2.4, axis_px=160)
_tr = run("read its drawing: grey, red, yellow, dark", "kit_ref_trace", asset_name="Badge2", shades="merge", detail=1,
          check=lambda r: r["parts"] in (4, 5) and len(r["paints"]) >= 4 and os.path.isfile(r["overview"]))
_red = next(p for p in _tr["largest"] if int(p["color"][1:3], 16) > 150 and int(p["color"][3:5], 16) < 90)
_ok("its place is named in pixels of the picture", max(abs(a - b) for a, b in zip(_red["box_px"], (100, 80, 220, 140))) < 0.8, _red["box_px"])
_cut = json.load(open(_tr["file"]))
_corners = next(p for p in _cut["parts"] if p["id"] == _red["id"])["outline_px"]
_shift = json.load(open(os.path.join(os.path.dirname(_tr["file"]), "ref_match.json")))["views"]["FRONT"]["crop_px"][:2]
_far = max(min(math.dist((c[0] + _shift[0], c[1] + _shift[1]), q) for q in ((100, 80), (220, 80), (220, 140), (100, 140))) for c in _corners)
_ok("a square in the picture has four corners, right to half a pixel", len(_corners) == 4 and _far < 0.6, (len(_corners), round(_far, 2)))
_rough = [[63, 83], [97, 43], [257, 37], [262, 283], [58, 277]]
_out = run("rough corners become the exact outline", "kit_mesh_from_outline", name="SM_Badge_Body", asset_name="Badge2", points_px=_rough, snap_px=6, at=0.1, thickness=0.1, bevel=0,
           check=lambda r: 5 <= r["corners_found"] <= 6 and _solid("SM_Badge_Body")[0] == 0)
_m = 2.4 / 240
_want = [(60 - 160) * _m, (260 - 160) * _m, 0.0, 240 * _m]
_got = _out["bounds_m"]
_ok("and lie where the picture shows them", max(abs(_got["min"][0] - _want[0]), abs(_got["max"][0] - _want[1]), abs(_got["min"][2] - _want[2]), abs(_got["max"][2] - _want[3])) < 1.1 * _m, _got)
_st = H["kit_mesh_from_outline"](name="SM_Half", asset_name="Badge2", points_px=[[63, 83], [97, 43], [257, 37], [262, 160], [58, 160]], snap_px=6, straight=[3], bevel=0)
_ok("a side another part hides stays where it was put", abs(min(v.co.z for v in bpy.data.objects["SM_Half"].data.vertices) + bpy.data.objects["SM_Half"].location.z - 120 * _m) < 0.3 * _m, _st.get("error"))
run("a round body from an outline", "kit_mesh_from_outline", name="SM_Badge_Bulge", asset_name="Badge2", points_px=[[100, 80], [220, 80], [220, 140], [100, 140]], profile="round", at=-0.3, thickness=0.3,
    check=lambda r: _solid("SM_Badge_Bulge")[0] == 0 and abs(r["bounds_m"]["min"][1] + 0.45) < 0.03 and r["tris"] < 60)
run("regions of a paint inside a rough line", "kit_mesh_from_outline", name="SM_Badge_Sign", asset_name="Badge2", trace=_red["paint"], inside_px=[[90, 70], [230, 70], [230, 150], [90, 150]], divide=False, at=0.0, thickness=0.02,
    check=lambda r: r["regions"] == [_red["id"]] and r["tris"] == 12)
run("a plate divided like the picture", "kit_mesh_from_outline", name="SM_Badge_All", asset_name="Badge2", trace="all", at=0.5, thickness=0.05, check=lambda r: len(r["materials"]) == 4 and _solid("SM_Badge_All")[0] == 0)
_tilt = H["kit_mesh_from_outline"](name="SM_Swept", points=[[0.5, 0], [1.5, 0], [1.5, 1]], thickness=0.02, bevel=0, tilt=[0.5, 0])
_ok("a plate sweeps back", _tilt["bounds_m"]["max"][1] - _tilt["bounds_m"]["min"][1] > 0.5, _tilt.get("bounds_m"))
for _n in ("SM_Half", "SM_Badge_Bulge", "SM_Badge_Sign", "SM_Badge_All", "SM_Swept"):
    bpy.data.objects.remove(bpy.data.objects[_n], do_unlink=True)
_bare = run("the bare shape is not the design: colours missing", "kit_ref_compare_look", asset_name="Badge2", objects=["SM_Badge_Body"],
            check=lambda r: r["outline"] > 0.98 and not r["pass"] and any(f["what"] == "wrong colour" and f["object"] == "SM_Badge_Body" for f in r["fix"]))
run("paint from the picture", "kit_material_from_ref", objects=["SM_Badge_Body"], asset_name="Badge2", texture_px=512, glow=[next(p["paint"] for p in _tr["largest"] if p["color"].startswith("#F"))],
    check=lambda r: os.path.isfile(r["texture"]["color"]) and os.path.isfile(r["texture"]["glow"]) and len(bpy.data.objects["SM_Badge_Body"].data.materials) == 1)
run("now it is the design: outline, colours and lines", "kit_ref_compare_look", asset_name="Badge2", objects=["SM_Badge_Body"], check=lambda r: r["pass"] and r["look"] > 0.97 and r["lines"] > 0.9)
_z = run("one place enlarged beside the model, with pixel numbers", "kit_ref_compare_look", asset_name="Badge2", objects=["SM_Badge_Body"], zoom_px=[90, 70, 150, 130], check=lambda r: os.path.isfile(r["zoom"]) and r["enlarged"] == 12.0)
_im = bpy.data.images.load(_z["zoom"])
_px = _np.empty(_im.size[0] * _im.size[1] * 4, _np.float32)
_im.pixels.foreach_get(_px)
_px = _px.reshape(_im.size[1], _im.size[0], 4)[::-1]
_spots = {x: _px[606, x, :3] for x in (66, 190, 640, 794, 918, 1368)}
_ok("both sides show the red field at the same place", _im.size[0] == 1448 and all((c[0] > 2.5 * c[1]) == (x not in (66, 794)) for x, c in _spots.items()), {x: c.round(2).tolist() for x, c in _spots.items()})
bpy.data.objects["SM_Badge_Body"].location.x += 0.4
run("moved aside it is not, and the places are named in pixels of the picture", "kit_ref_compare_look", asset_name="Badge2", objects=["SM_Badge_Body"],
    check=lambda r: not r["pass"] and any("nothing there" in f["what"] for f in r["fix"]) and any("sticks out" in f["what"] and 258 <= f["box_px"][0] <= 262 and 298 <= f["box_px"][2] <= 302 for f in r["fix"]))
bpy.data.objects["SM_Badge_Body"].location.x -= 0.4
run("the photo itself as paint", "kit_material_from_ref", objects=["SM_Badge_Body"], asset_name="Badge2", source="picture", texture_px=256, check=lambda r: r["source"] == "picture")
run("also the photo passes", "kit_ref_compare_look", asset_name="Badge2", objects=["SM_Badge_Body"], check=lambda r: r["pass"])
_refused("trace without a picture is refused", "kit_ref_trace", asset_name="NothingHere")
_refused("an unknown region is refused", "kit_mesh_from_outline", name="SM_X", asset_name="Badge2", trace="P999", divide=False)
_refused("an unknown light is refused", "kit_ref_compare_look", asset_name="Badge2", light="sunny")


# a cartoon: white body on a pale ground, a dark line round it
def _paint_cartoon(path):
    k, n = 4, 280
    y, x = _np.mgrid[0:n * k, 0:n * k] / k + 0.5 / k
    img = _np.empty((n * k, n * k, 3), _np.float32)
    img[:] = (0.925, 0.95, 0.97)
    r = _np.hypot((x - 140) / 70.0, (y - 140) / 105.0)
    line = _np.hypot((x - 140) / 65.0, (y - 140) / 100.0)
    img[r < 1] = (0.11, 0.10, 0.13)
    img[line < 1] = (0.96, 0.96, 0.94)
    img[(line < 1) & (abs(y - 100) < 9)] = (0.98, 0.72, 0.10)
    img = img.reshape(n, k, n, k, 3).mean(axis=(1, 3))
    im = bpy.data.images.new("cartoon", width=n, height=n)
    px = _np.ones((n, n, 4), _np.float32)
    px[..., :3] = img[::-1]
    im.pixels.foreach_set(px.ravel())
    im.filepath_raw, im.file_format = path, "PNG"
    im.save()
    bpy.data.images.remove(im)


def _back_light(name):
    """Mean brightness of the paint on the faces that look away from the picture's camera."""
    ob = bpy.data.objects[name]
    im = next(n.image for n in ob.active_material.node_tree.nodes if n.type == "TEX_IMAGE" and "Color" in n.image.name)
    w, h = im.size
    px = _np.empty(w * h * 4, _np.float32)
    im.pixels.foreach_get(px)
    px, uv, got = px.reshape(h, w, 4), ob.data.uv_layers.active.data, []
    for p in ob.data.polygons:
        if p.normal.y > 0.2:
            u = [sum(uv[i].uv[k] for i in p.loop_indices) / p.loop_total for k in (0, 1)]
            got.append(float(px[min(h - 1, int(u[1] * h)), min(w - 1, int(u[0] * w)), :3].mean()))
    return sum(got) / len(got)


_clear()
_toon_png = os.path.join(_badge_dir, "cartoon.png")
_paint_cartoon(_toon_png)
H["kit_ref_measure"](asset_name="Egg", view="FRONT", image_path=_toon_png, height_m=2.1, axis_px=140)
_eg = H["kit_ref_trace"](asset_name="Egg")
H["kit_mesh_from_outline"](name="SM_Egg", asset_name="Egg", points_px=[[140 + 72 * math.cos(a), 140 + 108 * math.sin(a)] for a in [i * math.pi / 6 for i in range(12)]], snap_px=5, profile="round", thickness=1.3)
_gold = [p["paint"] for p in _eg["paints"] if int(p["color"][1:3], 16) > 230 and int(p["color"][5:7], 16) < 90]
_e1 = run("paint of a cartoon: its line stays off the back", "kit_material_from_ref", objects=["SM_Egg"], asset_name="Egg", texture_px=512, glow=_gold, check=lambda r: r["contour"]["parts"] == 1 and r["contour"]["left_out"] == "on the back")
_ok("the back of a white body is white", _back_light("SM_Egg") > 0.8, _back_light("SM_Egg"))
run("a white body on a pale ground is no hole", "kit_ref_compare_look", asset_name="Egg", objects=["SM_Egg"], check=lambda r: r["pass"] and r["outline"] > 0.98 and r["colour"] > 0.95)
run("painted again without the line", "kit_material_from_ref", objects=["SM_Egg"], asset_name="Egg", texture_px=512, glow=_gold, contour="drop", check=lambda r: r["contour"]["left_out"] == "everywhere")
_im = next(n.image for n in bpy.data.objects["SM_Egg"].active_material.node_tree.nodes if n.type == "TEX_IMAGE" and "Color" in n.image.name)
_ok("the file keeps the new paint, not the first one", bytes(_im.packed_file.data) == open(_e1["texture"]["color"], "rb").read())
_refused("an unknown contour is refused", "kit_material_from_ref", objects=["SM_Egg"], asset_name="Egg", contour="maybe")
run("cartoon look on top", "kit_theme_look", theme="cartoon", obj_names=["SM_Egg"], action="apply", outline=True)
_nt = bpy.data.objects["SM_Egg"].material_slots[0].material.node_tree
_ok("what shines keeps shining in a cartoon look", any("Glow" in getattr(getattr(q.from_node, "image", None), "name", "") and q.to_node.type != "BSDF_PRINCIPLED" for q in _nt.links))
H["kit_create_primitive"](name="SM_Spike", shape="cone", size=(0.1, 0.1, 1.0), segments=4)
_sp = bpy.data.objects["SM_Spike"]
_h0 = _sp.dimensions.z
run("outline of a sharp tip", "kit_theme_look", theme="cartoon", obj_names=["SM_Spike"], action="apply", outline=True)
bpy.context.view_layer.update()
_t0 = _sp.modifiers["KIT_Outline"].thickness
_ok("the line does not shoot out at a tip", _sp.evaluated_get(bpy.context.evaluated_depsgraph_get()).dimensions.z - _h0 < 5 * _t0, (_sp.evaluated_get(bpy.context.evaluated_depsgraph_get()).dimensions.z - _h0, _t0))
run("and is taken off again", "kit_theme_look", obj_names=["SM_Spike"], action="remove", check=lambda r: "KIT_Outline" not in _sp.modifiers and "KIT_Outline" not in _sp.vertex_groups)

_clear()
H["kit_create_primitive"](name="SM_Fine", shape="box", size=1)
_bf = _bmesh.new()
_bf.from_mesh(bpy.data.objects["SM_Fine"].data)
_bmesh.ops.subdivide_edges(_bf, edges=_bf.edges, cuts=7, use_grid_fill=True)
_bf.to_mesh(bpy.data.objects["SM_Fine"].data)
_bf.free()
H["kit_create_primitive"](name="SM_Within", shape="sphere", size=0.4, location=(0, 0, 0.3))
run("only counted: nothing changes", "kit_mesh_optimize", objects=["SM_Fine"], dry_run=True, check=lambda r: r["tris_after"] == 12 and len(bpy.data.objects["SM_Fine"].data.polygons) > 100)
run("a finely divided box becomes 12 triangles, what it hides is named", "kit_mesh_optimize", check=lambda r: r["objects"]["SM_Fine"][1] == 12 and r["never_seen"] == ["SM_Within"])
_clear()
H["kit_create_primitive"](name="SM_Ball", shape="sphere", size=1, segments=48)
_b0 = len(bpy.data.objects["SM_Ball"].data.polygons)
run("a ball far away needs few triangles", "kit_mesh_optimize", objects=["SM_Ball"], seen_px=100, check=lambda r: r["tris_after"] < 0.45 * r["tris_before"])
run("a budget is met and says what it cost", "kit_mesh_optimize", objects=["SM_Ball"], target_tris=120, keep_original=True, check=lambda r: r["under_budget"] and r["change_px"] >= 1 and "SM_Ball_Full" in bpy.data.objects)
_clear()
H["kit_curve_tube"](name="SM_Limb", points=[[0, 0, 0], [0, 0, 0.4], [0, 0, 0.5], [0, 0, 0.6], [0, 0, 1]], sizes=[0.2] * 5, sides=8)
H["kit_rig_build_armature"](armature_name="ARM_Limb", bones=[{"name": "a", "head": [0, 0, 0], "tail": [0, 0, 0.5]}, {"name": "b", "head": [0, 0, 0.5], "tail": [0, 0, 1], "parent": "a", "use_connect": True}],
                            bind_meshes=[{"mesh_name": "SM_Limb", "bind_mode": "SMOOTH"}])
_limb = bpy.data.objects["SM_Limb"]
_rings = lambda: sorted({round((_limb.matrix_world @ v.co).z, 2) for v in _limb.data.vertices})
_r0 = _rings()
H["kit_mesh_optimize"](objects=["SM_Limb"])
_ok("the rings at a joint stay", {0.4, 0.5, 0.6} <= set(_rings()), (_r0, _rings()))

# drawn effects: new shapes in every drawing, plays by itself
_clear()
for _kind, _sec in (("campfire", 0.25), ("explosion", 0.5), ("slash", 0.3)):
    run(f"drawn effect {_kind}", "kit_fx_drawn", kind=_kind, name=f"FX_{_kind}", size=1, seconds=_sec, look="cel" if _kind != "slash" else "ink", check=lambda r, k=_kind: r["drawings"] >= 3 and f"FX_{k}" in bpy.data.objects)


def _fx_verts(name, frame):
    _sc.frame_set(frame)
    ev = bpy.data.objects[name].evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    n = len(me.vertices)
    ev.to_mesh_clear()
    return n


_fr = [_fx_verts("FX_campfire", f) for f in (1, 2, 3, 5)]
_ok("two frames show one drawing, the next one is new", _fr[0] == _fr[1] and _fr[2] != _fr[0] and min(_fr) > 100, _fr)
run("drawn effects are listed", "kit_fx_drawn", action="list", check=lambda r: len(r["effects"]) == 3)
run("and removed", "kit_fx_drawn", action="remove", name="FX_slash", check=lambda r: "FX_slash" not in bpy.data.objects)
_refused("an unknown effect lists the known ones", "kit_fx_drawn", kind="earthquake")
_bounces = _sc.cycles.diffuse_bounces if hasattr(_sc, "cycles") else None
run("even white light for painted models", "kit_light_rig", preset="painted", check=lambda r: r["preset"] == "painted" and (_bounces is None or _sc.cycles.diffuse_bounces == 0))
run("another mood gives the soft light between things back", "kit_light_rig", preset="product", check=lambda r: _bounces is None or _sc.cycles.diffuse_bounces == _bounces)

fails = [r for r in results if not r[1]]
print(f"SMOKE_SUMMARY total={len(results)} pass={len(results)-len(fails)} fail={len(fails)}")
for f in fails:
    print("  FAILED:", f[0])
