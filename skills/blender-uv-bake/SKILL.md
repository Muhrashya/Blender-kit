---
name: blender-uv-bake
description: "Use for UV unwrapping, auto-seams, texel density, island packing, colour palettes for low-poly models, and baking normal, AO, curvature, glow or procedural materials to pictures that other programs read. Triggers: UV, unwrap, seam, texel density, bake, palette, normal map, AO, texture stretched."
---
# UV and bake (materials become pictures)

## Requires
A mesh whose shape is final (`audit_type="mesh"` passes). Pictures on a mesh are needed for files that leave Blender, painted textures, and fine relief from a detailed mesh. Procedural surfaces in a Blender render need none of this: skip the stage.

## Inputs
Object names | theme | does it leave Blender | picture size (`config.md`) | the detailed mesh, if its relief is wanted.

## Steps
1. WHICH WAY?
   | Model | Way | Result |
   |---|---|---|
   | low poly, voxel, flat colours, light panels | step 2, palette | one picture of 16-64 px and one material for the whole model |
   | real surfaces (wood, rust, skin), painted look | steps 3-5 | pictures of 512-4096 px |
   | light mesh that shall look like a detailed one | steps 3-5 with `hp_obj_name` | normal map |
2. PALETTE: `bake_maps(lp_obj_name=["SM_Body", "SM_Sword"], palette=true, apply=true, asset_name="Knight")`. One colour per face, read from the materials as they look, metal and glow included. Needs no UVs, nothing can stretch or bleed. See-through parts keep their own material (the answer names them). Then go to step 6.
3. UNWRAP: `uv_unwrap_and_pack(obj_name="SM_Table", method="auto_seams")`.
   | Shape | `method` |
   |---|---|
   | most things | `auto_seams` (seams on hard edges, `seam_angle_deg`) |
   | smooth shells, cloth | `conformal` |
   | many small parts, machines | `smart_project` |
   | boxes, pipes, balls | `cube_project`, `cylinder_project`, `sphere_project` |
   | every facet its own cell for painting | `zero_bleed_facet_atlas` |
   Seams and margins: `references/uv-rules.md`.
4. SIZE: at least the pixels the object covers in its closest picture, rounded up to 512, 1024, 2048 or 4096. Many objects side by side in one world: one density for all with `scale_to_target_density=true, target_density_px_per_m=` the number in config.md.
5. BAKE: `bake_maps(lp_obj_name="SM_Table", maps=["DIFFUSE", "ROUGHNESS", "METALLIC", "NORMAL"], texture_size=1024, apply=true)`; glow `"EMIT"`, corners `"AO"`. From a detailed mesh: `hp_obj_name="SM_Table_HP"`, `cage_extrusion=0.02`. By hand: `references/bake.md`.
6. LOOK: `look(shading="material")` before and after. Same colours, no black or white patches, no lines at the seams.
7. AUDIT: `audit_run_isolated(audit_type="uv", target_objects=[...], texture_px=1024)` (`docs/blender/scripts/audit_uv.py`), and `audit_type="visual_match"`: `bleed_ratio` at most 0.05 (it judges small colour pictures; a drawing or photo is judged by looking, or with `ref_compare_look`). Pictures lie in `<session_dir>/assets/<asset>/textures/` and inside the .blend.

## Hard rules
| Rule | Detail |
|---|---|
| Shape first | every change of the mesh afterwards means unwrap and bake again |
| Inside 0-1 | all islands, except for tiling and trim textures (say so in state.md) |
| Colour spaces | base colour and glow sRGB; roughness, metal, normal, AO Non-Color |
| Lined up | detailed and light mesh at the same place, scale applied |
| Live version stays | `apply=true` keeps the old materials in the file; never delete them |

## Done when
Both audits pass; the pictures exist, are named `T_<Asset>_<Map>`, and the model looks the same with them.

## On fail
| Failure | Action |
|---|---|
| Stretched | other `method`, or a lower `seam_angle_deg` (more seams) |
| Seams visible | larger `island_margin`, seams on hidden or hard edges |
| White or black patches | overlapping islands: unwrap again; from a detailed mesh: `cage_extrusion` up |
| Density out of tolerance | `scale_to_target_density=true` |
| Palette looks speckled | the material has a pattern: use steps 3-5, or give it a plain material first |
| Too many pictures for a game | palette, or join objects before the bake |

## Next
blender-rig (things that move), blender-qa, blender-export.
