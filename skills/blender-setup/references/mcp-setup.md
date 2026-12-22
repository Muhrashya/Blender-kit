# Standalone Blender-Kit v4.4 MCP & Add-on Setup

Contents: 1 overview | 2 1-click install | 3 agent registration | 4 54 MCP tools | 5 how the MCP uses the skills

## 1. Overview
`blender-kit-mcp` v4.4 is a **single standalone Blender add-on + FastMCP server** (port `9876`) with:
- **Skill Gateway (`skill_gateway`, `skill_list`, `skill_read`)**: classifies prompts via `intents.md`, serves `SKILL.md` rules directly from MCP, and gates Blender mutations (`Balanced` (default), `Strict`, or `Off` mode).
- **Standalone Multi-Client TCP Server & 3D Viewport `N`-Panel**: runs directly inside Blender 4.x/5.x (and can also attach onto an already-running `mcp-for-blender` server).
- **Tokenized 5-Role Multi-Agent Swarm**: `lease_token` / `orchestrator_token` anti-spoofing, structured `PartSpec` + `Landmark Graph` board, and live lease monitor in Blender's sidebar.
- **Native Vision (`look`) & Scene Introspection (`get_scene_info`, `get_object_info`)**: multi-angle and animation frame-strip verification renders into the OS App-Data Session Vault.
- **Optional Meshy AI & Tripo AI Extensions** (text, image and multi-view to 3D on Meshy API v2 and Tripo API v3): disabled by default; opt-in from Blender's sidebar (`Blender-Kit > Optional AI Extensions`) with automatic post-import shell cleanup and QA audits.

## 2. 1-Click Add-on Install
| Step | Action |
|---|---|
| 1 | Install `uv` (Python tool runner) and Blender 4.0 or newer (tested: 4.0.2, 4.2, 4.5, 5.2, 5.3) |
| 2 | Run `uv run --directory ./mcp/blender_kit_mcp blender-kit-mcp install-addon` (or `npm run build:addon` to generate `dist/blender-kit-addon.zip` and install via `Edit > Preferences > Add-ons > Install from Disk`) |
| 3 | Enable `Interface: Blender-Kit v4.4 Standalone MCP, Swarm & AI Extensions` |
| 4 | In Blender 3D View: press `N`, open the **Blender-Kit** tab, click **Start Blender-Kit MCP Server** (port `9876`) |
| 5 | Register `blender-kit` in your AI client (table below) and restart the client |

## 3. Agent Registration (Single Standalone Server)
| Agent | Command / Config |
|---|---|
| Claude Code | `claude mcp add blender-kit -- uv run --directory ./mcp/blender_kit_mcp blender-kit-mcp` |
| Cursor / Claude Desktop | `{"mcpServers":{"blender-kit":{"command":"uv","args":["run","--directory","./mcp/blender_kit_mcp","blender-kit-mcp"]}}}` |
| Windows (`mcp.windows.json`) | `{"mcpServers":{"blender-kit":{"command":"cmd","args":["/c","uv","run","--directory","./mcp/blender_kit_mcp","blender-kit-mcp"]}}}` |
| Codex (`mcp.codex.toml`) | `[mcp_servers.blender-kit]` with `command = "uv"` and `args = ["run", "--directory", "./mcp/blender_kit_mcp", "blender-kit-mcp"]` |

