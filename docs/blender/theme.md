---
theme: lowpoly
label: Low poly
---
# Theme: Low poly (faceted or simply smoothed, few triangles)

Rows Shading, Outlines, Lighting, Colour, Post effects and Render set the look of Blender renders (stills, videos, 2D sprites). On export to an engine, Shapes, Topology and budgets, Materials and textures, Colour and Animation timing travel with the asset; the engine's own shading is not set up by the kit.

| Field | Rule |
|---|---|
| Looks like | simple faceted forms, flat or gently smoothed colours, few triangles |
| Use for | mobile and web games, block-world games, background props, fast prototypes |
| Words | low poly, lowpoly, low-poly, faceted, poly rendah |
| Shapes | simple forms; keep only edges that change the silhouette |
| Topology and budgets | dissolve coplanar edges; remove hidden faces; reuse mirrored halves; cylinders far 6-8 sides, mid 8-12, hero 12-16; keep triangle aspect ratio under 4:1 |
| Materials and textures | palette or gradient texture (no unique texture unless a role needs it); vertex color only if engine.md says it is supported; normal maps optional, skip for background props |
| Shading | flat shading for a faceted look, or smooth with hard edges at 30-60 degrees (pick one per project) |
| Outlines | none, or thin and dark |
| Lighting | one sun plus soft ambient; simple shadows |
| Colour | Standard view transform; small palette (8-24 colours) |
| Post effects | none |
| Animation timing | snappy; stepped holds for effects |
| VFX | lowpoly row of `docs/blender/reference/vfx-themes.md`: faceted shards, hard alpha, stepped timing |
| Sprites | flat colours; nearest or linear filtering per project |
| Render | EEVEE |
| Rig and hands | 1 loop pair at each bending joint (2 loops), poles away from joints |
| Pitfalls | shading artifacts from long thin triangles: avoid sliver faces |
| Audit overrides | triangles are fine on static props; deforming zones stay quads |
