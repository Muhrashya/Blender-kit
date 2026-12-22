# Variant: weapons and armor (swords, axes, bows, firearms, shields, helmets, armor)

| Topic | Rule |
|---|---|
| With a picture | SIDE view first (blender-ref); thickness from FRONT or 3-8 mm for blades |
| Real sizes | sword 0.9-1.1 m, two-handed 1.3-1.6 m, dagger 0.3 m, bow 1.2-1.8 m, pistol 0.2 m, rifle 0.9 m, round shield 0.6-0.9 m; grip 28-35 mm thick, 10 cm per hand |
| Blade | its outline: `mesh_from_outline(profile="ridge", both_sides=true)`; plain ones `mesh_create_primitive(shape="blade_foil")`, or `box` + `mesh_bmesh_edit(operation="taper_twist")`; keep a crisp centre ridge and a separate edge line |
| Bevels | `mesh_bmesh_edit(operation="bevel", selector="sharp")` or `mesh_modifier(recipe="hard_surface")` on guard and pommel |
| Grip, wrap, string | `curve_create_tube` or a cylinder with 8-12 sides; pommel and barrel with `mesh_bmesh_edit(operation="spin_lathe")` |
| Armor plates, emblems, shield | `mesh_from_outline(points=[...], rim=0.02, wrap_radius=0.2, mirror=true)`: frame in its own material, bent round the body; plates overlap by 1-3 cm and leave 1-2 cm to the body |
| Helmet, boots, gauntlets, shoulder pads | rings: `curve_create_tube(points=[...], sizes=[[w, d], ...], sides=8)`; a shoulder pad: 4 sides, `turn_deg=45`; visor, brow and cheeks as plates in front |
| Whole suit from a picture | blender-ref `references/figure-from-picture.md` |
| Moving parts | trigger, bolt, magazine, visor, bow limbs: separate objects or bones on their real pivot |
| Shine and effects | `surface_add_gleam_effect(mode="shader_sweep")` along the edge, `mode="starburst_mesh"` at the tip |
| Origin | centre of the grip, where the hand holds it; blade or barrel along one clean axis |
