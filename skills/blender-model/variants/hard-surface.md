# Variant: hard surface (machines, robots, electronics, gadgets, sci-fi panels, appliances)

Vehicles have their own file (`variants/vehicles.md`), weapons and armor too (`variants/weapons-armor.md`).

| Topic | Rule |
|---|---|
| Method | `mesh_create_primitive` parts + `mesh_bmesh_edit` (inset, extrude, bevel) + `mesh_modifier(recipe="hard_surface")`; booleans are fine while blocking out |
| After a boolean | `audit_run_isolated(audit_type="topology")`: ngons and inside faces go to blender-topology-fix |
| Edges | nothing real is perfectly sharp: a bevel of 0.5-2 % of the part size catches the light. Game: 1 segment + weighted normals; film: holding loops + SubD |
| Corner radius | read it from the picture first; phones, tools and appliances are recognised by it |
| Panels and gaps | film or close-up: two loops with the faces between pushed in; game or far away: texture lines or a normal map |
| Repeated parts | one screw, key or fin modeled, then `mesh_modifier(recipe="array_line")` or `recipe="array_ring"` |
| Cables, hoses | `curve_create_tube`; let them sag, never straight |
| Parts that move | separate objects with the origin on the hinge or axle |
| Screens, lamps | own material slot with emission, set in by 1-2 mm |
| Round parts | sides by size on screen: far 6-8, mid 8-12, hero 16-24, film 32-64 |
| Pitfalls | tiny bevel triangles, shading streaks from ngons, bent quads after a boolean, all edges bevelled the same |
| Quick tri estimate | bevelled box (1 segment, 12 edges) = 44 tris |
