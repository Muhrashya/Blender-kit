<!-- blender-kit:start -->
## Blender Kit

This project uses blender-kit (Agent Skills for Blender: any object, scene, film or effect in any theme). Entry point: `/blender`. First-time setup: `/blender-setup`.

Always, for any Blender task:
1. Read `docs/blender/config.md` (target, budgets, naming, theme) and `docs/blender/ground-rules.md`.
2. Active theme: `docs/blender/theme.md` (shapes, topology, materials, shading, outlines, lighting, VFX, render). Export profile, only when a file leaves Blender: `docs/blender/engine.md`. Never invent limits; unknown values are labeled UNVERIFIED.
3. Drive Blender through the Blender MCP (run Python + viewport screenshot). If it is not connected, use script mode (ground-rules.md section 7).
4. Show a first version with screenshots before asking questions: a blockout for an object, a rough set for a scene, a storyboard for a film. Run the stage audit from `docs/blender/scripts/`; a PASS may hand over to the next stage in the same turn (strict rigor: one stage per turn). Never continue past a failed audit. Never export without a SHIP verdict from blender-qa, never start a final render without a passing scene audit.
5. State, audits and checkpoints stay in the session folder (`session_manage(action="init")` returns it); finished pictures, films and files go to `blender-out/<asset>/`. Log verdicts in `docs/blender/assets.md`.
<!-- blender-kit:end -->
