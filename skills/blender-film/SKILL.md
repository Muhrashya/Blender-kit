---
name: blender-film
description: "Use when the result is a film or any video made of shots in Blender - short film, movie scene, cutscene, trailer, commercial, music video, animated short, storyboard or animatic - from the idea to a finished MP4. Triggers: film, movie, cutscene, trailer, commercial, storyboard, animatic, film pendek, iklan."
---
# Film (idea to finished video)

## Requires
An idea, a script or one sentence. The set, characters and light can all be made on the way. `docs/blender/theme.md` for the look. The Blender MCP: a film needs many looks; in script mode work one shot at a time and say so.

## Inputs
Story or message | length in seconds | picture shape (16:9, 9:16, 2.39:1) | theme | mood | what already exists (models, characters, pictures).

## Steps
1. BRIEF: copy `docs/blender/templates/brief.md`, fill the Film rows (seconds, fps, resolution, theme, mood, where it is shown). Missing values: choose, label [ASSUMED], go on. `target_mode: film_cinematic`.
2. BEATS: write the story in 3-5 lines: opening, change, ending. One thing happens per beat. Shot count and lengths: `references/film-plan.md` section 1.
3. SHOT LIST: copy `docs/blender/templates/shot-list.md`; one row per shot with purpose, size, move, frames, subject. Every beat has at least one shot; neighbours differ in size.
4. FORMAT FIRST: `render_output(action="setup", resolution="16:9", fps=24)`. Cameras frame for this shape, so it comes before them.
5. ROUGH SET: boxes at real size (blender-scene steps 1-3) and an actor for everyone who acts: `mesh_create_primitive(name="SM_Hero", shape="figure", size=1.75)`, a plain person with a face side. Who walks or reaches gets a skeleton now: `rig_build_armature(armature_name="ARM_Hero", preset="humanoid", bind_meshes=["SM_Hero"])` and `anim_pro_motion`, so the timing is right before anything is built. No detail yet.
6. ANIMATIC: one `camera_shot(name="Shot01", subject="SM_Hero", size="wide", move="push_in", frames=[1, 72])` per row, then `look(mode="shots")`: one picture per shot, side by side. For timing: `render_output(action="start", name="animatic", engine="workbench", quality="draft")`. SHOW THIS TO THE USER before any detail work; changes are free now and expensive later.
7. BUILD WHAT THE CAMERA SEES: per asset blender-model -> blender-sculpt / blender-uv-bake if needed -> blender-material; characters also blender-rig, blender-hair, blender-face. Detail follows the closest shot of that asset (film-plan.md section 2).
8. LIGHT: one mood for the whole place (blender-light), then small changes per shot.
9. MOVE: blender-animate (bodies), blender-face (faces), `anim_object_motion` (objects, `motion="path"` for things that travel), blender-vfx-sim (cloth, breaking, rain, sea). Hold still for 6-12 frames before and after the main action.
10. CHECK BEFORE RENDERING: `look(mode="shots", shading="rendered", frame_count=3)` and `audit_run_isolated(audit_type="scene")`. Fix every failed row.
11. RENDER per shot (blender-render): first all shots with `quality="preview"`, watch, fix; then `quality="final"`.
12. EDIT: `render_output(action="edit", name="film", clips=[{"title": "...", "seconds": 2}, {"source": "shot01", "transition": "fade"}, {"source": "shot02"}])`.
13. WATCH IT: look at frames from the start, the middle and the end of the finished video, compare with the beats, report file, length and size.

## Hard rules
| Rule | Detail |
|---|---|
| Animatic before detail | no modeling beyond stand-ins until the user has seen the storyboard pictures |
| One idea per shot | if the purpose cell needs "and", split the shot |
| Same place, same light | direction of the key light and time of day stay the same inside a scene |
| Screen direction | a subject that leaves the picture on the right enters the next one on the left; keep the cameras on one side of the action (180 degree rule) |
| Build for the picture | what no camera sees is not modeled |
| Shots stay separate | one render job per shot, so one bad shot never costs the others |
| No sound | the kit makes no sound; leave room for it and say so |

## Done when
Every beat is on screen; scene audit and every render job pass; one MP4 of the planned length exists; path, length and open points are reported.

## On fail
| Failure | Action |
|---|---|
| The story is not readable in the animatic | fewer shots, wider first shot, one more reaction shot |
| Render would take too long | film-plan.md section 4: lower samples, EEVEE, 1080p, shorter shots |
| Shots do not cut together | change the size by one step or more; match the direction of movement |
| A shot fails its audit | blender-camera; then render that shot alone again |

## Next
More shots: step 3. Parts for a game or another app: blender-qa, then blender-export.
