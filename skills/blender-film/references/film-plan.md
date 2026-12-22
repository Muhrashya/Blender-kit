# Film plan

Contents: 1 shots and lengths | 2 how much detail | 3 cutting | 4 render time | 5 worked example

## 1. Shots and lengths [START]
| Film | Seconds | Shots | Shape |
|---|---|---|---|
| Logo or product reveal | 5-10 | 1-3 | static or orbit, then push in, hold 1-2 s |
| Commercial, social clip | 10-30 | 4-10 | hook in the first 2 s, product close-ups, end card |
| Trailer | 30-60 | 12-25 | slow start, faster cuts, title at the end |
| Short film scene | 30-90 | 8-20 | wide to place it, medium for action, close for feeling |
| Cutscene | 10-40 | 4-12 | first and last frame match the play camera |

| Shot | Seconds |
|---|---|
| Establishing, slow move | 3-5 |
| Medium with action | 2-4 |
| Close, reaction, detail | 1-3 |
| Fast action cut | 0.5-1.5 |
| Title or end hold | 2-3 |
Frames = seconds x fps. Give each shot its own frame range on one timeline: shot 1 frames 1-72, shot 2 frames 73-144, no holes.

## 2. How much detail
| Closest shot of the asset | Model | Surface | Movement |
|---|---|---|---|
| extreme_wide, background | simple shape, instances | one colour | none or a loop |
| wide, full | clear silhouette, main parts | basic material | body only |
| medium | real edges, seams, folds | roughness variation | hands and head |
| close, extreme_close | SubD, fine edges, sculpted detail | textures, dirt, hair | face, eyes, blinks |

## 3. Cutting
| Rule | How |
|---|---|
| Size step | wide -> medium -> close; two shots of the same size and side jump |
| Match the action | cut in the middle of a movement: end shot A and start shot B 4-8 frames into the same move |
| Look, then object | someone looks (close), then what they see (their view) |
| Transition | cut for almost everything; crossfade = time passes; fade to black = an end |
| Rhythm | long, long, short, short, long: change the length before the eye gets used to it |

## 4. Render time
Time = frames x seconds per frame. Measure it: render one frame of the heaviest shot (`frame=`), read `seconds_per_frame`, multiply, and tell the user before a final render of the whole film.
| Too slow | Change |
|---|---|
| EEVEE, few seconds a frame | fine for most films |
| Cycles, over a minute a frame | samples 128 + denoise, fewer lamps, no fog volume; or EEVEE |
| Everything | 24 fps not 30; 1080p not 4k; shorter shots |
Cartoon, anime, comic, pixel and low-poly looks render in EEVEE and are the fastest.

## 5. Worked example: "a 6 second film of a lonely robot in the rain"
Beats: 1 a small robot stands in the dark rain. 2 a lamp comes on; it looks up.
| Shot | Frames | Purpose | Call |
|---|---|---|---|
| 01 | 1-72 | place, loneliness | `camera_shot(name="Shot01", subject="ARM_Robot", size="wide", side="three_quarter", move="push_in", frames=[1, 72])` |
| 02 | 73-144 | hope | `camera_shot(name="Shot02", subject="ARM_Robot", size="medium", side="front", angle="low", move="static", frames=[73, 144], fstop=2.8)` |

| Order of work | Calls |
|---|---|
| 1 format | `render_output(action="setup", resolution="16:9", fps=24, grade="cold")` |
| 2 storyboard | ground, wall, post as boxes; `mesh_create_primitive(name="SM_Robot", shape="figure", size=1.2)`; both shots with `subject="SM_Robot"`; `look(mode="shots")` -> the user sees it |
| 3 robot | about 20 parts `SM_Robot_*` (blender-model), `material_apply_preset(preset="painted_metal", wear=0.45, dirt=0.35)`, eyes `preset="neon"`; the figure is deleted |
| 4 skeleton | `rig_build_armature(armature_name="ARM_Robot", preset="humanoid", bind_meshes=["SM_Robot_Head", "SM_Robot_Torso", ...])`: every part follows its own bone |
| 5 street | `asphalt` with `roughness=0.22` looks wet, `brick` with dirt, a lamp post from `curve_create_tube(smooth=true)`, `SM_Bulb`, two crates; the shots again with `subject="ARM_Robot"` |
| 6 light | `scene_light_rig(preset="night", target=["ARM_Robot"], camera="CAM_Shot01", strength=2, fog=0.12, practicals=[{"at": "SM_Bulb", "color": 3000, "on": 84, "flicker": "broken"}])`; the lamp hangs in front of the robot, so its face lights up when it looks there |
| 7 acting | `anim_pro_motion(armature_name="ARM_Robot", motion_type="poses", poses=[{"frame": 1, "lean": 8, "head": [0, 24, 0]}, {"frame": 90}, {"frame": 106, "look_at": "SM_Bulb", "lean": -5, "hold": 38}])` |
| 8 rain | `sim_setup(kind="rain")` |
| 9 check | `audit_run_isolated(audit_type="scene")`, `look(mode="shots", shading="rendered", frame_count=3)` |
| 10 render | `render_output(action="start", name="shot01", camera="CAM_Shot01", quality="preview")`, the same for shot 02; look; then `quality="final"` |
| 11 cut | `render_output(action="edit", name="film", clips=[{"source": "shot01"}, {"source": "shot02"}], fade_in_s=0.5, fade_out_s=1)` |
