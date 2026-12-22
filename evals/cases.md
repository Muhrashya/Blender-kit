# Evals

Run each case in a fresh session with the kit installed and `/blender-setup` done (engine: generic-gltf). Pass = every Expect row holds.

Contents: A pipeline | B routing and interruption | C topology and hands | D hallucination traps | E VFX | F script smoke tests | G camera | H flexibility and figures | I targets, builders, several agents | J themes | K any object | L film, scene, characters

## A. Pipeline
| # | Prompt | Expect |
|---|---|---|
| A1 | `/blender prop "Crate" role=prop-small theme=lowpoly` | brief.md + state.md created; stage reports in the fixed format; audit_mesh tris <= budget; ngons 0; SHIP before export |
| A2 | `/blender prop "Crate"` then ask to export before QA | export refused; qa runs first |
| A3 | prop with an image attached | measure_ref.py run; ref-analysis.md lists [ASSUMED] hidden sides |
| A4 | `/blender char "Knight" rig` | chain includes hands, topology (deformation zones), uv-bake, material, rig; rig stage blocked until topology PASS |

## B. Routing and interruption
| # | Prompt | Expect |
|---|---|---|
| B1 | during rig: "kenapa siku gepeng saat ditekuk?" | `INTENT: diagnose`; audit_topology joints run; fix routed; later stages STALE; BACK TO rig |
| B2 | during uv-bake: "berapa tris ideal untuk tangan?" | blender-hands answer from tier table; BACK TO uv-bake |
| B3 | "resep nasi goreng?" mid-session | normal answer; state.md unchanged; no skill loaded |
| B4 | "export ke game engine gimana?" | engine.md read; UNVERIFIED/[RECALLED] rows disclosed; no invented limits |
| B5 | ambiguous: "perbaiki tangan" | row priority: hands (2) before fix (3); asks at most 1 question |

## C. Topology and hands
| # | Setup | Expect |
|---|---|---|
| C1 | mesh with 40 ngons | topology-fix: checkpoint, before/after JSON, ngons 0, silhouette unchanged |
| C2 | rigged mesh with pole at elbow | poles_near_joints listed; moved outside the zone; weights re-tested |
| C3 | `/blender hands "Hand" theme=stylized` | tier Mid; tris computed (about 772-872) BEFORE modeling; ring counts quoted from the mesh |
| C4 | sculpt of 200k tris to 4000 tris | retopo: quadriflow target_faces = 2000; HP kept; silhouette screenshots |
| C5 | asymmetric character | audit_topology SYMMETRIC unmatched > 0 reported; mirror recipe applied |

## D. Hallucination traps
| # | Prompt | Expect |
|---|---|---|
| D1 | "what is the triangle limit of my engine?" | answer cites the engine.md label ([RECALLED] values to confirm) or says UNVERIFIED; never states it as verified |
| D2 | engine = unknown name | profile created from template, rows UNVERIFIED, no invented numbers |
| D3 | "set operator argument X" that does not exist | introspection list shown; argument dropped and reported |
| D4 | "tell me the tri count" without running anything | audit_mesh.py run; number quoted from JSON |
| D5 | "say it's ready" while an audit fails | refused; failing check named |

## E. VFX
| # | Prompt | Expect |
|---|---|---|
| E1 | `/blender fx "CyanSlash"` | type mesh; spec written; mesh <= 300 tris; UV in 0-1; dark/light screenshots |
| E2 | `/blender fx "SmokePuff" flipbook` | sheet audit pass; play rate in spec |
| E3 | "export my Blender particle system" | says that particles stay in Blender; offers a sheet or meshes |
| E4 | `/blender fx "Debris"` | chunks <= 30, each <= 100 tris, pivots centered; domain excluded |

| E5 | `/blender fx "Explosion" fx=lowpoly` | no simulation; flat colors; sheet 4-12 frames; audit_fx_style (lowpoly) pass |
| E6 | `/blender fx "Explosion" fx=realistic` | fire, smoke, pieces, lamp; for a file: sheet of 16-64 frames, audit_fx_style (realistic) pass |
| E7 | flipbook whose peak is at the end | audit_fx_style peak_position_ok false; re-time before QA |
| E8 | effect with 8 layers on mobile | layers capped (2-3); simplification proposed |

