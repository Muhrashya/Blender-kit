# Argument grammar and defaults

| Argument | Values | Default | Notes |
|---|---|---|---|
| mode | prop char hands hair face env scene film light render match sculpt look rig anim sim fx cam retopo fix optimize export audit ask doctor | classify from text | first token |
| "<what>" | free text in quotes | required for new work | becomes the name (PascalCase) |
| target= | game_realtime film_cinematic dual_cage | config.md target_mode | a file for a game or app / a picture, video or close-up / both |
| ref= | path to image(s), comma separated | none | triggers blender-ref first |
| theme= (or style=) | realistic stylized lowpoly voxel cartoon anime comic pixel, or a custom theme in docs/blender/themes/ | config.md theme | the look: shapes, materials, shading, outlines, lighting, render |
| role= | row name from config.md budgets | classify [ASSUMED] | triangle or cage budget row |
| tris= | integer | from role | overrides the budget; label [USER] |
| seconds= | number | from the story | length of a film, clip or effect |
| fps= | number | 24 for film, 30 for clips | frames per second |
| size= | 16:9 9:16 1:1 4:5 2.39:1 4k or WxH | 16:9 | picture shape for shots and renders |
| shots= | integer | from the beats | number of shots for modes cam and film |
| anim= | clip names, comma separated | none | animate stage |
| rig | flag | no | adds rig + animate stages to prop and char |
| fx= | any theme name | config.md fx_theme, else theme | theme for this effect |
| rigor= | strict balanced flex | config.md rigor | how rigid the workflow is |
| swarm= | auto single swarm | config.md swarm_mode | several agents on one job |
| engine= | an export profile in docs/blender/engines/ | config.md engine | only when a file leaves Blender |
| platform= | pc mobile | config.md platform | mobile = Mobile column of the budgets |
| run all | phrase | no | run the chain until the first FAIL |

Examples:
- `/blender prop "Wooden chair" ref=chair.png`
- `/blender match "Desk lamp" ref=front.png,side.png theme=realistic`
- `/blender film "Robot in the rain" seconds=12 size=2.39:1 theme=realistic`
- `/blender scene "Night market" theme=anime`
- `/blender char "Knight" target=dual_cage rig anim=idle,walk`
- `/blender prop "Burger" theme=cartoon tris=2000`
- `/blender fx "Cyan slash" fx=lowpoly`
- `/blender render "Turntable" seconds=5 size=1:1`
- `/blender fix` (works on the object in Blender)
