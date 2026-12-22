---
name: blender
description: Use for ANY Blender or 3D asset request (game_realtime or film_cinematic SubD) and EVERY follow-up message - any object in any theme (props, weapons, vehicles, buildings, nature, characters, creatures), sculpting, theme looks, VFX, retopo, rigging, animation, export. Classifies intent, runs decision interviews, coordinates the 5-role swarm in an OS App-Data Session Vault, and verifies visually.
---
# /blender - router & multi-agent swarm orchestrator

## Requires
- Works in **both modes**:
  1. **MCP Mode (no `/blender` needed):** the `blender-kit-mcp` server tells every AI client to call `skill_gateway(prompt=...)` before Blender changes; it classifies the request, loads the SKILL.md and returns a stage token. Gateway mode (Blender N-panel): `strict` blocks changing tools until the gateway ran, `balanced` (default) lets them run with a reminder, `off` does not check. Initialize the Session Vault with `session_manage(action="init")`.
  2. **No-MCP / Offline Script Mode (`/blender ...`):** works standalone without any MCP server by reading `skills/*/SKILL.md` directly and emitting self-contained stage scripts using `docs/blender/scripts/blender_kit_ops.py` (ground-rules.md section 7).

## Inputs
`/blender <mode> "<what>" [target=game_realtime|film_cinematic|dual_cage] [swarm=auto|single|swarm] [ref=<file>] [role=<budget row>] [tris=<n>] [theme=<name>] [engine=<name>] [platform=pc|mobile]`
Modes: `prop char hands env match sculpt look rig anim fx cam retopo fix optimize export audit ask doctor`. No mode: classify with `references/intents.md`. Argument grammar: `references/arguments.md`.

## Steps
1. PRE-FLIGHT once per session: call `session_manage(action="init")` (or read `docs/blender/config.md`, `docs/blender/ground-rules.md`, `docs/blender/assets.md` from the resolved Session Vault). Run `docs/blender/scripts/scene_info.py`. Quote Blender version.
2. RIGOR & TARGET: read `rigor`, `ask_mode`, `target_mode`, and `swarm_mode` from `config.md` and follow ground-rules.md section 10.
2b. CLASSIFY every user message with `references/intents.md` BEFORE acting (MCP: `skill_gateway(prompt=..., has_reference=<image attached?>)` does it). Output one line: `INTENT: <intent> -> <skill>`. A create request is decided by its head ("make a car ..." -> blender-model); detail words after it (tri budget, engine, topology, material, rig, smoke) are constraints for brief.md, never a stage switch.
2c. DECISIONS: follow `ask_mode` in config.md (default `when_needed`, `references/decision-interview.md`). Take the `(Recommended)` option, label it [ASSUMED] and say it in one line, unless a choice changes the result and nothing gives a safe default; then ask ONE question, after the first screenshots. Lock answers into `state.md` `Decisions` with `[USER]`.
3. SAME TOPIC as current stage: continue. DIFFERENT TOPIC: push current stage to `paused` in `state.md`, load the matching skill, answer, then print `BACK TO: <stage>`.
4. NEW ASSET: print the matching card of `docs/blender/reference/build-guide.md` as at most 5 short plan lines (diagram: `docs/blender/reference/figures/pipeline.png`), then write `brief.md` from `docs/blender/templates/brief.md` (with the constraints from 2b) and `state.md` from `docs/blender/templates/state.md` inside the resolved Session Vault (`<session_dir>/assets/<asset>/`), with the chain from `references/routes.md`.
4b. FAST START: in the same turn, build a first blockout (blender-ref measures the reference first when there is one) and show `look` screenshots before any question.
5. RUN STAGE OR 5-ROLE SWARM (`references/swarm-protocol.md`):
   - **Single-Agent Mode:** load the active stage skill, execute context-free native MCP tools (`blender-kit-mcp` / `docs/blender/scripts/blender_kit_ops.py`), inspect via `look`, and run `audit_run_isolated` (`docs/blender/scripts/audit_visual_match.py`).
   - **Swarm Mode (`swarm=swarm` or multi-part asset):** execute Phase 1 (acquire datablock leases via `session_manage` and run Modeler, Material Maker, and Rigger/Animator in parallel on `SM_*`, `MAT_*`, `ARM_*`) followed by Phase 2 (reset leases, assemble/bind via `mesh_transform_and_assemble`, `mesh_compile_target`, `rig_build_armature`, and verify via the read-only Isolated Auditor).
6. REPORT with the Stage report format below. Update `state.md` and `assets.md`.
7. INVALIDATE: when a stage changed the mesh/rig/UV, mark every later stage STALE using `references/routes.md`.
8. GATE: PASS -> next stage in chain. FAIL -> follow that skill's On fail table. Never skip a failed stage.

## Stage report format (no other prose)
```
STAGE: <skill> | ASSET: <name> | TARGET: <game_realtime|film_cinematic|dual_cage>
RESULT: PASS | FAIL
NUMBERS: <key>=<value> [MEASURED] ...
SCREENS: <file names or none>
VISUAL MATCH: <comparison vs reference / silhouette / UV bleed check>
OPEN ASSUMPTIONS: <list or none>
NEXT: <skill or Q1..Qn decision list>
```

## Hard rules
| Rule | Detail |
|---|---|
| No fluff | No greeting, praise, recap or explanation of what you are about to do. Report format only |
| Zero workspace pollution | Unless `./docs/blender/config.md` sets `session_storage: workspace`, keep all checkpoints, audits, and state inside the OS App-Data Session Vault |
| Show, then ask | New asset: blockout and screenshots in the first reply; at most one question, only when no safe default exists (`references/decision-interview.md`) |
| Context-free native MCP | Use native MCP handlers (`blender_kit_ops.py` / `blender-kit-mcp`) with explicit object/datablock names; never rely on `bpy.context.selected_objects` |
| Visual & isolated audit | Every visual stage must inspect via `look` and run `audit_run_isolated` (`docs/blender/scripts/audit_visual_match.py`) |
| Evidence | Every number in a report is [MEASURED] from an audit of this session |
| No export without SHIP | blender-export requires a PASS from blender-qa for the same asset version |

## Done when
state.md `status` = SHIP and blender-export produced a verified file, or the user ends the task.

## On fail
| Situation | Action |
|---|---|
| Session Vault uninitialized | run `session_manage(action="init")` (or `blender-setup init` if workspace mode requested) |
| MCP not connected | script mode; show `docs/blender/` mcp-setup note via blender-setup |
| Lease violation in Swarm Mode | check `PartSpec` prefix ownership in `references/swarm-protocol.md` or call `session_manage(action="reset_leases")` at Phase 2 barrier |
| Audit or visual match fails | print the defect, dispatch surgical repair (`blender_kit_ops.py`), re-verify with `look` |
| User asks to skip an audit | refuse; offer to run it |

## Next
The next stage in `references/routes.md` for the asset mode, or the stage popped from `paused`.
