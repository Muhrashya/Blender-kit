# Routes (what is asked -> stage chain) and invalidation

Contents: 1 chains for objects | 2 chains for pictures and film | 3 invalidation | 4 stage gates | 5 failure routing | 6 skip rules

`?` = only when the brief or a decision asks for it. Every chain works for any theme: the theme file changes how each stage builds, not the chain. "deliver" = export for a file, render for a picture or video, nothing for an object that stays in the scene.

## 1. Chains for objects
| Mode / kind | Chain (in order) |
|---|---|
| prop (furniture, tools, food, loot, toys, signs) | ref? -> model(prop) -> sculpt?(food, cushions) -> topology -> uv-bake -> material -> qa -> deliver |
| machine, robot, gadget | ref? -> model(hard-surface) -> topology -> uv-bake -> material -> rig?(moving parts) -> qa -> deliver |
| weapon, armor | ref? -> model(weapons-armor) -> topology -> uv-bake -> material -> rig? -> vfx?(gleam) -> qa -> deliver |
| vehicle | ref? -> model(vehicles) -> topology -> uv-bake -> material -> rig?(wheels, turrets) -> animate? -> qa -> deliver |
| building, interior | ref? -> model(architecture-interior) -> topology -> uv-bake -> material -> qa -> deliver |
| env (pieces that snap together) | ref? -> model(env-kit) -> topology -> uv-bake -> material -> qa -> deliver |
| nature | ref? -> model(nature-foliage) -> sculpt?(rocks, bark) -> retopo? -> topology -> uv-bake -> material -> qa -> deliver |
| char (people, avatars) | ref? -> model(character) -> sculpt? -> hands -> retopo? -> topology -> uv-bake -> material -> rig -> face? -> hair? -> animate? -> qa -> deliver |
| creature | ref? -> model(creature) -> sculpt? -> retopo? -> topology -> uv-bake -> material -> rig -> hair?(fur) -> animate? -> qa -> deliver |
| match (copy a picture) | ref -> the chain of the kind of object found |
| sculpt | model(blockout) -> sculpt -> retopo -> topology -> uv-bake -> material -> qa |
| hands / hair / face | ref? -> hands -> topology -> qa / hair -> qa / face -> animate? -> qa |
| retopo / fix / optimize | retopo -> topology -> uv-bake -> qa / topology-fix -> topology -> qa |
| rig / anim | topology (rig-ready check) -> rig -> qa / animate (clips, or `anim_object_motion` for any object) -> qa -> deliver |
| export / audit | qa -> export / topology -> qa |

## 2. Chains for pictures and film
| Mode | Chain (in order) |
|---|---|
| film (short film, cutscene, trailer, commercial, music video) | film(brief, beats, shot list) -> scene(rough set) -> camera(animatic: SHOW IT) -> model chains of what the shots show -> light -> animate / face / sim -> qa(film) -> render(preview) -> render(final) -> film(edit) |
| scene (a place) | scene(rough) -> model chains of the main pieces -> scene(scatter) -> light -> camera? -> qa(scene) -> render? |
| cam (shots for something that exists) | camera -> light? -> qa(camera) -> render? |
| light | light -> look at it with the camera -> render? |
| render (still, turntable, video) | camera? -> light? -> render(test frame) -> render(final) |
| sprites (2D game, icons) | look?(pixel theme) -> render(`action="sprites"`) -> qa(sprites) |
| look (a theme for what is there) | material (`look_apply_theme`) -> light? -> qa(look) |
| fx (one effect) | vfx -> vfx-texture / vfx-mesh / vfx-sim -> vfx-flipbook? -> qa -> deliver |
| sim (cloth, breaking, rain, sea, smoke) | model? -> vfx-sim -> qa -> deliver |
Object chains inside a film stop at what the closest shot needs: far away = blockout + material; hero = the whole chain.

