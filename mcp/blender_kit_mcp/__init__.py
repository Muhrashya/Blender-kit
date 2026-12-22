"""
Blender-Kit MCP server: model, look, rig, animate, light, film and render in Blender through 54 tools.
Each tool sends one JSON command to the main-thread server of the Blender add-on, which runs the native handler
of the same job (mesh_modifier -> kit_modifier); handlers/__init__.py holds the full map. The Skill Gateway
(skill_gateway.py) routes a request to its SKILL.md first.
"""
import json
import os
import socket
from pathlib import Path
from typing import Any, Dict, List, Optional, Union
try:
    from mcp.server.mcpserver import MCPServer as FastMCP
except ImportError:
    from mcp.server.fastmcp import FastMCP

try:
    from . import skill_gateway as _skill_gateway
except ImportError:
    import skill_gateway as _skill_gateway

_SERVER_INSTRUCTIONS = (
    "Blender-Kit v4.4 Skill Gateway is active. For ANY Blender 3D task (even without typing /blender): "
    "1) Call skill_gateway(prompt=<user request>, has_reference=<true when the user attached or linked an image>) "
    "BEFORE any mutating Blender tool. It classifies the request, loads the SKILL.md rules and returns a stage_token, "
    "plus `constraints` and `also_mentioned`: record those in brief.md; they never switch the stage. "
    "2) For a new asset, show a blockout with look() in your first reply and ask at most one question after it. "
    "3) Follow the loaded skill's Hard rules. A game asset ends with audit_run_isolated() and export_asset(); a film, "
    "shot or picture ends with camera_shot(action='audit') and render_output(). "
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
    target_mode: Optional[str] = None,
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
    Returns constraints (tri budget, engine, theme, and for film seconds, fps, aspect) and also_mentioned intents
    for brief.md. target_mode: game_realtime | film_cinematic | dual_cage; left out, the words of the prompt decide.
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
    """List all installed Blender-Kit skills (28), descriptions, and recommended MCP tools."""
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
    Project state, and who may change what when several agents work at once. action: init (open the session of this .blend,
    gives its folders), get_state, prune_checkpoints (keep_last), acquire_lease / release_lease / reset_leases (a role
    reserves object names by lease_prefixes; enforce_tokens makes it strict), set_part_spec, set_landmark_graph,
    get_swarm_board. target_mode: game_realtime | film_cinematic | dual_cage. A single agent needs only init and get_state.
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
    size: Union[float, List[float]] = [1.0, 1.0, 1.0],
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
    Make a basic shape as its own object. Metres; X right, Y back, Z up, the front looks to -Y.
    size [width, depth, height] or one number (torus: outer width, outer depth, tube thickness; starburst_glint: width,
    thickness, height). location = the point it STANDS on, in the world, also with parent_name; origin_at_bottom=False makes
    it the centre. rotation_deg turns it about that point. shape: box, cylinder, cone, pyramid, sphere, icosphere, capsule,
    torus, arch (gate with legs), blade_foil, crystal_shard, starburst_glint, fang, spike, figure (a plain standing person as
stand-in, size = height: 1.75). segments = sides of a round shape.
    bevel_width rounds every edge. bone_name binds it fully to that bone. smooth_shading: default on for film_cinematic only.
    Returns bounds_m (lowest and highest corner): compare it with your plan.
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
    offset: Optional[float] = None,
    segments: int = 1,
    profile: float = 0.5,
    angle_deg: float = 30.0,
    translation: List[float] = [0.0, 0.0, 0.0],
    along_normal: float = 0.0,
    scale: List[float] = [1.0, 1.0, 1.0],
    thickness: Optional[float] = None,
    depth: float = 0.0,
    axis: Optional[str] = None,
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
    Change the points and faces of a mesh. Numbers are metres in the object's own space (from its origin); offset and
    thickness left out are a share of its size. Returns how many edges or faces the selector found. operation:
    - bevel: edges sharp (over angle_deg) | all | boundary | top | bottom | vertical | horizontal; offset, segments, profile;
      offset_type OFFSET | WIDTH | DEPTH | ABSOLUTE in metres, PERCENT of each neighbour edge
    - extrude: faces all | top | bottom | front | back | left | right; along_normal metres or translation; scale of the new end
    - inset: faces; thickness, depth (+ out, - in)
    - subdivide_edges: edges; segments = cuts
    - bisect: cut at plane_co across plane_no; clear_outer drops the side plane_no points to, clear_inner the other side
    - taper_twist: along axis; taper_factor -0.5 = half as wide at the far end; twist_deg
    - spin_lathe: REPLACES the mesh by a turned one; lathe_profile_pts [[radius, height], ...], lathe_steps, lathe_angle_deg
    - symmetrize: axis X keeps the +X half and mirrors it over, -X the other half
    indices = exact edges or faces instead of a selector. Holes: mesh_modifier with mod_type BOOLEAN.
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
    Edges and loops of a subdivision (SubD) cage. action: setup_subsurf (Catmull-Clark modifier, subd_levels in the window,
    render_levels in pictures), add_holding_loops (keeps the selected edges tight: two loops at offset_percent of the
    neighbour edges, the same look at any size; offset = fixed metres), set_crease (crease_value 0-1), set_bevel_weight
    (bevel_weight 0-1), bridge_loops (faces between two open rims), grid_fill (quads inside one open rim). selector: sharp
    (over angle_deg) | all | boundary | top | bottom | vertical | horizontal; or edge_indices.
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
    tri_budget: int = 0,
    subd_levels: int = 2,
    render_levels: int = 3,
    preserve_joint_quads: bool = True,
    joint_radius: Optional[float] = None,
    joint_landmarks: Optional[List[List[float]]] = None,
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """
    Turn a finished quad mesh into its final version. game_realtime: clean, merge flat areas, cut into triangles, keep the
    quads round joints, compare with tri_budget (0 = no limit). film_cinematic: SubD with subd_levels / render_levels.
    dual_cage: both, as <name>_HP and <name>_LP, to bake detail from one to the other. The quad mesh is kept, so you can
    change the target later; after edits just compile again. joint_radius: metres (default a tenth of the size) round the
    bones or round joint_landmarks [[x, y, z], ...].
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
    location: Optional[List[float]] = None,
    move: Optional[List[float]] = None,
    rotation_deg: Optional[List[float]] = None,
    scale: Union[float, List[float], None] = None,
    size: Union[float, List[Optional[float]], None] = None,
    stand_on: Union[str, float, None] = None,
    copy_as: Optional[str] = None,
    parent_name: Optional[str] = None,
    new_name: Optional[str] = None,
    delete: Union[bool, str] = False,
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """
    Place, resize, copy, join, tidy up or delete one object. World metres; placing also works on lamps, cameras and empties.
    - location (its origin), move [dx, dy, dz], rotation_deg [x, y, z], stand_on = object or height it is set down on
    - scale = factor or [x, y, z]; size = [width, depth, height] it shall have, null = keep the proportions
    - copy_as = name for a copy with its parts; everything else in the call then happens to the copy
    - parent_name keeps its place in the world ("" = no parent); new_name renames it; delete = true | "with_children"
    - join_objects melts other meshes into this one; assign_materials = its new list of materials; target_collection
    - set_origin: BOTTOM_CENTER | GEOMETRY_CENTER | WORLD_ORIGIN; the surface does not move
    apply_rotation and apply_scale (on by default) write turn and size into the mesh, so later tools and exports see clean
    numbers; apply_location=True puts the origin to zero. Animated objects keep their transforms. Returns bounds_m.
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
            "location": location,
            "move": move,
            "rotation_deg": rotation_deg,
            "scale": scale,
            "size": size,
            "stand_on": stand_on,
            "copy_as": copy_as,
            "parent_name": parent_name,
            "new_name": new_name,
            "delete": delete,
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
    recipe (sizes fit the object): mirror_x, smooth, hard_surface, shell, array_line, array_ring (count, center, axis), rock,
    voxelize (count = blocks across), lowpoly_facets, bend, twist, taper, lathe, wireframe.
    add: mod_type as in Blender (BEVEL, BOOLEAN, MIRROR, SOLIDIFY, ARRAY, ...) and settings by name; angles in radians, or in
    degrees with a _deg suffix; objects, textures and collections by name. A hole: mod_type="BOOLEAN",
    settings={"object": "CUT_Hole", "operation": "DIFFERENCE"}; the cutter is hidden in renders by itself.
    stack: [{"type": "BEVEL", "name": "...", "settings": {...}}, ...]. apply_now writes it into the mesh.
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
    bevel_depth: Optional[float] = None,
    bevel_resolution: int = 2,
    resolution_u: int = 8,
    cyclic: bool = False,
    taper_start: float = 1.0,
    taper_end: float = 1.0,
    convert_to_mesh: bool = True,
    collection_name: Optional[str] = None,
    target_mode: str = "game_realtime",
    smooth: bool = False,
    sizes: Optional[List[Any]] = None,
    sides: int = 8,
    turn_deg: float = 0.0,
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """
    A tube along points [[x, y, z], ...] in world metres: cable, pipe, handle, rail, horn, vine, tail. bevel_depth = radius
    (default 3 percent of the length). The points are joined by straight pieces; smooth=True runs a soft curve through them
    (resolution_u pieces between two points): use it for handles, cables, horns. bevel_resolution 2 = 8 sides, 4 = 12.
    taper_start / taper_end = radius factor at the ends (1 and 0.05 = a horn). cyclic closes it to a ring.
    convert_to_mesh=False keeps an editable curve.
    sizes = the full width, or [width, depth], at every point: a body from rings - limb, torso, helmet, boot, tail, trunk,
    fish; width as seen from the front, depth front to back (a way that runs front to back: width, height); 0 = a tip.
    sides = corners of the rings (4 = a box, 8 to 12 low poly), turn_deg turns them (4 sides, 45 = an edge in front).
    """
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
            "smooth": smooth,
            "sizes": sizes,
            "sides": sides,
            "turn_deg": turn_deg,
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
    base_color: Union[str, List[float], None] = None,
    secondary_color: Union[str, List[float], None] = None,
    roughness: Optional[float] = None,
    metallic: Optional[float] = None,
    emission_strength: Optional[float] = None,
    material_name: Optional[str] = None,
    scale: float = 1.0,
    wear: float = 0.0,
    dirt: float = 0.0,
    slot: int = 0,
    bake_to_texture: bool = False,
    texture_size: int = 1024,
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """
    Give an object (or only a new material) the surface of a real thing, with pattern, relief and roughness in real size:
    metal_steel, brushed_steel, chrome, aluminium, gold_trim, copper, bronze_old, iron_rusty, painted_metal, car_paint |
    wood_warm, wood_dark, wood_light, bark | stone_slate, marble, concrete, brick, plaster, asphalt, sand, dirt,
    cracked_earth, snow | glass, frosted_glass, window, water, ice, jelly | plastic, plastic_matte, rubber, ceramic,
    paper, cardboard | cotton, denim, wool, velvet, silk, leather | skin, scales, foliage_leaf, grass, moss | bread,
    chocolate, fruit, meat | glow (shows exactly its colour), crystal_glow, neon, screen, lava, hologram | stylized_pbr (own values). Colours "#RRGGBB" or
    linear [r, g, b]; scale of the pattern, wear (rubbed edges) and dirt (corners) 0-1. bake_to_texture makes it exportable.
    """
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
            "scale": scale,
            "wear": wear,
            "dirt": dirt,
            "slot": slot,
            "bake_to_texture": bake_to_texture,
            "texture_size": texture_size,
            "agent_role": agent_role,
        },
    )


