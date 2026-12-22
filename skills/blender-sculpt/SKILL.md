---
name: blender-sculpt
description: "Use when an object needs organic or detailed forms that are hard to box-model (creatures, characters, faces, rocks, cliffs, bark, food, cloth folds, soft or melted shapes) or the user asks to sculpt (pahat). Strokes are given as data (mesh_sculpt: draw, clay, inflate, grab, smooth, flatten, pinch, crease, noise); the result is kept for film and stills or goes to retopology for games and animation."
---
# Sculpt (base mesh -> even density -> big, medium, small forms -> retopo)

## Requires
A base mesh from blender-model (primitives, bmesh or a modifier stack) or from blender-ref. `docs/blender/theme.md` rows Shapes and Topology and budgets. A checkpoint (`workflow_checkpoint`) before the first remesh.

## Inputs
Object name | the forms to sculpt (from the brief, the reference or the prompt) | symmetry (yes for faces, bodies, vehicles; no for rocks and bark) | `target_mode`.

## Steps
1. THEME: read the theme's Shapes row. Realistic: full detail, then bake it. Stylized, cartoon, anime, comic: big readable forms and crisp planes (`flatten`, `crease`), little or no noise. Lowpoly, voxel, pixel: do not sculpt; blender-model shapes them with `mesh_modifier` recipes (`lowpoly_facets`, `voxelize`).
2. CHECKPOINT: `workflow_checkpoint` before `remesh`, `subdivide` or `symmetrize` (they replace the topology).
3. DENSITY: `mesh_sculpt(op="remesh", voxel_size=<size/64 for big forms, size/128 for detail>)`, or `op="subdivide"` to keep the base's edge flow. A `coarse` warning in any result means: remesh finer before that stroke.
4. BIG FORMS (radius 15-30% of the object's size, strength 0.4-0.8): `grab` (with `direction`) for proportions, `draw` and `clay` to build masses, `inflate` for volume, `flatten` for planes. `symmetry_x=true` for symmetric objects. After each pass: `look(mode="angles", shading="material")`.
5. MEDIUM FORMS (radius 5-12%): `crease` for folds and separations, `pinch` to sharpen ridges, `clay` for bumps and muscles, `smooth` (iterations 2-5) to clean lumps.
6. SMALL DETAIL (radius 1-4%; realistic and stylized only): `noise` for surface breakup (rocks, bark, skin), short `crease` strokes for wrinkles. Skip for cartoon and anime.
7. STROKES: points are world space; they snap to the nearest surface point, so points from the bounding box work (`get_object_info`). Stroke recipes per object: `references/sculpt-recipes.md`.
8. SYMMETRY: `mesh_sculpt(op="symmetrize", side="+X")` when one side was finished first.
9. CHECK: `look(mode="angles")` from 4 views and in wireframe; with a reference, `render_mask_compare` (blender-ref gates).
10. HAND OVER: `game_realtime` -> blender-retopo (the sculpt stays as the high-poly bake source); `film_cinematic` -> keep it, or retopo for a clean SubD cage.

## Hard rules
| Rule | Detail |
|---|---|
| Strokes as data | every stroke is one `mesh_sculpt` call with world-space points; log op, radius and strength in state.md |
| Density first | never sculpt detail on a mesh that returns the `coarse` warning |
| Theme | no detail finer than the theme's Shapes row allows; lowpoly, voxel and pixel are shaped with modifiers, not sculpted |
| Keep the source | the sculpt is the bake source; retopo works on a copy |
| Checkpoint | before remesh, subdivide or symmetrize |

## Done when
The forms match the brief or the reference in 4 `look` views; no spikes or self-intersections in wireframe; symmetric where asked; vertex count reported; handed to blender-retopo (game) or kept (film).

## On fail
| Failure | Action |
|---|---|
| `coarse` warning | `op="remesh"` with a smaller `voxel_size`, or `op="subdivide"` |
| spikes or lumps | `smooth` (iterations 3-5) at that spot; lower the strength |
| a stroke changed nothing (`affected` 0) | the radius is smaller than the edge length, or the points are far inside the object: use a larger radius or surface points |
| too slow | a larger `voxel_size`; finish big forms before remeshing finer |
| one side differs | `op="symmetrize"` |

## Next
Stills and things that do not bend: blender-material. Moving characters and files: blender-retopo -> blender-topology -> blender-uv-bake (the sculpt's detail as normal map).
