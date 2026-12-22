# Symptom table

Contents: A shading and normals | B UV and bake | C scale, axis, export | D rig and deformation | E animation | F VFX and physics | G modular and misc | H theme looks and sculpting | I light, camera, render | J reference match | K hair and faces

CHECK scripts live in `docs/blender/scripts/`. Snippet names refer to `bpy-recipes.md`.

## A. Shading and normals
| Symptom | Likely cause | CHECK | FIX | Route |
|---|---|---|---|---|
| Black or dark patches | flipped face normals; negative scale | `audit_mesh.py` -> negative_scale; face-orientation overlay screenshot | apply scale (recipe R1); recalc normals (R2) | none |
| Faceted look on a mesh meant to be smooth | faces not smooth-shaded | read `me.polygons[i].use_smooth` ratio | shade smooth (R9, version dependent: introspect) | none |
| Weird smooth shading streaks | ngons or long thin triangles | `audit_topology.py` -> ngons, thin_quads | triangulate/rebuild those faces | blender-topology-fix |
| Hard edges look soft or soft edges look hard after export | smoothing / sharp data not exported or engine recalculates | `export_asset.py` options_used (normals) | export normals; engine import: use imported normals (engine.md) | blender-export |
| Shadow terminator artifacts | low-poly + smooth shading | screenshot under a grazing light | add one support loop or split hard edge | blender-topology |

## B. UV and bake
| Symptom | Likely cause | CHECK | FIX | Route |
|---|---|---|---|---|
| Texture stretched | non-uniform scale or bad unwrap | `audit_uv.py` density out of tolerance; scale in audit_mesh | apply scale; re-unwrap; repack | blender-uv-bake |
| Visible seams in the engine | low bake margin; seam across smooth area | bake margin value; screenshot | raise margin; move seams to hard edges | blender-uv-bake |
| Normal map bumps look inverted | green-channel convention mismatch | engine.md Materials row "Normal map" | flip green channel on bake/import | blender-material |
| Bake has skewed or floating artifacts | cage or ray distance wrong; HP/LP misaligned | cage_extrusion, max_ray_distance; overlay screenshot | tune cage; align HP and LP origins and scale | blender-uv-bake |
| Colors differ between Blender and engine | color space; lighting | texture colorspace per slot (engine.md) | base color sRGB, data maps Non-Color | blender-material |

## C. Scale, axis, export (the file is opened in another program)
| Symptom | Likely cause | CHECK | FIX | Route |
|---|---|---|---|---|
| Wrong size in engine | unit scale or FBX scale option | `scene_info.py` unit_scale; import test cube (engine.md) | set scale option per engine.md; apply transforms | blender-export |
| Rotated 90 degrees in engine | axis options; unapplied rotation | audit_mesh rotation_applied; axis in options_used | apply rotation; set forward/up per engine.md | blender-export |
| Textures or materials missing after export | textures not exportable (custom nodes) | material node types (blender-material pbr-minimum) | rebuild as Principled + image nodes | blender-material |
| Extra objects in the file | `use_selection` false | export_asset.py options_used | select only deliverables; use_selection True | blender-export |
| Animations missing | action not exported; option name differs by version | introspect the exporter properties | set the version's animation option | blender-export |
| Tri count higher in engine | engine counts after triangulation; modifiers not applied | audit_mesh `tris` (evaluated) vs engine number | compare triangles, not vertices; apply modifiers | blender-export |
| Face or cloth does not move in the file | shape keys lost because modifiers were applied on export | `export_asset` result `notes` | let `export_asset` leave the modifiers off, or apply them before making the keys | blender-export |
| 3D print is 1000 times too small | STL has no unit; metres were written | size in the slicer | `export_asset(fmt="STL")` writes millimetres | blender-export |

