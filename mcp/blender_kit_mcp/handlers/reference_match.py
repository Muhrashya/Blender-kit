"""
Reference matching for blender-kit v4.4: build an object that matches its reference pictures.

  kit_ref_measure            picture -> subject mask, metres per pixel, landmarks (one view per call)
  kit_ref_setup              image empties + matching ortho cameras for the measured views
  kit_mesh_from_silhouettes  blockout = the side, front and top outlines extruded and intersected (holes stay
                             open), or, for a round object, the outline turned around the vertical axis
  kit_loft_sections          clean quad cage lofted through cross-sections of a source mesh
  kit_render_mask_compare    silhouette IoU per view against the reference masks, closed holes, a diff image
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
    from .session_store import display_rgb, resolve_session_dir, unknown_word
    from .modeling_subd import _get_or_create_collection
except ImportError:
    from session_store import display_rgb, resolve_session_dir, unknown_word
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
            meta = json.loads(p.read_text(encoding="utf-8"))
            for info in meta.get("views", {}).values():         # the session folder is renamed when the .blend is saved under a name
                for key in ("image", "mask"):
                    if info.get(key) and not Path(info[key]).is_file() and (p.parent / Path(info[key]).name).is_file():
                        info[key] = str(p.parent / Path(info[key]).name)
            return meta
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
        return alpha > 0.5, "alpha", None
    k = max(2, min(rgb.shape[0], rgb.shape[1]) // 50)
    corners = np.concatenate([rgb[:k, :k].reshape(-1, 3), rgb[:k, -k:].reshape(-1, 3),
                              rgb[-k:, :k].reshape(-1, 3), rgb[-k:, -k:].reshape(-1, 3)])
    bg = np.median(corners, axis=0)
    dist = np.linalg.norm(rgb - bg, axis=2)
    return dist > float(bg_distance), "background_colour", dist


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
    """Subject plus every enclosed gap: background is only what the border of the picture reaches."""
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


def _rm_holes(mask, min_px: int = 1):
    """Enclosed gaps of a mask (background the border cannot reach), as a list of bool masks, largest first."""
    label, sizes = _rm_components(_rm_fill_holes(mask) & ~mask)
    order = sorted((i for i in range(1, len(sizes)) if sizes[i] >= min_px), key=lambda i: -sizes[i])
    return [label == i for i in order]


def _rm_resolve_holes(mask, mode: str, source: str, bg_dist=None):
    """Decide which enclosed gaps are real openings (a mug handle, the space between chair slats) and which
    only look like background (line art, a white highlight). Returns (mask, kept, filled, why, the larger closed ones)."""
    filled = _rm_fill_holes(mask)
    subject = float(filled.sum())
    if subject <= 0 or mode == "fill":
        return filled, [], int((filled & ~mask).sum() > 0), "holes='fill'" if mode == "fill" else "empty", []
    noise = max(9.0, 0.0008 * subject)
    holes = _rm_holes(mask)
    if mode == "auto" and source == "background_colour" and holes and float(mask.sum()) < 0.35 * subject:
        return filled, [], len(holes), "line art: the inside is mostly background colour", []
    out = filled.copy()
    kept, dropped, closed = [], 0, []
    for hole in holes:
        real = float(hole.sum()) >= noise
        if real and mode == "auto" and bg_dist is not None:
            # a real opening shows plain background; a highlight or a printed area is near it but not flat
            real = float(np.percentile(bg_dist[hole], 80)) <= 0.03
            if not real:
                closed.append(hole)
        if real:
            out &= ~hole
            kept.append(hole)
        else:
            dropped += 1
    return out, kept, dropped, "see-through gaps kept" if kept else "no plain see-through gap found", closed


def _rm_mirror_iou(mask) -> float:
    """How well a mask matches its own left-right mirror about the middle of its bounding box (1 = symmetric)."""
    xs = np.flatnonzero(mask.any(axis=0))
    if xs.size == 0:
        return 0.0
    crop = mask[:, xs.min(): xs.max() + 1]
    return _rm_iou(crop, crop[:, ::-1])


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
    """Drop specks and labels: keep every separate piece of at least frac x the largest one."""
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
def _rm_axes(view: str, turn_deg: float = 0.0):
    """Camera rotation, way to the camera, picture right and picture up of a view. turn_deg: the object stands turned
    a little in the picture; positive = what lies on the right in the picture is nearer."""
    rot, toward, right, up = _RM_VIEWS[view][:4]
    if not turn_deg:
        return rot, toward, right, up
    c, s = math.cos(math.radians(turn_deg)), math.sin(math.radians(turn_deg))
    return ((rot[0], rot[1], rot[2] + turn_deg), tuple(toward[i] * c + right[i] * s for i in range(3)),
            tuple(right[i] * c - toward[i] * s for i in range(3)), up)


def _rm_px_to_world(view: str, x: float, y: float, m: float, anchor, turn_deg: float = 0.0) -> Tuple[float, float, float]:
    """On the plane through the middle of the object; a turned picture shows widths shortened."""
    _, _, right, up, _, _ = _RM_VIEWS[view]
    u, v = (x - anchor[0]) * m / math.cos(math.radians(turn_deg)), (anchor[1] - y) * m
    return tuple(right[i] * u + up[i] * v for i in range(3))


def _rm_source_px_to_world(view: str, meta_view: Dict[str, Any], x: float, y: float) -> Tuple[float, float, float]:
    """A place in the picture as the user has it -> world metres, for a view that ref_measure has read."""
    f = float(meta_view["downsample"])
    x, y = float(x) / f, float(y) / f
    ww, hh = meta_view["work_size"]
    for _ in range(int(meta_view["quarter_turns"]) % 4):
        x, y, ww, hh = y, ww - x, hh, ww
    if meta_view["flipped"]:
        x = ww - x
    return _rm_px_to_world(view, x - meta_view["crop_px"][0], y - meta_view["crop_px"][1], meta_view["m_per_px"], meta_view["anchor_px"],
                           meta_view.get("turn_deg", 0.0))


def _rm_px_to_source(meta_view: Dict[str, Any], x: float, y: float) -> Tuple[float, float]:
    """A place in the cut-out picture -> pixels of the picture as the user has it (the way back of _rm_source_px_to_world)."""
    if "crop_px" not in meta_view:
        return float(x), float(y)
    turns = int(meta_view["quarter_turns"]) % 4
    sizes = [tuple(meta_view["work_size"])]
    for _ in range(turns):
        sizes.append((sizes[-1][1], sizes[-1][0]))
    x, y = float(x) + meta_view["crop_px"][0], float(y) + meta_view["crop_px"][1]
    if meta_view["flipped"]:
        x = sizes[-1][0] - x
    for k in range(turns, 0, -1):
        x, y = sizes[k - 1][0] - y, x
    f = float(meta_view["downsample"])
    return x * f, y * f


def _rm_box_to_source(meta_view: Dict[str, Any], box) -> List[float]:
    a, b = _rm_px_to_source(meta_view, *box[:2]), _rm_px_to_source(meta_view, *box[2:])
    return [round(v, 1) for v in (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))]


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


def _rm_silhouette(bvh, co, view: str, w: int, h: int, m: float, anchor, f: int = 1, turn_deg: float = 0.0):
    """Bool mask (row 0 = top) of a w x h grid whose pixels are f reference pixels, from ray casts."""
    out = np.zeros((h, w), dtype=bool)
    if bvh is None or len(co) == 0:
        return out
    _, toward, right, up = _rm_axes(view, turn_deg)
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


def _rm_grow(co, view: str, info, f: float, w: int, h: int):
    """Room for a model that reaches beyond the cut-out picture, so that this counts as a mistake too:
    grid pixels left, top, right, below (at most one picture size) and the measurements that fit the larger frame."""
    _, _, right, up = _rm_axes(view, info.get("turn_deg", 0.0))
    co = np.asarray(co, np.float64).reshape(-1, 3)
    if not len(co):
        return [0, 0, 0, 0], info
    m, (ax, ay) = float(info["m_per_px"]), info["anchor_px"]
    x, y = (ax + co @ np.array(right) / m) / f, (ay - co @ np.array(up) / m) / f
    add = [min(max(w, h), max(0, int(math.ceil(v)))) for v in (-x.min(), -y.min(), x.max() - w, y.max() - h)]
    if any(add):
        crop = info.get("crop_px", [0, 0])
        info = {**info, "anchor_px": [ax + add[0] * f, ay + add[1] * f], "crop_px": [crop[0] - add[0] * f, crop[1] - add[1] * f]}
    return add, info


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


def _rm_region_polys(mask, tol: float):
    """Outline polygons (pixel units) of every separate piece and of every gap in it."""
    label, sizes = _rm_components(mask)
    big = max(sizes) if len(sizes) > 1 else 0
    outers, gaps = [], []
    for i in range(1, len(sizes)):
        if sizes[i] < max(9, 0.002 * big):
            continue
        poly = _rm_polygon_from_mask(label == i, tol)
        if poly is not None:
            outers.append(poly)
    for hole in _rm_holes(mask, max(9, int(0.0008 * mask.sum()))):
        poly = _rm_polygon_from_mask(hole, tol)
        if poly is not None:
            gaps.append(poly)
    return outers, gaps


def _rm_even_odd(px: float, py: float, polys) -> bool:
    inside = False
    for P in polys:
        n = len(P)
        for i in range(n):
            x1, y1 = P[i]
            x2, y2 = P[(i + 1) % n]
            if (y1 > py) != (y2 > py) and px < x1 + (py - y1) * (x2 - x1) / (y2 - y1):
                inside = not inside
    return inside


def _rm_prism_region(name: str, polys_uv, view: str, lo: float, hi: float, col):
    """Extrude a region given by several outlines (outer edges and gaps, even-odd) into one closed mesh."""
    from mathutils.geometry import delaunay_2d_cdt
    _, toward, right, up, _, _ = _RM_VIEWS[view]
    R, U, T = Vector(right), Vector(up), Vector(toward)
    pts, edges = [], []
    for P in polys_uv:
        base = len(pts)
        pts += [Vector((float(u), float(v))) for u, v in P]
        edges += [(base + i, base + (i + 1) % len(P)) for i in range(len(P))]
    vs, _, tris, *_ = delaunay_2d_cdt(pts, edges, [], 1, 1e-7, False)
    keep = []
    for t in tris:
        c = (vs[t[0]] + vs[t[1]] + vs[t[2]]) / 3.0
        if _rm_even_odd(c.x, c.y, polys_uv):
            keep.append(tuple(t))
    used = sorted({i for t in keep for i in t})
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    a = {i: bm.verts.new(R * vs[i].x + U * vs[i].y + T * lo) for i in used}
    b = {i: bm.verts.new(R * vs[i].x + U * vs[i].y + T * hi) for i in used}
    count = defaultdict(int)
    for t in keep:
        bm.faces.new([a[i] for i in reversed(t)])
        bm.faces.new([b[i] for i in t])
        for i in range(3):
            count[frozenset((t[i], t[(i + 1) % 3]))] += 1
    for t in keep:
        for i in range(3):
            p, q = t[i], t[(i + 1) % 3]
            if count[frozenset((p, q))] == 1:
                bm.faces.new((a[p], a[q], b[q], b[p]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    return ob


def _rm_cutout_polygon(view: str, c: Dict[str, Any], segments: int = 48):
    """A cutout as (u, v) metres in its view: circle {center, radius}, box {center, size, angle_deg} or
    polygon {points}; centre and points are world [x, y, z]."""
    _, _, right, up, _, _ = _RM_VIEWS[view]

    def uv(co):
        return (sum(right[i] * float(co[i]) for i in range(3)), sum(up[i] * float(co[i]) for i in range(3)))

    if c.get("points"):
        return [uv(q) for q in c["points"]]
    cu, cv = uv(c.get("center", (0, 0, 0)))
    if c.get("size"):
        size = c["size"]
        hw, hh = float(size[0]) / 2.0, float(size[1] if len(size) > 1 else size[0]) / 2.0
        ang = math.radians(float(c.get("angle_deg", 0.0)))
        ca, sa = math.cos(ang), math.sin(ang)
        return [(cu + x * ca - y * sa, cv + x * sa + y * ca) for x, y in ((-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh))]
    r = float(c.get("radius", 0.0))
    if r <= 0:
        return []
    return [(cu + r * math.cos(2 * math.pi * i / segments), cv + r * math.sin(2 * math.pi * i / segments))
            for i in range(segments)]


def _rm_symmetric_flag(value: Any) -> Optional[bool]:
    """True / False as given, None for "auto"."""
    if isinstance(value, str):
        low = value.strip().lower()
        return True if low in ("true", "yes", "1", "on") else False if low in ("false", "no", "0", "off") else None
    return None if value is None else bool(value)


def _rm_is_round(meta: Dict[str, Any]) -> Tuple[bool, str]:
    """Is this a turned object (vase, lamp, bottle)? Needs a TOP view that is a full circle and an upright view
    that mirrors onto itself without gaps."""
    views = meta.get("views", {})
    top = views.get("TOP")
    upright = [v for v in ("FRONT", "SIDE") if v in views]
    if not top or not upright:
        return False, "no TOP view plus an upright view to judge by"
    ext = top["extent_m"]
    if abs(ext["width"] - ext["length"]) > 0.03 * max(ext["width"], ext["length"]):
        return False, "the top outline is not a circle"
    mask = _rm_read_mask(top["mask"])
    x0, y0, x1, y1 = top["bbox_px"]
    yy, xx = np.mgrid[0:mask.shape[0], 0:mask.shape[1]]
    circle = (((xx - (x0 + x1) / 2.0) / ((x1 - x0 + 1) / 2.0)) ** 2 + ((yy - (y0 + y1) / 2.0) / ((y1 - y0 + 1) / 2.0)) ** 2) <= 1.0
    fit = _rm_iou(_rm_fill_holes(mask), circle)
    if fit < 0.97:
        return False, f"the top outline is not a circle (fit {fit:.2f})"
    for v in upright:
        if views[v].get("holes") or views[v].get("mirror_iou", 0.0) < 0.97:
            return False, f"the {v} outline has gaps or is not symmetric"
    return True, f"the top outline is a circle (fit {fit:.2f}) and the {upright[0]} outline mirrors onto itself"


def _rm_turned_mesh(name: str, path, segments: int, wall: Optional[float], col):
    """Turn a half profile (radius, height), top centre to bottom centre, around the vertical axis: quads all
    round, flat ends closed with a quad grid, pointed ends with a fan. wall makes it hollow and open on top."""
    P = [(max(0.0, float(r)), float(z)) for r, z in path]
    rmax = max(r for r, _ in P)
    eps = 1e-4 * max(rmax, 1e-6)
    pole_top, pole_bot = P[0], P[-1]
    ring_pts = [q for q in P if q[0] > eps]
    if len(ring_pts) < 2:
        return None
    seg = max(8, int(round(segments / 8.0)) * 8)
    if wall:
        # keep the outside from the rim down, then add the inside from the floor up to the rim
        zs = [z for _, z in ring_pts]
        ztop, zbot = max(zs), min(zs)
        wall = min(float(wall), 0.45 * rmax, 0.45 * (ztop - zbot))
        i_rim = max(range(len(ring_pts)), key=lambda i: (ring_pts[i][1] > ztop - 0.25 * wall, ring_pts[i][0]))
        outer = ring_pts[i_rim:]
        inner = []
        for r, z in outer:
            if z > zbot + wall and r - wall > eps:
                inner.append((r - wall, z))
        if len(inner) < 1:
            return None
        inner.append((inner[-1][0], zbot + wall))
        inner[0] = (inner[0][0], outer[0][1])
        ring_pts = inner[::-1] + outer
        pole_top = (0.0, zbot + wall)
        pole_bot = (0.0, P[-1][1])
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    rings = []
    for r, z in ring_pts:
        rings.append([bm.verts.new((r * math.sin(2 * math.pi * j / seg), -r * math.cos(2 * math.pi * j / seg), z))
                      for j in range(seg)])
    for r0, r1 in zip(rings[:-1], rings[1:]):
        for j in range(seg):
            bm.faces.new((r0[j], r1[j], r1[(j + 1) % seg], r0[(j + 1) % seg]))
    for ring, pole, first in ((rings[0], pole_top, ring_pts[0]), (rings[-1], pole_bot, ring_pts[-1])):
        if abs(pole[1] - first[1]) <= 0.02 * max(first[0], eps):
            _rm_coons_cap(bm, ring, seg // 4, seg // 4)
        else:
            tip = bm.verts.new((0.0, 0.0, pole[1]))
            for j in range(seg):
                bm.faces.new((ring[j], ring[(j + 1) % seg], tip))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    for poly in me.polygons:
        poly.use_smooth = True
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
    holes: str = "auto",
    holes_px: Optional[List[List[List[float]]]] = None,
    axis_px: Optional[float] = None,
    turn_deg: float = 0.0,
    pairs_px: Optional[Dict[str, List[List[float]]]] = None,
) -> Dict[str, Any]:
    """Subject mask, metres per pixel and landmarks for one orthographic reference view.

    turn_deg: the object stands turned a little in the picture (positive: its side on the right is nearer). pairs_px,
    front view: the same point left and right, {"shoulder": [[x, y], [x, y]]}; with turn_deg they give half width and depth.
    axis_px is the picture column of the subject's own middle line, for things that hold or carry something on one
    side (a figure with a spear); without it the middle of the whole outline is X = 0. holes decides what happens to gaps enclosed by the subject: "auto" keeps the ones that show plain
    background (a handle, the space between slats) and fills line art and highlights, "keep" keeps them all,
    "fill" fills them all. holes_px adds openings by hand, as outlines in picture pixels."""
    if bpy is None or np is None:
        return {"error": "ref_measure needs Blender's Python with numpy"}
    view = str(view or "").upper()
    if view not in _RM_VIEWS:
        return {"error": f"view must be one of {list(_RM_VIEWS)}, got '{view}'"}
    facing_key = str(facing or next(iter(_RM_FACING[view]))).lower()
    if facing_key not in _RM_FACING[view]:
        return {"error": f"facing for {view} must be one of {list(_RM_FACING[view])} (where the front points in the picture)"}
    holes = str(holes or "auto").lower()
    if holes not in ("auto", "keep", "fill"):
        return {"error": "holes must be auto, keep or fill"}
    turns, flip = _RM_FACING[view][facing_key]
    turn_deg = float(turn_deg or 0.0)
    if turn_deg and (view == "TOP" or abs(turn_deg) > 45):
        return {"error": "turn_deg is for side and front pictures that are turned a little, up to 45 degrees"}
    if pairs_px and view != "FRONT":
        return {"error": "pairs_px needs the front view: the same point on the left and on the right"}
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

    bg_dist = None
    if polygon_px:
        mask_d = _rm_polygon_mask([(p[0] / f, p[1] / f) for p in polygon_px], Hd, Wd)
        source = "polygon"
    else:
        if mask is None:
            mask, source, bg_dist = _rm_subject_mask(rgba, bg_distance)
            bg_dist = _rm_downsample(bg_dist, f) if bg_dist is not None else None
        mask_d = _rm_downsample(mask, f) >= 0.5 if f > 1 else mask.copy()
    mask_d = _rm_keep_significant(np.ascontiguousarray(mask_d))
    mask_d, kept, n_filled, why, closed = _rm_resolve_holes(mask_d, holes, source, bg_dist)
    for pts in (holes_px or []):
        gap = _rm_polygon_mask([(p[0] / f, p[1] / f) for p in pts], Hd, Wd) & mask_d
        if gap.any():
            mask_d &= ~gap
            kept.append(gap)
    n_kept = len(kept)
    rgba_d = _rm_downsample(rgba, f) if rgba is not None else np.dstack([mask_d.astype(np.float32)] * 3 + [np.ones(mask_d.shape, np.float32)])

    rgba_o = np.rot90(rgba_d, k=turns)
    mask_o = np.rot90(mask_d, k=turns)
    if flip:
        rgba_o, mask_o = rgba_o[:, ::-1], mask_o[:, ::-1]
    mask_o = np.ascontiguousarray(mask_o)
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
    turn_size = [Wd, Hd]
    if axis_px is not None:
        if turns % 2:
            return {"error": "axis_px works for upright pictures (facing down or up, left or right in a side view)"}
        col = float(axis_px) / f
        col = Wd - col if turns % 4 == 2 else col
        anchor = ((Wd - col if flip else col) - (x0 - pad), anchor[1])

    pairs, spread = {}, 0.0
    if pairs_px:
        try:
            rows = {k: ((float(a[0]) + float(b[0])) / 2 / f - (x0 - pad), abs(float(b[0]) - float(a[0])) / 2 / f, (float(a[1]) + float(b[1])) / 2 / f - (y0 - pad))
                    for k, (a, b) in pairs_px.items()}
        except (TypeError, ValueError, IndexError):
            return {"error": 'pairs_px: {"name": [[x, y] on the left, [x, y] on the right]} in picture pixels'}
        mids = [r[0] for r in rows.values()]
        spread = max(mids) - min(mids)
        if axis_px is None:  # the middle of the figure is where most pairs have theirs
            anchor = (sorted(mids)[len(mids) // 2], anchor[1])
        tr = math.radians(turn_deg)
        for k, (mid, half, y) in rows.items():
            pairs[k] = {"x": round(half * m / math.cos(tr), 4), "z": round((anchor[1] - y) * m, 4)}
            if turn_deg:
                pairs[k]["y"] = round((mid - anchor[0]) * m / math.sin(tr), 4)
            else:
                pairs[k]["middle_off_px"] = round((mid - anchor[0]) * f, 1)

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
        marks[name] = {"world": [round(c, 4) for c in _rm_px_to_world(view, cx, cy, m, anchor, turn_deg)],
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
        "facing": facing_key, "turn_deg": turn_deg, "mask_source": source, "source_image": str(image_path or mask_path),
        "downsample": f, "crop_px": [x0 - pad, y0 - pad], "work_size": turn_size, "quarter_turns": turns, "flipped": flip, "landmarks": marks, "holes": n_kept, "holes_mode": holes, "mirror_iou": round(_rm_mirror_iou(cmask), 4),
    }
    meta_path = _rm_save_meta(asset_name, meta)
    where, where_closed = ([_rm_where(view, h[y0: y1 + 1, x0: x1 + 1]) for h in
                            (np.rot90(k, k=turns)[:, ::-1] if flip else np.rot90(k, k=turns) for k in gaps[:8])] for gaps in (kept, closed))
    ask = None
    if n_kept and holes == "auto":
        ask = (f"{n_kept} gap(s) kept open at {', '.join(str(x) for x in where)}. An opening you can reach through (a "
               "handle, slats, spokes)? Fine. Glass, a window or white paint? Measure again with holes='fill'.")
    elif closed and not holes_px:
        ask = (f"{len(closed)} larger gap(s) at {', '.join(dict.fromkeys(str(x) for x in where_closed))} were closed, because their colour is not quite the background's "
               "(a glow, a shadow, white parts). Can you see through them? holes='keep', or holes_px for some of them.")
    more: Dict[str, Any] = {}
    if turn_deg:
        more["turn_deg"] = turn_deg
    if pairs:
        more["pairs"] = pairs
        if not turn_deg and spread > 0.012 * bw:
            more["turned"] = (f"the middles of the pairs lie up to {spread * f:.1f} pixels apart: the object stands turned a little in this picture. Measure again "
                              "with turn_deg (8 to 15 is usual; positive when parts at the back lie further right) until the depths y of the pairs make sense")
    return {
        "view": view, "mask_source": source, "size_px": [cw, ch], "m_per_px": round(m, 6), **more,
        "extent_m": extent, "scale_from": scale_key, "checks": checks, "landmarks": marks,
        "holes": {"kept": n_kept, "kept_at": where, "filled": n_filled, "why": why, **({"decide": ask} if ask else {})},
        "mirror_iou": meta["views"][view]["mirror_iou"],
        "image": img_path, "mask": mask_file, "meta": meta_path,
        "note": "Look at the mask image: white must be exactly the object, and black inside it only where you can "
                "see through it. Wrong outline: pass polygon_px or mask_path. Wrong gaps: holes='fill' or 'keep', "
                "or holes_px.",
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
        rot, toward, right, up = _rm_axes(view, info.get("turn_deg", 0.0))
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
def _rm_fill_notch(mask, cx: float, r: float) -> None:
    """Fill a notch in the lower edge of a mask, in place (a wheel arch, the gap under a bridge or a bench): in
    the columns of the notch the body runs down to a straight line drawn between the lower edges just outside it,
    and nothing hangs below that line."""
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
        low = int(round(left[1] + t * (right[1] - left[1])))
        rows = np.flatnonzero(mask[:, col])
        top = int(rows.min()) if rows.size else low
        mask[top:low + 1, col] = True
        mask[low + 1:, col] = False


def kit_mesh_from_silhouettes(
    asset_name: str,
    name: Optional[str] = None,
    views: Optional[List[str]] = None,
    simplify_px: float = 1.0,
    cutouts: Optional[List[Dict[str, Any]]] = None,
    round_parts: Optional[List[Dict[str, Any]]] = None,
    symmetric: Any = "auto",
    collection: Optional[str] = None,
    fill_cutouts: bool = False,
    method: str = "auto",
    segments: int = 32,
    wall_m: Optional[float] = None,
    wheels: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Blockout that matches the outlines by construction.

    method "hull" extrudes each view's outline (every separate piece, with its gaps left open) and intersects
    them; "revolve" turns the FRONT or SIDE outline around the vertical axis, for vases, lamps, bottles, cups
    (wall_m makes it hollow and open on top); "auto" picks revolve when the top outline is a full circle.
    symmetric "auto" mirrors the result across X only when the FRONT and TOP outlines mirror onto themselves.

    cutouts change an outline before it is extruded: circle {"center", "radius"}, box {"center", "size",
    "angle_deg"} or polygon {"points"}, each with "view" (SIDE by default). They are cut out; with
    fill_cutouts=True they are filled instead, notches in the lower edge up to a straight line, which gives a
    plain body to loft a smooth cage from (mesh_loft_sections then cuts them back in).
    round_parts adds cylinders: wheels, knobs, legs, lenses (see _rm_round_parts)."""
    if bpy is None or np is None:
        return {"error": "mesh_from_silhouettes needs Blender's Python with numpy"}
    meta = _rm_load_meta(asset_name)
    want = [str(v).upper() for v in (views or _RM_ORDER)]
    have = [v for v in _RM_ORDER if v in want and v in meta["views"]]
    if not have:
        return {"error": "no measured views: run ref_measure first"}
    tilted = [v for v in have if meta["views"][v].get("turn_deg")]
    have = [v for v in have if v not in tilted]
    if not have:
        return {"error": f"the {tilted[0]} picture shows the object turned by {meta['views'][tilted[0]]['turn_deg']} degrees, so its outline is no straight view",
                "next": "trace the parts with mesh_from_outline(points_px=..., at=<depth>), or measure a straight picture"}
    method = str(method or "auto").lower()
    if method not in ("auto", "hull", "revolve"):
        return {"error": "method must be auto, hull or revolve"}
    for c in (cutouts or []):
        cv = str(c.get("view", "SIDE")).upper()
        if cv not in _RM_VIEWS or not _rm_cutout_polygon(cv, c):
            return {"error": f"cutout {c} needs view SIDE|FRONT|TOP and a radius, a size [a, b] or points"}
    ext = _rm_extents(meta)
    L, W, Hh = ext.get("length"), ext.get("width"), ext.get("height")
    round_ok, round_why = _rm_is_round(meta)
    turn = method == "revolve" or (method == "auto" and round_ok and not cutouts)
    if turn and Hh and (W or L):
        W, L = W or L, L or W  # a turned object is as deep as it is wide
    if not Hh or not (L or W):
        return {"error": "need the height and one more size (measure SIDE or FRONT)"}
    assumed = {}
    if not W:
        W = assumed["width"] = round(0.45 * L if L > Hh else L, 4)
    if not L:
        L = assumed["length"] = round(0.45 * W if W > Hh else W, 4)
    if assumed:
        # say it instead of building a wrong depth in silence
        k = next(iter(assumed))
        assumed["warning"] = (f"the {k} is a guess: no measured view shows it. Pass {k}_m to ref_measure or measure "
                              f"{'FRONT or TOP' if k == 'width' else 'SIDE or TOP'}")
    col = _get_or_create_collection(collection or f"COL_{asset_name}")
    name = name or f"SM_{asset_name}_Blockout"

    if turn:
        view = next((v for v in ("FRONT", "SIDE") if v in have), None)
        if view is None:
            return {"error": "revolve needs a FRONT or SIDE view"}
        info = meta["views"][view]
        m, anchor = float(info["m_per_px"]), info["anchor_px"]
        poly = _rm_polygon_from_mask(_rm_largest_component(_rm_fill_holes(_rm_read_mask(info["mask"]))), float(simplify_px))
        if poly is None:
            return {"error": f"{view}: outline not found"}
        loop = np.asarray([((x - anchor[0]) * m, (anchor[1] - y) * m) for x, y in poly])
        path = _rm_half_ring(loop, 0, as_path=True)
        base = _rm_turned_mesh("_kit_turned", path, int(segments), wall_m, col) if path is not None else None
        if base is None:
            return {"error": f"{view}: no half profile to turn (does the outline cross its own middle?)"}
        used, outlines, solver, is_sym = [view], {view: len(path)}, None, True
    else:
        pad = 0.05 * max(L, W, Hh)
        half = {"SIDE": (-W / 2, W / 2), "FRONT": (-L / 2, L / 2), "TOP": (0.0, Hh)}
        prisms, outlines, flags = [], {}, {}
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
                pts = [(anchor[0] + u / m, anchor[1] - v / m) for u, v in _rm_cutout_polygon(view, c)]
                area = _rm_polygon_mask(pts, *mask.shape)
                if not fill_cutouts:
                    mask &= ~area
                    continue
                xs = [q[0] for q in pts]
                rows = np.flatnonzero(area.any(axis=1))
                below = mask[min(mask.shape[0] - 1, int(rows.max()) + 2), int(sum(xs) / len(xs))] if rows.size else False
                if below:  # an opening inside the body, not a notch in its lower edge
                    mask |= area
                else:
                    _rm_fill_notch(mask, (min(xs) + max(xs)) / 2.0, (max(xs) - min(xs)) / 2.0)
            outers, gaps = _rm_region_polys(mask, float(simplify_px))
            if not outers:
                return {"error": f"{view}: outline not found"}
            if view != "SIDE":
                flags[view] = _rm_mirror_iou(mask)
            uv = [[((x - anchor[0]) * m, (anchor[1] - y) * m) for x, y in poly] for poly in outers + gaps]
            outlines[view] = sum(len(q) for q in uv)
            others = [v for v in have if v != view]
            lo, hi = half[view]
            if others:  # another view cuts this depth, so reach past it
                lo, hi = lo - pad, hi + pad
            if len(uv) == 1:
                prisms.append(_rm_prism(f"_kit_hull_{view.lower()}", uv[0], view, lo, hi, col))
            else:
                prisms.append(_rm_prism_region(f"_kit_hull_{view.lower()}", uv, view, lo, hi, col))
        is_sym = _rm_symmetric_flag(symmetric)
        if is_sym is None:
            is_sym = all(v >= 0.97 for v in flags.values())

        base = prisms[0]
        solvers = [x for x in ("MANIFOLD", "EXACT") if x in bpy.types.BooleanModifier.bl_rna.properties["solver"].enum_items.keys()]
        plain = base.data.copy()
        solver = None
        for solver in solvers or [_rm_bool_solver()]:
            last = base.data
            base.data = plain.copy()
            if last.users == 0:
                bpy.data.meshes.remove(last)
            for other in prisms[1:]:
                mod = base.modifiers.new(f"KIT_HULL_{other.name}", 'BOOLEAN')
                mod.operation = 'INTERSECT'
                mod.object = other
                mod.solver = solver
            _rm_apply_all(base)
            size = _rm_world_arrays([base])[0]
            # a solver that refuses its input hands back nothing or the uncut prism, so check the size
            if len(prisms) == 1 or (len(size) and all(np.ptp(size, axis=0)[i] <= d + pad for i, d in enumerate((W, L, Hh)))):
                break
        bpy.data.meshes.remove(plain)
        for other in prisms[1:]:
            _rm_remove_object(other)
        if not len(base.data.polygons):
            _rm_remove_object(base)
            return {"error": "the outlines do not overlap: check each view's size, facing and mask"}
        used = have
        bm = bmesh.new()
        bm.from_mesh(base.data)
        if is_sym and len(bm.verts):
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
    parts = _rm_round_parts(asset_name, list(round_parts or []), list(wheels or []), W, col)

    bpy.context.view_layer.update()
    dims = base.dimensions
    out = {
        "object": base.name, "method": "revolve" if turn else "hull", "views_used": used, "outline_points": outlines,
        "symmetric": is_sym, "verts": len(base.data.vertices), "faces": len(base.data.polygons),
        "tris": _rm_tri_count(base), "dimensions_m": [round(dims.x, 4), round(dims.y, 4), round(dims.z, 4)],
        "expected_m": [round(W, 4), round(L, 4), round(Hh, 4)], "round_parts": parts,
        "next": "render_mask_compare against every view, then build the clean mesh over this blockout",
    }
    if solver:
        out["boolean_solver"] = solver
    if assumed:
        out["assumed"] = assumed
    if method == "auto":
        out["method_why"] = round_why if turn else f"hull: {round_why}. Round object? pass method='revolve'"
    return out


