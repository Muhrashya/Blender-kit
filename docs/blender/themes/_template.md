---
theme: _template
label: <Theme name>
based_on: <nearest built-in theme: realistic | stylized | lowpoly | voxel | cartoon | anime | comic | pixel>
---
# Theme: <Theme name> (<what it looks like, in a few words>)

Any look can be a theme: copy this file to `docs/blender/themes/<name>.md`, fill every row in plain words, then set `theme: <name>` in config.md. A row that does not apply says `none`; a row taken unchanged from the based_on theme says `as <theme>`. Built from a reference picture: measure its palette with `docs/blender/scripts/measure_ref.py` and describe its line width and number of shading steps.

Rows Shading, Outlines, Lighting, Colour, Post effects and Render set the look of Blender renders (stills, videos, 2D sprites). On export to an engine, Shapes, Topology and budgets, Materials and textures, Colour and Animation timing travel with the asset; the engine's own shading is not set up by the kit.

| Field | Rule |
|---|---|
| Looks like | <one sentence a newcomer understands> |
| Use for | <kinds of projects and objects> |
| Words | <prompt words in English and Indonesian, comma-separated, lower case> |
| Shapes | <shape language and proportions> |
| Topology and budgets | <geometry rules, sides, budgets> |
| Materials and textures | <texture approach> |
| Shading | <how light falls: physically based, painted, N-step toon, cel> |
| Outlines | <none, or width, colour and method> |
| Lighting | <key, fill, rim, shadow style> |
| Colour | <view transform and palette> |
| Post effects | <compositor effects or none> |
| Animation timing | <smooth, snappy, on twos, stepped> |
| VFX | <the vfx-themes row it follows, plus changes> |
| Sprites | <2D sprite size, directions, filtering> |
| Render | <EEVEE or Cycles and key settings> |
| Rig and hands | <loops at joints, hand variant> |
| Pitfalls | <what goes wrong and the fix> |
| Audit overrides | <checks relaxed or added, or none> |
