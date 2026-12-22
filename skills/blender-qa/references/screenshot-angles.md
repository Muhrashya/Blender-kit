# Pictures for checking

| Name | How | Use |
|---|---|---|
| front, side, back | `look(mode="angles", views=["front", "right", "back"])` | proportions, depth, hidden side |
| 3q | view `three_quarter` | overall read |
| top | view `top` | layout, symmetry |
| wire | `shading="wireframe"`, front and side | topology |
| xray | `shading="xray"` | bones inside the mesh, inner faces |
| joint_<name> | wireframe close-up from the bend side | joint loops |
| pose_<joint>_<n> | posed armature | rig test |
| dark / light | effect on dark and light background | effect readability |
| shot_<n> | `look(mode="shots", frame_count=3)` | what the viewer sees: start, middle, end |
| render | `shading="rendered"` | light, real materials, hair, fog |
| strip | `look(mode="frames", frame_count=6)` | movement |
| grey | the shot in black and white (`render_output` grade "noir" on a test frame) | does the subject stand out without colour |
File names: `qa_<name>.png`. Same camera for compare pictures. Look at the picture itself, not only at the numbers that came with it.
