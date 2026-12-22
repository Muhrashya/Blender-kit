# Contributing

## Add a skill
1. Create `skills/<name>/SKILL.md` with frontmatter `name` (equal to the folder), `description` starting with "Use when" (max 420 chars, include trigger words in English and Indonesian when relevant).
2. Use the 7 sections: Requires, Inputs, Steps, Hard rules, Done when, On fail, Next. Keep the file under 140 lines; move detail to `references/`.
3. Reference files with relative paths inside the skill (`references/x.md`); project-level files as `docs/blender/...` (they must exist in `skills/blender-setup/templates/` or be `engine.md` / `theme.md`).
4. Add the intent row to `skills/blender/references/intents.md` and routes to `routes.md`.
5. Run `npm run check`.

## Add or change a tool
1. Write the handler in `mcp/blender_kit_mcp/handlers/` (explicit object names, errors as `{"error": ...}` with the valid words), register it in `handlers/__init__.py`, add its file to `ORDER` in `scripts/sync-ops.mjs`.
2. Add the MCP tool in `mcp/blender_kit_mcp/__init__.py` with the same parameters and a text that an AI can use without other help.
3. Name it in a skill, add it to `_STAGE_TOOLS` in `skill_gateway.py`, to the tool list in `mcp-setup.md`, and add a check to `tests/blender_smoke.py`.
4. New words for a choice: `tests/test_skill_calls.py` reads them from the tables in the handlers.

## Add an export profile
The kit ships only general profiles (glTF, film). A profile for one program belongs into the project that uses it. Copy `skills/blender-setup/templates/engines/_template.md`; fill with [DOC]/[RECALLED]/UNVERIFIED labels; keep `status: SEED` until every Limits row is [DOC]. Run `/blender-setup engine <name>` to research from official docs.

## Add a theme
Copy `templates/themes/_template.md` to `templates/themes/<name>.md` and fill every row; add a row to `templates/reference/vfx-themes.md` (sections 1-3) and a preset to `templates/scripts/audit_fx_style.py`. `npm run check` fails if any of these is missing or a Words entry is already used by another theme.

## Generated files
- `docs/blender/` is this repo's sample project (engine generic-gltf, theme lowpoly, platform pc). `npm run sync` regenerates everything in it except `assets.md` from `skills/blender-setup/templates/`, so edit the templates, never `docs/blender/`.
- The `AGENTS.md` block is copied from `templates/agents-block.md` by the same command.
- `skills/blender-setup/templates/scripts/blender_kit_ops.py` is bundled from `mcp/blender_kit_mcp/handlers/`.

## Release
Bump the version in `package.json`, `.claude-plugin/plugin.json`, `mcp/blender_kit_mcp/pyproject.toml`, the `installer.py` manifest, `addon.py` (`bl_info` and `get_addon_info`) and the user agent in `handlers/ai_extensions.py`, then add a `## <version>` entry to `CHANGELOG.md`. `npm run validate` fails until all of them match.

## Rules for content
No invented numbers. Every number is computed, quoted from a source, or labeled [START]/[RECALLED]. No third-party images or copyrighted text.
