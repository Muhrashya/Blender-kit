"""
Reference matching for blender-kit v4.2: build an object that matches its reference pictures.

  kit_ref_measure            picture -> subject mask, metres per pixel, landmarks (one view per call)
  kit_ref_setup              image empties + matching ortho cameras for the measured views
  kit_mesh_from_silhouettes  blockout = intersection of the extruded side, front and top outlines
  kit_loft_sections          clean quad cage lofted through cross-sections of a source mesh
  kit_render_mask_compare    silhouette IoU per view against the reference masks, with a diff image
For AI meshes, made only when the user asks for Tripo or Meshy:
  kit_reduce_to_budget       decimate to a triangle budget, with an outline check
  kit_material_recolor       hue / tint / replace colours, or split faces into paintable parts by colour

Convention (as in reference-setup.md): the front faces -Y, up is +Z, ground at Z = 0, centred on X = 0.
Silhouettes come from ray casts against a BVH, not renders, so everything runs headless and over the MCP.
"""
import colorsys
import json
import math
from collections import defaultdict, deque
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import bpy
    import bmesh
    from mathutils import Matrix, Vector
    from mathutils.bvhtree import BVHTree
except ImportError:
    bpy = None
    bmesh = None
    Matrix = None
    Vector = None
    BVHTree = None

try:
    import numpy as np
except ImportError:
    np = None

try:
    from .session_store import resolve_session_dir
    from .modeling_subd import _get_or_create_collection
except ImportError:
    from session_store import resolve_session_dir
    from modeling_subd import _get_or_create_collection

_RM_VIEWS = {
    # view: empty/camera rotation (deg), direction toward the camera, image-right axis, image-up axis,
    #       real dimension along image x, real dimension along image y
    "SIDE": ((90.0, 0.0, 90.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), "length", "height"),
    "FRONT": ((90.0, 0.0, 0.0), (0.0, -1.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0), "width", "height"),
    "TOP": ((0.0, 0.0, 0.0), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), "width", "length"),
}
_RM_ORDER = ("SIDE", "FRONT", "TOP")
_RM_GATES = {"SIDE": 0.92, "FRONT": 0.88, "TOP": 0.88}  # [START] silhouette IoU gates
_RM_SCALE_PRIORITY = ("length", "height", "width")  # width specs usually leave out the mirrors
# facing = where the object's front points in the picture -> (counter-clockwise quarter turns, mirror left-right)
_RM_FACING = {
    "SIDE": {"left": (0, False), "right": (0, True)},
    "FRONT": {"viewer": (0, False)},
    "TOP": {"down": (0, False), "up": (2, False), "left": (1, False), "right": (3, False)},
}
_RM_REGIONS = {  # 3 x 3 error-location labels: (columns left->right, rows top->bottom)
    "SIDE": (("front", "middle", "rear"), ("top", "middle", "bottom")),
    "FRONT": (("left", "centre", "right"), ("top", "middle", "bottom")),
    "TOP": (("left", "centre", "right"), ("rear", "middle", "front")),
}
_RM_NBR = ((-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1))  # (dy, dx) clockwise, y down


# ---------------------------------------------------------------- files and metadata
def _rm_ref_dir(asset_name: str) -> Path:
    d = Path(resolve_session_dir(asset_name)) / "ref"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _rm_load_meta(asset_name: str) -> Dict[str, Any]:
    p = _rm_ref_dir(asset_name) / "ref_match.json"
    if p.is_file():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    return {"asset": asset_name, "views": {}, "dims_given": {}}


def _rm_save_meta(asset_name: str, meta: Dict[str, Any]) -> str:
    p = _rm_ref_dir(asset_name) / "ref_match.json"
    p.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return str(p)


def _rm_read_rgba(path: str):
    """RGBA floats, row 0 = top, values exactly as stored in the file."""
    img = bpy.data.images.load(bpy.path.abspath(str(path)), check_existing=False)
    try:
        img.colorspace_settings.name = 'Non-Color'
        w, h = img.size
        if not w or not h:
            raise ValueError(f"could not read image '{path}'")
        px = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
    finally:
        bpy.data.images.remove(img)
    return px.reshape(h, w, 4)[::-1].copy()


def _rm_write_png(path: Path, rgba) -> str:
    h, w = rgba.shape[:2]
    img = bpy.data.images.new("_kit_rm_png", width=w, height=h, alpha=True)
    try:
        img.colorspace_settings.name = 'Non-Color'
        img.pixels.foreach_set(np.ascontiguousarray(rgba[::-1], dtype=np.float32).ravel())
        img.filepath_raw = str(path)
        img.file_format = 'PNG'
        img.save()
    finally:
        bpy.data.images.remove(img)
    return str(path)


def _rm_read_mask(path: str):
    rgba = _rm_read_rgba(path)
    return (rgba[..., :3].mean(axis=2) > 0.5) & (rgba[..., 3] > 0.5)


# ---------------------------------------------------------------- 2D mask helpers
def _rm_subject_mask(rgba, bg_distance: float):
    rgb, alpha = rgba[..., :3], rgba[..., 3]
    if float(alpha.min()) < 0.99:
        return alpha > 0.5, "alpha"
    k = max(2, min(rgb.shape[0], rgb.shape[1]) // 50)
    corners = np.concatenate([rgb[:k, :k].reshape(-1, 3), rgb[:k, -k:].reshape(-1, 3),
                              rgb[-k:, :k].reshape(-1, 3), rgb[-k:, -k:].reshape(-1, 3)])
    bg = np.median(corners, axis=0)
    return np.linalg.norm(rgb - bg, axis=2) > float(bg_distance), "background_colour"


def _rm_polygon_mask(points, h: int, w: int):
    """Even-odd fill of a polygon (x right, y down, pixel units) sampled at pixel centres."""
    pts = [(float(p[0]), float(p[1])) for p in points]
    inside = np.zeros((h, w), dtype=bool)
    if len(pts) < 3:
        return inside
    xs = np.arange(w, dtype=np.float64) + 0.5
    for i in range(len(pts)):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % len(pts)]
        if y1 == y2:
            continue
        r0 = max(0, int(math.floor(min(y1, y2) - 0.5)))
        r1 = min(h, int(math.ceil(max(y1, y2) + 0.5)))
        for r in range(r0, r1):
            yc = r + 0.5
            if min(y1, y2) <= yc < max(y1, y2):
                xint = x1 + (yc - y1) * (x2 - x1) / (y2 - y1)
                inside[r] ^= xs < xint
    return inside


def _rm_downsample(arr, f: int):
    if f <= 1:
        return arr
    h2, w2 = arr.shape[0] // f, arr.shape[1] // f
    a = arr[:h2 * f, :w2 * f].astype(np.float32)
    return a.reshape(h2, f, w2, f, *a.shape[2:]).mean(axis=(1, 3))


def _rm_fill_holes(mask):
    """Subject plus every enclosed gap (windows, line-art interiors): background is what the border reaches."""
    bg = ~mask
    reach = np.zeros_like(mask)
    reach[0, :], reach[-1, :], reach[:, 0], reach[:, -1] = bg[0, :], bg[-1, :], bg[:, 0], bg[:, -1]
    while True:
        prev = reach
        for _ in range(8):
            g = reach.copy()
            g[1:, :] |= reach[:-1, :]
            g[:-1, :] |= reach[1:, :]
            g[:, 1:] |= reach[:, :-1]
            g[:, :-1] |= reach[:, 1:]
            reach = g & bg
        if np.array_equal(reach, prev):
            break
    return ~reach


def _rm_components(mask):
    """4-connected labels (0 = background) and the size of each label (index 0 unused)."""
    h, w = mask.shape
    flat = mask.ravel()
    label = np.zeros(h * w, dtype=np.int32)
    sizes = [0]
    for start in np.flatnonzero(flat):
        if label[start]:
            continue
        cur = len(sizes)
        label[start] = cur
        size, q = 0, deque([int(start)])
        while q:
            p = q.popleft()
            size += 1
            y, x = divmod(p, w)
            for n, ok in ((p - w, y > 0), (p + w, y < h - 1), (p - 1, x > 0), (p + 1, x < w - 1)):
                if ok and flat[n] and not label[n]:
                    label[n] = cur
                    q.append(n)
        sizes.append(size)
    return label.reshape(h, w), sizes


def _rm_largest_component(mask):
    label, sizes = _rm_components(mask)
    if len(sizes) < 2:
        return mask.copy()
    return label == int(np.argmax(sizes))


def _rm_keep_significant(mask, frac: float = 0.02):
    """Drop specks and labels: keep every component of at least frac x the largest (body, tyres, mirrors)."""
    label, sizes = _rm_components(mask)
    if len(sizes) < 2:
        return mask.copy()
    big = max(sizes)
    keep = [i for i, sz in enumerate(sizes) if i and sz >= frac * big]
    return np.isin(label, keep)


