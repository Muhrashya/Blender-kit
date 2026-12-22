---
theme: stylized
label: Stylized
---
# Theme: Stylized (hand-painted textures, readable shapes)

Rows Shading, Outlines, Lighting, Colour, Post effects and Render set the look of Blender renders (stills, videos, 2D sprites). On export to an engine, Shapes, Topology and budgets, Materials and textures, Colour and Animation timing travel with the asset; the engine's own shading is not set up by the kit.

| Field | Rule |
|---|---|
| Looks like | simplified, slightly exaggerated shapes with hand-painted textures; some shading is painted in |
| Use for | stylized and fantasy games, adventure props, mobile titles that want warmth without toon lines |
| Words | stylized, stylised, hand-painted, hand painted, painterly |
| Shapes | simplified, slightly exaggerated proportions; the silhouette is the main quality target and must read in a black-fill test |
| Topology and budgets | soft bevels carried by smooth shading, not geometry; budget goes to silhouette curves and deformation zones, flat areas get nothing |
| Materials and textures | hand-painted base color with shading painted in; little or no metal and roughness; normal maps optional, for edge highlights only |
| Shading | smooth; optional gradient ramp for a soft toon look |
| Outlines | none, or thin and dark on hero assets |
| Lighting | soft key and fill; gentle shadows that do not fight the painted shading |
| Colour | Standard view transform so painted colours show as painted; saturated but harmonious palette |
| Post effects | none by default; light bloom for magic and glow |
| Animation timing | snappy ease with small overshoot |
| VFX | stylized row of `docs/blender/reference/vfx-themes.md` |
| Sprites | render with the painted textures; linear filtering |
| Render | EEVEE |
| Rig and hands | 2-3 loops at bending joints (Mid column of `docs/blender/reference/deformation-zones.md`); hands 4 or 5 fingers, thick, 6-8 sides, 2 loops per joint |
| Pitfalls | texture-painted shadows break when lighting changes: keep painted shading subtle |
| Audit overrides | none |
