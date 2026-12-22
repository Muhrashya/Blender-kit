---
name: blender-export
description: "Use when exporting a finished Blender asset to a file for another app, game engine or the web - FBX or GLB/glTF, axis and scale, apply modifiers, deform-only skeleton, animation clips, textures, naming, import test, driven by the export profile in engine.md. Triggers: export, FBX, GLB, glTF, import into another app, scale wrong, rotated 90."
---
# Export (engine profile driven)

## Requires
state.md qa = PASS for the CURRENT asset version (no STALE stages). `docs/blender/engine.md` (the export profile; default generic-gltf) filled: Import, Coordinates, Mesh rules, Rig, Animation, Materials, Export call. Theme: shapes, topology, textures, colours and timing travel in the file; toon, cel, halftone shading and compositor effects stay in Blender renders, and an inverted-hull outline exports only if the user wants it applied as geometry. Checkpoint.

## Inputs
Objects to export (names) | formats (from engine.md preferred) | clips (animated assets) | destination folder (`blender-out/<asset>/export/`).

## Steps
1. GATE: read state.md; any STALE or FAIL stage -> stop, route to it.
2. PROFILE: read engine.md. List every UNVERIFIED or [RECALLED] row that this export depends on; show it to the user in the report.
3. CHECKPOINT (`workflow_checkpoint(asset_name=..., tag="pre-export")` or `checkpoint.py`).
4. PREPARE a clean selection per `references/exporters.md` section 1 (deliverables only; no references, cameras, lights, simulation objects, helper bones).
5. TRIANGULATE only if engine.md says so (export copy or exporter option; never the working mesh).
6. OPTIONS & NATIVE EXPORT (`export_asset` / `kit_export_asset` in `docs/blender/scripts/blender_kit_ops.py`):
   - Call MCP tool `export_asset(objects=[...], asset_name=..., fmt="GLB"|"FBX"|"USD"|"ALEMBIC", options=..., require_ship=True)` (or `docs/blender/scripts/export_asset.py` in script mode).
   - `export_asset` verifies `last_qa_verdict == "SHIP"`, introspects supported exporter RNA properties for THIS Blender version, drops unsupported keys and reports them, and requires `export_ok=True` with `bytes > 0`.
7. VERIFY in Blender: re-import into a temporary scene or inspect the file size and object list (exporters.md section 3).
9. REPORT: file paths, bytes, options used, options dropped, engine.md rows relied on that are UNVERIFIED/[RECALLED], and the engine import test steps from engine.md.
10. LOG: assets.md row (Status SHIP, date), state.md.

## Hard rules
| Rule | Detail |
|---|---|
| No SHIP, no export | qa verdict required for this version |
| Introspect options | never pass an exporter argument that the introspection list does not contain |
| Engine facts | only from engine.md with their labels; UNVERIFIED rows are disclosed, never filled |
| Clean selection | `use_selection` true; deliverables only |
| Scale and axis | from engine.md; unknown -> export a 1 m cube first and ask the user to measure it in the engine |
| Textures | relative paths or packed; report where they are |
| File check | exists and non-empty, or the export did not happen |

## Done when
`EXPORT_OK=True`, file(s) verified, report delivered with the import test steps, assets.md updated.

## On fail
| Failure | Action |
|---|---|
| Option not supported | script reports dropped keys; use the version's equivalent from the introspection list |
| Empty or tiny file | wrong selection; modifiers hiding geometry; re-check selection and visibility |
| Wrong scale/rotation in engine | blender-diagnose row C; adjust options per engine.md; re-export |
| Animations missing | animation option (name differs per version) from introspection |
| STALE stages | run blender-qa again |

## Next
User runs the engine import test; then blender-qa logs the result, or blender-diagnose if the engine shows a problem.
