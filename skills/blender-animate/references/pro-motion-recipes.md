# Movement recipes: wings, waves, floating, strikes

Contents: 1 what makes it alive | 2 wings | 3 waves through a chain | 4 floating things | 5 strikes | 6 check

## 1. What makes it alive
1. Nothing starts together: the hand follows the arm, the tip follows the wing, 2-4 frames later.
2. The end of a chain moves more than its root: about a third at the root, a third more than the middle at the tip.
3. Curves, not straight lines: every move starts and ends softly; strikes overshoot a little and settle.
4. Squash and stretch keep the volume: flatter means wider.

## 2. Wings
`anim_pro_motion(armature_name="ARM_Dragon", motion_type="fly", style="hover", frame_end=97)`
Bones: `wing_01.L`, `wing_02.L` ... from the shoulder blade outwards, the same with `.R`, parent `spine_03`; finger bones of a bat wing start at the same bone and move together. Bodies, legs, arms, tail and cape answer by themselves.
| style | For |
|---|---|
| normal, fast | taking off, chasing, small birds, insects |
| slow | big heavy animals, dragons |
| hover | angels, guardians, bosses, idle in the air |
| glide | sailing: wings nearly still |
- The beat fits the size: a small wing beats several times a second, a dragon every two seconds. `frame_end` = how long; whole beats are fitted in, so it loops.
- Travel: make the beat first, then `anim_object_motion(obj_name="ARM_Dragon", motion="path", points=[[0, 0, 3], [6, -8, 6], [14, -10, 5]])`.
- A flock: 3-5 animated birds with different `frame_start`, then copies on their own paths.
- Looks weak: `style="slow"` beats deeper than hover; in films the camera below the animal makes it heavy.

## 3. Waves through a chain (tail, snake, cape, tentacle, fish)
`anim_pro_motion(motion_type="overlapping_wave", amplitude_deg=12, phase_step_rad=0.65)`: every bone does the same wave a little later than the one before it, and wider towards the tip. A fish swims with it too: chain along the spine, `amplitude_deg=8`, plus a path. `phase_step_rad` 0.45 = one long wave, 0.75 = many short ones. The first and last frame are equal.

## 4. Floating things
`anim_pro_motion(motion_type="floating_idle")`: the root goes up and down and tilts a quarter beat later. Things without bones: `anim_object_motion(motion="float")`. Several floating pieces: same length, different `frame_start`.

## 5. Strikes
`anim_pro_motion(motion_type="attack_anticipation")` for a chain; for a body use poses (`combat.md`).
| Part | Share of the time | What happens |
|---|---|---|
| wind-up | 15-20 % | a third of the way in the opposite direction |
| strike | 10-15 % | fast through the hit, slightly too far |
| settle | the rest | back to rest with one small swing |

## 6. Check
`look(mode="frames", target=[...], frame_count=6)`: is the way of the tip a curve? Does nothing tear? Then `audit_run_isolated(audit_type="anim")`. Whole turns (a wheel, a ring) count as a closed loop.
