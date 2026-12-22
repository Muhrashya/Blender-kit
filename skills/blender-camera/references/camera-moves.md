# Camera moves

Contents: 1 purpose -> move | 2 settings and timing | 3 combos and transitions | 4 source

Diagram of all moves: `docs/blender/reference/figures/camera-moves.png`.

## 1. Purpose -> move
Move list and storytelling purposes follow StudioBinder's guide to camera movement (paraphrased); settings and numbers are the kit's own.
| Move | What the camera does | Storytelling purpose | Good for |
|---|---|---|---|
| Static | locked in place; only subjects move | focus on performance, dialogue, precise composition | calm beats, product stills, comedy |
| Pan | rotates sideways | follow a subject, reveal new information | someone enters, a wide view opens |
| Whip pan | very fast pan | energy, link two subjects or places without a cut | from one character to another |
| Tilt | rotates up or down | show scale, dominance, awe | a tower, a giant, shoes to face |
| Push in | moves toward the subject | build tension or intimacy; imply inner thought | a decision, a product detail, a threat |
| Pull out | moves away from the subject | isolation, detachment, reveal the setting | end of a scene, how small someone is |
| Zoom | changes focal length without moving | draw attention to a detail; can feel unnatural, unease | horror beats, comedy, old film style |
| Dolly zoom | moves one way, zooms the other way | warps depth: dread, inner conflict | one rare dramatic moment |
| Roll | rotates around the lens axis | disorient, instability | earthquake, madness, a fall |
| Track / truck | travels beside the action | immersion, fluid energy | walk and talk, chase, driving car |
| Follow | goes behind or before a moving subject | we go with them | entering a place, flight |
| Arc / orbit | circles the subject | dynamism, menace, energy | hero moment, product, turntable |
| Boom / crane | moves up or down | grand openings, scale, reveals | over a wall, from a street to the city |
| Handheld | small random shake | documentary realism, chaos | fights, found footage (sparingly) |
| Bird's-eye | looks straight down | distance, insignificance, map-like overview | layout of a place, someone lying down |
General: a move works best after the camera has been still, so the move itself becomes the event.

## 2. Settings and timing [START] (frames at 24 fps; scale by fps / 24)
| `move=` | What `amount` means | Frames | Pitfalls |
|---|---|---|---|
| static | - | any | nothing moves in the picture either: 3 seconds feel long |
| pan, tilt | degrees | 48-120 | subject leaves the frame: use `subject_end` instead of degrees |
| whip_pan | degrees | 4-8 | needs motion blur in the render |
| push_in, pull_out | share of the distance (0.3 = 30 %) | 96-192 subtle, 48-96 dramatic | camera runs into the subject |
| track, truck, boom | share of the distance | as long as the action | speed must match the subject, or it slides |
| zoom | share; or `lens_end` in mm | 48-120 | combine with a move only as dolly zoom |
| dolly_zoom | share of the distance | 48-120 | needs a background with depth, or nobody sees it |
| arc | degrees (30-90) | 72-144 | something stands in the circle |
| orbit | degrees (360) | 120-240 | the last frame equals the first: end one frame earlier for a loop |
| roll | degrees (5-30) | 24-72 | more than 30 looks like a mistake |
| birdseye | share (slow descent) | 72-192 | roofs and trees in the way |
| follow | - (`offset` moves the camera) | as long as the action | camera ahead of the subject for talking, behind for exploring |
| path | - (`points`) | 72-240 | sharp corners: more points, wide curves |
`shake`: 0.1 breathing, 0.3 handheld, 0.7 running, 1.0 explosion. `ease`: smooth for human moves, linear for constant speed (track, orbit, dolly zoom).

## 3. Combos and transitions
| Combo | How |
|---|---|
| Static, then push in | `hold=24` to `hold=72` with `move="push_in"`: the contrast is the effect |
| Whip pan transition | whip out of shot A, whip into shot B in the same direction |
| Rise and tilt | `move="boom"` with `look_at` on the subject: scale reveal |
| Arc and push in | `move="path"` with points on a spiral: hero moment; keep the subject size steady |
| Pull out after a chase | release the viewer: the subject goes on, the camera stops |
Never stack three moves in one shot.

## 4. Source
StudioBinder, "Types of Camera Movements in Film Explained: Definitive Guide" (public article of The Shot List series). Re-read it for film examples; this file keeps only the kit's paraphrase.
