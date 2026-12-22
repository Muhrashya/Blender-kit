---
name: blender-vfx-texture
description: Use when an effect needs textures - gradient ramps, soft circles, streaks, swirls, noise, crack masks, dissolve noise, ring masks, halftone dots, trail strips - as nodes in a Blender shot or baked to small PNG masks with the right channels, tiling and colour space.
---
# VFX textures

## Requires
The plan from blender-vfx. For files: the FX spec and engine.md rows Materials (channel packing, color space) and VFX (moving UVs, dissolve).

## Inputs
Texture kind (list in `references/texture-types.md`) | size | tileable? | channel plan.

## Steps
1. PICK kind and recipe from `references/texture-types.md` section 1. Only for a Blender shot: build it as nodes (`node_graph_build`) and stop after step 5; steps 2 and 6-9 are for files.
2. SIZE + THEME: per the theme's row of `docs/blender/reference/vfx-themes.md` (realistic 256-512; stylized, cartoon, anime, comic 128-256; lowpoly 64-128; voxel and pixel 16-64 nearest). Hard-edged themes (lowpoly, voxel, cartoon, comic, pixel) use hard mask edges (threshold the gradient), no noise; comic adds halftone dots in the shadow tone.
3. BUILD procedurally in Blender (shader nodes -> bake) or paint in numpy via `bpy.data.images.new` pixels.
4. RANGE: grayscale masks use the full 0-1 range; alpha masks keep a fully transparent border (at least 2 px).
5. TILING: if the effect scrolls, check wrap continuity: left edge equals right edge, top equals bottom (difference under 0.02 on mean [START]).
6. PACKING: pack masks into R/G/B only if engine.md lists the channel order; else keep separate files.
7. COLOR SPACE: masks are Non-Color; color textures sRGB.
8. NAME: `T_FX_<Name>_<Mask|Noise|Ramp|Trail>`; save to `<session_dir>/assets/<fx>/textures/`.
9. SPEC: add each file with size, tiling flag, channel meaning.

## Hard rules
| Rule | Detail |
|---|---|
| Small | 128-256; a bigger texture needs a stated reason |
| Grayscale first | colour is added later, so one mask serves many effects |
| Border | transparent border for sprites and strips |
| Tileable flag | stated in the spec |
| Files carry pictures | procedural nodes are baked before export |

## Done when
Files exist with sizes in the spec; tiling check passes for scrolling textures; screenshots on dark and light backgrounds.

## On fail
| Failure | Action |
|---|---|
| Visible tile seam | offset and blend the edges, or generate with a periodic function |
| Banding | add 1-2 percent noise before 8-bit save |
| The other program ignores channels | keep separate textures |

## Next
blender-vfx-mesh (mesh effects) or blender-qa.
