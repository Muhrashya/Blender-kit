# Intent table (classify EVERY message)

Contents: 1 how to classify | 2 table | 3 interrupt protocol | 4 examples

The MCP gateway (`skill_gateway`) applies exactly these rules and also returns `also_mentioned` (other intents in the message) and `constraints` (tri budget, engine, theme). In script mode, follow them by hand.

## 1. How to classify (in this order)
00. **Only a colour or a surface changes.** "make it red", "in blue please", "warnanya jadi biru", "make it look old" -> blender-material.
0. **Work order.** The message starts with a work verb: render / denoise -> blender-render; light / relight -> blender-light; film / storyboard -> blender-film; animate -> blender-animate; rig -> blender-rig; simulate / shatter -> blender-vfx-sim; scatter / populate -> blender-scene; spin / rotate / bounce / shake with a time or "slowly", "in a loop" -> blender-animate ("rotate it 90 degrees" is modeling); turn on / off / dim a light, lamp or candle -> blender-light ("turn the lamp 30 degrees" is modeling); open / close a door, lid, book -> blender-animate. That verb decides, whatever else the message mentions ("rig my character with long hair" is rigging).
1. **Creation request.** The message asks to make something (make, create, build, generate, design, model, sculpt, buat, bikin, bikinin, ciptakan, pahat). With the verb sculpt or pahat, blender-model blocks out the base mesh and blender-sculpt follows (`next_skill`). Decide by the HEAD: the words before with / for / of / that / under / in / dengan / untuk / yang.

| The head names | Go to |
|---|---|
| a sound (sound effect, sfx, audio, efek suara) | no skill: say the kit makes no sound; offer the visual effect |
| the camera as the one who acts ("make the camera follow the dog") | blender-camera |
| a face that acts ("make her talk", "bikin karakter senyum"), expressions, lip sync | blender-face |
| an object followed by a motion ("make my character walk", "make the dog run to the house", "bikin mobil jalan") | blender-animate |
| a film, movie, cutscene, commercial, trailer, music video, storyboard | blender-film |
| a hand, glove, paw or claw | blender-hands |
| hair, fur, a beard | blender-hair |
| a picture file: sprite sheet, wallpaper, thumbnail, GIF, MP4 | blender-render |
| a place: scene, street, forest, city, landscape, crowd, background | blender-scene |
| an object of any kind: chair, sword, burger, house, tree, dragon, robot, ship... | blender-model |
| an effect: explosion, slash, aura, beam, smoke... (and no object) | blender-vfx |
| rain, snow, the sea, a simulation | blender-vfx-sim |
| lighting, a sky, a sunset, fog | blender-light |
| an animation, rig, shot or turntable, material or shader | blender-animate, blender-rig, blender-camera, blender-material |
| nothing above | blender-model |

An object and a place in one head: the last noun names the thing ("a street lamp" is a lamp, "a castle scene" is a scene); in Indonesian the first one does ("rumah desa" is a house). A film word that only describes an object does not count ("movie theater", "film camera", "commercial building"). An object that must move by physics ("a flag waving in the wind", "a cape with cloth simulation") is modeled first, then blender-vfx-sim (`next_skill`).

Words after the head are CONSTRAINTS (tri budget, engine, theme, topology, material, rig, smoke). Write them into brief.md. Theme words are the Words row of each file in `docs/blender/themes/` ("kartun", "anime style", "8-bit"); "8-bit PNG" is a file format, not a theme. Theme words never pick the skill ("a comic book explosion" is an explosion) unless nothing else names the subject ("a pixel effect" is an effect). They never switch the stage: "a cartoon car with clean topology under 5000 tris" is a modeling request with three constraints.

2. **Reference.** An attached image, or a row 1 cue, turns a modeling request into blender-ref first (then blender-model; hands then blender-hands). Measure before you model.
3. **Somebody does something.** No creation verb, but a person, animal or robot and what it does ("the knight picks up the sword", "she sits down", "karakternya duduk") -> blender-animate.
4. **Everything else.** Use the table below: the first matching row in this priority order: 2 > 24 > 23 > 3 > 5 > 5b > 25 > 8 > 4 > 6 > 19 > 21 > 20 > 7 > 9 > 10 > 18 > 10b > 22 > 11 > 12 > 15 > 14 > 13. Nothing matches but an object or a place is named ("a rusty robot, please") -> blender-model or blender-scene.

