# Variant: vehicles (cars, bikes, aircraft, boats, spaceships, tanks, mechs)

With a reference picture or a named real model, run blender-ref first: it measures the views and builds a blockout that already matches the outlines. This file covers what comes after, and the sizes to start from when there is no reference.

| Vehicle | Length m | Sign of life |
|---|---|---|
| Bicycle / motorbike | 1.7 / 2.1 | spokes, chain, cables; frame from `curve_create_tube` |
| Bus / truck | 12 / 6-16 | flat sides, many windows as inset faces |
| Rowing boat / yacht / ship | 4 / 12-20 / 50+ | hull = loft of cross-sections; water line; `sim_setup(kind="ocean")` for the sea |
| Small plane / airliner / fighter | 8 / 40 / 15 | body = loft, wings from `mesh_create_primitive(shape="blade_foil")` with a thick front edge |
| Helicopter / drone | 12 / 0.3 | rotor as its own object; `anim_object_motion(motion="spin")` |
| Tank / excavator | 7 / 9 | tracks: one link, array along a curve |
| Spaceship / mech | free | big shapes first, then panels; one clear front |
| Train / tram | 20 per car | one car, then repeat |

## Car proportions [RECALLED], for when nothing better exists
A named model always uses its spec sheet [DOC]. Ratios are of overall length L.

| Body | Length m | Height m | Wheelbase | Ground clearance m |
|---|---|---|---|---|
| Hatchback | 4.0-4.4 | 1.42-1.52 | 0.61-0.64 L | 0.13-0.16 |
| Sedan | 4.6-4.9 | 1.40-1.48 | 0.58-0.61 L | 0.13-0.16 |
| Sports coupe | 4.3-4.6 | 1.15-1.30 | 0.55-0.60 L | 0.10-0.13 |
| SUV | 4.4-4.9 | 1.65-1.80 | 0.58-0.61 L | 0.18-0.22 |
| Pickup | 5.3-5.9 | 1.80-1.95 | 0.62-0.66 L | 0.22-0.27 |

Wheel diameter from the tyre code: `rim_in * 25.4 + 2 * width_mm * aspect / 100` mm. Track is about width minus one tyre width; the arch radius is about 1.1 x the tyre radius.

## Part order
1. Body: silhouette blockout (`mesh_from_silhouettes`), gated with `render_mask_compare`.
2. Wheels and arches: from the SIDE landmarks; arches as cutouts so the body keeps the gap.
3. Smooth body when the theme needs it: `mesh_loft_sections` over the arch-free blockout (`fill_cutouts=True`), arches cut back live.
4. Glass: inset the window faces, push them in 1-2 cm; separate material.
5. Lights, grille, bumpers: inset + shallow extrude, or separate parts placed from the FRONT view.
6. Mirrors, handles, wipers, antenna: separate small parts; mirrors are often missing from width specs.
7. Panel gaps (film or close-up only): two close loops, the faces between pushed in 3-5 mm.

## Game vs film
| Topic | game_realtime | film_cinematic / dual_cage |
|---|---|---|
| Body | blockout or low-res mesh; triangulated by `mesh_compile_target` | lofted all-quad cage with live SubD, holding loops on panel edges |
| Wheels | 12-24 sides; rims as a texture or simple inset | 32-64 sides; modeled rims and tread |
| Panel gaps | normal map or texture lines | real geometry (two loops pushed in) |
| Budget | per role in config.md; mobile column for phones | quad budget from config.md |

## Rules
| Topic | Rule |
|---|---|
| Chassis / hull | Without a reference: block out one half with `mesh_modifier(recipe="mirror_x")`; `mesh_bmesh_edit(operation="extrude")` and `operation="bevel"` for fenders, cockpit and spoilers |
| Wheels / thrusters / nozzles | `mesh_bmesh_edit(operation="spin_lathe")` or `mesh_create_primitive(shape="cylinder")` + `operation="inset"` for rims and hubcaps |
| Windows / panels | `mesh_bmesh_edit(operation="inset")` + shallow `extrude` inwards (`along_normal=-0.02`) for windshields and doors |
| Separate articulated parts | Wheels, steering, doors, propellers, wings and turrets are separate objects or bone groups with pivots at their axle |
| Origin & forward axis | Origin at bottom-centre between the wheels (`Z = 0` on the ground); the kit models with the front at -Y; the export forward axis comes from `docs/blender/engine.md` |
| Driving in a shot | `anim_object_motion(motion="path", face_travel=true)` on the body; wheels turn distance / radius |
| Pipes / exhausts / roll cages | `curve_create_tube` with `resolution_u=8` |
| AI meshes | Only when the user asked for Tripo or Meshy; then the AI cleanup path in SKILL.md step 7 |
