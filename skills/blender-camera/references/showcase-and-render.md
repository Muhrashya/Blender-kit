# Showcase recipes (one object, one short video)

Contents: 1 light | 2 recipes | 3 cut pace | 4 a finished example | 5 comfort

Settings, quality, video and sprite sheets: blender-render. Moods and lamps: blender-light.

## 1. Light for showing something [START]
| Goal | `scene_light_rig` |
|---|---|
| Model sheet, checking shape or colour | `preset="overcast"` or `preset="product"`: soft, neutral |
| Product, food | `preset="product"` with a coloured `backdrop`, `preset="high_key"` for bright and clean |
| Hero, trailer | `preset="low_key"` or `preset="rembrandt"` |
| Glowing effects | `preset="night"`; test once more on a light background |
| Metal, glass | any preset plus `hdri="studio"`: they need something to mirror |
Never judge colour or topology under coloured light.

## 2. Recipes
| Showcase | Call (add `subject` and `frames`) | Frames at 24 fps | Notes |
|---|---|---|---|
| Turntable | `anim_object_motion(motion="turntable")` + a static `camera_shot(size="full", angle="high")` | 120-240 | loops without a jump; light stays on the camera side |
| Product orbit | `camera_shot(move="orbit", size="medium_wide", angle="eye", lens=85)` | 144-240 | reflections travel over the surface |
| Hero reveal | `camera_shot(move="boom", hold=18, angle="low")` or `move="arc"` | 96-144 | start dark or still for 12-24 frames |
| Detail | `camera_shot(move="push_in", size="close", fstop=2.8)` | 48-96 | one detail per shot |
| Before and after | two shots with the same camera values, `transition="cross"` in the edit | 48 each | wireframe or clay first, final look second |
| Effect | `camera_shot(move="static", size="wide")`, small `shake` on the impact | 48-96 around the effect | dark and light background |
| Place | `camera_shot(move="boom", size="extreme_wide")` or a slow `track` | 96-192 | something close to the lens for depth |
| Character | `camera_shot(move="tilt", angle="low")` from the feet to the face, or `move="arc"` | 72-120 | then a close shot of the face |

## 3. Cut pace [START]
| Shot | Seconds |
|---|---|
| Establishing | 3-5 |
| Medium | 2-4 |
| Close | 1-3 |
| Action cut | 0.5-2 |
| Logo, end hold | 2-4 |
Change the size between cuts; keep the direction of motion across cuts.

## 4. A finished example: 10 second product video
1. `render_output(action="setup", resolution="1:1", fps=30, grade="clean")`
2. `scene_light_rig(preset="product", target=["SM_Mug"], backdrop="#E8D5C4")`
3. `camera_shot(name="Shot01", subject="SM_Mug", size="full", move="orbit", frames=[1, 150], amount=120)`
4. `camera_shot(name="Shot02", subject="SM_Mug", size="close", side="side", move="push_in", frames=[151, 225], fstop=2.8)`
5. `camera_shot(name="Shot03", subject="SM_Mug", size="full", side="front", move="static", frames=[226, 300])`
6. `look(mode="shots", shading="rendered")`, then `camera_shot(action="audit", name="all")`
7. `render_output(action="start", name="mug", quality="final")`: the whole timeline, cameras switch at the markers, one MP4.

## 5. Comfort
Roll, whip pan, fast zoom and strong shake make people feel sick when long or repeated: short and rare.
