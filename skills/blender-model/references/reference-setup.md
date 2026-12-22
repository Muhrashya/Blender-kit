# Reference setup in Blender

Contents: 1 scale to metres | 2 image empties and matching cameras | 3 silhouette check (IoU)

Over the MCP, `ref_measure`, `ref_setup` and `render_mask_compare` do sections 1 to 3 for you (blender-ref runs them). The code below is for Script Mode and custom checks.

Everything here uses the data API, so it works over the MCP and in headless Blender. `bpy.ops.object.empty_image_add` fails without a 3D View ("context is incorrect") and is not used.

## 1. Scale every view to metres first
A reference is only useful at real size. For each view, pick one length you trust and measure it in pixels on the image:

| Ruler | Where it comes from | Label |
|---|---|---|
| Overall length, width or height | the user, or a spec sheet for a named thing | [USER] / [DOC] |
| A part with a standard size in the same picture | a door 2.1 m, a brick 0.25 m, a hand 0.18 m, a tyre from its size code | [DOC] |
| Nothing known | the asset's real-size assumption from brief.md | [ASSUMED] |

Then `m_per_px = length_m / length_px`. An image of `w_px x h_px` covers `max(w_px, h_px) * m_per_px` metres on its larger side. Measure pixels with `docs/blender/scripts/measure_ref.py` (subject bbox) or two points read off the image.

## 2. Image empties and matching cameras
Convention: the asset's front faces -Y, up is +Z, ground at Z = 0 (forward axis per engine.md is applied at export).

| View | Empty rotation (deg) | Camera sits at | Camera rotation (deg) | Image right is world | Image up is world |
|---|---|---|---|---|---|
| FRONT | (90, 0, 0) | -Y | (90, 0, 0) | +X | +Z |
| SIDE | (90, 0, 90) | +X | (90, 0, 90) | +Y | +Z |
| TOP | (0, 0, 0) | +Z | (0, 0, 0) | +X | +Y |

```python
import bpy, math
from mathutils import Vector

VIEWS = {  # view: (rotation in degrees, camera direction from the subject, image right axis, image up axis)
    "FRONT": ((90, 0, 0), Vector((0, -1, 0)), Vector((1, 0, 0)), Vector((0, 0, 1))),
    "SIDE": ((90, 0, 90), Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))),
    "TOP": ((0, 0, 0), Vector((0, 0, 1)), Vector((1, 0, 0)), Vector((0, 1, 0))),
}

def image_center_world(view, w_px, h_px, m_per_px, anchor_px, anchor_world):
    """World position of the image centre so that pixel anchor_px (x right, y DOWN from the top-left)
    lands on anchor_world (a Vector), e.g. the middle of the object's foot at (0, 0, 0)."""
    _, _, right, up = VIEWS[view]
    dx = (anchor_px[0] - w_px / 2) * m_per_px
    dy = (h_px / 2 - anchor_px[1]) * m_per_px
    return Vector(anchor_world) - right * dx - up * dy

def add_ref(path, view, m_per_px, anchor_px, anchor_world, opacity=0.5, name=None):
    img = bpy.data.images.load(bpy.path.abspath(path), check_existing=True)
    w_px, h_px = img.size
    rot, _, _, _ = VIEWS[view]
    empty = bpy.data.objects.new(name or f"REF_{view.title()}", None)
    empty.empty_display_type = 'IMAGE'
    empty.data = img
    empty.empty_display_size = max(w_px, h_px) * m_per_px       # larger image side, in metres
    empty.empty_image_offset = (-0.5, -0.5)                      # centred on the object origin
    empty.use_empty_image_alpha = True                           # without this, opacity is ignored
    empty.color[3] = opacity
    empty.rotation_euler = [math.radians(a) for a in rot]
    empty.location = image_center_world(view, w_px, h_px, m_per_px, anchor_px, anchor_world)
    empty.hide_render = True
    bpy.context.scene.collection.objects.link(empty)
    return empty

def add_ref_camera(empty, view, distance=50.0):
    """Ortho camera that frames the reference image exactly: render at the image's pixel size."""
    rot, toward_cam, _, _ = VIEWS[view]
    w_px, h_px = empty.data.size
    cam_data = bpy.data.cameras.new(f"CAM_Ref_{view.title()}")
    cam_data.type = 'ORTHO'
    cam_data.ortho_scale = empty.empty_display_size
    cam_data.clip_end = distance * 2
    cam = bpy.data.objects.new(cam_data.name, cam_data)
    cam.rotation_euler = [math.radians(a) for a in rot]
    cam.location = empty.location + toward_cam * distance
    bpy.context.scene.collection.objects.link(cam)
    return cam, (w_px, h_px)
```
Name the empties `REF_Front`, `REF_Side`, `REF_Top`; they never export (`hide_render`, excluded by naming rules). A picture that shows the object facing the other way: set the empty's X scale to -1 and mirror the anchor.

