---
name: blender-light
description: "Use when lighting anything in Blender - a product, character, room, street or whole film scene - or when choosing a sky, HDRI, sunset, night, fog or mood, or when a picture is too dark, too flat or blown out. Triggers: lighting, light rig, three point, sunset, night, fog, HDRI, exposure, pencahayaan, langit, kabut."
---
# Light (mood, sky, fog, exposure)

## Requires
Something to light. `docs/blender/theme.md` rows Lighting, Shading and Render. For a film: the shot list and its cameras.

## Inputs
Subject | mood or time of day | theme | camera (if the light must work for one shot) | backdrop or real place.

## Steps
1. NAME THE MOOD in one word and pick the preset from `references/moods.md` section 1 (hopeful = golden_hour, sad = overcast, danger = low_key or horror, fun = high_key, party = neon, clean = product, "exactly the colours of the picture" = painted).
2. RIG: `scene_light_rig(preset="three_point", target=["SM_Hero"])`. Lamps scale to the target's size, so name the subject, not the ground. `camera="CAM_Shot01"` turns the rig to that shot; `flip=true` puts the main light on the other side; `turn_deg` rotates everything. Read `warning`: it names lamps that stand behind a wall and the turn that frees them.
3. SKY OR BACKDROP: outdoor presets bring their own sky. Others: `hdri="studio"` (or a file), `world_gradient=["#E39A6B", "#1D3F78"]` (horizon, zenith), `backdrop="#D9DCE0"` (studio sweep), `background="#..."` (flat colour behind, lighting unchanged).
4. LOOK: `look(views=["camera"], shading="rendered")` and read `brightness`: mean 0.2-0.6 suits most pictures, night and horror 0.08-0.25; dark_pct over 60 or clipped_pct over 5 needs a reason.
5. SHAPE: the main light comes from the side or above, never from the camera. One side of the subject is clearly darker. `contrast=2` for drama, `contrast=0.6` for softness.
6. SEPARATE the subject from the background: rim light, a brighter or darker background, or fog. Squint: if the outline disappears, fix this first.
7. PRACTICALS: lamps, windows, screens, candles and headlights that stand in the picture also give light: `scene_light_rig(preset="none", practicals=[{"at": "SM_Bulb", "color": 2700}])`. The object shines and a lamp sits in it. It can change during the shot: `"on": 84`, `"off": 200`, `"fade": 6`, `"flicker": "fire"` (candle, torch), `"broken"` (neon tube, horror), `"storm"` (lightning). Windows and screens `"type": "area"`, headlights and torches `"aim": [x, y, z]`. More in moods.md section 6.
8. AIR: `fog=0.1` to `0.3` for depth, `0.5` and more for mystery; `fog_height_m=0.6` for ground mist. Fog multiplies render time in Cycles.
9. EXPOSURE last: `exposure=0.5` or `-0.5` moves the whole picture; change the lamps first.
10. FILM: keep the direction and colour of the main light for all shots of a scene; only fill and rim may change per shot. Write preset and values into the shot list.

## Hard rules
| Rule | Detail |
|---|---|
| One main light | every other lamp is weaker; two equal lamps flatten the form |
| Toon, cel, halftone | one hard sun and a dim world; the rig does this by itself when it finds such materials (`hard="auto"`) |
| Judge neutral | check model, colour and topology under three_point or product, never under coloured light |
| Never a volume on the world | it swallows the sky and renders black; fog is a box (`fog=`) |
| Old lamps | the result lists `other_lights`: remove or keep them on purpose, they add up |
| Same scene, same sun | one direction and one colour temperature inside a scene |

## Done when
The subject reads at thumbnail size; the mood word fits; brightness is inside the range or the exception is written down; `audit_run_isolated(audit_type="scene")` finds light.

## On fail
| Failure | Action |
|---|---|
| Room stays dark | the lamps are outside the walls (`blocked` in the answer): practicals inside, or remove a wall that no camera sees |
| Subject hard to see at night | `camera="CAM_Shot01"`, `strength=2`, less fog; night is blue and low in contrast, not black |
| Picture black | no light, or the camera stands inside something: read `brightness.warning`, look(shading="solid") |
| Flat, like a phone photo | move the main light to 45-70 degrees from the camera, raise `contrast` |
| Blown out | lower `strength`; check `other_lights`; exposure -0.5 |
| Colours look grey | view transform: AgX is soft; Standard for flat and cartoon themes, or a look with more contrast |
| Fog hides everything | lower `fog`; it is measured over the distance to the subject |
| Noise in dark areas | blender-render: samples, denoise; larger lamps make less noise |

## Next
blender-camera or blender-render. New mood wanted: step 1; the old rig is replaced.