def _rm_round_parts(asset_name: str, parts, wheels, width: float, col) -> List[str]:
    """Cylinders placed by measured numbers: {"name", "axis": X|Y|Z, "center": [x, y, z], "radius", "length",
    "mirror": true, "segments"}. wheels is the short form for pairs on the X axis: {"y", "z", "radius", "width",
    "track"}."""
    todo = []
    for i, wd in enumerate(wheels):
        r = float(wd.get("radius", 0.33))
        wdt = float(wd.get("width", 0.22))
        y, z = float(wd.get("y", 0.0)), float(wd.get("z", r))
        if isinstance(wd.get("x"), (int, float)):
            xs = [float(wd["x"])]
        else:
            half = float(wd["track"]) / 2.0 if wd.get("track") else width / 2 - wdt / 2 - 0.02 * width
            xs = [half, -half]
        for x in xs:
            todo.append((f"SM_{asset_name}_Wheel_{i + 1}{'L' if x < 0 else 'R'}", "X", (x, y, z), r, wdt, int(wd.get("segments", 24))))
    for i, pt in enumerate(parts):
        cen = [float(v) for v in pt.get("center", (0.0, 0.0, 0.0))]
        r = float(pt.get("radius", 0.05))
        depth = float(pt.get("length", pt.get("width", r)))
        axis = str(pt.get("axis", "X")).upper()
        label = str(pt.get("name") or f"Round_{i + 1}")
        seg = int(pt.get("segments", 24))
        both = bool(pt.get("mirror", False)) and abs(cen[0]) > 1e-6
        todo.append((f"SM_{asset_name}_{label}{('R' if cen[0] > 0 else 'L') if both else ''}", axis, tuple(cen), r, depth, seg))
        if both:
            todo.append((f"SM_{asset_name}_{label}{'L' if cen[0] > 0 else 'R'}", axis, (-cen[0], cen[1], cen[2]), r, depth, seg))
    made = []
    for wn, axis, loc, r, depth, seg in todo:
        old = bpy.data.objects.get(wn)
        if old:
            _rm_remove_object(old)
        me = bpy.data.meshes.new(wn)
        bmw = bmesh.new()
        bmesh.ops.create_cone(bmw, cap_ends=True, cap_tris=False, segments=max(6, seg), radius1=r, radius2=r, depth=depth)
        if axis in ("X", "Y"):
            rot = Matrix.Rotation(math.radians(90), 3, 'Y' if axis == "X" else 'X')
            bmesh.ops.rotate(bmw, verts=bmw.verts, cent=(0, 0, 0), matrix=rot)
        bmw.to_mesh(me)
        bmw.free()
        ob = bpy.data.objects.new(wn, me)
        ob.location = loc
        col.objects.link(ob)
        made.append(ob.name)
    return made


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


