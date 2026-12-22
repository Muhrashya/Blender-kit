---
name: blender-render
description: "Use when making final pictures or video from Blender - a still, wallpaper, turntable, shot, whole film, MP4, EXR passes or a sprite sheet - or when setting resolution, quality, engine, colour grade or cutting shots together, or when a render is noisy, slow, black or too large. Triggers: render, mp4, 4k, noise, color grade, sprite sheet, hasil render."
---
# Render (stills, film, edit, sprites)

## Requires
A scene with a subject, a camera and light. Missing: blender-camera, blender-light. `docs/blender/theme.md` rows Render and Post effects.

## Inputs
What (still, shot, film, sprite sheet) | picture size and shape | fps | quality | grade | transparent or not | deadline.

## Steps
1. SETUP: `render_output(action="setup", resolution="16:9", fps=24, quality="preview", grade="cinematic")`; shining parts that light up the air round them: `glow=0.4`. Sizes: 16:9, 9:16, 1:1, 4:5, 2.39:1, 4:3, 4k or [w, h]. After a change of shape make the shots again (`camera_shot`), or the framing is wrong.
2. READY? `audit_run_isolated(audit_type="scene")` must pass (shots, light, missing files, unbaked physics).
3. TEST FRAME: `render_output(action="start", name="test", frame=<heaviest frame>, quality="final", wait_s=60)`. Look at the picture. `seconds_per_frame` x frames = total time: tell the user when it is more than a few minutes.
4. RENDER: `render_output(action="start", name="shot01", camera="CAM_Shot01", quality="final")` per shot, or without `camera` for the whole timeline. It runs in a second Blender without a window: the user can keep working, and changes made now do not get into this render.
5. WAIT: `render_output(action="status", name="shot01", wait_s=60)` until `state` is done. `warnings` names black, blown-out and frozen frames; look at the first one before anything else.
6. FIX AND CONTINUE: a stopped, failed or cancelled job started again with the same name and settings keeps its finished frames.
7. EDIT: `render_output(action="edit", name="film", clips=[{"title": "NIGHT", "seconds": 2}, {"source": "shot01", "transition": "fade"}, {"source": "shot02", "transition": "cross", "transition_frames": 12}], fade_out_s=1)`.
8. SPRITES: `render_output(action="sprites", subject="SM_Hero", directions=8, frames=[1, 24], step=3, cell_px=128)` -> one transparent sheet (rows S, SW, W, NW, N, NE, E, SE; columns = frames) and a JSON with cell size, fps and foot point. Pixel theme: apply the theme first and use the final pixel size as `cell_px`.
9. DELIVER: file path, size, length, fps; look at first, middle and last frame of a video yourself.

## Hard rules
| Rule | Detail |
|---|---|
| Frames first | video is made from finished frames, never straight from the renderer |
| Preview before final | the whole film once in preview; a mistake there costs minutes, in final hours |
| EEVEE for toon looks | cartoon, anime and comic materials are black in Cycles; the tool keeps EEVEE on |
| Same settings for a scene | engine, samples, view transform and grade are equal in all its shots |
| Grade last | fix light and materials first; a grade does not repair them |
| Honest status | a job with warnings is not finished; say what was seen |

## Done when
Every job is `done` with `pass: true`, or its warnings are explained; the user has the file path; a look at real frames confirms the plan.

## On fail
| Failure | Action |
|---|---|
| Black picture | `references/render-settings.md` section 4 |
| Noise | denoise on, samples x2, larger lamps, less fog; sections 1 and 4 |
| Too slow | section 2; drawn or stepped movement: `step=2`, `reuse=true` |
| Flicker between frames | denoise a little less, more samples, no moving noise in materials |
| `failed` with a log | read `log_tail`; a missing file or no memory: smaller size, fewer samples |
| Colours differ from the preview | view transform and exposure: section 3 |

## Next
More shots: blender-camera. Whole film: blender-film step 12. The models themselves are wanted in another app: blender-export.
