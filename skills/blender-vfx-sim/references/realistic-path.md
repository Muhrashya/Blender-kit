# Realistic fire, smoke and explosions

Contents: 1 when | 2 fire and smoke in a shot | 3 explosion, step by step | 4 as a sprite sheet | 5 checks

## 1. When
Theme realistic, or stylized with a soft look. Other themes: draw the shapes with geometry (blender-vfx cookbook, column Simple shapes).

## 2. Fire and smoke in a shot
1. Real size first: a candle 0.05, a camp fire 0.8, a burning car 3 (`size` = width in metres).
2. `sim_setup(kind="fire", name="Camp", size=0.8, location=[0, 0, 0])`, then `sim_setup(kind="embers", location=[0, 0, 0.5], size=[2, 2, 3])` and thin smoke above: `sim_setup(kind="smoke", size=0.8, location=[0, 0, 1], strength=0.5)`.
3. Light: the fire brings its lamp; make the rest of the scene darker (`scene_light_rig(preset="night")`), or fire looks like paper.
4. Smoke is seen by the light that passes through it: key light from behind or from the side, never from the camera.
5. Look at three frames through the shot camera, change one value, look again.

## 3. Explosion, step by step (24 fps, frame 0 = the hit)
| Frames | What | How |
|---|---|---|
| -4 to 0 | small sign before | a light, a crack, someone looks |
| 0-2 | flash | white emission sphere that grows and disappears; lamp at full strength |
| 0-10 | pieces | `sim_setup(kind="fracture", pieces=30, blast=8, break_frame=...)` on the thing that bursts |
| 1-20 | fireball | `sim_setup(kind="fire", strength=1.5, speed=1.5)`, scaled up fast, then slower, with keys on the object |
| 2-14 | ring on the ground | annulus mesh or dust, scale up and fade |
| 6-120 | smoke | `sim_setup(kind="smoke", strength=2)`, rises and turns lighter |
| 0-12 | camera | `shake=0.8` falling to 0; a longer shot shakes less |
Big = slow: for a building use `speed=0.6` and twice the frames.

## 4. As a sprite sheet (2D, real time, web)
`render_output(action="sprites", subject=["FX_Camp"], directions=1, columns=8, frames=[1, 64], cell_px=128)`. Realistic needs 32-64 frames [START]. Smoke: neutral light, grayscale, coloured later. No coloured scene lamps in the sheet: it must work on any background.

## 5. Checks
Shot: scene audit, brightness of `look`, three frames seen. Sheet: `docs/blender/scripts/audit_flipbook.py` and `docs/blender/scripts/audit_fx_style.py` with THEME = "realistic" (peak position, end clear, frame range), dark and light background.
Smoke that must flow around an object or fill a room: Blender's own fluid domain (sim-notes.md section 5; not tested by the kit).
