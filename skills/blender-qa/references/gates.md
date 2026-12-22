# Required checks by type

Contents: 1 objects | 2 characters and movement | 3 effects | 4 scenes, light, films, renders

Names like audit_uv are scripts in `docs/blender/scripts/`. Over the MCP: `audit_run_isolated(audit_type="all")` runs mesh, topology and match (with `armature_name` also the rig) and writes the verdict that `export_asset` asks for; `audit_type` "uv", "naming", "anim", "rig" and "scene" run one check each.

## 1. Objects
| Type | Required audits | Required pictures |
|---|---|---|
| object, building, module | audit_mesh (budget only for real-time files), audit_topology, audit_uv when textures are used, audit_naming | front, side, back, 3/4, wireframe |
| with a reference | also `render_mask_compare`: SIDE >= 0.92, FRONT and TOP >= 0.88, no `gaps_closed`; and `ref_compare_look` `pass` for every view with a drawing: outline >= 0.97, colour >= 0.90, lines >= 0.80 | diff and comparison pictures |
| real-time file | `mesh_optimize(objects=[...], dry_run=true)` saves less than 10 percent; triangles under the budget row | wireframe |
| look (any theme) | `look_apply_theme` action check; the theme's Audit overrides row applied | material view and a render in the theme's engine |
| sculpt | audit_mesh; no coarse warning on the last strokes | 4 sides, wireframe |
| 3D print | audit_mesh with ALLOW_OPEN off (closed, no holes), smallest wall at least 1.2 mm | 4 sides |

## 2. Characters and movement
| Type | Required audits | Required pictures |
|---|---|---|
| char | audit_mesh, audit_topology (ARMATURE, SYMMETRIC), audit_uv, audit_rig, audit_naming | front, side, back, wireframe, 3 joint test poses |
| hands | audit_mesh (hand budget), audit_topology (ARMATURE), audit_rig if rigged | back, palm, side, 90-degree curl |
| hair | right output for the target (strands only for renders, locks or cards for files); count reported | front, side, back, top |
| face | `anim_face(action="list")` names every needed shape; blink closes | neutral, each used expression, blink, 3 sound shapes |
| anim | audit_anim, audit_naming | key poses per clip, frame strip |

## 3. Effects
| Type | Required audits | Required pictures |
|---|---|---|
| fx-mesh | audit_mesh (ALLOW_OPEN, CHECK_UV_RANGE), audit_naming | dark and light background, real viewing distance |
| fx-flipbook, sprites | audit_flipbook, audit_fx_style (THEME) for effects | sheet preview on dark and light |
| fx-chunks | audit_mesh per piece, audit_naming | assembled and exploded view |
| sim | `sim_setup(kind="list")`: baked, no error; volume kept for broken things | start, middle, end; closest contact point |

## 4. Scenes, light, films, renders
| Type | Required audits | Required pictures |
|---|---|---|
| scene | audit_run_isolated scene; sizes against a 1.75 m stand-in | top, eye height, every shot |
| light | brightness values of `look` without warnings; subject readable in grey | one per shot or 3/4 view |
| camera | `camera_shot(action="audit", name="all")`; shot-list.md without empty purposes | start, middle, end per shot |
| film | scene audit; one shot per beat; planned length = sum of the shots; animatic seen by the user | storyboard, then rendered storyboard |
| render | job `done`, `pass` true or warnings explained; size, fps and length as in the brief | first, middle, last frame of the finished file |
Any type also: labels of every value taken from engine.md; state.md has no STALE stage.