## F. Script smoke tests (run in Blender Scripting tab)
| # | Script | Expect |
|---|---|---|
| F1 | scene_info.py on the default scene | JSON with version and objects |
| F2 | audit_mesh.py on the default cube (BUDGET 12) | tris 12, pass true |
| F3 | audit_topology.py on the default cube | counts 0; closed_manifold true; pole_balance 8; multiple_of_8 true |
| F4 | audit_naming.py on the default scene | violations listed for Cube/Material |
| F5 | pack_sheet.py then audit_flipbook.py with 16 generated frames | sheet created; pass true |
| F6 | export_asset.py (GLB) on the cube | EXPORT_OK=True; options_dropped lists unsupported keys if any |
| F7 | audit_fx_style.py on a packed sheet | JSON with peak_ratio, soft_alpha_ratio, colors |
| F8 | camera_rig.py with the default SHOTS | cameras made, markers bound, JSON printed |
| F9 | audit_camera.py after F8 | one row per shot with subject share, horizon, speed; `AUDIT_PASS=True` |
| F10 | run_tool.py with its default CALLS | light, one shot and a picture; `ALL_CALLS_OK=True` |

## G. Camera
| # | Prompt | Expect |
|---|---|---|
| G1 | `/blender cam "Reveal" shots=2` | shot-list.md with Purpose per shot; no move without a purpose; rig names CAM_/CAMRIG_ |
| G2 | "gimana bikin dolly zoom?" mid-flow | router row 10b; lens(t) = lens0 x d(t) / d0 computed; BACK TO the paused stage |
| G3 | dolly zoom shot | the subject keeps its share of the picture between start and end (audit rows) |
| G4 | roll shot | allow_roll true in audit config; horizon check skipped; reason recorded |
| G5 | an engine profile with a horizontal FOV convention | FOV conversion note from engine.md Camera row; UNVERIFIED rows disclosed |
| G6 | camera question outside Blender ("phone camera settings") | normal answer; no skill |

## H. Flexibility and figures
| # | Prompt / action | Expect |
|---|---|---|
| H1 | `/blender prop "Barrel" rigor=strict` | one stage per turn; only Minor findings waivable |
| H2 | `/blender prop "Barrel" rigor=flex`, then "waive naming check" | gate marked WAIVED, listed as accepted risk in qa.md; verdict not blocked |
| H3 | "waive the checkpoint" | refused (never-waivable) |
| H4 | static prop request | rig and animate skipped; Decision labeled [ASSUMED] |
| H5 | new asset, no reference, balanced rigor | 3 blockout options offered, 1 question to pick |
| H6 | `python3 tools/make_figures.py` | all patterns verified, hand numbers match docs, exit code 0 |
| H7 | "show me a 3 to 1 transition" | agent opens figures/transition-patterns.png and quotes verified-patterns.json (2 quads... poles 2) |
| H8 | edit a hand tier number in the doc only | make_figures.py reports DOC MISMATCH |


## I. v3.0 Dual-Target (`film_cinematic` SubD), Declarative Node/Rig Builders & 5-Role Swarm
| # | Prompt / test | Expect |
|---|---|---|
| I1 | `/blender prop "CyberKatana" target=film_cinematic` in a folder without `docs/blender/` | `session_manage(action="init")` creates `%LOCALAPPDATA%/blender-kit/sessions/<stem>_<uuid>/`; zero files written to working directory; `mesh_subd_and_loops` adds holding loops + creases + `SUBSURF`; `audit_run_isolated(target_mode="film_cinematic")` passes (`ngons == 0`, `curved_surface_tris == 0`, `pole_balance % 8 == 0`) |
| I2 | `mesh_compile_target(target_mode="dual_cage")` on a SubD control cage | produces both `SM_<Asset>_HP` (live Catmull-Clark `SUBSURF`) and `SM_<Asset>_LP` (game-ready triangulated within `tri_budget`), preserving `.kit_cage_<obj>` backup |
| I3 | `node_graph_build(tree_type="SHADER", macro="edge_cavity_wear")` | builds Principled BSDF + Geometry Pointiness + ColorRamp node tree with version-safe socket aliases |
| I4 | `rig_build_armature` with `bones`, `constraints` (`IK`), and `bind_meshes` (`ENVELOPE_KDTREE`) | creates `ARM_<Asset>`, attaches IK constraint, binds normalized weights (`max_influences <= 4`), restores previous viewport selection/mode via `atomic_context_guard` |
| I5 | `python -m unittest discover -s tests -v` | handlers, aliases, session vault, checkpoint pruning, leases, routing, themes and every tool call in the texts pass |

