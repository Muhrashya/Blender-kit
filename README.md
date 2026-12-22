<div align="center">

# blender-kit

**Make any 3D object, in any look, with an AI agent driving Blender.**

Agent skills plus a Blender MCP add-on. The agent blocks the object out, models it with modifiers or sculpts it, textures and colours it, gives it a theme, animates it, checks it and renders or exports it.

![version](https://img.shields.io/badge/version-4.3.0-2b6cb0)
![blender](https://img.shields.io/badge/Blender-5.2_LTS_%7C_5.3-e87d0d)
![skills](https://img.shields.io/badge/skills-22-6b46c1)
![mcp tools](https://img.shields.io/badge/MCP_tools-41-2f855a)
![themes](https://img.shields.io/badge/themes-8_%2B_your_own-d53f8c)
![license](https://img.shields.io/badge/license-MIT-4a5568)

![One scene in all eight themes](docs/images/theme-gallery.png)

<sub>One scene built with the kit's own tools (primitives, modifier recipes, sculpt strokes), shown in all 8 themes by <code>look_apply_theme</code>. Rendered headless in Blender 5.3. Rebuild it with <code>tools/make_theme_gallery.py</code>.</sub>

</div>

---

## What it does

| | |
|---|---|
| **Any object** | Props, items, weapons, vehicles, buildings, nature, creatures, characters, hands and effects. Not tied to any game engine. |
| **Any theme** | 8 built-in themes plus your own. One file per theme sets the shapes, topology, materials, shading, outlines, lighting, colour, post effects, animation timing, VFX, 2D sprites and render. |
| **Model your way** | Blockout from primitives or a reference picture, then BMesh edits, 14 modifier recipes, sculpt strokes and retopology. |
| **Colour and texture** | Themed materials that keep your textures, recolouring (hue, tint, replace), PBR presets, procedural node graphs and bakes. |
| **Animate anything** | 13 object motions (spin, bob, bounce, hinge and more) in the theme's timing, and clips for rigged characters. |
| **Checked, not guessed** | Audits, silhouette scores against your reference, screenshots before claims, and a QA verdict before export. |
| **English and Indonesian** | The router understands both: "bikin mobil kartun", "pahat kepala naga". |

## How a request flows

```mermaid
flowchart LR
    A[Prompt or picture] --> B{Skill gateway}
    B --> C[blender-ref<br/>measure the picture]
    B --> D[blender-model<br/>blockout, BMesh, modifiers]
    C --> D
    D --> E[blender-sculpt<br/>organic forms]
    D --> F[topology / retopo]
    E --> F
    F --> G[UV and bake]
    G --> H[material<br/>+ theme look]
    H --> I[rig and animate]
    H --> J{QA}
    I --> J
    J -->|SHIP| K[render or export]
```

Every stage shows screenshots before it asks anything, runs its audit, and stops on a failed gate. The theme changes how each stage builds; the chain stays the same.

## Themes

| Theme | Looks like | Say |
|---|---|---|
| `realistic` | Real materials under real light (AgX; Cycles for finals) | realistic, photoreal, realistis |
| `stylized` | Painted textures, readable shapes | stylized, hand-painted |
| `lowpoly` | Faceted forms, flat colours | low poly, faceted, poly rendah |
| `voxel` | Everything built from cubes on one grid | voxel, blocky, kotak-kotak |
| `cartoon` | Bold shapes, 3-step toon shading, thick outlines, snappy motion | cartoon, toon, kartun |
| `anime` | 2-tone cel shading, rim light, thin coloured lines, motion on twos | anime, cel shaded, gaya anime |
| `comic` | Ink outlines, flat colours, halftone dots, held poses | comic, halftone, komik |
| `pixel` | Low-res render, few colours, 1-pixel outline, stepped motion | pixel art, 8-bit, piksel |
| your own | Made from `themes/_template.md` with `/blender-setup theme <name>`, from your words or a picture | its Words row |

Theme files live in `skills/blender-setup/templates/themes/`. Looks are made for Blender renders (stills, videos, 2D sprites); on export the shapes, textures, colours and timing travel with the asset.

## Quick start

**1. Install the skills** (Claude Code, Codex, Cursor, Antigravity and other agents):

```bash
npx skills@latest add Muhrashya/blender-kit          # this project
npx skills@latest add Muhrashya/blender-kit -g       # every project
```

**2. Install the Blender add-on** (Blender 5.2 LTS and 5.3 tested; 4.x works):

```bash
uv run --directory ./mcp/blender_kit_mcp blender-kit-mcp install-addon   # into every Blender found
npm run build:addon                                                    # or a zip for Install from Disk
```

In Blender: enable **Blender-Kit v4.3**, press `N` in the 3D Viewport, open the **Blender-Kit** tab and click **Start Blender-Kit MCP Server**.

**3. Connect your AI client to the MCP server:**

```bash
claude mcp add blender-kit -- uv run --directory ./mcp/blender_kit_mcp blender-kit-mcp
```

<details>
<summary>Cursor, Claude Desktop, Codex, ChatGPT</summary>

```json
{
  "mcpServers": {
    "blender-kit": {
      "command": "uv",
      "args": ["run", "--directory", "./mcp/blender_kit_mcp", "blender-kit-mcp"]
    }
  }
}
```

- Codex: `[mcp_servers.blender-kit]` with the same `command` and `args` (see `skills/blender-setup/references/mcp-setup.md`).
- ChatGPT or another web chat: `npm run bundle:chatgpt`, then use `dist/chatgpt-instructions.md` and `dist/chatgpt-knowledge.md`.
- Meshy and Tripo image-to-3D are off by default; switch them on in the Blender-Kit sidebar with your own API key.

</details>

**4. Ask for something:**

```text
/blender prop "Treasure Chest" theme=cartoon
make a low poly sword under 800 tris
bikin mobil kartun kayak gambar ini            (with a picture attached)
sculpt a dragon head, anime style
make the coin spin and bob, pixel art
render a turntable of the chest in comic style
```

## With or without the MCP

| Setup | What happens |
|---|---|
| **Skills + MCP add-on** (recommended) | The MCP server tells the AI to call `skill_gateway` before it changes anything in Blender. The gateway picks the skill, loads its SKILL.md and returns a stage token. The **Gateway mode** in the Blender-Kit sidebar decides how firm this is: `strict` blocks changing tools until the gateway ran, `balanced` (default) lets them run with a reminder, `off` skips the check. Pick `strict` if the skills must always come first. |
| **Skills only** (no MCP) | Any agent follows the same skills in script mode: it writes stage scripts built on `docs/blender/scripts/blender_kit_ops.py` that you run in Blender's Scripting tab, or it uses another Blender MCP that can run Python. |
| **MCP only** (skills not installed in the agent) | The server serves the skills itself (`skill_list`, `skill_read`, `skill_gateway`) when it can find them: the repo clone, `BLENDER_KIT_SKILLS_DIR`, or an agent skills folder (`.agents`, `.claude`, `.cursor`, `.codex` and others) in the project or home folder. If it finds none, it says how to fix that. |

## Skills

| Stage | Skill | What it does |
|---|---|---|
| Start | `blender` | Router: classifies every message, keeps state, runs the stage chain or the 5-role swarm |
| | `blender-setup` | Project setup, themes (`theme <name>`), export profiles, health check |
| | `blender-diagnose` | Explains symptoms (shading, UV, rig, looks, sculpt) and routes the fix |
| Shape | `blender-ref` | Measures reference pictures; blockout from the outlines; silhouette gates |
| | `blender-model` | Blockout, BMesh, SubD loops, modifier recipes, curves, theme shapes |
| | `blender-sculpt` | Sculpt strokes as data: draw, clay, inflate, grab, smooth, flatten, pinch, crease, noise |
| | `blender-hands` | Hands, gloves, paws and claws with joint loops per tier |
| Clean | `blender-topology` | Budgets, edge flow, game or film SubD topology |
| | `blender-topology-fix` | Repairs ngons, poles, double shells |
| | `blender-retopo` | High-poly or sculpt to a clean low-poly mesh |
| Surface | `blender-uv-bake` | UVs, palette atlases, normal and AO bakes |
| | `blender-material` | Theme looks, recolouring, PBR presets, node graphs, gleam |
| Move | `blender-rig` | Armatures, constraints, weights, test poses |
| | `blender-animate` | Object motions for anything, rigged clips, loops, theme timing |
| | `blender-camera` | Shot lists, camera moves, turntables, theme render settings |
| Effects | `blender-vfx` + `-mesh`, `-texture`, `-flipbook`, `-sim` | Effects in every theme: mesh, texture, flipbook and simulation paths |
| Finish | `blender-qa` | Audits, theme check, SHIP or NO-SHIP verdict |
| | `blender-export` | glTF, FBX, USD, Alembic with axis, scale, clips and an import test |

## MCP tools

41 tools; Blender runs 38 native handlers through the add-on, the other 3 are the gateway.

| Group | Tools |
|---|---|
| Gateway and session | `skill_gateway`, `skill_list`, `skill_read`, `session_manage`, `workflow_checkpoint` |
| Build | `mesh_create_primitive`, `mesh_bmesh_edit`, `mesh_subd_and_loops`, `mesh_modifier`, `curve_create_tube`, `mesh_transform_and_assemble`, `mesh_compile_target` |
| Sculpt | `mesh_sculpt` |
| Reference | `ref_measure`, `ref_setup`, `mesh_from_silhouettes`, `mesh_loft_sections`, `render_mask_compare` |
| Clean | `mesh_clean_and_strip_shells`, `topo_optimize_quads_to_tris`, `mesh_reduce_to_budget` |
| Surface | `look_apply_theme`, `material_apply_preset`, `material_recolor`, `node_graph_build`, `uv_unwrap_and_pack`, `bake_maps`, `surface_add_gleam_effect` |
| Motion | `anim_object_motion`, `rig_build_armature`, `anim_pro_motion` |
| Check and ship | `look`, `get_scene_info`, `get_object_info`, `audit_run_isolated`, `export_asset`, `execute_code` |
| Optional AI | `ai_extension_status`, `generate_3d_start`, `generate_3d_status`, `generate_3d_import` |

<details>
<summary>What the newer tools do</summary>

| Tool | Does |
|---|---|
| `mesh_modifier` | `add`, `set`, `apply`, `apply_all`, `remove`, `move`, `list`, `stack`, and 14 recipes sized to the object: `mirror_x`, `smooth`, `hard_surface`, `shell`, `array_line`, `array_ring`, `lathe`, `bend`, `twist`, `taper`, `rock`, `voxelize`, `lowpoly_facets`, `wireframe`. Angles in degrees with a `_deg` suffix; pointers by name. |
| `mesh_sculpt` | Stroke ops `draw`, `clay`, `inflate`, `deflate`, `grab`, `smooth`, `flatten`, `pinch`, `crease`, `noise` (points snap to the surface; mirror with `symmetry_x`); mesh ops `remesh`, `subdivide`, `symmetrize`. Works headless and with the Blender window open. |
| `look_apply_theme` | Themed copies of the materials (PBR, painted, flat, 3-step toon, 2-tone cel with rim, halftone), inverted-hull outlines, render settings and a light rig; `apply`, `check`, `remove`. |
| `anim_object_motion` | `spin`, `turntable`, `bob`, `float`, `bounce`, `squash_stretch`, `pulse`, `shake`, `swing`, `hinge`, `orbit`, `wobble`, `pop_in`, in the theme's timing: smooth, snappy, on twos, on threes, stepped, held. |
| `ref_*`, `mesh_from_silhouettes`, `mesh_loft_sections`, `render_mask_compare` | A reference picture becomes a matching blockout and a smooth body, scored by silhouette IoU. |
| `mesh_reduce_to_budget`, `material_recolor` | AI meshes cut to a triangle budget; colours changed or split into paintable parts. |

</details>

## Also in the kit

- **Game or film targets:** `game_realtime` (triangle budgets), `film_cinematic` (Catmull-Clark SubD cages with holding loops) and `dual_cage` (a SubD high-poly and a game low-poly from one cage).
- **Session vault:** checkpoints, audits, screenshots and state go to an app-data folder per `.blend`, so your project folder stays clean.
- **5-role swarm:** modeler, material maker and rigger work in parallel on leased datablocks; an isolated auditor checks the result.
- **Evidence labels:** every number in a report is measured in the session, read from a source, or marked as an assumption.
- **Reference matching:** a picture becomes a blockout that matches its outlines, then a smooth all-quad body, scored by silhouette IoU.

## Export profiles

Exports default to **generic glTF**, which most apps and engines read, and `film-subd` covers film work. Other export profiles live in `skills/blender-setup/templates/engines/`. The skills never name an engine; a profile is read only at export, and only when you choose one.

## Project layout

```text
skills/                     22 skills (SKILL.md + references/ + variants/)
  blender-setup/templates/  project files: config, themes/, engines/, reference/, scripts/
mcp/blender_kit_mcp/        MCP server, Blender add-on, 38 native handlers, skill gateway
docs/blender/               sample project generated from the templates
docs/images/                theme gallery
tools/                      figure and gallery generators
tests/                      unit tests and the Blender smoke test
```

## Development

```bash
npm run check            # bundle handlers, regenerate docs/blender, validate skills, compile, unit tests
npm run validate         # skills, theme files, VFX theme table, audit presets, versions, changelog
npm run test             # unit tests: routing, themes, skills folder, tool parity, gateway, swarm, TCP
npm run build:addon      # dist/blender-kit-addon.zip
blender --background --factory-startup --python tests/blender_smoke.py   # every handler in a real Blender
```

The smoke test passes 164/164 on Blender 5.3.1 and 5.2.6 LTS; the unit suite has 51 tests. Changes per version: [CHANGELOG.md](CHANGELOG.md).

## License

MIT
