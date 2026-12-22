"""
Blender-Kit v3.0 Native Creation, SubD, Node-Graph, Bake, Rigging, Export & Multi-Agent Swarm MCP Server.
Exposes all 20 context-free native handlers over JSON-RPC to Blender's main-thread server:
1.  session_manage             -> kit_session_manage
2.  workflow_checkpoint        -> kit_checkpoint
3.  mesh_create_primitive      -> kit_create_primitive
4.  mesh_bmesh_edit            -> kit_bmesh_edit
5.  mesh_subd_and_loops        -> kit_subd_and_loops
6.  mesh_compile_target        -> kit_compile_target
7.  mesh_transform_and_assemble-> kit_transform_and_assemble
8.  mesh_modifier              -> kit_modifier
9.  curve_create_tube          -> kit_curve_tube
10. node_graph_build           -> kit_node_graph_build
11. uv_unwrap_and_pack         -> kit_uv_unwrap
12. material_apply_preset      -> kit_material_preset
13. bake_maps                  -> kit_bake_maps
14. surface_add_gleam_effect   -> kit_add_gleam_effect
15. rig_build_armature         -> kit_rig_build_armature
16. anim_pro_motion            -> kit_pro_motion
17. mesh_clean_and_strip_shells-> kit_clean_and_strip_shells
18. topo_optimize_quads_to_tris-> kit_optimize_quads_to_tris
19. audit_run_isolated         -> kit_audit_run_isolated
20. export_asset               -> kit_export_asset
"""
import json
import os
import socket
from pathlib import Path
from typing import Any, Dict, List, Optional
try:
    from mcp.server.mcpserver import MCPServer as FastMCP
except ImportError:
    from mcp.server.fastmcp import FastMCP

try:
    from . import skill_gateway as _skill_gateway
except ImportError:
    import skill_gateway as _skill_gateway

_SERVER_INSTRUCTIONS = (
    "Blender-Kit v4.3 Skill Gateway is active. For ANY Blender 3D task (even without typing /blender): "
    "1) Call skill_gateway(prompt=<user request>, has_reference=<true when the user attached or linked an image>) "
    "BEFORE any mutating Blender tool. It classifies the request, loads the SKILL.md rules and returns a stage_token, "
    "plus `constraints` and `also_mentioned`: record those in brief.md; they never switch the stage. "
    "2) For a new asset, show a blockout with look() in your first reply and ask at most one question after it. "
    "3) Follow the loaded skill's Hard rules and run audit_run_isolated() before export_asset(). "
    "4) Never enable Meshy/Tripo extensions unless the user explicitly asks."
)

mcp = FastMCP("blender-kit-mcp", instructions=_SERVER_INSTRUCTIONS)

BLENDER_HOST = os.environ.get("BLENDER_HOST", "127.0.0.1")
BLENDER_PORT = int(os.environ.get("BLENDER_PORT", "9876"))
ADDON_PATH = Path(__file__).resolve().parent / "addon.py"


def _sync_gateway_mode_from_blender() -> None:
    """Sync Skill Gateway mode (strict | balanced | off) from Blender's N-panel if reachable."""
    try:
        info = _send_blender_command("get_addon_info", {})
        res = info.get("result") if isinstance(info, dict) else None
        if isinstance(res, dict) and res.get("gateway_mode") in ("strict", "balanced", "off"):
            _skill_gateway.set_gateway_mode(res["gateway_mode"])
    except Exception:
        pass