def _rm_trace_outer(mask) -> List[Tuple[int, int]]:
    """Ordered outer boundary pixels (x, y) of a single component (Moore-neighbour tracing)."""
    m = np.pad(mask, 1)
    ys, xs = np.nonzero(m)
    if ys.size == 0:
        return []
    i0 = int(np.lexsort((xs, ys))[0])
    sy, sx = int(ys[i0]), int(xs[i0])

    def step(cy, cx, back):
        for k in range(1, 9):
            d = (back + k) % 8
            ny, nx = cy + _RM_NBR[d][0], cx + _RM_NBR[d][1]
            if m[ny, nx]:
                pd = (back + k - 1) % 8
                by, bx = cy + _RM_NBR[pd][0] - ny, cx + _RM_NBR[pd][1] - nx
                return ny, nx, _RM_NBR.index((by, bx))
        return None

    contour = [(sx, sy)]
    cy, cx, back = sy, sx, 6
    second = None
    for _ in range(8 * int(m.size)):
        nxt = step(cy, cx, back)
        if nxt is None:
            break
        ny, nx, nback = nxt
        if second is None:
            second = (nx, ny)
        elif (cx, cy) == (sx, sy) and (nx, ny) == second:
            break
        cy, cx, back = ny, nx, nback
        contour.append((cx, cy))
    if len(contour) > 1 and contour[-1] == contour[0]:
        contour.pop()
    return [(x - 1, y - 1) for x, y in contour]


def _rm_dp(P, tol: float):
    keep = np.zeros(len(P), dtype=bool)
    keep[0] = keep[-1] = True
    stack = [(0, len(P) - 1)]
    while stack:
        i, j = stack.pop()
        if j <= i + 1:
            continue
        seg = P[j] - P[i]
        L = math.hypot(seg[0], seg[1])
        sub = P[i + 1:j]
        if L < 1e-12:
            d = np.linalg.norm(sub - P[i], axis=1)
        else:
            d = np.abs(seg[0] * (sub[:, 1] - P[i, 1]) - seg[1] * (sub[:, 0] - P[i, 0])) / L
        k = int(np.argmax(d))
        if d[k] > tol:
            mid = i + 1 + k
            keep[mid] = True
            stack += [(i, mid), (mid, j)]
    return P[keep]


def _rm_polygon_from_mask(mask, tol: float):
    """Simplified outline polygon (pixel units, x right, y down) of the largest region, nudged 0.5 px outward."""
    pix = _rm_trace_outer(mask)
    if len(pix) < 3:
        return None
    P = np.asarray(pix, dtype=np.float64) + 0.5
    j = int(np.argmax(np.linalg.norm(P - P[0], axis=1)))
    if tol > 0 and len(P) > 8:
        a = _rm_dp(P[: j + 1], tol)
        b = _rm_dp(np.vstack([P[j:], P[:1]]), tol)
        P = np.vstack([a[:-1], b[:-1]])
    area = 0.5 * float(np.sum(P[:, 0] * np.roll(P[:, 1], -1) - np.roll(P[:, 0], -1) * P[:, 1]))
    nxt, prv = np.roll(P, -1, axis=0), np.roll(P, 1, axis=0)
    e1, e2 = P - prv, nxt - P
    n1 = np.stack([e1[:, 1], -e1[:, 0]], axis=1)
    n2 = np.stack([e2[:, 1], -e2[:, 0]], axis=1)
    n1 /= np.maximum(1e-12, np.linalg.norm(n1, axis=1))[:, None]
    n2 /= np.maximum(1e-12, np.linalg.norm(n2, axis=1))[:, None]
    nrm = n1 + n2
    nrm /= np.maximum(1e-12, np.linalg.norm(nrm, axis=1))[:, None]
    sign = 1.0 if area > 0 else -1.0  # y-down screen: positive shoelace area = clockwise on screen
    return P + sign * 0.5 * nrm


# ---------------------------------------------------------------- view mapping
def _rm_px_to_world(view: str, x: float, y: float, m: float, anchor) -> Tuple[float, float, float]:
    _, _, right, up, _, _ = _RM_VIEWS[view]
    u, v = (x - anchor[0]) * m, (anchor[1] - y) * m
    return tuple(right[i] * u + up[i] * v for i in range(3))


def _rm_world_to_px(view: str, co, m: float, anchor) -> Tuple[float, float]:
    _, _, right, up, _, _ = _RM_VIEWS[view]
    u = sum(right[i] * co[i] for i in range(3))
    v = sum(up[i] * co[i] for i in range(3))
    return anchor[0] + u / m, anchor[1] - v / m


def _rm_extents(meta: Dict[str, Any]) -> Dict[str, float]:
    out: Dict[str, float] = {}
    for view in _RM_ORDER:
        for k, val in meta.get("views", {}).get(view, {}).get("extent_m", {}).items():
            out.setdefault(k, float(val))
    for k, val in meta.get("dims_given", {}).items():
        out.setdefault(k, float(val))
    return out


# ---------------------------------------------------------------- mesh helpers
def _rm_world_arrays(objs):
    """World-space vertex array and triangle index array of the evaluated objects."""
    dg = bpy.context.evaluated_depsgraph_get()
    cos, tris, base = [], [], 0
    for ob in objs:
        if ob is None:
            continue
        ev = ob.evaluated_get(dg)
        try:
            me = ev.to_mesh()
        except RuntimeError:
            continue
        if me is None:
            continue
        try:
            me.calc_loop_triangles()
            co = np.empty(len(me.vertices) * 3, dtype=np.float32)
            me.vertices.foreach_get("co", co)
            tri = np.empty(len(me.loop_triangles) * 3, dtype=np.int32)
            me.loop_triangles.foreach_get("vertices", tri)
            mw = np.array(ob.matrix_world, dtype=np.float64)
            co = co.reshape(-1, 3).astype(np.float64) @ mw[:3, :3].T + mw[:3, 3]
            cos.append(co)
            tris.append(tri.reshape(-1, 3) + base)
            base += len(co)
        finally:
            ev.to_mesh_clear()
    if not cos:
        return np.zeros((0, 3)), np.zeros((0, 3), dtype=np.int32)
    return np.vstack(cos), np.vstack(tris)


def _rm_bvh(objs):
    co, tri = _rm_world_arrays(objs)
    if len(tri) == 0:
        return None, co
    return BVHTree.FromPolygons(co.tolist(), tri.tolist(), all_triangles=True), co


def _rm_silhouette(bvh, co, view: str, w: int, h: int, m: float, anchor, f: int = 1):
    """Bool mask (row 0 = top) of a w x h grid whose pixels are f reference pixels, from ray casts."""
    out = np.zeros((h, w), dtype=bool)
    if bvh is None or len(co) == 0:
        return out
    _, toward, right, up, _, _ = _RM_VIEWS[view]
    T, R, U = Vector(toward), Vector(right), Vector(up)
    far = float(np.abs(co).max()) * 4.0 + 10.0
    u = co @ np.array(right)
    v = co @ np.array(up)
    xs = (anchor[0] + u / m) / f
    ys = (anchor[1] - v / m) / f
    j0, j1 = max(0, int(xs.min()) - 1), min(w, int(xs.max()) + 2)
    i0, i1 = max(0, int(ys.min()) - 1), min(h, int(ys.max()) + 2)
    d = -T
    for i in range(i0, i1):
        vv = (anchor[1] - (i + 0.5) * f) * m
        base = U * vv + T * far
        for j in range(j0, j1):
            uu = ((j + 0.5) * f - anchor[0]) * m
            if bvh.ray_cast(base + R * uu, d, 2.0 * far)[0] is not None:
                out[i, j] = True
    return out


def _rm_iou(a, b) -> float:
    return float((a & b).sum()) / float(max(1, (a | b).sum()))


