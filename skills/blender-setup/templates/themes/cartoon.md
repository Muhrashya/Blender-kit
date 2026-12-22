---
theme: cartoon
label: Cartoon
based_on: stylized
---
# Theme: Cartoon (bold shapes, flat colours, thick outlines)

Rows Shading, Outlines, Lighting, Colour, Post effects and Render set the look of Blender renders (stills, videos, 2D sprites). On export to an engine, Shapes, Topology and budgets, Materials and textures, Colour and Animation timing travel with the asset; the engine's own shading is not set up by the kit.

| Field | Rule |
|---|---|
| Looks like | bold rounded shapes, bright flat colours, thick dark outlines and bouncy motion, like a TV cartoon |
| Use for | kids' and casual games, animated shorts, mascots, playful props and vehicles |
| Words | cartoon, cartoony, cartoonish, kartun, toon |
| Shapes | big, simple, rounded forms; exaggerated proportions (big head, hands and feet on characters; chunky parts on props and vehicles); one strong silhouette |
| Topology and budgets | smooth, subdivision-friendly quads; round forms carried by geometry or SubD; budget goes to the silhouette |
| Materials and textures | flat base colours, one per part; no texture noise; an optional simple gradient |
| Shading | toon ramp with 3 steps (light, mid, shadow) and a small hard highlight; EEVEE Material Lighting nodes on Blender 5.3, Shader to RGB with a constant Color Ramp on 5.2 |
| Outlines | thick, near-black: inverted hull (Solidify, flipped normals, back-face-culled black material), about 1-2 percent of the object's size [START] |
| Lighting | one key light from above and in front plus a soft fill; shadow colour shifted toward blue or purple, not grey |
| Colour | Standard view transform; saturated primary and secondary colours; 3-5 colours per object |
| Post effects | none; light bloom on bright effects |
| Animation timing | snappy with overshoot; squash and stretch; anticipation and follow-through; smear frames on fast moves |
| VFX | cartoon row of `docs/blender/reference/vfx-themes.md`: puffy smoke balls, stars, speed lines, outlined shapes |
| Sprites | crisp flat colours and outlines; render at 2x the final size and scale down |
| Render | EEVEE; low Film filter size for crisp edges |
| Rig and hands | stretchy bones for squash and stretch; hands with 4 fingers (blender-hands cartoon-4finger variant) or mittens |
| Pitfalls | AgX washes out the saturated colours: use Standard; the outline hull pokes through thin parts: lower its width or skip thin parts |
| Audit overrides | none |
