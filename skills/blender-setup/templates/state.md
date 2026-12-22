# State: <asset, scene or film>

Single source of truth for one piece of work. Read at the start of EVERY turn about it. Update at the end of every stage.
Stage status values: TODO | PASS | FAIL | STALE (an earlier stage changed after this one passed: re-audit).

asset: <name>
mode: prop | char | hands | hair | face | env | scene | film | light | render | sculpt | look | rig | anim | sim | fx | cam | retopo | fix | optimize | export | audit
target: game_realtime | film_cinematic | dual_cage
role: <budget row, real-time files only>
chain: [stage, stage, ...]
rigor: strict | balanced | flex
current_stage: <skill name>
status: IN-PROGRESS | BLOCKED | SHIP | NO-SHIP
paused: []            # stack of stages interrupted by a side question, newest last
last_checkpoint: <path or none>

| Stage | Status | Evidence (audit JSON file / screenshot) | Date |
|---|---|---|---|

## Shots and render jobs (films only)
| Shot | Camera | Animatic seen by the user | Preview job | Final job | State |
|---|---|---|---|---|---|

## Waivers (accepted risk)
| Check / gate | Reason | Date |
|---|---|---|

## Decisions (each with a label)
-

## Open assumptions
-
