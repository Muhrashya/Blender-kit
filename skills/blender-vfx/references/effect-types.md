# Effect types

Contents: 1 classification | 2 timing | 3 effect recipes | 4 what leaves Blender

The theme (realistic, stylized, lowpoly, voxel, cartoon, anime, comic, pixel, or a custom one) is defined in `docs/blender/reference/vfx-themes.md`; full per-effect recipes are in `cookbook.md`.

## 1. Classification
| Type | Good for | Method in Blender | For a file it becomes | Skill |
|---|---|---|---|---|
| Texture | masks, noise, ramps, glow shapes | procedural or painted | PNG 128-256 | blender-vfx-texture |
| Mesh | slash, shockwave ring, beam, dome, aura, vortex | simple shape + UVs, moved with keys | FBX/GLB + mask | blender-vfx-mesh |
| Trail | sword or projectile tail | strip mesh or curve that follows | strip texture + recipe | blender-vfx-texture |
| Drawn | fire, smoke, explosion, slash, portal in cartoon, anime, comic or stylized look | `fx_drawn`: new shapes in every drawing | sprite sheet | blender-vfx |
| Volume | realistic smoke, fire, fog, magic mist | `sim_setup(kind="smoke")`, `kind="fire"` | sprite sheet | blender-vfx-sim |
| Particles | sparks, embers, dust, rain, snow | `sim_setup(kind="embers")` and others | one small mesh + spec, or a sheet | blender-vfx-sim |
| Pieces | breaking things, debris | `sim_setup(kind="fracture")` | meshes with pivots and keys | blender-vfx-sim |
| Flipbook | anything soft in 2D or real time | rendered frames packed in one sheet | PNG sheet + JSON | blender-vfx-flipbook |
| Baked motion | cloth, jelly | simulation, then shape keys | mesh with morph targets | blender-vfx-sim |
Cheapest first for files: texture + mesh, then flipbook, trail, pieces, baked motion. In a Blender render the cheapest is the one that needs the fewest looks to get right.

## 2. Timing [START]
| Effect | Seconds |
|---|---|
| Hit / impact | 0.15-0.4 |
| Slash | 0.2-0.5 |
| Explosion | 0.5-1.5 (its smoke 3-6 in a film) |
| Magic cast | 0.6-2 |
| Ambient loop | 2-4 |
Life curve: build 10-20 percent -> peak 20-30 percent -> fade 50-70 percent. Big things are slow: a building falls for seconds, a cup breaks in a tenth.

## 3. Effect recipes (outline)
| Effect | Type | Assets | Recipe highlights |
|---|---|---|---|
| Slash | mesh | curved strip (about 32 tris) + streak mask | mask runs along the length, scale up, fade out, bright add |
| Shockwave | mesh | annulus (about 64 tris) + ring mask | scale 0 -> max, fade, bright add |
| Beam | mesh | open tube 8 sides (no caps) + gradient mask | mask runs along, width pulse |
| Smoke puff | volume or flipbook | 4x4 or 6x6 sheet, grayscale + alpha | lit softly; tint later when it is a file |
| Explosion | volume or flipbook + mesh | fire, smoke, ring, pieces, lamp | stagger: flash, fireball, ring, pieces, smoke |
| Aura | mesh | scaled copy shell + noise mask | noise moves upwards, edges brighter than the middle |
| Shield dome | mesh | hemisphere (about 100 tris) + hex mask | ripple from the hit point |
| Debris | pieces | 8-30 pieces | physics baked to keys |

## 4. What leaves Blender
Volumes, particle systems, physics settings, geometry nodes and procedural materials exist only in Blender. For a Blender film that is no limit. For a file: bake them to textures, meshes, keys, shape keys or sprite sheets and describe the rebuild in the FX spec.
