---
name: blender-ref
description: Use when the user gives a reference picture, blueprint or names a real model to copy ("like this picture", "make a Toyota Supra", "match this", "dari gambar", "kayak gambar ini", "sesuai referensi"). Measures each view to metres, builds a blockout that matches the outlines, scores it with silhouette IoU, and hands a matching shape to blender-model.
---
# Reference match

## Requires
config.md, brief.md started (asset name, role). Pictures readable by Blender. MCP tools `ref_measure`, `ref_setup`, `mesh_from_silhouettes`, `mesh_loft_sections`, `render_mask_compare`; Script Mode: the same `kit_*` functions in `docs/blender/scripts/blender_kit_ops.py`.

## Inputs
Pictures: side, front and top views (blueprints are best), or a named model. One real size: spec sheet [DOC] or the user [USER]. Theme: whatever the picture or the prompt shows (a built-in theme, or a custom theme made from the picture with `/blender-setup theme <name>`); there is no fixed default.

## Steps
1. IDENTIFY: a named real model → look up length, width, height, wheelbase and tyre size [DOC]. Tyre size gives the wheel: `rim_in * 25.4 + 2 * width_mm * aspect / 100` mm (245/40R18 = 653 mm). Unnamed or stylized → proportions come from the picture, overall size from brief.md or the vehicles variant of blender-model [ASSUMED].
2. VIEWS: sort the pictures into SIDE, FRONT and TOP. Orthographic views are measured; a perspective photo only gives details and colours, and anything read off it is [ESTIMATED].
3. MEASURE, SIDE first (it gives length and height): `ref_measure(asset_name, view, image_path, length_m | width_m | height_m, facing, landmarks_px)`. `facing` = where the front points in the picture. SIDE landmarks: each wheel centre `[x, y]` and `tyre_radius` in picture pixels. Open the saved mask: white must be exactly the object (body and tyres); if not, pass `polygon_px` (outline points) or `mask_path`. `checks.error_pct` above 3 means a wrong ruler, a cropped picture or perspective.
4. SET UP: `ref_setup(asset_name)` → `REF_*` image empties at real size and `CAM_Ref_*` ortho cameras. Palette hex quantiles: `docs/blender/scripts/measure_ref.py` [MEASURED].
5. BLOCKOUT: `mesh_from_silhouettes(asset_name, cutouts=[arch per wheel], wheels=[{y, z, radius, width, track}])`. Arch: centre = wheel centre, radius = the arch in the picture (about 1.1 x tyre radius). Track and tyre width from the FRONT view or the spec.
6. VERIFY: `render_mask_compare(asset_name, objects=[blockout + wheels])`. Gates [START]: SIDE >= 0.92, FRONT and TOP >= 0.88. Below a gate: fix what `fix_first` names (grow where blue, shrink where red in the diff images), re-measure if a scale check failed; at most 3 loops. Report each IoU [MEASURED].
7. SMOOTH BODY when the theme is not low poly, faceted, voxel or pixel: `mesh_from_silhouettes(name="<asset>_Full", cutouts=arches, fill_cutouts=True)`, then `mesh_loft_sections(name="SM_<asset>_Body", source_obj="<asset>_Full", cutouts=arches)` (all quads, SubD fitted to the blockout, arches cut live). Hide `<asset>_Full` and run step 6 on body + wheels. Low poly, voxel or pixel themes: the blockout from step 5 can be the base mesh.
8. SHOW: `look` from the front, side and three-quarter views with the reference behind, plus the diff images, before asking anything. Record views, sizes, IoU per view and every [ASSUMED] hidden part in `blender-out/<asset>/ref-analysis.md` (template `docs/blender/templates/ref-analysis.md`, guide `references/analysis-guide.md`).
9. AI ONLY ON REQUEST: when the user asks for Tripo or Meshy, call `generate_3d_start(image_paths=[front, left, back, right])`, import, scale to the measured size and pass the same gates; then the AI cleanup path in blender-model.

## Hard rules
| Rule | Detail |
|---|---|
| Measure first | With a picture, no body is modeled before `ref_measure` of at least the SIDE view |
| Gate | Never hand over below the gates; every IoU is reported [MEASURED] with its diff image |
| Follow the reference | The picture or the prompt sets the theme; never swap in a default look |
| One scale | Every view is scaled from a real size [DOC]/[USER] or from an already measured view |
| Observed vs assumed | Hidden sides and parts are [ASSUMED], never described as seen |
| AI on request | `generate_3d_start` runs only when the user asked for Tripo or Meshy |

## Done when
Every measured view passes its gate within 3 loops; landmarks and sizes recorded; screenshots and diff images shown; ref-analysis.md filled.

## On fail
| Failure | Action |
|---|---|
| Mask includes background, shadow or text | pass `polygon_px` or `mask_path`; raise `bg_distance` for shadows |
| Views disagree (scale check above 3%) | check `facing`, cropping and the ruler; a perspective picture stays [ESTIMATED] |
| Gate still failing after 3 loops | show the diff images, name the view and area, ask for a cleaner picture or record a waiver |
| Only a side view | build from SIDE with width from the spec or brief; FRONT and TOP are [ASSUMED] and not gated |

## Next
blender-model (details: lights, grille, mirrors, panel gaps; its vehicles variant), then blender-topology.
