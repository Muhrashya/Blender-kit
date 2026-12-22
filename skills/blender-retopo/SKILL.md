---
name: blender-retopo
description: "Use when a sculpt, scan, boolean-heavy or AI-generated mesh needs a clean new mesh with good edge flow - light for a game or app, or an even quad cage that smooths well for film and animation - ready for baking, UV and rigging. Triggers: retopo, retopology, remesh, high poly to low poly, clean quads from a sculpt, messy AI mesh."
---
# Retopology (high -> low, rig-ready)

## Requires
Source mesh (HP = the detailed version, LP = the new clean one). Brief with target, theme, bends yes/no, budget for real-time files. Checkpoint.

## Inputs
HP object name | target faces (real-time: tris budget; film: cage quads from config.md, SubD does the rest) | deforming? | symmetric?

## Steps
1. CHECKPOINT (`workflow_checkpoint(asset_name=..., tag="pre-retopo")` or `checkpoint.py`). Duplicate HP as `SM_<Name>_HP` (or use `mesh_compile_target(target_mode="dual_cage")` to backup `.kit_cage_<obj>`), hide it. Never edit the original.
2. CLEAN HP: call `mesh_clean_and_strip_shells(strip_inner_shells=True)` and `mesh_transform_and_assemble(apply_scale=True)`. Run `audit_run_isolated(audit_type="mesh", budget=0)` on HP to read tris.
3. PLAN (write in state.md Decisions): method from `references/methods.md` section 1, target quads = budget / 2, guide loops for joints and eyes/mouth from `docs/blender/reference/deformation-zones.md`.
4. BUILD LP: follow the chosen method in methods.md. Create the LP as a new object `SM_<Name>_LP` (characters: `SK_<Name>_LP`).
5. CLEAN LP: `audit_run_isolated(audit_type="topology", target_objects=[...])`. Apply blender-topology-fix recipes (`mesh_subd_and_loops`, `topo_optimize_quads_to_tris`) until its Done thresholds hold.
6. PROJECT: shrinkwrap LP onto HP (`mesh_modifier(obj_name=LP, mod_type="SHRINKWRAP", settings={"target": HP, "wrap_method": "NEAREST_SURFACEPOINT"}, apply_now=True)`), apply (methods.md section 3). Re-audit.
7. SILHOUETTE: screenshots HP vs LP, front, side, 3/4, same camera. Reject if the outline differs visibly.
8. BUDGET: real-time: tris <= budget, else cut with the blender-topology section 6 order (never joint loops first). Film: quads within the cage row, SubD on, the fine detail as displacement or normal map from HP.
9. KEEP HP until the bake is verified (blender-uv-bake).

## Hard rules
| Rule | Detail |
|---|---|
| Quadriflow counts quads | target_faces = budget_tris / 2 |
| Auto result is a start | after quadriflow always run blender-topology-fix on the LP |
| Hard-surface | rebuild by hand from primitives; no auto-remesh |
| Rigged targets | no decimate, ever |
| Names | LP/HP suffixes per config.md |
| Poles | outside joint zones; jaw/eye/mouth rings preserved |
| HP | hidden, never deleted before bake verification |

## Done when
LP passes audit_mesh and audit_topology Done thresholds; tris <= budget; silhouette HP vs LP matches; LP and HP named; screenshots saved; state.md updated.

## On fail
| Failure | Action |
|---|---|
| Auto remesh ignores joints/eyes | add guide loops (methods.md section 2) and rerun, or build those regions by hand |
| LP loses silhouette | raise target quads by 10 percent, remove detail elsewhere |
| Over budget | blender-topology cut order |
| HP unusable (non-manifold, holes) | clean HP (methods.md section 4) before remesh |

## Next
blender-uv-bake (HP + LP) then blender-material, blender-rig (deforming).
