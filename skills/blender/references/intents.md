# Intent table (classify EVERY message)

Contents: 1 how to classify | 2 table | 3 interrupt protocol | 4 examples

The MCP gateway (`skill_gateway`) applies exactly these rules and also returns `also_mentioned` (other intents in the message) and `constraints` (tri budget, engine, theme). In script mode, follow them by hand.

## 1. How to classify (in this order)
1. **Creation request.** The message asks to make something (make, create, build, generate, design, model, sculpt, buat, bikin, bikinin, ciptakan, pahat). With the verb sculpt or pahat, blender-model blocks out the base mesh and blender-sculpt follows (`next_skill`). Decide by the HEAD: the words before with / for / of / that / under / in / dengan / untuk / yang.

| The head names | Go to |
|---|---|
| a sound (sound effect, sfx, audio, efek suara) | no skill: say the kit makes no sound; offer the visual effect |
| an object followed by a motion ("make my character walk", "bikin mobil jalan") | blender-animate |
| a hand, glove, paw or claw | blender-hands |
| an object: car, sword, house, tree, dragon, robot... | blender-model |
| an effect: explosion, slash, aura, beam, smoke... (and no object) | blender-vfx |
| an animation, rig, shot or turntable, material or shader | blender-animate, blender-rig, blender-camera, blender-material |
| nothing above | blender-model |

Words after the head are CONSTRAINTS (tri budget, engine, theme, topology, material, rig, smoke). Write them into brief.md. Theme words are the Words row of each file in `docs/blender/themes/` ("kartun", "anime style", "8-bit"); "8-bit PNG" is a file format, not a theme. Theme words never pick the skill ("a comic book explosion" is an explosion) unless nothing else names the subject ("a pixel effect" is an effect). They never switch the stage: "a cartoon car with clean topology under 5000 tris" is a modeling request with three constraints.

2. **Reference.** An attached image, or a row 1 cue, turns a modeling request into blender-ref first (then blender-model; hands then blender-hands). Measure before you model.
3. **Everything else.** Use the table below: the first matching row in this priority order: 2 > 3 > 5 > 5b > 8 > 4 > 6 > 7 > 9 > 10 > 18 > 10b > 11 > 12 > 15 > 14 > 13.

