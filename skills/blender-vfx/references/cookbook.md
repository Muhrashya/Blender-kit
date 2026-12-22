# VFX cookbook

Contents: 1 how to read | 2 impacts and melee | 3 explosions and elements | 4 magic and buffs | 5 projectiles and beams | 6 environment and misc

## 1. How to read
Layers use fractions of the lifetime (t from 0 to 1). Asset kinds: M = mesh effect, F = flipbook, T = texture, C = chunks. Two columns: Simple shapes (low poly; also the start for cartoon, anime, comic, pixel and voxel: apply that theme's row of `docs/blender/reference/vfx-themes.md`; voxel replaces curves with cubes) and Realistic. Stylized sits between them. Every row is a starting recipe [START].
In a Blender film, F may be a live volume or particles instead (`sim_setup` kinds smoke, fire, embers, dust, rain). For a file, the values of the other program come from engine.md.
Cartoon, anime, comic and stylized fire, smoke, explosions, slashes and portals exist ready-made: `fx_drawn` (`drawn-effects.md`) is then the core layer; ring, debris, lamp and shake come from the rows below.
Layer stack order (back to front): glow, core, secondary shapes, sparks or debris, smoke or dust. Real-time files: pc 4-6 layers, mobile 2-3.

## 2. Impacts and melee
| Effect | Layers (kind, t-range) | Simple shapes | Realistic |
|---|---|---|---|
| Hit / impact | flash M or T 0-0.15; burst ring M 0-0.4; sparks F 0.05-0.6 | star-shaped flat flash, 6-8 shard meshes flying outward, hard alpha | bright flash, spark flipbook with motion blur, short dust puff |
| Slash | arc strip M 0-0.5 (U scroll); streak T; afterimage F optional | 1 tapered strip, 2 flat colors, scale pop | strip with noise mask, thin sparks, motion blur |
| Shockwave | ring M 0-0.6 (scale up, fade); dust F 0.1-0.8 | flat annulus, hard edge, 1 color | ring that bends the picture behind it (glass-like material; files: only if engine.md says so) + dust |
| Ground slam | crack decal T; ring M; debris C 0-1 | low-poly rock chunks (<= 10, <= 40 tris), cutout dust | cracks + 20-30 debris chunks + volumetric dust |
| Footstep dust | puff F 0-1 | 2-3 flat puff cutouts | soft dust flipbook, grayscale tinted |

## 3. Explosions and elements
| Effect | Layers | Simple shapes | Realistic |
|---|---|---|---|
| Small explosion | flash 0-0.1; fireball F 0-0.5; shockwave M 0-0.4; smoke F 0.3-1 | 3-layer: star flash, orange blob cutouts (6-8 frames), gray puffs | fire + smoke (volume, or a sheet of 32-64 frames), embers, a lamp that flashes |
| Big explosion | add debris C, camera shake | faceted rock shards, thick outlines | volume fire and smoke, 20-40 pieces, second smaller blast after 0.3 s, long smoke |
| Smoke puff / column | puffs F loop or one-shot | stacked low-poly spheres or cutout puffs | `sim_setup(kind="smoke")`, lit from the side |
| Fire / torch | flame F loop; embers T | 3 stacked cutout flames, flicker by scale | `sim_setup(kind="fire")`, embers, flickering lamp; file: looped sheet of 16-32 frames |
| Lightning | jagged strip M; flash T | thick zigzag strips, 2-3 variants | thin branching strips + glow + flicker |
| Water splash | crown M; droplets F | low-poly crown shards + blue cutout drops | droplet meshes + foam texture; real splashes need Blender's fluid domain (blender-vfx-sim notes) |

## 4. Magic and buffs
| Effect | Layers | Simple shapes | Realistic |
|---|---|---|---|
| Magic cast + circle | circle T/M ground 0-1; rising particles F; burst 0.7-1 | flat glyph disc, 6-10 star sparks | layered noise glow, light shafts (fog + spot light) |
| Aura / buff | shell M (UV scroll); sparkle F loop | flat translucent low-poly shell, hard stripes | noise-scrolled shell + soft particles |
| Heal / sparkle | rising sparks F loop; ring M 0-0.5 | plus-signs and stars, hard alpha | soft glints + glow |
| Shield / barrier | dome M; hit ripple (dissolve or scroll) | hex-faceted dome, flat color | bright rim (Fresnel), noise distortion |
| Portal / vortex | swirl M strips; particles F | spinning strips, 2 colors | volumetric swirl bake + glow |
| Level-up / burst | ground ring M; vertical beam M; sparks F | flat beam, star sparks | volumetric beam + particle trails |

## 5. Projectiles and beams
| Effect | Layers | Simple shapes | Realistic |
|---|---|---|---|
| Projectile + trail | core M; trail strip T/M; impact (see Hit) | low-poly orb or dart, flat strip trail | glowing core, noise strip trail, motion blur |
| Beam / laser | tube M (UV scroll); muzzle F; impact F | open box/tube, 2 colors | layered tubes with noise, bloom |
| Muzzle flash | star M or F 0-0.15 | 4-6 point star, flat | one or two bright frames, a lamp for one frame, a little smoke |

## 6. Environment and misc
| Effect | Layers | Simple shapes | Realistic |
|---|---|---|---|
| Pickup / collect | ring M; sparks F; glow T | spinning ring + star pop | glow + sparkle trail |
| Death / dissolve | dissolve mask T; fragments C; smoke F | low-poly shards, dissolve by threshold | noise dissolve + ash/ember particles |
| Dust / debris ambience | motes F loop | few flat motes | soft motes with depth |
| Spawn / teleport | ring M; beam M; sparks F | flat beam + ring | volumetric beam + particles |
No match for the request: build from the closest row, say which, and write the layers in the FX spec.