@mcp.tool()
def surface_add_gleam_effect(
    obj_name: Optional[str] = None,
    mode: str = "shader_sweep",
    gleam_color: Union[str, List[float]] = "#ECFDFF",
    strength: float = 3.5,
    frame_start: int = 1,
    frame_end: int = 60,
    material_name: Optional[str] = None,
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """
    A shine that passes over an object between frame_start and frame_end. mode: shader_sweep (a diagonal band of light runs
    over its surface; material_name picks one of its materials) | starburst_mesh (a small star flashes at the upper front
    edge, sized to the object). gleam_color "#RRGGBB" or [r, g, b]; strength = brightness.
    """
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
    bind_meshes: Optional[List[Union[str, Dict[str, Any]]]] = None,
    preset: Optional[str] = None,
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """
    Make a skeleton and bind meshes to it. preset="humanoid" | "quadruped" measures the figure in bind_meshes (front to -Y,
    legs apart, any size or style) and places all bones by itself; then anim_pro_motion makes it walk. Or give bones
    [{name, head, tail, parent, ...}] yourself (they also correct single preset bones). constraints: IK, COPY_ROTATION ...
    bind_meshes: names are enough: bodies and cloth bend softly, closed parts on one bone (robots, armour, dolls) stay stiff;
    or {mesh_name, bind_mode RIGID_BONE + bone | ENVELOPE_KDTREE | AUTO_HEAT, max_influences}. They become children of it.
    """
    return _call_native(
        "kit_rig_build_armature",
        {
            "armature_name": armature_name,
            "collection_name": collection_name,
            "bones": bones,
            "constraints": constraints,
            "bind_meshes": bind_meshes,
            "preset": preset,
            "agent_role": agent_role,
        },
    )


@mcp.tool()
def anim_pro_motion(
    armature_name: str,
    clip_name: Optional[str] = None,
    motion_type: str = "overlapping_wave",
    frame_start: int = 1,
    frame_end: Optional[int] = None,
    amplitude_deg: float = 12.0,
    phase_step_rad: float = 0.65,
    set_scene_range: bool = False,
    style: str = "normal",
    to: Optional[List[float]] = None,
    start: Optional[List[float]] = None,
    poses: Optional[List[Dict[str, Any]]] = None,
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """
    Move a skeleton. Bodies on two or four legs (feet never slide): walk, run, sneak (style normal | slow | tired | proud |
    sneaky | heavy | cartoon | run | sprint; to=[x, y, z] really walks there, without it a loop on the spot), idle, jump,
    sit, wave, and poses for everything else: poses=[{"frame": 1}, {"frame": 24, "hand_R": "SM_Cup", "look_at": "SM_Cup",
    "lean": 15, "hold": 8}, ...]. Words of a pose: hips [left, forward, up] m, turn (over 30 the feet step round), lean, tilt, twist deg, head [turn, nod,
    tilt], look_at / hand_L / hand_R = object or [x, y, z] or hang, hip, chest, head, up, side, front, back, wave or
    {"swing", "out", "elbow"}, foot_L / foot_R [left, forward, up, toes up deg], sit = seat height m, take_R / drop_R = object the hand grips / lets go, hold, ease in | out.
    What is not said stays. fly: wing beats for bones named wing_01.L, wing_02.L ... from the shoulder out, with body, legs,
    tail and cape answering (style normal | fast | slow | hover | glide). Chains of bones (tail, snake, cape), floating things:
    overlapping_wave, floating_idle, attack_anticipation (amplitude_deg, phase_step_rad).
    """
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
            "style": style,
            "to": to,
            "start": start,
            "poses": poses,
            "agent_role": agent_role,
        },
    )


