# One picture -> the same design in 3D (figure, armour, robot, creature, weapon, gadget)

Contents: 1 the idea | 2 measure and read | 3 depth from pairs | 4 list the parts | 5 build a part | 6 paint | 7 compare and fix | 8 hidden sides, skeleton, triangles | 9 traps

## 1. The idea
The picture already holds the design. So do not redraw it by eye:
- the OUTLINE of every part comes from the edges in the picture (you give rough corners, the tool finds the exact ones);
- the DRAWING inside (rims, emblems, stripes, light and shaded tones) becomes paint, crisp at any size and free of triangles;
- DEPTH is your work: what lies in front, how thick it is, how far it sweeps back.
Example: a winged knight of 78 parts made this way: outline 0.99, colours 0.98, lines 0.98, 2,500 triangles. The same knight built plate by plate with modelled rims: colours 0.55, 13,800 triangles.

## 2. Measure and read
1. `ref_measure(asset_name="Knight", view="FRONT", image_path="...", height_m=2.6, axis_px=227)`: `height_m` is the height of the whole outline, wings and halo included; `axis_px` the middle of the body. Look at the mask; plain background seen through the figure must be black. White parts on a light ground missing: `holes="fill"`.
2. `ref_trace(asset_name="Knight", view="FRONT")`: regions, paints (C1, C2 ... = colour families) and an overview picture. Look at it: it must look like the original.
3. Enlarge the picture piece by piece: `ref_compare_look(asset_name="Knight", zoom_px=[190, 120, 270, 200])` shows this box with its pixel numbers (head, chest, hips, hands, legs, each wing, weapon). You read the corners there.

## 3. Depth from pairs
Take 4-8 things that exist on both sides and one point of each: shoulder tip, knee, boot, wing tip, eye.
```
ref_measure(asset_name="Knight", view="FRONT", image_path="...", height_m=2.6, axis_px=227,
            pairs_px={"shoulder": [[153, 200], [299, 200]], "boot": [[207, 385], [257, 389]], "wing_tip": [[20, 18], [427, 18]]})
```
- `turned` in the answer: the figure stands turned a little. Measure again with `turn_deg=12` (positive when things at the back lie further right), then trace again. Everything built later is moved so that it fits this view.
- Every pair has `y` (depth, minus is in front). Do they make sense? Belt and chest 0.15-0.20 m in front, halo and wing roots behind.

## 4. List the parts
One row per part, from back to front: name | rough corners in pixels | which sides another part hides | round or flat | depth | bone.
| Part is | Build it as |
|---|---|
| a body: head, torso, hips, arm, leg, hand, boot, shoulder | `profile="round"`, `thickness` = how deep it is (about its width), `at` = its middle |
| a plate: wing, feather, skirt, strap, crest, blade | flat, 1-3 cm thick; one part for every piece that overlaps another |
| a raised sign: star, gem, buckle | `profile="gem"`, a little in front |
| tangled or thin: glow, ribbons, ornaments | `trace="C2"` + `inside_px=<rough line round it>` + `divide=false` |
| a ring, a shaft | few sides: `mesh_create_primitive`, `curve_create_tube(sides=6)` |
Hidden places go on behind the part in front (a feather 10 px under the wing arm), so nothing gapes when it moves. Left and right are traced one by one when the pose differs; `mirror=true` when they are the same.

