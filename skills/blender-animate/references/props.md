# Prop animations [START]

Ready-made: `anim_object_motion` (motion in brackets). Values for hand-made keys:
| Clip | Frames (30 fps) | Notes |
|---|---|---|
| Door, chest, laptop, book (`hinge`) | 15-30 | `pivot` on the hinge; ease in and out; overshoot 2-3 degrees then settle |
| Lever / button press | 6-12 | return clip separate |
| Floating thing (`float`, `spin`) | 60-90 | sine up/down, slow rotation, closed loop |
| Wheel, propeller, fan (`spin`) | by speed | wheel: turns = distance / (2 x pi x radius); fast rotors: a blurred disc instead of blades |
| Clock pendulum, sign, lamp (`swing`) | 24-72 | longer = slower: about 2 s for 1 m |
| Logo or product appears (`pop_in`) | 10-18 | overshoot 8-15 %, then still |
| Car, bird, ball on a track (`path`) | distance / speed | a car leans out of a curve, a bird into it |
| Break (pieces) | see blender-vfx-sim | baked to keys |
Rule: each clip starts and ends in a named rest state recorded in state.md.