@mcp.tool()
def mesh_clean_and_strip_shells(
    obj_name: str,
    weld_dist: Optional[float] = None,
    strip_inner_shells: bool = True,
    shell_ray_dist: Optional[float] = None,
    flat_shade: Optional[bool] = None,
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """
    Repair an imported or messy mesh: weld points closer than weld_dist, remove second skins hidden right under the surface
    (strip_inner_shells, shell_ray_dist), faces without area, loose points and stored normals. Distances in metres; left out
    they are a small share of the object's size. flat_shade true | false; left out the shading stays as it is.
    """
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
    joint_radius: Optional[float] = None,
    triangulate_static: bool = True,
    joint_landmarks: Optional[List[List[float]]] = None,
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """
    Fewer, cleaner triangles for a real-time file: flat areas are merged (planar_angle_deg), the rest is cut into triangles
    (triangulate_static). Quads within joint_radius (metres, default a tenth of the size) of a joint stay, so it bends well:
    the bones of its skeleton, or joint_landmarks [[x, y, z], ...].
    """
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
    target_density: float = 0.0,
    agent_role: str = "auditor",
) -> Dict[str, Any]:
    """
    Check objects without changing them. audit_type: mesh (open or doubled edges, faces with over 4 corners, loose points,
    scale; budget = triangle limit for real-time files, 0 = none), topology, uv (inside 0-1; texel density is only judged when
    target_density px per metre is given, texture_px = picture size), visual_match, rig, anim (loops close), naming, scene
    (ready to render: shots, light, missing files, unbaked physics), or all (mesh, topology, visual_match, and rig with
    armature_name): this one writes the SHIP or NO-SHIP verdict that export_asset asks for.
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
    lp_obj_name: Union[str, List[str]],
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
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """
    Turn materials into pictures: maps 'DIFFUSE' (base colour, also right for metal), 'ROUGHNESS', 'METALLIC', 'NORMAL',
    'AO', 'EMIT', either high-to-low (hp_obj_name -> lp_obj_name) or from the object's own materials (also several).
    apply=True puts one material made of these pictures on the object, ready for any exporter.
    palette=True, for low poly and flat colours: one colour per face, read from the materials (metal and glow too), all in one
    tiny picture and one material; lp_obj_name may then be a list of objects that share it. Needs no UVs.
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
            "apply": apply,
            "palette": palette,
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
    Write objects to a file for another program. fmt: GLB, GLTF, FBX, USD, ALEMBIC, OBJ, STL (millimetres, for 3D printing),
    PLY. Without output_path it lands in blender-out/<asset_name>/export/. options = settings of that exporter by name; what
    this Blender does not know is listed in the answer. Needs a SHIP verdict (audit_run_isolated(audit_type="all")) unless
    require_ship=False. Procedural surfaces do not travel: bake_maps(apply=True) first. Read notes in the answer.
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
    camera: Optional[str] = None,
    frames: Optional[List[int]] = None,
) -> Dict[str, Any]:
    """
    Take pictures to check the work (saved in the OS App-Data Session Vault, plus one sheet with all of them).
    mode: angles (views around the target: front, back, right, left, top, bottom, three_quarter, back_three_quarter,
    or camera names, or "camera"), frames (over time; camera= looks through a shot), shots (storyboard: one picture
    per shot camera). shading: material, rendered (the scene's own engine), solid, wireframe (edge flow), xray (bones
    show). Every picture reports its brightness, so a black or blown-out one is named.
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
            "camera": camera,
            "frames": frames,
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
    holes: str = "auto",
    holes_px: Optional[List[List[List[float]]]] = None,
    axis_px: Optional[float] = None,
    turn_deg: float = 0.0,
    pairs_px: Optional[Dict[str, List[List[float]]]] = None,
) -> Dict[str, Any]:
    """
    Measure one orthographic reference picture of any object (view SIDE, FRONT or TOP): subject mask, metres per
    pixel, real extents and landmarks. Give at least one real size (length_m = front to back, width_m, height_m) or
    measure a view that gives it first. facing = where the object's front points in the picture (SIDE: left|right,
    TOP: down|up|left|right). The mask comes from transparency or the background colour; pass polygon_px
    (outline in picture pixels) or mask_path when the background is busy. holes: auto | keep | fill, for gaps inside
    the outline (keep a mug handle or chair slats open, fill windows and white paint); holes_px adds openings by hand.
    landmarks_px: {"seat_edge": [x, y], "knob_radius": 95} in picture pixels -> world metres. axis_px = picture column of
    the body's own middle, when it holds something on one side. pairs_px, front view: the same point left and right,
    {"shoulder": [[x, y], [x, y]]}: tells whether the figure stands turned a little; with turn_deg (positive = its side on
    the right is nearer) it gives half width x and depth y of every pair, so one picture shows how deep things sit. Writes
    ref/mask PNGs and ref_match.json.
    """
    return _call_native(
        "kit_ref_measure",
        {
            "asset_name": asset_name, "view": view, "image_path": image_path, "length_m": length_m,
            "width_m": width_m, "height_m": height_m, "facing": facing, "polygon_px": polygon_px,
            "mask_path": mask_path, "landmarks_px": landmarks_px, "bg_distance": bg_distance, "max_px": max_px,
            "holes": holes, "holes_px": holes_px, "axis_px": axis_px, "turn_deg": turn_deg, "pairs_px": pairs_px,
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
    """
    Put the pictures measured with ref_measure into the scene as image planes at real size, each with its own straight-on
    camera CAM_Ref_<View>. views: front, side, back, top (default: all measured); opacity 0-1; camera_distance in metres.
    """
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
    round_parts: Optional[List[Dict[str, Any]]] = None,
    symmetric: Union[bool, str] = "auto",
    collection: Optional[str] = None,
    fill_cutouts: bool = False,
    method: str = "auto",
    segments: int = 32,
    wall_m: Optional[float] = None,
    wheels: Optional[List[Dict[str, Any]]] = None,
    agent_role: str = "orchestrator",
    lease_token: Optional[str] = None,
    stage_token: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Blockout that matches the measured outlines by construction, for any object. method hull: the side, front and
    top outlines (separate pieces and see-through gaps included) are extruded and intersected; revolve: one upright
    outline is turned around the vertical axis (vase, lamp, bottle, cup; wall_m makes it hollow); auto picks revolve
    when the top view is a circle. symmetric auto mirrors only what is symmetric in the pictures.
    cutouts: {"view": SIDE|FRONT|TOP, "center": [x, y, z], "radius"} or "size": [a, b] or "points"; fill_cutouts=True
    fills them instead (a plain body to loft). round_parts: [{"name", "axis": X|Y|Z, "center", "radius", "length",
    "mirror"}] adds cylinders (wheels, knobs, legs); wheels: [{"y", "z", "radius", "width", "track"}] is short for pairs.
    """
    return _call_native(
        "kit_mesh_from_silhouettes",
        {
            "asset_name": asset_name, "name": name, "views": views, "simplify_px": simplify_px,
            "cutouts": cutouts, "round_parts": round_parts, "wheels": wheels, "symmetric": symmetric,
            "collection": collection, "fill_cutouts": fill_cutouts, "method": method, "segments": segments,
            "wall_m": wall_m, "agent_role": agent_role, "lease_token": lease_token,
        },
        tool_name="mesh_from_silhouettes",
        stage_token=stage_token,
    )


