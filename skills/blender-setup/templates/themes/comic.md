---
theme: comic
label: Comic
based_on: cartoon
---
# Theme: Comic (black ink, flat colours, halftone dots)

Rows Shading, Outlines, Lighting, Colour, Post effects and Render set the look of Blender renders (stills, videos, 2D sprites). On export to an engine, Shapes, Topology and budgets, Materials and textures, Colour and Animation timing travel with the asset; the engine's own shading is not set up by the kit.

| Field | Rule |
|---|---|
| Looks like | a printed comic book: heavy black ink lines, flat colours and halftone dots in the shadows |
| Use for | comic-style games, key art, motion comics, posters |
| Words | comic, comic book, comic-book, komik, halftone, ink style, pop art |
| Shapes | bold graphic shapes; dramatic poses and angles; simple forms with clear black shadow shapes |
| Topology and budgets | as cartoon; add creases where ink lines should appear |
| Materials and textures | flat colours; optional paper texture overlay |
| Shading | 2-3 flat tones; halftone dots in the shadow tone, made in the material (a dot pattern from the Texture Coordinate node's Window output, masked by the shadow); solid black shadow shapes under strong light |
| Outlines | heavy black ink: Grease Pencil Line Art (silhouette, creases, intersections) plus an inverted hull for the outer line |
| Lighting | one strong key light for graphic shadow shapes |
| Colour | Standard view transform; a limited flat palette with print-like primaries |
| Post effects | none needed (the halftone is in the material); optional Posterize to clamp the tones and a paper grain overlay |
| Animation timing | a few held key poses; quick changes between them |
| VFX | comic row of `docs/blender/reference/vfx-themes.md`: burst shapes, action lines, sound words such as BOOM |
| Sprites | crisp ink lines; a halftone dot size that survives scaling |
| Render | EEVEE |
| Rig and hands | as cartoon or stylized |
| Pitfalls | halftone moire when scaled: choose the dot size for the final resolution; Line Art is slow on dense meshes |
| Audit overrides | none |
