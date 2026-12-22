# Examples: how the skills link

Contents: 1 object from a picture | 2 film | 3 character with a side question | 4 scene | 5 one effect, two themes | 6 repair a mesh | 7 flexible run with a waiver

Numbers are illustrative.

## 1. An object from a picture
`/blender match "Chair" ref=front.png,side.png theme=realistic`
| Step | Skill | Report highlights |
|---|---|---|
| 1 | blender-ref | FRONT and SIDE measured, seat height 0.45 m [ASSUMED], gaps between the slats kept, blockout IoU SIDE 0.97, FRONT 0.96 [MEASURED], pictures shown |
| 2 | blender-model (variants/prop.md) | legs, seat, slats as parts with real thickness and small bevels; `look` next to the reference |
| 3 | blender-material | wood_warm with wear 0.3; seat leather; rendered close view |
| 4 | blender-qa | SHIP: outline, colours and the three details of the picture are there |
| 5 | blender-render | turntable MP4; or blender-export: `bake_maps(apply=true)`, GLB |

## 2. A film
`/blender film "Robot in the rain" seconds=6 theme=realistic`
| Step | Skill | What the user sees |
|---|---|---|
| 1 | blender-film | two beats, shot list with two shots |
| 2 | blender-scene, blender-camera | storyboard: grey boxes through the real cameras. The user says "closer in the second shot" |
| 3 | blender-model, blender-material, blender-rig | the robot, only as detailed as the closest shot needs |
| 4 | blender-light, blender-vfx-sim | night light, fog, rain |
| 5 | blender-animate | `anim_pro_motion(motion_type="poses")`: it lifts its head when the lamp comes on |
| 6 | blender-qa, blender-render | scene audit, preview of both shots, then final frames in the background |
| 7 | blender-film | `render_output(action="edit")`: title, two shots, fade out, one MP4 |

## 3. A character and a question in between
`/blender char "Knight" rig anim=idle,walk theme=stylized`
State: current_stage = blender-rig. The user asks: "kenapa siku karakter gepeng saat ditekuk?"
| Step | What happens |
|---|---|
| 1 | router prints `INTENT: diagnose / concept -> blender-diagnose`, pushes `blender-rig` to paused |
| 2 | symptoms table D "Pinching or flattening at elbow/knee"; audit_topology.py with ARMATURE set: poles_near_joints = [412, 977] [MEASURED] |
| 3 | route: blender-topology-fix: checkpoint, poles moved, elbow loop added, checked again: poles_near_joints = [] |
| 4 | router marks uv-bake, material, hands, rig, animate, qa, export STALE |
| 5 | `BACK TO: blender-rig` (weights checked again, 3 elbow poses) |
A message like "resep nasi goreng?" is answered normally; state.md is untouched.

## 4. A scene
`bikin pemandangan desa di pagi hari, gaya anime`
| Step | Skill | Result |
|---|---|---|
| 1 | blender-scene | plan from above, houses as boxes at real size, people as 1.75 m stand-ins |
| 2 | blender-model | three houses, two trees, a well; used again with small changes |
| 3 | blender-scene | `scene_scatter`: grass, flowers, fence posts away from the path |
| 4 | blender-material | `look_apply_theme(theme="anime")` for everything |
| 5 | blender-light, blender-camera | morning light, mist, one wide shot |
| 6 | blender-render | 1920 x 1080 still |

## 5. One effect, two themes
`/blender fx "Explosion" fx=lowpoly` and `/blender fx "Explosion" fx=realistic`
| Item | lowpoly | realistic |
|---|---|---|
| Recipe | cookbook "Small explosion", column Simple shapes | same row, column Realistic |
| Layers | star flash, orange cutout blobs, gray puffs | flash, fire, ring, pieces, smoke, a lamp, camera shake |
| Way | vfx -> vfx-mesh | vfx -> vfx-sim (realistic-path.md) |
| For a file | mesh with keys, or a sheet of 8 frames | sheet of 32-64 frames |
Both: peak at 15-45 percent of the life, last frame at most 10 percent of the peak energy.

## 6. Repair a mesh
`/blender fix`
| Step | Skill | Result |
|---|---|---|
| 1 | blender-topology-fix | before: ngons 41, triangles near joints 63, thin quads 18; defect rate 11.4 percent -> local patch |
| 2 | blender-topology-fix | after: ngons 0, joints clean, outline unchanged |
| 3 | blender-topology, blender-qa | audits pass; SHIP |

## 7. Flexible run with a waiver
`/blender prop "Barrel" theme=voxel rigor=flex`
| Step | What happens |
|---|---|
| 1 | no reference: ref skipped [ASSUMED]; first version with pictures |
| 2 | quick path runs model -> topology -> uv-bake (palette) + material in one report; all PASS |
| 3 | the user says "waive the naming check, this is a prototype" |
| 4 | state.md waivers: naming (reason: prototype); QA verdict SHIP with accepted risk listed; export checks that the file exists (never waivable) |
