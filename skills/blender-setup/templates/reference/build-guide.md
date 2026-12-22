# Build guide (cards: what to build, in what order, what good looks like)

Contents: 1 how to read | 2 object | 3 character | 4 hands | 5 fix a mesh | 6 VFX | 7 camera | 8 scene | 9 film | 10 sculpt and cloth

![Pipeline](figures/pipeline.png)

## 1. How to read
Each card is the plan the router prints (5 lines) and the checks behind it. "Good looks like" = what the audit and screenshots must show. Rigor (config.md) decides how many stages run per turn; skip rules are in routes.md section 6. Every card works in every theme.

## 2. Object (prop, furniture, machine, weapon, vehicle, building)
| Step | Do | Good looks like |
|---|---|---|
| 1 ref (with a picture) | measure the views, blockout from the outlines | SIDE IoU at least 0.92, FRONT and TOP 0.88, openings open |
| 2 model | real parts at real size over the blockout | silhouette matches; edges catch light; transforms applied |
| 3 topology | game: budget, hidden faces, triangles; film: quads that smooth cleanly | tris within budget or cage audit pass, ngons 0 |
| 4 uv-bake (when textures leave Blender) | seams on hard edges, even density (or palette UVs) | audit_uv pass, no seams visible |
| 5 material | theme look first, then variation in roughness and colour | names MAT_/T_, no flat plastic look unless the theme wants it |
| 6 qa -> deliver | fresh audits, verdict, then file or render | SHIP; file or picture exists |
Common mistakes: everything perfectly sharp, clean and symmetric; wrong size; details before the silhouette is right; unapplied scale.

## 3. Character (rig-ready)
Order: ref -> model(A-pose, symmetric) -> sculpt? -> hands -> topology (joint loops, poles away from joints) -> uv-bake -> material -> rig -> face -> hair -> animate -> qa -> deliver.
Pictures: `figures/rig-ready-zones.png`, `figures/joint-loops.png`.
| Gate | Number |
|---|---|
| joint loops | per deformation-zones.md tier |
| poles/tris/ngons near joints | 0 |
| symmetry unmatched | 0 |
| influences per vertex | limit of the export profile (default 4 [START]); film renders: no limit |
Common mistakes: single loop at the shoulder, pole at the elbow, skinning in a different pose, hair grown before the head is final.

## 4. Hands
Order: tier from the theme -> compute tris first -> wrist ring count = forearm -> palm openings -> finger tubes with joint loops -> thumb base loops -> rest pose -> weight plan.
Pictures: `figures/finger-tiers.png`, `figures/hand-layout.png`.
| Tier | Hand tris (finger tubes + palm and wrist) |
|---|---|
| Ultra | 142-162 |
| Low | 356-396 |
| Mid | 772-872 |
| Hero | 1,146-1,346 |
Common mistakes: fingers touching in the rest pose, different ring counts per finger, triangles at knuckles.

## 5. Fix a mesh
checkpoint -> audit_mesh + audit_topology (defect map) -> recipes A (cleanup) -> B (face types) -> C (flow) -> escalate if the defect rate is 5-15 percent (local patch) or above 15 percent (retopo) -> verify -> report before/after.
Loop density changes use `figures/transition-patterns.png` blocks (parity rule: N + M + left + right even).

## 6. VFX
Order: theme (`fx=`) -> where it plays (this render, a video, another program) -> recipe from the cookbook -> cheapest type -> layers with t-ranges -> assets -> theme audit -> readability on dark and light -> qa -> deliver.
Pictures: `figures/vfx-style-compare.png`, `figures/vfx-life-curve.png`.
| Gate | Number |
|---|---|
| peak position | 0.15-0.45 of the life |
| last frame energy | at most 10 percent of the peak |
| low-poly | soft alpha <= 0.15, colors <= 8, 4-12 frames |
| layers (real-time files) | pc 4-6, mobile 2-3 |

## 7. Camera
Order: picture shape and fps -> shot list (purpose per shot) -> move from purpose -> size, angle, lens -> `camera_shot` -> look at start, middle, end -> audit -> light -> render.
Picture: `figures/camera-moves.png`.
| Gate | Number |
|---|---|
| horizon | roll within 1 degree (except roll shots) |
| subject | framed at start, middle, end; nothing in front of it |
| clip planes | clip_start below nearest distance, clip_end above farthest |

## 8. Scene
| Step | Do | Good looks like |
|---|---|---|
| 1 plan | layout table from above, real sizes | a person (`shape="figure"`, 1.75 m) fits doors, chairs, street |
| 2 rough blocks | ground, big shapes, hero spot free | readable from the camera as grey boxes |
| 3 layers | near, action, far | three depths in every shot |
| 4 replace and fill | hero props, modules, `scene_scatter` | no two copies alike side by side; nothing floats |
| 5 light and air | one mood, sky, fog | subject brighter or darker than what is behind it |
Common mistakes: detail everywhere, empty foreground, even spacing, grass as tall as people.

## 9. Film
| Step | Do | Good looks like |
|---|---|---|
| 1 brief, beats, shot list | 3-5 lines of story, one row per shot | every shot has one purpose |
| 2 storyboard (animatic) | stand-ins + `camera_shot`, `look(mode="shots")` | the user understands the story from the pictures |
| 3 build and move | only what the shots show; bodies, faces, cloth, weather | `look(mode="shots", shading="rendered")` tells the same story |
| 4 preview | all shots `quality="preview"` | no black, frozen or cut-off frames |
| 5 final and edit | final frames per shot, then titles and transitions | one MP4 of the planned length, watched at start, middle and end |
Common mistakes: modeling before the storyboard, every shot moving, same size twice in a row, final render of an unseen film.

## 10. Sculpt and cloth
Sculpt: block out big forms -> even density (`mesh_sculpt(op="remesh")`) -> big, then medium, then small strokes -> check from 4 sides -> retopo for anything that moves.
Cloth: real thickness and weight (`preset`), pinned points, collision body slightly larger -> bake -> look at 3 frames -> apply for a still, shape keys for a file, bake for a film.
