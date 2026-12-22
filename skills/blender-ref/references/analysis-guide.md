# Analysis guide (how to fill ref-analysis.md without inventing)

Contents: 1 views | 2 proportions | 3 silhouette tiers | 4 parts | 5 colors | 6 hidden sides | 7 object classes

## 1. Views
| View | What it gives | Limit |
|---|---|---|
| Orthographic front, side, top | reliable proportions | none |
| Perspective 3/4 | shape, volume | distorts ratios; label [ESTIMATED] |
| Photo | materials, wear | perspective + lighting; no exact edges |

## 2. Proportions (ratios to total height = 1.0)
1. Take the subject bbox from measure_ref.py: height_px = bbox.h.
2. For each part, measure its pixel box inside the subject; ratio = part_px / height_px. Mark [ESTIMATED] (measured by eye) unless computed by script.
3. Write width, height, and bottom-offset ratios. Round to 0.01.

## 3. Silhouette tiers
| Tier | Content | Goes to |
|---|---|---|
| T1 | largest forms that define the outline | geometry first |
| T2 | medium forms (straps, pockets, handles) | geometry if the budget allows |
| T3 | small detail (screws, stitches, engraving) | texture or normal map by default |

## 4. Parts
List parts that move separately (doors, hands, weapon, cape). Each becomes a separate mesh or a rig element. Parts that never move stay one mesh.

## 5. Colors
Palette from measure_ref.py -> use as the palette texture entries. Other regions: write a hex guess and mark [ESTIMATED].

## 6. Hidden sides
| Situation | Rule |
|---|---|
| Back of a prop | mirror or extrude the front silhouette; [ASSUMED] |
| Underside | flat; [ASSUMED] |
| Character back | follow front proportions, simple; [ASSUMED] |
| Hands not visible | default to relaxed hand from blender-hands; [ASSUMED] |
Ask the user only when the hidden part is large (more than a quarter of the object) or changes how it works.

## 7. Object classes
What to look up, measure and watch per class: `references/object-classes.md`. The matching file of blender-model:
| Class | Variant |
|---|---|
| everyday things, furniture as single objects, food, loot, tools | variants/prop.md |
| machines, robots, electronics, gadgets | variants/hard-surface.md |
| swords, bows, firearms, shields, armor | variants/weapons-armor.md |
| cars, bikes, boats, aircraft, spaceships | variants/vehicles.md |
| buildings, rooms, stairs, built-in furniture | variants/architecture-interior.md |
| wall, floor and trim pieces that snap together | variants/env-kit.md |
| trees, plants, rocks, terrain, crystals | variants/nature-foliage.md |
| people, avatars | variants/character.md, then blender-hands |
| animals, monsters | variants/creature.md |
| an effect | blender-vfx |
| a whole place | blender-scene |
