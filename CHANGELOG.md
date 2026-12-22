# Changelog

## 4.4.0
The kit works for anything made in Blender: any object, places, characters, physics and whole films. The skills no longer read as if they were made for cars and games.

What was wrong before (each point was reproduced first):
- The picture tools closed every opening of a reference (the handle of a mug, the slats of a chair), looked for wheels, and the guides spoke of cars.
- Engine profiles for Roblox, Unity, Unreal, Godot and three.js were still in the kit although the skills no longer named them.
- There was no way from an idea to a film: no sets, light moods, shot cameras, background renders or cutting.
- `material_apply_preset` answered OK for glass, skin or any unknown word and gave a flat brown box; baked metal came out nearly black.
- "Make my character walk" bent every bone in a wave. There was no skeleton that fits a figure.
- The header of `blender-setup/SKILL.md` was not valid YAML, so strict agents ignored that skill.
- The oldest modelling tools carried sizes of one kind of object: "top edges" meant 5 cm, the default bevel 3 cm, a joint 18 cm. On a 2 cm object the cleaner deleted faces. The game compile made everything flat-shaded, and a second compile threw away edits made since the first.
- 25 settings accepted any word in silence; an unknown shape became a cube, an unknown edit did nothing and reported success.
- `look` showed the shot camera instead of the asked side as soon as a scene had shots.

New skills (28 in all): `blender-film` (idea, beats, storyboard, shots, edit), `blender-scene`, `blender-light`, `blender-render`, `blender-hair`, `blender-face`. `blender-vfx-sim` is rewritten for physics, weather, water, smoke and fire.

The same design as the picture, 1:1. Until now only the outline was measured: a knight with a good outline had the right colour on just 55 percent of its surface, and 13,790 triangles because every rim was modelled. Three tools close that gap, and a fourth keeps it light. The same knight again: outline 0.99, colours 0.98, lines 0.98, 2,465 triangles.
- `ref_trace`: reads the drawing in a measured picture: every coloured region with exact corners and its colour, also eyes, thin lines and rare colours; glow and haze round the subject are left out.
- `material_from_ref`: puts that drawing on the model as one crisp texture (or the photo itself), with glow as a second picture; where flat regions would lose something, that spot comes from the photo; the dark line cartoons draw round every part stays off the backs of round bodies, or out altogether (`contour`); parts in front hide what lies behind them; the back shows the drawing, only the shell, or one colour.
- `ref_compare_look`: outline, colours and inner lines of the model against the picture through the same camera, as paint or as a real render, with the largest differences listed by place (pixels of your picture), part and colour. `zoom_px` shows one place enlarged with pixel numbers, picture and model side by side: to read corners before building and to check a face at the end.
- `mesh_optimize`: the fewest triangles that look the same at the size on the screen: flat areas, hidden faces (in every pose), corners whose loss moves the surface by less than a pixel; joints keep their rings, UVs, weights and colour borders stay; a budget says what it costs.
- `mesh_from_outline` finds the exact outline from rough corners (`snap_px`) and keeps as few corners as the tolerance allows, makes round bodies from an outline (`profile="round"`), sweeps wings back (`tilt`), builds from traced regions, and lays plates onto a body (`onto`).
- `fx_drawn`: fire rings, portals, explosions, fireballs, eruptions, dashes, campfires, slashes and smoke, drawn picture by picture as in cartoons and anime, in one call; 7 palettes, own colours, three looks.
- Budgets in `config.md` are ceilings now, and lower: the goal is the fewest triangles that look the same.

New tools (54 in all, 51 native handlers), besides the ones above:
- `mesh_from_outline`: plates, armour, wings, feathers, blades, emblems, frames and letters from corner points, in metres or in the pixels of the reference picture; frame in its own material, flat, gem, ridge or open middle, bent round a body, twin on the other side.
- `scene_scatter`: grass, trees, debris, crowds on a surface, with distances, slopes and areas to avoid.
- `scene_light_rig`: 15 moods that scale to the subject, skies, HDRIs, backdrops, fog; `practicals` are lamps that stand in the picture and can come on, go out, fade or flicker; lamps hidden behind a wall are reported with the turn that frees them.
- `camera_shot`: framing from the subject's real size, 17 moves, depth of field, handheld, an audit per shot, timeline markers.
- `render_output`: setup, stills, shots and films in a second Blender while the window stays free, checks for black, blown-out and frozen frames, titles, cuts and fades to one MP4, sprite sheets with JSON.
- `sim_setup`: cloth, soft bodies, falling and breaking things, sea, rain, snow, dust, embers, smoke, fire, wind.
- `hair_groom` (strands, locks, cards) and `anim_face` (expressions, lip movement from text, blinks).

