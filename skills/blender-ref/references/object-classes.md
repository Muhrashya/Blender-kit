# Object classes (what to measure, what gives it away)

Contents: 1 rulers | 2 table by class | 3 vehicles | 4 people and animals | 5 buildings

## 1. Rulers (when no size is known)
| In the picture | Real size |
|---|---|
| Person standing / hand length / head height | 1.70 m / 0.18 m / 0.23 m |
| Door / door handle height / light switch | 2.0-2.1 m / 1.05 m / 1.1 m |
| Brick (with joint) / wall socket / A4 sheet | 0.25 x 0.075 m / 0.08 m / 0.21 x 0.297 m |
| Coin (euro) / bank card / phone | 23 mm / 86 x 54 mm / about 150 x 72 mm |
| Bottle 0.5 l / drinks can / mug | 0.21 m / 0.115 m / 0.095 m |
| Car tyre / bicycle wheel / kerb | 0.60-0.70 m / 0.69 m / 0.12-0.15 m |
Nothing to compare: use the size from brief.md and label it [ASSUMED].

## 2. By class
| Class | Best view first | Landmarks worth marking | People notice first | Watch out |
|---|---|---|---|---|
| Furniture | FRONT | seat edge, backrest top, leg corners | openings between parts, thickness of legs and boards | keep every gap; bevel edges |
| Cup, vase, lamp, bottle | FRONT + TOP | rim, neck, foot | the profile line | body by revolve, handle or spout as its own part |
| Tool, weapon | SIDE | grip start and end, balance point, edge line | length to width, the outline of the head or blade | thin from the front: give FRONT or the thickness |
| Gadget, machine | FRONT | screen corners, button centres, ports | corner radius, screen border | equal gaps; glass is part of the body: holes="fill" |
| Vehicle | SIDE | wheel centres, roof top, window line | wheel size and position, roof line | section 3 |
| Building | FRONT | storey lines, window corners, roof peak | roof shape, rhythm of the windows | section 5 |
| Armour, robot, mech, winged figure | FRONT (one is enough) | shoulder tips, knees, boots, wing tips: left and right | the plates and their frames, colour of the lights | depth from the pairs, plates traced: `figure-from-picture.md` |
| Person, character | FRONT | top of head, chin, shoulders, hips, knees, wrists | head size, shoulder to hip, leg length | arms away from the body; section 4 |
| Animal, creature | SIDE | shoulder, hip, elbow, knee, eye, tail root | leg joints, neck angle | body as a loft, legs one by one |
| Plant, tree | FRONT | trunk width, first branch, crown edge | crown outline | outline only; leaves are instances |
| Food | FRONT + TOP | layers, highest point | layers and imperfection | never perfectly round or straight |
| Sign, logo, badge | FRONT | corners, letter baseline | exact outline | trademarks: only when the user owns or licensed it; copy the outline: `mesh_from_outline(points_px=[...])` |

## 3. Vehicles
Look up length, width, height, wheelbase and tyre size. Tyre size gives the wheel: `rim_in * 25.4 + 2 * width_mm * aspect / 100` mm (245/40R18 = 653 mm). SIDE landmarks: both wheel centres and `wheel_radius` in picture pixels. Windows are glass: `holes="fill"`.
Blockout: `mesh_from_silhouettes(..., cutouts=[one circle per wheel arch, radius about 1.1 x the wheel], wheels=[{"y": ..., "z": ..., "radius": ..., "width": ..., "track": ...}])`. Body: step 7 with the same circles. Then lights, grille, mirrors and panel gaps in blender-model.

## 4. People and animals
| Figure | Proportions [START] |
|---|---|
| Adult, realistic | 7.5 heads tall; shoulders 2 heads wide; legs half the height; wrist at crotch height |
| Hero, stylized | 8-8.5 heads |
| Child / cartoon / chibi | 5-6 / 3-4 / 2-2.5 heads |
| Horse, dog | body length about shoulder height; elbow at the chest line; the "backward knee" is the heel |
Measure the picture instead of trusting this table: head height and total height as two landmarks.

## 5. Buildings
Count storeys (3.0-3.5 m each) and doors (2.1 m) for the scale. One wall flat to the picture = measurable; a street photo is perspective: use it for windows and materials only. Windows and doors are openings only when you can look through; else `holes="fill"` and model them as parts set 5-15 cm into the wall.
