---
name: blender-camera
description: "Use when planning, placing or animating a camera in Blender - shot lists, shot sizes, angles, lenses, depth of field, camera moves (static, pan, whip pan, tilt, push in, pull out, zoom, dolly zoom, roll, tracking, arc, orbit, boom, follow, handheld, bird's-eye), turntables, hero reveals. Triggers: camera, shot, cinematic, dolly, kamera, sinematik."
---
# Camera (shots and moves)

## Requires
Something to look at (a stand-in is enough: a box, or `shape="figure"` for a person). The purpose of each shot. `docs/blender/theme.md` rows Lighting and Render. For a whole film start with blender-film; for a sprite sheet use blender-render.

## Inputs
Per shot: purpose (story beat or what the viewer must see) | subject object name | length | picture shape and fps | result (render, or camera animation for another program).

## Steps
1. FORMAT FIRST: `render_output(action="setup", resolution="16:9", fps=24)`. Shots are framed for this shape; change it later and every shot has to be made again.
2. SHOT LIST: more than one shot -> copy `docs/blender/templates/shot-list.md`; one row per shot: purpose, size, angle, side, move, lens, frames, subject.
3. MOVE FROM PURPOSE: `references/camera-moves.md` section 1. Default is static; a move needs a reason in the shot list.
4. SIZE, ANGLE, LENS: `references/shot-vocabulary.md`. The tool measures the subject and works out the distance, so `size="medium"` is right for a coin and for a castle.
5. MAKE THE SHOT: `camera_shot(name="Shot01", subject="SM_Hero", size="medium", angle="eye", side="three_quarter", move="push_in", lens=50, frames=[1, 96])`.
   - Two subjects: `subject=["SM_A", "SM_B"]`. A look that travels from one to the other: `move="pan", subject_end="SM_B"`.
   - A moving subject: `move="follow"` keeps it in the frame; `move="track"` goes beside it.
   - Own path: `move="path", points=[[x, y, z], ...]`, `look_at` = the subject or a point. Exact spot: `location=[x, y, z]`, `look_at=[x, y, z]`.
   - Hold before moving: `hold=24`. Handheld: `shake=0.3`. Blurred background: `fstop=2.8`, `focus="SM_Hero"`. Subject on a third line: `place="left"`.
   Each shot puts a marker on the timeline: the cameras switch by themselves when it plays.
6. LOOK AT EVERY SHOT: `look(mode="shots", frame_count=3)` shows start, middle and end of each, side by side. Change what is wrong with the same `name`: it replaces the old shot.
7. AUDIT: `camera_shot(action="audit", name="all")`: subject in the picture, horizon level, nothing in front of the lens, camera not inside an object, speed. Script mode: `docs/blender/scripts/camera_rig.py` and `docs/blender/scripts/audit_camera.py`.
8. TURNTABLE: `camera_shot(move="orbit", ...)` turns the camera; `anim_object_motion(motion="turntable")` turns the object and keeps the light still. Recipes: `references/showcase-and-render.md`.
9. LIGHT AND RENDER: blender-light, then blender-render.
10. OTHER PROGRAM: camera animation leaves Blender only when `docs/blender/engine.md` Camera rows say it works; otherwise fill the "Rebuild elsewhere" part of the shot list (path, timing, field of view).

## Hard rules
| Rule | Detail |
|---|---|
| Motivated movement | every move has a purpose in the shot list; no purpose, no move |
| One main move per shot | combine only the listed combos (camera-moves.md section 3) |
| Neighbours differ | two shots in a row change size or side clearly, or the cut jumps |
| Level horizon | `roll_deg` 0 unless the shot is meant to feel wrong |
| Eye height | people at eye height 1.5-1.7 m; lower for power, higher for weakness |
| Rare moves | whip pan, zoom, roll, dolly zoom, strong shake: once per film, with a reason |
| Numbers | lens, speed and length values are [START]; the audit reports measured ones |

## Done when
The audit passes for every shot; pictures of start, middle and end of every shot were looked at; no purpose cell is empty.

## On fail
| Failure | Action |
|---|---|
| Subject cut off | one size wider, or `fill=1.5` (how much of its height the picture shows; 1 = exactly all of it) |
| Something blocks the view | other `side` or `angle`; hide the wall; longer `lens` from farther away |
| Face looks bent | lens 50-85 mm, not 24 |
| Move feels mechanical | `ease="smooth"`, `hold=12` before it, or less `amount` |
| Move too fast | more frames or a smaller `amount`; the audit gives the speed |
| Looks like a toy | lower the camera, longer lens, less blur (a very small `fstop` makes things tiny) |

## Next
blender-light, blender-render. In a film: back to blender-film step 6 or 10.
