# Blender Kit config (edit freely; every skill reads this first)

target_mode: auto           # auto (from the request: picture, video, film = film_cinematic; file for a game or app = game_realtime) | game_realtime | film_cinematic | dual_cage
engine: generic-gltf        # export profile: where files go when they leave Blender (docs/blender/engine.md); not used for renders
theme: lowpoly              # realistic | stylized | lowpoly | voxel | cartoon | anime | comic | pixel | <custom>; the full file is docs/blender/theme.md (old key style: still works)
rigor: balanced             # strict | balanced | flex (how rigid the workflow is; see ground-rules.md section 10)
ask_mode: when_needed       # when_needed (default: show a blockout first, ask only without a safe default) | stage_decisions (Q1..Qn before every stage with open choices) | every_call | upfront_grill
creation_mode: procedural   # procedural (the kit models it; Tripo/Meshy only when the user asks) | hybrid (AI Image-to-3D + cleanup) | ai_retopo
swarm_mode: auto            # auto (several agents only for big multi-part work, when the app can start them) | single | swarm
session_storage: appdata    # appdata (zero-footprint OS App-Data Session Vault) | workspace
fx_theme: stylized          # any theme name (defaults to theme; override per effect with fx=; old key fx_style: still works)
platform: pc                # pc | mobile  (game budgets: mobile = use the Mobile column)
up_axis_blender: Z
units: metric, unit_scale 1.0
output_root: blender-out/<asset>/     # finished pictures, films and files; state, audits and checkpoints go to the session folder (session_storage)

## Naming (prefix_PascalCase_Variant)
| Type | Prefix | Example |
|---|---|---|
| Collection | COL_ | COL_Crate |
| Static mesh | SM_ | SM_Crate_LP |
| Skinned mesh | SK_ | SK_Knight_LP |
| High-poly / SubD cage | suffix _HP | SM_Crate_HP |
| Low-poly (game mesh) | suffix _LP | SM_Crate_LP |
| Material | MAT_ | MAT_Crate |
| Texture | T_ | T_Crate_BaseColor |
| Geometry Nodes tree | GN_ | GN_Crate_Scatter |
| Armature | ARM_ | ARM_Knight |
| Animation action | AN_ | AN_Knight_Walk_loop |
| Effect object | FX_ / SM_FX_ / T_FX_ | SM_FX_Slash |
| Camera / Light | CAM_ / LGT_ | CAM_Shot01 |
| Ground / background | GRD_ / ENV_ | GRD_Street, ENV_Hills |
| Scattered copies, sea, sky | SCT_ / SEA_ / SKY_ | SCT_Grass |
| Hair, fog | HAIR_ / FOG_ | HAIR_Hero_long |
| Reference pictures, cutting tools (never exported) | REF_ / CUT_ | REF_Side |

## Film and render settings [START]
| Setting | Value | Notes |
|---|---|---|
| Picture shape | 16:9, 1920x1080 | 9:16 for phones, 2.39:1 for cinema, 1:1 for social posts |
| fps | 24 | 30 for the web, 12 for a hand-drawn feel |
| Engine | EEVEE for toon looks and quick films, Cycles for realistic stills and glass | the theme's Render row decides |
| Quality | preview first, then final | `render_output(quality=...)` |
| Scene weight | up to about 5 million triangles in the window | instances count once; hide what the camera does not see |

## Triangle budgets (game_realtime) [START] (upper limits of this kit, NOT engine limits; engine limits live in engine.md)
Budget = triangles of the FINAL evaluated mesh (modifiers applied), for the whole asset with everything it wears and holds.
**Goal: the fewest triangles that look the same at the closest view.** The table is the ceiling, not the target: write the number into brief.md before the first shape, start in the lower half, details that are only colour are texture, then `mesh_optimize`. Quick estimate: 1 triangle for every 20 pixels the asset covers at its largest on the screen (60,000 pixels -> 3,000).
| Role | PC | Mobile |
|---|---|---|
| prop-small | 50-500 | 30-250 |
| prop-mid | 300-1,500 | 150-800 |
| prop-hero | 1,000-5,000 | 600-2,500 |
| env-module | 200-1,500 | 100-800 |
| env-structure | 800-6,000 | 400-3,000 |
| char-npc | 1,200-5,000 | 800-2,500 |
| char-hero | 2,500-12,000 | 1,500-6,000 |
| creature | 2,000-12,000 | 1,200-5,000 |
| fx-mesh | 20-300 | 20-150 |
Rule: pick the LOW end of the row; go up only where the outline shows corners at the closest view. Exceeding a budget needs user approval.
Unknown role: pick the closest row, label it [ASSUMED], tell the user.
These budgets are for files that run in real time. Pictures and films from Blender have none; see the next table and `docs/blender/theme.md`.

## Control-cage quad budgets (film_cinematic) [START]
Base control-cage quad count before Catmull-Clark SUBSURF evaluation (`levels=2`, `render_levels=3`):
| Role | Base Cage Quads | Max Render SubD Level |
|---|---|---|
| prop-small | 200-1,200 | 2 |
| prop-mid | 1,000-4,000 | 2 |
| prop-hero | 3,000-12,000 | 3 |
| char-hero / creature | 8,000-35,000 | 3 |

## Textures  [START]
texel_density_px_per_m: 0         # 0 = no target: a single object takes the texture size its closest picture needs. Many objects side by side in one world: one number for all, for example 256 (far) to 1024 (first person), kept within +-20 percent
texture_size_by_role: prop-small 256 | prop-mid 512 | prop-hero 1024 | env-module 512 | char 1024 | fx-texture 128-256 | flipbook-frame 128-256
palette_texture_themes: voxel, lowpoly, pixel and flat-colour themes (cartoon, anime, comic) may use a tiny palette texture (16x16 to 64x64) with nearest filtering

## LOD  [START]
lods: none unless the user asks (real-time files only). If asked: LOD1 about 50 percent, LOD2 about 25 percent of LOD0 triangles.

## Project overrides (user fills; wins over everything above)
-