New guide `blender-ref/references/figure-from-picture.md`: from a single picture to the same design in 3D (exact parts from rough corners, depth from left-right pairs, the drawing as paint, compare and fix, skeleton). `blender-vfx/references/drawn-effects.md`: drawn fire and smoke, also in the style of a picture. `blender-hands/variants/fist.md` has finished numbers for a closed hand round a weapon. `blender-topology` and `blender-uv-bake` are rewritten in plain words with a table that decides first what the mesh is for.

Changed tools:
- `ref_measure` keeps openings and tells what it closed; left-right pairs (`pairs_px`) give depth from a single picture, `turn_deg` and `axis_px` handle a figure that stands a little turned or holds something on one side; `mesh_from_silhouettes` builds hulls and round bodies; loft and compare work for any object, with a score that sees holes.
- `material_apply_preset` has 58 real surfaces (metal, wood, stone, clear, cloth, living, food, light) with `wear` and `dirt`; patterns are in metres. `bake_maps` handles metal, glow and several materials and can put the baked material on the object (`apply=true`); `palette=true` puts all colours of a low-poly model into one tiny picture and one material.
- `rig_build_armature(preset="humanoid" | "quadruped")` measures the figure and places the bones. Closed parts that sit on one bone (robots, armour, dolls) stay stiff; every bound mesh is attached to its skeleton.
- `anim_pro_motion`: walk, run, sneak (also to a place, feet planted), idle, jump, sit, wave, and `poses` in words: look at, reach, hold and drop things, lean, sit, turn round with steps. A neck turns only as far as a neck can. `motion_type="fly"` beats wings (five styles) and lets the body, legs, tail and cape answer.
- `mesh_transform_and_assemble` also moves, turns, resizes, sets down, copies, parents and deletes; applying transforms never moves a surface or its parts.
- `mesh_create_primitive`: the size you ask for is the size you get for every shape, `arch` has legs, `figure` is a standing person for scale and storyboards; `curve_create_tube(smooth=true)`; tubes are closed, and `sizes=[[width, depth], ...]` makes limbs, torsos, helmets and boots from rings.
- `mesh_modifier` hides Boolean cutters in renders and takes a recipe without `action`.
- Every distance that is not given is a share of the object: the same call works on a ring, a crate and a ship (tested at 2 cm, 1 m and 100 m).
- Unknown words are errors that list the valid ones. Every tool text explains its settings, units and origin.
- `look`: shots no longer take over other pictures, small things fill the frame, ground and weather do not shrink the subject, moving things stay in the picture, fog stays out of check pictures.
- `render_output(action="setup", glow=0.4)`: only shining parts light up the picture round them, on any background. `step=2` holds every picture for two frames instead of playing the film at double speed; frames that look like the one before are copied (`reuse`); the noise filter fits the quality, which halves the time without a graphics card.
- A picture stays connected to its asset when the .blend is saved under a name.
- A background render that is still running after Blender was closed and opened again is found: a second one with the same name no longer writes into its frames, and `cancel` stops it. Saving the file under a new name no longer moves the folder a render writes into. A stopped render goes on only when the scene is still the same; after a change it starts from the first picture instead of mixing two states.
- `look_apply_theme`: outlines no longer shoot out in spikes at sharp tips, shining parts keep their light in cartoon, anime and comic looks, and a look can be taken off an object that had no material.
- `render_mask_compare` and `ref_compare_look` also count what sticks out beyond the edge of the picture.
- `audit_run_isolated`: `visual_match` judges colours that run into each other only on small colour pictures, not on drawings and photos; poles near a joint count only between quads in real-time meshes; `scene` checks a film scene before rendering; whole turns count as a closed loop; parts that hang on one bone need no joint loops; texel density is judged only when a target is given; a turned object is no failure.
- STL files are written in millimetres; shape keys survive an export.

