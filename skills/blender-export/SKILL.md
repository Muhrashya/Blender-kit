---
name: blender-export
description: "Use when a finished object, character, animation or scene must leave Blender as a file - GLB/glTF, FBX, USD, Alembic, OBJ, STL, PLY - for a game, an app, a website, another 3D program or a 3D printer; axis and scale, applied modifiers, baked textures, skeleton, clips, shape keys, import test. Triggers: export, FBX, GLB, STL, import into, scale wrong, rotated 90, ekspor."
---
# Export (a file for another program)

## Requires
state.md qa = PASS for the CURRENT version (no STALE stages). `docs/blender/engine.md`: the export profile (default generic-gltf, with a table of which format fits where). Pictures and videos are not exported: blender-render.

## Inputs
Objects (names) | where the file goes | format (else from the profile) | clips | destination folder (default `blender-out/<asset>/export/` in the project, so the user finds the file).

## Steps
1. GATE: read state.md; any STALE or FAIL stage -> stop, route to it.
2. FORMAT from the destination: game, web, viewer GLB; older programs FBX; film programs USD or ALEMBIC; 3D printer STL; plain mesh OBJ or PLY. Read engine.md; list every UNVERIFIED or [RECALLED] row this export depends on and show it in the report.
3. WHAT TRAVELS? Tell the user before, not after:
   | In Blender | In the file |
   |---|---|
   | procedural materials | bake first: `bake_maps(..., apply=true)`; flat colours and glow: `palette=true`, one tiny picture for all objects |
   | toon, cel, halftone look, `glow=` of the render | stays in Blender (glowing colours travel; the shine round them is a setting of the other program); colours travel; an outline shell only when applied as geometry |
   | hair strands | `output="cards"` or `output="locks"` |
   | cloth, jelly | shape keys (`shape_keys=true` in `sim_setup`) or Alembic |
   | rain, smoke, fire, sea, scatter instances | sheets, meshes or `output="objects"` |
   | lights, cameras | cameras in glTF; lights as an exporter option; else rebuilt |
4. CHECKPOINT: `workflow_checkpoint(asset_name=..., tag="pre-export")` (script mode: `docs/blender/scripts/checkpoint.py`).
5. PREPARE per `references/exporters.md` section 1: only deliverables; no references, stand-ins, simulation helpers, cutters.
6. EXPORT: `export_asset(objects=[...], asset_name=..., fmt="GLB", require_ship=True)` (script mode: `docs/blender/scripts/export_asset.py`). It uses only options that this Blender knows, reports the ones it dropped, and leaves modifiers unapplied on objects with shape keys (applying removes the keys; it says so in `notes`). Triangulate only if engine.md says so, on a copy.
7. VERIFY: `export_ok` true, `bytes` > 0; import the file into an empty scene: size in metres, facing, materials, clips, shape keys (exporters.md section 3).
8. REPORT: file paths, bytes, options used and dropped, notes, unverified rows, and the import test steps from engine.md for the user.
9. LOG: assets.md row (Status SHIP, date), state.md.

## Hard rules
| Rule | Detail |
|---|---|
| No SHIP, no export | the QA verdict is for this version |
| Introspect options | never pass an exporter argument that this Blender does not list |
| Facts about other programs | only from engine.md with their labels; UNVERIFIED rows are said, never filled |
| Clean selection | deliverables only |
| Scale and axis | from engine.md; unknown -> export a 1 m cube first and ask the user to measure it there |
| 3D print | STL is written in millimetres; closed mesh, walls at least 1.2 mm, flat side down |
| File check | exists and is not empty, or the export did not happen |

## Done when
`export_ok` is true, the file was imported again and looks the same, the report with the test steps is delivered, assets.md is updated.

## On fail
| Failure | Action |
|---|---|
| Option not supported | the tool reports dropped keys; use this version's equivalent |
| Empty or tiny file | wrong names, hidden objects, modifiers that hide geometry |
| Grey or missing textures | not baked, or not applied: step 3 |
| Wrong size or rotation there | blender-diagnose table C; options per engine.md; export again |
| Clips or face shapes missing | animation option of this version; notes about shape keys |
| STALE stages | run blender-qa again |

## Next
The user runs the import test; then blender-qa logs the result, or blender-diagnose if something is wrong there.
