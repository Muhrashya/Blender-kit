# Shot vocabulary

Contents: 1 shot sizes | 2 angles | 3 lenses and FOV | 4 composition | 5 formats

Conventional cinematography terms; values are [START] unless computed. The shot-list columns follow the idea of a StudioBinder shot list (size, angle, movement, lens, rig).

## 1. Shot sizes (`size=`)
| `size=` | Abbr | A person | A thing or a place |
|---|---|---|---|
| extreme_close | ECU | eyes, a finger | a screw, a label, a drop |
| close | CU | the face | the part that matters (handle, dial) |
| medium_close | MCU | head to mid-chest | the upper half |
| medium | MS | head to waist | most of it, edges cut |
| medium_wide | MLS | head to mid-thigh | the whole thing, tight |
| full | FS | whole body with a little margin | the whole thing with margin |
| wide | LS | small within the place | the thing and its surroundings |
| extreme_wide | ELS | tiny; the place dominates | a whole street, a landscape |
Rule: change size by at least one step between cuts so the cut reads.

## 2. Angles
| Angle | How | Effect |
|---|---|---|
| Eye level | `angle="eye"` | neutral |
| Low, worm | `angle="low"`, `angle="worm"` | power, scale, threat |
| High | `angle="high"` | vulnerability, smallness; good for products on a table |
| Overhead | `angle="top"` or `move="birdseye"` | overview, detachment, food |
| Dutch (rolled horizon) | `roll_deg=12` | unease, instability |
| Over the shoulder | `location` behind person A, `look_at` the face of person B | connection in conversations |
| Point of view | `location` at the eyes, `move="follow"` or `path`, `shake=0.15` | we are this person |

## 3. Lenses and field of view
Blender default sensor width is a property to read, not assume: `cam.data.sensor_width` (commonly 36 mm). The table below uses 36 mm width and a 16:9 sensor (height 20.25 mm), computed as FOV = 2 x atan(sensor / (2 x lens)).
| Lens | Horizontal FOV (deg) | Vertical FOV 16:9 (deg) |
|---|---|---|
| 14 mm | 104.3 | 71.7 |
| 18 mm | 90.0 | 58.7 |
| 24 mm | 73.7 | 45.7 |
| 28 mm | 65.5 | 39.8 |
| 35 mm | 54.4 | 32.3 |
| 50 mm | 39.6 | 22.9 |
| 85 mm | 23.9 | 13.6 |
| 135 mm | 15.2 | 8.6 |

| Lens range | Look |
|---|---|
| 14-24 mm | wide, expansive, visible perspective distortion near edges |
| 28-35 mm | moderate wide, natural storytelling |
| 40-60 mm | normal view |
| 70-135 mm | telephoto: compressed depth, isolated subject |
People and products 50-85 mm; rooms 24-28 mm; landscapes 24-35 mm; "far away and pressed together" 100 mm and more.
For another program: some count the vertical, some the horizontal field of view (engine.md Camera rows). Vertical from horizontal: vfov = 2 x atan(tan(hfov / 2) x height / width).
Dolly zoom: the subject keeps its size while lens / distance stays constant: lens(t) = lens0 x distance(t) / distance0.

## 4. Composition
| Aid | Rule |
|---|---|
| Rule of thirds | `place="left"` or `place="right"` puts the subject on a third line, with room in the direction it looks |
| Headroom | small gap above the head; more for wide shots |
| Lead room | leave space in the direction the subject faces or moves |
| Depth | foreground, mid, background layers; use depth of field when the style allows |

## 5. Formats
| Item | Value [START] |
|---|---|
| Aspect | 16:9 video, 9:16 phone, 1:1 and 4:5 social posts, 2.39:1 cinema |
| FPS | 24 for a film look, 25 or 30 for broadcast and web, 60 for smooth game footage, 12 for a hand-drawn feel |
| Shutter | 180 degrees = 0.5 (`scene.render.motion_blur_shutter`) when motion blur is on |
