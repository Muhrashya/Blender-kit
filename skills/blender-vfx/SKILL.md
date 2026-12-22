---
name: blender-vfx
description: "Use when the user wants a visual effect in Blender, for a film shot, a picture, a sprite sheet or an export, in any theme - explosion, hit, slash, fire, smoke, magic, aura, portal, shockwave, beam, trail, shield, lightning, glow, sparks, dust, destruction, gleam or starburst glint. Triggers: effect, VFX, explosion, magic, efek, ledakan, sihir."
---
# VFX (choose, plan and layer an effect)

## Requires
brief.md; config.md (theme, fx_theme, platform). `docs/blender/engine.md` section VFX only when another program must play the effect.

## Inputs
Effect name | fx theme (`fx=` or config.md `fx_theme`) | WHERE IT PLAYS | once, loop or on a hit | seconds | size in metres | colours | distance of the camera.

## Steps
1. WHERE DOES IT PLAY? It decides what is allowed:
   | Plays in | Allowed | Ends with |
   |---|---|---|
   | this Blender film or picture | everything: volumes, simulations, particles, glow in the compositor | the shot itself |
   | a video or a 2D game | everything, then rendered | sprite sheet or transparent PNG frames |
   | a game or another 3D program | meshes, textures, sheets, keys, shape keys | files + FX sheet |
2. THEME: fx_theme = `fx=` argument, else config.md `fx_theme`, else `theme`. Read that row of `docs/blender/reference/vfx-themes.md` (shape language, alpha edges, colours, frames, motion); a custom theme uses its `based_on` row plus its VFX row.
3. RECIPE: find the effect in `references/cookbook.md`, or `references/gleam-and-shimmer.md` for gleams, glints and rim glow; take its layers and the column of the theme. Not in the list: build from the closest row and say which.
4. TYPE per layer, the CHEAPEST that reads at this distance (`references/effect-types.md`): gleam, mesh, texture, flipbook, trail, pieces, physics.
5. TIMING: effect-types.md section 2 and the life curve: build 10-20 percent, peak 20-30, fade 50-70. An effect that happens to someone needs 2-4 frames before (anticipation) and a reaction after.
6. FX SHEET: more than two layers, or anything that leaves Blender -> copy `docs/blender/templates/fx-spec.md` to `<session_dir>/assets/<fx>/FX_<Name>.spec.md` and fill it.
7. BUILD the layers:
   - drawn fire, smoke, explosion, slash, portal (cartoon, anime, comic, stylized, game icons): `fx_drawn(kind="explosion", palette="fire", size=2)`, one call, plays by itself (`references/drawn-effects.md`);
   - gleam, glint -> `surface_add_gleam_effect(mode="shader_sweep")` or `mode="starburst_mesh"`;
   - shapes (slash, ring, beam, dome) -> blender-vfx-texture, blender-vfx-mesh; movement with `anim_object_motion`;
   - real fire, smoke, embers, dust, rain, breaking -> blender-vfx-sim;
   - sheet -> `render_output(action="sprites", subject=[...], directions=1)` or blender-vfx-flipbook;
   - light: a real effect lights its surroundings: `scene_light_rig(preset="none", practicals=[{"at": [0, 0, 1], "name": "LGT_FX_Blast", "color": 2200, "on": 40, "off": 48, "fade": 5}])`, on and off with the effect;
   - glow in the picture: `render_output(action="setup", glow=0.8)`: only what shines, on any background.
8. SHAKE AND HIT: on an impact `camera_shot(..., shake=0.6)` for a few frames, things nearby move (`motion="shake"`).
9. LOOK: `look(mode="frames", frame_count=6, shading="rendered")` at the start, the peak and the end, on the real background and once on the opposite brightness.
10. AUDIT: the sub-skill's audits; for every sheet also `docs/blender/scripts/audit_fx_style.py` with THEME set.

## Hard rules
| Rule | Detail |
|---|---|
| Theme obeyed | hard-edged themes (lowpoly, voxel, cartoon, comic, pixel) use crisp shapes and few clean colours, no soft smoke |
| Silhouette first | the effect is readable as one flat black shape before colour and glow |
| Nothing Blender-only in a file | volumes, particles, geometry nodes and live materials are baked to meshes, textures, keys or sheets when the effect leaves Blender |
| Layers | film: what the shot needs; real-time files: pc 4-6, mobile 2-3 |
| Values of other programs | [DOC], [RECALLED] or UNVERIFIED, never invented |
| No sound | the kit makes none; name the moment (frame) where a sound would sit |

## Done when
The effect reads at its real distance on dark and light; timing follows the curve; audits pass; the shot, sprite sheet or files exist, with their FX sheet when there is one.

## On fail
| Failure | Action |
|---|---|
| Looks muddy or inconsistent | vfx-themes.md section 4 fixes (fewer colours, harder edges, match the palette) |
| Does not look like the user's picture | name what differs (tones, rim, smoke, direction), colours from `ref_trace`, one change at a time |
| Weak, no impact | shorter build, brighter first 2 frames, a lamp, a small shake, one frame of pure flash |
| Peak too late or pops off | re-time the layers; audit_fx_style peak_position_ok / ends_clear |
| Hidden by the background | darker or lighter backdrop behind it, or an outline |
| Other program cannot play the type | next type in effect-types.md section 1 |
| Over budget | simpler shapes, fewer frames, smaller textures |

## Next
blender-vfx-texture / -mesh / -flipbook / -sim; then blender-camera and blender-render (film), or blender-qa and blender-export (files).
