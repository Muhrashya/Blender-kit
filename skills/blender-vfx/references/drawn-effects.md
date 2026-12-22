# Drawn effects: fire, smoke, slashes as in cartoons, anime and game icons

Contents: 1 when | 2 kinds | 3 colours and look | 4 time | 5 put together | 6 like a picture | 7 render | 8 traps

`fx_drawn` draws an effect picture by picture, as an animator would: every drawing is new, the shapes are clean, coloured areas (core, body, rim, tip, smoke, glow). One call makes one object that plays by itself; no simulation, no baking.

## 1. When
| Wanted | Way |
|---|---|
| cartoon, anime, comic, stylized, game icons, "like these drawn flames" | `fx_drawn` |
| low poly | `fx_drawn(look="facet")` |
| real fire and smoke for a film | `sim_setup(kind="fire")`: blender-vfx-sim |
| a gleam, a ring that only grows and fades | blender-vfx-mesh, `surface_add_gleam_effect` |

## 2. Kinds
| kind | What it is | Life | Origin |
|---|---|---|---|
| ring | flame ring in perspective, smoke puffs at its ends | loop | middle |
| portal | the same ring, wrapped in thin smoke | loop | middle |
| explosion | burst, petals fly out, smoke cloud, ends empty | once, or `loops=0` | ground |
| fireball | burning mass flying to the lower left, tail and smoke behind | loop | head |
| eruption | flames shooting out of the ground, leaning | loop | ground |
| dash | low flame running along the ground, tail rises | loop | ground |
| campfire | quiet fire | loop | ground |
| slash | arc of a weapon | once | middle |
| smoke | puffs that rise and dissolve | loop | ground |
`mirror=true` turns the direction round, `turn_deg` tilts it, `size` is its width in metres.

## 3. Colours and look
- `palette`: fire, hellfire, blue, green, purple, gold, dust. Single colours: `colors={"core": "#FFF6C8", "rim": "#E03A1E", "smoke": "#7A6660"}`; words: core, mid, rim, tip, glow, smoke, smoke_dark, smoke_edge, dark, spark.
- `look="cel"` bright core and darker rim, `"ink"` dark outline, `"facet"` straight edges.
- `smoke=0` clean flame, `1` normal, `2` heavy. `sparks=false` calmer. `glow` = the soft light round it that is part of the drawing.

## 4. Time
- `drawings_per_second=12` is hand-drawn film; 8 is rougher, 24 smooth and less drawn.
- `start` = first frame, `seconds` = length of one life, `loops=0` = for ever.
- An impact: `explosion` starts 2 frames after the hit; `camera_shot(..., shake=0.6)` for 6 frames.

## 5. Put together
Several calls with different `start`, `size` and place: a `slash` at frame 20, an `explosion` where it hits at 24, a `campfire` that stays. Behind a hero: `location=[0, 0.3, 0]`; in front `[0, -0.3, 0]`. `light=1` adds a lamp that flickers with it, so the hero is lit by the fire. A camera that moves round it: `face_camera=true`.

## 6. Like a picture
1. Name each effect of the picture: which kind, which way it flies, how much smoke, how many tones, thin or thick rim.
2. Take the colours from the picture (`ref_measure`, then `ref_trace`: its paints) into `colors`.
3. Make each one, compare side by side, change one setting at a time. The style is copied, not somebody's drawing.

## 7. Render
`render_output(action="setup", view="Standard", grade="none", glow=0)`: the colours stay as drawn, the glow is already in them. Plain dark background: `scene_light_rig(preset="none", background="#352832")`.
- Film: `render_output(action="start", name="fire", frames=[1, 480])`. Frames between two drawings are copied, not rendered: half the time at 12 drawings a second.
- Sprite sheet: `render_output(action="sprites", name="FX_Fire", subject=["FX_Fire"], directions=1, elevation_deg=0, frames=[1, 48], step=2, cell_px=256, columns=6)`: transparent, one cell per drawing.
- As geometry: 5,000-12,000 triangles per drawing. Fine for pictures; for a game take the sheet.

## 8. Traps
| What you see | Cause |
|---|---|
| colours pale or grey | view AgX: `view="Standard"` |
| dark or grainy where smoke overlaps | too few transparent bounces in Cycles: the tool sets 160, a script set them back |
| the effect is thin from the side | it is a drawing: `face_camera=true` or a second one turned by 90 degrees |
| flickers in the sheet | `step` does not fit the drawings: 24 fps and 12 drawings = `step=2` |
