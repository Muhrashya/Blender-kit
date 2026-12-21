# Contributing

## Add a skill
1. Create `skills/<name>/SKILL.md` with frontmatter `name` (equal to the folder), `description` starting with "Use when" (max 420 chars, include trigger words in English and Indonesian when relevant).
2. Use the 7 sections: Requires, Inputs, Steps, Hard rules, Done when, On fail, Next. Keep the file under 140 lines; move detail to `references/`.
3. Reference files with relative paths inside the skill (`references/x.md`); project-level files as `docs/blender/...` (they must exist in `skills/blender-setup/templates/` or be `engine.md` / `style.md`).
4. Add the intent row to `skills/blender/references/intents.md` and routes to `routes.md`.
5. Run `npm run check`.

## Add an engine profile
Copy `skills/blender-setup/templates/engines/_template.md`; fill with [DOC]/[RECALLED]/UNVERIFIED labels; keep `status: SEED` until every Limits row is [DOC]. Run `/blender-setup engine <name>` to research from official docs.

## Add a style
Copy a file in `templates/styles/`; keep the same table layout.

## Generated files
- `docs/blender/` is this repo's sample project (engine roblox, style lowpoly, platform pc). `npm run sync` regenerates everything in it except `assets.md` from `skills/blender-setup/templates/`, so edit the templates, never `docs/blender/`.
- The `AGENTS.md` block is copied from `templates/agents-block.md` by the same command.
- `skills/blender-setup/templates/scripts/blender_kit_ops.py` is bundled from `mcp/blender_kit_mcp/handlers/`.

## Release
Bump the version in `package.json`, `.claude-plugin/plugin.json`, `mcp/blender_kit_mcp/pyproject.toml`, the `installer.py` manifest, `addon.py` (`bl_info` and `get_addon_info`) and the user agent in `handlers/ai_extensions.py`, then add a `## <version>` entry to `CHANGELOG.md`. `npm run validate` fails until all of them match.

## Rules for content
No invented numbers. Every number is computed, quoted from a source, or labeled [START]/[RECALLED]. No third-party images or copyrighted text.
