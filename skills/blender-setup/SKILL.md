---
name: blender-setup
description: "Use when blender-kit is first used in a project, when docs/blender is missing, or when the user wants to connect the Blender MCP, pick or make a theme (realistic, stylized, low poly, voxel, cartoon, anime, comic, 8-bit pixel or their own look), set or research an export profile, update the project files, or run a health check (doctor). Once per project; plain MCP use needs no setup."
---
# /blender-setup

## Requires
Write access to the project. A web search tool or pasted docs only for `engine <name>` research.

## Inputs
`/blender-setup [init | theme <name> | engine <name> | doctor | update]` (default: init; `style <name>` still works as `theme <name>`)

## Steps
### init
1. Locate the kit templates: find a directory ending in `blender-setup/templates` (search `./.agents/skills ./.claude/skills ./.cursor/skills` and the home directory skill folders). Not found: stop and tell the user to reinstall the kit.
2. Ask at most 4 questions in ONE message (skip any already answered): what will be made (pictures and films / files for a game or app / both / different things), theme (realistic / stylized / lowpoly / voxel / cartoon / anime / comic / pixel, describe your own look, or "it changes per job"), for files only: which program opens them and pc or mobile (default glTF, pc), is the Blender MCP already connected.
3. Create `docs/blender/` and copy into it everything from `templates/` EXCEPT `agents-block.md` and the five per-asset templates (`brief.md`, `state.md`, `ref-analysis.md`, `fx-spec.md`, `shot-list.md`), which go to `docs/blender/templates/` (other skills copy them from there). Result: config.md, ground-rules.md, assets.md, scripts/, reference/ (deformation-zones, transition-patterns, hand-topology, bpy-recipes, vfx-themes), themes/, engines/, templates/.
4. Create the active copies: `docs/blender/engine.md` = `engines/<engine>.md` (or `_template.md` for an unknown engine, then run the `engine` mode); `docs/blender/theme.md` = `themes/<theme>.md` (a look that is not built in: run the `theme` mode).
5. Edit `docs/blender/config.md`: set `target_mode:` (pictures and films = film_cinematic, files = game_realtime, else auto), `engine:`, `theme:`, `fx_theme:` (same as the theme unless the user wants another VFX look), `platform:` to the answers.
6. Insert `templates/agents-block.md` into `AGENTS.md` between the `blender-kit:start/end` markers (replace if present, create the file if missing). If `CLAUDE.md` exists, ensure it contains the line `@AGENTS.md`; if Claude Code is in use and CLAUDE.md is missing, create it with that line.
7. Check the MCP: run `docs/blender/scripts/scene_info.py`. Fail: show `references/mcp-setup.md` and enable script mode.
8. Print the doctor report (below).

### engine <name> (an export profile: only for files that leave Blender)
1. Copy `engines/_template.md` to `docs/blender/engines/<name>.md` if it does not exist.
2. Search the OFFICIAL docs of that program (import, model, rig, animation, material, particles). No web access: ask the user to paste the relevant doc text. Never fill from memory except the [RECALLED] label.
3. Fill every row. Source value -> `[DOC]` + page name; memory -> `[RECALLED]`; unknown -> `UNVERIFIED`. Write `source:` URLs and today's date in `verified:` ONLY if every Limits row is [DOC] or [USER]; else keep `status: SEED`.
4. Copy to `docs/blender/engine.md`, set `engine:` in config.md.
5. Show the user the list of rows still UNVERIFIED or [RECALLED].

### theme <name>
1. Built in (realistic, stylized, lowpoly, voxel, cartoon, anime, comic, pixel) or already in `docs/blender/themes/`: copy `docs/blender/themes/<name>.md` to `docs/blender/theme.md`; set `theme:` in config.md, and `fx_theme:` too when it matched the old theme.
2. Any other look (described in words, a reference picture, a film or game look): copy `themes/_template.md` to `docs/blender/themes/<name>.md`; set `based_on:` to the nearest built-in theme; fill every row in plain words from the prompt or the picture (palette: `docs/blender/scripts/measure_ref.py`); a row taken unchanged says `as <based_on>`. Then step 1.
3. Tell the user the theme's Looks like and Use for rows in one line each.

### doctor
Report table: Blender version (kit needs 4.0 or newer) | MCP reachable | docs/blender files present | scripts present | target | theme and fx_theme | export profile status (SEED/VERIFIED, count of UNVERIFIED rows) | AGENTS.md block present | CLAUDE.md @AGENTS.md. With Blender reachable also: render engines that work, denoiser yes or no (one 64 px test render).

### update
Re-copy `scripts/`, `ground-rules.md`, `reference/` and the per-asset templates (into `docs/blender/templates/`) from the kit templates (they are kit-owned). Copy built-in theme files missing from `docs/blender/themes/`; never overwrite one already there. Never overwrite config.md, engine.md, theme.md, assets.md. Profiles for single game engines that older versions shipped in `docs/blender/engines/` stay if the user uses them, but the kit no longer updates them. From 4.2 or older (`docs/blender/style.md` exists, `theme.md` does not): copy `themes/<style>.md` to `theme.md`, set `theme:` and `fx_theme:` from the old `style:` and `fx_style:` lines, and keep `style.md` until the user agrees to delete it (it may hold their edits). Show a diff summary.

## Hard rules
- Never overwrite files the user edited (config.md, engine.md, theme.md, custom theme files, assets.md) without asking.
- Never write a number into an export profile that you did not read in a source or label [RECALLED].
- Never claim `status: VERIFIED` while any Limits row is UNVERIFIED or [RECALLED].

## Done when
`docs/blender/` exists with all files, AGENTS.md block present, doctor report printed, MCP reachable or script mode announced.

## On fail
| Failure | Action |
|---|---|
| templates not found | ask the user to reinstall: `npx skills add <repo>` |
| MCP unreachable | `references/mcp-setup.md`, script mode |
| No web access for profile research | ask for pasted docs; otherwise leave the profile as SEED and say so |
| Blender older than 4.0 | say it is not supported: the kit is tested from 4.0.2 up |

## Next
`/blender <mode> ...` (blender router).
