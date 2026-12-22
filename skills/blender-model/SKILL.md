---
name: blender-model
description: "Use when building or changing ANY 3D object in Blender, in any theme, from words or a picture - furniture, tools, food, toys, machines, gadgets, weapons, vehicles, buildings, rooms, plants, rocks, people, animals, monsters, signs - for a picture, a film, a game, an app or 3D printing. Triggers: model, make, build, create, buat, bikin."
---
# Model (any object)

## Requires
`brief.md` (what it is, what for, theme). `docs/blender/theme.md` rows Shapes and Topology and budgets. `ref-analysis.md` when a picture exists. `state.md`.

## Inputs
Kind of object -> read ONE file from `variants/` (the nearest one when none fits exactly):
- `variants/prop.md` (everyday things, furniture, tools, food, loot, toys, signs)
- `variants/hard-surface.md` (machines, robots, electronics, gadgets, sci-fi panels, appliances)
- `variants/weapons-armor.md` (swords, axes, bows, firearms, shields, helmets, armor)
- `variants/vehicles.md` (cars, bikes, boats, aircraft, spaceships, trains, tanks, mechs)
- `variants/architecture-interior.md` (buildings, rooms, arches, stairs, roofs, built-in furniture)
- `variants/env-kit.md` (walls, floors and trims that snap together)
- `variants/nature-foliage.md` (trees, plants, rocks, cliffs, terrain, crystals)
- `variants/character.md` (people, avatars)
- `variants/creature.md` (animals, monsters, birds, fish, serpents, pets)

## Small changes to something that exists
Do these directly, then one `look`; no plan, no steps below. "It" = the object of the last answers.
| Asked for | Call |
|---|---|
| bigger, smaller, an exact size | `mesh_transform_and_assemble(obj_name="SM_Mug", scale=1.2)` or `size=[null, null, 0.12]` (metres, null keeps the proportions) |
| move, turn, put it on the table | the same tool: `move=[0.1, 0, 0]`, `rotation_deg=[0, 0, 30]`, `stand_on="SM_Table"` |
| one more, a row, a ring | `copy_as="SM_Mug02"` with a new place; many: `mesh_modifier(recipe="array_line", count=6)`, `recipe="array_ring"`; all over a surface: blender-scene |
| a hole, a slot, a window | a closed shape `CUT_Hole` through the wall, then `mesh_modifier(obj_name="SM_Wall", mod_type="BOOLEAN", settings={"object": "CUT_Hole", "operation": "DIFFERENCE"})` |
| rounder or sharper edges | `mesh_modifier(recipe="hard_surface")`, or `mesh_bmesh_edit(operation="bevel")` on a selector |
| delete it | `delete=true`, with its parts `delete="with_children"`; `workflow_checkpoint` first |
| another colour or surface | blender-material |

## Steps
1. WHAT MAKES IT THIS THING? Write four lines before the first shape: the outline in one sentence, the 3-5 parts in order of size, the detail that everybody would miss if it were gone, and for a real-time file the triangle number (role row in config.md, lower half). Real size in metres.
2. DECIDE the way (say it in one line, [ASSUMED] when nobody said it; ask at most one question, after step 6):
   | Case | Way |
   |---|---|
   | a picture or a named real thing | blender-ref first: its blockout is the start |
   | hard, clear shapes | primitives + `mesh_bmesh_edit` + `mesh_modifier` recipes |
   | round around an axis | `mesh_modifier(recipe="lathe")` |
   | organic: body, face, food, rock, folds | rough shape here, then blender-sculpt |
   | tubes, cables, branches, handles | `curve_create_tube(smooth=true)` through 4-8 points |
   | limbs, torso, helmet, boots, horns, tails, trunks | `curve_create_tube(points=[...], sizes=[[width, depth], ...], sides=8)`: rings, one at every joint |
   | plates with an outline: armour, wings, feathers, blades, emblems, stars, signs, letters, frames | `mesh_from_outline(points=[[x, z], ...], profile="gem")`: raised middle, twin on the other side; `rim=` makes a real frame (only where the relief is seen: it costs 6-10 times a flat plate, `bevel=0` is the lightest) |
   | the user names Tripo or Meshy | step 7 |