@mcp.tool()
def mesh_from_outline(
    name: str,
    points: Optional[List[List[float]]] = None,
    points_px: Optional[List[List[float]]] = None,
    asset_name: Optional[str] = None,
    view: str = "FRONT",
    axis_px: Optional[float] = None,
    symmetric: bool = False,
    at: float = 0.0,
    thickness: Optional[float] = None,
    rim: float = 0.0,
    rim_height: Optional[float] = None,
    profile: str = "flat",
    peak: Optional[float] = None,
    ridge: Optional[List[List[float]]] = None,
    bevel: Optional[float] = None,
    both_sides: bool = False,
    wrap_radius: Optional[float] = None,
    mirror: bool = False,
    materials: Union[List[str], Dict[str, str], None] = None,
    collection: Optional[str] = None,
    trace: Union[str, List[str], None] = None,
    inside_px: Optional[List[List[float]]] = None,
    snap_px: float = 0.0,
    straight: Optional[List[int]] = None,
    tol_px: float = 0.6,
    tilt: Optional[List[float]] = None,
    onto: Union[str, List[str], None] = None,
    lift: float = 0.002,
    divide: bool = True,
    glow: Union[str, List[str], None] = None,
    columns: int = 1,
    spine_px: Optional[List[List[float]]] = None,
    agent_role: str = "orchestrator",
    lease_token: Optional[str] = None,
    stage_token: Optional[str] = None,
) -> Dict[str, Any]:
    """
    A part from the corners of its outline: armour plate, wing, feather, blade, shield, emblem, letter, leaf, frame, and with
    profile round also a head, torso, arm, boot. Corners once round the shape: points in metres (view FRONT [x, z], SIDE [y, z],
    TOP [x, y]; a third number sets that corner deeper) or points_px in pixels of the picture ref_measure read as asset_name.
    snap_px (3-5) lets every side follow the visible edge beside it, so rough corners become the exact outline; straight = numbers of
    the sides (0 = first to second corner) that stay as given, where another part hides this one; tol_px = how exact, higher =
    fewer triangles. Or trace = regions of ref_trace ("P5", ["P5", "P9"], a paint "C2", "all"), inside_px = only those inside this
    rough line; divide=false = one face for all of them. at = depth (FRONT y, SIDE x, TOP z) of the back, for both_sides and round of
    the middle; thickness towards the viewer. tilt [sideways, up] = metres deeper per metre from the middle line and per metre up
    (swept wings), the front view stays the same. onto = objects it lies on, lift above them. profile: flat | gem (one point) |
    ridge (a line) | open (only the rim) | round (a body as thick as thickness; columns, spine_px = its middle line). rim = width of a
    frame with its own material, rim_height, peak, ridge [[a, b], ...], bevel (0 = none, fewest triangles). wrap_radius bends it round
    a body. symmetric: only the +X half given; axis_px = another middle. mirror = also the twin (_L / _R). materials = [field, frame] or
    {"C2": name}; glow = regions that shine.
    """
    return _call_native(
        "kit_mesh_from_outline",
        {
            "name": name, "points": points, "points_px": points_px, "asset_name": asset_name, "view": view, "axis_px": axis_px,
            "symmetric": symmetric, "at": at, "thickness": thickness, "rim": rim, "rim_height": rim_height, "profile": profile,
            "peak": peak, "ridge": ridge, "bevel": bevel, "both_sides": both_sides, "wrap_radius": wrap_radius, "mirror": mirror,
            "materials": materials, "collection": collection, "trace": trace, "inside_px": inside_px, "snap_px": snap_px,
            "straight": straight, "tol_px": tol_px, "tilt": tilt, "onto": onto, "lift": lift, "divide": divide, "glow": glow,
            "columns": columns, "spine_px": spine_px, "agent_role": agent_role, "lease_token": lease_token,
        },
        tool_name="mesh_from_outline",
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
    symmetric: Union[bool, str] = "auto",
    cap_ends: bool = True,
    subd_levels: int = 2,
    shrinkwrap: str = "fit",
    collection: Optional[str] = None,
    fit_iterations: int = 4,
    ring_layout: str = "features",
    cutouts: Optional[List[Dict[str, Any]]] = None,
    crease_lower_edge: bool = True,
    agent_role: str = "orchestrator",
    lease_token: Optional[str] = None,
    stage_token: Optional[str] = None,
) -> Dict[str, Any]:
    """
    All-quad cage lofted through cross-sections of source_obj (or given sections), capped with quad grids. For one
    smooth body without branches or gaps: a hull, a torso, a limb, a bottle, a car body; loft other shapes in parts.
    shrinkwrap="fit" moves the cage so its SubD surface passes through the source: smooth and close to the
    outlines. ring_layout "features" puts a vertex on the upper and lower corners of every section so loops run
    along those lines. cutouts (as in mesh_from_silhouettes) become live Boolean cutters after the SubD.
    Also: stations = number of sections along axis, ring_points = points round each (steps of 8), cap_ends closes both ends.
    """
    return _call_native(
        "kit_loft_sections",
        {
            "name": name, "source_obj": source_obj, "sections": sections, "stations": stations,
            "ring_points": ring_points, "axis": axis, "symmetric": symmetric, "cap_ends": cap_ends,
            "subd_levels": subd_levels, "shrinkwrap": shrinkwrap, "collection": collection,
            "fit_iterations": fit_iterations, "ring_layout": ring_layout, "cutouts": cutouts,
            "crease_lower_edge": crease_lower_edge, "agent_role": agent_role, "lease_token": lease_token,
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
    FRONT/TOP 0.88), where it sticks out or falls short, which see-through gaps are closed (that fails the view), and
    diff images (grey match, red extra, blue missing). Pass every object that makes up the asset; by default all
    visible meshes except REF_/CUT_.
    """
    return _call_native(
        "kit_render_mask_compare",
        {"asset_name": asset_name, "objects": objects, "views": views, "gates": gates, "max_px": max_px,
         "save_diff": save_diff},
        tool_name="render_mask_compare",
    )


@mcp.tool()
def ref_trace(
    asset_name: str,
    view: str = "FRONT",
    shades: str = "keep",
    detail: float = 3.0,
    tol_px: float = 0.5,
    colors: int = 0,
    smallest_px: Optional[float] = None,
    background: bool = False,
    max_parts: int = 20,
    cuts_px: Optional[List[List[List[float]]]] = None,
    snap_px: float = 4.0,
) -> Dict[str, Any]:
    """
    Reads the drawing in a measured picture (ref_measure first): every coloured region gets a number (P1, P2 ...), its exact
    corners, its colour and a paint (C1 = all regions of one colour family). Glow and haze round the subject are left out.
    mesh_from_outline builds parts from it, material_from_ref paints with it, ref_compare_look measures with it.
    shades keep = every tone its own region (for painting), merge = light and shaded tones together (for plates in few colours).
    detail 3 = small things too (eyes, thin lines), 1 = normal, 0.5 = only the large ones; tol_px = how exact the corners are; colors = fixed number of colours
    (0 = found by itself); smallest_px = regions below this area join a neighbour; background = the whole picture, not only the
    subject; cuts_px = lines [[[x, y], [x, y]], ...] in picture pixels that split a region along the edge nearby (snap_px).
    max_parts = how many regions are listed; the overview picture shows the 80 largest with their numbers. Places are in pixels of
    your picture. Region and paint numbers change with every new trace: paint again after it.
    """
    return _call_native(
        "kit_ref_trace",
        {"asset_name": asset_name, "view": view, "shades": shades, "detail": detail, "tol_px": tol_px, "colors": colors,
         "smallest_px": smallest_px, "background": background, "max_parts": max_parts, "cuts_px": cuts_px, "snap_px": snap_px},
        tool_name="ref_trace",
    )


@mcp.tool()
def ref_compare_look(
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
    """
    Does the model look like the picture? Seen by the picture's own camera: outline, colours inside it and drawn lines, each
    0-1, look = share of the figure that is right in both, and fix = the largest wrong patches with place (box_px in pixels of your
    picture, like points_px), object and both colours. A good outline alone proves nothing: check this one too. pass needs outline 0.97, colour 0.90, lines 0.80 [START];
    gates changes them. The result picture shows reference, model and what is wrong side by side.
    light paint = the colours of the materials without lamps (fast); scene = a real render with the lamps of the scene, says also
    whether it is too bright or dark. limit = how many patches are listed.
    zoom_px = [left, top, right, bottom] instead shows only this box of the picture, enlarged, with its pixel numbers, and beside it
    the model: to read corners before building (no model needed) and to look at faces and small signs at the end.
    """
    return _call_native(
        "kit_ref_compare_look",
        {"asset_name": asset_name, "view": view, "objects": objects, "light": light, "gates": gates, "limit": limit,
         "max_px": max_px, "samples": samples, "zoom_px": zoom_px},
        tool_name="ref_compare_look",
    )


@mcp.tool()
def material_from_ref(
    objects: List[str],
    asset_name: str,
    view: str = "FRONT",
    source: str = "trace",
    texture_px: int = 1024,
    back: Union[str, Dict[str, str]] = "auto",
    regions: Optional[Dict[str, List[str]]] = None,
    glow: Union[str, List[str], None] = None,
    glow_strength: float = 1.0,
    roughness: float = 0.6,
    metallic: float = 0.0,
    name: Optional[str] = None,
    keep_materials: bool = False,
    patch: bool = True,
    contour: str = "auto",
    agent_role: str = "orchestrator",
    lease_token: Optional[str] = None,
    stage_token: Optional[str] = None,
) -> Dict[str, Any]:
    """
    The picture as paint: all given objects get one texture and one material that show what the picture shows of each of them. Lines,
    emblems and shades come from the texture, so they cost no triangles. Give all parts of the model in one call: a part in front
    hides what lies behind it, and hidden places take the colour next to them. UV maps are made here.
    source trace = drawn from the regions of ref_trace, crisp at any size; picture = the photo itself (skin, wood, real objects).
    patch: where flat regions would lose something (patterns, hair-thin lines), a trace takes that spot from the photo.
    back = the side the picture does not show: auto (flat plates same, round bodies shell), same = the drawing again, shell = only
    colours that reach the outline (no face on the back of the head), plain = the main colour, "#RRGGBB", or {"Head": "plain"}.
    regions = {"Hips": ["C5"]} names the regions of an object yourself (needed for parts nothing is seen of). glow = regions or paints
    that shine (["C2"]), as a second texture. keep_materials keeps the old slots.
    contour: the dark line cartoons draw round every part: auto leaves it off the backs of round bodies, drop leaves it out
    everywhere (then draw it in 3D with look_apply_theme(outline=true)), keep paints it all round.
    """
    return _call_native(
        "kit_material_from_ref",
        {"objects": objects, "asset_name": asset_name, "view": view, "source": source, "texture_px": texture_px, "back": back,
         "regions": regions, "glow": glow, "glow_strength": glow_strength, "roughness": roughness, "metallic": metallic,
         "name": name, "keep_materials": keep_materials, "patch": patch, "contour": contour, "agent_role": agent_role, "lease_token": lease_token},
        tool_name="material_from_ref",
        stage_token=stage_token,
    )


@mcp.tool()
def mesh_optimize(
    objects: Optional[List[str]] = None,
    target_tris: Optional[int] = None,
    seen_px: int = 600,
    max_change_px: float = 1.0,
    drop_hidden: bool = True,
    frames: Optional[List[int]] = None,
    keep_original: bool = False,
    dry_run: bool = False,
    agent_role: str = "orchestrator",
    lease_token: Optional[str] = None,
    stage_token: Optional[str] = None,
) -> Dict[str, Any]:
    """
    The fewest triangles that look the same, for one object or a whole model: flat areas become few large faces, faces nobody can
    see go, then every corner whose loss moves the surface by less than max_change_px. Outlines, colour borders, UVs, weights and
    modifiers stay. seen_px = how large the whole model is at most on the screen (height or width): 300 far away, 600 normal,
    1080-2160 close up or film. target_tris = a budget: the allowed change grows until it is met, change_px says how much it became.
    drop_hidden checks the poses at frames (by itself when the model is animated); false for 3D printing. heaviest names the
    parts that cost most for what they show. dry_run only counts. keep_original leaves a hidden <name>_Full.
    """
    return _call_native(
        "kit_mesh_optimize",
        {"objects": objects, "target_tris": target_tris, "seen_px": seen_px, "max_change_px": max_change_px, "drop_hidden": drop_hidden,
         "frames": frames, "keep_original": keep_original, "dry_run": dry_run, "agent_role": agent_role, "lease_token": lease_token},
        tool_name="mesh_optimize",
        stage_token=stage_token,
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
    color: Union[str, List[float], None] = None,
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
    outline_color: Union[str, List[float], None] = None,
    render: bool = True,
    engine: Optional[str] = None,
    pixel_size: int = 128,
    lights: bool = False,
    color: Union[str, List[float], None] = None,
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
    points: Optional[List[List[float]]] = None,
    face_travel: bool = True,
    ease: bool = True,
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """
    Animate any object without a rig: spin, turntable, bob, float, bounce, squash_stretch, pulse, shake, swing,
    hinge (pivot), orbit (pivot), wobble, pop_in, path (points: travel along a smooth curve through [x, y, z] world
    points, front first, ease in and out). amount: degrees for turns, metres for moves, a ratio for scale.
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
            "points": points, "face_travel": face_travel, "ease": ease, "agent_role": agent_role,
        },
        tool_name="anim_object_motion",
    )


