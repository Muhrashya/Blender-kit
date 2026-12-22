# Brief: <name>

Written by /blender before any modeling. Every value carries a label (see ground-rules.md). Leave out the parts that do not apply.

| Field | Value | Label |
|---|---|---|
| Name | | [USER] |
| What it is, in one sentence | | [USER] |
| What for | picture / video or film / game or app / 3D print / just the object | [USER] or [ASSUMED] |
| Target | game_realtime / film_cinematic / dual_cage | from "What for" |
| Theme | realistic / stylized / lowpoly / voxel / cartoon / anime / comic / pixel / custom (docs/blender/theme.md) | [USER] (the reference picture or the prompt) |
| Reference picture(s) | path(s) or none | [USER] |
| What the user gets at the end | e.g. MP4, PNG 4k, GLB + textures + clips, the .blend | [USER] or [ASSUMED] |

## Object rows
| Field | Value | Label |
|---|---|---|
| Kind (variant of blender-model) | | |
| Real size (m) | W x D x H | [USER] or [ASSUMED] |
| Closest view | extreme close / close / medium / far | [USER] or [ASSUMED] |
| Bends or moves | yes / no, which parts | [USER] or [ASSUMED] |
| Surface | procedural / palette / baked PBR | [USER] or [ASSUMED] |
| Role and triangle budget (real-time files only) | | [START] or [USER] |
| Export profile, platform (real-time files only) | | [USER] |

## Film rows
| Field | Value | Label |
|---|---|---|
| Length in seconds | | [USER] or [ASSUMED] |
| fps and picture shape | 24, 16:9 | [START] |
| Where it is shown | phone / monitor / cinema / game | [USER] or [ASSUMED] |
| Mood in three words | | [USER] or [ASSUMED] |
| Beats (3-5 lines: opening, change, ending) | | |
| Who or what the viewer follows | | |

## Scene rows
| Field | Value | Label |
|---|---|---|
| Place, time of day, weather | | [USER] or [ASSUMED] |
| Size of the place, hero spot | | [ASSUMED] |
| Seeds of scatters and simulations | | [MEASURED] |

## Stage chain
(copy from skills/blender/references/routes.md for this mode)

## Open assumptions
-
