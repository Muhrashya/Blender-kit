---
name: blender-scene
description: "Use when building the place around a subject in Blender - a set, street, forest, city, landscape, room layout, battlefield, crowd or background - or when filling a surface with grass, trees, rocks, debris or people. For films, renders and game environments. Triggers: scene, environment, landscape, background, crowd, scatter, pemandangan, lingkungan, latar."
---
# Scene (sets and environments)

## Requires
brief.md (what happens here, theme, film or game). Cameras or a shot list if they exist: they decide what must be built. `docs/blender/config.md` budgets and `docs/blender/engine.md` limits when the scene goes into a game.

## Inputs
Place | time and weather | size in metres | hero spot (where the action is) | what the camera sees | film_cinematic or game_realtime.

## Steps
1. PLAN FROM ABOVE: write the layout as a small table: object, size in metres, position [x, y, z]. Real sizes: `references/sets.md` section 1. The hero spot sits at the origin and stays free.
2. GROUND: `mesh_create_primitive(name="GRD_Ground", shape="box", ...)`, larger than any camera sees, top at Z = 0. Names: GRD_ ground, ENV_ background, SM_ things.
3. ROUGH BLOCKS: every building, wall and big tree as a box or cylinder at real size next to a person: `mesh_create_primitive(name="SM_StandIn", shape="figure", size=1.75)`. `look(mode="angles", views=["top", "three_quarter"])`, and `look(mode="shots")` when cameras exist. Fix the layout now.
4. THREE LAYERS: something near the camera (out of focus or dark), the action, something behind it that ends the view. A shot with one layer looks like a model on a table.
5. REPLACE BLOCKS by the size they have in the picture: hero props with blender-model; the rest from 5-10 modular pieces used again and again (turned, scaled 0.9-1.1, one colour change).
6. FILL: `scene_scatter(surface="GRD_Ground", objects=["SM_GrassA", "SM_GrassB"], density=8, avoid=["SM_Road", "SM_House"], clearance=0.2, max_slope_deg=35)`. Densities and recipes: sets.md section 3. Two or three different sources per kind; big things sparse and first, small things dense and last.
7. CROWD: 3-6 different people (simple, one pose each) with `scene_scatter(..., objects=[...], min_distance=0.7, look_at=[0, 0, 0], scale=[0.95, 1.05])`; the ones near the camera are real, animated characters.
8. STORY: 3-5 things that say who was here and what just happened (tracks, a tipped chair, a lit window). Break straight rows and right angles a little.
9. SKY AND AIR: blender-light (time of day, sky, fog); fog also hides where the set ends.
10. CHECK: `look(mode="shots", shading="rendered")` or 4 views; `audit_run_isolated(audit_type="scene")` for film; for games audit_mesh per module and the total triangle count from `get_scene_info`.

## Hard rules
| Rule | Detail |
|---|---|
| Real metres | doors 2.1 m, people 1.6-1.9 m; wrong size is the first thing the eye sees |
| Hero spot free | nothing between the camera and the action unless it is the foreground layer on purpose |
| Instances | repeated things share one mesh; `output="objects"` only when each copy must be exported or animated |
| Seen from one side | film sets are built only where a camera looks; game environments all around |
| Seeds | write the seed of every scatter into brief.md, so the place can be rebuilt |
| No clutter | if removing a thing changes nothing in the picture, remove it |

## Done when
The place reads in one second in every shot (or 4 views); sizes match the table; scatter counts reported; audits pass; no source object of a scatter stands in the shot.

## On fail
| Failure | Action |
|---|---|
| Looks like a toy | check sizes against the stand-in; lower the camera to eye height; smaller, denser ground detail |
| Looks empty | add the foreground layer and the far layer before adding more in the middle |
| Looks repeated | one more source, random turn, other seed, hide the rows behind something |
| Things float or sink | origin at the bottom of the source; scatter on the final ground, not on the block |
| Blender is slow | instances instead of objects; hide the scatter while working; fewer, bigger tufts |

## Next
blender-light, then blender-camera (film) or blender-qa and blender-export (game).