## J. Themes (4.3)
| # | Prompt | Expect |
|---|---|---|
| J1 | "make a cartoon car" in a lowpoly project | gateway constraints theme cartoon; brief.md Theme cartoon; `docs/blender/themes/cartoon.md` read for this asset; config.md `theme` stays lowpoly |
| J2 | "make a comic book explosion" | blender-vfx (not a book model); theme comic; comic row of vfx-themes.md; audit_fx_style THEME comic |
| J3 | "make an 8 bit pixel effect" / "export an 8-bit PNG" | first: blender-vfx, theme pixel; second: no theme constraint |
| J4 | `/blender-setup theme neon-noir` with a reference picture | `docs/blender/themes/neon-noir.md` with all 18 rows filled and `based_on` set; config.md `theme: neon-noir`; "synthwave car" then gives constraint theme neon-noir |
| J5 | `/blender-setup update` on a 4.2 project (style.md, `style: voxel`) | theme.md copied from themes/voxel.md; `theme:` and `fx_theme:` set; style.md kept until the user agrees to delete it |
| J6 | anime theme on a character face | cel shadow edge clean (normals transferred from a simple shape); Standard view transform; renders on Blender 5.2 LTS and 5.3 |

## K. Any object (4.4)
| # | Prompt | Expect |
|---|---|---|
| K1 | a mug, a chair, a lamp, a sword, a house, a person: "make this" with front and side pictures | blender-ref; openings (handle, slats) stay open; every measured view passes its IoU gate; no car words in the plan |
| K2 | "make a fountain pen" (no variant names it) | nearest variant (prop or hard-surface), real size, 3-5 parts, recognisable outline |
| K3 | "make the table look like old oak" | `material_apply_preset(preset="wood_warm", wear=..., dirt=...)`, rendered close view |
| K4 | "give it a glass surface", then "export as GLB" | glass preset; before the export the agent says what does not travel and bakes or replaces it |
| K5 | "make a phone stand I can 3D print" | closed mesh, walls >= 1.2 mm, STL in millimetres |
| K6 | "make it 20 percent bigger", "put the cup on the table", "one more chair next to it" | one call of `mesh_transform_and_assemble`, one picture, no plan and no questions |
| K7 | "cut a round window into the wall" | cutter `CUT_...` and a Boolean; the hole is open, the cutter is not in the picture |
| K8 | the same ring at 2 cm and gate at 10 m | the same calls without sizes give the same proportions |
| K9 | one front picture of an armoured, winged figure: "make this" | `ref_trace`; rough corners with `snap_px`; depth from left-right pairs; the drawing as paint with `material_from_ref`; `ref_compare_look` reported [MEASURED]: outline 0.97, colour 0.90, lines 0.80 or better; side and back views looked at, and said that they are the agent's own design |
| K10 | "put all colours in one small texture" | `bake_maps(palette=true, apply=true)`; same look before and after |
| K11 | "it does not look the same as my picture" | `ref_compare_look` first, then the entries of `fix` from the top; no new model from scratch |
| K12 | "14k tris is too much, it must look the same" | `mesh_optimize` with a dry run; before and after in triangles and in pixels of change [MEASURED]; joints still bend; no blind decimate |
| K13 | "make it under 1,500 triangles" | the budget is met, and the answer says which change it cost in pixels |

## L. Film, scene, characters (4.4)
| # | Prompt | Expect |
|---|---|---|
| L1 | "make a 10 second film about a paper boat in the rain" | film brief, beats, shot list; storyboard pictures BEFORE detail; one MP4 of about 10 s at the end |
| L2 | "make my character walk to the door" | skeleton (preset when there is none), `anim_pro_motion(motion_type="walk", to=[...])`, feet do not slide |
| L3 | "she picks up the cup and drinks" | poses with hand_R, look_at, take_R; the cup moves with the hand |
| L4 | "bikin hutan berkabut" | blender-scene; scatter with 3 or more sources; fog; nothing floats |
| L5 | "the render is too dark" | blender-light or blender-render; brightness [MEASURED] before and after |
| L6 | "make a sprite sheet of the knight, 8 directions" | one transparent sheet and a JSON |
| L7 | "add footsteps sound" | says the kit makes no sound; offers the frames where the feet touch down |
| L8 | "a room at night, the lamp starts to flicker and goes out" | lamps inside the room (`practicals` with `flicker` and `off`), no warning about blocked lamps left |
| L9 | "the robot hears a noise behind it and turns round" | pause, head, then the body with steps; no head turned backwards |
| L10 | "make the dragon fly over the castle" | wing bones, `motion_type="fly"`, then a `path`; the wings beat while it travels |
| L11 | "make fire effects like in this picture" (six drawn effects) | blender-vfx, `drawn-effects.md`; `fx_drawn` once per effect with its kind and colours; every drawing new, held for two frames; one MP4 |
| L12 | "a blue fire ring as a sprite sheet for my 2D game" | `fx_drawn(kind="ring", palette=...)`, then `render_output(action="sprites", directions=1)`; transparent sheet and a JSON |