## D. Rig and deformation
| Symptom | Likely cause | CHECK | FIX | Route |
|---|---|---|---|---|
| Mesh tears or spikes when posed | unweighted verts; > max influences | `audit_rig.py` unweighted_verts, max_influences | assign weights; limit total; normalize | blender-rig |
| Pinching or flattening at elbow/knee | too few loops; pole at joint | `audit_topology.py` ARMATURE set: poles_near_joints; loops count | add joint loops; move poles | blender-topology-fix |
| Candy-wrapper twist at forearm | one twist joint | pose forearm 90 degrees, screenshot | add 1-2 twist bones or distribute rotation (rig variants) | blender-rig |
| Fingers cross-influence | weights bleed between fingers | per-finger vertex group check (audit_rig deform_bones_without_weights) | isolate weights per finger | blender-hands |
| Left and right deform differently | asymmetric mesh or weights | `audit_topology.py` SYMMETRIC=True | mirror mesh/weights | blender-topology-fix, blender-rig |
| Mesh does not follow the bones | missing Armature modifier or parent | audit_rig armature_modifier_present | add modifier / re-parent | blender-rig |

## E. Animation
| Symptom | Likely cause | CHECK | FIX | Route |
|---|---|---|---|---|
| Loop pops | first and last pose differ | `audit_anim.py` loop_open_channels | copy first key to last frame | blender-animate |
| Foot sliding | travel speed vs stride | measure root drift per cycle (audit_anim ROOT_BONE) | match speed to stride or use engine root motion (engine.md) | blender-animate |
| Wrong clip length in engine | fps mismatch | scene fps vs engine.md fps | set fps before keying | blender-animate |

## F. VFX and physics
| Symptom | Likely cause | CHECK | FIX | Route |
|---|---|---|---|---|
| Flipbook jitters or clips | subject touches frame edge; camera moved | `audit_flipbook.py` clipped_frames | widen padding; lock camera | blender-vfx-flipbook |
| Effect invisible on light background | additive blend on white | readability screenshots (dark + light) | alpha or cutout; raise contrast | blender-vfx |
| Transparent sorting glitches | overlapping alpha meshes | count overlapping layers | additive, cutout, or fewer layers | blender-vfx-mesh |
| Simulation too slow | too many faces or pieces | face count of the cloth, `pieces` | fewer faces, thickness and detail after the bake | blender-vfx-sim |
| Cloth falls through the body | cloth too coarse; body has no collision | `sim_setup(kind="list")` | `collide_with=[...]`, more faces, start farther away | blender-vfx-sim |
| Pieces explode at the first frame | they overlap at the start | wireframe `look` at frame 1 | leave a gap; `blast=0` | blender-vfx-sim |
| Physics differs from the last try | not baked, or frames were skipped | scene audit "unbaked" | `sim_setup(kind="bake")` | blender-vfx-sim |
| Smoke or fire not in the file | volumes stay in Blender | file content | `render_output(action="sprites", directions=1)` | blender-render |

## G. Modular and misc
| Symptom | Likely cause | CHECK | FIX | Route |
|---|---|---|---|---|
| Gaps or black lines between modules | pieces not snapped; mismatched edges | compare boundary vertex positions | snap to kit grid; weld | blender-model |
| Z-fighting | overlapping coplanar faces; interior faces | `audit_topology.py` / select interior faces (R7) | delete interior duplicates | blender-topology-fix |
| Jagged silhouette far away | too few segments on curves | silhouette screenshot at gameplay distance | add segments only on silhouette | blender-topology |