Removed: the Roblox, Unity, Unreal, Godot and three.js profiles. `generic-gltf` and `film-subd` stay; `/blender-setup engine <name>` makes one for your project.

Router: 253 test prompts in English and Indonesian lead to the right skill, film, scene, light, render, hair, face, physics and acting requests included; small changes such as "make it bigger" or "cut a hole" go straight to the tool.

Checks:
- `tests/test_skill_calls.py` reads every tool call written in a skill or guide: tool, setting and value must exist, and every tool must be used somewhere.
- `npm run validate` also checks the YAML header of every skill and looks for engine names everywhere under `skills/`.
- The Blender smoke test has 309 checks (164 before) and passes on Blender 5.3.1, 5.2.6, 4.5.18, 4.2.23 and 4.0.2, headless on Linux. 59 unit tests.
- The film example of `film-plan.md` was made with the kit's tools from the storyboard to the cut MP4 (preview engine) and two finished frames (`docs/images/film-example.png`); a treasure chest went from shapes to a baked GLB with one material and was read back.
- Not tested: Blender's own fluid domain, Windows, macOS and rendering on a graphics card.

## 4.3.0
One theme system for any look, and an object pipeline for any object: block out, model with modifiers or sculpt, colour and texture, give it a theme, animate it.

Object pipeline (3 new MCP tools, 41 in all; 38 native handlers):
- `mesh_sculpt` and the new `blender-sculpt` skill: sculpt strokes as data (draw, clay, inflate, deflate, grab, smooth, flatten, pinch, crease, noise) with falloff, X symmetry and stroke points that snap to the surface, plus remesh, subdivide and symmetrize. It runs headless and with the Blender window open, and warns when the mesh is too coarse for the radius. `references/sculpt-recipes.md` has stroke lists for rocks, cliffs, bark, creature heads, stylized faces, muscles, cloth folds, food and soft shapes.
- `look_apply_theme`: gives objects a theme's look. It makes themed copies of the materials (PBR, painted, flat, 3-step toon, 2-tone cel with rim light, halftone dots), keeps image textures, adds inverted-hull outlines sized to the object, and sets the render (EEVEE or Cycles, view transform, film filter, pixel resolution). For toon looks it dims the world light for lighting only, and it can add a key and rim light. `check` reports what is missing; `remove` restores the originals.
- `anim_object_motion`: animates any object without a rig (spin, turntable, bob, float, bounce, squash and stretch, pulse, shake, swing, hinge about a pivot, orbit, wobble, pop-in). The theme picks the timing: smooth, snappy with overshoot, on twos, on threes, stepped at about 10 fps, or held. Motions on different channels stack.
- `mesh_modifier` gains `set`, `list`, `move`, `apply_all`, `stack` and 14 recipes sized to the object: `mirror_x`, `smooth`, `hard_surface`, `shell`, `array_line`, `array_ring`, `lathe`, `bend`, `twist`, `taper`, `rock`, `voxelize`, `lowpoly_facets`, `wireframe`. Angles can be given in degrees (`angle_limit_deg`), pointer settings take a name (objects, textures, collections, images, materials), and an unknown type lists the valid ones.
- Skills use them: blender-model (methods: primitives, BMesh, modifier recipes, sculpt; theme shapes), blender-material (theme look, recolour), blender-animate (any object, not only rigs), blender-camera (theme render settings, turntables), blender-qa (theme check gate), blender-export (what a theme carries into a file), blender-rig and blender-diagnose (theme rows, look and sculpt symptoms). Routes gain `sculpt` and `look` modes.
- Router: "sculpt" and "pahat" go to blender-sculpt (row 5b; retopology no longer takes the word "sculpt"); "sculpt a dragon head" blocks out in blender-model with `next_skill` blender-sculpt.
- Rendered proof: `docs/images/theme-gallery.png` shows one scene built with these tools in all 8 themes (EEVEE and Cycles, headless Blender 5.3.1); `tools/make_theme_gallery.py` rebuilds it.

Not tied to any engine:
- No skill names a game engine any more. Setup asks for an export target (generic glTF by default); the sample project exports glTF; export cues are generic ("import into", "game engine").
- Engine words for the router come from the export profiles' front matter (`engine:` plus an optional `words:` line), so no engine is written into the code.