def _rm_aligned_ring(loop, n: int):
    """Full ring for a section without mirror symmetry: always the same way round, always starting on top of the
    section's own middle, so the rows of neighbouring sections line up instead of twisting."""
    nxt = np.roll(loop, -1, axis=0)
    cross = loop[:, 0] * nxt[:, 1] - nxt[:, 0] * loop[:, 1]
    area = 0.5 * float(cross.sum())
    if area > 0:  # clockwise seen from +axis: from the top toward +a, like the half rings
        loop = loop[::-1]
        nxt = np.roll(loop, -1, axis=0)
        cross = loop[:, 0] * nxt[:, 1] - nxt[:, 0] * loop[:, 1]
        area = -area
    mid = float(((loop[:, 0] + nxt[:, 0]) * cross).sum() / (6.0 * area)) if abs(area) > 1e-12 else float(loop[:, 0].mean())
    best = None
    for i in range(len(loop)):
        a0, b0 = loop[i]
        a1, b1 = nxt[i]
        if (a0 - mid) * (a1 - mid) <= 0 and a0 != a1:
            t = (mid - a0) / (a1 - a0)
            b = float(b0 + t * (b1 - b0))
            if best is None or b > best[0]:
                best = (b, i)
    if best is None:
        start = np.roll(loop, -int(np.argmax(loop[:, 1])), axis=0)
    else:
        start = np.vstack([[mid, best[0]], np.roll(loop, -(best[1] + 1), axis=0)])
    return _rm_resample(start, n, closed=True)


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
    """Half ring with a vertex on the upper corner and on the lower corner of every section (the points
    furthest out diagonally), so edge loops run along those body lines; top, side and floor are each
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
    denser near the top and the floor)."""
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


