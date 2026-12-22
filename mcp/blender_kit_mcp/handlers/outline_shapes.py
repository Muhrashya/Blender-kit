"""
Shapes drawn as an outline, for blender-kit v4.4.

  kit_mesh_from_outline   corners in metres or picture pixels -> a plate with frame, raised middle, one or two faces:
                          armour, wings, feathers, blades, emblems, stars, signs, letters, leaves, window frames
"""
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

try:
    import bpy
    import bmesh
    from mathutils import Matrix, Vector
    from mathutils.geometry import delaunay_2d_cdt
except ImportError:
    bpy = None
    bmesh = None
    Matrix = None
    Vector = None
    delaunay_2d_cdt = None

try:
    from .session_store import unknown_word
    from .modeling_subd import _get_or_create_collection, _world_box
    from .reference_match import _RM_VIEWS, _rm_load_meta, _rm_px_to_world, _rm_source_px_to_world
    from .picture_trace import _pt_plate, _pt_select, _pt_snap
except ImportError:
    from session_store import unknown_word
    from modeling_subd import _get_or_create_collection, _world_box
    from reference_match import _RM_VIEWS, _rm_load_meta, _rm_px_to_world, _rm_source_px_to_world
    from picture_trace import _pt_plate, _pt_select, _pt_snap

_OUTLINE_PROFILES = ("flat", "gem", "ridge", "open", "round")


# ---------------------------------------------------------------- flat geometry
def _ol_area(P: Sequence[Sequence[float]]) -> float:
    return 0.5 * sum(P[i][0] * P[(i + 1) % len(P)][1] - P[(i + 1) % len(P)][0] * P[i][1] for i in range(len(P)))


