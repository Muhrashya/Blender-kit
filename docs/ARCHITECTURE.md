# Architecture

Contents: 1 layers | 2 skill graph | 3 contracts | 4 state machine | 5 invalidation and failure routes | 6 anti-hallucination design | 7 file ownership | 8 handlers | 9 renders in a second Blender | 10 figures and flexibility

## 1. Layers
| Layer | Skills | Job |
|---|---|---|
| Intelligence | blender (router), blender-diagnose, blender-setup | classify every message, keep state, answer side questions with checks, configure the project |
| Shape | blender-ref, blender-model, blender-sculpt, blender-hands, blender-topology, blender-topology-fix, blender-retopo | picture analysis, base mesh, forms, clean topology, repair |
| Surface | blender-uv-bake, blender-material | UVs, baking, real surfaces, theme looks |
| Life | blender-rig, blender-animate, blender-hair, blender-face | skeleton, movement, acting, hair, expressions |
| Nature and effects | blender-vfx, -vfx-mesh, -vfx-flipbook, -vfx-texture, -vfx-sim | effects, physics, weather |
| Picture | blender-film, blender-scene, blender-light, blender-camera, blender-render | story to shots, sets, light, cameras, frames, video, sprite sheets |
| Delivery | blender-qa, blender-export | verdict, files for other programs |

## 2. Skill graph
```
                               /blender  (router + state)
          object                        |                          film or scene
   ref -> model -> sculpt?              |              film: brief, beats, shot list
            |                           |                          |
      topology / retopo                 |              scene (rough) -> camera (storyboard: the user sees it)
            |                      diagnose                        |
      uv-bake -> material          answers and         objects and characters the shots need (left side)
            |                      routes to any                   |
      rig -> hair, face -> animate    skill            light -> animate, vfx, vfx-sim
            |                                                      |
            +------------------------- qa -------------------------+
                          SHIP: export (file) or render -> edit (video)
                          NO-SHIP: the fixing skill (routes.md section 5)
```

## 3. Contracts (every SKILL.md has the same 7 sections)
| Section | Meaning |
|---|---|
| Requires | files and PASS states needed before it may run |
| Inputs | what it needs from the user or state |
| Steps | numbered procedure |
| Hard rules | table of non-negotiables |
| Done when | measurable gate |
| On fail | failure -> action or skill |
| Next | handoff |

## 4. State machine
Per asset, scene or film: `state.md` in the session vault (or `blender-out/<asset>/`). Stage status: TODO -> PASS | FAIL; a PASS becomes STALE when an earlier stage changed. Work status: IN-PROGRESS -> SHIP | NO-SHIP | BLOCKED. The router reads state.md every turn and pushes interrupted stages on `paused`.

## 5. Invalidation and failure routes
Defined in `skills/blender/references/routes.md`: section 3 (what becomes STALE), section 4 (gates), section 5 (which skill repairs what). Example: topology-fix changes the mesh, so uv-bake, material, hands, rig, face, hair, animate, simulation bakes, qa, export and render become STALE.

## 6. Anti-hallucination design
| Mechanism | Where |
|---|---|
| Evidence labels ([MEASURED], [DOC], [RECALLED], [START], [ASSUMED], [UNVERIFIED]) | ground-rules.md, every report |
| Audit scripts and tools produce the numbers | `audit_run_isolated`, `docs/blender/scripts/` |
| The agent looks at pictures, not only at numbers | `look`, blender-qa step 4 |
| Unknown words are errors | a wrong preset, view, motion or audit name returns the list of valid ones, never a silent default |
| Texts and tools cannot drift apart | `tests/test_skill_calls.py` checks every tool call written in a skill: tool, parameter and value |
| Facts about other programs are data | export profiles, UNVERIFIED rows disclosed |
| State file survives long chats | state.md |

## 7. File ownership
| Path | Owner | Overwritten by update? |
|---|---|---|
| skills/** | kit | yes (npx skills update) |
| docs/blender/scripts, ground-rules.md, reference/ | kit copy | yes (blender-setup update) |
| docs/blender/config.md, engine.md, theme.md, assets.md | project | never |
| blender-out/** | project | never |

## 8. Handlers
`mcp/blender_kit_mcp/__init__.py` holds the MCP tools (text for the AI, parameters). Each sends one JSON command over TCP to the add-on in Blender, which calls a `kit_*` handler from `handlers/`. The same handlers are bundled into one file, `docs/blender/scripts/blender_kit_ops.py`, for work without the MCP (`run_tool.py`). A command may take 90 seconds, so long work is cut into steps (physics bakes) or moved out (renders).
| File | Handlers for |
|---|---|
| session_store, audits, vision_inspect | state, checks, pictures |
| modeling_subd, outline_shapes, target_compile, node_graphs, reference_match, object_pipeline | meshes, plates from outlines, export, node graphs and baking, picture matching, sculpt, theme looks, object motion |
| surfaces | real materials |
| rigging_anim, body_motion, hair_face | skeletons, weights, walking, flying and poses, hair, faces |
| picture_trace, picture_look | reading a drawing into regions with exact corners, comparing outline, colours and lines, the picture as paint |
| mesh_diet | the fewest triangles that look the same |
| film_scene, physics_sim, render_jobs | scatter, light, cameras, physics and weather, renders and editing |
| drawn_fx | fire, smoke, bursts and slashes drawn picture by picture |
| ai_extensions | optional Meshy and Tripo |

## 9. Renders in a second Blender
`render_output` saves a copy of the scene and starts a second Blender without a window (factory settings, so no second MCP server). It writes one picture after the other and a small progress file. The window stays free, a stopped job goes on where it was, a render that outlived a closed Blender is found again by its sign of life, and black, blown-out, empty or frozen frames are reported.

## 10. Figures and flexibility
- Diagrams live in `skills/blender-setup/templates/reference/figures/` (copied to `docs/blender/reference/figures/`). They are generated and verified by `tools/make_figures.py`, so pictures cannot drift from the numbers.
- Rigor modes and waivers are defined in ground-rules.md section 10; skip rules in routes.md section 6; the plan cards in reference/build-guide.md.
