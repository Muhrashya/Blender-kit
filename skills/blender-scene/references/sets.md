# Sets

Contents: 1 real sizes | 2 recipes for places | 3 scatter values | 4 background

## 1. Real sizes (metres)
| Thing | Size |
|---|---|
| Person standing / sitting | 1.60-1.85 / 1.25-1.35; shoulders 0.45 |
| Door | 0.9 x 2.1; double door 1.6 x 2.1 |
| Room | ceiling 2.6-2.8; small room 3 x 4; corridor 1.2-1.5 wide |
| Stairs | step 0.17 high, 0.28 deep; handrail 0.9 |
| Table / desk / chair seat / counter | 0.75 / 0.73 / 0.45 / 0.90 high |
| Window sill / switch / door handle | 0.9 / 1.1 / 1.0 high |
| Street | lane 3.0-3.5; pavement 2.0; kerb 0.12-0.15 high |
| Street lamp / traffic light | 5-8 / 3-5 high |
| Storey of a building | 3.0-3.5; shop floor 4 |
| Car / bus / bicycle | 4.5 x 1.8 x 1.45 / 12 x 2.5 x 3.2 / 1.8 long |
| Bush / small tree / big tree | 0.5-1.5 / 4-7 / 12-25 high |
| Grass: lawn / meadow | 0.05-0.10 / 0.3-0.8 |

## 2. Recipes for places
| Place | Big shapes | Middle | Small | Light |
|---|---|---|---|---|
| City street | two rows of fronts 8-20 m, road 7 m, pavements | lamps every 25 m, parked cars, awnings, signs | bins, posters, puddles, cables | blue_hour + lit windows, or neon |
| Forest | ground with soft hills, 15-30 big trees around a clearing | bushes, fallen trunks, rocks | ferns, grass, leaves, mushrooms | golden_hour or overcast + fog 0.2 |
| Room | walls, floor, one window, ceiling when seen | sofa, table, shelves along the walls | books, cups, cushions, cables | window as the key, lamps as warm spots |
| Desert, planet | dunes or craters (`mesh_sculpt` noise on a subdivided plane), one big landmark | rocks in groups of 3-5 | pebbles, sand ripples | noon or golden_hour, hard shadows |
| Sea | `sim_setup(kind="ocean", size=120)`, coast or ship | buoys, rocks, foam line | gulls, spray | overcast or golden_hour |
| Battlefield, ruins | broken walls (`sim_setup(kind="fracture")`), craters | beams, wheels, barrels | rubble scatter, dust | overcast or firelight + smoke |
| Product stage | backdrop sweep (`scene_light_rig(preset="product", backdrop="#D9DCE0")`) | one or two simple blocks | nothing | product |

## 3. Scatter values [START]
| Thing | density per m2 | min_distance | scale | Notes |
|---|---|---|---|---|
| Grass tufts (0.2 m wide) | 6-20 | 0 | 0.7-1.3 | tuft = 8-15 blades in one mesh |
| Flowers | 0.3-1 | 0.3 | 0.8-1.2 | in patches: center + radius |
| Bushes | 0.05 | 1.5 | 0.7-1.3 | edges of paths and walls |
| Trees, forest | 0.03-0.08 | 2.5-4 | 0.8-1.25 | avoid the road and the hero spot |
| Rocks | 0.1-0.3 | 0.4 | 0.5-2.0 | align="normal", tilt_deg=15 |
| Rubble, leaves | 5-30 | 0 | 0.5-1.5 | align="normal"; mask_group for corners |
| People | 0.3-1.5 | 0.6-0.8 | 0.95-1.05 | look_at the stage |

## 4. Background
| Need | How |
|---|---|
| Hills, skyline | 2-3 flat rows of low shapes named ENV_*, each paler than the one before |
| Sky | `scene_light_rig(preset="golden_hour")` or `hdri="sunset"`; Blender's own sky pictures are small: use them for light, with `background="#..."` or a gradient behind |
| Hide the end of the ground | fog 0.1-0.3, a rise in the ground, or a row of trees |
| Clean studio | backdrop sweep instead of a floor and a wall |
