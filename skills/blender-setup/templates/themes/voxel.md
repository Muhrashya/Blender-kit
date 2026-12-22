---
theme: voxel
label: Voxel
---
# Theme: Voxel (cube-based, blocky)

Rows Shading, Outlines, Lighting, Colour, Post effects and Render set the look of Blender renders (stills, videos, 2D sprites). On export to an engine, Shapes, Topology and budgets, Materials and textures, Colour and Animation timing travel with the asset; the engine's own shading is not set up by the kit.

| Field | Rule |
|---|---|
| Looks like | everything built from cubes on one grid, in flat palette colours |
| Use for | block-building games, voxel art, retro 3D |
| Words | voxel, blocky, kotak-kotak |
| Shapes | exaggerated: big head, thick limbs; details are coloured faces, not geometry |
| Topology and budgets | one voxel = a fixed edge length for the whole project (write it in config.md Project overrides); every vertex on the voxel grid; axis-aligned boxes only, no bevels or curves; greedy-merge coplanar same-colour faces; delete faces between touching boxes; count tris after merging |
| Materials and textures | palette texture (16x16 to 64x64) with NEAREST filtering, one texel per colour; UVs point at texel centres; no per-voxel texture |
| Shading | flat; no normal map; no AO bake unless the project asks |
| Outlines | none |
| Lighting | one sun plus ambient; hard shadows |
| Colour | Standard view transform; palette colours only |
| Post effects | none; nearest-pixel filtering for textures |
| Animation timing | stepped; positions snapped to the voxel grid |
| VFX | voxel row of `docs/blender/reference/vfx-themes.md`: cubes, square particles, pixel bursts |
| Sprites | nearest filtering; sizes in multiples of the voxel |
| Render | EEVEE |
| Rig and hands | few joints; limbs as blocks; split meshes at joints or use rigid weights (1 bone = 1.0); joint rows 0 extra loops (rigid) or 1 loop pair (soft); hands block or mitten (blender-hands blocky variant) |
| Pitfalls | T-junction gaps between merged rectangles: keep vertices welded; float drift off-grid: snap and round to 1e-4 |
| Audit overrides | ngons allowed = 0; tris allowed (boxes merge to quads and tris freely); poles allowed on flat areas |
