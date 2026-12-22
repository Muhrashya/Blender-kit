# FX sheet: <FX_Name>

Written by blender-vfx for an effect with more than two layers or one that leaves Blender. It keeps the plan, the timing and the files together.

plays_in: this film or picture | video or 2D game (sheet) | a 3D program (files)
fx_theme: <a theme row of docs/blender/reference/vfx-themes.md>
starts: at frame <n> | on a hit | loops
duration_s:                      fps:                      size_m:
palette: #hex, #hex              brightest_frame:
camera_distance: close | mid | far        background: dark | light | both

## Layers (back to front; t = share of the lifetime, 0-1)
| Layer | Kind (mesh, sheet, texture, pieces, volume, particles, lamp) | t start | t end | Made with (tool call or skill) | Blend |
|---|---|---|---|---|---|

## In a Blender film or picture
Everything is allowed: volumes, physics, particles, lamps, glow in the compositor.
- lamp that lights the surroundings (frames, colour, watts):
- shake or push on things nearby (frames):
- glow or grade:

## Only when it leaves Blender: files
| File | Kind | Spec (cell size, columns x rows, frames / tris / UV) | Audit result |
|---|---|---|---|
Volumes, particles, geometry nodes and live materials stay behind: bake them to a sheet, meshes, keys or textures first.
The other program plays it from these values; what engine.md does not confirm is written UNVERIFIED.
- size over life (t -> scale):
- opacity over life (t -> alpha):
- colour over life (t -> hex):
- blend (additive, alpha, cutout, multiply), facing (to the camera, flat, along the movement), order:
- play rate of the sheet = frames / lifetime:
- budget (real-time only): tris, texture KB, how many at once:

## Checks
audit_fx_style (sheets): peak_ratio= | end_energy_ratio= | soft_alpha_ratio= | colors= | pass=
seen on dark: pass/fail (picture) | on light: pass/fail (picture) | at the real distance: pass/fail (picture)

## Open assumptions
-
