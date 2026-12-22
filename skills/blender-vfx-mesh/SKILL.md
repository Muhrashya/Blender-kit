---
name: blender-vfx-mesh
description: Use when an effect is made of shapes - slash arcs, shockwave rings, beams, light cones, shield domes, aura shells, speed lines, vortex strips - for a Blender shot or as files with clean UVs, few triangles and the right pivot.
---
# Mesh VFX

## Requires
The plan from blender-vfx (FX spec when it leaves Blender), mask textures (blender-vfx-texture). For files: engine.md VFX rows (moving UVs, vertex color, blend modes).

## Inputs
Shape type | size in meters | when it starts | plays in Blender or in another program.

## Steps
1. SHAPE + STYLE: pick from `references/shapes.md`; triangle range from the theme's row of `docs/blender/reference/vfx-themes.md` (lowpoly and pixel 8-60, voxel 12-120 boxes, anime and comic 20-120, stylized and cartoon 30-150, realistic 100-500). Low-poly: faceted shards, flat discs/rings/stars, hard alpha mask.
2. UV: U runs in the direction of motion; V across; all UVs in 0-1.
3. PIVOT: origin at the effect origin (slash: handle end, ring: center, beam: start, dome: base center); apply scale and rotation.
4. VERTEX COLOR (only if engine.md says supported): R = fade along length/life, G = edge softness.
5. MATERIAL: unlit emissive look with the mask as alpha, additive or alpha per plan. In a Blender shot nodes may do anything; for a file only Principled + textures.
6. ANIMATION: in Blender keys on scale, mapping offset and strength (`anim_object_motion(motion="pop_in")`, `motion="spin"`, `motion="pulse"` or plain keys). For a file prefer what the other program can do itself (scale, moving UVs, dissolve) and write the curve in the spec.
7. AUDIT: `audit_mesh.py` with ALLOW_OPEN = True and CHECK_UV_RANGE = True; BUDGET from config.md fx-mesh for files.
8. SCREENS: dark and light backgrounds, real viewing distance, `look(mode="frames")`.
9. SPEC: blend mode, scroll speed, scale over life, dissolve threshold, pivot, facing.

## Shapes (summary; details in shapes.md)
| Effect | Geometry | Tris about |
|---|---|---|
| Slash | curved tapered strip | 32 |
| Shockwave | flat annulus 16-32 segments | 64 |
| Beam / cone | open tube 8-12 sides, no caps | 16-24 per ring pair |
| Shield dome | hemisphere 12x6 | 100 |
| Aura | scaled copy of the low mesh | reuse |
| Vortex | twisted strip | 48 |

## Hard rules
| Rule | Detail |
|---|---|
| Single-sided | no caps, no interior faces; seen from both sides is a material setting |
| UV range | 0-1, U along motion |
| Budget (files) | fx-mesh row; most shapes 20-300 tris |
| Pivot | stated and applied |
| Overdraw | count stacked transparent layers in the spec |

## Done when
audit_mesh pass (open allowed, UV in range); readability screenshots saved; spec filled.

## On fail
| Failure | Action |
|---|---|
| UV outside 0-1 | re-unwrap or scale UV islands |
| Over budget | halve segments; remove rings |
| Unreadable on light background | alpha or cutout blend; raise contrast |
| Sorting artifacts | additive, cutout, or fewer overlapping layers |

## Next
In a film: back to blender-vfx step 9. Files: blender-qa -> blender-export.
