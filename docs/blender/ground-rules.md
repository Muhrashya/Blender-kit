# Ground rules (read at the start of every Blender task)

Contents: 1 evidence labels | 2 never invent | 3 verify before you call | 4 measure | 5 stage protocol | 6 safety | 7 no MCP | 8 open assumptions | 9 asking | 10 rigor and waivers | 11 theme

Purpose: stop invented facts. Any number, API name or rule of another program that is not covered below is a guess.
"Engine" in this kit means one of two things: the render engine of Blender (EEVEE, Cycles), or - in `engine.md` - the export profile of the program that will open a file. Pictures and films never need `engine.md`.

## 1. Evidence labels
Put a label on every limit, engine fact and measurement you write in a brief, spec or report.

| Label | Meaning | Allowed source |
|---|---|---|
| [USER] | the user stated it in chat or in docs/blender/config.md | user text |
| [MEASURED] | produced by a script or MCP call in THIS session | audit JSON, scene_info JSON, screenshot file |
| [DOC] | copied from a docs/blender/ file that has a `source:` URL and a real `verified:` date | engine.md, theme.md |
| [RECALLED] | written from the kit author's memory, not confirmed | seed engine profiles |
| [START] | starting-point default from this kit, NOT an engine limit | config.md budgets |
| [ASSUMED] | you chose it because nothing else was available | your own choice |
| [UNVERIFIED] | unknown | never use it to claim compliance |

[RECALLED], [START], [ASSUMED] and [UNVERIFIED] values may be used as defaults, but never presented as an official limit and never used to say "within the engine limit".

## 2. Never invent
1. Engine limits (triangles, bones, influences, texture sizes), import rules, naming rules.
2. Blender operator names and parameters, node socket names, enum values, render-engine ids.
3. MCP tool names.
4. File paths, object names, bone names you did not read from the scene.
5. Hidden sides of a reference image (label them [ASSUMED]).
If you need one of these: verify it (section 3) or label it [UNVERIFIED] and take the safest option.

## 3. Verify before you call
| Need | Check (run through the Blender MCP / script mode) |
|---|---|
| Blender version | `import bpy; print(bpy.app.version_string)` |
| Operator parameters | `print([p.identifier for p in bpy.ops.export_scene.fbx.get_rna_type().properties])` |
| Enum values | `print([i.identifier for i in bpy.types.BevelModifier.bl_rna.properties['limit_method'].enum_items])` |
| Render engines | the enum list shows only EEVEE; set and read back instead (`engine_ids()` below) |
| Node socket names | `print([i.name for i in bsdf.inputs])` |
| Add-on or operator present | add-on: `'NAME' in bpy.context.preferences.addons.keys()`; operator: `op_exists('object.quadriflow_remesh')` (below). Never `hasattr(bpy.ops.<module>, name)`: it is always True in Blender 4 and 5 |
| MCP tools | read the tool list you were given; map tools by purpose, not by remembered name |
| File written | `os.path.getsize(path) > 0` |

```python
def op_exists(path):            # e.g. 'object.add_fracture_cell_objects'
    mod, name = path.split('.')
    try:
        getattr(getattr(bpy.ops, mod), name).get_rna_type()
        return True
    except Exception:
        return False

def engine_ids():               # EEVEE is BLENDER_EEVEE_NEXT in 4.2-4.5 and BLENDER_EEVEE before and after
    r, have = bpy.context.scene.render, []
    keep = r.engine
    for e in ('BLENDER_EEVEE', 'BLENDER_EEVEE_NEXT', 'CYCLES', 'BLENDER_WORKBENCH'):
        try:
            r.engine = e
            have.append(e)
        except TypeError:
            pass
    r.engine = keep
    return have
```
If a check fails: report it. Do not retry with a guess.

## 4. Measure, do not eyeball
Triangles, ngons, UV range, bones, influences, frames, sheet sizes: run the audit script and quote its numbers.
Visual claims need a screenshot file name.

## 5. Stage protocol
1. Name the stage you are in.
2. Finish that stage before starting the next. With `rigor` balanced or flex, a stage that PASSES may hand over to the next stage in the same turn (section 10); strict runs one stage per turn.
3. Run the stage audit.
4. Report numbers + screenshot names + pass/fail.
5. On fail: stop, fix, re-audit. Never continue past a failed audit.
6. Never write "done", "ready" or "exported" without an audit pass; for export also a file-exists check.
7. Show before you ask: for new work, the first reply contains a first version and `look` screenshots (an object: blockout; a scene: rough set; a film: storyboard). Ask at most one question, after the pictures.

## 6. Safety
- First code execution of a session: ask the user to save the .blend, or save a copy yourself with `bpy.ops.wm.save_as_mainfile(filepath=..., copy=True)` (templates/scripts/checkpoint.py).
- Checkpoint before destructive steps: retopo, decimate, apply modifiers, join, delete.
- Never delete or overwrite the user's source objects. Duplicate first.
- Do not run code you cannot explain.

## 7. No MCP?
If no tool can run Python in Blender: SCRIPT MODE. `docs/blender/scripts/run_tool.py` runs every kit tool from a list of calls; write that list (or one self-contained script) per stage. Tell the user to run it in Blender > Scripting and paste the printed output back, with the pictures it names. Labels, audits and gates still apply.

## 8. Open assumptions
At the end of every stage reply print `Open assumptions:` and list every [UNVERIFIED], [ASSUMED], [RECALLED], [START] item you relied on. Empty list = `none`.

## 9. Asking
Ask only for facts you cannot verify and that change the result: at most 1 question with `rigor` balanced or flex, at most 3 with strict. Otherwise choose the (Recommended) default, label it [ASSUMED], say it in one line, continue.

## 10. Rigor and waivers (so the workflow adapts instead of blocking)
`rigor` in config.md (override per request with `rigor=`):
| Rigor | Behavior |
|---|---|
| strict | one stage per turn; every gate mandatory; only Minor findings can be waived |
| balanced (default) | consecutive PASS stages may run in one turn, until the first FAIL; gates stay mandatory; Major and Minor findings can be waived with a reason; at most 1 question, asked after the first screenshots |
| flex | the user may waive any gate except the never-waive list; at creative decisions offer options (A/B/C); chain stages until the first FAIL; one combined report per batch |
Skip rules (routes.md section 6) apply in every mode; each skip is a Decision labeled [ASSUMED] and the user can reverse it.
Waiver: when the user says "waive", "skip this check", "ignore", "lewati" or "abaikan", record in state.md `waivers` (check, reason, date), mark that gate WAIVED (not PASS), continue. QA lists waived gates as accepted risk in the verdict.
Never waivable: checkpoint before destructive steps; saving the .blend before running code; file-exists check after export; evidence labels (no claiming compliance with an UNVERIFIED limit); honest reporting of an audit result.

## 11. Theme
The asset's theme is brief.md Theme (from `theme=`, the prompt or the reference picture), else config.md `theme`. Read that theme's file: `docs/blender/theme.md` when it is the project theme, else `docs/blender/themes/<theme>.md`. One asset in another theme never changes config.md `theme`. A look that no theme file describes: run `/blender-setup theme <name>` to make one before modeling. In a film or scene everything has the same theme, unless the contrast is the idea.
