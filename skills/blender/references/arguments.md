# Argument grammar and defaults

| Argument | Values | Default | Notes |
|---|---|---|---|
| mode | prop char hands env match sculpt look rig anim fx cam retopo fix optimize export audit ask doctor | classify from text | first token (sculpt = sculpt an existing or blocked-out object; look = give the scene a theme's look) |
| "<what>" | free text in quotes | required for new asset | becomes the asset name (PascalCase) |
| target= | game_realtime film_cinematic dual_cage | config.md target_mode | selects real-time game vs Catmull-Clark SubD film pipeline |
| swarm= | auto single swarm | config.md swarm_mode | spawns 5-role specialist swarm on multi-part assets |
| ref= | path to image(s), comma separated | none | triggers blender-ref first |
| role= | row name from config.md budgets | ask or classify [ASSUMED] | picks the triangle or SubD cage budget row |
| tris= | integer | from role | overrides the budget; label [USER] |
| theme= (or style=) | realistic stylized lowpoly voxel cartoon anime comic pixel, or a custom theme in docs/blender/themes/ | config.md theme | the look: shapes, materials, shading, outlines, lighting, render |
| rigor= | strict balanced flex | config.md rigor | how rigid the workflow is |
| fx= | any theme name | config.md fx_theme, else theme | VFX theme for this effect |
| engine= | an export profile in docs/blender/engines/ (default generic-gltf) | config.md engine | only for export; `film-subd` for `target=film_cinematic` |
| platform= | pc mobile | config.md platform | mobile = Mobile column |
| anim= | clip names, comma separated | none | animate stage |
| rig | flag | no | adds rig + animate stages to prop/char |
| shots= | integer | 1 | number of shots for mode cam |
| run all | phrase | no | run chain until first FAIL |

Examples:
- `/blender prop "CyberKatana" target=film_cinematic swarm=swarm`
- `/blender prop "WoodCrate" ref=crate.png role=prop-small theme=lowpoly`
- `/blender char "Knight" role=char-npc target=dual_cage rig anim=idle,walk`
- `/blender hands "KnightHand" theme=stylized`
- `/blender fix` (operates on the target mesh in Blender)
- `/blender fx "CyanSlash" fx=lowpoly`
- `/blender cam "HeroReveal" shots=3`
