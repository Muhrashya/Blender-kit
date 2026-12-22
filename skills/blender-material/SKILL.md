---
name: blender-material
description: "Use when something in Blender needs a surface or a look - metal, wood, stone, glass, water, skin, cloth, food, plastic, rust, dirt, wear, glow - or a theme look (cartoon, anime, comic, pixel, low poly), colours, transparency, gleam, shader or compositor node graphs, or textures that another program can read. Triggers: material, texture, color, shader, glass, metal, warna, bahan, tekstur."
---
# Material (real surfaces, theme looks, files)

## Requires
The object at real size with applied scale. `docs/blender/theme.md`. UVs (blender-uv-bake) only for painted or baked textures. For a file: `docs/blender/engine.md` Materials rows.

## Inputs
Object names | what each part is made of | theme | colours (hex from the reference, `ref-analysis.md` section 6) | closest view | stays in Blender or leaves as a file.

## Steps
1. LIST the parts and say what each is made of ("legs: old oak; seat: red leather"). One material per kind of surface: `MAT_<Asset>_<Part>`. Same surface = same material.
   A picture shows the design? Then its drawing is the paint: `ref_trace(asset_name="Knight")`, `material_from_ref(objects=[...all parts...], asset_name="Knight")`: colours, rims, emblems and shades from the picture in one crisp texture (blender-ref step 8), checked with `ref_compare_look`. Steps 2-4 only for what no picture shows.
2. THEME DECIDES THE WAY:
   | Theme | Way |
   |---|---|
   | realistic, stylized | step 3, then `look_apply_theme(action="check")` |
   | lowpoly, voxel, pixel | flat colours or a small palette: `material_apply_preset(preset="stylized_pbr", base_color="#C0392B", secondary_color="#C0392B")`, then step 4 |
   | cartoon, anime, comic | flat base colours first, then step 4 turns them into toon, cel or halftone shading with outlines |
3. REAL SURFACES: `material_apply_preset(obj_name="SM_Table", preset="wood_warm", wear=0.4, dirt=0.3)`. 58 surfaces with pattern, relief and roughness in real size (`preset="list"`, table and tricks: `references/surfaces.md`). `base_color` recolours any of them, `scale` changes the pattern, `slot` picks one of several materials. Light panels, emblems, magic: `preset="glow"` shows exactly its colour; the shine round it is `render_output(action="setup", glow=0.4)`.
4. THEME LOOK: `look_apply_theme(theme=<theme>, obj_names=[...])`: PBR, painted, flat, 3-step toon, 2-tone cel with rim, halftone, plus outline and render settings; `action="check"` says what is missing, `action="remove"` brings the originals back. A custom theme passes its `based_on` theme.
5. CHANGE COLOURS later: `material_recolor` (hue, tint, replace, split by colour).
6. SOMETHING SPECIAL: `node_graph_build` with own nodes or the macros "triplanar_pbr", "edge_cavity_wear", "subd_micro_displacement", "gn_surface_scatter", "gn_curve_profile_sweep", "comp_cinematic_glare_grade". Gleam: `surface_add_gleam_effect`.
7. LOOK in the real light: `look(shading="rendered")`, close and from the shot camera. Compare with the reference: colour, how sharp the reflections are, size of the pattern. Change one value at a time.
8. LEAVES BLENDER? `bake_maps(lp_obj_name="SM_Table", maps=["DIFFUSE", "ROUGHNESS", "METALLIC", "NORMAL"], apply=true)`: one material made of pictures that every program reads; the live one stays in the file. Flat colours: `bake_maps(lp_obj_name=[...], palette=true, apply=true)`, one tiny picture for the whole model. Details: `references/pbr-minimum.md`.
9. AUDIT: names with `audit_run_isolated(audit_type="naming")`; palette pictures with `audit_type="visual_match"` (`bleed_ratio`), painted ones by looking.

## Hard rules
| Rule | Detail |
|---|---|
| Say the stuff, not the colour | "brown" is not a material; decide wood, leather, rust or bread first |
| Nothing is one flat value | realistic: colour, roughness and relief all vary a little; toon and flat themes: clean colours |
| Roughness carries realism | fingerprints, dust and wear change roughness more than colour |
| Real brightness | base colours between #1E1E1E and #EBEBEB; pure black and white look false |
| Metal is 0 or 1 | half-metal only for dirt on metal and car paint |
| Colour spaces | base colour sRGB; every other map Non-Color |
| Files | procedural surfaces are baked before export; no glass or skin shader travels without loss: say so |

## Done when
Every part has its surface; the rendered close view matches the reference or the brief; no white, black or stretched patches; the theme check passes; for files the baked maps exist and are applied.

## On fail
| Failure | Action |
|---|---|
| Colours are not those of the picture | `ref_compare_look` names the places; paint from the picture instead of choosing by eye; light `preset="painted"`, view "Standard" |
| Looks like plastic | more roughness variation, `wear=0.3`, `dirt=0.3`, a softer key light, right pattern size |
| Metal or glass is black | nothing to mirror: sky or lamps with `scene_light_rig(hdri="studio")` |
| Pattern too big or small | object not at real size, or `scale=` |
| Grain runs the wrong way | it follows the longest side: model planks as separate boards |
| Unknown surface | take the nearest one, change `base_color` and `roughness`, or step 6 |
| Dark facets | `custom_normal` data from an import: clear it, set the shading again |

## Next
blender-rig (moving things), blender-light, or blender-qa.
