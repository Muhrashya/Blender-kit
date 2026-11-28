# Blender MCP & Bundled Blender-Kit MCP Setup

Contents: 1 overview | 2 step-by-step setup | 3 agent registration | 4 structured tools in blender-kit-mcp

## 1. Overview
`blender-kit` works with two complementary MCP layers talking to the Blender addon bridge on port `9876`:
1. **Core Blender MCP (`blender-mcp`)**: provides `look` (multi-angle, wireframe, and animation frame-strip vision), `generate_3d` (Meshy/Tripo/Hyper3D/Hunyuan3D Image-to-3D), `get_scene_info`, and `execute_blender_code`.
2. **Bundled `blender-kit-mcp` (`mcp/blender_kit_mcp/`)**: provides structured creation & surgical editing tools inside Blender so the agent can create and edit models without writing fragile raw scripts from scratch.

## 2. Step-by-step setup
| Step | Action |
|---|---|
| 1 | Install `uv` (Python tool runner) |
| 2 | In Blender: Edit > Preferences > Add-ons > Install, choose the BlenderMCP `addon.py`, enable it |
| 3 | Blender 3D view: press `N`, open the MCP for Blender tab, click Start / Connect (port `9876`) |
| 4 | Register `blender` and/or `blender-kit-mcp` in your agent (table below) |
| 5 | Restart the agent. Test: run `scene_info.py` |

## 3. Agent registration
| Agent | Core Bridge (`blender`) | Bundled Structured Tools (`blender-kit-mcp`) |
|---|---|---|
| Claude Code | `claude mcp add blender -- uvx blender-mcp` | `claude mcp add blender-kit -- uv run --directory ./mcp/blender_kit_mcp blender-kit-mcp` |
| Cursor | `.cursor/mcp.json`: `{"mcpServers":{"blender":{"command":"uvx","args":["blender-mcp"]}}}` | Add `"blender-kit":{"command":"uv","args":["run","--directory","./mcp/blender_kit_mcp","blender-kit-mcp"]}` |
| Antigravity | MCP settings: `uvx blender-mcp` | Add `uv run --directory <path>/mcp/blender_kit_mcp blender-kit-mcp` (or call `docs/blender/scripts/blender_kit_ops.py` directly) |

## 4. Structured tools in `blender-kit-mcp` (20 native handlers in `blender_kit_ops.py`)
- **Session & Swarm:** `session_manage`, `workflow_checkpoint` — OS App-Data Session Vault, rolling backups, 5-role datablock leases (`verify_lease`).
- **Modeling, SubD & Modifiers:** `mesh_create_primitive` (`mesh_create_part`), `mesh_bmesh_edit`, `mesh_subd_and_loops`, `mesh_modifier`, `curve_create_tube`, `mesh_transform_and_assemble`.
- **Dual-Target Topology & Cleanup:** `mesh_clean_and_strip_shells`, `topo_optimize_quads_to_tris`, `mesh_compile_target` (`game_realtime`, `film_cinematic`, `dual_cage`).
- **UV, Baking, Materials & Node Graphs:** `uv_unwrap_and_pack` (7 UV modes + texel scaling), `bake_maps` (Cycles HP→LP & procedural baking), `material_apply_preset`, `surface_add_gleam_effect`, `node_graph_build` (`SHADER`, `GEOMETRY`, `COMPOSITOR` + 6 real macros).
- **Rigging & Motion:** `rig_build_armature` (EditBones, IK/constraints, `ENVELOPE_KDTREE`/`AUTO_HEAT`/`RIGID_BONE`), `anim_pro_motion` (Blender 3/4/5 layered-action safe).
- **Isolated QA & Export:** `audit_run_isolated` (`mesh`, `topology`, `uv`, `visual_match`, `rig`, `anim`, `naming`, `all`), `export_asset` (RNA-introspected FBX/GLB/USD/Alembic with SHIP gate).
