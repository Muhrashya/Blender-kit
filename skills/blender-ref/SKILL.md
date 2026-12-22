---
name: blender-ref
description: "Use when the user gives a picture, blueprint, sketch or screenshot to copy, or names a real thing to match - any object: furniture, tools, weapons, buildings, vehicles, characters, animals, food, signs (\"like this picture\", \"1:1\", \"same design\", \"match this\", \"dari gambar\", \"kayak gambar ini\", \"persis\"). Matches the outline, the colours and the drawing inside it, and scores all three."
---
# Reference match (any object, 1:1)

A match has three parts: the OUTLINE, the COLOURS inside it and the LINES drawn in it. A figure with the right outline and the wrong inside is not the design. Each part is measured, not guessed.

## Requires
config.md, brief.md started (asset name, role). Pictures readable by Blender. MCP tools `ref_measure`, `ref_trace`, `ref_setup`, `mesh_from_silhouettes`, `mesh_from_outline`, `mesh_loft_sections`, `render_mask_compare`, `material_from_ref`, `ref_compare_look`; Script Mode: the same jobs as `kit_*` functions in `docs/blender/scripts/blender_kit_ops.py`.

## Inputs
Pictures: side, front and top views (blueprints are best), or the name of a real thing. One real size: a spec sheet [DOC], the user [USER], or a ruler in the picture. Theme: whatever the picture or the prompt shows (a built-in theme, or a custom one made from the picture with `/blender-setup theme <name>`); there is no fixed default.

## Steps
1. IDENTIFY: a named real thing -> look up its length, width and height [DOC]. Unnamed or stylized -> proportions from the picture, overall size from a ruler or the brief [ASSUMED]. What to look up and mark per kind of object: `references/object-classes.md`.
2. KIND OF SHAPE decides the way to build:
   | Shape | Way |
   |---|---|
   | round around an upright axis: vase, lamp, bottle, cup, barrel, column, bowl | step 5 with `method="revolve"` (automatic when the top view is a circle); `wall_m` makes it hollow |
   | blocky or mixed: furniture, buildings, tools, weapons, machines, gadgets | step 5 hull from side + front + top, then real parts over it |
   | one smooth closed body: vehicle body, boat hull, helmet, fish, fruit | step 5, then step 7 (loft) |
   | body with limbs: person, animal, monster, tree | step 5 hull as a guide; loft or sculpt every limb by itself (blender-sculpt) |
   | flat with an outline: sign, logo, leaf, key, blade, emblem | step 4, then one call: `mesh_from_outline(points_px=[...rough corners...], snap_px=4, asset_name=...)` |
   | only ONE picture, any drawn or detailed thing: figure, armour, robot, creature, gadget, weapon, wings | `references/figure-from-picture.md`: exact parts from rough corners, depth from left-right pairs, the drawing as paint |
