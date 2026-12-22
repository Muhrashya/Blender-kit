# Face shapes

Contents: 1 topology a face needs | 2 landmarks | 3 the shapes | 4 speech | 5 simple faces

## 1. Topology a face needs
| Area | Loops | Why |
|---|---|---|
| Mouth | 3-4 rings around the lips, edge of the lips open into an inside bag | opening, pucker, smile |
| Eyes | 3 rings around each eye; upper and lower lid with an edge over the eyeball | blink without holes |
| Smile line | one loop from the nose wing around the mouth corner to the chin | cheeks move, not stretch |
| Brow | 2-3 horizontal rows | up, down, sad |
| Jaw | loops from ear to chin | mouth opens downward |
Low-poly and cartoon heads work with one ring around the mouth and one per eye. Eyeballs are separate objects just behind the lids.

## 2. Landmarks (world metres)
| Name | Where |
|---|---|
| mouth_left, mouth_right | corners of the closed mouth, on the skin; left = the character's left = +X |
| eye_left, eye_right | middle of the eye opening, on the skin |
| eye_radius | half the width of the opening |
| eye_open | half the height of the opening, when the eyes are very narrow or very round |
| brow_left, brow_right, chin | only when they are not in the usual place (animals, big cartoon eyes) |

## 3. The shapes
| Shape | Reads as | Used in |
|---|---|---|
| jaw_open | open mouth | speech, surprise |
| mouth_wide, mouth_pucker | ee / oo | speech |
| mouth_press, lip_lower_in | m b p / f v | speech, anger |
| smile_L, smile_R, frown_L, frown_R | joy, sadness | expressions |
| brow_up, brow_down (L, R), brow_sad | surprise, anger, worry | expressions |
| blink, eye_wide (L, R) | blink, shock | life |
| nose_wrinkle | disgust | anger |

## 4. Speech
| Letters | Mouth |
|---|---|
| a | jaw wide open |
| e, i, y | wide, small opening |
| o / u, w | round / small and forward |
| m, b, p | closed |
| f, v | lower lip under the teeth |
| l, t, d, n, r | half open |
| s, c, j, k, g, x | nearly closed, a little wide |
Timing comes from the spelling (English and Indonesian): 12-14 letters per second is normal speech. Pauses at commas and full stops.

## 5. Simple faces
| Face | Way |
|---|---|
| Robot, toy, box with a face | swap 4-6 mouth meshes or move the texture; key it on twos with constant steps |
| Cartoon eyes as separate balls | blink by `eye_objects`; brows as small objects with `anim_object_motion` |
| Anime | mouth as a flat drawn shape in front of the skin; 5 mouths (a i u e o) are enough |
| Pixel, 8-bit | 2 mouths: open, closed; change every 3-4 frames |