3. PREPARE: metric units (`docs/blender/scripts/scene_info.py`), `workflow_checkpoint` (script mode: `ensure_checkpoint` in `docs/blender/scripts/blender_kit_ops.py`), collection `COL_<Asset>`. Script mode with a picture: `references/reference-setup.md`.
4. BIG SHAPES FIRST: one part = one object `SM_<Asset>_<Part>`, real size, right place. `mesh_create_primitive` shapes: box, cylinder, cone, pyramid, sphere, icosphere, capsule, torus, blade_foil, arch, crystal_shard, starburst_glint, fang, spike, figure (a standing person as stand-in). `location` is the point the shape STANDS on, `size` its width, depth, height; read `bounds_m` in the answer: does it touch its neighbours? Then `look` from three sides: is the outline right? Only then go on.
5. SHAPE THE PARTS:
   - `mesh_bmesh_edit`: bevel, extrude, inset, subdivide_edges, bisect, taper_twist, spin_lathe, symmetrize.
   - `mesh_modifier` recipes (sizes fit the object): mirror_x (model half), smooth (SubD), hard_surface (bevel + clean shading), shell (thickness), array_line, array_ring (fins, spokes, petals: `count`, `center`, `axis`), lathe, bend, twist, taper, rock, wireframe, voxelize, lowpoly_facets. Any modifier by type with `action="add"`, several with `action="stack"`; list, move, apply, apply_all. Angles in degrees with a `_deg` suffix.
   - Smooth film models: `mesh_subd_and_loops(action="add_holding_loops")` keeps edges crisp under SubD (`offset_percent=8` of the edge length, so a bolt and a tower get the same sharpness), `action="set_crease"`, `action="set_bevel_weight"`, `action="setup_subsurf"`.
   - Theme: lowpoly -> `recipe="lowpoly_facets"` (`count` = faces to keep); voxel -> `recipe="voxelize"` (`count` = blocks across); pixel -> low-poly shapes, the look comes from blender-material; cartoon, anime -> rounded, exaggerated forms; realistic -> real thickness, gaps, small bevels, slight irregularity.
   - Put together with `mesh_transform_and_assemble`: `parent_name=` (parts that move), `join_objects=[...]` with `new_name="SM_<Asset>"` (parts that never do; modifiers applied before: `mesh_modifier(action="apply_all")`), `set_origin="BOTTOM_CENTER"`.
6. COMPARE LOOP (at most 3 rounds, biggest difference first):
   - `look(mode="angles", views=["front", "right", "back", "three_quarter"], shading="material")` and `shading="wireframe"`.
   - With a picture: `render_mask_compare` (outline) and `ref_compare_look` (colours and lines inside it, with a list of what to fix), then your own eyes (thickness, depth). `audit_run_isolated(audit_type="visual_match")` compares only the proportions: a plain box of the right size passes it.
   - Without one: is every noun and adjective of the request visible? Would a stranger name the object from the outline alone?
7. AI MESH (only when the user named Tripo or Meshy): `generate_3d_start` (several pictures: `image_paths`) -> `generate_3d_import` -> `mesh_reduce_to_budget(target_tris=<budget>)` (keeps a hidden `<name>_AIsrc`; outline IoU with the original stays >= 0.97) -> `uv_unwrap_and_pack` -> `bake_maps(lp_obj_name=<mesh>, hp_obj_name=<name>_AIsrc, maps=["DIFFUSE", "NORMAL"], apply=true)` to keep its texture, or `material_recolor` to change it (`split_by_color` makes paintable parts). With a reference it must pass the blender-ref gates too.
8. CLEAN: delete hidden inner faces, `mesh_clean_and_strip_shells` on every imported mesh, `audit_run_isolated(audit_type="mesh")` (`docs/blender/scripts/audit_mesh.py`; for real-time files `BUDGET = 1.5 * budget` at this stage).
9. SAVE the pictures (front, side, 3/4, wireframe) to `<session_dir>/assets/<asset>/screens/`.

## Hard rules
| Rule | Detail |
|---|---|
| Outline before detail | no small part while the big shapes are wrong |
| Real size | from [USER], [MEASURED], [DOC] or the variant's table |
| Real thickness | nothing is a paper-thin sheet: boards, cloth, glass, metal have a wall |
| Parts that move stay separate | with the origin on their hinge or axle |
| Explicit names | tools with object names; never the current selection |
| Paint before polygons | what changes neither the outline nor the light on it (stripes, rims, emblems, panel lines, small screws) is texture, not mesh |
| Film and game | film keeps the live SubD and only the needed detail for the closest shot; real-time files never leave with an unapplied `SUBSURF` |
| Follow the request | the variant files are examples, not limits: an object they do not name is built from the nearest one |

## Done when
A stranger can name the object from the outline; it matches the reference or every word of the request; `audit_run_isolated(audit_type="mesh")`: ngons 0, doubles 0, transforms applied; pictures saved.

## On fail
| Failure | Action |
|---|---|
| Does not look like it | go back to step 1: outline, proportions, the one missing detail; measure with blender-ref |
| Looks like a toy or a block | bevels, real thickness, gaps between parts, one or two uneven details |
| Pinched or lumpy under SubD | holding loops or crease weights with `mesh_subd_and_loops`; fewer poles on curves |
| Too boxy for something organic | blender-sculpt |
| Too many triangles (real-time file) | `mesh_optimize` (its `heaviest` says where they sit), relief frames and bevels as paint, then `mesh_compile_target(target_mode="game_realtime")` |
| Dense sculpt or scan as source | blender-retopo |
| Hands needed | blender-hands before topology |

## Next
blender-sculpt for organic forms, else blender-topology, then blender-material. Characters: blender-hands first. Only a stand-in for a film: back to blender-film.