3. VIEWS: sort the pictures into SIDE, FRONT and TOP. length = front to back, width = left to right. Orthographic views are measured; a perspective photo only gives details and colours, and anything read off it is [ESTIMATED].
4. MEASURE the clearest view first (SIDE for long things, FRONT for things that face you): `ref_measure(asset_name="Chair", view="SIDE", image_path="...", height_m=0.9, facing="left")`. `facing` = where the front points in the picture. Then look at the saved mask: white must be exactly the object, black inside it only where you can see through it. `holes`: "auto" keeps openings that show plain background; `holes="fill"` for windows, glass, white paint and line drawings; `holes_px` cuts an opening by hand. Wrong outline: `polygon_px` or `mask_path`. Something held on one side: `axis_px` = the middle of the body. Seen a little from the side: `turn_deg`, found with `pairs_px`. `landmarks_px` turns any point you mark into metres. `checks.error_pct` above 3 means a wrong ruler, a cropped picture or perspective. Then `ref_setup(asset_name="Chair")`: pictures at real size plus matching cameras.
5. BLOCKOUT: `mesh_from_silhouettes(asset_name="Chair")`. Separate pieces and openings stay; `symmetric` is decided from the pictures (a mug keeps its handle on one side). `assumed` in the answer names a depth nobody measured: measure it or say it. Extra shapes: `cutouts` (circle, box, polygon in any view), `round_parts` (wheels, knobs, legs, lenses).
6. VERIFY: `render_mask_compare(asset_name="Chair", objects=[...all parts...])`. Gates [START]: SIDE >= 0.92, FRONT and TOP >= 0.88, and no `gaps_closed`. Below a gate: do what `fix_first` says (grow where blue, shrink where red in the diff pictures); at most 3 loops. Report each IoU [MEASURED].
7. SMOOTH BODY (one closed body, and the theme is not low poly, voxel or pixel): `mesh_from_silhouettes(name="Body_Full", cutouts=[...], fill_cutouts=true)`, then `mesh_loft_sections(name="SM_Body", source_obj="Body_Full", cutouts=[...])`: all quads, SubD fitted to the blockout, openings cut live. `branched_sections` above 0 means the shape has limbs or gaps: loft it in parts. Hide the source, run step 6 again.
8. PAINT the drawing on it: `ref_trace(asset_name="Chair", view="FRONT")` reads every coloured region of the picture, `material_from_ref(objects=[...all parts...], asset_name="Chair", view="FRONT")` puts them on the model as one crisp texture. A photo of a real surface: `source="picture"`. What shines: `glow=["C2"]`. A cartoon with a dark line round every part, seen from all sides: `contour="drop"`, then `look_apply_theme(theme="cartoon", outline=true)`. Only then own colours and materials for what no picture shows.
9. COMPARE THE LOOK: `ref_compare_look(asset_name="Chair", view="FRONT")`. Gates [START]: outline >= 0.97, colour >= 0.90, lines >= 0.80. `fix` lists the largest wrong patches with place, part and both colours: do the first ones, compare again, at most 5 loops. `zoom_px=[left, top, right, bottom]` shows one place enlarged beside the model: for a wrong patch, and always once for a face. Look at its picture too: blue = missing, violet = sticks out, yellow to red = wrong colour. In real light: `scene_light_rig(preset="painted")`, then `light="scene"`.
10. FEWEST TRIANGLES: detail that is only colour is paint, not geometry; then `mesh_optimize(objects=[...], seen_px=600)` and step 9 once more: the score must stay.
11. SHOW: `look` from the front, side and three-quarter views plus the comparison picture, before asking anything. Record views, sizes, the three scores per view and every [ASSUMED] hidden part in `<session_dir>/assets/<asset>/ref-analysis.md` (template `docs/blender/templates/ref-analysis.md`, guide `references/analysis-guide.md`).
12. AI ONLY ON REQUEST: when the user asks for Tripo or Meshy, call `generate_3d_start(image_paths=[...])` with front, left, back and right pictures, import, scale to the measured size and pass the same gates; then the AI cleanup path in blender-model.

## Hard rules
| Rule | Detail |
|---|---|
| Measure first | With a picture, nothing is modeled before `ref_measure` of its clearest view |
| Gate | Never hand over below the gates or with a closed opening; every score is reported [MEASURED] with its picture |
| Outline is not enough | never call it 1:1 before `ref_compare_look` passed: outline, colours and lines |
| Trace, do not eyeball | corners come from `snap_px` or `ref_trace`, colours from the picture; no part from memory, no colour by feeling |
| Paint before polygons | rims, emblems, stripes, folds and shades that do not change the outline are texture |
| Follow the reference | The picture or the prompt sets the theme; never swap in a default look |
| One scale | Every view is scaled from a real size [DOC]/[USER] or from an already measured view |
| Observed vs assumed | Hidden sides and parts are [ASSUMED], never described as seen |
| The blockout is a guide | an outline fits from three sides and is still only a hull: roundness, limbs and undercuts are modeled after it |

## Done when
Every measured view passes its outline gate and `ref_compare_look` passes for every view with a drawing; landmarks and sizes recorded; screenshots and comparison pictures shown; ref-analysis.md filled.

## On fail
| Failure | Action |
|---|---|
| Mask includes background, shadow or text | pass `polygon_px` or `mask_path`; raise `bg_distance` for shadows |
| Opening missing or a window became a hole | `holes="keep"` / `holes="fill"`, or `holes_px` |
| Views disagree (scale check above 3%) | check `facing`, cropping and the ruler; a perspective picture stays [ESTIMATED] |
| Gate still failing after 3 loops | show the diff pictures, name the view and area, ask for a cleaner picture or record a waiver |
| Left and right halves do not fit at the same time | the picture is turned a little: `pairs_px`, then `turn_deg` (`references/figure-from-picture.md` section 3) |
| Colours far off | not painted from the picture: step 8; one part wrong: `regions={"SM_Belt": ["P14"]}` names its regions |
| Lines, eyes or small signs missing | `ref_trace(detail=4, smallest_px=3)`, then paint again, a larger `texture_px`; under 300 px of picture: ask for a larger one |
| A neighbour's colour on a part | the part ends too early there: move its corner, or its side is hidden and belongs in `straight` |
| Only one view | build from it with the missing size from the spec or brief; the other views are [ASSUMED] and not gated |
| Only a perspective photo | search or ask for a side and a front picture; else estimate, model, and compare by eye with `look` |

## Next
blender-model (real parts and details, with the variant for this kind of object), or blender-sculpt for bodies. Then blender-topology.
