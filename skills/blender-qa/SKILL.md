---
name: blender-qa
description: "Use when checking work before it is exported or rendered, or when asked \"is it ready?\", audit, review, QA, cek - objects (geometry, topology, UV, match with the reference, theme), rigs, animation, effects, scenes, light, cameras, films and finished renders. Runs the audits, looks at pictures from the needed sides and records a SHIP or NO-SHIP verdict."
---
# QA (audits + looking + verdict)

## Requires
`state.md`; all earlier stages PASS (no STALE). The picture tool (`look`) via MCP, or pictures from the user in script mode.

## Inputs
Name | type (`object` / `char` / `hands` / `hair` / `face` / `anim` / `fx-mesh` / `fx-flipbook` / `fx-chunks` / `sim` / `scene` / `light` / `camera` / `film` / `render` / `sprites`) | `target_mode`.

## Steps
1. GATES: read `references/gates.md` for the type and the active `target_mode`; list the required audits.
2. RUN THE AUDITS with explicit names, never on a selection:
   - Objects: `audit_run_isolated(audit_type="all", target_objects=[...], target_mode=..., budget=...)`, then `audit_type="uv"`, `"naming"`, `"anim"` as gates.md asks.
   - Scene and film: `audit_run_isolated(audit_type="scene")` (shots, light, missing files, sizes, unbaked physics). Single shots: `camera_shot(action="audit", name="all")`.
   - Renders: `render_output(action="status", name=...)`: `pass`, `warnings`.
   - Script mode, or a single number: `docs/blender/scripts/audit_mesh.py`, `docs/blender/scripts/audit_topology.py`, `docs/blender/scripts/audit_visual_match.py`, `docs/blender/scripts/audit_uv.py`, `docs/blender/scripts/audit_naming.py`, `docs/blender/scripts/audit_rig.py`, `docs/blender/scripts/audit_anim.py`, `docs/blender/scripts/audit_flipbook.py`, `docs/blender/scripts/audit_fx_style.py`, `docs/blender/scripts/audit_camera.py`.
3. PICTURES per `references/screenshot-angles.md`: objects `look(mode="angles", views=["front", "right", "back", "three_quarter"], shading="material")` and `shading="wireframe"`; films and scenes `look(mode="shots", shading="rendered", frame_count=3)`; movement `look(mode="frames")`. Save to `<session_dir>/assets/<asset>/screens/qa_*.png`.
4. COMPARE WHAT YOU SEE, in this order, and write one line per point:
   1. With a reference: outline (`render_mask_compare`), colours and lines inside it (`ref_compare_look`), proportions, the three details a person would notice first. Without one: every noun and adjective of the brief - is it in the picture?
   2. Size and contact: nothing floats, sinks or cuts through something else; people, doors and furniture fit together.
   3. Surface: no white or black patches, no stretched or mixed-up textures, no streaks.
   4. Theme: `look_apply_theme(theme=<theme>, obj_names=[...], action="check")` when the brief asks for the look; read the theme's Audit overrides row before counting a finding.
   5. Film: is the story readable without words, does every shot have its purpose, do light and direction match between cuts?
5. TOPOLOGY by target: `film_cinematic`: ngons 0, quads on curved surfaces, `SUBSURF` live. `game_realtime`: ngons 0, `tris <= budget`, `poles_near_joints == 0`. Real-time: `mesh_optimize(objects=[...], dry_run=true)` must save less than 10 percent, else NO-SHIP to blender-topology step 5. No tri budget for something that is only rendered.
6. DEFECTS: classify per `references/verdict-template.md` section 2 (blocker, major, minor).
7. VERDICT: SHIP only with zero blockers and zero majors; minors listed. Else NO-SHIP with the route for each defect.
8. RECORD: write the verdict block (`references/verdict-template.md` section 1) to `<session_dir>/assets/<asset>/qa.md`; update the `assets.md` row and `state.md`.

## Hard rules
| Rule | Detail |
|---|---|
| Read-only | QA runs with `agent_role="auditor"` on explicit `target_objects` and changes nothing |
| Fresh audits | every required audit runs in this QA pass |
| Numbers | every pass/fail cites a JSON value |
| Look yourself | an audit pass without looking at the pictures is not a verdict: audits measure, they do not see |
| Blockers | any audit fail, budget overrun of a real-time file, STALE stage, missing file, black or frozen frames |
| No self-approval | do not edit thresholds to make something pass |
| Waivers | `state.md` waivers are listed in the verdict as accepted risk; a WAIVED gate is never reported as PASS |

## Done when
`qa.md` written with the verdict; `assets.md` and `state.md` updated; each defect has a routed fix.

## On fail
| Failure | Action |
|---|---|
| An audit or the picture comparison fails | route per `routes.md` section 5 (blender router), repair only that, run the same audit again |
| Pictures cannot be made | script mode: ask the user for them; verdict stays NO-SHIP until received |
| Stage STALE | re-run that stage's audit first |

## Next
SHIP -> blender-export (file) or blender-render (picture, film). NO-SHIP -> the first routed fix skill.
