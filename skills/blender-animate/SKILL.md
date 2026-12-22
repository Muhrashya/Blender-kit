---
name: blender-animate
description: "Use when animating anything in Blender - rigged clips (overlapping wave, floating idle, walk, run, attack with anticipation) or any object without a rig (spin, bob, float, bounce, squash and stretch, pulse, shake, swing, hinged lids and doors, orbit, pop-in) with the theme's timing (smooth, snappy, on twos, stepped, held); loops, root motion, frame ranges, NLA, frame-strip checks."
---
# Animate (pro game clips with overlapping motion & easing)

## Requires
Character clips: a rigged asset with state.md rig = PASS. Object motion: any object, no rig. engine.md Animation rows (fps, clip source, loop flag, root motion, clip naming) when the clip leaves Blender. Clip list from the brief. `docs/blender/theme.md` row Animation timing (smooth, snappy, on twos, stepped).

## Inputs
Clips: name, type (loop / one-shot), motion recipe (`overlapping_wave` | `floating_idle` | `attack_anticipation` | `locomotion`), duration or frame count, root motion yes/no.

## Steps
1. DECISIONS (`Q1: Motion Recipe — Pro Overlapping Wave / Floating Idle / Attack Anticipation`, `Q2: Frame Count & FPS`, `Q3: Combine with Gleam Sweep Pulse?`): decide per `ask_mode` in config.md (default `when_needed`: take the `(Recommended)` option, label it [ASSUMED], and ask at most one question, only when no safe default exists).
2. FPS: set scene fps from engine.md (UNVERIFIED -> ask in `Q2`; label [USER]). Never key at one fps and export at another.
3. CLIP LIST: write the table into state.md Decisions (name, frames, loop, root motion, recipe).
4. OBJECT MOTION (props, items, pickups, doors, lids, wheels, platforms, any object): `anim_object_motion(obj_name, motion, frame_start, frame_end, theme=<theme>)`. Motions: `spin`, `turntable`, `bob`, `float`, `bounce`, `squash_stretch`, `pulse`, `shake`, `swing`, `hinge` (lid or door: `pivot` = the hinge point, `axis`), `orbit`, `wobble`, `pop_in`. The theme sets the timing (realistic smooth, stylized and cartoon snappy with overshoot, anime on twos, comic held poses, voxel and pixel stepped at about 10 fps); `timing=` overrides it. Motions on different channels stack (`spin` + `bob`).
5. PRO MOTION GENERATION (rigs): read `references/pro-motion-recipes.md`, `references/cycles.md`, `references/combat.md`, `references/props.md`:
   - For serpentine, multi-segment, tail, cape, or floating crystal rigs: call MCP tool `anim_pro_motion` (script mode: `kit_pro_motion` in `docs/blender/scripts/blender_kit_ops.py`; `motion_type="overlapping_wave"` or `"floating_idle"`, `set_scene_range=False` in swarm mode) so child bones follow parent bones with smooth phase-offset sine waves ($\Delta\phi = 0.45\text{–}0.75\text{ rad}$) and root-to-tip amplitude progression.
   - For attacks and interactions: call `anim_pro_motion(motion_type="attack_anticipation")` to key 3-phase poses (anticipation wind-up -> strike with `+8%` overshoot -> damped settle) using `BEZIER` `AUTO_CLAMPED` F-curves.
6. LOOPS: first and last pose identical (`loop_closed = True`); loop clip names end with `_loop` (config.md).
7. ROOT MOTION & NAMING: keep root fixed for in-place clips; name actions `AN_<Asset>_<Clip>` (+ `_loop`); set `use_fake_user = True`.
8. VISUAL FRAME-STRIP CHECK: call `look(mode="frames", target=[armature], frame_count=6, shading="material")` to visually verify smooth arcs, overlapping follow-through, and zero mesh tearing across the timeline.
9. AUDIT: call `audit_run_isolated(audit_type="anim")` (or `docs/blender/scripts/audit_anim.py`); save key pose screenshots to the OS Session Vault.

## Hard rules
| Rule | Detail |
|---|---|
| No robotic linear keys | Multi-bone chains must use phase-offset overlapping motion (`pro-motion-recipes.md`), never simultaneous flat keys |
| Fps | from engine.md before keying |
| Loops | closed channels (`audit_anim.py` `loop_closed = true`) |
| Frame-strip look | Every clip must be visually verified with `look(mode="frames")` before passing |
| Keys | no keys on non-deform helper bones unless baked for export |
| Evidence | durations in seconds are computed from frames and fps in the audit |

## Done when
audit_anim pass; every loop clip closed; `look(mode="frames")` confirms fluid overlapping motion with zero mesh tearing; key pose screenshots saved.

## On fail
| Failure | Action |
|---|---|
| Stiff / robotic motion | apply phase-offset wave (`anim_pro_motion`) and `AUTO_CLAMPED` Bezier handles per `references/pro-motion-recipes.md` |
| Loop pops | copy first key to last frame for all open channels |
| Mesh breaks in pose | blender-rig test poses / blender-diagnose |
| Clip not exported | blender-export animation option introspection |

## Next
blender-qa -> blender-export.
