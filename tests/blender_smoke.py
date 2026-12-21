"""Headless smoke test: calls every kit_* handler inside a real Blender.
Run:  blender --background --factory-startup --python tests/blender_smoke.py
Prints one PASS/FAIL line per call and SMOKE_SUMMARY at the end. Not collected by unittest.
"""
import os, sys, json, tempfile, traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "mcp", "blender_kit_mcp"))
os.environ.setdefault("LOCALAPPDATA", tempfile.mkdtemp(prefix="bk_smoke_"))

import bpy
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
            check=lambda r: len(r["wheels"]) == 4 and abs(r["dimensions_m"][1] - 4.0) < 0.05)
_parts = ([_hull["object"]] + _hull["wheels"]) if _hull else []
run("render_mask_compare blockout passes gates", "kit_render_mask_compare", asset_name="SmokeRef", objects=_parts,
    check=lambda r: r["pass"] and min(v["iou"] for v in r["views"].values()) > 0.95)
run("mesh_from_silhouettes arch-free", "kit_mesh_from_silhouettes", asset_name="SmokeRef", name="SM_SmokeRef_Full",
    cutouts=_arches, fill_cutouts=True)
_loft = run("mesh_loft_sections fit + arches", "kit_loft_sections", name="SM_SmokeRef_Body", source_obj="SM_SmokeRef_Full",
            stations=24, ring_points=16, cutouts=_arches, check=lambda r: r["quads_pct"] == 100.0 and len(r["cutters"]) == 2)
if _loft and _hull:
    bpy.data.objects["SM_SmokeRef_Full"].hide_render = True
    run("render_mask_compare smooth body passes gates", "kit_render_mask_compare", asset_name="SmokeRef",
        objects=[_loft["object"]] + _hull["wheels"], check=lambda r: r["pass"])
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

fails = [r for r in results if not r[1]]
print(f"SMOKE_SUMMARY total={len(results)} pass={len(results)-len(fails)} fail={len(fails)}")
for f in fails:
    print("  FAILED:", f[0])
