---
name: blender-model
description: Use when building or editing ANY 3D object in any theme (game_realtime or film_cinematic SubD) from a brief, prompt or reference image - props, items, weapons, armor, vehicles, buildings, nature, crystals, modular kits, characters, creatures. Blocks out first, then shapes with BMesh, SubD loops, modifier recipes and curves (organic forms go on to blender-sculpt), and verifies visually with look.
---
# Model (universal native BMesh, SubD control cage & image-to-3D -> verified base mesh)

## Requires
`brief.md` (budget, theme, `target_mode`, engine). `docs/blender/theme.md` rows Shapes and Topology and budgets. `ref-analysis.md` when a reference exists. `state.md`.

## Inputs
Universal asset archetype -> read ONE file from `variants/`:
- `variants/prop.md` (crates, furniture, tools, food, loot, everyday objects)
- `variants/hard-surface.md` (machines, robots, electronics, sci-fi panels, turrets)
- `variants/weapons-armor.md` (swords, axes, bows, firearms, shields, helmets, armor)
- `variants/vehicles.md` (cars, bikes, spaceships, boats, aircraft, tanks, mechs)
- `variants/architecture-interior.md` (buildings, rooms, arches, stairs, roofs, furniture)
- `variants/env-kit.md` (snap-to-grid modular walls, floors, trims, dungeons)
- `variants/nature-foliage.md` (trees, bushes, rocks, cliffs, crystals, terrain)
- `variants/character.md` (humanoids, stylized/bloxy avatars, NPCs)
- `variants/creature.md` (animals, monsters, birds, fish, serpents, bosses, pets)

## Steps
1. DECISIONS (`ask_mode` in config.md, default `when_needed`): `Q1: Creation method — (Recommended) native: silhouette blockout via blender-ref when a reference exists, else primitives + BMesh + modifier recipes; sculpt (blender-sculpt) for organic or detailed forms; AI Image-to-3D only when the user asked for Tripo or Meshy`, `Q2: Target mode (game_realtime vs film_cinematic SubD) & dimensions`, `Q3: Sub-part PartSpec split`. Take the answers the brief and gateway constraints already give; use `(Recommended)` for the rest, labeled [ASSUMED] in `state.md`. Ask at most one question, after the first blockout screenshots (step 5).
2. SCENE & CHECKPOINT: verify metric units (`unit_scale 1.0`) via `docs/blender/scripts/scene_info.py`. Call `workflow_checkpoint` (`ensure_checkpoint` in `docs/blender/scripts/blender_kit_ops.py`). Create collection `COL_<Asset>`.
3. REFERENCE: if a reference exists and blender-ref has not run, run it first (measure, silhouette blockout, IoU gates); its blockout is this stage's starting mesh. Script Mode details: `references/reference-setup.md`.
4. NATIVE CONTEXT-FREE CREATION & SUBD AUTHORING (`blender-kit-mcp` / `docs/blender/scripts/blender_kit_ops.py`):
   - **Parametric Parts (`mesh_create_primitive` / `mesh_create_part`):** create `box`, `cylinder`, `cone`, `pyramid`, `sphere`, `icosphere`, `capsule`, `torus`, `blade_foil`, `arch`, `crystal_shard`, `starburst_glint`, `fang`, `spike` linked explicitly to `COL_<Asset>` with `target_mode`.
   - **Pro BMesh Operations (`mesh_bmesh_edit` / `kit_bmesh_edit`):** shape parts natively with `bevel`, `extrude`, `inset`, `subdivide_edges`, `bisect`, `taper_twist`, `spin_lathe`, and `symmetrize`.
   - **SubD Holding Loops & Creases (`mesh_subd_and_loops` / `kit_subd_and_loops`):** for `film_cinematic` or `dual_cage` assets, add 2-segment profile-1.0 quad holding loops (`action="add_holding_loops"`; default `offset_percent=8` of the adjacent edge, so a bolt and a car body get the same edge sharpness; pass `offset` only for an exact width in metres), set edge creases (`action="set_crease"`), set bevel weights (`action="set_bevel_weight"`), bridge/grid-fill loops, and attach Catmull-Clark `SUBSURF` (`action="setup_subsurf"`).
   - **3D Curves (`curve_create_tube`):** tapered tubes, cables, branches, handles.
   - **Modifier modeling (`mesh_modifier`):** non-destructive stacks. Recipes size themselves to the object: `mirror_x` (model half), `smooth` (SubD), `hard_surface` (angle bevel + weighted normals), `shell` (thickness), `array_line`, `array_ring` (fins, spokes, petals: `count`, `center`, `axis`), `lathe` (bottles, vases from a profile), `bend` / `twist` / `taper`, `rock`, `wireframe`. Any modifier by type with `action="add"` or several with `action="stack"`; `list`, `move`, `apply`, `apply_all`. Angles in degrees with a `_deg` suffix.
   - **Theme shapes:** lowpoly -> `recipe="lowpoly_facets"` (`count` = faces to keep); voxel -> `recipe="voxelize"` (`count` = blocks across); pixel -> lowpoly shapes, the look comes from blender-material; cartoon and anime -> `smooth` and rounded, exaggerated forms (theme Shapes row).
   - **Organic forms:** creatures, faces, rocks, bark, food, cloth: block out here, then blender-sculpt (`mesh_sculpt`).
   - **Transforms & Assembly (`mesh_transform_and_assemble`):** apply scale/rotation in pure BMesh (`apply_scale=True, apply_rotation=True, set_origin="BOTTOM_CENTER"`), join or organize parts, and bind materials.
   - **AI path (only when the user asked for Tripo or Meshy):** `generate_3d_start` (multi-view `image_paths` when there are several pictures) → `generate_3d_import` (cleans shells) → `mesh_reduce_to_budget(target_tris=<budget>)` (keeps a hidden `<name>_AIsrc` copy; outline IoU vs the original must stay >= 0.97) → `uv_unwrap_and_pack` → texture: `bake_maps(lp_obj_name=<mesh>, hp_obj_name=<name>_AIsrc, maps=['DIFFUSE','NORMAL'])` to keep the AI texture, or `material_recolor` to recolor (`hsv`, `tint`, `replace`) or split it into paintable parts (`split_by_color`). With a reference, it must also pass the blender-ref gates.
