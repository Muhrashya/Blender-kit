# Variant: quadruped / creature

`rig_build_armature(preset="quadruped", bind_meshes=[...])` measures an animal that stands on four legs with the front to -Y (dog, cat, horse, cow) and builds this skeleton without jaw, ears and toes. Birds, dragons with wings, spiders: take the body from it and add the rest as `bones=[...]`; a bird on two legs: own bones.

| Chain | Bones |
|---|---|
| Spine | root -> pelvis -> spine_01 -> spine_02 -> spine_03 -> neck_01 -> neck_02 -> head |
| Jaw | head -> jaw |
| Tail | pelvis -> tail_01 .. tail_N (N by length: one bone per 1.5 x body segment width [START]) |
| Front leg .L/.R | spine_03 -> shoulder -> upperarm -> forearm -> paw (digits per blender-hands claw-paw) |
| Hind leg .L/.R | pelvis -> thigh -> shin -> metatarsus -> paw |
Notes: hind leg has an extra joint (hock) between shin and paw: give it joint loops like a knee. Wings: wing_01, wing_02 (and wing_03) per side from the shoulder blade outwards, parent spine_03; finger bones of a bat wing all start at wing_01; then `anim_pro_motion(motion_type="fly")`. Ears: chains of 2-3 bones. Rings every half bone length. Bone count = sum of chains; report it against engine.md max bones.