def _rm_mesh_mirrors(co, tri, samples: int = 400) -> bool:
    """Does the mesh match its own mirror across X = 0? (95 % of sampled vertices within 1 % of its size.)"""
    bvh = BVHTree.FromPolygons(co.tolist(), tri.tolist(), all_triangles=True)
    size = float(np.ptp(co, axis=0).max())
    pick = co[np.linspace(0, len(co) - 1, min(samples, len(co))).astype(int)]
    hit = 0
    for p in pick:
        d = bvh.find_nearest(Vector((-p[0], p[1], p[2])))[3]
        hit += d is not None and d <= 0.01 * size
    return hit >= 0.95 * len(pick)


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
    symmetric: Any = "auto",
    cap_ends: bool = True,
    subd_levels: int = 2,
    shrinkwrap: str = "fit",
    collection: Optional[str] = None,
    fit_iterations: int = 4,
    ring_layout: str = "features",
    cutouts: Optional[List[Dict[str, Any]]] = None,
    crease_lower_edge: bool = True,
) -> Dict[str, Any]:
    """All-quad cage lofted through cross-sections (sliced from source_obj, or given), capped with quad grids.

    For one smooth body without branches or see-through gaps: a hull, a torso, a limb, a bottle, a car body.
    Loft other shapes part by part.

    shrinkwrap="fit" (default) moves the cage so its subdivided surface passes through the source surface:
    smooth, and as close to the outlines as the source. "after_subd" / "cage" add a live Shrinkwrap modifier
    after / before the SubD; "none" keeps the plain loft. cutouts (the same circles, boxes and polygons as in
    mesh_from_silhouettes, any view) become cutters on live Booleans after the SubD, so loft a source built
    without them: the rows stay even and the openings stay clean. symmetric "auto" mirrors across X only when
    the source does."""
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
    if str(shrinkwrap or "none").lower() not in ("fit", "after_subd", "cage", "none"):
        return unknown_word("shrinkwrap", shrinkwrap, ("fit", "after_subd", "cage", "none"))
    sym = _rm_symmetric_flag(symmetric)
    branched = 0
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
        if sym is None:
            sym = oth[0] == 0 and _rm_mesh_mirrors(co, tri)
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
            if len(areas) > 1 and sorted(areas)[-2] > 0.03 * max(areas):
                branched += 1
            ring = None
            if sym:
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
                ring = _rm_aligned_ring(loop, n)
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
    if layout == "features" and sym and int(crease_lower_edge) and len(rings) > 1:
        # crease the lower corner line (where the side meets the floor) so the fitted floor does not sag below it
        n_half = n // 2
        floor = max(1, int(round(n_half / 4.0)))
        i_low = n_half - floor
        crease = bm.edges.layers.float.get("crease_edge") or bm.edges.layers.float.new("crease_edge")
        for r0, r1 in zip(rings[:-1], rings[1:]):
            for j in (i_low, (n - i_low) % n):
                e = bm.edges.get((r0[j], r1[j]))
                if e is not None:
                    e[crease] = 1.0
                    creased += 1
        for ring in (rings[0], rings[-1]):  # and the floor edge of each end
            for j in range(i_low, n - i_low):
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
        view = str(c.get("view", "SIDE")).upper()
        outline = _rm_cutout_polygon(view, c) if view in _RM_VIEWS else []
        if not outline:
            continue
        toward = Vector(_RM_VIEWS[view][1])
        reach = 2.0 * max(ob.dimensions) + 0.5 + max(abs(v) for v in ob.location)
        mid = 0.5 * float(sum((Vector(q).dot(toward) for q in (co.min(axis=0), co.max(axis=0))))) if src is not None else 0.0
        cn = f"CUT_{ob.name}_{i + 1}"
        old = bpy.data.objects.get(cn)
        if old:
            _rm_remove_object(old)
        cut = _rm_prism(cn, outline, view, mid - reach, mid + reach, target_col)
        cut.display_type = 'WIRE'
        cut.hide_render = True
        bmod = ob.modifiers.new(f"KIT_CUT_{i + 1}", 'BOOLEAN')
        bmod.operation = 'DIFFERENCE'
        bmod.object = cut
        bmod.solver = _rm_bool_solver()
        cutters.append(cn)
    quads = sum(1 for p in me.polygons if len(p.vertices) == 4)
    return {
        "object": ob.name, "stations": len(rings), "ring_points": n, "verts": len(me.vertices), "cutters": cutters, "creased_edges": creased,
        "faces": len(me.polygons), "quads_pct": round(100.0 * quads / max(1, len(me.polygons)), 1),
        "modifiers": [m.type for m in ob.modifiers], "fit_error_m": fit_err, "symmetric": bool(sym),
        "branched_sections": branched,
        "note": ("Hide the source blockout before comparing; compare this cage with render_mask_compare."
                 + (f" {branched} of {len(rings)} sections hold more than one outline: the source branches or has gaps "
                    "there, and a loft keeps only the biggest one, so build it in parts." if branched else "")),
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
    """Silhouette IoU of the model against each reference mask, where it sticks out or falls short, which
    see-through gaps are closed, and a diff image."""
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
        add, info = _rm_grow(co, view, info, f, refd.shape[1], refd.shape[0])
        refd = np.pad(refd, ((add[1], add[3]), (add[0], add[2])))
        h, w = refd.shape
        sil = _rm_silhouette(bvh, co, view, w, h, float(info["m_per_px"]), info["anchor_px"], f, info.get("turn_deg", 0.0))
        iou = _rm_iou(refd, sil)
        extra, miss = sil & ~refd, refd & ~sil
        # a closed gap (a filled mug handle) barely moves the IoU, but the eye sees it at once
        closed = [_rm_where(view, gap) for gap in _rm_holes(refd, max(6, int(0.003 * refd.sum())))
                  if float((gap & sil).sum()) > 0.5 * float(gap.sum())]
        rec = {"iou": round(iou, 4), "gate": g.get(view, 0.88), "pass": iou >= g.get(view, 0.88) and not closed,
               "gaps_closed": closed,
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
        shut = {v: r2["gaps_closed"] for v, r2 in out.items() if r2["gaps_closed"]}
        if shut:
            hint = f"open the see-through gaps the reference shows: {shut}. " + (hint if r["iou"] < r["gate"] else "")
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
        try:
            rgb = [_rm_srgb_to_linear(max(0.0, min(1.0, c))) for c in display_rgb(color)]
        except ValueError as exc:
            return {"error": str(exc)}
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
