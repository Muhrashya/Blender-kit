---
name: blender-hair
description: "Use when a model in Blender needs hair, fur, a beard, eyebrows or a mane - real strands for film and renders, solid locks for cartoon, anime and low-poly characters, or hair cards for games - or when hair looks thin, sticks out, or cuts through the head. Triggers: hair, hairstyle, fur, beard, hair cards, rambut, bulu, jenggot, kumis."
---
# Hair and fur

## Requires
A finished head or body mesh, front facing -Y, scale applied. For an exact hairline: a vertex group. `docs/blender/theme.md`. `docs/blender/config.md` budgets when the hair goes into a game.

## Inputs
Style words or a picture | theme | strands, locks or cards | colour | does it move?

## Steps
1. KIND OF HAIR by use:
   | Use | output | Why |
   |---|---|---|
   | film, stills, realistic or stylized | `strands` | real hair curves, soft light |
   | cartoon, anime, low poly, voxel, comic; also games | `locks` | solid shapes, take outlines and cel shading, export as a mesh |
   | realistic hair in a game | `cards` | flat strips with UVs for a hair texture with alpha |
2. HAIRLINE: `region="scalp"` is a fair guess for a normal head. For a real hairline make a vertex group first (`HAIR_scalp`, weight 1 inside, soft edge) and pass its name. Beard: `region="beard"`. Animals: `style="fur"` covers all; weight 0 on nose, eyes, paws.
3. FIRST PASS: `hair_groom(surface="SM_Head", style="long", output="strands", color="#2B1A12")`. Styles: buzz, short, medium, long, wavy, curly, afro, spiky, swept_back, beard, fur, long_fur. Read `inside_the_mesh_pct`: under 3.
4. LOOK: `look(views=["front", "three_quarter", "back"], target=["SM_Head"], shading="rendered")`. Judge the outline first, then the parting, then the ends.
5. CHANGE ONE THING PER PASS: `length` (metres), `comb=[x, y, z]` (brush direction), `droop` (weight), `clump` (0 loose, 0.9 wet or spiky), `curl` with a wavy or curly style, `frizz`, `thickness`, `count`. The same `name` replaces the old hair.
6. LAYERS: one full head = 2-3 grooms with their own names: base, fringe (`region` = own vertex group, comb forward), loose strands (`count=150`, `frizz=0.3`).
7. COLOUR: `color` at the root, `tip_color` lighter at the ends. Natural hair is darker than it feels: black #0E0B0A, brown #2B1A12, red #5A2413, blond #9A7444, grey #8C8782.
8. MOVEMENT: hair follows the head bone or the mesh by itself. Long hair in film: give a few guide locks a chain of 3-5 bones, or cloth on a card sheet (blender-vfx-sim); short hair stays rigid.
9. GAME CHECK: locks and cards count into the triangle budget (config.md). `audit_run_isolated(audit_type="mesh", target_objects=["HAIR_..."], budget=...)`.

## Hard rules
| Rule | Detail |
|---|---|
| Outline before strands | a good hairstyle is readable as a black shape |
| Never bald between strands | few strands need more `thickness`, or a dark scalp colour under them |
| Root at the skin | no gap and no floating hair in a close shot |
| Toon themes use locks | cel shading and outlines do not work on strands |
| Strands stay in Blender | they do not export as hair to most apps; use locks or cards there |

## Done when
The outline matches the style from front, side and back; the face is free where it should be; `inside_the_mesh_pct` under 3; colour fits the theme; budget kept for games.

## On fail
| Failure | Action |
|---|---|
| Skin shows through | `thickness=1.6`, more `count`, scalp material in the hair colour |
| Stands off like a tent | more `droop`, less `frizz`, comb down |
| Cuts through ears, shoulders | comb around it, shorter `length`, or a vertex group without that area |
| Hair in the face | comb back `[0, 1, -0.4]`, or a parting: leave `comb` out |
| Looks like a helmet | `length_variation=0.6`, add a layer of loose strands |
| Slow window | lower `count` while posing, full count for the render |

## Next
blender-face, blender-rig or blender-light. Back to the stage that called.