MCP and skills:
- The MCP server now finds the skills in the repo, `BLENDER_KIT_SKILLS_DIR`, `./skills`, or any agent skills folder (`.agents`, `.claude`, `.cursor`, `.codex`, `.windsurf`, `.gemini`, `.github`) in the project or home folder. When it finds none, `skill_gateway`, `skill_read` and `skill_list` say how to fix it.
- The router skill now describes the gateway honestly: `strict` blocks changing tools until the gateway ran, `balanced` (default) runs them with a reminder, `off` skips the check. `mcp-setup.md` section 5 explains it.
- README redesigned: what it does, the request flow, themes, quick start, with or without the MCP, skills, tools.

Themes (step 1 of the theme plan):
- Styles are now themes. Eight built-in themes in `skills/blender-setup/templates/themes/`: realistic, stylized, lowpoly and voxel (every rule of the old style files kept) plus the new cartoon, anime, comic and pixel (8-bit). Every theme file has the same 18 rows in plain words: Looks like, Use for, Words, Shapes, Topology and budgets, Materials and textures, Shading, Outlines, Lighting, Colour, Post effects, Animation timing, VFX, Sprites, Render, Rig and hands, Pitfalls, Audit overrides.
- The looks target Blender renders (stills, videos, 2D sprites). On export, the shapes, topology, textures, colour and timing travel with the asset; the kit does not set up engine toon shaders or outlines.
- Any other look: `/blender-setup theme <name>` copies `themes/_template.md` to `docs/blender/themes/<name>.md`, starts from the nearest built-in theme (`based_on`) and fills the rows from the prompt or a reference picture. The router picks up its Words row.
- Config: `theme:` and `fx_theme:` replace `style:` and `fx_style:` (the old keys still work). The active file is `docs/blender/theme.md` (was `style.md`). `/blender-setup update` moves a 4.2 project over and keeps the old `style.md` until the user agrees to delete it. The router argument is `theme=` (`style=` still works).
- Router: theme words come from each theme file's Words row, in English and Indonesian ("kartun", "gaya anime", "komik", "piksel"), plus the project's custom themes. The gateway returns `constraints.theme` (was `style`). Theme words do not pick the skill: "make a comic book explosion" goes to blender-vfx, not to modeling a book, while "make a pixel effect" is still an effect. "8-bit PNG" and other bit depths are not the pixel theme. "cartoon" and "toon" now mean the cartoon theme; in 4.2 they meant stylized.
- VFX: `reference/vfx-styles.md` became `vfx-themes.md`, with a row for every theme (shape language, alpha edges, colour, noise, frame size, frames, FX mesh triangles, motion, glow, lifetime, smoke) and build checklists, audit presets and common errors for the new themes. `audit_fx_style.py` takes `THEME` (and `BASED_ON` for a custom theme) and has presets for all eight. The cookbook keeps its two columns; the new themes start from its Low-poly column with their own row.
- Skills read the rows they need: model (Shapes, Topology), material (Materials, Shading, Outlines, Colour), camera (Lighting, Colour, Post effects, Render), animate (Animation timing), uv-bake (the palette path for voxel, lowpoly, pixel and flat-colour themes), hands (tier per theme; cartoon uses the 4-finger variant).
- Checks: `npm run validate` fails when a theme file misses a row or has them out of order, a word belongs to two themes, the VFX table or the audit presets miss a theme, an old `style.md`, `vfx-styles.md` or `templates/styles/` path comes back, or a skill names a game engine. `tests/test_themes.py` (14 tests: theme files, routing words, bit depths, custom themes, session theme, skills folders); 51 unit tests in all. The Blender smoke test checks every new tool, the session's `theme.md` and `audit_fx_style.py` on a sheet for every theme: 164/164 on Blender 5.3.1 and 5.2.6 LTS.