def _ol_cross(P) -> Optional[Tuple[int, int]]:
    """First pair of sides that cut each other (neighbours do not count)."""
    n = len(P)

    def side(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    for i in range(n):
        a, b = P[i], P[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            c, d = P[j], P[(j + 1) % n]
            if side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0:
                return i, j
    return None


def _ol_untie(P):
    """An outline found in a picture can cross itself in a tiny loop at a sharp corner: cut the smaller loop off."""
    P = [tuple(q) for q in P]
    for _ in range(40):
        cut = _ol_cross(P)
        if not cut or len(P) < 5:
            break
        i, j = sorted(cut)
        n = len(P)
        (ax, ay), (bx, by), (cx, cy), (dx, dy) = P[i][:2], P[(i + 1) % n][:2], P[j][:2], P[(j + 1) % n][:2]
        det = (bx - ax) * (dy - cy) - (by - ay) * (dx - cx)
        t = ((cx - ax) * (dy - cy) - (cy - ay) * (dx - cx)) / det if abs(det) > 1e-12 else 0.5
        x = (ax + min(1.0, max(0.0, t)) * (bx - ax), ay + min(1.0, max(0.0, t)) * (by - ay))
        one, two = P[i + 1:j + 1] + [x], P[j + 1:] + P[:i + 1] + [x]
        P = one if abs(_ol_area(one)) > abs(_ol_area(two)) else two
        P = [q for k, q in enumerate(P) if math.dist(q[:2], P[k - 1][:2]) > 1e-9]
    return P


def _ol_inside(P, x: float, y: float) -> bool:
    hit = False
    for i in range(len(P)):
        (x1, y1), (x2, y2) = P[i][:2], P[(i + 1) % len(P)][:2]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            hit = not hit
    return hit


def _ol_inset_once(P, w: float) -> Optional[List[Tuple[float, float]]]:
    """Every side of a counter-clockwise outline moved in by w; sides that shrink to nothing fall together.
    One point per corner, or None when w does not fit."""
    n = len(P)
    lines = []
    for i in range(n):
        ax, ay = P[i][:2]
        bx, by = P[(i + 1) % n][:2]
        ln = math.hypot(bx - ax, by - ay)
        dx, dy = (bx - ax) / ln, (by - ay) / ln
        lines.append((ax - dy * w, ay + dx * w, dx, dy))
    live = list(range(n))

    def meet(i, j, corner):
        ax, ay, dx, dy = lines[i]
        bx, by, ex, ey = lines[j]
        den = dx * ey - dy * ex
        if abs(den) < 1e-6:  # the same direction: the corner simply moves in
            return corner[0] - dy * w, corner[1] + dx * w
        t = ((bx - ax) * ey - (by - ay) * ex) / den
        return ax + dx * t, ay + dy * t

    while True:
        m = len(live)
        if m < 3:
            return None
        pts = [meet(live[k - 1], live[k], P[live[k]]) for k in range(m)]  # where live side k starts
        worst, bad = None, -1e-12
        for k in range(m):
            _, _, dx, dy = lines[live[k]]
            q0, q1 = pts[k], pts[(k + 1) % m]
            run = (q1[0] - q0[0]) * dx + (q1[1] - q0[1]) * dy
            if run < bad:
                worst, bad = k, run
        if worst is None:
            break
        live.pop(worst)
    out, k = [], 0
    for i in range(n):  # corner i lies between side i-1 and side i: it goes where the next live side starts
        while k < m and live[k] < i:
            k += 1
        out.append(pts[k % m])
    return out


def _ol_inset(P, w: float) -> Tuple[List[Tuple[float, float]], float]:
    """The inset outline and the width really used (less than asked when the shape is too narrow)."""
    if w <= 0:
        return [tuple(p[:2]) for p in P], 0.0

    def fits(v):
        Q = _ol_inset_once(P, v)
        if Q is None:
            return None
        slim = [q for i, q in enumerate(Q) if math.dist(q, Q[i - 1]) > 1e-9]
        if len(slim) < 3 or _ol_area(slim) <= 0 or _ol_cross(slim) or not all(_ol_inside(P, *q) for q in slim):
            return None
        return Q

    Q = fits(w)
    if Q is not None:
        return Q, w
    lo, hi, best = 0.0, w, None
    for _ in range(24):
        mid = 0.5 * (lo + hi)
        Q = fits(mid)
        if Q is None:
            hi = mid
        else:
            lo, best = mid, Q
    if best is None:
        return [tuple(p[:2]) for p in P], 0.0
    use = 0.8 * lo  # a little less than the limit, so the middle keeps a face
    return fits(use) or best, use


def _ol_fill(loop, inner, lines) -> Tuple[List[Tuple[float, float]], List[Tuple[int, int, int]], List[List[int]]]:
    """Triangles over an outline with extra points and lines inside. Returns points, triangles, source ids."""
    pts = [Vector(p[:2]) for p in loop] + [Vector(p[:2]) for p in inner]
    n = len(loop)
    size = max(max(p.x for p in pts) - min(p.x for p in pts), max(p.y for p in pts) - min(p.y for p in pts), 1e-9)
    out = delaunay_2d_cdt(pts, lines, [list(range(n))], 1, 1e-6 * size)
    co, faces, ids = out[0], out[2], out[3]
    tris = []
    for f in faces:
        c = sum((co[i] for i in f), Vector((0.0, 0.0))) / len(f)
        if _ol_inside(loop, c.x, c.y):
            tris.append(tuple(f))
    return [tuple(c) for c in co], tris, ids


def _ol_middle(P) -> Tuple[float, float]:
    """Centre of the area; when it lies outside (a crescent), the inside point farthest from the edge."""
    A = _ol_area(P)
    cx = sum((P[i][0] + P[(i + 1) % len(P)][0]) * (P[i][0] * P[(i + 1) % len(P)][1] - P[(i + 1) % len(P)][0] * P[i][1]) for i in range(len(P))) / (6 * A)
    cy = sum((P[i][1] + P[(i + 1) % len(P)][1]) * (P[i][0] * P[(i + 1) % len(P)][1] - P[(i + 1) % len(P)][0] * P[i][1]) for i in range(len(P))) / (6 * A)
    if _ol_inside(P, cx, cy):
        return cx, cy
    xs, ys = [p[0] for p in P], [p[1] for p in P]
    best, far = (cx, cy), -1.0
    for i in range(1, 24):
        for j in range(1, 24):
            x, y = min(xs) + (max(xs) - min(xs)) * i / 24, min(ys) + (max(ys) - min(ys)) * j / 24
            if _ol_inside(P, x, y):
                d = min(_ol_to_side((x, y), P[k], P[(k + 1) % len(P)]) for k in range(len(P)))
                if d > far:
                    best, far = (x, y), d
    return best


def _ol_to_side(p, a, b) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / max(1e-18, dx * dx + dy * dy)))
    return math.dist(p, (a[0] + dx * t, a[1] + dy * t))


