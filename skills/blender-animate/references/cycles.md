# Walking and running

`anim_pro_motion(motion_type="walk", style=...)` makes these cycles for two and four legs: normal 1.2 m/s, slow 0.7, tired 0.6, proud 1.1, sneaky 0.5, heavy 0.6, cartoon 1.6, run 3.3, sprint 6.4 (for a 1.75 m person; other sizes scale). The answer gives `metres_per_cycle` and `speed_m_s`. The table is for keys made by hand and for judging a cycle ([START], at 30 fps).

| Clip | Frames (full cycle) | Seconds | Key poses |
|---|---|---|---|
| Idle (breathing) | 60-120 | 2-4 | neutral, inhale up, exhale down, neutral |
| Walk | 24-36 | 0.8-1.2 | contact, down, passing, up, contact (mirrored for the other leg) |
| Run | 16-24 | 0.5-0.8 | contact, down, passing, up (flight phase), contact |
| Jump | 20-40 | 0.7-1.3 | anticipation, takeoff, apex, fall, landing |
| Turn in place | 12-24 | 0.4-0.8 | anticipation, pivot, settle |
Rules: left and right halves mirror; the cycle returns to the first pose; feet planted on contact frames (no slide: stride length x frequency = travel speed).
Quick check: travel speed = stride length / half-cycle time. Adult walk 1.3-1.5 m/s with a stride of 0.7 m; run 3-5 m/s.
In a film the character really travels: key the root (or `anim_object_motion(motion="path")` on the rig object) with exactly that speed, and change arm swing or head a little in every cycle.
| Style | Change |
|---|---|
| Tired | longer contact, head low, small stride |
| Sneaking | knees bent, passing pose held, arms close |
| Proud | chest leads, longer stride, few arm swings |
| Cartoon | squash on contact, stretch on the up pose, 16-20 frames |
Four legs (walk): hind left, front left, hind right, front right, each a quarter cycle later; trot: diagonal pairs together.