## 4.2.0
Phase 1 of the upgrade plan: a reference picture becomes a car that matches it.
- blender-ref is now the same-car pipeline. It measures each orthographic view (`ref_measure`: mask from transparency, background colour, an outline or a mask file; metres per pixel from one real size; landmarks such as wheel centres; scale cross-checks), adds the pictures and matching ortho cameras (`ref_setup`), builds a blockout from the side, front and top outlines (`mesh_from_silhouettes`, with wheel-arch cutouts and wheels), and scores it per view (`render_mask_compare`: silhouette IoU, gates [START] SIDE 0.92 and FRONT/TOP 0.88, where it sticks out or falls short, diff images).
- Smooth body: `mesh_loft_sections` lofts an all-quad cage through the blockout's cross-sections, with a vertex on the roof and sill corners of every section, quad-grid caps, and a SubD fitted so its surface passes through the blockout. Arches are filled for the loft (`fill_cutouts=True`) and cut back in with live Booleans.
- Tested on three test cars (sedan, sports car, pickup) built in Blender from lofted sections and drawn as side (facing right, white windows), front (transparent) and top (facing left) pictures. The blockout scored 0.983 to 0.999 IoU and the smooth body 0.961 to 0.984 in every view, all on the first loop, on Blender 5.3.1 and 5.2.6 LTS. Measured wheel centres were within 5 mm and tyre radii within 2 mm of the truth. These pictures are clean renders; real photos and hand-drawn blueprints may need `polygon_px` or `mask_path` for a clean mask.
- Known limits: a blockout built from outlines cannot show a hollow that no view shows (an open pickup bed comes out solid up to the rails), and the smooth body can show slight ripples on flat panels such as the hood.
- AI meshes, made only when the user asks for Tripo or Meshy: `mesh_reduce_to_budget` cuts a mesh to a tri budget, keeping UVs and a hidden original to bake from (a 16,128-tri test mesh went to 1,960 tris with outline IoU of at least 0.997 against the original). `material_recolor` changes hue, saturation and value, tints, replaces a colour, or splits faces into flat paintable parts by texture colour.
- Decisions applied: the style follows the reference picture or the prompt; the kit models first and `creation_mode` now defaults to `procedural`; sound is out of scope, and the router says so.
- `variants/vehicles.md` in blender-model rewritten: starting proportions per body type [RECALLED], part order, game vs film rules.
- 38 MCP tools and 35 native handlers (7 new). Blender smoke test 130/130 on Blender 5.3.1 and 5.2.6 LTS.

## 4.1.0
Phase 0 of the upgrade plan: quick fixes for routing, speed and correctness.
- Routing: the Skill Gateway now reads `skills/blender/references/intents.md` (the built-in table is only a fallback) and decides a creation request by its head. "Make a car with clean topology" goes to blender-model, with topology returned in `also_mentioned`; tri budget, engine, style and target mode come back as `constraints`. In 4.0, 9 of 10 car prompts went to the wrong skill.
- References: `has_reference` and English/Indonesian cues ("like this picture", "kayak gambar ini") send the request to blender-ref first, with `next_skill` for after. The camera row (10b) is now in the gateway, and sound-effect requests get a plain "blender-kit does not make sound" (row 18) instead of a wrong skill.
- Faster flow: gateway mode defaults to `balanced` (was `strict`); `ask_mode` defaults to `when_needed`. Skills show a blockout with screenshots before asking anything, ask at most one question, and label assumed answers [ASSUMED]. In balanced rigor, PASS stages may run on in one turn until the first FAIL. `stage_decisions` and strict mode still exist.
- Reference setup rewritten: image empties made with the data API at real scale (works headless, unlike `empty_image_add`), matching ortho cameras, and a silhouette check (IoU, gates [START]: side 0.92, front/top 0.88). In Blender 5.3.1 a sedan-sized box scored 0.643 against a traced blockout's 0.998; `audit_visual_match` passes both, so blender-model now runs both.
- Operator checks: `hasattr(bpy.ops.<mod>, name)` is always True, so `scene_info.py`, bpy-recipes R9 and blender-vfx-sim now use `op_exists()` (`get_rna_type()`). Cell Fracture is not bundled in Blender 5.3; the VFX notes say to install the extension.
- Holding loops default to 8% of the adjacent edge (`offset_percent`), so a 0.1 m and a 4.6 m part get the same corner. The old fixed 0.02 m gave 20%, 2% and 0.44% on 0.1, 1 and 4.6 m cubes. `offset` in metres still works; `mesh_bmesh_edit` gains `offset_type`.
- Tripo moved to API v3: `/v3` base URL, required model id (default `v3.1-20260211`; V2-era ids such as the retired `v2.5-20250123` are replaced with a notice), local images uploaded through `/v3/files`, multi-view from `image_paths` (front plus at least one more), data URIs rejected.
- Meshy moved to API v2 for images: `image-to-3d` and `multi-image-to-3d` (1 to 4 views), `texture_model` (default `meshy-7`), `target_polycount`, status from `/openapi/v2/tasks/{id}`. Text-to-3D keeps its own routes. Add-on model list: latest, meshy-7.5, meshy-7.1, meshy-6 (deprecated).
- Repo: `npm run sync` regenerates `docs/blender/` (the sample project, which had a 4.0 offline bundle of 829 lines instead of 3701, an old `config.md` and an `audit_anim.py` that passed an open loop) and the `AGENTS.md` block from the templates. blender-setup now copies per-asset templates to `docs/blender/templates/`, where the skills look for them. `npm run validate` fails on docs drift, a version mismatch or a missing changelog entry. Version 4.1.0 everywhere (`plugin.json` said 3.0.0).
- Tests: new `tests/test_phase0.py` (33 routing prompts, intents.md parity, Meshy v2 and Tripo v3 requests with mocked HTTP, holding-loop defaults); headless smoke test 117/117 on Blender 5.3.1, including holding loops at 0.1 m and 4.6 m. The Meshy and Tripo calls were not run against the live APIs.
- Versions 1.0 to 4.0 shipped without changelog entries; see the git history.

