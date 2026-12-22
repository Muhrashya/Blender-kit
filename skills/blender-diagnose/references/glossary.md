# Glossary (answer concept questions from here, max 5 lines)

Contents: 1 meshes and textures | 2 movement | 3 light, camera, render, film

## 1. Meshes and textures
| Term | Meaning | Why it matters |
|---|---|---|
| Triangle (tri) | face with 3 vertices; everything is drawn as triangles | game budgets are counted in triangles |
| Quad | face with 4 vertices = 2 triangles | quads deform and subdivide predictably |
| N-gon | face with 5+ vertices | triangulates unpredictably; must be 0 |
| Valence | number of edges at a vertex | poles are valence != 4 |
| Pole | vertex with valence 3 (N-pole) or 5+ (E-pole) | needed to change loop count; harmful at joints |
| Edge loop | continuous chain of edges through quads | loops at joints let the mesh bend cleanly |
| Edge ring | parallel edges crossing a strip of quads | rings define limb cross-sections |
| Manifold | each edge shared by exactly 2 faces | non-manifold edges break bakes and exports |
| Normal | direction a face points | wrong normals cause dark shading |
| Tangent-space normal map | normals stored relative to the surface | needs matching convention (OpenGL +Y or DirectX -Y) |
| HP / LP | detailed version / light version of the same thing | the light one is exported, the detailed one is baked onto it |
| Subdivision (SubD) | Blender rounds a simple quad cage when it renders | smooth close-ups from few faces |
| Retopology | rebuilding a clean low mesh over a detailed one | clean flow for rig and UV |
| UV island | connected patch in UV space | seams separate islands |
| Texel density | texture pixels per meter of surface | keeps detail consistent across assets |
| Bake cage | slightly inflated LP used to cast rays to HP | wrong cage = skewed bake |

## 2. Movement
| Term | Meaning | Why it matters |
|---|---|---|
| Skin weights | per-vertex influence of each bone | max influences limited by engine |
| Influence | one bone's weight on one vertex | audit_rig counts influences |
| Shape key | a stored second shape of the same mesh, mixed in from 0 to 1 | faces, blinks, baked cloth |
| Keyframe | a value stored at one frame; Blender fills the frames between | poses and timing |
| Bake (physics) | the result of a simulation written down frame by frame | the same every time, needed before a render |
| Rest pose | pose the mesh was skinned in | A-pose reduces shoulder deformation |
| Root motion | body movement stored in the root bone | the game moves the character with it |

## 3. Light, camera, render, film
| Term | Meaning | Why it matters |
|---|---|---|
| Key, fill, rim light | main light, soft opposite light, light from behind | shape, contrast, separation from the background |
| HDRI | a picture of a whole surrounding used as light | natural light and reflections in one step |
| Volume, fog | air that catches light | depth, light beams; slow in Cycles |
| Focal length | how narrow the camera sees (mm) | 24 wide, 50 normal, 85 portrait |
| Depth of field, f-stop | what is sharp; small number = more blur | guides the eye; too much looks like a toy |
| Samples, noise, denoise | light tests per pixel; too few leave grain; a filter removes it | time against quality |
| EEVEE, Cycles | fast renderer, light-physics renderer | toon looks need EEVEE; glass and soft light are better in Cycles |
| View transform (AgX, Standard) | how bright light is squeezed into a picture | AgX for realistic, Standard for flat colours |
| Colour grade | colour change over the finished picture | mood; does not repair light |
| Animatic | the film with simple shapes and final cameras | shows mistakes while they are cheap |
| Flipbook, sprite sheet | pictures of a movement side by side in one file | cheap smoke and fire, 2D games |
| Overdraw | stacked transparent pixels drawn per frame | main cost of effects in games |
| LOD | lower-detail versions swapped by distance | games with many objects |