## 3. Silhouette check (IoU)
Render the model's silhouette from each reference camera and compare it with the reference outline. This is the check that catches "it does not look like the picture": a plain box with exactly the right size scores only about 0.64 against the side view of a car and less against a chair; a blockout traced from the outline scores above 0.98. Keep openings (a handle, the space between slats) open in both masks, or a closed gap passes unseen.

```python
import bpy, numpy as np

def load_mask(path, bg_distance=0.08):
    """Subject mask of an image (row 0 = top): alpha when the image has transparency, else difference from the corner colour."""
    img = bpy.data.images.load(bpy.path.abspath(path), check_existing=False)
    try:
        img.colorspace_settings.name = 'Non-Color'
        w, h = img.size
        px = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
    finally:
        bpy.data.images.remove(img)
    px = px.reshape(h, w, 4)[::-1]
    rgb, alpha = px[..., :3], px[..., 3]
    if alpha.min() < 0.99:
        return alpha > 0.5
    corners = np.concatenate([rgb[:4, :4].reshape(-1, 3), rgb[:4, -4:].reshape(-1, 3),
                              rgb[-4:, :4].reshape(-1, 3), rgb[-4:, -4:].reshape(-1, 3)])
    return np.linalg.norm(rgb - np.median(corners, axis=0), axis=2) > bg_distance

def render_mask(cam, size_px, path):
    """Alpha mask of every visible mesh, seen from cam at the reference's pixel size."""
    sc = bpy.context.scene
    r = sc.render
    keep = (sc.camera, r.engine, r.film_transparent, r.resolution_x, r.resolution_y,
            r.resolution_percentage, r.filepath, r.image_settings.file_format, r.image_settings.color_mode)
    keep_samples = sc.cycles.samples
    try:
        sc.camera, r.engine, r.film_transparent = cam, 'CYCLES', True
        sc.cycles.samples = 1
        r.resolution_x, r.resolution_y, r.resolution_percentage = size_px[0], size_px[1], 100
        r.image_settings.file_format, r.image_settings.color_mode = 'PNG', 'RGBA'
        r.filepath = path
        bpy.ops.render.render(write_still=True)
    finally:
        (sc.camera, r.engine, r.film_transparent, r.resolution_x, r.resolution_y,
         r.resolution_percentage, r.filepath, r.image_settings.file_format, r.image_settings.color_mode) = keep
        sc.cycles.samples = keep_samples
    return load_mask(path)

def silhouette_report(ref_mask, mesh_mask):
    def box(m):
        ys, xs = np.where(m)
        return [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())] if xs.size else None
    inter, union = (ref_mask & mesh_mask).sum(), (ref_mask | mesh_mask).sum()
    return {
        "iou": round(float(inter / max(1, union)), 3),
        "extra_px": int((mesh_mask & ~ref_mask).sum()),     # model sticks out here: shrink
        "missing_px": int((ref_mask & ~mesh_mask).sum()),   # reference not covered: grow
        "ref_bbox_px": box(ref_mask), "mesh_bbox_px": box(mesh_mask),
    }
```
Use: `cam, size = add_ref_camera(add_ref(...), "SIDE")`, then `silhouette_report(load_mask(ref_path), render_mask(cam, size, "//screens/mask_side.png"))`. Gates [START]: side IoU >= 0.92, front and top >= 0.88. Below the gate, fix the area with the most `extra_px` or `missing_px` first and render again. Report each IoU as [MEASURED]. A perspective photo cannot be compared this way until its camera is matched; label any number from it [ESTIMATED].