## 2. Table
| # | Signals (any language: English, Indonesian) | Intent | Skill | Interrupts a running stage? |
|---|---|---|---|---|
| 1 | image attached, "like this", "like the picture", "from this picture", "match this", "dari gambar", "sesuai referensi", "kayak gambar", "seperti gambar", "mirip gambar", "1:1 like", "1:1 design", "same design", "samakan dengan gambar" | reference analysis | blender-ref | yes if asset not started |
| 2 | hand, finger, thumb, glove, paw, claw, tangan, jari, sarung tangan | hands | blender-hands | yes |
| 3 | fix topology, repair, clean up mesh, bad flow, ngon, pole, uneven, double shell, rapikan, perbaiki topologi, bersihkan mesh | fix topology | blender-topology-fix | yes |
| 4 | topology, edge flow, loops, quads, triangles, quads to tris, polycount, tris, budget, reduce, lower poly, subd, subdivision, holding loops, support loops, edge crease, bevel weight, film topology, dual cage, kurangi, poly count, too heavy, optimize it, optimize this, optimize my, optimize the model, optimize the mesh, optimize the character, poligon, optimalkan, ringankan, terlalu berat | topology rules | blender-topology | yes |
| 5 | retopo, retopology, retopologize, high poly to low poly, AI mesh messy, messy AI mesh, remesh, quadriflow | retopology | blender-retopo | yes |
| 5b | sculpt, sculpting, sculpt detail, pahat, memahat, wrinkles, kerutan, muscle detail, dyntopo, voxel remesh, brush stroke, organic detail | sculpting | blender-sculpt | yes |
| 6 | UV, uv mapping, uv wrapping, unwrap, seam, texel, facet atlas, zero bleed, conformal, box projection, bake, normal map, AO, texture stretched, missing texture, white patches, palette texture, colour palette texture, color palette texture, texture atlas, one texture, single texture, one material, single material, satu tekstur, satu material | UV and bake | blender-uv-bake | yes |
| 7 | material, color, metal, wood, stone, crystal, glow, emission, gleam, shimmer, transparent, PBR, palette, shader nodes, node graph, procedural shader | material | blender-material | yes |
| 8 | rig, bone, armature, skin, weights, IK, constraints, envelope weights, kdtree weights, deform, mesh tears when bent, pinch | rigging | blender-rig | yes |
| 9 | animate, animation, walk cycle, run cycle, walking, running, idle, attack, wave, floating, looping, loop animation, clip, keyframe, NLA, fly, flap, hover, glide, wing beat, terbang, mengepak, melayang | animation | blender-animate | yes |
| 10 | effect, VFX, gleam sweep, starburst, glint, slash, explosion, smoke, fire, aura, shockwave, beam, trail, particle, hit, magic, efek, lightning, petir, kilat, fireball, flame, portal, api, ledakan | VFX | blender-vfx | yes |
| 10b | camera, shot, shot list, cinematic, dolly, pan, tilt, tracking shot, zoom, whip pan, crane, turntable, depth of field, bokeh, focal length, lens, framing, kamera, sinematik, sudut kamera | cinematic camera | blender-camera | yes |
| 11 | export, FBX, GLB, glTF, import into, import to, game engine, scale wrong, rotated 90, ekspor | export | blender-export | yes |
| 12 | check, audit, ready?, ship?, review, QA, cek, compare to reference | QA | blender-qa | yes |
| 13 | model, build, make, create, bevel, subdivide, extrude, inset, lathe, bridge loops, grid fill, curve tube, geometry nodes, array, weapon, tool, vehicle, building, house, tree, rock, crystal, furniture, food, toy, prop, character, creature, rotate, resize, mirror, duplicate, cut a hole, move it, move the, move this, bigger, smaller, larger, taller, wider, longer, shorter, thicker, thinner, rounder, rename, delete, remove, put the, put it, one more, next to it, perbesar, perkecil, lebih besar, lebih kecil, geser, pindahkan, taruh, letakkan, hapus, ganti nama, buat, bikin | modeling | blender-model | no (new asset) |
| 14 | why, kenapa, wrong, looks weird, dark, black, flipped, missing, error, bug, not working, what is, apa itu, how do I, bagaimana | diagnose / concept | blender-diagnose | yes |
| 15 | install, setup, connect MCP, engine profile, config, doctor | setup | blender-setup | yes |
| 16 | anything not about Blender or 3D assets | outside | none (answer normally) | n/a |
| 17 | waive, skip this check, ignore the warning, lewati, abaikan | waiver | router (ground-rules.md section 10) | no |
| 18 | sound effect, sfx, audio, sound, efek suara, suara | sound effects | none: the kit makes no sound; say so | yes |
| 19 | short film, movie, cutscene, cut scene, animated short, commercial, music video, trailer, teaser, storyboard, animatic, film pendek, film animasi, iklan, video animasi | film | blender-film | yes |
| 20 | lighting, lights, light the, light this, light my, light it, relight, three point, three-point, key light, rim light, fill light, softbox, spotlight, sunlight, sun light, moonlight, HDRI, sky, sunset, sunrise, golden hour, fog, mist, god rays, volumetric light, exposure, too dark, too bright, pencahayaan, cahaya, penerangan, langit, kabut, terlalu gelap, terlalu terang, flicker, flickering, light on, light off, lamp on, lamp off, nyala, menyala, lampunya | lighting | blender-light | yes |
| 21 | MP4, render settings, final render, render farm, image sequence, EXR, render pass, render passes, samples, noisy, noise in the render, denoise, color grade, color grading, compositor, compositing, bloom, glare, vignette, 4k render, 4k video, motion blur, sprite sheet, spritesheet, crossfade, edit the video, cut the shots, hasil render, gradasi warna | render | blender-render | yes |
| 22 | scene, environment, landscape, background, backdrop, set dressing, populate, scatter, crowd, forest, street, city, village, grass on, put grass, trees on, pemandangan, lingkungan, latar, kerumunan, hutan | scene | blender-scene | yes |
| 23 | hair, hairstyle, fur, beard, mustache, eyebrow, hair cards, rambut, bulu, jenggot, kumis, alis | hair | blender-hair | yes |
| 24 | lip sync, lipsync, lip-sync, facial, facial expression, facial animation, expression, blendshape, blend shape, shape key, viseme, blink, smile, ekspresi, ekspresi wajah, mimik, kedip, senyum | face | blender-face | yes |
| 25 | simulate, simulation, physics, cloth sim, cloth physics, rigid body, soft body, fracture, shatter, break apart, demolish, ocean, sea waves, rain, snow, falling leaves, embers, jelly, simulasi, fisika, hujan, salju, laut, ombak, hancur, pecah | physics and nature | blender-vfx-sim | yes |

