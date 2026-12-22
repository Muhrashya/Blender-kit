---
theme: pixel
label: 8-bit pixel
based_on: lowpoly
---
# Theme: 8-bit pixel (low resolution, few colours, square pixels)

Rows Shading, Outlines, Lighting, Colour, Post effects and Render set the look of Blender renders (stills, videos, 2D sprites). On export to an engine, Shapes, Topology and budgets, Materials and textures, Colour and Animation timing travel with the asset; the engine's own shading is not set up by the kit.

| Field | Rule |
|---|---|
| Looks like | low-resolution pixel art: visible square pixels, few colours and crisp 1-pixel outlines, like 8-bit and 16-bit games |
| Use for | retro games, pixel-art sprites rendered from 3D, icons |
| Words | pixel art, pixel-art, pixelart, pixel style, pixel look, pixel effect, pixelated, 8-bit, 8bit, 8 bit, 16-bit style, retro pixel, piksel, gaya piksel |
| Shapes | chunky readable forms that survive a 32-128 px render; exaggerate key features |
| Topology and budgets | low poly is enough: the render resolution hides detail |
| Materials and textures | flat palette colours; tiny textures with NEAREST filtering |
| Shading | flat or a 2-3 step toon ramp; colours snapped to the palette |
| Outlines | 1-pixel dark outline (inverted hull or a compositor edge pass) |
| Lighting | one key light; hard shadows |
| Colour | Standard view transform; a fixed palette of 4-32 colours; optional ordered dithering |
| Post effects | render at the target pixel size (or the Pixelate node), Posterize or a palette map, nearest-neighbour upscaling only |
| Animation timing | stepped: 4-8 frames per action at about 8-12 fps |
| VFX | pixel row of `docs/blender/reference/vfx-themes.md`: square pixels, hard edges, palette colours |
| Sprites | orthographic camera snapped to the pixel grid; 4 or 8 directions; frames 16-128 px; nearest filtering; packed with `docs/blender/scripts/pack_sheet.py` |
| Render | EEVEE with the Film filter size at its minimum; orthographic camera |
| Rig and hands | simple rigs; hands as mitts at small sizes |
| Pitfalls | half-pixel camera drift makes pixels shimmer: snap the camera; AgX and bloom smear the palette: use Standard and no bloom |
| Audit overrides | triangles fine; topology checks relaxed for objects only ever rendered as sprites |
