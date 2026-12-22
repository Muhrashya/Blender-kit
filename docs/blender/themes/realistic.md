---
theme: realistic
label: Realistic
---
# Theme: Realistic (physically based materials and light)

Rows Shading, Outlines, Lighting, Colour, Post effects and Render set the look of Blender renders (stills, videos, 2D sprites). On export to an engine, Shapes, Topology and budgets, Materials and textures, Colour and Animation timing travel with the asset; the engine's own shading is not set up by the kit.

| Field | Rule |
|---|---|
| Looks like | real materials under real light: metal reflects, rubber is matte, surfaces carry wear and fine detail |
| Use for | film, product shots, archviz, realistic games: anything that should pass for a photo |
| Words | realistic, realistis, photoreal, photorealistic, photo-real, lifelike |
| Shapes | true-to-life proportions from references or spec sheets; no exaggeration |
| Topology and budgets | high-poly or sculpt (HP) -> retopo (LP) -> bake normal, AO and curvature; LP carries silhouette and deformation, HP carries detail; after retopo remove hidden faces, bake what you can, keep loops at joints |
| Materials and textures | PBR: base color, normal, roughness, metallic (+ AO packed if engine.md says so); one texel density per project; normal maps required for hero assets (tangent space, convention from engine.md) |
| Shading | physically based (Principled BSDF); smooth shading, weighted normals on hard surfaces |
| Outlines | none |
| Lighting | HDRI environment plus a key light (sun or area); soft shadows; physically plausible strengths |
| Colour | AgX view transform; real-world colours, no clipped saturation |
| Post effects | subtle bloom and glare on highlights; film grain and vignette only when the brief asks |
| Animation timing | smooth, on ones, motion blur on |
| VFX | realistic row of `docs/blender/reference/vfx-themes.md`: simulated or layered noise, soft alpha, motion blur |
| Sprites | render at the final size with soft shading; linear filtering |
| Render | Cycles for finals, EEVEE for previews; denoise on |
| Rig and hands | Hero column of `docs/blender/reference/deformation-zones.md`; corrective shapes only if engine.md lists support; hands 8 sides, 3 loops per joint, full 15-bone fingers |
| Pitfalls | bake skew from a bad cage; seams on smooth areas; texel density drift between assets |
| Audit overrides | HP is excluded from budget checks; LP must pass all audits |