def _rm_where(view: str, err) -> Optional[str]:
    if not err.any():
        return None
    h, w = err.shape
    ys, xs = np.nonzero(err)
    cnt = np.zeros((3, 3), dtype=np.int64)
    np.add.at(cnt, (np.minimum(2, ys * 3 // h), np.minimum(2, xs * 3 // w)), 1)
    r, c = np.unravel_index(int(np.argmax(cnt)), cnt.shape)
    cols, rows = _RM_REGIONS.get(view, (("left", "centre", "right"), ("top", "middle", "bottom")))
    return f"{rows[r]} {cols[c]}"


def _rm_tri_count(ob) -> int:
    return sum(len(p.vertices) - 2 for p in ob.data.polygons)


def _rm_apply_all(ob) -> None:
    """Replace the mesh with its evaluated result (all modifiers applied) without bpy.ops."""
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    new_me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
    old = ob.data
    ob.modifiers.clear()
    ob.data = new_me
    if old.users == 0:
        bpy.data.meshes.remove(old)


def _rm_bool_solver() -> str:
    items = bpy.types.BooleanModifier.bl_rna.properties["solver"].enum_items.keys()
    for s in ("MANIFOLD", "EXACT"):
        if s in items:
            return s
    return list(items)[0]


def _rm_prism(name: str, poly_uv, view: str, lo: float, hi: float, col):
    _, toward, right, up, _, _ = _RM_VIEWS[view]
    R, U, T = Vector(right), Vector(up), Vector(toward)
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    a = [bm.verts.new(R * u + U * v + T * lo) for u, v in poly_uv]
    b = [bm.verts.new(R * u + U * v + T * hi) for u, v in poly_uv]
    n = len(a)
    bm.faces.new(a[::-1])
    bm.faces.new(b)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    return ob


def _rm_remove_object(ob) -> None:
    me = ob.data if ob.type == 'MESH' else None
    bpy.data.objects.remove(ob, do_unlink=True)
    if me is not None and me.users == 0:
        bpy.data.meshes.remove(me)


# ---------------------------------------------------------------- 1. measure
def kit_ref_measure(
    asset_name: str,
    view: str,
    image_path: Optional[str] = None,
    length_m: Optional[float] = None,
    width_m: Optional[float] = None,
    height_m: Optional[float] = None,
    facing: Optional[str] = None,
    polygon_px: Optional[List[List[float]]] = None,
    mask_path: Optional[str] = None,
    landmarks_px: Optional[Dict[str, Any]] = None,
    bg_distance: float = 0.08,
    max_px: int = 1024,
) -> Dict[str, Any]:
    """Subject mask, metres per pixel and landmarks for one orthographic reference view."""
    if bpy is None or np is None:
        return {"error": "ref_measure needs Blender's Python with numpy"}
    view = str(view or "").upper()
    if view not in _RM_VIEWS:
        return {"error": f"view must be one of {list(_RM_VIEWS)}, got '{view}'"}
    facing_key = str(facing or next(iter(_RM_FACING[view]))).lower()
    if facing_key not in _RM_FACING[view]:
        return {"error": f"facing for {view} must be one of {list(_RM_FACING[view])} (where the front points in the picture)"}
    turns, flip = _RM_FACING[view][facing_key]
    if not image_path and not mask_path:
        return {"error": "give image_path (and optionally mask_path or polygon_px)"}

    try:
        rgba = _rm_read_rgba(image_path) if image_path else None
        if mask_path:
            mask = _rm_read_mask(mask_path)
            source = "mask_path"
        else:
            mask = None
            source = None
    except (ValueError, RuntimeError, OSError) as exc:
        return {"error": str(exc)}
    H, W = (rgba.shape[:2] if rgba is not None else mask.shape)
    if mask is not None and rgba is not None and mask.shape != rgba.shape[:2]:
        return {"error": f"mask_path size {mask.shape[::-1]} differs from image size {(W, H)}"}
    f = max(1, int(math.ceil(max(W, H) / float(max(64, int(max_px))))))
    Wd, Hd = W // f, H // f

    if polygon_px:
        mask_d = _rm_polygon_mask([(p[0] / f, p[1] / f) for p in polygon_px], Hd, Wd)
        source = "polygon"
    else:
        if mask is None:
            mask, source = _rm_subject_mask(rgba, bg_distance)
        mask_d = _rm_downsample(mask, f) >= 0.5 if f > 1 else mask.copy()
    rgba_d = _rm_downsample(rgba, f) if rgba is not None else np.dstack([mask_d.astype(np.float32)] * 3 + [np.ones(mask_d.shape, np.float32)])

    rgba_o = np.rot90(rgba_d, k=turns)
    mask_o = np.rot90(mask_d, k=turns)
    if flip:
        rgba_o, mask_o = rgba_o[:, ::-1], mask_o[:, ::-1]
    mask_o = _rm_keep_significant(_rm_fill_holes(np.ascontiguousarray(mask_o)))
    ys, xs = np.nonzero(mask_o)
    if ys.size == 0:
        return {"error": "no subject found: pass polygon_px (outline points) or mask_path, or lower bg_distance"}
    x0, x1, y0, y1 = int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max())
    bw, bh = x1 - x0 + 1, y1 - y0 + 1
    pad = int(round(0.04 * max(bw, bh))) + 2
    ho, wo = mask_o.shape
    cw, ch = bw + 2 * pad, bh + 2 * pad
    canvas = np.zeros((ch, cw, 4), dtype=np.float32)
    cmask = np.zeros((ch, cw), dtype=bool)
    sx0, sy0 = max(0, x0 - pad), max(0, y0 - pad)
    sx1, sy1 = min(wo, x1 + 1 + pad), min(ho, y1 + 1 + pad)
    dx0, dy0 = sx0 - (x0 - pad), sy0 - (y0 - pad)
    canvas[dy0:dy0 + (sy1 - sy0), dx0:dx0 + (sx1 - sx0)] = rgba_o[sy0:sy1, sx0:sx1]
    cmask[dy0:dy0 + (sy1 - sy0), dx0:dx0 + (sx1 - sx0)] = mask_o[sy0:sy1, sx0:sx1]

    meta = _rm_load_meta(asset_name)
    given = {"length": length_m, "width": width_m, "height": height_m}
    for k, val in given.items():
        if val:
            meta["dims_given"][k] = float(val)
    hkey, vkey = _RM_VIEWS[view][4], _RM_VIEWS[view][5]
    known = _rm_extents({"views": {k: v for k, v in meta["views"].items() if k != view}, "dims_given": meta["dims_given"]})
    scale_key = next((k for k in _RM_SCALE_PRIORITY if k in (hkey, vkey) and known.get(k)), None)
    if scale_key is None:
        return {"error": f"{view} needs its real {hkey} or {vkey} in metres (length_m / width_m / height_m), "
                         f"or measure another view first that gives one of them"}
    px_len = bw if scale_key == hkey else bh
    m = float(known[scale_key]) / float(px_len)
    extent = {hkey: round(bw * m, 4), vkey: round(bh * m, 4)}
    checks = {}
    for k in (hkey, vkey):
        if k != scale_key and known.get(k):
            checks[k] = {"measured_m": extent[k], "expected_m": round(float(known[k]), 4),
                         "error_pct": round(100.0 * (extent[k] - known[k]) / known[k], 2)}
    if view == "TOP":
        anchor = (pad + bw / 2.0, pad + bh / 2.0)
    else:
        anchor = (pad + bw / 2.0, pad + bh * 1.0)

    marks: Dict[str, Any] = {}
    for name, val in (landmarks_px or {}).items():
        if isinstance(val, (int, float)):
            marks[name] = {"length_m": round(float(val) / f * m, 4)}
            continue
        try:
            x, y = float(val[0]) / f, float(val[1]) / f
        except (TypeError, ValueError, IndexError):
            continue
        ww, hh = Wd, Hd
        for _ in range(turns % 4):
            x, y, ww, hh = y, ww - x, hh, ww
        if flip:
            x = ww - x
        cx, cy = x - (x0 - pad), y - (y0 - pad)
        marks[name] = {"world": [round(c, 4) for c in _rm_px_to_world(view, cx, cy, m, anchor)],
                       "px": [round(cx, 2), round(cy, 2)]}

    rdir = _rm_ref_dir(asset_name)
    img_path = _rm_write_png(rdir / f"ref_{view.lower()}.png", canvas)
    white = np.zeros((ch, cw, 4), dtype=np.float32)
    white[cmask] = 1.0
    white[..., 3] = 1.0
    mask_file = _rm_write_png(rdir / f"mask_{view.lower()}.png", white)
    meta["views"][view] = {
        "image": img_path, "mask": mask_file, "size": [cw, ch], "m_per_px": m, "anchor_px": list(anchor),
        "bbox_px": [pad, pad, pad + bw - 1, pad + bh - 1], "extent_m": extent, "scale_from": scale_key,
        "facing": facing_key, "mask_source": source, "source_image": str(image_path or mask_path),
        "downsample": f, "landmarks": marks,
    }
    meta_path = _rm_save_meta(asset_name, meta)
    return {
        "view": view, "mask_source": source, "size_px": [cw, ch], "m_per_px": round(m, 6),
        "extent_m": extent, "scale_from": scale_key, "checks": checks, "landmarks": marks,
        "image": img_path, "mask": mask_file, "meta": meta_path,
        "note": "Check the mask image: white must be exactly the object. If not, pass polygon_px or mask_path.",
    }


# ---------------------------------------------------------------- 2. setup
def kit_ref_setup(
    asset_name: str,
    views: Optional[List[str]] = None,
    opacity: float = 0.5,
    camera_distance: float = 50.0,
    collection: str = "COL_Ref",
) -> Dict[str, Any]:
    """Image empties at real scale plus a matching ortho camera for each measured view."""
    if bpy is None:
        return {"error": "ref_setup needs Blender"}
    meta = _rm_load_meta(asset_name)
    want = [str(v).upper() for v in (views or _RM_ORDER)]
    have = [v for v in _RM_ORDER if v in want and v in meta["views"]]
    if not have:
        return {"error": "no measured views: run ref_measure first"}
    col = _get_or_create_collection(collection)
    made = []
    for view in have:
        info = meta["views"][view]
        rot, toward, right, up, _, _ = _RM_VIEWS[view]
        w, h = info["size"]
        m = float(info["m_per_px"])
        ax, ay = info["anchor_px"]
        for old in (f"REF_{view.title()}", f"CAM_Ref_{view.title()}"):
            ob = bpy.data.objects.get(old)
            if ob:
                bpy.data.objects.remove(ob, do_unlink=True)
        img = bpy.data.images.load(info["image"], check_existing=True)
        img.reload()
        size = max(w, h) * m
        dx, dy = (ax - w / 2.0) * m, (h / 2.0 - ay) * m
        center = -Vector(right) * dx - Vector(up) * dy
        empty = bpy.data.objects.new(f"REF_{view.title()}", None)
        empty.empty_display_type = 'IMAGE'
        empty.data = img
        empty.empty_display_size = size
        empty.empty_image_offset = (-0.5, -0.5)
        empty.use_empty_image_alpha = True
        empty.color[3] = max(0.05, min(1.0, float(opacity)))
        empty.empty_image_depth = 'BACK'
        empty.show_empty_image_only_axis_aligned = True
        empty.show_empty_image_perspective = False
        empty.rotation_euler = [math.radians(a) for a in rot]
        empty.location = center
        empty.hide_render = True
        col.objects.link(empty)
        cam_data = bpy.data.cameras.new(f"CAM_Ref_{view.title()}")
        cam_data.type = 'ORTHO'
        cam_data.ortho_scale = size
        cam_data.clip_end = float(camera_distance) * 2.0 + size
        cam = bpy.data.objects.new(cam_data.name, cam_data)
        cam.rotation_euler = [math.radians(a) for a in rot]
        cam.location = center + Vector(toward) * float(camera_distance)
        col.objects.link(cam)
        made.append({"view": view, "empty": empty.name, "camera": cam.name, "size_m": round(size, 4),
                     "render_px": [w, h]})
    return {"views": made, "collection": col.name,
            "note": "Look through a CAM_Ref_* camera at its render_px size to see the model on its picture."}


# ---------------------------------------------------------------- 3. silhouette blockout
def _rm_fill_arch(mask, cx: float, r: float) -> None:
    """Fill a wheel-arch notch in a side mask, in place: in the columns under the arch, the body runs down to a
    straight sill line drawn between the body bottoms just outside the arch, and nothing hangs below it."""
    h, w = mask.shape
    c0, c1 = max(0, int(math.floor(cx - r))), min(w - 1, int(math.ceil(cx + r)))

    def bottom(col):
        rows = np.flatnonzero(mask[:, col])
        return int(rows.max()) if rows.size else None

    def near(col, step):
        for k in range(8):
            cc = col + step * k
            if 0 <= cc < w:
                b = bottom(cc)
                if b is not None:
                    return cc, b
        return None

    left, right = near(c0 - 2, -1), near(c1 + 2, 1)
    if left is None and right is None:
        return
    left = left or right
    right = right or left
    for col in range(c0, c1 + 1):
        t = 0.0 if right[0] == left[0] else (col - left[0]) / float(right[0] - left[0])
        sill = int(round(left[1] + t * (right[1] - left[1])))
        rows = np.flatnonzero(mask[:, col])
        top = int(rows.min()) if rows.size else sill
        mask[top:sill + 1, col] = True
        mask[sill + 1:, col] = False


def kit_mesh_from_silhouettes(
    asset_name: str,
    name: Optional[str] = None,
    views: Optional[List[str]] = None,
    simplify_px: float = 1.0,
    cutouts: Optional[List[Dict[str, Any]]] = None,
    wheels: Optional[List[Dict[str, Any]]] = None,
    symmetric: bool = True,
    collection: Optional[str] = None,
    fill_cutouts: bool = False,
) -> Dict[str, Any]:
    """Blockout that matches the outlines by construction: extrude each view's outline and intersect them.

    cutouts are SIDE circles (centre in world metres, radius), usually wheel arches: they are cut out of the
    side outline. With fill_cutouts=True they are filled instead, up to a straight sill line, which gives an
    arch-free body to loft a smooth cage from (mesh_loft_sections then cuts the arches back in)."""
    if bpy is None or np is None:
        return {"error": "mesh_from_silhouettes needs Blender's Python with numpy"}
    meta = _rm_load_meta(asset_name)
    want = [str(v).upper() for v in (views or _RM_ORDER)]
    have = [v for v in _RM_ORDER if v in want and v in meta["views"]]
    if not have:
        return {"error": "no measured views: run ref_measure first"}
    ext = _rm_extents(meta)
    L = ext.get("length")
    W = ext.get("width") or (0.45 * L if L else None)
    Hh = ext.get("height")
    if not (L and Hh):
        return {"error": "need the length and height (measure SIDE, or FRONT and TOP)"}
    pad = 0.05 * max(L, W, Hh)
    depth = {"SIDE": (-W / 2 - pad, W / 2 + pad), "FRONT": (-L / 2 - pad, L / 2 + pad), "TOP": (-pad, Hh + pad)}
    col = _get_or_create_collection(collection or f"COL_{asset_name}")
    name = name or f"SM_{asset_name}_Blockout"
    prisms, outlines = [], {}
    for view in have:
        info = meta["views"][view]
        m = float(info["m_per_px"])
        anchor = info["anchor_px"]
        try:
            mask = _rm_read_mask(info["mask"])
        except (ValueError, RuntimeError) as exc:
            return {"error": f"{view} mask unreadable: {exc}"}
        if fill_cutouts:
            mask = _rm_largest_component(_rm_fill_holes(mask))
        for c in (cutouts or []):
            if str(c.get("view", "SIDE")).upper() != view:
                continue
            cx, cy = _rm_world_to_px(view, c.get("center", (0, 0, 0)), m, anchor)
            r = float(c.get("radius", 0.0)) / m
            if fill_cutouts:
                _rm_fill_arch(mask, cx, r)
            else:
                yy, xx = np.mgrid[0:mask.shape[0], 0:mask.shape[1]]
                mask &= ((xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2) > r * r
        mask = _rm_largest_component(_rm_fill_holes(mask))
        poly = _rm_polygon_from_mask(mask, float(simplify_px))
        if poly is None:
            return {"error": f"{view}: outline not found"}
        uv = [((x - anchor[0]) * m, (anchor[1] - y) * m) for x, y in poly]
        outlines[view] = len(uv)
        lo, hi = depth[view]
        prisms.append(_rm_prism(f"_kit_hull_{view.lower()}", uv, view, lo, hi, col))

    base = prisms[0]
    solver = _rm_bool_solver()
    for other in prisms[1:]:
        mod = base.modifiers.new(f"KIT_HULL_{other.name}", 'BOOLEAN')
        mod.operation = 'INTERSECT'
        mod.object = other
        mod.solver = solver
    _rm_apply_all(base)
    for other in prisms[1:]:
        _rm_remove_object(other)

    bm = bmesh.new()
    bm.from_mesh(base.data)
    if symmetric and len(bm.verts):
        bmesh.ops.bisect_plane(bm, geom=list(bm.verts) + list(bm.edges) + list(bm.faces), dist=1e-6,
                               plane_co=(0, 0, 0), plane_no=(1, 0, 0), clear_inner=True)
        bmesh.ops.mirror(bm, geom=list(bm.verts) + list(bm.edges) + list(bm.faces), axis='X', merge_dist=1e-5)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(base.data)
    bm.free()
    old = bpy.data.objects.get(name)
    if old and old != base:
        _rm_remove_object(old)
    base.name = name
    base.data.name = name

    made_wheels = []
    for i, wd in enumerate(wheels or []):
        r = float(wd.get("radius", 0.33))
        wdt = float(wd.get("width", 0.22))
        y, z = float(wd.get("y", 0.0)), float(wd.get("z", r))
        if isinstance(wd.get("x"), (int, float)):
            xs = [float(wd["x"])]
        else:
            half = float(wd["track"]) / 2.0 if wd.get("track") else W / 2 - wdt / 2 - 0.02 * W
            xs = [half, -half]
        for x in xs:
            wn = f"SM_{asset_name}_Wheel_{i + 1}{'L' if x < 0 else 'R'}"
            old = bpy.data.objects.get(wn)
            if old:
                _rm_remove_object(old)
            me = bpy.data.meshes.new(wn)
            bmw = bmesh.new()
            bmesh.ops.create_cone(bmw, cap_ends=True, cap_tris=False, segments=int(wd.get("segments", 24)),
                                  radius1=r, radius2=r, depth=wdt)
            bmesh.ops.rotate(bmw, verts=bmw.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(90), 3, 'Y'))
            bmw.to_mesh(me)
            bmw.free()
            ob = bpy.data.objects.new(wn, me)
            ob.location = (x, y, z)
            col.objects.link(ob)
            made_wheels.append(ob.name)

    dims = base.dimensions
    return {
        "object": base.name, "views_used": have, "outline_points": outlines, "boolean_solver": solver,
        "verts": len(base.data.vertices), "faces": len(base.data.polygons), "tris": _rm_tri_count(base),
        "dimensions_m": [round(dims.x, 4), round(dims.y, 4), round(dims.z, 4)],
        "expected_m": [round(W, 4), round(L, 4), round(Hh, 4)], "wheels": made_wheels,
        "next": "render_mask_compare, then mesh_loft_sections for a clean quad cage over this blockout",
    }


# ---------------------------------------------------------------- 4. loft cage
def _rm_section_loops(co, tri, ai: int, p: float, oth: Tuple[int, int]):
    d = co[:, ai] - p
    D = d[tri]
    cross = (D.min(axis=1) < 0) & (D.max(axis=1) > 0)
    T, DT = tri[cross], D[cross]
    if len(T) == 0:
        return []
    pts = []
    for a, b in ((0, 1), (1, 2), (2, 0)):
        da, db = DT[:, a], DT[:, b]
        hit = (da * db) < 0
        t = np.where(hit, da / np.where(hit, da - db, 1.0), 0.0)
        P = co[T[:, a]] + (co[T[:, b]] - co[T[:, a]]) * t[:, None]
        pts.append((hit, P[:, list(oth)]))
    segs = []
    for k in range(len(T)):
        ends = [pts[e][1][k] for e in range(3) if pts[e][0][k]]
        if len(ends) == 2:
            segs.append(ends)
    if not segs:
        return []
    S = np.asarray(segs)
    span = max(1e-6, float(np.ptp(S.reshape(-1, 2), axis=0).max()))
    keys = np.round(S / (span * 1e-6)).astype(np.int64)
    adj = defaultdict(list)
    for i in range(len(S)):
        k0, k1 = tuple(keys[i, 0]), tuple(keys[i, 1])
        if k0 == k1:
            continue
        adj[k0].append((i, 0))
        adj[k1].append((i, 1))
    used = np.zeros(len(S), dtype=bool)
    loops = []
    for i in range(len(S)):
        if used[i] or tuple(keys[i, 0]) == tuple(keys[i, 1]):
            continue
        used[i] = True
        start, cur = tuple(keys[i, 0]), tuple(keys[i, 1])
        loop = [S[i, 0], S[i, 1]]
        while cur != start:
            nxt = next(((j, e) for j, e in adj[cur] if not used[j]), None)
            if nxt is None:
                break
            j, e = nxt
            used[j] = True
            loop.append(S[j, 1 - e])
            cur = tuple(keys[j, 1 - e])
        if len(loop) >= 4:
            loops.append(np.asarray(loop[:-1] if cur == start else loop))
    return loops


def _rm_resample(poly, n: int, closed: bool):
    P = np.vstack([poly, poly[:1]]) if closed else poly
    seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
    s = np.concatenate([[0.0], np.cumsum(seg)])
    total = s[-1]
    if total <= 0:
        return np.repeat(P[:1], n, axis=0)
    ts = np.linspace(0.0, total, n, endpoint=not closed)
    return np.stack([np.interp(ts, s, P[:, 0]), np.interp(ts, s, P[:, 1])], axis=1)


def _rm_half_ring(loop, n_half: int, as_path: bool = False):
    """Points from the top centre (a = 0) down the +a side to the bottom centre, n_half + 1 of them."""
    K = len(loop)
    xs = []
    for i in range(K):
        p, q = loop[i], loop[(i + 1) % K]
        if (p[0] <= 0 < q[0]) or (q[0] <= 0 < p[0]):
            t = -p[0] / (q[0] - p[0])
            xs.append((i, float(p[1] + t * (q[1] - p[1]))))
    if len(xs) < 2:
        return None
    i_top, b_top = max(xs, key=lambda c: c[1])
    i_bot, b_bot = min(xs, key=lambda c: c[1])
    path = [np.array([0.0, b_top])]
    if loop[(i_top + 1) % K][0] > 0:      # walk forward: vertices i_top+1 .. i_bot
        idx, stop, step = i_top + 1, i_bot % K, 1
    else:                                  # walk backward: vertices i_top .. i_bot+1
        idx, stop, step = i_top, (i_bot + 1) % K, -1
    for _ in range(K + 1):
        v = loop[idx % K]
        path.append(np.array([max(0.0, float(v[0])), float(v[1])]))
        if idx % K == stop:
            break
        idx += step
    path.append(np.array([0.0, b_bot]))
    if not as_path:
        half = _rm_resample(np.asarray(path), n_half + 1, closed=False)
        half[0, 0] = half[-1, 0] = 0.0
        return half
    return np.asarray(path)


def _rm_half_ring_features(loop, n_half: int):
    """Half ring with a vertex on the roof corner and on the sill corner of every section (the points
    furthest out diagonally), so edge loops run along those body lines; roof, side and floor are each
    sampled by arc length."""
    path = _rm_half_ring(loop, n_half, as_path=True)
    if path is None or len(path) < 5:
        return None
    i_sh = int(np.argmax(path[:, 0] + path[:, 1]))
    i_si = int(np.argmax(path[:, 0] - path[:, 1]))
    if not (0 < i_sh < i_si < len(path) - 1):
        return None
    roof = floor = max(1, int(round(n_half / 4.0)))
    side = n_half - roof - floor
    if side < 1:
        return None
    a = _rm_resample(path[: i_sh + 1], roof + 1, closed=False)
    b = _rm_resample(path[i_sh: i_si + 1], side + 1, closed=False)
    c = _rm_resample(path[i_si:], floor + 1, closed=False)
    half = np.vstack([a, b[1:], c[1:]])
    half[0, 0] = half[-1, 0] = 0.0
    return half


def _rm_half_ring_rows(loop, n_half: int):
    """Like _rm_half_ring, but every side point sits at a fixed share of the section height, so rows of
    vertices line up from station to station and the edge loops flow along the body (cosine-spaced:
    denser near the roof and the floor)."""
    K = len(loop)
    xs = []
    for i in range(K):
        p, q = loop[i], loop[(i + 1) % K]
        if (p[0] <= 0 < q[0]) or (q[0] <= 0 < p[0]):
            t = -p[0] / (q[0] - p[0])
            xs.append(float(p[1] + t * (q[1] - p[1])))
    if len(xs) < 2:
        return None
    b_top, b_bot = max(xs), min(xs)
    rows = n_half - 1
    out = [(0.0, b_top)]
    for k in range(rows):
        t = 0.5 + 0.5 * math.cos(math.pi * (k + 0.5) / rows)  # 1 -> 0, top to bottom
        z = b_bot + t * (b_top - b_bot)
        best = 0.0
        for i in range(K):
            p, q = loop[i], loop[(i + 1) % K]
            if (p[1] - z) * (q[1] - z) <= 0 and p[1] != q[1]:
                a = p[0] + (z - p[1]) * (q[0] - p[0]) / (q[1] - p[1])
                best = max(best, float(a))
        out.append((best, z))
    out.append((0.0, b_bot))
    return np.asarray(out, dtype=np.float64)


def _rm_coons_cap(bm, ring, a: int, b: int):
    n = len(ring)
    c0 = (-(a // 2)) % n
    rr = ring[c0:] + ring[:c0]
    T = [rr[i].co.copy() for i in range(a + 1)]
    R = [rr[a + j].co.copy() for j in range(b + 1)]
    B = [rr[(2 * a + b - i) % n].co.copy() for i in range(a + 1)]
    Lf = [rr[(n - j) % n].co.copy() for j in range(b + 1)]
    P00, P10, P11, P01 = T[0], T[a], R[b], B[0]
    G = [[None] * (b + 1) for _ in range(a + 1)]
    for i in range(a + 1):
        G[i][0] = rr[i]
        G[i][b] = rr[(2 * a + b - i) % n]
    for j in range(b + 1):
        G[0][j] = rr[(n - j) % n]
        G[a][j] = rr[a + j]
    for i in range(1, a):
        u = i / a
        for j in range(1, b):
            v = j / b
            co = ((1 - v) * T[i] + v * B[i] + (1 - u) * Lf[j] + u * R[j]
                  - ((1 - u) * (1 - v) * P00 + u * (1 - v) * P10 + (1 - u) * v * P01 + u * v * P11))
            G[i][j] = bm.verts.new(co)
    for i in range(a):
        for j in range(b):
            bm.faces.new((G[i][j], G[i + 1][j], G[i + 1][j + 1], G[i][j + 1]))


def _rm_fit_cage(ob, src, levels: int, iterations: int) -> Optional[Dict[str, float]]:
    """Inverse subdivision fit: move cage vertices until their limit positions sit on the source surface.
    Subdivided meshes list the cage's own vertices first, at their limit positions."""
    bvh, _ = _rm_bvh([src])
    if bvh is None:
        return None
    n = len(ob.data.vertices)
    co = np.empty(n * 3, dtype=np.float32)
    ob.data.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3).astype(np.float64)
    mw = np.array(ob.matrix_world, dtype=np.float64)
    world = co @ mw[:3, :3].T + mw[:3, 3]
    targets = np.array([bvh.find_nearest(Vector(p))[0] or Vector(p) for p in world], dtype=np.float64)
    inv = np.linalg.inv(mw)
    targets = targets @ inv[:3, :3].T + inv[:3, 3]
    sd = ob.modifiers.new("KIT_SUBSURF", 'SUBSURF')
    sd.levels = sd.render_levels = int(levels)
    co = targets.copy()
    err = None
    for _ in range(max(1, iterations)):
        ob.data.vertices.foreach_set("co", co.astype(np.float32).ravel())
        ob.data.update()
        dg = bpy.context.evaluated_depsgraph_get()
        ev = ob.evaluated_get(dg)
        me = ev.to_mesh()
        lim = np.empty(len(me.vertices) * 3, dtype=np.float32)
        me.vertices.foreach_get("co", lim)
        ev.to_mesh_clear()
        d = targets - lim.reshape(-1, 3)[:n].astype(np.float64)
        err = float(np.abs(d).max())
        co += d
    ob.data.vertices.foreach_set("co", co.astype(np.float32).ravel())
    ob.data.update()
    return {"max_m": round(err, 5)} if err is not None else None


def kit_loft_sections(
    name: str,
    source_obj: Optional[str] = None,
    sections: Optional[List[List[List[float]]]] = None,
    stations: int = 24,
    ring_points: int = 16,
    axis: str = "Y",
    symmetric: bool = True,
    cap_ends: bool = True,
    subd_levels: int = 2,
    shrinkwrap: str = "fit",
    collection: Optional[str] = None,
    fit_iterations: int = 4,
    ring_layout: str = "features",
    cutouts: Optional[List[Dict[str, Any]]] = None,
    crease_sill_edge: bool = True,
) -> Dict[str, Any]:
    """All-quad cage lofted through cross-sections (sliced from source_obj, or given), capped with quad grids.

    shrinkwrap="fit" (default) moves the cage so its subdivided surface passes through the source surface:
    smooth, and as close to the outlines as the source. "after_subd" / "cage" add a live Shrinkwrap modifier
    after / before the SubD; "none" keeps the plain loft. cutouts (SIDE circles: centre in world metres and
    radius, as in mesh_from_silhouettes) become wheel-arch cutters on a live Boolean after the SubD, so loft a
    source built without them: the rows stay even and the arches stay round."""
    if bpy is None or np is None:
        return {"error": "mesh_loft_sections needs Blender's Python with numpy"}
    ai = {"X": 0, "Y": 1, "Z": 2}.get(str(axis).upper())
    if ai is None:
        return {"error": "axis must be X, Y or Z"}
    oth = tuple(k for k in range(3) if k != ai)
    n = max(8, int(math.ceil(int(ring_points) / 8.0)) * 8)
    layout = str(ring_layout).lower()
    if layout not in ("features", "rows", "arc"):
        return {"error": "ring_layout must be features, rows or arc"}
    src = bpy.data.objects.get(source_obj) if source_obj else None
    if source_obj and (src is None or src.type != 'MESH'):
        return {"error": f"source mesh '{source_obj}' not found"}
    rings2d: List[Tuple[float, Any]] = []
    if sections:
        for sec in sections:
            P = np.asarray(sec, dtype=np.float64)
            if P.ndim != 2 or P.shape[1] != 3 or len(P) < 3:
                return {"error": "each section is a list of [x, y, z] points (3 or more)"}
            ring = _rm_resample(P[:, list(oth)], n, closed=True)
            rings2d.append((float(P[:, ai].mean()), ring))
    elif src is not None:
        co, tri = _rm_world_arrays([src])
        if len(tri) == 0:
            return {"error": "source mesh has no faces"}
        lo, hi = float(co[:, ai].min()), float(co[:, ai].max())
        eps = 0.004 * (hi - lo)
        k = max(3, int(stations))
        for i in range(k):
            u = i / (k - 1)
            s = 0.5 * u + 0.5 * (0.5 - 0.5 * math.cos(math.pi * u))  # half uniform, half denser at the ends
            p = lo + eps + s * (hi - lo - 2 * eps) + 1e-7
            loops = _rm_section_loops(co, tri, ai, p, oth)
            if not loops:
                continue
            areas = [abs(0.5 * float(np.sum(L[:, 0] * np.roll(L[:, 1], -1) - np.roll(L[:, 0], -1) * L[:, 1]))) for L in loops]
            loop = loops[int(np.argmax(areas))]
            ring = None
            if symmetric:
                if layout == "rows":
                    half = _rm_half_ring_rows(loop, n // 2)
                elif layout == "arc":
                    half = _rm_half_ring(loop, n // 2)
                else:
                    half = _rm_half_ring_features(loop, n // 2)
                    if half is None:
                        half = _rm_half_ring(loop, n // 2)
                if half is not None:
                    left = half[1:-1][::-1] * np.array([-1.0, 1.0])
                    ring = np.vstack([half, left])
            if ring is None:
                top = int(np.argmax(loop[:, 1]))
                ring = _rm_resample(np.roll(loop, -top, axis=0), n, closed=True)
            rings2d.append((p, ring))
    else:
        return {"error": "give source_obj or sections"}
    if len(rings2d) < 2:
        return {"error": "fewer than 2 sections found"}

    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    rings = []
    for p, ring in rings2d:
        vs = []
        for a2, b2 in ring:
            c = [0.0, 0.0, 0.0]
            c[ai], c[oth[0]], c[oth[1]] = p, float(a2), float(b2)
            vs.append(bm.verts.new(c))
        rings.append(vs)
    for r0, r1 in zip(rings[:-1], rings[1:]):
        for j in range(n):
            bm.faces.new((r0[j], r0[(j + 1) % n], r1[(j + 1) % n], r1[j]))
    creased = 0
    if layout == "features" and symmetric and int(crease_sill_edge) and len(rings) > 1:
        # crease the sill line (where the side meets the floor) so the fitted floor does not sag below it
        n_half = n // 2
        floor = max(1, int(round(n_half / 4.0)))
        i_sill = n_half - floor
        crease = bm.edges.layers.float.get("crease_edge") or bm.edges.layers.float.new("crease_edge")
        for r0, r1 in zip(rings[:-1], rings[1:]):
            for j in (i_sill, (n - i_sill) % n):
                e = bm.edges.get((r0[j], r1[j]))
                if e is not None:
                    e[crease] = 1.0
                    creased += 1
        for ring in (rings[0], rings[-1]):  # and the floor edge of each end, where the bumper meets the floor
            for j in range(i_sill, n - i_sill):
                e = bm.edges.get((ring[j], ring[(j + 1) % n]))
                if e is not None:
                    e[crease] = 1.0
                    creased += 1
    if cap_ends:
        _rm_coons_cap(bm, rings[0], n // 4, n // 4)
        _rm_coons_cap(bm, rings[-1], n // 4, n // 4)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    old = bpy.data.objects.get(name)
    if old:
        _rm_remove_object(old)
    ob = bpy.data.objects.new(name, me)
    if collection:
        target_col = _get_or_create_collection(collection)
    elif src is not None and src.users_collection:
        target_col = src.users_collection[0]
    else:
        target_col = bpy.context.scene.collection
    target_col.objects.link(ob)
    for poly in me.polygons:
        poly.use_smooth = True

    def add_subd():
        if int(subd_levels) > 0:
            sd = ob.modifiers.new("KIT_SUBSURF", 'SUBSURF')
            sd.levels = sd.render_levels = int(subd_levels)

    def add_wrap():
        if src is not None and shrinkwrap in ("after_subd", "cage"):
            sw = ob.modifiers.new("KIT_SHRINKWRAP", 'SHRINKWRAP')
            sw.target = src
            sw.wrap_method = 'NEAREST_SURFACEPOINT'

    fit_err = None
    if shrinkwrap == "fit" and src is not None:
        fit_err = _rm_fit_cage(ob, src, max(1, int(subd_levels)), int(fit_iterations))
    elif shrinkwrap == "cage":
        add_wrap()
        add_subd()
    else:
        add_subd()
        add_wrap()
    cutters = []
    for i, c in enumerate(cutouts or []):
        if str(c.get("view", "SIDE")).upper() != "SIDE":
            continue
        cen, r = c.get("center", (0, 0, 0)), float(c.get("radius", 0.0))
        if r <= 0:
            continue
        span = 4.0 * max(ob.dimensions) + 1.0
        cn = f"CUT_{ob.name}_{i + 1}"
        old = bpy.data.objects.get(cn)
        if old:
            _rm_remove_object(old)
        cme = bpy.data.meshes.new(cn)
        cbm = bmesh.new()
        bmesh.ops.create_cone(cbm, cap_ends=True, cap_tris=False, segments=48, radius1=r, radius2=r, depth=span)
        bmesh.ops.rotate(cbm, verts=cbm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(90), 3, 'Y'))
        cbm.to_mesh(cme)
        cbm.free()
        cut = bpy.data.objects.new(cn, cme)
        cut.location = (0.0, float(cen[1]), float(cen[2]))
        cut.display_type = 'WIRE'
        cut.hide_render = True
        target_col.objects.link(cut)
        bmod = ob.modifiers.new(f"KIT_ARCH_{i + 1}", 'BOOLEAN')
        bmod.operation = 'DIFFERENCE'
        bmod.object = cut
        bmod.solver = _rm_bool_solver()
        cutters.append(cn)
    quads = sum(1 for p in me.polygons if len(p.vertices) == 4)
    return {
        "object": ob.name, "stations": len(rings), "ring_points": n, "verts": len(me.vertices), "cutters": cutters, "creased_edges": creased,
        "faces": len(me.polygons), "quads_pct": round(100.0 * quads / max(1, len(me.polygons)), 1),
        "modifiers": [m.type for m in ob.modifiers], "fit_error_m": fit_err,
        "note": "Hide the source blockout before comparing; compare this cage with render_mask_compare.",
    }


# ---------------------------------------------------------------- 5. compare
def kit_render_mask_compare(
    asset_name: str,
    objects: Optional[List[str]] = None,
    views: Optional[List[str]] = None,
    gates: Optional[Dict[str, float]] = None,
    max_px: int = 640,
    save_diff: bool = True,
) -> Dict[str, Any]:
    """Silhouette IoU of the model against each reference mask, where it sticks out or falls short, and a diff image."""
    if bpy is None or np is None:
        return {"error": "render_mask_compare needs Blender's Python with numpy"}
    meta = _rm_load_meta(asset_name)
    want = [str(v).upper() for v in (views or _RM_ORDER)]
    have = [v for v in _RM_ORDER if v in want and v in meta["views"]]
    if not have:
        return {"error": "no measured views: run ref_measure first"}
    if objects:
        objs = [bpy.data.objects.get(nm) for nm in objects]
        missing = [nm for nm, ob in zip(objects, objs) if ob is None]
        if missing:
            return {"error": f"objects not found: {missing}"}
    else:
        objs = [o for o in bpy.context.scene.objects
                if o.type in {'MESH', 'CURVE', 'SURFACE', 'META', 'FONT'} and o.visible_get()
                and not o.hide_render and not o.name.startswith(("REF_", "_kit_", "CUT_"))]
    bvh, co = _rm_bvh(objs)
    g = dict(_RM_GATES)
    g.update({str(k).upper(): float(v) for k, v in (gates or {}).items()})
    rdir = _rm_ref_dir(asset_name)
    out, worst = {}, None
    for view in have:
        info = meta["views"][view]
        ref = _rm_read_mask(info["mask"])
        h0, w0 = ref.shape
        f = max(1, int(math.ceil(max(w0, h0) / float(max(64, int(max_px))))))
        refd = _rm_downsample(ref, f) >= 0.5 if f > 1 else ref
        h, w = refd.shape
        sil = _rm_silhouette(bvh, co, view, w, h, float(info["m_per_px"]), info["anchor_px"], f)
        iou = _rm_iou(refd, sil)
        extra, miss = sil & ~refd, refd & ~sil
        rec = {"iou": round(iou, 4), "gate": g.get(view, 0.88), "pass": iou >= g.get(view, 0.88),
               "extra_px": int(extra.sum()), "missing_px": int(miss.sum()),
               "extra_where": _rm_where(view, extra), "missing_where": _rm_where(view, miss),
               "grid_px": [w, h]}
        if save_diff:
            img = np.ones((h, w, 4), dtype=np.float32)
            img[..., 3] = 0.0
            img[refd & sil] = (0.78, 0.78, 0.78, 1.0)
            img[extra] = (0.90, 0.20, 0.20, 1.0)
            img[miss] = (0.20, 0.40, 0.95, 1.0)
            rec["diff"] = _rm_write_png(rdir / f"diff_{view.lower()}.png", img)
        out[view] = rec
        if worst is None or iou - rec["gate"] < out[worst]["iou"] - out[worst]["gate"]:
            worst = view
    ok = all(r["pass"] for r in out.values())
    hint = None
    if not ok and worst:
        r = out[worst]
        parts = []
        if r["missing_where"]:
            parts.append(f"grow at {r['missing_where']}")
        if r["extra_where"]:
            parts.append(f"shrink at {r['extra_where']}")
        hint = f"{worst} is furthest below its gate: " + " and ".join(parts)
    return {"views": out, "pass": ok, "objects": [o.name for o in objs], "fix_first": hint,
            "legend": "diff images: grey = match, red = model sticks out, blue = reference not covered"}


# ---------------------------------------------------------------- AI meshes: reduce and recolor
def _rm_axis_masks(bvh, co, bmin, bmax, max_px: int):
    masks = {}
    for view in _RM_ORDER:
        _, _, right, up, _, _ = _RM_VIEWS[view]
        corners = np.array([[x, y, z] for x in (bmin[0], bmax[0]) for y in (bmin[1], bmax[1]) for z in (bmin[2], bmax[2])])
        us, vs = corners @ np.array(right), corners @ np.array(up)
        m = max(float(np.ptp(us)), float(np.ptp(vs)), 1e-6) / float(max_px - 4)
        w = int(math.ceil(float(np.ptp(us)) / m)) + 4
        h = int(math.ceil(float(np.ptp(vs)) / m)) + 4
        anchor = (2.0 - us.min() / m, 2.0 + vs.max() / m)
        masks[view] = _rm_silhouette(bvh, co, view, w, h, m, anchor, 1)
    return masks


def kit_reduce_to_budget(
    obj_name: str,
    target_tris: int,
    symmetric: bool = False,
    keep_original: bool = True,
    check_views: bool = True,
    max_px: int = 256,
) -> Dict[str, Any]:
    """Decimate a mesh (an AI import) to a triangle budget; report how much the outline changed per view."""
    if bpy is None or np is None:
        return {"error": "mesh_reduce_to_budget needs Blender's Python with numpy"}
    ob = bpy.data.objects.get(obj_name)
    if ob is None or ob.type != 'MESH':
        return {"error": f"mesh '{obj_name}' not found"}
    target = int(target_tris)
    if target < 4:
        return {"error": "target_tris must be 4 or more"}
    before = _rm_tri_count(ob)
    if before <= target:
        return {"object": ob.name, "tris_before": before, "tris_after": before, "changed": False}
    original = None
    if keep_original:
        original = ob.copy()
        original.data = ob.data.copy()
        original.name = f"{ob.name}_AIsrc"
        original.modifiers.clear()
        for c in ob.users_collection:
            c.objects.link(original)
        original.hide_render = True
        original.hide_viewport = True
    bmin = np.array([min((ob.matrix_world @ Vector(c))[k] for c in ob.bound_box) for k in range(3)])
    bmax = np.array([max((ob.matrix_world @ Vector(c))[k] for c in ob.bound_box) for k in range(3)])
    masks_before = None
    if check_views:
        bvh, co = _rm_bvh([ob])
        masks_before = _rm_axis_masks(bvh, co, bmin, bmax, int(max_px))
    applied = [f"{m.name} ({m.type})" for m in ob.modifiers]  # the reduced mesh bakes these in
    ratio = min(1.0, 0.98 * target / float(before))
    after = before
    for _ in range(4):
        dec = ob.modifiers.new("KIT_DECIMATE", 'DECIMATE')
        dec.decimate_type = 'COLLAPSE'
        dec.ratio = max(0.0001, min(1.0, ratio))
        dec.use_collapse_triangulate = True
        if symmetric:
            dec.use_symmetry = True
            dec.symmetry_axis = 'X'
        _rm_apply_all(ob)
        after = _rm_tri_count(ob)
        if after <= target:
            break
        ratio *= 0.97 * target / float(after)
    result: Dict[str, Any] = {"object": ob.name, "tris_before": before, "tris_after": after,
                              "under_budget": after <= target, "original": original.name if original else None,
                              "applied_modifiers": applied}
    if masks_before is not None:
        bvh2, co2 = _rm_bvh([ob])
        masks_after = _rm_axis_masks(bvh2, co2, bmin, bmax, int(max_px))
        ious = {v: round(_rm_iou(masks_before[v], masks_after[v]), 4) for v in _RM_ORDER}
        result["outline_iou_vs_original"] = ious
        result["outline_ok"] = min(ious.values()) >= 0.97
    result["next"] = ("uv_unwrap_and_pack, then bake_maps(lp_obj_name=<this>, hp_obj_name=<original>, "
                      "maps=['DIFFUSE','NORMAL']) to carry the AI texture over, or material_recolor")
    return result


def _rm_srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _rm_linear_to_srgb(c: float) -> float:
    return c * 12.92 if c <= 0.0031308 else 1.055 * (c ** (1 / 2.4)) - 0.055


def _rm_base_color_image(mat):
    if not mat or not mat.use_nodes:
        return None
    bsdf = next((nd for nd in mat.node_tree.nodes if nd.type == 'BSDF_PRINCIPLED'), None)
    if bsdf is None:
        return None
    seen, todo = set(), [bsdf.inputs["Base Color"]]
    while todo:
        sock = todo.pop()
        for link in sock.links:
            nd = link.from_node
            if nd.name in seen:
                continue
            seen.add(nd.name)
            if nd.type == 'TEX_IMAGE' and nd.image is not None:
                return nd.image
            todo.extend(i for i in nd.inputs if i.is_linked)
    return None


def _rm_kmeans(X, k: int, iters: int = 15):
    rng = np.random.default_rng(7)
    k = max(1, min(int(k), len(X)))
    C = [X[rng.integers(len(X))]]
    for _ in range(1, k):
        d = np.min(((X[:, None, :] - np.asarray(C)[None]) ** 2).sum(-1), axis=1)
        C.append(X[int(np.argmax(d))])
    C = np.asarray(C, dtype=np.float64)
    lab = np.zeros(len(X), dtype=np.int64)
    for _ in range(iters):
        lab = np.argmin(((X[:, None, :] - C[None]) ** 2).sum(-1), axis=1)
        for c in range(k):
            sel = X[lab == c]
            if len(sel):
                C[c] = sel.mean(axis=0)
    return lab, C


def kit_material_recolor(
    obj_name: str,
    mode: str = "hsv",
    hue_shift: float = 0.0,
    saturation: float = 1.0,
    value: float = 1.0,
    color: Optional[List[float]] = None,
    strength: float = 1.0,
    clusters: int = 5,
    material_names: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Recolor an object's materials (hsv, tint, replace) or split its faces into flat paintable parts by texture colour."""
    if bpy is None:
        return {"error": "material_recolor needs Blender"}
    ob = bpy.data.objects.get(obj_name)
    if ob is None or ob.type != 'MESH':
        return {"error": f"mesh '{obj_name}' not found"}
    mode = str(mode).lower()
    if mode not in ("hsv", "tint", "replace", "split_by_color"):
        return {"error": "mode must be hsv, tint, replace or split_by_color"}
    rgb = None
    if color is not None:
        if len(color) < 3:
            return {"error": "color is [r, g, b] in 0..1 (display values)"}
        rgb = [_rm_srgb_to_linear(max(0.0, min(1.0, float(c)))) for c in color[:3]]
    if mode in ("tint", "replace") and rgb is None:
        return {"error": f"mode '{mode}' needs color [r, g, b]"}

    if mode == "split_by_color":
        if np is None:
            return {"error": "split_by_color needs numpy"}
        me = ob.data
        if not me.uv_layers or not me.materials:
            return {"error": "split_by_color needs a UV map and a textured material"}
        img = _rm_base_color_image(me.materials[0])
        if img is None:
            return {"error": "no image texture feeds the base color"}
        w, h = img.size
        px = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        px = px.reshape(h, w, 4)
        uv = np.empty(len(me.loops) * 2, dtype=np.float32)
        me.uv_layers.active.data.foreach_get("uv", uv)
        uv = uv.reshape(-1, 2)
        starts = np.empty(len(me.polygons), dtype=np.int32)
        totals = np.empty(len(me.polygons), dtype=np.int32)
        me.polygons.foreach_get("loop_start", starts)
        me.polygons.foreach_get("loop_total", totals)
        cent = np.add.reduceat(uv, starts, axis=0) / totals[:, None]
        xi = np.clip(((cent[:, 0] % 1.0) * w).astype(np.int64), 0, w - 1)
        yi = np.clip(((cent[:, 1] % 1.0) * h).astype(np.int64), 0, h - 1)
        cols = px[yi, xi, :3].astype(np.float64)
        lab, C = _rm_kmeans(cols, clusters)
        order = np.argsort(-np.bincount(lab, minlength=len(C)))
        remap = np.empty(len(C), dtype=np.int64)
        remap[order] = np.arange(len(C))
        me.materials.clear()
        parts = []
        for rank, c in enumerate(order):
            mat = bpy.data.materials.new(f"MAT_{ob.name}_Part{rank + 1}")
            mat.use_nodes = True
            bsdf = next((nd for nd in mat.node_tree.nodes if nd.type == 'BSDF_PRINCIPLED'), None)
            lin = [float(C[c][i]) if img.colorspace_settings.is_data else _rm_srgb_to_linear(float(C[c][i])) for i in range(3)]
            if bsdf:
                bsdf.inputs["Base Color"].default_value = (*lin, 1.0)
            mat.diffuse_color = (*lin, 1.0)
            me.materials.append(mat)
            disp = [_rm_linear_to_srgb(x) for x in lin]
            parts.append({"material": mat.name, "faces": int((lab == c).sum()),
                          "color_hex": "#" + "".join(f"{int(round(max(0, min(1, x)) * 255)):02x}" for x in disp)})
        me.polygons.foreach_set("material_index", remap[lab].astype(np.int32))
        me.update()
        return {"object": ob.name, "mode": mode, "parts": parts,
                "next": "material_recolor(mode='replace', color=[r,g,b], material_names=['<part>']) to repaint one part"}

    names = set(material_names or [])
    changed = []
    for slot in ob.material_slots:
        mat = slot.material
        if mat is None or (names and mat.name not in names):
            continue
        mat.use_nodes = True
        nt = mat.node_tree
        bsdf = next((nd for nd in nt.nodes if nd.type == 'BSDF_PRINCIPLED'), None)
        if bsdf is None:
            continue
        base = bsdf.inputs["Base Color"]
        src = base.links[0].from_socket if base.is_linked else None
        if mode == "replace":
            for link in list(base.links):
                nt.links.remove(link)
            base.default_value = (*rgb, 1.0)
            mat.diffuse_color = (*rgb, 1.0)
        elif mode == "hsv":
            if src is not None:
                nd = nt.nodes.new("ShaderNodeHueSaturation")
                nd.location = (bsdf.location.x - 220, bsdf.location.y)
                nd.inputs["Hue"].default_value = max(0.0, min(1.0, 0.5 + float(hue_shift)))
                nd.inputs["Saturation"].default_value = float(saturation)
                nd.inputs["Value"].default_value = float(value)
                nd.inputs["Fac"].default_value = max(0.0, min(1.0, float(strength)))
                nt.links.new(src, nd.inputs["Color"])
                nt.links.new(nd.outputs["Color"], base)
            else:
                r, gg, bb, a = base.default_value
                hh, ss, vv = colorsys.rgb_to_hsv(r, gg, bb)
                r, gg, bb = colorsys.hsv_to_rgb((hh + float(hue_shift)) % 1.0, min(1.0, ss * float(saturation)), vv * float(value))
                base.default_value = (r, gg, bb, a)
                mat.diffuse_color = (r, gg, bb, a)
        else:  # tint
            nd = nt.nodes.new("ShaderNodeMix")
            nd.data_type = 'RGBA'
            nd.blend_type = 'MULTIPLY'
            nd.location = (bsdf.location.x - 220, bsdf.location.y)
            fac = next(s for s in nd.inputs if s.identifier == "Factor_Float")
            a_in = next(s for s in nd.inputs if s.identifier == "A_Color")
            b_in = next(s for s in nd.inputs if s.identifier == "B_Color")
            res = next(s for s in nd.outputs if s.identifier == "Result_Color")
            fac.default_value = max(0.0, min(1.0, float(strength)))
            b_in.default_value = (*rgb, 1.0)
            if src is not None:
                nt.links.new(src, a_in)
            else:
                a_in.default_value = tuple(base.default_value)
            nt.links.new(res, base)
        changed.append(mat.name)
    if not changed:
        return {"error": "no material with a Principled BSDF matched"}
    return {"object": ob.name, "mode": mode, "materials": changed}
