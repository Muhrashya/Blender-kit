---
name: blender-vfx-sim
description: "Use when something in Blender must move by physics or weather - cloth, flags, capes, jelly, falling or stacked objects, breaking things apart, sea, rain, snow, dust, embers, realistic smoke and fire - for a film, a render or an export. Triggers: simulate, cloth, physics, rigid body, shatter, ocean, rain, snow, smoke, fire, simulasi, hujan, salju, ombak, pecah."
---
# Physics and nature

## Requires
The object, finished and with applied scale; closed meshes for breaking. Scene fps and frame range set. For a game effect: the FX spec and `docs/blender/engine.md` VFX rows.

## Inputs
What moves | why (wind, fall, hit) | frames | film_cinematic or game_realtime | must it loop?

## Steps
1. CHECKPOINT: `workflow_checkpoint(tag="before_sim")`.
2. IS A SIMULATION NEEDED? Small or far away: `anim_object_motion` or keys look the same and never fail. Themes without soft physics (voxel, low poly, comic, pixel, anime): build smoke, fire and splashes from shapes (blender-vfx); cloth and falling things are fine in every theme.
3. ONE CALL per effect with `sim_setup`; recipes and values in `references/sim-notes.md`:
   | Want | Call |
   |---|---|
   | flag, cape, curtain, tablecloth | `sim_setup(kind="cloth", objects=["SM_Flag"], preset="silk", pin="left", wind=800, frames=[1, 96])` |
   | jelly, balloon | `sim_setup(kind="soft_body", objects=["SM_Jelly"], preset="jelly", collide_with=["GRD_Floor"])` |
   | things fall, stack, collide | `sim_setup(kind="rigid_body", objects=[...], collide_with=["GRD_Floor"], push=[4, 0, 1])` |
   | break apart | `sim_setup(kind="fracture", objects=["SM_Vase"], pieces=20, impact=[0, -0.2, 0.5], break_frame=24, blast=3)` |
   | sea | `sim_setup(kind="ocean", size=100, strength=1)` |
   | weather, air | `sim_setup(kind="rain")`, snow, dust, embers; `loop=true` repeats exactly |
   | smoke, fire (realistic, stylized) | `sim_setup(kind="fire", size=1.2, location=[0, 0, 0])`, smoke; explosions: `references/realistic-path.md` |
4. UNFINISHED BAKE: the answer carries `next` when a bake ran out of time: `sim_setup(kind="bake", objects=[...])` until `baked` is true. Do not move the timeline in between.
5. LOOK: `look(mode="frames", target=[...], frame_count=6)` or through the shot's camera. Judge timing and weight first, details never.
6. CHANGE ONE VALUE and run the same call again; it replaces the old simulation.
7. FILM: baked cloth stays live in the file; rigid bodies and pieces are plain keys. Done.
8. EXPORT: cloth and jelly with `shape_keys=true` (`loop=true` for flags) become a mesh with morph targets; rigid bodies and pieces already are keys; rain, snow, smoke, fire and sea do not export: render them as a sheet (`render_output(action="sprites", directions=1)`) or rebuild them in the target.

## Hard rules
| Rule | Detail |
|---|---|
| Real size | a 10 cm flag moves like a stamp, a 10 m flag like a sail: check the metres first |
| Fast is wrong | when it looks like a toy, it is too fast: bigger scale or slower |
| Bake before rendering | unbaked physics comes out wrong in the render; the scene audit checks it |
| Pieces for games | <= 30 (mobile 15), each <= 100 tris [START] |
| Original stays | breaking hides the whole object and keeps it; never delete it |
| Procedural smoke and fire | they do not flow around objects; for that use Blender's own fluid domain (sim-notes.md section 5) |

## Done when
`baked` is true or the kind needs no bake; the frame pictures show believable weight; nothing sinks through the floor; for export the morph or key version exists and passes audit_mesh or audit_anim.

## On fail
| Failure | Action |
|---|---|
| Cloth falls for ever | no pin and nothing below: `pin=` or `collide_with=` |
| Cloth goes through the body | thicker body collider mesh, slower motion, more cloth vertices, `self_collide=true` last |
| Stiff board, no folds | too few vertices (the tool subdivides thin meshes) or preset leather: silk, cotton |
| Pieces explode at the start | they overlap: raise them 1 cm, lower `blast` |
| Mesh not closed | `mesh_modifier(recipe="voxelize")` on a copy, then break that |
| Too slow | fewer bodies, `shape="box"`, shorter range |

## Next
blender-camera or blender-render (film); blender-vfx-flipbook or blender-qa -> blender-export (game).
