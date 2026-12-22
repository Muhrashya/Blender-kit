# Variant: prop (everyday things, furniture, tools, food, loot, toys, signs)

| Topic | Rule |
|---|---|
| Start | real size first: mug 9 cm, chair seat 0.45 m, table 0.75 m, book 15 x 21 cm, apple 8 cm; then one primitive per rigid part |
| With a picture | blender-ref; its table of shapes says which way to build |
| Round things | `mesh_modifier(recipe="lathe")` from half a profile, or `mesh_from_silhouettes(method="revolve")`; `wall_m` makes cups and bowls hollow |
| Furniture | legs, frame, seat, cushions as parts; wood 2-4 cm thick, cushions `box` with a round bevel, then `mesh_sculpt` for the dents |
| Food | blender-sculpt after the block-out: nothing is perfectly round or flat; material with subsurface for bread, fruit, meat |
| Cloth things | bag, towel, flag: `sim_setup(kind="cloth")`, then apply |
| Signs, letters | outline from the picture (`polygon_px`), 2-10 mm thick |
| Origin | bottom centre on the floor plane; a hand-held thing at its grip; a door or lid at its hinge |
| Symmetry | `mesh_modifier(recipe="mirror_x")` for one half; centre vertices exactly on x = 0; real things get one or two uneven details after it |
| Edges | only where the outline curves; but no edge of a real thing is perfectly sharp: small bevel |
| Hidden faces | game: delete the bottom, backs against walls, faces inside joined parts; film: only what no camera sees |
| Small detail | screws, stitches, engraving: normal map or texture; real geometry in close-ups |
| Quick tri estimate | box = 12 tris, 8-sided cylinder (capped) = 28, 12-sided = 44, 16-sided = 60 |