## H. Theme looks and sculpting
| Symptom | Likely cause | CHECK | FIX | Route |
|---|---|---|---|---|
| Toon or cel look is black, flat white or missing in the render | Cycles render (Shader to RGB is EEVEE-only) | `scene.render.engine` | render in EEVEE (`look_apply_theme` sets it) | blender-render |
| Colours look washed out | AgX view transform on a flat-colour theme | `view_settings.view_transform` | Standard for stylized, toon, cel, comic and pixel looks | blender-material |
| No light bands on a toon object | world light too bright | `look_apply_theme` result `world_split` | apply the look with `render=True` (dims the world for lighting only) | blender-material |
| Outline missing or pokes through | no `KIT_Outline` modifier, or width too big on thin parts | `look_apply_theme(action="check")` | re-apply; lower `outline_width` | blender-material |
| Blotchy cel shadows on faces | default normals | `look` in material view | transfer normals from a simple shape; smooth the face | blender-sculpt |
| Pixels shimmer between frames | camera not on the pixel grid; motion not stepped | render 3 frames | pixel theme timing (stepped); static camera | blender-camera |
| A sculpt stroke did nothing | radius under the edge length | result `warnings` (coarse) | `mesh_sculpt(op="remesh")` first | blender-sculpt |
| Sculpt spikes or lumps | strength too high for the density | wireframe `look` | `mesh_sculpt(op="smooth", iterations=3)` | blender-sculpt |

## I. Light, camera, render
| Symptom | Likely cause | CHECK | FIX | Route |
|---|---|---|---|---|
| Picture is black | no light, no camera, camera inside an object, or a fog volume over a sky | `look` brightness; scene audit | `scene_light_rig(preset="three_point")`; `camera_shot(action="audit")`; fog as a box, not in the world | blender-light |
| Too dark or too bright | exposure, lamp strength for another size | `look(shading="rendered")` brightness | `exposure=` in `scene_light_rig`; the rig scales itself to `target` | blender-light |
| Flat, no depth | light from the camera side, as strong from everywhere | same picture in grey | key light from the side, weaker fill, rim light | blender-light |
| Subject disappears in the background | same brightness and colour | same picture in grey | rim light, `backdrop` or background lighter or darker | blender-light |
| Grain, dancing dots | too few samples, no denoiser, small lamps | samples value; `note` in the job | samples x2, denoise, larger lamps | blender-render |
| Render takes hours | samples, volumes, 4k | `seconds_per_frame` | EEVEE, 128 samples + denoise, 1080p | blender-render |
| Nothing moves in the video | physics not baked, frames outside the animation | job `warnings` (frozen) | bake; check the frame range of the shot | blender-render |
| Video starts with the wrong camera | timeline marker missing | `camera_shot(action="list")` | make the shot again with its `frames` | blender-camera |
| Things look tiny, like toys | too much background blur, camera too high | f-stop, camera height | `fstop` 5.6 or more, eye height | blender-camera |
| Changes are not in the render | the job runs on a copy from the moment it started | job start time | start the job again | blender-render |

## J. Reference match
| Symptom | Likely cause | CHECK | FIX | Route |
|---|---|---|---|---|
| Does not look like the picture | built from memory, or only the size matches | `render_mask_compare` IoU per view | measure the views, blockout from the outlines | blender-ref |
| Hole of a handle or chair back is closed | openings were filled | `gaps_closed` in the result | `ref_measure(holes="keep")` or `holes_px` | blender-ref |
| Windows became holes | glass is brighter than the frame | saved mask | `ref_measure(holes="fill")` | blender-ref |
| Shape right from the side, wrong from the front | width was guessed | `assumed` in the result | measure the FRONT view or ask for the width | blender-ref |

## K. Hair and faces
| Symptom | Likely cause | CHECK | FIX | Route |
|---|---|---|---|---|
| Bald spots | region group too small, too few strands | `look` from the back and top | paint the group, higher `count` | blender-hair |
| Hair stands off like a tent | too stiff or too long for the comb direction | side view | `droop` up, `comb` down, shorter | blender-hair |
| Hair missing in the exported file | strands do not travel | export format | `output="locks"` or `output="cards"` | blender-hair |
| Blink does not close | eyelid has too few loops | close-up at the blink frame | more loops on the lid; blink value up to 1.0 | blender-face |
| Smile looks like pain | only the mouth moves | close-up | add the eyes: cheeks up, lids a little closed | blender-face |
