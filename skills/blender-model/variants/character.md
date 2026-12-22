# Variant: character (humanoid)

| Topic | Rule |
|---|---|
| Pose | A-pose (arms about 40-45 degrees down) unless engine.md or the user wants a T-pose; knees and elbows slightly bent (5-10 degrees) to fix bend direction |
| Block out | rings, one at every joint: `curve_create_tube(points=[...], sizes=[[width, depth], ...], sides=8)` for torso (5-6 rings), head (6-7), arms and legs (3-5); a plain stand-in is `shape="figure"` |
| Armour, gear, badges | plates in front of the body: `mesh_from_outline` (variants/weapons-armor.md) |
| Symmetry | model one half, mirror; keep the center line vertices on x = 0 |
| Parts | head, torso, arms, hands, legs, feet; hands via blender-hands |
| Clothes | separate objects only if the engine/brief needs swapping; otherwise merge after weights |
| Proportion source | ref-analysis section 2 ratios; no picture: heads tall by style (adult 7.5, hero 8, cartoon 3-4, chibi 2-2.5) [START] |
| Budget split [START] | head 20-25 percent, torso 25, arms 15-20, hands 10-15, legs 20-25 |
| Hidden surfaces | delete inside mouth/eyes (unless needed), under clothing when clothing is separate |
| Pitfalls | no loops at joints (fix later is costly), pole at shoulder/elbow, fingers merged |
| Hair | blender-hair after the head has its final shape; leave the scalp as normal faces |
| Face that moves | mouth and eye loops, separate eyeballs, then blender-face |
| Film or close-up | block out here, forms in blender-sculpt, clean mesh in blender-retopo |
| Next | hands -> topology (deformation-zones.md) -> uv-bake -> material -> rig -> face, hair |