## 3. Invalidation (a change at stage S marks these STALE)
| Changed | Stages that become STALE |
|---|---|
| model, sculpt, retopo, topology-fix, topology (mesh edited) | uv-bake, material, hands, rig, face, hair, animate, sim bakes, qa, export, render |
| uv-bake (UV edited) | material, qa, export, render |
| material, look | qa, export, render |
| rig (bones, weights) | animate, qa, export, render |
| animate, face, sim | camera (framing), qa, export, render |
| scene, light | qa, render |
| picture shape, fps | camera (every shot), qa, render |
| camera (shots or subject moved) | qa, render |
STALE stage = run its audit again before going on. Do not redo the whole stage unless the audit fails.

## 4. Stage gates (a stage PASSES only when)
| Stage | Gate (all required) |
|---|---|
| ref | every measured view passes its IoU gate, no `gaps_closed`; `ref_compare_look` passes where the picture has a drawing; ref-analysis.md complete |
| model | `look` silhouette matches the reference or the brief; objects named; transforms applied |
| topology | `audit_run_isolated` pass. `game_realtime`: ngons 0, double shells gone, no poles between quads near joints, joints keep their rings, `tris <= budget`. `film_cinematic`: all quads on curved surfaces, `SUBSURF` present |
| topology-fix | counts at or below its thresholds; before and after numbers reported |
| retopo | audit pass; silhouette of high and low match; the high version kept |
| sculpt | forms right in 4 `look` views; no `coarse` warning on the last strokes; checkpoint before remesh |
| hands | tris in the hand budget; ring continuity; joint loops |
| uv-bake | UVs exist; texel density in tolerance when config.md names one; `bleed_ratio <= 0.05`; bake seen in `look` |
| material | Principled or a valid node tree; names `MAT_`/`T_`; no white or black patches in the picture |
| rig | rig audit pass; 3 test poses per joint without artifacts |
| animate | animation audit pass; loops closed; `look(mode="frames")` shows the movement |
| face | expressions seen on the real face; blink closes; sound shapes readable |
| hair | front, side and back view: no bald spots, no hair inside the head; right output for the target |
| scene | real sizes, floor to horizon, nothing floating; scene audit pass |
| light | subject readable, no important part black or blown out (`look` brightness), same direction inside a scene |
| camera | `camera_shot(action="audit")` pass for every shot; pictures of every shot seen |
| film | the user has seen the animatic; every beat has a shot |
| render | job `done`, `pass: true` or its warnings explained; real frames looked at |
| vfx-* | their own audit; FX spec complete when the effect is rebuilt somewhere else |
| qa | verdict SHIP (audits pass, no blockers or majors) |
| export | file exists and is not empty; report written |

## 5. Failure routing
| Failing check | Go to |
|---|---|
| ngons, thin or bent quads, poles near joints, missing joint loops, double shells | blender-topology-fix |
| defect rate above its escalation threshold | blender-retopo |
| does not look like the picture | blender-ref: `ref_compare_look` names what differs, then its steps 5 and 8 |
| bends badly | blender-diagnose -> blender-topology-fix -> blender-rig |
| bake artifacts, stretched textures, white patches | blender-uv-bake -> blender-material |
| too dark, flat, blown out | blender-light |
| subject cut off, horizon tilted, camera inside something | blender-camera |
| noise, black frames, slow, flicker | blender-render |
| cloth through the body, pieces exploding, sinking objects | blender-vfx-sim |
| wrong size or axis in the other program | blender-export (import test), then blender-diagnose |
| theme check fails | blender-material (`look_apply_theme`), effects: blender-vfx |
| unknown | blender-diagnose |

## 6. Skip rules (every skip is a Decision labeled [ASSUMED], reversible by the user)
| Condition | Skip or shorten |
|---|---|
| no reference picture | skip ref |
| does not bend and does not move | skip rig and animate; topology uses static rules |
| source is not a sculpt, scan or AI mesh | skip retopo |
| lowpoly, voxel or pixel theme | skip sculpt; uv-bake takes the palette or per-facet path |
| only pictures or film from this .blend | skip uv-bake when materials are procedural; no tri budget; no export |
| only a file for a game or app | skip light and camera, except for the checking pictures |
| character with blocky hands (voxel) | blender-hands blocky variant |
| effect is a gleam sweep or a mesh only | skip flipbook and sim |
| camera, light or render request | skip every object stage |
| quick path: small prop, simple theme, balanced or flex rigor | model -> topology -> uv-bake (palette) + material in one turn -> qa |