Camera, light and render words alone (a phone camera question, a lamp for the desk, a kitchen render from another program) are not Blender: rows 10b, 20 and 21 apply only inside a Blender session or when a 3D scene, asset or film is mentioned.

## 3. Interrupt protocol
1. Print `INTENT: <intent> -> <skill>` (add `+ constraints: ...` when the gateway returned any).
2. state.md: push `current_stage` onto `paused`.
3. Load the skill; do its Steps for the question only.
4. If the side work changed the mesh, rig, UV or material: mark later stages STALE (routes.md section 3).
5. Print `BACK TO: <stage>` (pop `paused`). If the answer changes the plan, say so in one line and update `chain`.
6. Row 16: answer normally. state.md untouched.

## 4. Examples
| Message | Classified as | What happens |
|---|---|---|
| "bikin kursi kayak gambar ini" | creation + reference -> blender-ref, next blender-model | measure the image, then model; no detour |
| "create a treasure chest with clean topology" | creation, head "a treasure chest" -> blender-model | constraint: clean topology (recorded in brief.md) |
| "model a low poly car under 5000 tris" | creation -> blender-model | constraints: tri_budget 5000, theme lowpoly |
| "sculpt a dragon head" | creation with the sculpt verb -> blender-model, next blender-sculpt | block out the base mesh, then sculpt it |
| "make a comic book explosion" | creation, head "a comic book explosion" -> blender-vfx | "comic book" is the theme, not the object; constraint: theme comic |
| "bikin rumah kartun" | creation, object "rumah" -> blender-model | constraint: theme cartoon |
| "build a fire truck" | creation, object "truck" -> blender-model | "fire" is part of the name, not an effect |
| "make a slash effect for my sword" | creation, head "a slash effect" -> blender-vfx | the sword is context |
| "make a 10 second short film about a lonely robot" | creation, head "a 10 second short film" -> blender-film | constraints: seconds 10, film mode; the film skill plans shots and calls the others |
| "make a rainy street scene at night" | creation, last noun "scene" -> blender-scene | rain and night go to brief.md, then blender-light and blender-vfx-sim |
| "light this like a horror movie" | work order "light" -> blender-light | "horror movie" is the mood: preset horror |
| "render the animation to mp4" | work order "render" -> blender-render | background render, frames, then the MP4 |
| "make the camera follow the dog" | the camera acts -> blender-camera | move "follow" |
| "make my character walk" | creation + motion -> blender-animate | |
| "make my character say hello" | a face acts -> blender-face | mouth shapes timed to the words; no sound |
| "add long curly hair to the girl" | row 23 -> blender-hair | |
| "a flag waving in the wind" | creation, object "flag" -> blender-model, next blender-vfx-sim | |
| "make a sword sound effect" | creation, head is a sound -> no skill | say the kit makes no sound; offer the slash VFX |
| during `blender-rig`: "kenapa siku karakter gepeng saat ditekuk?" | row 14 -> blender-diagnose (symptom: volume loss at elbow) | checks loops at elbow with audit_topology (joints), routes to topology-fix if loops missing, then BACK TO rig |
| during `blender-rig`: "berapa tris ideal untuk tangan?" | row 2 -> blender-hands | answers from the hand budget table, BACK TO rig |
| during any stage: "gimana bikin dolly zoom?" | row 10b -> blender-camera | `camera_shot(move="dolly_zoom")`, BACK TO <stage> |
| during any stage: "export ke game engine gimana?" | row 11 -> blender-export | reads engine.md, lists UNVERIFIED items, BACK TO <stage> |
| "make it bigger", "geser ke kiri sedikit", "delete the second chair" | row 13 -> blender-model | table Small changes: one call, one picture |
| "make it red", "the candle should flicker" | colour only -> blender-material; row 20 -> blender-light | one call, one picture |
| "resep nasi goreng?" | row 16 | normal answer, no skill, state untouched |
