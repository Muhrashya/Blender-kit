# VFX themes (8 built-in themes, plus custom themes)

Contents: 1 theme table | 2 build checklist per theme | 3 audit presets | 4 common errors

fx_theme = the `fx=` argument, else config.md `fx_theme`, else config.md `theme` (the old keys `fx_style` and `style` still work). A custom theme uses the row of its `based_on` theme unless its VFX field says otherwise. All numbers are [START] values, not engine limits. The same life curve applies to every theme: build 10-20 percent, peak 20-30, fade 50-70 of the lifetime.

![Four of the themes compared](figures/vfx-style-compare.png)
![Life curve and layers](figures/vfx-life-curve.png)

## 1. Theme table
| Theme | Shape language | Alpha edges | Colour | Noise | Frame texture size | Flipbook frames | FX mesh triangles | Motion | Glow | Impact lifetime | Smoke and dust |
|---|---|---|---|---|---|---|---|---|---|---|---|
| realistic | organic, irregular, turbulent | soft gradients, translucency | wide ramps (for example dark red to orange to yellow to white), subtle variation | multi-octave | 256-512 | 16-64 (smooth) | 100-500 | smooth easing, secondary motion, motion blur | subtle, physically plausible bloom | 0.3-0.8 s | volumetric look, lit |
| stylized | simplified readable shapes, some curl | semi-soft, cartoon edge | 3-5 saturated colours | 1-2 octaves | 128-256 | 8-24 | 30-150 | snappy ease with small overshoot | strong additive glow | 0.2-0.6 s | puffy cartoon clouds |
| lowpoly | faceted shards, flat discs, rings, stars, chunky silhouettes | hard cutout (alpha almost 0 or 1) | 2-4 flat colours + 1 highlight | none: use shape variation | 64-128 | 4-12, stepped (hold frames, feels like 8-12 fps) | 8-60 (shards 4-12 each) | stepped or snappy, scale pop with 10-20 percent overshoot, holds | flat emissive colour, no gradient | 0.15-0.5 s | stacked low-poly spheres or flat cutout puffs |
| voxel | cubes, square particles, pixel bursts | hard, pixel-aligned | 2-4 colours from the project palette | none | 16-64 with nearest filtering | 4-8, stepped | 12-120 (boxes) | stepped, positions snapped to the voxel grid | flat bright colour | 0.15-0.4 s | cube puffs |
| cartoon | bold round shapes with dark outlines: puffs, stars, swooshes | hard or semi-soft, outlined | 3-5 flat bright colours + outline | none: use shape variation | 128-256 | 6-16 | 30-150 | snappy, squash and stretch, smear frames | flat bright core, small soft glow | 0.2-0.5 s | puffy smoke balls with outlines |
| anime | sharp angular shapes: spikes, cracks, streaks | hard, with a soft glow layer | 2-3 tones per colour, white-hot core, coloured edge | 1 octave, cut to 2-3 tones | 128-256 | 6-16, on twos or threes | 20-120 | holds, then sudden bursts; impact frames | strong bloom on the core | 0.15-0.6 s | cel-shaded smoke with hard shadow shapes |
| comic | ink-outlined burst shapes, action lines, sound words | hard | flat colours + halftone dots, black ink | none: halftone dots instead | 128-256 | 4-12, held poses | 20-120 | a few held key poses, quick swaps | none: shapes and ink carry it | 0.2-0.6 s | flat puffs with ink lines and halftone shadows |
| pixel | square pixels, rings, pixel bursts | hard, pixel-aligned, no anti-aliasing | 4-16 palette colours, optional dithering | none: ordered dithering instead | 16-64 with nearest filtering | 4-8, stepped, about 8-12 fps | 8-60 | stepped; positions snapped to the pixel grid | flat bright pixels | 0.15-0.4 s | stepped pixel puffs |

## 2. Build checklist per theme
| Theme | Do | Do not |
|---|---|---|
| realistic | simulate or layer noise textures; render with motion blur; grayscale + alpha for tintable smoke; neutral lighting; larger frames | bake coloured lighting that conflicts with the scene; huge sheets without need |
| stylized | design a 3-5 colour ramp; strong silhouette first; ease with overshoot | photoreal noise; muddy gradients |
| lowpoly | `fx_drawn(look="facet")`, or draw with geometry first; render flat or emissive; hard alpha; stepped timing; at most 8 quantized colours | soft gradients, blur, many frames, fine noise |
| voxel | build from cubes on the project voxel grid; palette colours only; nearest filtering | non-grid rotations, smooth motion blur |
| cartoon | `fx_drawn(look="ink")` for fire, smoke, bursts; own shapes: draw the shape first; outline every layer; squash on the burst and stretch on the travel | noise textures, soft gradients, grey shadows |
| anime | `fx_drawn(look="cel")` for fire, slashes, bursts; own shapes: sharp silhouettes; white core with a coloured edge; an impact frame on the hit; hold the peak, then cut fast | smooth easing everywhere; muddy multi-colour gradients |
| comic | ink outlines; halftone in the shadow tone; a sound word on big hits | glow, blur, photographic smoke |
| pixel | render at the target pixel size; palette colours only; nearest filtering | anti-aliasing, blur, bloom, sub-pixel motion |

## 3. Audit presets (audit_fx_style.py PRESETS)
| Theme | Max soft-alpha ratio | Max quantized colours (3 bits per channel) | Frame range |
|---|---|---|---|
| realistic | none | none | 16-64 |
| stylized | 0.50 | 24 | 8-24 |
| lowpoly | 0.15 | 8 | 4-12 |
| voxel | 0.05 | 6 | 4-8 |
| cartoon | 0.25 | 12 | 6-16 |
| anime | 0.30 | 16 | 6-16 |
| comic | 0.10 | 10 | 4-12 |
| pixel | 0.02 | 16 | 4-8 |
Peak position 0.15-0.45 of the life and last-frame energy at most 10 percent of the peak apply to every one-shot flipbook. A custom theme is audited with its `based_on` preset (set `BASED_ON` in the script).

## 4. Common errors
| Error | Theme | Fix |
|---|---|---|
| Effect looks muddy | stylized, lowpoly, cartoon | cut colours, raise contrast, use hard edges |
| Effect looks cheap and noisy | realistic | add layering (flash, core, secondary, smoke), use motion blur, more frames |
| Looks inconsistent with the project | all | take colours from the palette in theme.md and the project's key art |
| Pops off at the end | all | fade tail: last frame energy under 10 percent of peak |
| Too many layers | all | cap by platform: pc 4-6 layers, mobile 2-3 |
| Outlines vanish or double up | cartoon, comic | one outline method per layer; scale the hull width with the effect's size |
| Hit feels soft | anime, comic | add an impact frame (1-2 frames of inverted or flat colour) and hold the peak |
| Pixels shimmer between frames | pixel, voxel | snap positions to the pixel or voxel grid; render at the target size |
