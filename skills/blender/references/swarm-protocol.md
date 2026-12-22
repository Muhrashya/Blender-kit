# Several agents on one job, and the session vault

Contents: 1 roles and leases | 2 two phases on one asset | 3 PartSpec and Landmark Graph | 4 films and scenes | 5 session vault

Use it when `swarm_mode` is `swarm`, or `auto` and the job has several big independent parts AND the app can start more agents. Otherwise one agent does the stages one after the other: the result is the same.

## 1. Roles and datablock leases
Each role works on its own datablocks (`session_manage(action="acquire_lease", ...)`):

| Role Display Name | `agent_role` Token | Leased Datablock Prefixes | Allowed Native MCP Tools |
|---|---|---|---|
| Orchestrator | `"orchestrator"` | All datablocks: assembly, scene, light, cameras, render | `session_manage`, `workflow_checkpoint`, `mesh_transform_and_assemble`, `mesh_compile_target`, `uv_unwrap_and_pack`, `bake_maps`, `scene_scatter`, `scene_light_rig`, `camera_shot`, `sim_setup`, `render_output`, `export_asset` |
| Modeler / Artist (`1..N`) | `"modeler"` | `SM_<Asset>_<Part_k>*`, `GN_<Asset>_<Part_k>*`, `HAIR_<Asset>*` | `ref_measure`, `mesh_from_silhouettes`, `mesh_loft_sections`, `mesh_create_primitive`, `mesh_bmesh_edit`, `mesh_subd_and_loops`, `mesh_modifier`, `mesh_sculpt`, `curve_create_tube`, `hair_groom` |
| Material / Texture Maker | `"material_maker"` | `MAT_<Asset>_*`, `T_<Asset>_*` | `look_apply_theme`, `node_graph_build`, `material_apply_preset`, `material_recolor`, `surface_add_gleam_effect` |
| Rigger / Animator | `"rigger_animator"` | `ARM_<Asset>*`, `AN_<Asset>_*` | `rig_build_armature` (`bind_meshes=[]` in Phase 1), `anim_pro_motion` (`set_scene_range=False`), `anim_object_motion`, `anim_face` |
| Isolated Auditor | `"auditor"` | `READ_ONLY` (all datablocks) | `audit_run_isolated`, `look`, `render_mask_compare`, and the asking actions: `look_apply_theme(action="check")`, `camera_shot(action="audit")`, `render_output(action="status")` |

## 2. Two-phase execution on the same asset
1. **Phase 1 — Lease-Isolated Parallel Datablock Authoring:**
   - The Orchestrator calls `session_manage(action="init")`, writes the `PartSpec` and `Landmark Graph` into `state.md`, and registers leases via `session_manage(action="acquire_lease")` (`TTL = 300s`).
   - **Modeler(s)** build each mesh component (`SM_<Asset>_<Part_k>`) as a clean quad control cage.
   - **Material Maker** authors standalone `MAT_<Asset>_*` node trees (`obj_name=None, material_name="MAT_..."`).
   - **Rigger/Animator** authors `ARM_<Asset>` bones/constraints (`bind_meshes=[]`) and `AN_<Asset>_*` actions from the `Landmark Graph` coordinates.
2. **Phase 2 — Assembly Barrier & Isolated Audit:**
   - The Orchestrator calls `session_manage(action="reset_leases")`, joins or parents parts (`mesh_transform_and_assemble(assign_materials=[...])`), unwraps UVs (`uv_unwrap_and_pack`), compiles the target (`mesh_compile_target`), and binds skin weights (`rig_build_armature(bones=[], bind_meshes=[...])`).
   - **Isolated Auditor** runs `audit_run_isolated` + multi-angle `look` captures. Any failed check re-dispatches only the owning specialist role.

## 3. `PartSpec` and `Landmark Graph`
Recorded in `<session_dir>/assets/<Asset>/state.md` before Phase 1 starts:
- **`PartSpec`**: table of sub-parts (`part_name`, `shape_archetype`, `bbox_min`, `bbox_max`, `material_slot`, `parent_bone`).
- **`Landmark Graph`**: exact 3D joint head/tail coordinates (`[x, y, z]`) shared between Modeler(s) and Rigger so armature bones align with mesh joint loops before binding.

## 4. Films and scenes
| Step | Alone or together |
|---|---|
| Brief, beats, shot list, rough set, storyboard | the Orchestrator alone; the user sees it before anyone builds |
| Characters, hero props, modules, materials | one Modeler or Material Maker per asset, together; each delivers `SM_<Asset>*` at real size with the origin at the bottom |
| Assembly, scatter, light, cameras | the Orchestrator alone |
| Movement | one Rigger/Animator per character; one timeline, so nobody changes the frame range |
| Checks and renders | Auditor looks at every shot; the Orchestrator starts one render job per shot |
Blender does one thing at a time: agents plan and write in parallel, their tool calls queue up.

## 5. Session vault
When `./docs/blender/config.md` is absent in the working directory, `session_manage(action="init")` stores all session files in `%LOCALAPPDATA%/blender-kit/sessions/<stem>_<scene_uuid>/` (macOS and Linux: the matching app-data folder; seeded from the kit's templates) and mirrors state to `bpy.data.texts[".blender_kit_session"]`, leaving the user's project directory untouched.
