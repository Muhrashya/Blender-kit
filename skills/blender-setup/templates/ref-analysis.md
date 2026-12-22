# Reference analysis: <asset name>

Fill BEFORE modeling. Observed = visible in the image. Assumed = not visible, you chose it.

## 1. Images
| File | View (front/side/back/top/3-4/other) | Projection (ortho/perspective/unknown) | Notes |
|---|---|---|---|

## 2. Object
- Class (prop / furniture / machine / weapon / vehicle / building / nature / character / creature / place / effect):
- Kind of shape (round around an axis / blocky / one smooth body / body with limbs / flat outline) and the way to build it:
- One-sentence description (observed only):
- Symmetry: none / mirror X / radial N:
- Real-world size [USER] or [ASSUMED]:

## 3. Silhouette
- Primary shapes (3-6 words each), largest to smallest:
- Silhouette tier targets: T1 big forms | T2 medium forms | T3 small detail (T3 goes to texture/normal map by default)

## 4. Proportions (ratios to total height = 1.0)  [MEASURED] if from measure_ref.py, else [ESTIMATED]
| Part | Width ratio | Height ratio | Position (from bottom, ratio) |
|---|---|---|---|

## 5. Parts list
| Part | Visible | Separate mesh? | Moves? | Notes |
|---|---|---|---|---|

## 6. Colors and materials  (hex are [ESTIMATED] unless from measure_ref.py)
| Region | Color hex | Material type (matte/metal/glow/transparent) | Pattern |
|---|---|---|---|

## 7. Hidden or unclear (each item is [ASSUMED])
| Item | Chosen simplest assumption | Critical? (ask user if yes) |
|---|---|---|

## 8. Measured views (from ref_measure and render_mask_compare)
| View | Real size used, and its source | Openings kept / filled | IoU | Gate |
|---|---|---|---|---|

## 9. Theme match
- Theme in use (docs/blender/theme.md):
- Nearest built-in theme, if the picture has its own look (then make a custom theme):
- Deviations the image has from that theme:

## 10. Verdict
- Enough to model? yes / no (if no: the single question to ask)
