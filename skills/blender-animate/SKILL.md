---
name: blender-animate
description: "Use when anything in Blender must move by keys - characters and creatures with a rig (idle, walk, run, fly, wave, attack, acting), or any object without one (spin, float, bounce, squash and stretch, shake, swing, doors and lids, orbit, pop-in, driving or flying along a path) - for a film shot, a loop or an exported clip. Triggers: animate, animation, walk cycle, loop, gerak, animasi, jalan."
---
# Animate (objects, bodies, creatures)

## Requires
Bodies: a rigged asset with state.md rig = PASS. Objects: nothing. Scene fps set first: the film's fps (24), or engine.md Animation rows when the clip leaves Blender. `docs/blender/theme.md` row Animation timing (smooth, snappy, on twos, stepped).

## Inputs
Who or what | what it does and WHY | film shot (frames from the shot list) or clip (name, loop or once) | travels or stays in place.

## Steps
1. WHICH TOOL?
   | What moves | Use |
   |---|---|
   | an object, a door, a wheel, a logo | step 3 `anim_object_motion` |
   | wings: bird, dragon, angel, bat, butterfly | step 4 `motion_type="fly"` |
   | tail, cape, snake, fish, tentacle, floating thing with bones | step 4 `anim_pro_motion` waves |
   | a body on two or four legs that walks, runs, sits, jumps, waves, takes a cup | step 5 `anim_pro_motion` for bodies |
   | a face | blender-face |
   | cloth, falling, breaking, water | blender-vfx-sim |
2. PLAN on paper first: what is the one movement the viewer must read, on which frame does it happen, what holds still. Write the frames into the shot list or the clip table of state.md.
3. OBJECTS: `anim_object_motion(obj_name="SM_Door", motion="hinge", frame_start=1, frame_end=36, pivot=[0.45, 0, 0], amount=95)`. Motions: spin, turntable, bob, float, bounce, squash_stretch, pulse, shake, swing, hinge, orbit, wobble, pop_in, and `path`: `anim_object_motion(obj_name="SM_Bus", motion="path", points=[[0, 0, 0], [6, 0, 0], [10, 4, 0]], frame_end=96)` drives along a smooth curve, front first. The theme sets the timing (realistic smooth, cartoon snappy with overshoot, anime on twos, comic held poses, voxel and pixel stepped); `timing=` overrides it. Motions on different channels stack (spin + bob).
4. WINGS, CHAINS, STRIKES: `anim_pro_motion(armature_name="ARM_Dragon", motion_type="fly", style="hover", frame_end=97)` beats wings (style normal, fast, slow, hover, glide) and lets body, legs, tail and cape answer; travel afterwards with step 3 `path` on the skeleton. `anim_pro_motion(motion_type="overlapping_wave")` or `motion_type="floating_idle"`: every bone follows the one before it a little later; `motion_type="attack_anticipation"`: wind-up, strike with overshoot, settle. Details: `references/pro-motion-recipes.md`.
5. BODIES (`references/cycles.md` for walk and run, `references/acting.md` for people who do something, `references/combat.md` for fights, `references/props.md` for things in hands):
   1. Walks: `anim_pro_motion(armature_name="ARM_Hero", motion_type="walk", style="tired", to=[0, -6, 0])` really goes there, face forward, feet planted; `frame_end` = the frame of arrival. Without `to`: a loop on the spot. Also run, sneak, idle, jump, sit, wave.
   2. Everything else in words: `motion_type="poses", poses=[{"frame": 1}, {"frame": 20, "look_at": "SM_Cup"}, {"frame": 34, "hand_R": "SM_Cup", "lean": 15, "hold": 6}, {"frame": 58, "hand_R": "chest", "lean": 0}]`. Hands and feet reach exact points; what a pose does not name stays as it was.
   3. Look at each key pose: readable as a black shape? Then timing: anticipation, hold, settle (acting.md).
   4. Then the face (blender-face), fingers, breathing. One clip = one action; two parts of a shot = two clips on the timeline or one longer `poses` list.
6. LOOPS: first and last pose identical; loop clip names end with `_loop`. In a film nothing loops visibly: change one thing each time.
7. NAMES: actions `AN_<Asset>_<Clip>`, `use_fake_user = True`. Clips that leave Blender: one action per clip, root in place unless root motion is wanted.
8. LOOK: `look(mode="frames", target=[...], frame_count=6)`; in a film through the camera: `look(mode="shots", frame_count=3)`. Then `audit_run_isolated(audit_type="anim")` (`docs/blender/scripts/audit_anim.py`).

## Hard rules
| Rule | Detail |
|---|---|
| Fps first | never key at one fps and deliver at another |
| One thing at a time | the viewer reads one movement; everything else is quieter |
| Before and after | important movements have a small opposite move before (4-8 frames) and a settling after |
| Nothing moves in line | not all bones on the same frame, no linear keys on living things |
| Weight | heavy = slow start, slow stop; light = quick, more overshoot |
| Loops close | `loop_closed = true` in the audit |
| Evidence | seconds are computed from frames and fps |

## Done when
The movement is readable in the frame strip without words; the audit passes; loops close; feet and hands do not slide or cut through things.

## On fail
| Failure | Action |
|---|---|
| Stiff, robotic | shift the keys of arms, head and spine by 2-4 frames; ease; more anticipation |
| Floaty, no weight | shorter time in the air, faster down than up, hips drop on contact |
| Loop pops | copy the first key to the last frame for all open channels |
| Mesh breaks in a pose | blender-rig test poses, blender-diagnose |
| Feet slide | use `to=` instead of moving the object; own keys: stride x steps = distance |
| Body tool finds no legs | bone names: blender-rig hard rules, or rig again with a preset |
| Clip missing in the file | blender-export, notes of the exporter |

## Next
Film: blender-camera, blender-render. Clip for a file: blender-qa -> blender-export.
