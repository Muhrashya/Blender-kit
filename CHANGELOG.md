# Changelog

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
