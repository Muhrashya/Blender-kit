---
theme: anime
label: Anime
based_on: stylized
---
# Theme: Anime (cel shading, sharp light and shadow)

Rows Shading, Outlines, Lighting, Colour, Post effects and Render set the look of Blender renders (stills, videos, 2D sprites). On export to an engine, Shapes, Topology and budgets, Materials and textures, Colour and Animation timing travel with the asset; the engine's own shading is not set up by the kit.

| Field | Rule |
|---|---|
| Looks like | clean shapes, sharp two-tone light and shadow, thin coloured lines and bright highlights, like Japanese animation |
| Use for | anime-style characters and scenes, action games, stylized cutscenes |
| Words | anime, anime-style, anime style, gaya anime, cel shaded, cel-shaded, cel shading |
| Shapes | clean, simplified forms; characters with large expressive eyes and simplified nose and mouth; crisp hard edges on mechs and vehicles |
| Topology and budgets | clean quads that follow the shadow line; faces need even, simple topology so the cel shadow edge stays smooth |
| Materials and textures | flat base colours plus a chosen shadow colour per material; minimal texture detail |
| Shading | 2-tone cel (lit and shadow) with a hard edge, tinted shadow colour, hard highlight and rim light; Material Lighting nodes on 5.3 (cast shadows included), Shader to RGB with a constant ramp on 5.2; faces: transfer normals from a simple shape (Data Transfer modifier, custom normals) so the shadow falls cleanly |
| Outlines | thin and coloured (a darker shade of the base colour): inverted hull at about 0.5-1 percent of size [START], or Grease Pencil Line Art in renders |
| Lighting | one strong key light and a rim light; hard shadows; flat ambient |
| Colour | Standard view transform; clean saturated colours; shadows shifted toward blue or purple |
| Post effects | bloom on highlights and effects; glow on bright edges |
| Animation timing | animated on twos or threes; holds, then sudden fast moves; impact frames on hits |
| VFX | anime row of `docs/blender/reference/vfx-themes.md`: sharp shapes, impact frames, speed lines, cel-shaded smoke |
| Sprites | keep lines and the two tones crisp; nearest filtering when scaled |
| Render | EEVEE |
| Rig and hands | face rig with shape keys for expressions; hands 5 fingers, 2 loops per joint |
| Pitfalls | default smooth normals give blotchy cel shadows on faces: fix the normals or the topology; AgX dulls the colours: use Standard |
| Audit overrides | none |
