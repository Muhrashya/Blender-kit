---
name: blender-vfx-flipbook
description: Use when an effect becomes a sprite sheet (flipbook) - smoke, fire, explosion, dust, magic burst, impact frames - rendered from Blender with a transparent background and packed into one PNG with loop check and play speed, for a 2D or 3D game, a website or video editing. Characters and objects as sprites - blender-render.
---
# Flipbook

## Requires
The effect plays in the Blender scene (blender-vfx, blender-vfx-sim). FX spec when another program plays it; engine.md VFX row "Flipbook support + layouts" for grid sizes.

## Inputs
Frames | frame size | loop? | coloured later? (grayscale + alpha) | duration | grid (from engine.md layouts; unknown -> power-of-two square grids).

## Steps
1. THEME + GRID: frame count and size from the theme's row of `docs/blender/reference/vfx-themes.md` (realistic 16-64 frames, stylized 8-24, cartoon and anime 6-16, lowpoly and comic 4-12 stepped, voxel and pixel 4-8); grid from `references/flipbook-render.md` section 1; only layouts engine.md lists, else square power-of-two.
2. LOOK: drawn effects (`fx_drawn`) are ready for the sheet: `step=2` gives one cell per drawing. Glow -> emission only; smoke, dust -> soft light from the side. Coloured later: render grayscale + alpha. Low-poly and voxel: flat emissive colours, hard alpha, stepped timing (`step=2` or `step=3`).
3. LOOP: the effect must repeat by itself (`loop=true` in `sim_setup`, closed keys); leave out the last frame, it equals the first.
4. RENDER AND PACK in one call: `render_output(action="sprites", name="FX_Fire", subject=["FX_Fire"], directions=1, columns=8, frames=[1, 64], cell_px=128, elevation_deg=0)` -> one transparent sheet plus a JSON with grid, fps and foot point. The camera is orthographic, framed over the whole movement, with padding; fire and embers get their brightness as alpha.
5. BY HAND (script mode, own camera, or an odd layout): `references/flipbook-render.md` sections 2-4 and `docs/blender/scripts/pack_sheet.py` (set FRAMES_DIR, COLS, ROWS, FRAME_PX, OUT_PATH).
6. LOOK at the sheet picture itself: first cells small, peak early, last cells nearly empty.
7. AUDIT: `docs/blender/scripts/audit_flipbook.py` (PATH, COLS, ROWS, LOOP) and `docs/blender/scripts/audit_fx_style.py` (THEME, LOOP). Fix every failure.
8. SPEC: grid CxR, frames, play rate = frames / lifetime, blend, tint plan, straight vs premultiplied alpha expectation (UNVERIFIED unless engine.md states it).

## Hard rules
| Rule | Detail |
|---|---|
| Power of two | sheet and frame sizes for 3D programs; square frames |
| Frame order | frame 0 top-left, left to right, top to bottom unless engine.md says otherwise |
| Straight alpha | render straight alpha; state it in the spec |
| No clipping | no frame touches its border |
| Size | smallest frame size that reads; shrink before adding frames |
| Grayscale | when it is coloured later |

## Done when
audit_flipbook pass (pow2, grid divides, square frames, alpha, no empty or clipped frames, loop seam) AND audit_fx_style pass (frame range, soft alpha, color count, peak position, ends clear for one-shots); spec filled with play rate.

## On fail
| Failure | Action |
|---|---|
| clipped frames | smaller effect or `cell_px` one step larger; by hand: more padding |
| dark edges on a light background | glow rendered as normal alpha: additive blend, or the brightness-as-alpha of step 4 |
| loop seam above limit | re-time the last frames; use a looping cache |
| Sheet too big | reduce frame size or frame count |
| Colors shift | Standard view transform; check color management |

## Next
blender-qa, then the sheet and its JSON are the delivery.