## 2. Table
| # | Signals (any language: English, Indonesian) | Intent | Skill | Interrupts a running stage? |
|---|---|---|---|---|
| 1 | image attached, "like this", "like the picture", "from this picture", "match this", "dari gambar", "sesuai referensi", "kayak gambar", "seperti gambar", "mirip gambar" | reference analysis | blender-ref | yes if asset not started |
| 2 | hand, finger, thumb, glove, paw, claw, tangan, jari, sarung tangan | hands | blender-hands | yes |
| 3 | fix topology, repair, clean up mesh, bad flow, ngon, pole, uneven, double shell, rapikan, perbaiki topologi, bersihkan mesh | fix topology | blender-topology-fix | yes |
| 4 | topology, edge flow, loops, quads, triangles, quads to tris, polycount, tris, budget, reduce, lower poly, subd, subdivision, holding loops, support loops, edge crease, bevel weight, film topology, dual cage, kurangi | topology rules | blender-topology | yes |
| 5 | retopo, retopology, retopologize, high poly to low poly, AI mesh messy, messy AI mesh, remesh, quadriflow | retopology | blender-retopo | yes |
| 5b | sculpt, sculpting, sculpt detail, pahat, memahat, wrinkles, kerutan, muscle detail, dyntopo, voxel remesh, brush stroke, organic detail | sculpting | blender-sculpt | yes |
| 6 | UV, uv mapping, uv wrapping, unwrap, seam, texel, facet atlas, zero bleed, conformal, box projection, bake, normal map, AO, texture stretched, missing texture, white patches | UV and bake | blender-uv-bake | yes |
| 7 | material, color, metal, wood, stone, crystal, glow, emission, gleam, shimmer, transparent, PBR, palette, shader nodes, node graph, procedural shader, compositor, glare, bloom | material | blender-material | yes |
| 8 | rig, bone, armature, skin, weights, IK, constraints, envelope weights, kdtree weights, deform, mesh tears when bent, pinch | rigging | blender-rig | yes |
| 9 | animate, animation, walk cycle, run cycle, walking, running, idle, attack, wave, floating, looping, loop animation, clip, keyframe, NLA | animation | blender-animate | yes |
| 10 | effect, VFX, gleam sweep, starburst, glint, slash, explosion, smoke, fire, aura, shockwave, beam, trail, particle, hit, magic, efek | VFX | blender-vfx | yes |
| 10b | camera, shot, shot list, cinematic, dolly, pan, tilt, tracking shot, zoom, whip pan, crane, turntable, trailer, kamera, sinematik, sudut kamera | cinematic camera | blender-camera | yes |
| 11 | export, FBX, GLB, glTF, import into, import to, game engine, scale wrong, rotated 90, ekspor | export | blender-export | yes |
| 12 | check, audit, ready?, ship?, review, QA, cek, compare to reference | QA | blender-qa | yes |
| 13 | model, build, make, create, bevel, subdivide, extrude, inset, lathe, bridge loops, grid fill, curve tube, geometry nodes, scatter, array, weapon, sword, gun, vehicle, car, building, house, tree, rock, crystal, furniture, prop, character, creature, buat, bikin | modeling | blender-model | no (new asset) |
| 14 | why, kenapa, wrong, looks weird, dark, black, flipped, missing, error, bug, not working, what is, apa itu, how do I, bagaimana | diagnose / concept | blender-diagnose | yes |
| 15 | install, setup, connect MCP, engine profile, config, doctor | setup | blender-setup | yes |
| 16 | anything not about Blender or 3D assets | outside | none (answer normally) | n/a |
| 17 | waive, skip this check, ignore the warning, lewati, abaikan | waiver | router (ground-rules.md section 10) | no |
| 18 | sound effect, sfx, audio, sound, efek suara, suara | sound effects | none: the kit makes no sound; say so | yes |

Camera words alone (for example a phone camera question) are not Blender: row 10b applies only inside a Blender session or when a 3D scene, asset or render is mentioned.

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
| "bikin mobil kayak gambar ini" | creation + reference -> blender-ref, next blender-model | measure the image, then model; no detour |
| "create a sports car with clean topology" | creation, head "a sports car" -> blender-model | constraint: clean topology (recorded in brief.md) |
| "model a low poly car under 5000 tris" | creation -> blender-model | constraints: tri_budget 5000, theme lowpoly |
| "sculpt a dragon head" | creation with the sculpt verb -> blender-model, next blender-sculpt | block out the base mesh, then sculpt it |
| "make a comic book explosion" | creation, head "a comic book explosion" -> blender-vfx | "comic book" is the theme, not the object; constraint: theme comic |
| "bikin mobil kartun" | creation, object "mobil" -> blender-model | constraint: theme cartoon |
| "build a fire truck" | creation, object "truck" -> blender-model | "fire" is part of the name, not an effect |
| "make a slash effect for my sword" | creation, head "a slash effect" -> blender-vfx | the sword is context |
| "make my character walk" | creation + motion -> blender-animate | |
| "make a sword sound effect" | creation, head is a sound -> no skill | say the kit makes no sound; offer the slash VFX |
| during `blender-rig`: "kenapa siku karakter gepeng saat ditekuk?" | row 14 -> blender-diagnose (symptom: volume loss at elbow) | checks loops at elbow with audit_topology (joints), routes to topology-fix if loops missing, then BACK TO rig |
| during `blender-rig`: "berapa tris ideal untuk tangan?" | row 2 -> blender-hands | answers from the hand budget table, BACK TO rig |
| during any stage: "gimana bikin dolly zoom buat trailer?" | row 10b -> blender-camera | picks the dolly zoom recipe, computes the lens/distance keys, BACK TO <stage> |
| during any stage: "export ke game engine gimana?" | row 11 -> blender-export | reads engine.md, lists UNVERIFIED items, BACK TO <stage> |
| "resep nasi goreng?" | row 16 | normal answer, no skill, state untouched |