def _ol_spine(P, steps: int = 4) -> List[Tuple[float, float]]:
    """A line through the middle of a long shape, from tip to tip: the ridge of a blade or a feather."""
    pair = max(((i, j) for i in range(len(P)) for j in range(i + 1, len(P))), key=lambda t: math.dist(P[t[0]][:2], P[t[1]][:2]))
    a, b = P[pair[0]][:2], P[pair[1]][:2]
    ux, uy = b[0] - a[0], b[1] - a[1]
    out = []
    for k in range(1, steps + 1):
        t = k / (steps + 1)
        ox, oy = a[0] + ux * t, a[1] + uy * t
        cuts = []
        for i in range(len(P)):  # where the cross line at t meets the outline
            (x1, y1), (x2, y2) = P[i][:2], P[(i + 1) % len(P)][:2]
            s1, s2 = (x1 - ox) * ux + (y1 - oy) * uy, (x2 - ox) * ux + (y2 - oy) * uy
            if (s1 > 0) != (s2 > 0):
                q = s1 / (s1 - s2)
                cuts.append((-(x1 + (x2 - x1) * q - ox) * uy + (y1 + (y2 - y1) * q - oy) * ux) / (ux * ux + uy * uy))
        cuts.sort()
        spans = [(cuts[i], cuts[i + 1]) for i in range(0, len(cuts) - 1, 2)]
        if spans:
            m = sum(max(spans, key=lambda s: s[1] - s[0])) / 2
            out.append((ox - uy * m, oy + ux * m))
    return out


def _ol_material(name: str):
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
        if hasattr(mat, "use_nodes") and not mat.use_nodes:
            mat.use_nodes = True
    return mat


def _ol_twin_name(name: str, right_side: bool) -> str:
    for a, b in ((".L", ".R"), (".R", ".L"), ("_L", "_R"), ("_R", "_L")):
        if name.endswith(a):
            return name[:-2] + b
    return name + ("_R" if right_side else "_L")


