# Render settings

Contents: 1 engine and quality | 2 speed | 3 colour | 4 problems | 5 files | 6 passes

## 1. Engine and quality
| | EEVEE | Cycles | Workbench |
|---|---|---|---|
| Good for | films, stylized and toon looks, tests | realism, glass, soft shadows, product stills | animatics |
| Time | seconds a frame | seconds to minutes | under a second |
| Needs | a graphics card | runs on anything | anything |

| quality | Size | EEVEE samples | Cycles samples | Use |
|---|---|---|---|---|
| draft | 35 % | 8 | 16 | timing |
| preview | 50 % | 24 | 48 | judge light and movement |
| final | 100 % | 64 | 160 | delivery |
| master | 100 % | 128 | 512 | hero stills, print |
Denoise is on by default in Blender for Cycles; `denoise=false` only for passes that are cleaned elsewhere. Draft and preview take the fast filter, final the balanced one, master the best: without a graphics card the best filter takes longer than the picture itself.

## 2. Speed (largest effect first)
1. EEVEE instead of Cycles. 2. Smaller size: 1080p is enough for almost every screen. 3. Fewer samples with denoise. 4. No fog volume, or fewer lamps. 5. Instances instead of copies. 6. Hide what no camera sees. 7. Drawn animation: `step=2` renders every second frame and shows each for two, the film keeps its length. 8. Standing pictures: `reuse=true` copies a frame that looks like the one before; for drawn effects and stepped keys this happens by itself.

## 3. Colour
| Setting | When |
|---|---|
| view "AgX" | realistic and stylized: soft highlights |
| view "Standard" | cartoon, anime, comic, pixel, flat colours, logos: the colour you type is the colour you get |
| exposure | -1 to 1; more means the lamps are wrong |
| glow | 0-2: only shining parts (glow, neon, lamps, screens) light up the picture round them; also on white and with `transparent=true`; 0.3-0.5 quiet, 1 strong |
| grade | clean, cinematic, teal_orange, warm, cold, noir, vintage, horror, dreamy, neon; `grade_strength` 0-1.5; "none" removes it |
Pixel theme: no glow and no grade with bloom or vignette; it breaks the palette.

## 4. Problems
| What you see | Cause | Fix |
|---|---|---|
| all black | no light; camera inside an object; volume on the world; toon material in Cycles | scene audit; `look(views=["camera"], shading="solid")`; EEVEE |
| object missing | hidden for render, or on the wrong frame | scene audit warning "shown in the window but not in the render" |
| pink | missing texture | scene audit lists the files |
| speckles (fireflies) | tiny bright reflections | larger lamps, roughness over 0.1, denoise |
| simulation jumps or stands still | not baked | `sim_setup(kind="bake", objects=[...])` |
| cloth, hair or sprites cut off | clip distance or cell too small | camera_shot again; larger `cell_px` |
| video will not play | odd width or height | setup makes even sizes; do not set odd ones by hand |

## 5. Files
| Need | Call |
|---|---|
| Social video | `resolution="9:16"`, MP4 (default) |
| Wallpaper, print | `frame=`, `quality="master"`, PNG |
| Picture without background | `transparent=true` (no MP4: video has no transparency) |
| Work in another program | `file_format="exr"`, passes |
| Loop | orbit or a closed clip; first and last frame differ by one step, not zero |

## 6. Passes (EXR)
z (distance), mist, normal, vector (movement), cryptomatte (a mask per object), emission, shadow, ao: `passes=["z", "cryptomatte"]`. Only ask for them when someone will use them.
