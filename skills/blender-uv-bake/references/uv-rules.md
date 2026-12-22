# UV rules

Contents: 1 seams | 2 packing and margin | 3 section A palette | 4 section B baked | 5 sizes

## 1. Seams
| Where | Why |
|---|---|
| On hard edges | the shading break hides the seam |
| In hidden areas (underside, back, inside) | invisible |
| Along edge loops | clean island edges |
| Never across a hand/face front view, never through the middle of a flat visible face | visible seam |
| Characters: down the inner arm/leg, behind the ear/neck, under the jaw | convention that hides seams |

## 2. Packing and margin
| Item | Rule |
|---|---|
| Margin (padding) between islands | at least 2 px at 128, 4 px at 256-512, 8 px at 1024 [START] |
| Bake margin | at least the same as the island margin |
| Rotation | allow only if the texture has no directional detail |
| Coverage | aim for over 80 percent of UV space used [START] |

## 3. Section A: palette textures (voxel, lowpoly, pixel and flat-colour themes)
| Item | Rule |
|---|---|
| One call | `bake_maps(lp_obj_name=[...], palette=true, apply=true)` does all of this: one colour per face, up to 256 colours, 4 x 4 pixels each, one material |
| By hand: texture | 16x16 to 64x64 palette, one texel per color |
| By hand: UV | island collapsed onto the texel center of its color: place UVs at (x + 0.5)/W, (y + 0.5)/H |
| Filtering | nearest, also in the other program; mention it in the export report |
| Gradients | read per face: a colour run becomes one tone per face; a smooth ramp needs its own row in the palette |
| Audit | audit_uv density does not apply; check UVs inside 0-1 and unique colors count |

## 4. Section B: baked textures (stylized, realistic)
| Item | Rule |
|---|---|
| Unwrap | angle-based or conformal; then pack |
| Maps | normal (required for realistic), AO optional, curvature optional, base color painted or projected |
| HP/LP | `_HP` and `_LP` names; same origin and scale |
| Verification | LP + normal map vs HP in the same light |

## 5. Sizes [START]
Use `texture_size_by_role` in config.md. Smaller first; raise only if the density audit fails at the size you picked.
