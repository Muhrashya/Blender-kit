---
name: blender-rig
description: "Use when a character, creature, robot or any thing with joints must bend or be posed in Blender - bones, hierarchy, IK, constraints, skin weights, weight limits, test poses, control bones - for film animation or an exported skeleton. Triggers: rig, bones, armature, skeleton, weights, IK, tulang."
---
# Rig (skeleton, weights, controls)

## Requires
A finished mesh, scale applied, front to -Y, arms a little away from the body, legs apart. Topology with loops at the joints (blender-topology) when it is seen close. Hands done (characters). `docs/blender/theme.md` row Rig and hands. `docs/blender/engine.md` Rig rows only when the skeleton leaves Blender.

## Inputs
Kind -> read ONE file from `variants/`: humanoid.md, quadruped.md, mech-prop.md | what it will do (walks only, acts in close-ups, is exported) | `target_mode` (weight limit 4 for real-time files, 8 for film).

## Steps
1. KIND:
   | Figure | Way |
   |---|---|
   | person, avatar, robot with two legs | `rig_build_armature(armature_name="ARM_Hero", preset="humanoid", bind_meshes=["SM_Hero"])` |
   | dog, horse, cat, dragon on four legs | the same with `preset="quadruped"` |
   | wings on any of them (angel, dragon, bird) | add `bones=[...]`: wing_01.L from the shoulder blade to the wrist, wing_02.L to the tip, parent spine_03, the same with .R; then `motion_type="fly"` |
   | armour, robot, doll built from separate parts | `bones=[...]` or a preset, every part with its own bone: `bind_mode="RIGID_BONE"`, bind first, join afterwards |
   | snake, tail, tentacle, cape | `bones=[...]`: a chain along the middle line, one bone per 1.5 x thickness |
   | machine, door, toy with hard parts | `bones=[...]` with the head on the hinge, `bind_mode="RIGID_BONE"` per part |
   | only slides, turns, bounces | no rig: `anim_object_motion` |
2. PRESET: it measures the mesh (crotch, knees, shoulders, elbows, neck) at any size and style and reports `measured` and `assumed`. Several meshes (body, clothes, shoes, the parts of a robot): name them all. Skin, cloth and one-piece bodies bend softly; closed pieces that sit on one bone (a robot's forearm, a helmet, a button) stay stiff by themselves and are listed in `stiff_parts`. Every bound mesh becomes a child of the skeleton, so moving the skeleton moves the figure.
3. LOOK: `look(mode="angles", views=["front", "right"], shading="xray")`: every joint in the middle of its limb? Move single ones with a second call: `bones=[{"name": "forearm.L", "head": [...], "tail": [...]}]` together with the preset.
4. RIGID THINGS that are not where you want them (sword, eyes, a robot's trunk that must not bend): `bind_meshes=[{"mesh_name": "SM_Sword", "bind_mode": "RIGID_BONE", "bone": "hand.R"}]`.
5. FINGERS: bones per `variants/humanoid.md`, weights per `docs/blender/reference/hand-topology.md` section 8.
6. CONTROLS (only for hand animation by a person, or special cases): `constraints=[{"bone": "calf.L", "type": "IK", ...}]`; poses and walks from `anim_pro_motion` need no IK: it solves feet and hands itself.
7. TEST POSES: `anim_pro_motion(motion_type="poses", poses=[...])` with arms up, deep crouch, twist; `look(mode="frames")`. Details: `references/weights.md` section 4.
8. AUDIT: `audit_run_isolated(audit_type="rig", armature_name="ARM_Hero", target_mode=...)` (`docs/blender/scripts/audit_rig.py`), `docs/blender/scripts/audit_naming.py`.

## Hard rules
| Rule | Detail |
|---|---|
| One root bone | and a single armature object `ARM_<Asset>` |
| Names | pelvis, spine_01.., neck, head, clavicle, upperarm, forearm, hand, thigh, calf, foot, toe with `.L` / `.R`; other programs' usual names are understood too; engine.md rules first when it is exported |
| Rest pose | the pose the mesh was modeled in; never bind in a posed state |
| Weights | sum 1, no vertex without weight, <= 4 influences for real-time files, <= 8 for film |
| Scale | armature scale 1, rotation applied |
| Before hair and faces | bind first, then blender-hair and blender-face |

## Done when
The rig audit passes; the test poses show no tears, no collapsed joints, no part that follows the wrong bone; `state.md` updated.

## On fail
| Failure | Action |
|---|---|
| Preset puts joints wrong | figure not facing -Y, legs or arms touching, a robe: fix the pose of the mesh or give those bones yourself |
| A part follows the wrong bone | bind it alone with `bind_mode="RIGID_BONE"`, or edit the vertex group |
| Joint collapses or pinches | blender-diagnose table D -> joint loops (blender-topology-fix) |
| Clothes cut through the body | bind both to the same skeleton; delete the hidden skin; else cloth in blender-vfx-sim |
| Forearm twists like a candy wrapper | twist bones (`variants/humanoid.md` section 3) |

## Next
blender-animate; then blender-qa.
