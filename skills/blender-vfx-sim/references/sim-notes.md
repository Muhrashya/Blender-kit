# Simulation notes

Contents: 1 cloth | 2 rigid bodies and breaking | 3 water and weather | 4 smoke and fire | 5 Blender's own fluid domain | 6 for games

## 1. Cloth
| Thing | preset | pin | Extra |
|---|---|---|---|
| Flag | silk | left | wind 600-1200, direction_deg along +X; loop: shape_keys + loop |
| Cape | cotton | top (shoulder edge) or a vertex group | collide_with the body; body animation first, 10 frames of rest before it starts |
| Curtain | cotton | top | wind 100-200 |
| Tablecloth, blanket | cotton | none | collide_with the table |
| Sail, tarp | denim | corners as a vertex group | wind 1500 |
| Skirt | silk | top | collide_with the legs |
The tool subdivides a coarse sheet by itself (modifier KIT_DENSITY). Start the cloth in a calm pose without folds; let it settle 20-30 frames before the shot begins (start `frames` earlier than the shot).

## 2. Rigid bodies and breaking
| Value | Meaning |
|---|---|
| shape | auto = box for boxes, hull for the rest; "mesh" only for hollow standing things |
| mass_kg | default from the volume (like wood); equal materials need no value |
| bounce / friction | 0.2 / 0.5 stone and wood; 0.7 / 0.6 rubber ball; 0.05 / 0.9 sand bag |
| push | start speed in m/s: 2 = shove, 8 = throw, 20 = hit |
| pieces | 8-15 large chunks, 20-40 normal, 60-120 glass |
| impact | small pieces near this point, large ones far away |
| blast | 0 falls apart, 3 kicked, 8 explodes |
Origins move to the middle of each body, because it turns around them. Broken faces get their own material MAT_<name>_Inside. A wall that is hit: fracture without break_frame, then rigid_body with the pieces and the ball, `push` only on the ball (one call per speed).

## 3. Water and weather
| kind | Values |
|---|---|
| ocean | size in metres, strength 0.3 lake, 1 sea, 2.5 storm; foam 0-1; speed 0.6 looks larger |
| rain | speed 1; drift [2, 0, 0] = wind; short lens and dark background make it visible; add wet ground (roughness 0.15) |
| snow | speed 1; drift [0.5, 0, 0] |
| dust | in light beams with fog; scale 1-2 |
| embers | near fire, location at the flames, size [2, 2, 3] |
Without location and size the weather fills the space in front of the active camera: make the shot first.

## 4. Smoke and fire (procedural)
Fire: size = width in metres; strength 0.7 soft, 1.5 hot; speed 1. It brings a flickering lamp. Smoke: strength 0.5 thin, 2 thick; color "#1C1A19" = oil fire, "#D9D9D9" = steam; detail 1-2. Every frame renders at once, nothing to bake, no two seeds alike. Volumes need time in Cycles: 48 samples with denoise for tests.

## 5. Blender's own fluid domain [UNVERIFIED by the kit's tests]
For smoke that flows around things, splashes and pouring water. The kit has no tool for it; use `execute_code` and introspect first: `[p.identifier for p in bpy.types.FluidDomainSettings.bl_rna.properties]`. Quick start operators: `object.quick_smoke`, `object.quick_liquid` (check with `op_exists`, ground-rules.md section 3). Low resolution first (48-64), save the .blend, set a cache folder, bake once, then raise the resolution. Say in the report that this part was not checked by the kit.

## 6. For games
| Effect | Deliver |
|---|---|
| Smoke, fire, explosion | flipbook: camera, transparent film, Standard view (blender-vfx-flipbook) |
| Breaking prop | pieces with origins in their middle, plus the falling clip when wanted |
| Cloth, flag | shape-key mesh, 8-16 keys, loop closed |
| Rain, snow | one drop mesh + the values from the FX spec; the target spawns them |
Before export remove physics settings and helpers: `sim_setup(kind="remove", objects=[...])`.
