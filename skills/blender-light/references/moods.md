# Moods

Contents: 1 presets | 2 mood to settings | 3 by theme | 4 outdoors by hour | 5 products and glass | 6 lamps in the picture

## 1. Presets of scene_light_rig
| Preset | What it is | Use for |
|---|---|---|
| three_point | main light left, soft fill right, rim behind | neutral start, characters, checks |
| product | big soft top light, two side strips, light world | products, turntables, packaging |
| high_key | bright, soft, white background | cheerful, toys, commercials, comedy |
| low_key | one side light, black around | drama, mystery, noir |
| rembrandt | main light 45 degrees high, little fill | portraits |
| silhouette | strong light behind, bright background | reveals, first appearance |
| horror | light from the floor, cold rim | horror, campfire stories |
| neon | magenta and cyan from the sides | night city, music, sci-fi |
| firelight | flickering warm point low, cold sky | fire, candle, forge |
| golden_hour | sun 9 degrees high, warm, physical sky | romance, hope, travel, endings |
| noon | high sun, blue sky | clear day, desert, sport |
| overcast | soft grey sky | sadness, rain, documentary |
| blue_hour | orange horizon, blue above | dusk, dawn, lit windows |
| night | cold moon from the side, dark sky | night outside; add practical lamps |
| painted | even white light from everywhere, a little main light, white background, no coloured light from one part onto the next | a model that wears the picture's own paint (`material_from_ref`): colours as in the picture |
| none | keeps the lamps, changes only sky and fog | |

## 2. Mood to settings
| Mood | Preset | Add |
|---|---|---|
| Epic | golden_hour or silhouette | fog 0.2, low camera |
| Lonely | overcast or night | wide shot, fog 0.3 |
| Tense | low_key | contrast 2, slight dolly |
| Warm, home | firelight or golden_hour | practical lamps, exposure 0.2 |
| Clean, tech | product or hdri="studio" | backdrop, cold key_color "#E8F1FF" |
| Dream | high_key | fog 0.15, grade dreamy |
| Dirty, war | overcast | smoke, dust, grade vintage or horror |

## 3. By theme
| Theme | Light |
|---|---|
| realistic | large lamps, physical sky, rim only where a real light could be |
| stylized, lowpoly, voxel | sun plus coloured sky; saturated shadow side; soft fog |
| cartoon, anime, comic | one hard sun, second tone from the material, rim on; world dim |
| pixel | one sun, no soft shadows, high contrast; judge at the final pixel size |

## 4. Outdoors by hour
| Hour | Preset | Sun height | Colour | Shadows |
|---|---|---|---|---|
| Sunrise, sunset | golden_hour | 3-12 degrees | 3000-3500 K | long, soft edge |
| Morning, afternoon | noon + turn_deg | 25-45 | 5000 K | medium |
| Midday | noon | 60-75 | 5800 K | short, hard |
| Dusk | blue_hour | below the horizon | orange low, blue high | almost none |
| Night | night | moon 30-50 | blue, weak | clear if the moon is the only light |

## 5. Products, metal and glass
Metal and glass show the lamps, not themselves: give them something to reflect. Product preset or hdri="studio"; long strip lamps make clean lines on curves; dark background for glass edges, light background for dark objects. Black objects need a rim on both sides.

## 6. Lamps in the picture (`practicals` of scene_light_rig)
| Lamp | Entry |
|---|---|
| Bulb, desk lamp, street lamp | `{"at": "SM_Bulb", "color": 2700}` |
| Candle, torch, campfire | `{"at": "SM_Flame", "color": 1900, "flicker": "fire"}` |
| Neon sign, tube that fails | `{"at": "SM_Sign", "color": "#FF3BD0", "flicker": "broken"}` |
| Window at night, TV, phone | `{"at": "SM_Window", "type": "area", "color": 3200}`; it shines to the front or towards `"aim"` |
| Headlight, torch, stage spot | `{"at": "SM_HeadlightL", "aim": [0, -20, 0], "cone_deg": 40, "color": 5000}` |
| Lightning | `{"at": [6, -4, 12], "color": 8000, "flicker": "storm", "watts": 9000}` |
| Lamp switched on in the shot | `"on": 84` (frame); off again `"off": 160`; slowly `"fade": 12` |
Colour is a temperature in Kelvin or "#RRGGBB". `watts` and `reach_m` fit the scene by themselves. One mesh with several materials: `"glow"` names the material that shines. The lamp travels with its object; a new rig preset keeps it; `practicals=[]` removes all. Judge it at the frame where it burns, and let the character react 6-12 frames later.
