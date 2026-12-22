# Surfaces (what to choose, what makes it real)

Contents: 1 table | 2 wear and dirt | 3 clear things | 4 skin, food, cloth | 5 values for own materials | 6 by theme

`material_apply_preset(preset=...)`; all work in EEVEE and Cycles, need no UVs and are measured in metres.

## 1. Table
| Group | Presets | Good for |
|---|---|---|
| metal | metal_steel, brushed_steel, chrome, aluminium, gold_trim, copper, bronze_old, iron_rusty, painted_metal, car_paint | tools, machines, jewellery, statues, vehicles, signs |
| wood | wood_warm, wood_dark, wood_light, bark | furniture, floors, handles, trees |
| stone and ground | stone_slate, marble, concrete, brick, plaster, asphalt, sand, dirt, cracked_earth, snow | buildings, streets, landscapes |
| clear | glass, frosted_glass, window, water, ice, jelly | bottles, lenses, windows, drinks, sweets |
| made | plastic, plastic_matte, rubber, ceramic, paper, cardboard | toys, phones, tyres, cups, books, boxes |
| cloth | cotton, denim, wool, velvet, silk, leather | clothes, sofas, bags, curtains |
| living | skin, scales, foliage_leaf, grass, moss | people, animals, plants |
| food | bread, chocolate, fruit, meat | food shots |
| light | glow, crystal_glow, neon, screen, lava, hologram | glow: panels, emblems, eyes, magic, in exactly the colour you give; neon and screen are much brighter than their colour |
| own | stylized_pbr | any two colours with a soft mix |

## 2. Wear and dirt
`wear` rubs edges (metal under paint, lighter wood), `dirt` darkens corners. New product: 0 and 0. Used every day: 0.2 and 0.2. Old workshop: 0.6 and 0.6. Abandoned: 0.9 and 0.9, plus moss or `scene_scatter` with leaves. Touch points (handles, seats, buttons) are smoother and darker than the rest: a second material there, or lower roughness.

## 3. Clear things
| Thing | How |
|---|---|
| Bottle, lens, thick glass | closed mesh with real wall thickness, preset glass |
| Drink in a glass | drink = own closed mesh, 0.5 mm INTO the glass wall, preset water with a colour |
| Window, car window, glasses | one thin face, preset window |
| Pool, lake | a plane or box top, preset water; ground below it; the sea: `sim_setup(kind="ocean")` |
| Ice, gem | facets catch light: bevel or crystal shapes, lamp behind them |
Clear things show what is around them: give them a sky and a bright and a dark side. Cycles is right, EEVEE is close.

## 4. Skin, food, cloth
Skin: preset skin with the person's own tone as `base_color`; lips, ears, nose and knuckles redder (second material or painted mask); oily forehead = lower roughness. Food looks fresh with small highlights, warm light from behind and slightly too much colour. Cloth: relief needs a close view; from far away only folds count (blender-vfx-sim).

## 5. Values for own materials [START]
| Surface | Base colour | Roughness | Metallic | Other |
|---|---|---|---|---|
| Fresh asphalt, coal, tyre | #1E1E1E - #2A2A2A | 0.8 | 0 | - |
| Skin light / medium / dark | #E3B69A / #B47B56 / #5A3A28 | 0.4-0.5 | 0 | subsurface 0.2 |
| White paint, paper, snow | #E6E6E6 - #F0F0F0 | 0.5-0.9 | 0 | - |
| Iron / aluminium / gold / copper | #C4C7C7 / #F5F6F6 / #FFE29B / #FAD0C0 (polished) | 0.1-0.5 | 1 | darker when old |
| Water / glass / diamond | white | 0 | 0 | index of refraction 1.33 / 1.5 / 2.4 |
| Bone, teeth, candle | #E5DCC5 | 0.35 | 0 | subsurface 0.3 |

## 6. By theme
| Theme | Change |
|---|---|
| stylized | fewer, larger patterns (`scale=2`), stronger colour difference, less fine relief |
| cartoon, anime, comic | only colours matter; outlines and light bands come from `look_apply_theme` |
| lowpoly, voxel, pixel | one colour per face or block, no relief |