# ---------------------------------------------------------------- the plate
def kit_mesh_from_outline(
    name: str,
    points: Optional[List[List[float]]] = None,
    points_px: Optional[List[List[float]]] = None,
    asset_name: Optional[str] = None,
    view: str = "FRONT",
    axis_px: Optional[float] = None,
    symmetric: bool = False,
    at: float = 0.0,
    thickness: Optional[float] = None,
    rim: float = 0.0,
    rim_height: Optional[float] = None,
    profile: str = "flat",
    peak: Optional[float] = None,
    ridge: Optional[List[List[float]]] = None,
    bevel: Optional[float] = None,
    both_sides: bool = False,
    wrap_radius: Optional[float] = None,
    mirror: bool = False,
    materials: Any = None,
    collection: Optional[str] = None,
    trace: Any = None,
    onto: Any = None,
    lift: float = 0.002,
    glow: Any = None,
    columns: int = 1,
    spine_px: Optional[List[List[float]]] = None,
    divide: bool = True,
    snap_px: float = 0.0,
    straight: Optional[List[int]] = None,
    tol_px: float = 0.6,
    tilt: Optional[List[float]] = None,
    inside_px: Optional[List[List[float]]] = None,
) -> Dict[str, Any]:
    """A plate from the corners of its outline: frame along the edge, raised middle, one or two faces.

    FRONT corners are [x, z], SIDE [y, z], TOP [x, y], in metres, or points_px in pixels of the picture that
    ref_measure read as asset_name / view. A third number per corner sets it deeper (away from the viewer).
    trace: regions that ref_trace found, one or several; several (or profile "round", or onto) become one body whose
    face is divided and coloured as in the picture."""
    if bpy is None:
        return {"error": "mesh_from_outline needs Blender's Python"}
    view = str(view or "").upper()
    if view not in _RM_VIEWS:
        return unknown_word("view", view, tuple(_RM_VIEWS))
    profile = str(profile or "flat").lower()
    if profile not in _OUTLINE_PROFILES:
        return unknown_word("profile", profile, _OUTLINE_PROFILES)
    if inside_px and not (points or points_px or trace):
        trace = "all"
    if sum(map(bool, (points, points_px, trace))) != 1:
        return {"error": "give points (metres), points_px (picture pixels) or trace (regions of ref_trace), one of them"}
    if tilt:                                                    # leans back without changing what the front shows
        try:
            tilt = [float(tilt[0]), float(tilt[1]) if len(tilt) > 1 else 0.0]
        except (TypeError, ValueError, IndexError):
            return {"error": "tilt: [sideways, upwards], how many metres deeper per metre away from the middle line and per metre above the ground"}
        if onto:
            return {"error": "onto already follows the surface below it: leave out tilt"}
    # a body made of regions, a round body and a sheet that lies onto others have no bevelled edge and no peak
    idle = [k for k, v in (("bevel", bevel), ("peak", peak), ("ridge", ridge), ("rim_height", rim_height), ("axis_px", axis_px)) if v]
    idle = {"not_used": idle} if idle else {}
    snapped: Dict[str, Any] = {}
    if points_px and (snap_px or profile == "round" or onto):
        info = _rm_load_meta(asset_name).get("views", {}).get(view) if asset_name else None
        if not info or "crop_px" not in info:
            return {"error": f"points_px needs a measured picture: call ref_measure(asset_name=..., view=\"{view}\", image_path=...) first "
                             "and pass the same asset_name here"}
        if info["quarter_turns"] or info["flipped"]:
            return {"error": "snap_px and round bodies from points_px work for pictures that were measured upright and not mirrored"}
        ds, (cx, cy) = float(info["downsample"]), info["crop_px"][:2]
        rough = [(float(q[0]) / ds - cx, float(q[1]) / ds - cy) for q in points_px]
        if snap_px:
            fine, weak = _pt_snap({**info, "view": view}, rough, float(snap_px) / ds, straight or [], float(tol_px))
            fine = _ol_untie(fine)
            snapped = {"corners_found": len(fine)}
            if weak:
                snapped["weak_sides"] = weak
                snapped["note"] = f"no clear edge in the picture beside sides {weak}: where another part hides them, name them in straight"
            cut = _ol_cross(fine)
            if cut:
                return {"error": f"the outline found crosses itself near corner {cut[0]} and {cut[1]}: more corners there, or a smaller snap_px"}
        else:
            fine = rough
        if profile == "round" or onto:
            if rim or symmetric or wrap_radius:
                return {"error": "a round body or a plate that lies onto others takes no rim, symmetric or wrap_radius"}
            res = _pt_plate(name, asset_name, view, None, float(at), thickness, profile, bool(both_sides), bool(mirror), onto, float(lift), glow, materials, int(columns), spine_px,
                            _get_or_create_collection(collection).objects.link, lambda ob: _ol_twin_name(name, ob.location.x >= 0), False, fine, None, 0.6, tilt)
            return {**res, **snapped, **(idle if "error" not in res else {})}
        points_px = [[(q[0] + cx) * ds, (q[1] + cy) * ds] for q in fine]
    if trace:
        many = not isinstance(trace, str) and len(trace) > 1 or not str(trace).upper().startswith("P") or profile == "round" or onto or not divide or inside_px
        if many and (profile not in ("flat", "round") or rim or symmetric or wrap_radius):
            return {"error": "several regions make a flat or round body without rim, symmetric or wrap_radius; for those give one region: trace='P5'"}
        if many:
            res = _pt_plate(name, asset_name, view, trace, float(at), thickness, profile, bool(both_sides), bool(mirror), onto, float(lift), glow, materials, int(columns), spine_px,
                            _get_or_create_collection(collection).objects.link, lambda ob: _ol_twin_name(name, ob.location.x >= 0), bool(divide), None, inside_px, float(tol_px), tilt)
            return {**res, **(idle if "error" not in res else {})}
        data, regions, err = _pt_select(asset_name, view, trace)
        if err:
            return err
    if profile == "round":
        return {"error": 'profile "round" needs trace: regions of ref_trace'}
    if profile == "open" and not rim:
        return {"error": 'profile "open" is a frame without a middle: give rim, the width of the frame in metres'}
    _, toward, right, up = _RM_VIEWS[view][:4]
    right, up, toward = Vector(right), Vector(up), Vector(toward)

    def to_plane(rows, what):
        out = []
        for i, p in enumerate(rows):
            if not isinstance(p, (list, tuple)) or len(p) not in (2, 3):
                raise ValueError(f"{what}: corner {i} must be [a, b] or [a, b, depth], got {p!r}")
            a, b = float(p[0]), float(p[1])
            if points_px or (trace and what == "points"):
                w = Vector(_rm_source_px_to_world(view, meta_view, a, b) if points_px else _rm_px_to_world(view, a, b, meta_view["m_per_px"], meta_view["anchor_px"], meta_view.get("turn_deg", 0.0)))
                a, b = w.dot(right) - shift, w.dot(up)
            out.append((a, b, float(p[2]) if len(p) == 3 else 0.0))
        return out

    meta_view, shift = None, 0.0
    if trace:
        meta_view = _rm_load_meta(asset_name)["views"][view]
    if points_px:
        meta_view = _rm_load_meta(asset_name).get("views", {}).get(view) if asset_name else None
        if not meta_view or "crop_px" not in meta_view:
            return {"error": f"points_px needs a measured picture: call ref_measure(asset_name=..., view=\"{view}\", image_path=...) first "
                             "and pass the same asset_name here"}
        if axis_px is not None:
            shift = Vector(_rm_source_px_to_world(view, meta_view, float(axis_px), 0.0)).dot(right)
    try:
        P = to_plane(points_px or points or regions[0]["outline_px"], "points")
        R = to_plane(ridge, "ridge") if ridge else []
    except (ValueError, TypeError) as exc:
        return {"error": str(exc)}

    if tilt:
        P, R = ([(a, b, d + tilt[0] * abs(a) + tilt[1] * b) for a, b, d in rows] for rows in (P, R))   # at = the depth at the middle line: parts with the same tilt lie in one plane
    size0 = max(max(p[k] for p in P) - min(p[k] for p in P) for k in (0, 1)) if P else 0.0
    if size0 <= 0:
        return {"error": "the outline has no size"}
    if (points_px or trace) and meta_view.get("turn_deg"):  # in a turned picture deeper parts lie further to one side: take that out
        lean = math.tan(math.radians(meta_view["turn_deg"]))
        plate = float(thickness) if thickness else 0.12 * abs(_ol_area(P)) * (2 if symmetric else 1) / size0
        front = -sum(toward) * float(at) - (0.0 if both_sides else plate)  # depth of its front face
        P = [(a - (front + d) * lean, b, d) for a, b, d in P]
        R = [(a - (front + d) * lean, b, d) for a, b, d in R]
    if symmetric:  # the +X half, top to bottom; the other half is its mirror
        near = 1e-4 * size0
        half = [(max(0.0, p[0]) if p[0] < near else p[0], p[1], p[2]) for p in P]
        P = half + [(-a, b, d) for a, b, d in reversed(half) if a > near]
        R = R + [(-a, b, d) for a, b, d in reversed(R) if a > near]
    P = [p for i, p in enumerate(P) if math.dist(p[:2], P[i - 1][:2]) > 1e-6 * size0]
    if len(P) < 3:
        return {"error": "an outline needs at least 3 corners"}
    cut = _ol_cross(P)
    if cut:
        return {"error": f"the outline crosses itself: the side after corner {cut[0]} cuts the side after corner {cut[1]}. List the corners once round the shape"}
    if _ol_area(P) < 0:
        P.reverse()
    wide = [max(p[k] for p in P) - min(p[k] for p in P) for k in (0, 1)]
    size = max(wide)
    slim = _ol_area(P) / size  # mean width
    thick = float(thickness) if thickness is not None else 0.12 * slim
    if thick <= 0:
        return {"error": "thickness must be more than 0"}

    mid_a = 0.0 if symmetric else 0.5 * (max(p[0] for p in P) + min(p[0] for p in P))
    if wrap_radius:
        rad = float(wrap_radius)
        reach = max(abs(p[0] - mid_a) for p in P)
        if view == "TOP":
            return {"error": "wrap_radius bends round an upright axis: use view FRONT or SIDE"}
        if rad <= reach:
            return {"error": f"wrap_radius {rad} is smaller than half the width of the outline ({reach:.3f} m)"}
        step, Q = 0.35 * rad, []  # corners every 20 degrees, so the plate follows the curve
        for i, p in enumerate(P):
            q = P[(i + 1) % len(P)]
            Q.append(p)
            k = int(abs(q[0] - p[0]) / step)
            Q += [tuple(p[c] + (q[c] - p[c]) * s / (k + 1) for c in range(3)) for s in range(1, k + 1)]
        P = Q

    base_pts, base_tris, base_ids = _ol_fill(P, [], [])
    deep = any(abs(p[2]) > 1e-9 for p in P)
    corner_depth = [P[ids[0]][2] if ids and ids[0] < len(P) else 0.0 for ids in base_ids]

    def depth(a, b):
        """How much deeper than the plain plane a place of the outline lies."""
        d = 0.0
        if deep:
            best, out = None, 1e9
            for t in base_tris:
                (x1, y1), (x2, y2), (x3, y3) = (base_pts[i] for i in t)
                den = (y2 - y3) * (x1 - x3) + (x3 - x2) * (y1 - y3)
                if abs(den) < 1e-18:
                    continue
                u = ((y2 - y3) * (a - x3) + (x3 - x2) * (b - y3)) / den
                v = ((y3 - y1) * (a - x3) + (x1 - x3) * (b - y3)) / den
                w = 1.0 - u - v
                miss = max(0.0, -min(u, v, w))
                if miss < out:
                    best, out = u * corner_depth[t[0]] + v * corner_depth[t[1]] + w * corner_depth[t[2]], miss
                    if miss == 0.0:
                        break
            d += best or 0.0
        if wrap_radius:
            d += rad - math.sqrt(max(0.0, rad * rad - (a - mid_a) ** 2))
        return d

    # the relief: outlines one inside the other, each at its height over the front plane
    warn = []
    edge = float(bevel) if bevel is not None else min(0.2 * thick, 0.02 * slim)
    if rim:
        asked = float(rim)
        inner, used = _ol_inset(P, asked)
        if used < 0.99 * asked:
            warn.append(f"the shape is too narrow for rim={asked}: {used:.4f} m used")
        if used <= 0:
            return {"error": "the shape is too narrow for a rim"}
        high = float(rim_height) if rim_height is not None else 0.35 * used
        edge = min(edge if bevel is not None else 0.2 * used, 0.45 * used, 0.9 * thick)
        lip = min(0.2 * used, abs(high))
        relief = [(P, -edge), (_ol_inset(P, edge)[0], high), (_ol_inset(P, used - lip)[0], high), (inner, 0.0)]
    else:
        used = 0.0
        relief = [(P, -edge), (_ol_inset(P, edge)[0], 0.0)] if edge > 0 else [(P, 0.0)]
    field = relief[-1][0]

    lift, tops, lines = 0.0, [], []
    if profile in ("gem", "ridge"):
        lift = float(peak) if peak is not None else 0.18 * _ol_area(field) / max(1e-9, max(max(p[k] for p in field) - min(p[k] for p in field) for k in (0, 1)))
        tops = [r[:2] for r in R] or ([_ol_middle(field)] if profile == "gem" else _ol_spine(field))
        outside = [i for i, t in enumerate(tops) if not _ol_inside(field, *t)]
        if outside:
            if ridge:
                warn.append(f"ridge points {outside} lie outside the field and were left out")
            tops = [t for i, t in enumerate(tops) if i not in outside]
        if not tops:
            tops = [_ol_middle(field)]
        n = len(field)
        lines = [(n + i, n + i + 1) for i in range(len(tops) - 1)] if profile == "ridge" else []

    slim_field, ids_field = [], []  # corners that fell together are one corner for the filling
    for i, q in enumerate(field):
        if not slim_field or math.dist(q, slim_field[-1]) > 1e-7 * size:
            slim_field.append(q)
        ids_field.append(len(slim_field) - 1)
    if len(slim_field) > 3 and math.dist(slim_field[0], slim_field[-1]) <= 1e-7 * size:
        last = len(slim_field) - 1
        slim_field.pop()
        ids_field = [0 if k == last else k for k in ids_field]
    lines = [(a - len(field) + len(slim_field), b - len(field) + len(slim_field)) for a, b in lines]

    origin2 = (0.5 * (max(p[0] for p in P) + min(p[0] for p in P)) if not symmetric else 0.0, 0.5 * (max(p[1] for p in P) + min(p[1] for p in P)))
    base = right * origin2[0] + up * origin2[1] + Vector([abs(c) for c in toward]) * float(at)

    def build(obj_name: str, side: float):
        """side -1 mirrors the plate to the other side of X = 0."""
        bm = bmesh.new()

        def vert(a, b, h):
            co = right * (a - origin2[0]) + up * (b - origin2[1]) + toward * (h - depth(a, b))
            return bm.verts.new((co.x * side, co.y, co.z))

        def face(vs, slot):
            keep = [v for i, v in enumerate(vs) if v is not vs[i - 1]]
            if len(keep) < 3 or len(set(keep)) < 3:
                return
            try:
                f = bm.faces.new(keep)
                f.material_index = slot
            except ValueError:
                pass

        def relief_side(front: float, sign: float):
            """One face of the plate; returns its outer loop of points."""
            loops = [[vert(p[0], p[1], sign * (front + h)) for p in loop] for loop, h in relief]
            slots = [1] * (len(relief) - 1) if rim else [0] * (len(relief) - 1)
            for (l0, l1), s in zip(zip(loops, loops[1:]), slots):
                for i in range(len(l0)):
                    j = (i + 1) % len(l0)
                    face([l0[i], l0[j], l1[j], l1[i]], s)
            if profile != "open":
                ring = [None] * len(slim_field)
                for i, k in enumerate(ids_field):
                    ring[k] = ring[k] or loops[-1][i]
                co, tris, ids = _ol_fill(slim_field, tops, lines)
                own = []
                for c, src in zip(co, ids):
                    k = next((s for s in src if s < len(slim_field)), None)
                    own.append(ring[k] if k is not None else vert(c[0], c[1], sign * (front + (lift if src else 0.0))))
                for t in tris:
                    face([own[i] for i in t], 0)
            return loops

        if both_sides:
            a = relief_side(0.5 * thick, 1.0)
            b = relief_side(0.5 * thick, -1.0)
            outer = 1 if rim else 0
            for i in range(len(P)):
                j = (i + 1) % len(P)
                face([b[0][i], b[0][j], a[0][j], a[0][i]], outer)
                if profile == "open":
                    face([a[-1][i], a[-1][j], b[-1][j], b[-1][i]], 1)
        else:
            a = relief_side(thick, 1.0)
            low = [vert(p[0], p[1], 0.0) for p in P]
            outer = 1 if rim else 0
            for i in range(len(P)):
                j = (i + 1) % len(P)
                face([low[i], low[j], a[0][j], a[0][i]], outer)
            if profile == "open":
                hole = [vert(p[0], p[1], 0.0) for p in field]
                for i in range(len(P)):
                    j = (i + 1) % len(P)
                    face([a[-1][i], a[-1][j], hole[j], hole[i]], 1)
                    face([low[j], low[i], hole[i], hole[j]], 1)
            else:
                co, tris, ids = _ol_fill(P, [], [])
                own = [low[src[0]] if src else vert(c[0], c[1], 0.0) for c, src in zip(co, ids)]
                for t in tris:
                    face([own[i] for i in reversed(t)], outer)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6 * size)
        bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-7 * size)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = bpy.data.meshes.new(obj_name)
        bm.to_mesh(me)
        bm.free()
        old = bpy.data.objects.get(obj_name)
        parent, inverse = (old.parent, old.matrix_parent_inverse.copy()) if old else (None, None)
        if old:
            bpy.data.objects.remove(old, do_unlink=True)
        ob = bpy.data.objects.new(obj_name, me)
        _get_or_create_collection(collection).objects.link(ob)
        ob.location = (base.x * side, base.y, base.z)
        if parent is not None:
            ob.parent, ob.matrix_parent_inverse = parent, inverse
        for k, mat in enumerate(slot_names):
            me.materials.append(_ol_material(mat))
        return ob

    if isinstance(materials, str):
        materials = [materials]
    slot_names = [str(m) for m in (materials or [])][: 2 if rim else 1]
    if rim and len(slot_names) == 1:
        slot_names.append(slot_names[0])
    made = [build(name, 1.0)]
    made[0]["kit_form"] = "plate"
    if mirror:
        if symmetric:
            warn.append("symmetric already makes both halves: no twin made")
        elif view == "SIDE":
            made.append(build(_ol_twin_name(name, float(at) >= 0), -1.0))
        else:
            made.append(build(_ol_twin_name(name, origin2[0] >= 0), -1.0))
        made[-1]["kit_form"] = "plate"
    bpy.context.view_layer.update()
    ob = made[0]
    ob.data.calc_loop_triangles()
    res = {
        "object": ob.name, "objects": [o.name for o in made], "corners": len(P), "tris": len(ob.data.loop_triangles), "faces": len(ob.data.polygons),
        "size_m": [round(wide[0], 4), round(wide[1], 4), round(thick + max([h for _, h in relief] + [lift, 0.0]) * (2 if both_sides else 1), 4)],
        "rim_m": round(used, 4) if rim else 0.0, "peak_m": round(lift, 4), "slots": (["field", "frame and sides"] if rim else ["all"]),
        "materials": [m.name for m in ob.data.materials], "bounds_m": _world_box(ob),
    }
    if warn:
        res["warning"] = "; ".join(warn)
    return {**res, **snapped}