5. AI VISION COMPARE LOOP (`look` + `audit_run_isolated`):
   - Capture `look(mode="angles", views=["front", "right", "back", "three_quarter"], shading="material")` and `shading="wireframe"`.
   - Run `audit_run_isolated(audit_type="visual_match")` (`docs/blender/scripts/audit_visual_match.py`). Fix any silhouette or appendage mismatch before continuing.
   - With an orthographic reference, also run the silhouette check (`references/reference-setup.md` section 3). visual_match compares proportions only and passes a plain box of the right size; the IoU gate does not. Below the gate, fix the blockout before adding detail.
6. CLEAN & AUDIT: delete hidden interior faces; run `audit_run_isolated(audit_type="mesh")` (`docs/blender/scripts/audit_mesh.py` with `BUDGET = 1.5 * budget`).
7. SCREENS: save front, side, 3/4 shaded and wireframe views in `<session_dir>/assets/<asset>/screens/`.

## Hard rules
| Rule | Detail |
|---|---|
| Universal coverage | Always load the matching archetype file from `variants/` before modeling |
| Context-free native tools | Use `mesh_create_primitive`, `mesh_bmesh_edit`, `mesh_subd_and_loops`, `mesh_modifier`, and `mesh_transform_and_assemble` with explicit object names |
| Dual-target SubD rule | `film_cinematic` and `dual_cage` assets keep live Catmull-Clark `SUBSURF` + holding loops/creases; `game_realtime` exports never ship unapplied `SUBSURF` |
| Real size | Dimensions come from [USER] or [MEASURED] reference ratios |
| Strip AI double shells | Every AI-generated mesh MUST run `mesh_clean_and_strip_shells` |
| Vision verification | Never pass `blender-model` without inspecting `look` multi-angle screenshots against the reference |

## Done when
`audit_mesh.py` / `audit_run_isolated`: `ngons == 0`, `doubles == 0`, transforms applied, within stage budget; `audit_visual_match.py` pass; AI vision check confirms silhouette matches reference; screenshots saved.

## On fail
| Failure | Action |
|---|---|
| tris > 1.5 x budget in `game_realtime` | run `mesh_compile_target(target_mode="game_realtime")` or `docs/blender/scripts/optimize_quads_to_tris.py` |
| SubD pinching in `film_cinematic` | add holding loops or adjust crease weights via `mesh_subd_and_loops` |
| silhouette mismatch in `look` | refine with `mesh_bmesh_edit` / `mesh_transform_and_assemble` and re-screenshot |
| hands needed for a character | run blender-hands before topology |
| dense sculpt source | blender-retopo |
| forms too boxy for an organic object | blender-sculpt |

## Next
blender-sculpt when organic forms are needed, else blender-topology (then uv-bake). Characters: blender-hands first.
