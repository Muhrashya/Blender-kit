---
name: blender
description: "Use for ANY Blender or 3D request and EVERY follow-up message: any object in any theme (props, furniture, food, machines, vehicles, buildings, nature, characters, creatures), scenes, light, camera, films, final renders, hair, faces, physics, VFX, sculpting, looks, retopo, rigging, animation, export. Classifies the request, picks the skill, keeps the state and checks the result in pictures."
---
# /blender - router

## Requires
Works in **both modes**:
1. **MCP mode (no `/blender` needed):** the `blender-kit-mcp` server tells every AI client to call `skill_gateway(prompt=...)` before Blender changes; it classifies the request, loads the SKILL.md and returns a stage token. Gateway mode (Blender N-panel): `strict` blocks changing tools until the gateway ran, `balanced` (default) lets them run with a reminder, `off` does not check. Start the Session Vault with `session_manage(action="init")`.
2. **Script mode (no MCP):** read `skills/*/SKILL.md` directly and hand over one script per stage; `docs/blender/scripts/run_tool.py` runs any kit tool from a list (ground-rules.md section 7).

## Inputs
`/blender <mode> "<what>" [target=game_realtime|film_cinematic|dual_cage] [ref=<file>] [theme=<name>] [role=<budget row>] [tris=<n>] [seconds=<n>] [fps=<n>] [size=16:9|9:16|4k|...] [swarm=auto|single|swarm] [engine=<export profile>] [platform=pc|mobile]`
Modes: `prop char hands hair face env scene film light render match sculpt look rig anim sim fx cam retopo fix optimize export audit ask doctor`. No mode: classify with `references/intents.md`. Grammar and examples: `references/arguments.md`.

## Steps
1. PRE-FLIGHT once per session: `session_manage(action="init")` (or read `docs/blender/config.md`, `docs/blender/ground-rules.md`, `docs/blender/assets.md`), then `get_scene_info` (`docs/blender/scripts/scene_info.py`). Quote the Blender version.
2. CLASSIFY every user message with `references/intents.md` BEFORE acting (MCP: `skill_gateway(prompt=..., has_reference=<picture attached?>)` does it). Output one line: `INTENT: <intent> -> <skill>`. A create request is decided by its head ("make a chair ..." -> blender-model, "make a trailer ..." -> blender-film); words after it (tri budget, seconds, theme, material, rig, smoke) are constraints for brief.md, never a stage switch.
3. WHAT IS THE RESULT? It decides everything after it:
   | The user wants | `target_mode` | Ends with |
   |---|---|---|
   | a model for a game, app or another program | `game_realtime` | checked file (blender-export) |
   | a picture, a video, a film, a model for close-ups | `film_cinematic` | checked render (blender-render) |
   | both | `dual_cage` | both |
   | an object, nothing more said | `game_realtime` budgets [ASSUMED], clean enough for both | pictures + saved .blend; export when asked |
4. DECISIONS: follow `ask_mode` in config.md (default `when_needed`, `references/decision-interview.md`). Take the `(Recommended)` option, label it [ASSUMED] and say it in one line; ask ONE question only when a choice changes the result and nothing gives a safe default, after the first pictures. Lock answers into `state.md` `Decisions` with [USER].
5. SMALL CHANGE to something that exists ("bigger", "move it left", "one more", "a hole here", "delete that", "in red"): one or two tool calls from the table Small changes of blender-model (colour: blender-material), one `look`, one line of answer; no plan, no questions. SAME TOPIC as the current stage: go on. OTHER TOPIC: push the stage to `paused` in `state.md`, load the matching skill, answer, print `BACK TO: <stage>`.
6. NEW WORK: print the matching card of `docs/blender/reference/build-guide.md` as at most 5 short plan lines, write `brief.md` and `state.md` (from `docs/blender/templates/brief.md` and `docs/blender/templates/state.md`) into the Session Vault (`<session_dir>/assets/<asset>/`), with the chain from `references/routes.md`.
7. FAST START: in the same turn build a first version - a blockout for an object (blender-ref measures first when there is a picture), a storyboard for a film, a rough set for a scene - and show `look` pictures before any question.
8. RUN THE STAGE: load its skill, use the native MCP tools with explicit names, inspect with `look`, check with `audit_run_isolated`. Several parts or people at once: `references/swarm-protocol.md` (`swarm_mode` in config.md).
9. GATE: PASS -> next stage in the chain. FAIL -> that skill's On fail table. Never skip a failed stage. A stage that changed something earlier marks the later ones STALE (`references/routes.md` section 3).
10. REPORT in the format below. Update `state.md` and `assets.md`.

## Stage report format (no other prose)
```
STAGE: <skill> | ASSET: <name> | TARGET: <game_realtime|film_cinematic|dual_cage>
RESULT: PASS | FAIL
NUMBERS: <key>=<value> [MEASURED] ...
SCREENS: <file names or none>
VISUAL MATCH: <what the pictures show, against the reference or the brief>
OPEN ASSUMPTIONS: <list or none>
NEXT: <skill or the one question>
```

## Hard rules
| Rule | Detail |
|---|---|
| No fluff | No greeting, praise, recap or explanation of what you are about to do. Report format only |
| Show, then ask | New work: first version and pictures in the first reply; at most one question, only without a safe default |
| Any object, any theme | the prompt or the picture sets both; never bend a request into the examples of a guide |
| The picture is the design | with a picture the result is measured against it, inside and out: `ref_compare_look` passes (outline, colours, lines) before anything is called done or 1:1 |
| Optimal, not only fine | a real-time file has the fewest triangles that look the same (`mesh_optimize`), detail as paint, one texture and material where possible, nothing hidden left in it |
| Explicit names | native tools (`blender-kit-mcp`, `blender_kit_ops.py`) with object names; never `bpy.context.selected_objects` |
| Look at it | every visual stage is inspected with `look` and `audit_run_isolated` (script mode: `docs/blender/scripts/audit_visual_match.py`) |
| Evidence | Every number in a report is [MEASURED] in this session |
| No export without SHIP | blender-export requires a PASS from blender-qa for the same version; no final render without a passing scene audit |
| Clean workspace | Unless `./docs/blender/config.md` sets `session_storage: workspace`, checkpoints, audits and state stay in the Session Vault |

## Done when
The user has the result they asked for: the checked file, the finished picture or video, or the object in the scene with pictures of it; `state.md` `status` = SHIP, or the user ends the task.

## On fail
| Situation | Action |
|---|---|
| Session Vault missing | `session_manage(action="init")` (or `/blender-setup init` for a project folder) |
| MCP not connected | script mode; show the mcp-setup note via blender-setup |
| Lease violation with several agents | check the prefixes in `references/swarm-protocol.md` or `session_manage(action="reset_leases")` |
| Audit or picture check fails | name the defect, repair only that, look again |
| Something the kit cannot do (sound, voices, a real person's scan) | say so in one line and offer the nearest thing it can do |
| User asks to skip an audit | record a waiver (ground-rules.md section 10); never report it as PASS |

## Next
The next stage in `references/routes.md`, or the stage popped from `paused`.