def _send_blender_command(cmd_type: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    payload = json.dumps({"type": cmd_type, "params": params or {}}).encode("utf-8")
    with socket.create_connection((BLENDER_HOST, BLENDER_PORT), timeout=90.0) as sock:
        sock.sendall(payload)
        chunks: List[bytes] = []
        while True:
            data = sock.recv(65536)
            if not data:
                break
            chunks.append(data)
            try:
                return json.loads(b"".join(chunks).decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                continue
    return {"status": "error", "message": "Empty response from Blender"}


def _call_native(
    cmd_type: str,
    params: Dict[str, Any],
    tool_name: Optional[str] = None,
    stage_token: Optional[str] = None,
) -> Dict[str, Any]:
    """Enforce the Skill Gateway (synced with Blender N-panel), then send structured JSON to Blender."""
    tname = tool_name or cmd_type
    if tname not in _skill_gateway._ALWAYS_ALLOWED_TOOLS:
        _sync_gateway_mode_from_blender()
    gate = _skill_gateway.check_tool_allowed(tname, stage_token=stage_token)
    if not gate.get("allowed", True):
        return {"status": "error", "code": gate.get("code", "SKILL_GATE_REQUIRED"), "message": gate.get("message", "Blocked by Skill Gateway")}

    clean_params = {k: v for k, v in params.items() if v is not None or k in ("obj_name", "material_name")}
    resp = _send_blender_command(cmd_type, clean_params)
    if resp.get("status") == "error" and "Unknown command type" in str(resp.get("message", "")):
        boot_code = (
            f"import importlib.util, sys\n"
            f"spec = importlib.util.spec_from_file_location('blender_kit_addon', {repr(str(ADDON_PATH))})\n"
            f"mod = importlib.util.module_from_spec(spec)\n"
            f"spec.loader.exec_module(mod)\n"
            f"mod.install_native_handlers_on_running_server()\n"
        )
        _send_blender_command("execute_code", {"code": boot_code})
        resp = _send_blender_command(cmd_type, clean_params)
    out = resp.get("result", resp)
    if gate.get("gateway_notice") and isinstance(out, dict):
        out.setdefault("gateway_notice", gate["gateway_notice"])
    return out


@mcp.tool()
def skill_gateway(
    prompt: str = "",
    skill_name: Optional[str] = None,
    action: str = "enter",
    target_mode: str = "game_realtime",
    swarm_mode: str = "auto",
    gateway_mode: Optional[str] = None,
    result: str = "PASS",
    notes: str = "",
    has_reference: bool = False,
) -> Dict[str, Any]:
    """
    Skill Gateway entry point: call BEFORE mutating Blender to classify the request with intents.md,
    load the matching SKILL.md rules and acquire a stage_token. Set has_reference=True when the user
    attached or linked a reference image (a modeling request then starts with blender-ref).
    Returns constraints (tri budget, engine, theme) and also_mentioned intents for brief.md.
    Actions: 'enter' (default), 'complete', 'status', 'set_mode'.
    """
    act = (action or "enter").lower()
    if act == "status":
        return _skill_gateway.get_gateway_status()
    if act == "set_mode":
        return _skill_gateway.set_gateway_mode(gateway_mode or "balanced")
    if act == "complete":
        return _skill_gateway.complete_stage(result=result, notes=notes)
    return _skill_gateway.enter_stage(
        prompt=prompt,
        skill_name=skill_name,
        target_mode=target_mode,
        swarm_mode=swarm_mode,
        gateway_mode=gateway_mode,
        has_reference=has_reference,
    )


@mcp.tool()
def skill_list() -> Dict[str, Any]:
    """List all installed Blender-Kit skills (22), descriptions, and recommended MCP tools."""
    return _skill_gateway.list_skills()


@mcp.tool()
def skill_read(skill_name: str, reference_file: Optional[str] = None) -> Dict[str, Any]:
    """Read a Blender-Kit SKILL.md or one of its references/ or variants/ Markdown files."""
    return _skill_gateway.read_skill(skill_name=skill_name, reference_file=reference_file)


@mcp.tool()
def session_manage(
    action: str = "init",
    asset_name: str = "Scene",
    target_mode: str = "game_realtime",
    agent_role: str = "orchestrator",
    lease_prefixes: Optional[List[str]] = None,
    keep_last: int = 5,
    enforce_tokens: Optional[bool] = None,
    part_spec: Optional[List[Dict[str, Any]]] = None,
    landmark_graph: Optional[Dict[str, List[float]]] = None,
    caller_role: Optional[str] = None,
    lease_token: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Manage the OS App-Data Session Vault, 5-role swarm datablock leases (with opaque lease_tokens),
    and structured Swarm Board state (PartSpec & Landmark Graph).
    Actions: 'init', 'acquire_lease', 'release_lease', 'reset_leases', 'prune_checkpoints',
    'set_part_spec', 'set_landmark_graph', 'get_swarm_board', 'get_state'.
    """
    payload: Dict[str, Any] = {
        "action": action,
        "asset_name": asset_name,
        "target_mode": target_mode,
        "agent_role": agent_role,
        "lease_prefixes": lease_prefixes,
        "keep_last": keep_last,
        "enforce_tokens": enforce_tokens,
        "part_spec": part_spec,
        "landmark_graph": landmark_graph,
    }
    if caller_role is not None:
        payload["caller_role"] = caller_role
    if lease_token is not None:
        payload["lease_token"] = lease_token
    return _call_native("kit_session_manage", payload, tool_name="session_manage")


@mcp.tool()
def workflow_checkpoint(
    asset_name: str = "Scene",
    tag: str = "pre_edit",
    keep_last: int = 5,
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """Save a non-destructive .blend checkpoint into the OS App-Data Session Vault."""
    return _call_native(
        "kit_checkpoint",
        {"asset_name": asset_name, "tag": tag, "keep_last": keep_last, "agent_role": agent_role},
    )


@mcp.tool()
def mesh_create_primitive(
    name: str,
    shape: str = "box",
    location: List[float] = [0.0, 0.0, 0.0],
    rotation_deg: List[float] = [0.0, 0.0, 0.0],
    size: List[float] = [1.0, 1.0, 1.0],
    segments: int = 12,
    bevel_width: float = 0.0,
    bevel_segments: int = 1,
    origin_at_bottom: bool = True,
    collection_name: Optional[str] = None,
    parent_name: Optional[str] = None,
    bone_name: Optional[str] = None,
    target_mode: str = "game_realtime",
    smooth_shading: Optional[bool] = None,
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """
    Create a parametric 3D mesh natively inside Blender.
    Supported shapes: 'box', 'cylinder', 'cone', 'pyramid', 'sphere', 'icosphere',
    'capsule', 'torus', 'blade_foil', 'arch', 'crystal_shard', 'starburst_glint', 'fang', 'spike'.
    """
    return _call_native(
        "kit_create_primitive",
        {
            "name": name,
            "shape": shape,
            "location": location,
            "rotation_deg": rotation_deg,
            "size": size,
            "segments": segments,
            "bevel_width": bevel_width,
            "bevel_segments": bevel_segments,
            "origin_at_bottom": origin_at_bottom,
            "collection_name": collection_name,
            "parent_name": parent_name,
            "bone_name": bone_name,
            "target_mode": target_mode,
            "smooth_shading": smooth_shading,
            "agent_role": agent_role,
        },
    )


@mcp.tool()
def mesh_bmesh_edit(
    obj_name: str,
    operation: str = "bevel",
    selector: str = "sharp",
    indices: Optional[List[int]] = None,
    offset: float = 0.03,
    segments: int = 1,
    profile: float = 0.5,
    angle_deg: float = 30.0,
    translation: List[float] = [0.0, 0.0, 0.0],
    along_normal: float = 0.0,
    scale: List[float] = [1.0, 1.0, 1.0],
    thickness: float = 0.04,
    depth: float = 0.0,
    axis: str = "Z",
    taper_factor: float = 0.0,
    twist_deg: float = 0.0,
    plane_co: List[float] = [0.0, 0.0, 0.5],
    plane_no: List[float] = [0.0, 0.0, 1.0],
    clear_inner: bool = False,
    clear_outer: bool = False,
    lathe_profile_pts: Optional[List[List[float]]] = None,
    lathe_steps: int = 16,
    lathe_angle_deg: float = 360.0,
    offset_type: str = "OFFSET",
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """
    Run native context-free BMesh modeling operations on any mesh:
    'bevel', 'extrude', 'inset', 'subdivide_edges', 'bisect', 'taper_twist', 'spin_lathe', 'symmetrize'.
    Bevel offset_type: 'OFFSET' (metres, default), 'WIDTH', 'DEPTH', 'ABSOLUTE', or 'PERCENT'
    (offset = percent of each adjacent edge, so the result does not depend on object size).
    """
    return _call_native(
        "kit_bmesh_edit",
        {
            "obj_name": obj_name,
            "operation": operation,
            "selector": selector,
            "indices": indices,
            "offset": offset,
            "segments": segments,
            "profile": profile,
            "angle_deg": angle_deg,
            "translation": translation,
            "along_normal": along_normal,
            "scale": scale,
            "thickness": thickness,
            "depth": depth,
            "axis": axis,
            "taper_factor": taper_factor,
            "twist_deg": twist_deg,
            "plane_co": plane_co,
            "plane_no": plane_no,
            "clear_inner": clear_inner,
            "clear_outer": clear_outer,
            "lathe_profile_pts": lathe_profile_pts,
            "lathe_steps": lathe_steps,
            "lathe_angle_deg": lathe_angle_deg,
            "offset_type": offset_type,
            "agent_role": agent_role,
        },
    )


@mcp.tool()
def mesh_subd_and_loops(
    obj_name: str,
    action: str = "add_holding_loops",
    selector: str = "sharp",
    edge_indices: Optional[List[int]] = None,
    offset: Optional[float] = None,
    crease_value: float = 1.0,
    bevel_weight: float = 1.0,
    subd_levels: int = 2,
    render_levels: int = 3,
    angle_deg: float = 30.0,
    offset_percent: float = 8.0,
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """
    Author Subdivision Surface control cages in pure BMesh:
    Actions: 'add_holding_loops' (2-seg profile-1.0 support loops), 'set_crease',
    'set_bevel_weight', 'bridge_loops', 'grid_fill', 'setup_subsurf'.
    Holding loops sit offset_percent of each adjacent edge from the sharp edge (scale-independent);
    pass offset (metres) only to force one absolute distance.
    """
    return _call_native(
        "kit_subd_and_loops",
        {
            "obj_name": obj_name,
            "action": action,
            "selector": selector,
            "edge_indices": edge_indices,
            "offset": offset,
            "crease_value": crease_value,
            "bevel_weight": bevel_weight,
            "subd_levels": subd_levels,
            "render_levels": render_levels,
            "angle_deg": angle_deg,
            "offset_percent": offset_percent,
            "agent_role": agent_role,
        },
    )


@mcp.tool()
def mesh_compile_target(
    obj_name: str,
    target_mode: str = "game_realtime",
    tri_budget: int = 2500,
    subd_levels: int = 2,
    render_levels: int = 3,
    preserve_joint_quads: bool = True,
    joint_radius: float = 0.18,
    joint_landmarks: Optional[List[List[float]]] = None,
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """
    Compile a Universal Quad Control Cage for 'game_realtime', 'film_cinematic' (SubD), or 'dual_cage' (_HP + _LP).
    """
    return _call_native(
        "kit_compile_target",
        {
            "obj_name": obj_name,
            "target_mode": target_mode,
            "tri_budget": tri_budget,
            "subd_levels": subd_levels,
            "render_levels": render_levels,
            "preserve_joint_quads": preserve_joint_quads,
            "joint_radius": joint_radius,
            "joint_landmarks": joint_landmarks,
            "agent_role": agent_role,
        },
    )


@mcp.tool()
def mesh_transform_and_assemble(
    obj_name: str,
    apply_location: bool = False,
    apply_rotation: bool = True,
    apply_scale: bool = True,
    set_origin: Optional[str] = None,
    join_objects: Optional[List[str]] = None,
    assign_materials: Optional[List[str]] = None,
    target_collection: Optional[str] = None,
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """
    Apply transforms in pure BMesh, set origins ('BOTTOM_CENTER', 'GEOMETRY_CENTER', 'WORLD_ORIGIN'),
    join sub-meshes, bind material slots, and organize collections.
    """
    return _call_native(
        "kit_transform_and_assemble",
        {
            "obj_name": obj_name,
            "apply_location": apply_location,
            "apply_rotation": apply_rotation,
            "apply_scale": apply_scale,
            "set_origin": set_origin,
            "join_objects": join_objects,
            "assign_materials": assign_materials,
            "target_collection": target_collection,
            "agent_role": agent_role,
        },
    )


@mcp.tool()
def mesh_modifier(
    obj_name: str,
    action: str = "add",
    mod_type: str = "BEVEL",
    mod_name: Optional[str] = None,
    apply_now: bool = False,
    settings: Optional[Dict[str, Any]] = None,
    recipe: Optional[str] = None,
    stack: Optional[List[Dict[str, Any]]] = None,
    index: Optional[int] = None,
    count: int = 6,
    center: Optional[List[float]] = None,
    axis: str = "Z",
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """
    Model with modifiers, non-destructively. action: add | set | apply | apply_all | remove | move | list | stack | recipe.
    recipe (sizes scale with the object): mirror_x, smooth, hard_surface, shell, array_line, array_ring (count, center,
    axis), rock, voxelize (count = blocks across), lowpoly_facets, bend, twist, taper, lathe, wireframe.
    stack: [{"type": "BEVEL", "name": "...", "settings": {...}}, ...]. Angles in radians, or degrees with a _deg suffix.
    """
    return _call_native(
        "kit_modifier",
        {
            "obj_name": obj_name,
            "action": action,
            "mod_type": mod_type,
            "mod_name": mod_name,
            "apply_now": apply_now,
            "settings": settings or {},
            "recipe": recipe,
            "stack": stack,
            "index": index,
            "count": count,
            "center": center,
            "axis": axis,
            "agent_role": agent_role,
        },
    )


@mcp.tool()
def curve_create_tube(
    name: str,
    points: List[List[float]],
    bevel_depth: float = 0.05,
    bevel_resolution: int = 2,
    resolution_u: int = 8,
    cyclic: bool = False,
    taper_start: float = 1.0,
    taper_end: float = 1.0,
    convert_to_mesh: bool = True,
    collection_name: Optional[str] = None,
    target_mode: str = "game_realtime",
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """Create 3D tubes, cables, pipes, handles, horns, vines, or hair strips from 3D control points."""
    return _call_native(
        "kit_curve_tube",
        {
            "name": name,
            "points": points,
            "bevel_depth": bevel_depth,
            "bevel_resolution": bevel_resolution,
            "resolution_u": resolution_u,
            "cyclic": cyclic,
            "taper_start": taper_start,
            "taper_end": taper_end,
            "convert_to_mesh": convert_to_mesh,
            "collection_name": collection_name,
            "target_mode": target_mode,
            "agent_role": agent_role,
        },
    )


@mcp.tool()
def node_graph_build(
    tree_type: str = "SHADER",
    target_name: str = "MAT_Default",
    nodes: Optional[List[Dict[str, Any]]] = None,
    links: Optional[List[Dict[str, Any]]] = None,
    interface_sockets: Optional[List[Dict[str, Any]]] = None,
    macro: Optional[str] = None,
    clear_existing: bool = True,
    attach_object: Optional[str] = None,
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """
    Declaratively build Shader, Geometry Nodes, or Compositor node graphs with version-safe socket aliases
    or built-in macros ('triplanar_pbr', 'edge_cavity_wear', 'subd_micro_displacement',
    'gn_surface_scatter', 'gn_curve_profile_sweep', 'comp_cinematic_glare_grade').
    Pass attach_object to bind a GN_* Geometry Nodes group onto a mesh/curve object.
    """
    return _call_native(
        "kit_node_graph_build",
        {
            "tree_type": tree_type,
            "target_name": target_name,
            "nodes": nodes,
            "links": links,
            "interface_sockets": interface_sockets,
            "macro": macro,
            "clear_existing": clear_existing,
            "attach_object": attach_object,
            "agent_role": agent_role,
        },
    )


@mcp.tool()
def uv_unwrap_and_pack(
    obj_name: str,
    method: str = "auto_seams",
    seam_angle_deg: float = 55.0,
    island_margin: float = 0.02,
    texture_size: int = 1024,
    target_density_px_per_m: float = 256.0,
    scale_to_target_density: bool = False,
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """
    Mark seams, unwrap and pack UV islands. Methods: 'auto_seams' (angle-based), 'conformal',
    'smart_project', 'cube_project', 'cylinder_project', 'sphere_project', 'zero_bleed_facet_atlas'
    (one padded cell per face, for palette/low-poly). Returns measured texel density and
    out_of_bounds_uvs; scale_to_target_density=True rescales UVs to target_density_px_per_m.
    """
    return _call_native(
        "kit_uv_unwrap",
        {
            "obj_name": obj_name,
            "method": method,
            "seam_angle_deg": seam_angle_deg,
            "island_margin": island_margin,
            "texture_size": texture_size,
            "target_density_px_per_m": target_density_px_per_m,
            "scale_to_target_density": scale_to_target_density,
            "agent_role": agent_role,
        },
    )


@mcp.tool()
def material_apply_preset(
    obj_name: Optional[str] = None,
    preset: str = "stylized_pbr",
    base_color: List[float] = [0.75, 0.25, 0.22],
    secondary_color: List[float] = [0.92, 0.78, 0.65],
    roughness: float = 0.65,
    metallic: float = 0.0,
    emission_strength: float = 0.0,
    material_name: Optional[str] = None,
    bake_to_texture: bool = False,
    texture_size: int = 1024,
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """Create or apply an export-ready Principled BSDF material preset (standalone or bound to obj_name)."""
    return _call_native(
        "kit_material_preset",
        {
            "obj_name": obj_name,
            "preset": preset,
            "base_color": base_color,
            "secondary_color": secondary_color,
            "roughness": roughness,
            "metallic": metallic,
            "emission_strength": emission_strength,
            "material_name": material_name,
            "bake_to_texture": bake_to_texture,
            "texture_size": texture_size,
            "agent_role": agent_role,
        },
    )


@mcp.tool()
def surface_add_gleam_effect(
    obj_name: Optional[str] = None,
    mode: str = "shader_sweep",
    gleam_color: List[float] = [0.85, 0.98, 1.0],
    strength: float = 3.5,
    frame_start: int = 1,
    frame_end: int = 60,
    material_name: Optional[str] = None,
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """Add an animated diagonal gleam sweep ('shader_sweep') or 3D diamond glint ('starburst_mesh')."""
    return _call_native(
        "kit_add_gleam_effect",
        {
            "obj_name": obj_name,
            "mode": mode,
            "gleam_color": gleam_color,
            "strength": strength,
            "frame_start": frame_start,
            "frame_end": frame_end,
            "material_name": material_name,
            "agent_role": agent_role,
        },
    )


@mcp.tool()
def rig_build_armature(
    armature_name: str,
    collection_name: Optional[str] = None,
    bones: Optional[List[Dict[str, Any]]] = None,
    constraints: Optional[List[Dict[str, Any]]] = None,
    bind_meshes: Optional[List[Dict[str, Any]]] = None,
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """
    Create or update an Armature with batch EditBones, PoseBone constraints (IK, COPY_ROTATION, etc.),
    and deterministic ENVELOPE_KDTREE / RIGID_BONE / AUTO_HEAT mesh skinning.
    """
    return _call_native(
        "kit_rig_build_armature",
        {
            "armature_name": armature_name,
            "collection_name": collection_name,
            "bones": bones,
            "constraints": constraints,
            "bind_meshes": bind_meshes,
            "agent_role": agent_role,
        },
    )


@mcp.tool()
def anim_pro_motion(
    armature_name: str,
    clip_name: str = "idle_loop",
    motion_type: str = "overlapping_wave",
    frame_start: int = 1,
    frame_end: int = 48,
    amplitude_deg: float = 12.0,
    phase_step_rad: float = 0.65,
    set_scene_range: bool = False,
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """Author pro animations ('overlapping_wave', 'floating_idle', 'attack_anticipation') on an armature."""
    return _call_native(
        "kit_pro_motion",
        {
            "armature_name": armature_name,
            "clip_name": clip_name,
            "motion_type": motion_type,
            "frame_start": frame_start,
            "frame_end": frame_end,
            "amplitude_deg": amplitude_deg,
            "phase_step_rad": phase_step_rad,
            "set_scene_range": set_scene_range,
            "agent_role": agent_role,
        },
    )


@mcp.tool()
def mesh_clean_and_strip_shells(
    obj_name: str,
    weld_dist: float = 0.0005,
    strip_inner_shells: bool = True,
    shell_ray_dist: float = 0.015,
    flat_shade: bool = True,
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """Weld seams, raycast to strip laminated inner duplicate shells, and clear custom split normals."""
    return _call_native(
        "kit_clean_and_strip_shells",
        {
            "obj_name": obj_name,
            "weld_dist": weld_dist,
            "strip_inner_shells": strip_inner_shells,
            "shell_ray_dist": shell_ray_dist,
            "flat_shade": flat_shade,
            "agent_role": agent_role,
        },
    )


@mcp.tool()
def topo_optimize_quads_to_tris(
    obj_name: str,
    planar_angle_deg: float = 2.5,
    preserve_joint_quads: bool = True,
    joint_radius: float = 0.18,
    triangulate_static: bool = True,
    joint_landmarks: Optional[List[List[float]]] = None,
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """Optimize quads/ngons to game-ready triangles while preserving quad rings at joints."""
    return _call_native(
        "kit_optimize_quads_to_tris",
        {
            "obj_name": obj_name,
            "planar_angle_deg": planar_angle_deg,
            "preserve_joint_quads": preserve_joint_quads,
            "joint_radius": joint_radius,
            "triangulate_static": triangulate_static,
            "joint_landmarks": joint_landmarks,
            "agent_role": agent_role,
        },
    )


@mcp.tool()
def audit_run_isolated(
    audit_type: str = "all",
    target_objects: Optional[List[str]] = None,
    target_mode: str = "game_realtime",
    budget: int = 0,
    armature_name: Optional[str] = None,
    ref_aspect_xz: float = 0.0,
    asset_name: str = "Scene",
    texture_px: int = 1024,
    target_density: float = 256.0,
    agent_role: str = "auditor",
) -> Dict[str, Any]:
    """
    Run context-free read-only audits: 'mesh', 'topology', 'uv' (texel density + 0-1 bounds),
    'visual_match', 'rig', 'anim' (loop closure), 'naming', or 'all'.
    Never reads or mutates bpy.context.selected_objects.
    """
    return _call_native(
        "kit_audit_run_isolated",
        {
            "audit_type": audit_type,
            "target_objects": target_objects,
            "target_mode": target_mode,
            "budget": budget,
            "armature_name": armature_name,
            "ref_aspect_xz": ref_aspect_xz,
            "asset_name": asset_name,
            "texture_px": texture_px,
            "target_density": target_density,
            "agent_role": agent_role,
        },
    )


@mcp.tool()
def bake_maps(
    lp_obj_name: str,
    hp_obj_name: Optional[str] = None,
    maps: Optional[List[str]] = None,
    texture_size: int = 1024,
    cage_extrusion: float = 0.02,
    max_ray_distance: float = 0.0,
    margin: int = 8,
    samples: int = 16,
    asset_name: Optional[str] = None,
    output_dir: Optional[str] = None,
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """
    Bake Cycles PBR maps ('NORMAL', 'AO', 'DIFFUSE', 'ROUGHNESS', 'EMIT') either high-to-low
    (hp_obj_name -> lp_obj_name) or procedural-to-texture into the OS Session Vault, packing images.
    """
    return _call_native(
        "kit_bake_maps",
        {
            "lp_obj_name": lp_obj_name,
            "hp_obj_name": hp_obj_name,
            "maps": maps,
            "texture_size": texture_size,
            "cage_extrusion": cage_extrusion,
            "max_ray_distance": max_ray_distance,
            "margin": margin,
            "samples": samples,
            "asset_name": asset_name,
            "output_dir": output_dir,
            "agent_role": agent_role,
        },
    )


@mcp.tool()
def export_asset(
    objects: List[str],
    asset_name: str = "Asset",
    fmt: str = "GLB",
    output_path: Optional[str] = None,
    options: Optional[Dict[str, Any]] = None,
    require_ship: bool = True,
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """
    Export verified deliverables ('GLB', 'GLTF', 'FBX', 'USD', 'ALEMBIC') inside atomic_context_guard
    with version-safe RNA option filtering and QA SHIP verdict enforcement.
    """
    return _call_native(
        "kit_export_asset",
        {
            "objects": objects,
            "asset_name": asset_name,
            "fmt": fmt,
            "output_path": output_path,
            "options": options,
            "require_ship": require_ship,
            "agent_role": agent_role,
        },
    )


@mcp.tool()
def get_scene_info() -> Dict[str, Any]:
    """Inspect the live Blender scene: version, units, objects, tris, materials, actions, and active swarm leases."""
    return _call_native("kit_get_scene_info", {}, tool_name="get_scene_info")


@mcp.tool()
def get_object_info(obj_name: str) -> Dict[str, Any]:
    """Inspect detailed bounding box, topology counts, modifiers, materials, and vertex groups of one object."""
    return _call_native("kit_get_object_info", {"obj_name": obj_name}, tool_name="get_object_info")


@mcp.tool()
def look(
    mode: str = "angles",
    target: Optional[List[str]] = None,
    views: Optional[List[str]] = None,
    shading: str = "material",
    frame_count: int = 4,
    resolution: int = 384,
    asset_name: str = "Scene",
) -> Dict[str, Any]:
    """
    Capture multi-angle ('front', 'right', 'back', 'left', 'top', 'three_quarter') or animation
    frame-strip ('frames') verification renders into the OS App-Data Session Vault.
    """
    return _call_native(
        "kit_look",
        {
            "mode": mode,
            "target": target,
            "views": views,
            "shading": shading,
            "frame_count": frame_count,
            "resolution": resolution,
            "asset_name": asset_name,
        },
        tool_name="look",
    )


@mcp.tool()
def execute_code(
    code: str,
    agent_role: str = "orchestrator",
    lease_token: Optional[str] = None,
    stage_token: Optional[str] = None,
) -> Dict[str, Any]:
    """Lease-gated Python escape hatch inside Blender (blocked automatically while Phase 1 swarm leases are active)."""
    return _call_native(
        "kit_execute_code",
        {"code": code, "agent_role": agent_role, "lease_token": lease_token},
        tool_name="execute_code",
        stage_token=stage_token,
    )


@mcp.tool()
def ai_extension_status() -> Dict[str, Any]:
    """Check whether optional Meshy AI and Tripo AI extensions are enabled and configured (both OFF by default)."""
    return _call_native("kit_ai_status", {}, tool_name="ai_extension_status")


@mcp.tool()
def generate_3d_start(
    provider: str = "meshy",
    prompt: str = "",
    image_path: Optional[str] = None,
    model: Optional[str] = None,
    pose: Optional[str] = None,
    target_polycount: Optional[int] = None,
    image_paths: Optional[List[Optional[str]]] = None,
    texture_model: Optional[str] = None,
    agent_role: str = "orchestrator",
    stage_token: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Start an optional Meshy AI or Tripo AI generation job (requires explicit opt-in + API key):
    text-to-3D (prompt), image-to-3D (image_path) or multi-view (image_paths).
    Multi-view gives the closest match to a reference object. Meshy: 1-4 images, front first.
    Tripo: [front, left, back, right]; use null for a missing view, front plus at least one more.
    Local files are uploaded (Tripo) or sent as data URIs (Meshy).
    """
    return _call_native(
        "kit_generate_3d_start",
        {
            "provider": provider,
            "prompt": prompt,
            "image_path": image_path,
            "model": model,
            "pose": pose,
            "target_polycount": target_polycount,
            "image_paths": image_paths,
            "texture_model": texture_model,
            "agent_role": agent_role,
        },
        tool_name="generate_3d_start",
        stage_token=stage_token,
    )


@mcp.tool()
def generate_3d_status(provider: str = "meshy", task_id: str = "") -> Dict[str, Any]:
    """Poll status, progress, and GLB download URL of a running Meshy AI or Tripo AI generation task."""
    return _call_native(
        "kit_generate_3d_status",
        {"provider": provider, "task_id": task_id},
        tool_name="generate_3d_status",
    )


@mcp.tool()
def generate_3d_import(
    provider: str = "meshy",
    task_id: str = "",
    model_url: Optional[str] = None,
    asset_name: str = "AI_Asset",
    auto_clean: bool = True,
    target_mode: str = "game_realtime",
    tri_budget: int = 4000,
    agent_role: str = "orchestrator",
    stage_token: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Import a completed Meshy/Tripo GLB into COL_<asset_name> and automatically run
    mesh_clean_and_strip_shells + audit_run_isolated so AI meshes enter the Blender-Kit QA pipeline.
    """
    return _call_native(
        "kit_generate_3d_import",
        {
            "provider": provider,
            "task_id": task_id,
            "model_url": model_url,
            "asset_name": asset_name,
            "auto_clean": auto_clean,
            "target_mode": target_mode,
            "tri_budget": tri_budget,
            "agent_role": agent_role,
        },
        tool_name="generate_3d_import",
        stage_token=stage_token,
    )


@mcp.tool()
def ref_measure(
    asset_name: str,
    view: str,
    image_path: Optional[str] = None,
    length_m: Optional[float] = None,
    width_m: Optional[float] = None,
    height_m: Optional[float] = None,
    facing: Optional[str] = None,
    polygon_px: Optional[List[List[float]]] = None,
    mask_path: Optional[str] = None,
    landmarks_px: Optional[Dict[str, Any]] = None,
    bg_distance: float = 0.08,
    max_px: int = 1024,
) -> Dict[str, Any]:
    """
    Measure one orthographic reference picture (view SIDE, FRONT or TOP): subject mask, metres per pixel,
    real extents and landmarks. Give at least one real size (length_m / width_m / height_m) or measure a view
    that gives it first. facing = where the object's front points in the picture (SIDE: left|right,
    TOP: down|up|left|right). The mask comes from transparency or the background colour; pass polygon_px
    (outline in picture pixels) or mask_path when the background is busy. landmarks_px: {"wheel_front": [x, y],
    "tyre_radius": 95} in picture pixels -> world metres. Writes ref/mask PNGs and ref_match.json.
    """
    return _call_native(
        "kit_ref_measure",
        {
            "asset_name": asset_name, "view": view, "image_path": image_path, "length_m": length_m,
            "width_m": width_m, "height_m": height_m, "facing": facing, "polygon_px": polygon_px,
            "mask_path": mask_path, "landmarks_px": landmarks_px, "bg_distance": bg_distance, "max_px": max_px,
        },
        tool_name="ref_measure",
    )


@mcp.tool()
def ref_setup(
    asset_name: str,
    views: Optional[List[str]] = None,
    opacity: float = 0.5,
    camera_distance: float = 50.0,
    collection: str = "COL_Ref",
    agent_role: str = "orchestrator",
    stage_token: Optional[str] = None,
) -> Dict[str, Any]:
    """Add the measured reference pictures as image empties at real scale, each with a matching ortho camera (CAM_Ref_*)."""
    return _call_native(
        "kit_ref_setup",
        {"asset_name": asset_name, "views": views, "opacity": opacity, "camera_distance": camera_distance,
         "collection": collection, "agent_role": agent_role},
        tool_name="ref_setup",
        stage_token=stage_token,
    )


@mcp.tool()
def mesh_from_silhouettes(
    asset_name: str,
    name: Optional[str] = None,
    views: Optional[List[str]] = None,
    simplify_px: float = 1.0,
    cutouts: Optional[List[Dict[str, Any]]] = None,
    wheels: Optional[List[Dict[str, Any]]] = None,
    symmetric: bool = True,
    collection: Optional[str] = None,
    fill_cutouts: bool = False,
    agent_role: str = "orchestrator",
    lease_token: Optional[str] = None,
    stage_token: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Blockout that matches the measured outlines by construction: the side, front and top outlines are
    extruded and intersected. cutouts: SIDE circles {"center": [x, y, z], "radius": r} (wheel arches) cut
    from the side outline; fill_cutouts=True fills them to a straight sill instead (arch-free body to loft).
    wheels: [{"y", "z", "radius", "width", "track"}] adds a pair of wheels per entry.
    """
    return _call_native(
        "kit_mesh_from_silhouettes",
        {
            "asset_name": asset_name, "name": name, "views": views, "simplify_px": simplify_px,
            "cutouts": cutouts, "wheels": wheels, "symmetric": symmetric, "collection": collection,
            "fill_cutouts": fill_cutouts, "agent_role": agent_role, "lease_token": lease_token,
        },
        tool_name="mesh_from_silhouettes",
        stage_token=stage_token,
    )


@mcp.tool()
def mesh_loft_sections(
    name: str,
    source_obj: Optional[str] = None,
    sections: Optional[List[List[List[float]]]] = None,
    stations: int = 24,
    ring_points: int = 16,
    axis: str = "Y",
    symmetric: bool = True,
    cap_ends: bool = True,
    subd_levels: int = 2,
    shrinkwrap: str = "fit",
    collection: Optional[str] = None,
    fit_iterations: int = 4,
    ring_layout: str = "features",
    cutouts: Optional[List[Dict[str, Any]]] = None,
    crease_sill_edge: bool = True,
    agent_role: str = "orchestrator",
    lease_token: Optional[str] = None,
    stage_token: Optional[str] = None,
) -> Dict[str, Any]:
    """
    All-quad cage lofted through cross-sections of source_obj (or given sections), capped with quad grids.
    shrinkwrap="fit" moves the cage so its SubD surface passes through the source: smooth and close to the
    outlines. ring_layout "features" puts a vertex on the roof and sill corners of every section so loops run
    along those lines. cutouts (wheel arches) become live Boolean cutters after the SubD.
    """
    return _call_native(
        "kit_loft_sections",
        {
            "name": name, "source_obj": source_obj, "sections": sections, "stations": stations,
            "ring_points": ring_points, "axis": axis, "symmetric": symmetric, "cap_ends": cap_ends,
            "subd_levels": subd_levels, "shrinkwrap": shrinkwrap, "collection": collection,
            "fit_iterations": fit_iterations, "ring_layout": ring_layout, "cutouts": cutouts,
            "crease_sill_edge": crease_sill_edge, "agent_role": agent_role, "lease_token": lease_token,
        },
        tool_name="mesh_loft_sections",
        stage_token=stage_token,
    )


@mcp.tool()
def render_mask_compare(
    asset_name: str,
    objects: Optional[List[str]] = None,
    views: Optional[List[str]] = None,
    gates: Optional[Dict[str, float]] = None,
    max_px: int = 640,
    save_diff: bool = True,
) -> Dict[str, Any]:
    """
    Silhouette IoU of the model against each measured reference view, with gates [START] (SIDE 0.92,
    FRONT/TOP 0.88), where it sticks out or falls short, and diff images (grey match, red extra, blue missing).
    Pass the objects that make up the asset (body + wheels); by default all visible meshes except REF_/CUT_.
    """
    return _call_native(
        "kit_render_mask_compare",
        {"asset_name": asset_name, "objects": objects, "views": views, "gates": gates, "max_px": max_px,
         "save_diff": save_diff},
        tool_name="render_mask_compare",
    )


@mcp.tool()
def mesh_reduce_to_budget(
    obj_name: str,
    target_tris: int,
    symmetric: bool = False,
    keep_original: bool = True,
    check_views: bool = True,
    max_px: int = 256,
    agent_role: str = "orchestrator",
    lease_token: Optional[str] = None,
    stage_token: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Decimate a mesh (usually an AI import) to a triangle budget, keeping UVs; keeps a hidden <name>_AIsrc copy
    to bake the original texture from, and reports the outline IoU against the original per view.
    """
    return _call_native(
        "kit_reduce_to_budget",
        {"obj_name": obj_name, "target_tris": target_tris, "symmetric": symmetric, "keep_original": keep_original,
         "check_views": check_views, "max_px": max_px, "agent_role": agent_role, "lease_token": lease_token},
        tool_name="mesh_reduce_to_budget",
        stage_token=stage_token,
    )


@mcp.tool()
def material_recolor(
    obj_name: str,
    mode: str = "hsv",
    hue_shift: float = 0.0,
    saturation: float = 1.0,
    value: float = 1.0,
    color: Optional[List[float]] = None,
    strength: float = 1.0,
    clusters: int = 5,
    material_names: Optional[List[str]] = None,
    agent_role: str = "orchestrator",
    lease_token: Optional[str] = None,
    stage_token: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Recolor an object's materials: hsv (hue shift, saturation, value), tint (multiply by color), replace
    (flat color), or split_by_color (cluster faces by texture colour into flat, separately paintable parts).
    color is [r, g, b] in 0..1 display values.
    """
    return _call_native(
        "kit_material_recolor",
        {"obj_name": obj_name, "mode": mode, "hue_shift": hue_shift, "saturation": saturation, "value": value,
         "color": color, "strength": strength, "clusters": clusters, "material_names": material_names,
         "agent_role": agent_role, "lease_token": lease_token},
        tool_name="material_recolor",
        stage_token=stage_token,
    )

@mcp.tool()
def mesh_sculpt(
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
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """
    Sculpt any mesh with strokes given as data (works headless and with the Blender window open).
    Stroke ops (points = a stroke in world space that snaps to the surface; radius in metres, default 10% of size):
    draw, clay, inflate, deflate, grab (direction), smooth (iterations), flatten, pinch, crease, noise (noise_scale, seed).
    inflate, deflate, smooth and noise without points work on the whole mesh. symmetry_x mirrors the stroke.
    Mesh ops: remesh (voxel_size, default size/64) for even density first, subdivide (levels), symmetrize (side +X or -X).
    """
    return _call_native(
        "kit_sculpt",
        {
            "obj_name": obj_name, "op": op, "points": points, "radius": radius, "strength": strength,
            "falloff": falloff, "direction": direction, "symmetry_x": symmetry_x, "iterations": iterations,
            "voxel_size": voxel_size, "levels": levels, "side": side, "noise_scale": noise_scale, "seed": seed,
            "snap": snap, "agent_role": agent_role,
        },
        tool_name="mesh_sculpt",
    )


@mcp.tool()
def look_apply_theme(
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
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """
    Give objects a theme's look: realistic, stylized, lowpoly, voxel, cartoon, anime, comic or pixel (a custom theme:
    pass its based_on theme). Builds themed copies of the materials (PBR, painted, flat, 3-step toon, 2-tone cel with rim,
    halftone), an inverted-hull outline (width = fraction of the object's size), render settings (EEVEE, view transform,
    film filter, pixel resolution) and an optional light rig. Keeps textures. action: apply | check | remove (restores).
    """
    return _call_native(
        "kit_theme_look",
        {
            "theme": theme, "obj_names": obj_names, "action": action, "outline": outline,
            "outline_width": outline_width, "outline_color": outline_color, "render": render, "engine": engine,
            "pixel_size": pixel_size, "lights": lights, "color": color, "agent_role": agent_role,
        },
        tool_name="look_apply_theme",
    )


@mcp.tool()
def anim_object_motion(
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
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """
    Animate any object without a rig: spin, turntable, bob, float, bounce, squash_stretch, pulse, shake, swing,
    hinge (pivot), orbit (pivot), wobble, pop_in. amount: degrees for turns, metres for moves, a ratio for scale.
    timing: smooth | snappy | twos | threes | stepped | hold (default from theme: realistic smooth, stylized snappy,
    lowpoly snappy, voxel stepped, cartoon snappy, anime twos, comic hold, pixel stepped). Motions on different
    channels stack (spin + bob).
    """
    return _call_native(
        "kit_object_motion",
        {
            "obj_name": obj_name, "motion": motion, "frame_start": frame_start, "frame_end": frame_end,
            "axis": axis, "amount": amount, "timing": timing, "theme": theme, "pivot": pivot, "loop": loop,
            "cycles": cycles, "seed": seed, "clip_name": clip_name, "set_scene_range": set_scene_range,
            "agent_role": agent_role,
        },
        tool_name="anim_object_motion",
    )



def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
