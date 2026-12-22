<div align="center">

# blender-kit

**Make any 3D object, scene, character or film in Blender with an AI agent, in any look.**

Agent skills plus a Blender MCP add-on. The agent plans, models or sculpts, gives things real surfaces or a theme, builds the set, lights it, animates it, films it, checks its own pictures and delivers a still, a video, a sprite sheet or a file.

![version](https://img.shields.io/badge/version-4.4.0-2b6cb0)
![blender](https://img.shields.io/badge/Blender-4.0_to_5.3-e87d0d)
![skills](https://img.shields.io/badge/skills-28-6b46c1)
![mcp tools](https://img.shields.io/badge/MCP_tools-54-2f855a)
![themes](https://img.shields.io/badge/themes-8_%2B_your_own-d53f8c)
![license](https://img.shields.io/badge/license-MIT-4a5568)

![From a storyboard to a film](docs/images/film-example.png)

<sub>"A 6 second film of a lonely robot in the rain": storyboard with a stand-in, the robot, and two finished frames, made with the kit's tools in Blender 5.3. The whole recipe is in <code>skills/blender-film/references/film-plan.md</code>, section 5.</sub>

![One scene in all eight themes](docs/images/theme-gallery.png)

<sub>One scene in all 8 themes by <code>look_apply_theme</code>. Rebuild it with <code>tools/make_theme_gallery.py</code>.</sub>

![Drawn effects](docs/images/drawn-effects.png)

<sub>Six effects of <code>fx_drawn</code>, one call each, every drawing new: flame ring, portal, explosion, fireball, eruption, ground dash.</sub>

</div>

---

## What it does

| | |
|---|---|
| **Any object** | Furniture, tools, food, toys, machines, vehicles, weapons, armour, buildings, plants, animals, people. From words or from pictures (one is enough), at real size, with shapes, traced plates, modifiers or sculpting. |
| **The same design as your picture** | Exact outlines from the edges in the picture, its own drawing as crisp paint on the model, and a score for outline, colours and lines with a list of what still differs. |
| **As light as it can be** | The fewest triangles that look the same at the size it has on the screen: details become paint, hidden faces and needless corners go, and the answer says what it cost. |
| **Any place** | Sets, streets, rooms, forests, crowds: real sizes, scattering, 15 light moods, skies, fog, and lamps that switch on, flicker or go out during a shot. |
| **Characters** | Skeletons that measure the figure and fit themselves (two or four legs), walking, running, flying, sitting, reaching, turning, holding things, faces with expressions and lip movement, hair and fur. |
| **Nature and effects** | Cloth, jelly, falling and breaking things, sea, rain, snow, smoke, fire, and effects in every theme. Fire, smoke, explosions, slashes and portals drawn picture by picture, as in cartoons and anime, in one call. |
| **Films** | Idea, beats, storyboard, cameras with 17 moves, light, acting, renders in the background, titles and cuts, one MP4. |
| **Any theme** | 8 built-in themes plus your own. One file per theme sets shapes, materials, outlines, light, colour, timing, effects, sprites and render. |
| **Real surfaces** | 58 of them (metals, woods, stone, glass, cloth, skin, food, light ...) with wear and dirt, and baking for other programs: full picture sets, or one tiny colour picture for a whole low-poly model. |
| **Out of Blender** | Stills, MP4, sprite sheets, glTF, FBX, USD, Alembic, OBJ, PLY and STL for 3D printing. Not tied to any game engine. |
| **Checked, not guessed** | The agent looks at its own pictures, measures outlines, colours and lines against your reference, runs audits, and gives a verdict before it delivers. |

It makes no sound.

## How a request flows

```mermaid
flowchart LR
    A[Words or pictures] --> B{Router}
    B --> C[measure the pictures]
    B --> D[model]
    C --> D
    D --> E[sculpt]
    D --> F[clean mesh, UVs]
    E --> F
    F --> G[surface or theme]
    G --> H[skeleton, hair, face]
    B --> S[film: beats, storyboard]
    S --> T[set and cameras]
    T --> D
    G --> L[light]
    H --> M[animate, physics, effects]
    M --> L
    L --> Q{check}
    Q -->|good| R[picture, film, sprites or file]
    Q -->|not yet| D
```

An object goes from left to right. A film starts with a storyboard you can judge before anything is built in detail. Every stage shows pictures, runs its checks and stops when one fails.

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

**2. Install the Blender add-on** (tested on Blender 4.0, 4.2 LTS, 4.5 LTS, 5.2 LTS and 5.3):

```bash
uv run --directory ./mcp/blender_kit_mcp blender-kit-mcp install-addon   # into every Blender found
npm run build:addon                                                    # or a zip for Install from Disk
```

In Blender: enable **Blender-Kit v4.4**, press `N` in the 3D Viewport, open the **Blender-Kit** tab and click **Start Blender-Kit MCP Server**.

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

**4. Ask for something**, in English or Indonesian:

```text
make a wooden treasure chest, cartoon style                      an object
model this chair                          (pictures attached)     from pictures
make this knight 1:1                      (one picture)           same outline, colours and drawing, skeleton included
the model is too heavy for my game                                fewest triangles that look the same
make a cartoon explosion and a blue fire ring                     effects, as film or sprite sheet
bikin pemandangan desa di pagi hari, gaya anime                   a scene
make a 6 second film of a lonely robot in the rain                a film, idea to MP4
make my character walk to the door and wave                       acting
make the flag wave in the wind and break the vase                 physics
sculpt a dragon head / hair for this head / make it look scared   organic, hair, faces
make a phone stand I can 3D print                                 an STL in millimetres
a sprite sheet of the knight, 8 directions, pixel art             2D games
```

## With or without the MCP

| Setup | What happens |
|---|---|
| **Skills + MCP add-on** (recommended) | The MCP server tells the AI to call `skill_gateway` before it changes anything in Blender. The gateway picks the skill, loads its SKILL.md and returns a stage token. The **Gateway mode** in the Blender-Kit sidebar decides how firm this is: `strict` blocks changing tools until the gateway ran, `balanced` (default) lets them run with a reminder, `off` skips the check. Pick `strict` if the skills must always come first. |
| **Skills only** (no MCP) | Any agent follows the same skills in script mode: it writes stage scripts built on `docs/blender/scripts/blender_kit_ops.py` that you run in Blender's Scripting tab, or it uses another Blender MCP that can run Python. |
| **MCP only** (skills not installed in the agent) | The server serves the skills itself (`skill_list`, `skill_read`, `skill_gateway`) when it can find them: the repo clone, `BLENDER_KIT_SKILLS_DIR`, or an agent skills folder (`.agents`, `.claude`, `.cursor`, `.codex` and others) in the project or home folder. If it finds none, it says how to fix that. |

## Skills

| | Skill | What it does |
|---|---|---|
| Start | `blender` | Router: understands the message, keeps the state, runs the chain |
| | `blender-setup` | Project setup, themes (`theme <name>`), export profiles, health check |
| | `blender-diagnose` | Explains what looks wrong and sends it to the right fix |
| Shape | `blender-ref` | Any object 1:1 from pictures: measured outlines, exact parts from one picture, the drawing as paint, a score for outline, colours and lines |
| | `blender-model` | Models anything; small changes (bigger, move, copy, hole) directly |
| | `blender-sculpt` | Sculpt strokes as data for organic forms |
| | `blender-hands` | Hands, gloves, paws and claws |
| | `blender-topology`, `blender-topology-fix`, `blender-retopo` | Edge flow for film or real-time, fewest triangles, repair, clean mesh from a dense one |
| Surface | `blender-uv-bake` | UVs, palette atlases, baking |
| | `blender-material` | 58 real surfaces, theme looks, recolouring, node graphs |
| Life | `blender-rig` | Skeletons, wings, weights, test poses |
| | `blender-animate` | Object motion, walking, flying, acting, loops, theme timing |
| | `blender-hair`, `blender-face` | Hair, fur and beards; expressions, blinks, lip movement |
| Nature, effects | `blender-vfx` + `-mesh`, `-texture`, `-flipbook`, `-sim` | Effects, physics, weather, water, fire |
| Picture | `blender-film` | From the idea to the finished video |
| | `blender-scene`, `blender-light`, `blender-camera` | Sets and scattering, moods and lamps, shots and moves |
| | `blender-render` | Stills, films, titles and cuts, sprite sheets, colour grades |
| Finish | `blender-qa`, `blender-export` | Verdict; files for other programs with an import test |

## MCP tools

54 tools; Blender runs 51 native handlers through the add-on, the other 3 are the gateway.

| Group | Tools |
|---|---|
| Gateway and session | `skill_gateway`, `skill_list`, `skill_read`, `session_manage`, `workflow_checkpoint` |
| Build | `mesh_create_primitive`, `mesh_bmesh_edit`, `mesh_subd_and_loops`, `mesh_modifier`, `curve_create_tube`, `mesh_from_outline`, `mesh_transform_and_assemble`, `mesh_compile_target`, `mesh_sculpt` |
| Pictures as reference | `ref_measure`, `ref_setup`, `mesh_from_silhouettes`, `mesh_loft_sections`, `render_mask_compare`, `ref_trace` (reads the drawing), `material_from_ref` (paints with it), `ref_compare_look` (outline, colours, lines) |
| Clean and light | `mesh_optimize` (fewest triangles that look the same), `mesh_clean_and_strip_shells`, `topo_optimize_quads_to_tris`, `mesh_reduce_to_budget` |
| Surface | `material_apply_preset`, `look_apply_theme`, `material_recolor`, `node_graph_build`, `uv_unwrap_and_pack`, `bake_maps`, `surface_add_gleam_effect` |
| Life | `rig_build_armature`, `anim_pro_motion`, `anim_object_motion`, `anim_face`, `hair_groom`, `sim_setup`, `fx_drawn` (drawn fire, smoke, bursts) |
| Scene and film | `scene_scatter`, `scene_light_rig`, `camera_shot`, `render_output` |
| Check and ship | `look`, `get_scene_info`, `get_object_info`, `audit_run_isolated`, `export_asset`, `execute_code` |
| Optional AI, only on request | `ai_extension_status`, `generate_3d_start`, `generate_3d_status`, `generate_3d_import` |

Every tool explains its own settings to the agent, works the same on a ring and on a ship, and answers an unknown word with the words it knows instead of guessing.

## Also in the kit

- **Film or real-time:** `film_cinematic` (smooth SubD models, no budgets), `game_realtime` (triangle budgets) and `dual_cage` (both from one model).
- **Renders in the background:** a second Blender renders while you keep working; black, blown-out and frozen frames are reported.
- **Session vault:** checkpoints, audits and pictures go to an app-data folder per `.blend`, so your project folder stays clean.
- **Evidence labels:** every number in a report is measured, read from a source, or marked as an assumption.
- **Several agents at once:** modeler, material maker and rigger can work in parallel on reserved objects.

## Export profiles

Exports default to **generic glTF**, which most apps read; `film-subd` covers film work. A profile for one program belongs to your project: `/blender-setup engine <name>` researches it from the official documentation into `docs/blender/engines/`. The skills themselves name no engine.

## Project layout

```text
skills/                     28 skills (SKILL.md + references/ + variants/)
  blender-setup/templates/  project files: config, themes/, engines/, reference/, scripts/
mcp/blender_kit_mcp/        MCP server, Blender add-on, 51 native handlers, skill gateway
docs/blender/               sample project generated from the templates
docs/images/                pictures of this page
tools/                      figure and gallery generators
tests/                      unit tests and the Blender smoke test
evals/                      prompts with the behaviour they must lead to
```

## Development

```bash
npm run check            # bundle handlers, regenerate docs/blender, validate skills, compile, unit tests
npm run validate         # skills, theme files, tool names, versions, changelog
npm run test             # unit tests: routing, themes, every tool call written in a skill, gateway, TCP
npm run build:addon      # dist/blender-kit-addon.zip
blender --background --factory-startup --python tests/blender_smoke.py   # every handler in a real Blender
```

The smoke test passes 309/309 on Blender 5.3.1, 5.2.6 LTS, 4.5.18 LTS, 4.2.23 LTS and 4.0.2 (headless, Linux); the unit suite has 59 tests. Changes per version: [CHANGELOG.md](CHANGELOG.md).

## License

MIT