@mcp.tool()
def fx_drawn(
    kind: str = "campfire",
    name: Optional[str] = None,
    action: str = "add",
    palette: str = "fire",
    colors: Optional[Dict[str, str]] = None,
    look: str = "cel",
    location: Optional[List[float]] = None,
    size: float = 2.0,
    turn_deg: float = 0.0,
    mirror: bool = False,
    start: int = 1,
    seconds: Optional[float] = None,
    loops: Optional[int] = None,
    drawings_per_second: float = 12.0,
    smoke: float = 1.0,
    sparks: bool = True,
    glow: float = 1.0,
    light: float = 0.0,
    face_camera: bool = False,
    seed: Optional[int] = None,
    collection: str = "COL_FX",
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """
    A hand-drawn style effect in one call: every drawing is new, as in cartoons, anime and game effects, and the object plays
    them by itself. kind: ring (flame ring with smoke), portal, explosion, fireball, eruption (fire from the ground), dash
    (flame along the ground), campfire, slash (weapon arc), smoke. palette: fire, hellfire, blue, green, purple, gold, dust;
    colors changes single ones {"core", "body", "edge", "tip", "smoke", "glow", ...: "#RRGGBB"}. look: cel (bright core, darker rim), ink (dark
    outline), facet (low-poly corners). size in metres, turn_deg turns it in the picture, mirror flips it. start = first frame,
    seconds = length, loops = how often (0 = for ever). It stands upright and faces -Y; face_camera turns it to the camera.
    light = a lamp that flickers with it. action list | remove. Render with view="Standard", then the colours stay as drawn;
    render_output(action="sprites", directions=1, elevation_deg=0) makes a sprite sheet of it.
    """
    return _call_native(
        "kit_fx_drawn",
        {"kind": kind, "name": name, "action": action, "palette": palette, "colors": colors, "look": look, "location": location or [0.0, 0.0, 0.0],
         "size": size, "turn_deg": turn_deg, "mirror": mirror, "start": start, "seconds": seconds, "loops": loops,
         "drawings_per_second": drawings_per_second, "smoke": smoke, "sparks": sparks, "glow": glow, "light": light,
         "face_camera": face_camera, "seed": seed, "collection": collection, "agent_role": agent_role},
        tool_name="fx_drawn",
    )


@mcp.tool()
def scene_scatter(
    surface: str,
    objects: List[str],
    name: Optional[str] = None,
    count: Optional[int] = None,
    density: Optional[float] = None,
    min_distance: float = 0.0,
    scale: Optional[List[float]] = None,
    align: str = "up",
    tilt_deg: float = 0.0,
    turn: str = "random",
    max_slope_deg: float = 90.0,
    mask_group: Optional[str] = None,
    avoid: Optional[List[str]] = None,
    clearance: float = 0.0,
    center: Optional[List[float]] = None,
    radius: Optional[float] = None,
    look_at: Optional[List[float]] = None,
    weights: Optional[List[float]] = None,
    seed: int = 0,
    output: str = "instances",
    collection: Optional[str] = None,
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """
    Place many copies of objects (or collections) on a surface: grass, trees, rocks, debris, a crowd. count or density
    (per m2), min_distance between copies, scale [min, max], align up | normal, max_slope_deg, avoid + clearance (keep
    off a road or a house), center + radius (only there), look_at (a crowd turns to the stage). output: instances (one
    light Geometry Nodes object, for film and large sets) | objects (linked copies that export).
    """
    return _call_native(
        "kit_scene_scatter",
        {
            "surface": surface, "objects": objects, "name": name, "count": count, "density": density,
            "min_distance": min_distance, "scale": scale, "align": align, "tilt_deg": tilt_deg, "turn": turn,
            "max_slope_deg": max_slope_deg, "mask_group": mask_group, "avoid": avoid, "clearance": clearance,
            "center": center, "radius": radius, "look_at": look_at, "weights": weights, "seed": seed,
            "output": output, "collection": collection, "agent_role": agent_role,
        },
        tool_name="scene_scatter",
    )


@mcp.tool()
def scene_light_rig(
    preset: str = "three_point",
    target: Optional[List[str]] = None,
    camera: Optional[str] = None,
    strength: float = 1.0,
    key_color: Optional[str] = None,
    flip: bool = False,
    turn_deg: float = 0.0,
    contrast: float = 1.0,
    hard: Union[bool, str] = "auto",
    hdri: Optional[str] = None,
    hdri_rotation_deg: float = 0.0,
    world_color: Optional[str] = None,
    world_gradient: Optional[List[str]] = None,
    world_strength: Optional[float] = None,
    background: Optional[str] = None,
    backdrop: Optional[str] = None,
    fog: float = 0.0,
    fog_color: Optional[str] = None,
    fog_height_m: Optional[float] = None,
    exposure: Optional[float] = None,
    practicals: Optional[List[Dict[str, Any]]] = None,
    replace: bool = True,
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """
    Light a subject or a scene; lamps scale to the target's size. preset: three_point, product, high_key, low_key,
    rembrandt, silhouette, horror, neon, firelight, golden_hour, noon, overcast, blue_hour, night, painted (even white light:
    a texture from material_from_ref shows the colours of the picture), or none (world and fog only). camera: angles relative to that shot. hdri: a file or one of Blender's own: city, courtyard, forest,
    interior, night, studio, sunrise, sunset. world_gradient [horizon, zenith], background (flat colour behind,
    lighting kept), backdrop (colour of a studio sweep), fog 0-1. Colours are "#RRGGBB". Lamps of an older rig are
    replaced; your own lamps stay and are listed.
    practicals: lamps that stand in the picture (bulb, candle, window, screen, headlight), also with preset="none":
    [{"at": "SM_Bulb" or [x, y, z], "color": 2700 (Kelvin) or "#FFC27A", "type": point | spot | area, "aim": object or
    point, "on": 84, "off": 200, "fade": 6, "flicker": fire | broken | storm, "reach_m": 2, "watts": 60, "glow": true or
    the name of the material that shines}]. The object shines with its lamp and carries it along; [] removes them.
    Also: strength 1 = normal; contrast over 1 darkens the fill light; flip = main light on the other side; turn_deg turns the
    whole rig; key_color of the main light; hard = small sharp lamps (auto for toon looks); fog_height_m = ground mist only.
    """
    return _call_native(
        "kit_light_rig",
        {
            "preset": preset, "target": target, "camera": camera, "strength": strength, "key_color": key_color,
            "flip": flip, "turn_deg": turn_deg, "contrast": contrast, "hard": hard, "hdri": hdri,
            "hdri_rotation_deg": hdri_rotation_deg, "world_color": world_color, "world_gradient": world_gradient,
            "world_strength": world_strength, "background": background, "backdrop": backdrop, "fog": fog,
            "fog_color": fog_color, "fog_height_m": fog_height_m, "exposure": exposure, "practicals": practicals, "replace": replace,
            "agent_role": agent_role,
        },
        tool_name="scene_light_rig",
    )


@mcp.tool()
def camera_shot(
    action: str = "add",
    name: str = "CAM_Shot01",
    subject: Union[str, List[str], None] = None,
    move: str = "static",
    size: str = "full",
    angle: Union[str, float] = "eye",
    side: Union[str, float] = "three_quarter",
    lens: float = 50.0,
    frames: Optional[List[int]] = None,
    amount: Optional[float] = None,
    ease: Optional[str] = None,
    hold: int = 0,
    fill: Optional[float] = None,
    location: Optional[List[float]] = None,
    look_at: Optional[List[float]] = None,
    location_end: Optional[List[float]] = None,
    look_at_end: Optional[List[float]] = None,
    lens_end: Optional[float] = None,
    points: Optional[List[List[float]]] = None,
    subject_end: Union[str, List[str], None] = None,
    fstop: Optional[float] = None,
    focus: Optional[str] = None,
    shake: float = 0.0,
    roll_deg: float = 0.0,
    offset: Optional[List[float]] = None,
    place: str = "center",
    seed: int = 7,
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """
    One camera per shot, framed from the subject's real size and put on the timeline. action: add | list | audit
    (name="all") | remove. size: extreme_wide, wide, full, medium_wide, medium, medium_close, close, extreme_close.
    angle: eye, low, worm, high, top or degrees. side: front, three_quarter, side, back, left ... or degrees.
    move: static, pan, whip_pan, tilt, push_in, pull_out, track, truck, boom, zoom, dolly_zoom, arc, orbit, roll,
    birdseye, follow, path. amount: degrees for turning moves, share of the distance for travelling ones. shake 0-1 =
    handheld. fstop + focus = depth of field. place: center | left | right third. fill = share of the subject shown. Set the picture size first (render_output setup), then add shots.
    Also: frames [start, end]; lens in mm; ease in_out | in | out | linear | strong | smooth; hold = still frames at both ends;
    location and look_at (with location_end, look_at_end) = your own places in metres; points = the way for path; offset = the
    place beside the subject for follow; subject_end = what the shot ends on; roll_deg tilts the horizon.
    """
    return _call_native(
        "kit_camera_shot",
        {
            "action": action, "name": name, "subject": subject, "move": move, "size": size, "angle": angle,
            "side": side, "lens": lens, "frames": frames, "amount": amount, "ease": ease, "hold": hold, "fill": fill,
            "location": location, "look_at": look_at, "location_end": location_end, "look_at_end": look_at_end,
            "lens_end": lens_end, "points": points, "subject_end": subject_end, "fstop": fstop, "focus": focus,
            "shake": shake, "roll_deg": roll_deg, "offset": offset, "place": place, "seed": seed, "agent_role": agent_role,
        },
        tool_name="camera_shot",
    )


@mcp.tool()
def sim_setup(
    kind: str,
    objects: Optional[List[str]] = None,
    name: Optional[str] = None,
    preset: Optional[str] = None,
    frames: Optional[List[int]] = None,
    pin: Optional[str] = None,
    pin_share: float = 0.04,
    collide_with: Optional[List[str]] = None,
    ground: Optional[bool] = None,
    self_collide: bool = False,
    wind: float = 0.0,
    direction_deg: float = 0.0,
    bake: bool = True,
    shape_keys: bool = False,
    key_step: int = 2,
    loop: bool = False,
    mass_kg: Optional[float] = None,
    shape: str = "auto",
    bounce: float = 0.2,
    friction: float = 0.5,
    substeps: int = 10,
    push: Optional[List[float]] = None,
    pieces: int = 20,
    impact: Optional[List[float]] = None,
    break_frame: Optional[int] = None,
    blast: float = 0.0,
    inside_color: Optional[str] = None,
    size: Union[float, List[float], None] = None,
    location: Optional[List[float]] = None,
    count: Optional[int] = None,
    speed: float = 1.0,
    strength: float = 1.0,
    detail: float = 1.0,
    scale: float = 1.0,
    drift: Optional[List[float]] = None,
    foam: float = 0.5,
    color: Optional[str] = None,
    seed: int = 0,
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """
    Physics and moving nature. kind: cloth (preset cotton | silk | denim | leather | rubber, pin top | left ... or a
    vertex group, collide_with, wind; shape_keys=True + loop for export), soft_body (jelly | rubber | balloon | flesh),
    rigid_body (fall, stack, collide; push = start speed; baked to plain keys), fracture (pieces, impact, break_frame,
    blast), ocean (size, strength, foam), rain | snow | dust | embers (count, speed, drift, loop; no bake), smoke | fire
    (size, strength, speed; procedural volume, no bake), wind, bake (carry on an unfinished bake), list, remove.
    Also: objects = what moves; frames [start, end]; location and size = where and how big weather, sea and smoke are;
    direction_deg of the wind; ground=true = a floor at height 0; pin_share = part of the side that is held; mass_kg, bounce,
    friction for rigid_body; inside_color of the broken faces; key_step = one shape key every n frames; detail and scale =
    fineness and size of flakes, drops and smoke.
    """
    return _call_native(
        "kit_sim",
        {
            "kind": kind, "objects": objects, "name": name, "preset": preset, "frames": frames, "pin": pin, "pin_share": pin_share,
            "collide_with": collide_with, "ground": ground, "self_collide": self_collide, "wind": wind,
            "direction_deg": direction_deg, "bake": bake, "shape_keys": shape_keys, "key_step": key_step, "loop": loop,
            "mass_kg": mass_kg, "shape": shape, "bounce": bounce, "friction": friction, "substeps": substeps, "push": push, "pieces": pieces,
            "impact": impact, "break_frame": break_frame, "blast": blast, "inside_color": inside_color, "size": size,
            "location": location, "count": count, "speed": speed, "strength": strength, "detail": detail,
            "scale": scale, "drift": drift, "foam": foam, "color": color, "seed": seed, "agent_role": agent_role,
        },
        tool_name="sim_setup",
    )


@mcp.tool()
def hair_groom(
    surface: str,
    style: str = "short",
    region: str = "scalp",
    output: str = "strands",
    name: Optional[str] = None,
    length: Optional[float] = None,
    count: Optional[int] = None,
    comb: Optional[List[float]] = None,
    color: Optional[str] = None,
    tip_color: Optional[str] = None,
    clump: Optional[float] = None,
    curl: Optional[float] = None,
    droop: Optional[float] = None,
    frizz: Optional[float] = None,
    thickness: float = 1.0,
    length_variation: float = 0.35,
    points: int = 8,
    follow: bool = True,
    seed: int = 0,
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """
    Grow hair, fur or a beard on a mesh. style: buzz, short, medium, long, wavy, curly, afro, spiky, swept_back, beard,
    fur, long_fur. region: scalp, beard, top, upper, all or a vertex group (paint one for an exact hairline). output:
    strands (real hair for renders), locks (solid pointed locks for cartoon, anime, low poly), cards (flat strips with
    UVs for games). length in metres (default from the head's size), comb = brushing direction, curl / clump 0-1.
    Also: surface = the mesh it grows on; count = strands; color and tip_color "#RRGGBB"; droop (weight), frizz, thickness;
    points per strand (more for tight curls); follow = moves with the head bone or the mesh.
    """
    return _call_native(
        "kit_hair",
        {
            "surface": surface, "style": style, "region": region, "output": output, "name": name, "length": length,
            "count": count, "comb": comb, "color": color, "tip_color": tip_color, "clump": clump, "curl": curl,
            "droop": droop, "frizz": frizz, "thickness": thickness, "length_variation": length_variation, "points": points,
            "follow": follow, "seed": seed, "agent_role": agent_role,
        },
        tool_name="hair_groom",
    )


@mcp.tool()
def anim_face(
    action: str = "list",
    obj_name: str = "",
    landmarks: Optional[Dict[str, Any]] = None,
    shapes: Optional[List[str]] = None,
    expression: Optional[str] = None,
    strength: float = 1.0,
    frame: Optional[int] = None,
    frames: Optional[List[int]] = None,
    ease_frames: int = 6,
    text: Optional[str] = None,
    openness: float = 1.0,
    every_s: float = 3.5,
    eye_objects: Optional[List[str]] = None,
    seed: int = 0,
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """
    Faces with shape keys. action: shapes (build them from landmarks {"mouth_left", "mouth_right", "eye_left",
    "eye_right", optional "brow_left", "brow_right", "chin", "eye_radius"} in world metres, or find the ones the model
    has, ARKit and VRM names included), expression (happy, sad, angry, surprised, scared, disgusted, suspicious, neutral
    at frame), lip_sync (text over frames [start, end]; mouth only, no sound is made), blink (natural blinks over
    frames), list.
    """
    return _call_native(
        "kit_face",
        {
            "action": action, "obj_name": obj_name, "landmarks": landmarks, "shapes": shapes, "expression": expression,
            "strength": strength, "frame": frame, "frames": frames, "ease_frames": ease_frames, "text": text,
            "openness": openness, "every_s": every_s, "eye_objects": eye_objects, "seed": seed, "agent_role": agent_role,
        },
        tool_name="anim_face",
    )


@mcp.tool()
def render_output(
    action: str = "start",
    name: Optional[str] = None,
    camera: Optional[str] = None,
    frame: Optional[int] = None,
    frames: Optional[List[int]] = None,
    step: int = 1,
    resolution: Union[str, List[int], None] = None,
    fps: Optional[float] = None,
    quality: Optional[str] = None,
    engine: Optional[str] = None,
    samples: Optional[int] = None,
    denoise: Optional[bool] = None,
    motion_blur: Optional[bool] = None,
    transparent: Optional[bool] = None,
    view: Optional[str] = None,
    exposure: Optional[float] = None,
    grade: Optional[str] = None,
    grade_strength: Optional[float] = None,
    glow: Optional[float] = None,
    file_format: str = "png",
    video: Optional[bool] = None,
    passes: Optional[List[str]] = None,
    clips: Optional[List[Dict[str, Any]]] = None,
    fade_in_s: float = 0.0,
    fade_out_s: float = 0.0,
    subject: Union[str, List[str], None] = None,
    directions: int = 8,
    elevation_deg: float = 30.0,
    cell_px: int = 128,
    columns: Optional[int] = None,
    resume: bool = True,
    reuse: Optional[bool] = None,
    wait_s: float = 0.0,
    asset_name: str = "Film",
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    """
    Final pictures and films, rendered by a second invisible Blender so the window stays free. action: setup (write
    resolution, fps, engine, quality, grade into the scene; do this first), start (frame= a still; camera= one shot; or
    the whole timeline -> frames + MP4), status (progress, time left, black / blown-out / frozen frames), cancel (start
    again carries on), edit (clips: [{"source": job, "transition": cut | cross | fade, "title"}, {"title", "seconds"}] ->
    one MP4), sprites (subject from directions x frames -> one transparent sheet + JSON; directions=1 = a flipbook grid), list. resolution: [w, h], 16:9, 9:16, 1:1,
    4:5, 2.39:1, 4:3, 4k. quality: draft, preview, final, master. grade: clean, cinematic, teal_orange, warm, cold,
    noir, vintage, horror, dreamy, neon. passes (exr): z, mist, normal, vector, cryptomatte, emission, shadow, ao.
    glow 0-2: shining parts light up the picture round them, also on white and transparent backgrounds (0.4 is a good start).
    Also: name = the job (one per shot); wait_s = seconds to wait for it in this call; video=false = frames only; fade_in_s and
    fade_out_s for edit; samples, denoise, motion_blur, exposure overrule the quality; sprites: elevation_deg, cell_px,
    columns, step = every n-th frame (in a film each picture is then held n frames, as in drawn animation). reuse copies a frame
    that looks like the one before instead of rendering it (by itself for drawn effects and stepped keys; true also for still shots).
    """
    return _call_native(
        "kit_render_output",
        {
            "action": action, "name": name, "camera": camera, "frame": frame, "frames": frames, "step": step,
            "resolution": resolution, "fps": fps, "quality": quality, "engine": engine, "samples": samples,
            "denoise": denoise, "motion_blur": motion_blur, "transparent": transparent, "view": view,
            "exposure": exposure, "grade": grade, "grade_strength": grade_strength, "glow": glow, "file_format": file_format,
            "video": video, "passes": passes, "clips": clips, "fade_in_s": fade_in_s, "fade_out_s": fade_out_s,
            "subject": subject, "directions": directions, "elevation_deg": elevation_deg, "cell_px": cell_px, "columns": columns,
            "resume": resume, "reuse": reuse, "wait_s": wait_s, "asset_name": asset_name, "agent_role": agent_role,
        },
        tool_name="render_output",
    )



def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