## 5. Build a part
```
mesh_from_outline(name="WingArm_R", asset_name="Knight", points_px=[[70, 61], [88, 72], [139, 98], [172, 166], [196, 200], [188, 236], [139, 200], [88, 129]],
                  snap_px=4, straight=[3, 4, 5, 6, 7], tol_px=1.2, bevel=0, at=0.03, thickness=0.035, tilt=[0.42, 0.06])
mesh_from_outline(name="Torso", asset_name="Knight", points_px=[...], snap_px=4, straight=[...], profile="round", at=0, thickness=0.38, bevel=0)
```
- Corners once round the part, about one at every bend; as far off as `snap_px` is fine, the tool finds the edge and keeps only the corners it needs. Thin tips (a blade, a feather end) are the exception: give them exactly and name both sides beside the tip in `straight`. The outline of the whole figure wins over lines inside.
- `straight` = numbers of the sides that stay as given (side 0 runs from the first to the second corner): sides hidden behind other parts, and borders between two parts of the same colour. Their corners stay too, so place these exactly.
- `tol_px`: 0.6 follows every step, 1.2-1.5 looks the same with a fifth fewer triangles. `weak_sides` in the answer: no edge there, name them in `straight`.
- `tilt=[side, up]` sweeps a wing or a cape back while the front view stays the same; parts with the same `tilt` and `at` lie in one plane.
- Compare after every group (wings, trunk, legs, arms, head): `ref_compare_look` without paint already shows gaps in blue and violet.

## 6. Paint
`material_from_ref(objects=[...all parts...], asset_name="Knight", texture_px=2048, glow=["C2"], back={"": "auto", "Head": "plain"})`
- All parts in ONE call: a part in front takes its colour away from the part behind it.
- `back`: flat plates show the drawing on both sides, round bodies only what reaches their outline. A head gets `"plain"` or its own colour, else a dark face can show at the back.
- A part nothing is seen of (hips under a skirt): `regions={"Hips": ["C5"]}`.
- A cartoon with a dark line round every part: the answer says `contour`. On a round body that line becomes a dark band seen from the side. For a model seen from all sides paint with `contour="drop"`, then `look_apply_theme(theme="cartoon", obj_names=[...], outline=true)` draws the line in 3D.
- Light: `scene_light_rig(preset="painted")` and `view="Standard"`: the colours come out as in the picture.

## 7. Compare and fix
`ref_compare_look(asset_name="Knight")`, then work through `fix` from the top:
| It says | Do |
|---|---|
| nothing there | the corner lies too far inside, or a part is missing |
| sticks out | corner too far outside; a round body behind a notch: a side for `straight` |
| wrong colour, both colours normal | wrong part in front: change `at`; or the part ends too early and its neighbour shows |
| wrong colour everywhere a little | not painted yet, or `light="scene"` with the wrong lamps |

`box_px` is the place in your picture: `ref_compare_look(..., zoom_px=<that box, a little larger>)` shows picture and model side by side, enlarged; read the corners there again. Rebuild only the named parts, paint again, compare again.

When `pass` is true, look at the face that way (a box of about 60 pixels): eyes, mouth, rims and signs must all be there. They are too small to change the score, but everyone looks there first. Then stop.

## 8. Hidden sides, skeleton, triangles
1. `look(mode="angles", views=["front", "three_quarter", "right", "back"])`: is it a body or a card with a front? Give bodies depth, let wings sweep back, let the weapon come forward.
2. Back: copy front cloth and signs to the back (`copy_as=`), hips between torso and legs. [ASSUMED], tell the user.
3. `mesh_optimize(objects=[...], seen_px=900)`; the score of section 7 must stay.
4. Skeleton: bind the parts while they are separate, `bind_meshes=[{"mesh_name": "Boot_L", "bind_mode": "RIGID_BONE", "bone": "foot.L"}]`; then join them to a few objects (body, helmet, wings, weapon) with `mesh_transform_and_assemble(join_objects=[...])`. Weights, UVs and the one material stay.

## 9. Traps
| What you see | Cause |
|---|---|
| left half fits, right half does not | turned picture: section 3 |
| looks flat from the side | everything at one depth or 2 cm thick: more `thickness`, `profile="round"`, `tilt` |
| rim of a feather or strap cut off | the side followed the inner line: put the corner on the outer edge, or that side into `straight` |
| "the outline found crosses itself" | two edges closer together than `snap_px`: smaller value, or one more corner |
| a gap in the picture (beside a neck, under an arm) is closed in the model | the picture is turned a little, so the thick back of a round body fills the gap: end the body lower, build what stands beside the gap as plates in front |
| part floats in the turn view | it was only a sliver of a hidden part: carry it on behind the others |
| a plate vanishes in places | a thicker one lies in front of it: another `at` |
