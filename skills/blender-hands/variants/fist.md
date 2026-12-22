# Variant: fist from parts (armour, robots, low poly; closed or round a shaft)
For a hand that hangs on one bone and never opens. Fingers that must move: `human.md`.
Numbers in metres for a 1.8 m figure (another size: times height / 1.8), measured from the wrist: x = outwards, y = to the back, z = up; left hand, arm hanging. The right hand: every x negated.
| Part | Call | Points (x, y, z from the wrist) | Sizes |
|---|---|---|---|
| Palm | `curve_create_tube(points=[...], sizes=[...], sides=4)` | (0.001, 0, 0.012) (0.010, 0, -0.040) (0.015, 0, -0.088) | [0.046, 0.068] [0.052, 0.102] [0.038, 0.110] |
| 4 fingers | one tube each, `sides=6`, at y = -0.042, -0.014, 0.014, 0.041 (index finger in front) | (0.020, y, -0.076) (0.014, y, -0.108) (-0.014, y, -0.112) (-0.034, y, -0.088) (-0.028, y, -0.056) | 0.031 0.033 0.031 0.029 0.022; middle finger 4 mm longer, little finger 8 mm shorter and a tenth thinner |
| Thumb | `sides=6`, over the fingers | (-0.004, -0.046, -0.016) (-0.024, -0.062, -0.044) (-0.044, -0.050, -0.074) (-0.050, -0.018, -0.088) | 0.036 0.036 0.032 0.022 |

Round a shaft of 2.5-4 cm that runs front to back through (-0.018, 0, -0.088):
| Part | Points |
|---|---|
| Fingers | (0.018, y, -0.078) (0.012, y, -0.112) (-0.022, y, -0.122) (-0.050, y, -0.102) (-0.046, y, -0.074) |
| Thumb | (-0.010, -0.046, -0.022) (-0.030, -0.064, -0.052) (-0.056, -0.050, -0.082) (-0.066, -0.016, -0.094) |

Then join the parts with `mesh_transform_and_assemble(join_objects=[...])`, turn the hand (and the shaft with it) at the wrist, and bind everything to the hand bone: `bind_mode="RIGID_BONE"`. A glove or gauntlet: the same with sizes times 1.15 and a plate over the back of the hand (`mesh_from_outline`).
Tris: 308 per hand [MEASURED]. Look at it from the front, the side and the palm: no finger floats, the thumb lies over the index and middle finger.