## 0.3.0
- Visual builds: 9 original diagrams generated from the kit's own data by `tools/make_figures.py` (pipeline, verified quad loop transitions with subdivision, joint loops, rig-ready zones, finger tiers, hand layout, 12 camera moves, VFX life curve + layers, VFX style comparison). The script verifies the transition meshes (all quads, convex, exact area, manifold, valence 3-5, parity) and checks the hand numbers against the docs.
- Fixed: Ultra hand tier numbers were wrong (missing base ring); now 26 / 18 / 122 tris, hand 142-162. Caught by the new doc check.
- transition-patterns.md rewritten from verified constructions + block grammar + parity rule (N + M + left + right even).
- Less rigid: `rigor` (strict, balanced, flex), waivers with accepted-risk reporting, adaptive skip rules and quick path, 3 blockout options when there is no reference.
- New build-guide.md with cards for prop, character, hands, fix, VFX, camera. Router prints the plan card for a new asset.

## 0.2.0
- New skill blender-camera: shot list, shot sizes/angles/lenses, 15 camera moves (static, pan, whip pan, tilt, push in, pull out, zoom, dolly zoom, roll, tracking/truck, arc, boom/crane, handheld, bird's-eye), turntable/hero/VFX showcase, audit_camera, camera_rig.py.
- VFX: style axis (realistic, stylized, lowpoly, voxel) via reference/vfx-styles.md, 20-effect cookbook with layers and timing, realistic simulation path, audit_fx_style.py (life curve, soft alpha, palette, frame range), layers table in the FX spec, `fx=` argument.
- Engine profiles gained a Camera section (FOV convention, cinematic tool); router gained mode `cam` and intent row 10b; QA gates for camera and FX style.
- Tested with mocks: dolly-zoom math, FOV formulas, audit_fx_style. Not tested in Blender: camera_rig.py, audit_camera.py.

## 0.1.0
- 20 skills: router (intent switching + state), setup, diagnose, ref, model, topology, topology-fix, retopo, hands, uv-bake, material, rig, animate, vfx (+mesh, flipbook, texture, sim), qa, export.
- Engine profiles (generic-gltf, roblox, unity, unreal, godot, web-three) as SEED data; 4 style files; shared reference docs copied to docs/blender/reference/.
- Audit scripts: mesh, topology (defect map), uv, naming, rig, anim, flipbook; helpers: scene_info, checkpoint, pack_sheet, measure_ref, export_asset.
- Tested: lint (npm run validate), Python syntax, and flipbook pack/audit + measure_ref logic with a mocked bpy.
- NOT tested: scripts that need Blender's bmesh/bpy.ops (audit_mesh, audit_topology, audit_rig, audit_anim, audit_uv, export_asset, scene_info). Run evals/cases.md section F first.
