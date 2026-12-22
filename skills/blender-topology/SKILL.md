---
name: blender-topology
description: "Use when a mesh needs the right faces - clean quads that smooth without pinching (film, close-ups), few triangles within a budget (games, apps), loops where a body bends, no ngons, bad poles, double shells - or when asked about edge flow, polycount, subdivision, holding loops. Triggers: topology, edge flow, tris, polycount, quads, subd."
---
# Topology (one clean mesh -> smooth for film, light for a game)

## Requires
A mesh from blender-model, blender-hands or blender-retopo. `brief.md`: `target_mode`, does it bend, theme, closest view; a triangle budget for real-time files. A still object that is only rendered and looks clean needs no more than step 4.

## Inputs
Object names | `target_mode` | budget (`config.md` row) | bends or not | skeleton or landmarks, if there are any.

## Steps
1. WHAT IS IT FOR? It decides the faces:
   | `target_mode` | Faces | Ends as |
   |---|---|---|
   | `film_cinematic` | quads on everything curved, a loop beside every edge that must stay crisp | live SubD |
   | `game_realtime` | quads round the joints, everything else as few triangles as the look allows | the fewest triangles that look the same, never above the budget |
   | `dual_cage` | both from one mesh | `<name>_HP` and `<name>_LP` |
   Not said: pictures and films = film, files = game [ASSUMED]; say it in one line.
2. READ `references/rules.md`; when it bends also `docs/blender/reference/deformation-zones.md`; when dense meets coarse `docs/blender/reference/transition-patterns.md`. Pictures of all three: `docs/blender/reference/figures/`.
3. PREPARE by kind:
   - Film: `mesh_subd_and_loops(action="add_holding_loops", offset_percent=8)` or `action="set_crease"` on edges that stay sharp.
   - Bends: three loops at every joint, the middle one on the joint; no pole and no triangle beside them.
   - Built from closed parts (robot, armour, furniture): nothing to do, parts that hang on one bone never bend.
4. COMPILE: `mesh_compile_target(obj_name="SM_Lamp", target_mode="game_realtime", tri_budget=3000)`. Real-time: welds seams, removes double shells, merges flat areas, keeps the quads round the joints, cuts the rest into triangles. Film: sets up the SubD. The quad mesh is kept inside the file, so the target can change later and edits are never lost.
5. FEWEST TRIANGLES (every real-time file, every still object): `mesh_optimize(objects=[...all parts...], seen_px=600)`. It takes out flat areas, faces nobody can see and every corner whose loss moves the surface by less than a pixel; joints keep their rings. `seen_px` = how large the whole model is at most on the screen: 300 far away, 600 normal, 1080 and more close up. `heaviest` names the parts that cost most for what they show: rebuild those simpler (fewer sides, a rim as paint instead of relief). A fixed number: `target_tris=3000`; `change_px` in the answer says how far the shape gave way, above 2 it shows.
6. AUDIT: `audit_run_isolated(audit_type="topology", target_objects=[...], target_mode="game_realtime")`, then `audit_type="mesh"` with `budget=`. Script mode: `docs/blender/scripts/audit_topology.py` and `docs/blender/scripts/audit_mesh.py`.
7. LOOK: `look(mode="angles", views=["front", "right", "three_quarter"], shading="wireframe")`. Loops that follow the form, nothing dense on flat ground or where nobody looks.

## What must be true
| Check | Real-time | Film |
|---|---|---|
| Faces with more than 4 corners | 0 | 0 |
| Triangles on curved surfaces | allowed where nothing bends | 0 |
| Poles or triangles beside a joint that bends | 0 | 0 |
| Double shells, loose points, open seams | 0 | 0 |
| Scale and rotation applied | yes | yes |
| Size | the fewest that look the same, under the budget | quads within the role row, SubD does the rest |
| Drawing, rims, screws, seams that do not change the outline | texture | texture or relief, as close as the shot goes |

## Hard rules
| Rule | Detail |
|---|---|
| Outline first | faces belong where the outline curves or a body bends, nowhere else |
| Never lose a joint loop | over budget: hidden faces, small details, flat areas and round sides go first (`references/rules.md` section 6) |
| Keep the quads | triangles are made by the compile and optimize steps, not by hand |
| Budget first | the number stands in brief.md before the first shape; the table in config.md is a ceiling, not a goal |
| Names, not selection | audits and tools get object names |

## Done when
Both audits pass for the target; real-time: `mesh_optimize` ran and the look is unchanged; the wireframe pictures were looked at; triangles (or quads) before and after reported [MEASURED].

## On fail
| Failure | Action |
|---|---|
| ngons, thin or bent quads, poles beside joints, triangles on a curved film mesh | blender-topology-fix |
| Defects everywhere, or a scan or sculpt | blender-retopo |
| Over budget | `mesh_optimize(target_tris=<budget>)`; `change_px` above 2: the cut order in `references/rules.md` section 6, details as paint; still over: say what would have to go and ask |
| Pinched under SubD | holding loops closer to the edge, poles off the curve |
| Hands wrong | blender-hands |

## Next
Files with textures: blender-uv-bake. Things that bend: blender-rig. Pictures only: blender-material.
