# Variant: creature (animals, monsters)

| Topic | Rule |
|---|---|
| Skeleton first | decide spine, limbs, tail, jaw, wings; loops go where those bones bend |
| Symmetry | mirror one half; center line on x = 0 |
| Limbs | same joint-loop rules as characters (deformation-zones.md Mid or Hero) |
| Head | loops around eyes and mouth; jaw hinge region quads only |
| Tail / tentacles | tube rings every segment of bone length / 2; ring vertex count constant |
| Digits (claws, paws) | blender-hands variants/claw-paw.md |
| Wings | an arm and its feathers: base and every feather a plate, `mesh_from_outline(profile="ridge", both_sides=true, mirror=true)`; bat or dragon: 3-4 `curve_create_tube` fingers with thin plates between them; bones wing_01, wing_02 (blender-rig) |
| Body | without a picture: rings along the spine, `curve_create_tube(points=[...], sizes=[...])`, then blender-sculpt; with a picture: blender-ref SIDE view, body as a loft, every leg by itself; muscles and folds in blender-sculpt |
| Fur, feathers, scales | fur: `hair_groom(style="fur")`; feathers: a few modeled ones + `scene_scatter`; scales: normal map or bump |
| Sculpt source | if a sculpt exists: blender-retopo |
| Pitfalls | unequal ring counts along tubes, poles in the neck/shoulder, ngon in the mouth |
