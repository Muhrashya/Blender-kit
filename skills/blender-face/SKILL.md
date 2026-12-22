---
name: blender-face
description: "Use when a face in Blender must act - expressions, talking, lip sync to written words, blinking, smiling - or when building face shape keys (blendshapes, visemes) on a character, creature or object with a face. Triggers: facial expression, lip sync, blendshape, shape key, viseme, blink, talk, smile, ekspresi wajah, bicara, senyum, kedip."
---
# Face (shapes, expressions, speech)

## Requires
A head mesh with an open or cut mouth and eyelids (loops around both: `references/face-shapes.md` section 1), front facing -Y. Its final vertex count: shape keys are lost when the topology changes later.

## Inputs
Character | what it feels or says, and when (frames) | theme | recording of the voice, if the user has one (its start and end times).

## Steps
1. WHAT IS THERE: `anim_face(action="list", obj_name="SM_Head")`. Shapes with common names (ARKit, VRM, visemes) are found and used. Enough of them: go to step 4.
2. LANDMARKS: take a front and a side picture, read world positions of the mouth corners and eye centres (`get_object_info`, empties, or vertex positions): `anim_face(action="shapes", obj_name="SM_Head", landmarks={"mouth_left": [0.026, -0.088, 1.548], "mouth_right": [-0.026, -0.088, 1.548], "eye_left": [0.031, -0.083, 1.618], "eye_right": [-0.031, -0.083, 1.618], "eye_radius": 0.0125})`. Left is the character's left (+X). `warning` names shapes that move too few vertices: add loops there first.
3. CHECK EVERY SHAPE at full strength from the front: jaw_open, smile, blink first. Repair with `mesh_sculpt` on that shape key, or give better landmarks and build again.
4. EXPRESSIONS: `anim_face(action="expression", obj_name="SM_Head", expression="surprised", frame=48, ease_frames=6)`. happy, sad, angry, surprised, scared, disgusted, suspicious, neutral. The new one fades in while the old one fades out. `strength` 0.4-0.7 for quiet acting, over 1 for cartoon.
5. SPEECH: `anim_face(action="lip_sync", obj_name="SM_Head", text="Hello, my name is Bop.", frames=[60, 108])`. One call per sentence. It keys the mouth only and makes no sound; with a recording use its times for `frames`. `openness` 0.6 whisper, 1.3 shout.
6. BLINKS: `anim_face(action="blink", obj_name="SM_Head", frames=[1, 240])`. Faces made of separate eye objects: `eye_objects=["SM_Eye_L", "SM_Eye_R"]`.
7. THE REST OF THE HEAD: a face alone looks like a mask. Small head nods on stressed words, eyes move before the head, brows on questions (blender-animate).
8. LOOK: `look(mode="frames", camera="CAM_Shot02", frames=[48, 60, 66, 72, 78, 84])` in the shot's own size.

## Hard rules
| Rule | Detail |
|---|---|
| Shapes last | after the final topology and UVs; before that, keep a copy without keys |
| m, b, p close the lips | the one thing everybody sees; check these frames |
| Emotion first | the expression changes 4-8 frames before the words |
| Never perfectly even | smile_L and smile_R differ by 0.05-0.15 |
| Blink on a reason | on a head turn or a new thought; none in a tense stare |
| No sound | say that the voice must be recorded elsewhere |

## Done when
Every shape was looked at; the mouth closes on m, b, p; expressions read without the body at the shot's size; blinks present; action named AN_<object>_face.

## On fail
| Failure | Action |
|---|---|
| Mouth does not open | lips are one closed surface: cut a mouth slit and add an inside (face-shapes.md section 1) |
| Lids do not meet | eye_radius too small, or no lid geometry: add an upper and a lower lid loop |
| Whole head moves | landmark is on the wrong side or in the wrong unit (world metres) |
| Speech looks nervous | fewer words per second, `openness=0.7` |
| Shapes gone after export | modifiers were applied on export; keep them off for meshes with shape keys (blender-export) |

## Next
blender-animate (body), blender-camera, or blender-export (shape keys as morph targets).
