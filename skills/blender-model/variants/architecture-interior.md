# Variant: architecture and interior (buildings, rooms, roofs, arches, stairs, built-in furniture)

A whole place with light and camera is blender-scene; pieces that snap together are `variants/env-kit.md`; a single chair or table is `variants/prop.md`.

| Topic | Rule |
|---|---|
| Real sizes | door 0.9 x 2.1 m, storey 2.7-3.5 m, outside wall 0.25-0.40 m, inside wall 0.10-0.15 m, window sill 0.9 m, stair step 0.17 high x 0.28 deep, table 0.75 m, seat 0.45 m, kitchen top 0.90 m |
| With a picture | FRONT facade first (blender-ref), one storey or one door as the ruler |
| Walls and openings | wall footprint, then `mesh_bmesh_edit(operation="extrude")`; doors and windows as real openings: `mesh_modifier(mod_type="BOOLEAN")`, then clean the faces (blender-topology-fix) |
| Windows | the glass sits 5-15 cm inside the wall, with a frame and a sill; flat windows are what makes a building look like a toy |
| Arches, columns, domes | `mesh_create_primitive(shape="arch")`; `mesh_bmesh_edit(operation="spin_lathe")` for columns, balusters and domes |
| Stairs, fences, roof tiles, bricks | one unit, then `mesh_modifier(recipe="array_line")`; repeated parts with small changes: `scene_scatter` |
| Roof | it needs thickness (0.1-0.3 m) and hangs over the wall (0.3-0.6 m) |
| Interior for a camera | three walls and a ceiling that can be hidden; a room of 3 x 4 m needs a 24-28 mm lens |
| Life | base boards, door handles, switches, curtains, a little clutter: they give the scale |
| Hidden faces | delete what lies on the ground or between joined beams; keep walls closed when light falls through windows |