## 4. All 54 MCP tools (`blender-kit-mcp` v4.4)
- **Skill Gateway (3):** `skill_gateway`, `skill_list`, `skill_read`
- **Session & Swarm Board (2):** `session_manage` (leases, tokens, `PartSpec`, `Landmark Graph`), `workflow_checkpoint`
- **Vision & Introspection (4):** `get_scene_info`, `get_object_info`, `look` (angles, shots, frames; material, rendered, wireframe, x-ray), `execute_code`
- **Scene, light, camera, render (4):** `scene_scatter` (grass, trees, crowds), `scene_light_rig` (15 moods, skies, fog, lamps in the picture that switch on, off or flicker), `camera_shot` (sizes, angles, 17 moves, audit), `render_output` (setup, glow, stills, films, edit with titles, sprite sheets; runs in a second Blender)
- **Drawn effects (1):** `fx_drawn` (fire rings, portals, explosions, fireballs, eruptions, dashes, campfires, slashes, smoke; every drawing new, 7 palettes, own colours)
- **Characters and physics (3):** `hair_groom` (strands, locks, cards), `anim_face` (expressions, lip sync from text, blinks), `sim_setup` (cloth, soft bodies, falling and breaking things, sea, rain, snow, smoke, fire, wind)
- **Modeling, SubD & Modifiers (7):** `mesh_create_primitive` (15 shapes, a standing person among them), `mesh_bmesh_edit`, `mesh_subd_and_loops`, `mesh_modifier` (14 recipes, holes, stacks, list, move, apply_all), `curve_create_tube` (tubes, and bodies from rings), `mesh_from_outline` (plates, wings, emblems, letters and round bodies from corner points; rough corners in picture pixels become the exact outline), `mesh_transform_and_assemble` (move, turn, resize, set down, copy, join, delete)
- **Sculpt (1):** `mesh_sculpt` (draw, clay, inflate, deflate, grab, smooth, flatten, pinch, crease, noise; remesh, subdivide, symmetrize)
- **Topology, Cleanup, Fewest Triangles (4):** `mesh_optimize` (flat areas, hidden faces, corners nobody would miss; joints keep their rings; budget), `mesh_clean_and_strip_shells`, `topo_optimize_quads_to_tris`, `mesh_compile_target`
- **UV, Baking, Materials & Node Graphs (6):** `uv_unwrap_and_pack`, `bake_maps` (metal, glow and several materials included; `palette=true`: one tiny colour picture for the whole model), `look_apply_theme` (theme looks: materials, outlines, render), `material_apply_preset` (58 real surfaces with wear and dirt), `surface_add_gleam_effect`, `node_graph_build`
- **Rigging & Motion (3):** `rig_build_armature` (skeletons for people and four-legged animals that measure the figure), `anim_pro_motion` (walk, run, sit, wave, fly, poses in words, chains), `anim_object_motion` (any object, theme timing, travel along a path)
- **Isolated QA & Export (2):** `audit_run_isolated` (objects, scenes, shots), `export_asset` (GLB, glTF, FBX, USD, Alembic, OBJ, STL, PLY)
- **Optional AI Extensions (4, OFF by default):** `ai_extension_status`, `generate_3d_start`, `generate_3d_status`, `generate_3d_import`
- **Reference Match (8):** `ref_measure`, `ref_setup`, `mesh_from_silhouettes`, `mesh_loft_sections`, `render_mask_compare` (outlines of any object to a matching blockout, depth from left-right pairs, turned pictures, IoU gates), `ref_trace` (reads every coloured region of a picture with exact corners), `material_from_ref` (the drawing as one crisp texture for the whole model), `ref_compare_look` (outline, colours, inner lines, what to fix first)
- **AI Mesh Cleanup (2):** `mesh_reduce_to_budget`, `material_recolor` (for Tripo/Meshy imports, made only when the user asks)

## 5. How the MCP uses the skills
| Situation | Behaviour |
|---|---|
| AI client connects | the server's instructions tell it to call `skill_gateway(prompt=...)` before any Blender change |
| `skill_gateway` runs | classifies the request (`intents.md`), loads the SKILL.md and its reference list, returns `stage_token`, `constraints` (tri budget, seconds, fps, picture shape, theme), the target mode and `also_mentioned` |
| Gateway mode `strict` | changing tools are refused (`SKILL_GATE_REQUIRED`) until the gateway ran |
| Gateway mode `balanced` (default) | changing tools run, and their result carries a `gateway_notice` reminder |
| Gateway mode `off` | no check |
| Skills not installed in the agent | `skill_list` and `skill_read` serve them from the repo clone, `BLENDER_KIT_SKILLS_DIR`, or an agent skills folder (`.agents`, `.claude`, `.cursor`, `.codex`, `.windsurf`, `.gemini`, `.github`) in the project or home folder |
| No MCP at all | the skills work in script mode (ground-rules.md section 7) |
The mode is set in Blender's Blender-Kit sidebar and synced to the server before each changing tool call.
