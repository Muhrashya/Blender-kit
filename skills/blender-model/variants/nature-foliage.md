# Variant: nature (trees, plants, grass, rocks, cliffs, terrain, crystals)

Many plants or rocks in one place: model 3-5 different ones here, then `scene_scatter` spreads them.

| Topic | Realistic / film | Low poly, voxel, stylized |
|---|---|---|
| Trunk, branches, vines | `curve_create_tube` from thick to thin (`taper_end=0.2`), bends at every fork; bark with `mesh_sculpt(op="noise")` and a bump material | the same tube with 5-8 sides |
| Leaves | 5-20 leaf or twig cards or small meshes, spread on the branches with `scene_scatter(surface="SM_Branches", objects=["SM_Leaf"], align="normal", tilt_deg=30)` | 3-7 clusters of `icosphere` or `crystal_shard`, each a little turned and scaled |
| Grass | blades of 3-5 faces, 5-20 cm, scattered in patches (mask), never even | small cones or cards, less of them |
| Rocks | `mesh_modifier(recipe="rock")`, then blender-sculpt: flatten 3-5 sides, crease the cracks | `mesh_modifier(recipe="lowpoly_facets")` or cuts with `mesh_bmesh_edit(operation="bisect")` |
| Cliffs, terrain | subdivided plane, `mesh_sculpt(op="draw")` for hills, `op="noise"` for detail, `op="flatten"` for paths | the same with few faces and flat shading |
| Crystals | cluster of `mesh_create_primitive(shape="crystal_shard")` outwards from a rock base; `material_apply_preset(preset="crystal_glow")` | the same |
| Flowers, mushrooms | one petal, `mesh_modifier(recipe="array_ring", count=6)`; caps with `recipe="lathe"` | the same with fewer sides |

| Topic | Rule |
|---|---|
| Never two alike | turn, scale (0.7-1.3) and mix at least 3 variants; copies side by side are seen at once |
| Growth | thick to thin, bottom to top, towards the light; big rocks lie deepest in the ground |
| Origin | bottom centre, 2 cm below the root, so it never floats on uneven ground |
| Budget | leaves cost most: count them before scattering; instances share one mesh |
| Moving in the wind | game: vertex colour or bones; film: `sim_setup(kind="wind")` on cloth-like plants or a slow bend with keys |
