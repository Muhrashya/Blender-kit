"""
Reading shapes and colours straight from a picture, for blender-kit v4.4.

  kit_ref_trace       splits a measured picture into its coloured regions and writes the corners of each one

A region keeps one number (P1, P2 ...); mesh_from_outline(trace=[...]) builds plates from them, so nobody has to read
pixel positions off a picture by eye. For a part of several colours mesh_from_outline(points_px=[...], snap_px=6) takes
rough corners and follows the visible edges between them.
"""
import json
import math
import zlib
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

try:
    import numpy as np
except ImportError:
    np = None
try:
    import bpy
    from mathutils import Vector
except ImportError:
    bpy = None
    Vector = None

try:
    from .session_store import unknown_word
    from .reference_match import _RM_VIEWS, _rm_axes, _rm_box_to_source, _rm_bvh, _rm_load_meta, _rm_polygon_mask, _rm_read_mask, _rm_read_rgba, _rm_ref_dir, _rm_write_png
except ImportError:
    from session_store import unknown_word
    from reference_match import _RM_VIEWS, _rm_axes, _rm_box_to_source, _rm_bvh, _rm_load_meta, _rm_polygon_mask, _rm_read_mask, _rm_read_rgba, _rm_ref_dir, _rm_write_png

_PT_SHADES = ("merge", "keep")


# ---------------------------------------------------------------- colour and picture helpers
def _pt_lab(rgb):
    """Display (sRGB) values -> CIE Lab, where equal distances look equally different."""
    c = np.clip(rgb, 0, 1)
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    xyz = lin @ np.array([[0.4124, 0.2126, 0.0193], [0.3576, 0.7152, 0.1192], [0.1805, 0.0722, 0.9505]], dtype=lin.dtype) / np.array([0.95047, 1.0, 1.08883], dtype=lin.dtype)
    f = np.where(xyz > 0.008856, np.cbrt(np.maximum(xyz, 1e-9)), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], axis=-1)


def _pt_hex(c) -> str:
    return "#" + "".join(f"{int(round(255 * min(1.0, max(0.0, float(v))))):02X}" for v in c[:3])


def _pt_zoom(a, f: int):
    """Enlarge by a whole number with a cubic curve (h, w, c)."""
    if f == 1:
        return a
    for ax in (0, 1):
        n = a.shape[ax]
        x = (np.arange(n * f) + 0.5) / f - 0.5
        i = np.floor(x).astype(int)
        t = (x - i).astype(a.dtype)
        w = [((-0.5 * t + 1.0) * t - 0.5) * t, (1.5 * t - 2.5) * t * t + 1.0, ((-1.5 * t + 2.0) * t + 0.5) * t, (0.5 * t - 0.5) * t * t]
        shape = [1] * a.ndim
        shape[ax] = -1
        a = sum(np.take(a, np.clip(i + k - 1, 0, n - 1), axis=ax) * w[k].reshape(shape) for k in range(4))
    return a


def _pt_calm(rgb, r: int = 2, tol: float = 0.09):
    """Remove noise and picture compression without softening borders between colours."""
    h, w, _ = rgb.shape
    p = np.pad(rgb, ((r, r), (r, r), (0, 0)), mode="edge")
    total, weight = np.zeros_like(rgb), np.zeros((h, w, 1), rgb.dtype)
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            q = p[r + dy:r + dy + h, r + dx:r + dx + w]
            k = np.exp(-((q - rgb) ** 2).sum(axis=2, keepdims=True) / (2 * tol * tol) - (dx * dx + dy * dy) / (2.0 * r * r)).astype(rgb.dtype)
            total += q * k
            weight += k
    return total / weight


def _pt_box(a, r: int):
    """Mean over a square of 2r+1 pixels."""
    if r < 1:
        return a
    for ax in (0, 1):
        n = a.shape[ax]
        pad = [(0, 0)] * a.ndim
        pad[ax] = (r + 1, r)
        c = np.cumsum(np.pad(a, pad, mode="edge"), axis=ax, dtype=np.float64)
        a = ((np.take(c, range(2 * r + 1, 2 * r + 1 + n), axis=ax) - np.take(c, range(0, n), axis=ax)) / (2 * r + 1)).astype(np.float32)
    return a


def _pt_family(a, b) -> bool:
    """Two Lab colours that are the same paint in light and shadow."""
    ca, cb = math.hypot(a[1], a[2]), math.hypot(b[1], b[2])
    if ca < 11 and cb < 11:
        return abs(a[0] - b[0]) < 45
    if ca >= 11 and cb >= 11:
        turn = abs((math.atan2(a[2], a[1]) - math.atan2(b[2], b[1]) + math.pi) % (2 * math.pi) - math.pi)
        return math.degrees(turn) < 14 and abs(a[0] - b[0]) < 45
    return math.dist(a, b) < 9


def _pt_colours(lab, k: int, merge: float):
    """k-means in Lab, then colours closer than merge become one. Returns the centres."""
    rng = np.random.RandomState(7)
    x = lab[rng.choice(len(lab), min(len(lab), 14000), replace=False)].astype(np.float64)
    c = [x[rng.randint(len(x))]]
    d = ((x - c[0]) ** 2).sum(axis=1)
    for _ in range(k - 1):
        if d.max() < 9:
            break
        c.append(x[rng.choice(len(x), p=d / d.sum())])
        d = np.minimum(d, ((x - c[-1]) ** 2).sum(axis=1))
    c = np.array(c)
    for _ in range(25):
        near = ((x[:, None] - c[None]) ** 2).sum(axis=2).argmin(axis=1)
        new = np.array([x[near == i].mean(axis=0) if (near == i).any() else c[i] for i in range(len(c))])
        if np.abs(new - c).max() < 0.05:
            break
        c = new
    size = np.bincount(near, minlength=len(c)).astype(float)
    c, size = [v for v, s in zip(c, size) if s], [s for s in size if s]
    while len(c) > 1:
        pairs = [(math.dist(c[i], c[j]), i, j) for i in range(len(c)) for j in range(i + 1, len(c))]
        dist, i, j = min(pairs)
        if dist >= merge:
            break
        c[i] = (c[i] * size[i] + c[j] * size[j]) / (size[i] + size[j])
        size[i] += size[j]
        del c[j], size[j]
    return np.array(c)


def _pt_rare(lab, centres, least: int, most: int = 8):
    """Colours only a few pixels have (the dark of a face, an eye) drown in the big groups: add them, the largest first."""
    for _ in range(most):
        near = _pt_assign(lab, centres)
        far = lab[((lab - centres[near]) ** 2).sum(axis=1) > 13.0 ** 2]
        if len(far) < least:
            break
        c = _pt_colours(far, 4, 9.0)
        got = _pt_assign(far, c)
        near = ((far - c[got]) ** 2).sum(axis=1) < 11.0 ** 2
        size = np.bincount(got[near], minlength=len(c))
        if size.max() < least:
            break
        centres = np.vstack([centres, c[int(size.argmax())]])
    return centres


def _pt_paints(centres, size) -> List[int]:
    """Which colours are one material in light and shadow: for every colour the number of the biggest one of its paint."""
    paint = list(range(len(centres)))
    order = np.argsort(-np.asarray(size)).tolist()
    for a in order:
        for b in order:
            if a != b and paint[b] == b and paint[a] == a and _pt_family(centres[a], centres[b]):
                paint[b] = a

    def top(i):
        return i if paint[i] == i else top(paint[i])
    return [top(i) for i in range(len(centres))]


def _pt_strong(centres, size):
    """For every colour the full tone of its paint: the haze of a yellow light is yellow, only weaker."""
    paint, out = _pt_paints(centres, size), np.array(centres, dtype=float)
    for p in set(paint):
        mine = [i for i in range(len(centres)) if paint[i] == p]
        big = [i for i in mine if size[i] >= 0.06 * sum(size[j] for j in mine)] or mine
        chroma = lambda i: math.hypot(centres[i][1], centres[i][2])
        best = max(big, key=chroma) if chroma(p) >= 11 else max(big, key=lambda i: size[i])
        out[mine] = centres[best]
    return out


def _pt_assign(lab, centres):
    out = np.empty(len(lab), np.int32)
    for i in range(0, len(lab), 200000):
        out[i:i + 200000] = ((lab[i:i + 200000, None] - centres[None].astype(lab.dtype)) ** 2).sum(axis=2).argmin(axis=1)
    return out


def _pt_air(rgba, mask):
    """Lab colour of the plain background round the subject, or None when there is no plain one."""
    edge = np.zeros_like(mask)
    edge[:3], edge[-3:], edge[:, :3], edge[:, -3:] = True, True, True, True
    px = rgba[(edge | ~mask) & (rgba[..., 3] > 0.5)][:, :3]
    if len(px) < 40:
        return None
    lab = _pt_lab(px.astype(np.float64))
    mid = np.median(lab, axis=0)
    return mid if float(np.percentile(np.abs(lab - mid).max(axis=1), 70)) < 6 else None


def _pt_slope(lab, zoom: int):
    """How fast the colour changes, in Lab units per pixel of the original picture."""
    p = np.pad(lab, ((1, 1), (1, 1), (0, 0)), mode="edge")
    dx, dy = p[1:-1, 2:] - p[1:-1, :-2], p[2:, 1:-1] - p[:-2, 1:-1]
    return np.sqrt((dx * dx + dy * dy).sum(axis=2)) * 0.5 * zoom


def _pt_grow(label, slope, levels):
    """Numbered cores grow over the soft seams between them; they meet where the colour changes fastest."""
    free = label < -1
    for top in levels:
        for _ in range(60):
            open_ = free & (slope <= top)
            if not open_.any():
                break
            p = np.pad(label, 1, constant_values=-9)
            new, hit = label.copy(), np.zeros_like(free)
            for q in (p[1:-1, :-2], p[1:-1, 2:], p[:-2, 1:-1], p[2:, 1:-1]):
                take = open_ & ~hit & (q >= -1)
                new[take] = q[take]
                hit |= take
            if not hit.any():
                break
            label = new
            free &= ~hit
    return label


def _pt_pale_paint(lab, inside, air, slope, fill: bool, least: int):
    """Areas nearly as pale as the background that are paint all the same (a white rocket on a light ground): even, with a
    colour of their own and an edge all round. A real opening shows the background itself; the haze of a glow fades out."""
    ids, n = _pt_patches((inside & (((lab - air) ** 2).sum(axis=2) < 11.0 ** 2)).astype(np.int32))
    size = np.bincount(ids.ravel(), minlength=n)
    first = np.zeros(n, np.int64)
    first[ids.ravel()[::-1]] = np.arange(ids.size)[::-1]
    pale = (((lab - air) ** 2).sum(axis=2) < 11.0 ** 2) & inside
    out = []
    for i in np.flatnonzero((size >= least) & pale.ravel()[first]).tolist():
        here = ids == i
        own = np.median(lab[here], axis=0)
        even = float((((lab[here] - own) ** 2).sum(axis=1) < 2.6 ** 2).mean())
        if not fill and (math.dist(own, air) < 3.0 or even < 0.8):
            continue
        rim = (_pt_box(here.astype(np.float32), 2) > 0) & ~here
        if fill or (rim.any() and np.percentile(slope[rim], 20) >= 12.0):
            out.append((here, own))
    return out


def _pt_details(lab, label, centres, air, reach: int):
    """Things too small to have a flat middle (an eye, a thin line, a rivet) are swallowed when the flat areas grow. Find
    them again: pixels whose colour is clearly another one, and no mixture of the colours that meet around them."""
    own = np.where((label >= 0)[..., None], centres[np.maximum(label, 0)], lab).astype(np.float32)
    ys, xs = np.nonzero(((lab - own) ** 2).sum(axis=2) > 17.0 ** 2)
    if not len(ys):
        return label
    p, a = lab[ys, xs], own[ys, xs]
    d_own = np.sqrt(((p - a) ** 2).sum(axis=1))
    mixed = np.zeros(len(ys), bool)
    for j in range(-1 if air is not None else 0, len(centres)):
        near = _pt_box((label == j).astype(np.float32), reach)[ys, xs] > 0.02
        if not near.any():
            continue
        ab = (np.asarray(air if j < 0 else centres[j], np.float32) - a)
        ll = (ab ** 2).sum(axis=1)
        t = np.clip(((p - a) * ab).sum(axis=1) / np.maximum(ll, 1e-6), 0, 1)
        off = np.sqrt(((p - a - ab * t[:, None]) ** 2).sum(axis=1))
        mixed |= near & (ll > 1.0) & (t < 0.8) & (off < 9.0 + 0.12 * np.sqrt(ll))      # more than 0.8 is the other colour itself
    best = _pt_assign(p, centres)
    d_new = np.sqrt(((p - centres[best]) ** 2).sum(axis=1))
    good = ~mixed & (d_new < 0.62 * d_own)
    out = label.copy()
    out[ys[good], xs[good]] = best[good]
    return out


def _pt_reach(seed, way):
    """All pixels of way that are connected with seed."""
    ids, n = _pt_patches((way | seed).astype(np.int32))
    hit = np.zeros(n, bool)
    hit[np.unique(ids[seed])] = True
    return hit[ids] & way


# ---------------------------------------------------------------- regions
def _pt_patches(lab):
    """Connected areas of one label (4 neighbours): number per pixel, count."""
    h, w = lab.shape
    start = np.ones((h, w), bool)
    start[:, 1:] = lab[:, 1:] != lab[:, :-1]
    run = np.cumsum(start.ravel()).reshape(h, w) - 1
    n = int(run[-1, -1]) + 1
    same = lab[1:] == lab[:-1]
    pairs = np.unique(np.stack([run[:-1][same], run[1:][same]], axis=1), axis=0)
    root = list(range(n))

    def find(i):
        while root[i] != i:
            root[i] = root[root[i]]
            i = root[i]
        return i
    for a, b in pairs.tolist():
        a, b = find(a), find(b)
        if a != b:
            root[max(a, b)] = min(a, b)
    ids = np.array([find(i) for i in range(n)])
    _, ids = np.unique(ids, return_inverse=True)
    return ids[run], int(ids.max()) + 1


def _pt_borders(ids):
    """{(a, b): length of the border between two patches}, a < b."""
    out: Dict[Tuple[int, int], int] = {}
    for p, q in ((ids[:, :-1], ids[:, 1:]), (ids[:-1], ids[1:])):
        d = p != q
        if d.any():
            pair, n = np.unique(np.stack([np.minimum(p[d], q[d]), np.maximum(p[d], q[d])], axis=1), axis=0, return_counts=True)
            for (a, b), k in zip(pair.tolist(), n.tolist()):
                out[(a, b)] = out.get((a, b), 0) + k
    return out


def _pt_absorb(lab, smallest: float, thinnest: float):
    """Specks and hair-thin seams between two colours go to the neighbour they touch most."""
    for _ in range(12):
        ids, n = _pt_patches(lab)
        area = np.bincount(ids.ravel(), minlength=n)
        first = np.zeros(n, np.int64)
        first[ids.ravel()[::-1]] = np.arange(ids.size)[::-1]
        kind = lab.ravel()[first]
        touch: Dict[int, List[Tuple[int, int]]] = {}
        for (a, b), k in _pt_borders(ids).items():
            touch.setdefault(a, []).append((k, b))
            touch.setdefault(b, []).append((k, a))
        round_ = np.array([sum(k for k, _ in touch.get(i, [])) for i in range(n)])
        weak = [i for i in np.argsort(area).tolist() if kind[i] >= 0 and (area[i] < smallest or (round_[i] and 2.0 * area[i] / round_[i] < thinnest)) and touch.get(i)]
        if not weak:
            return lab
        new, moved = kind.copy(), 0
        taken = set()
        for i in weak:
            k, j = max(touch[i], key=lambda q: (kind[q[1]] >= 0, q[0]))   # rather to a colour than to the background
            if j in taken:                                      # its neighbour moves itself in this round
                continue
            if kind[j] < 0 and area[i] >= smallest:             # a thin part that stands alone in the air stays
                continue
            new[i] = kind[j]
            taken.add(i)
            moved += 1
        if not moved:
            return lab
        lab = new[ids]
    return lab


def _pt_soften(lab, n: int, r: int):
    """Every pixel takes the colour that rules around it: smooth borders, no speckles."""
    best, out = np.full(lab.shape, -1.0, np.float32), np.zeros_like(lab)
    for c in range(-1, n):
        m = _pt_box(_pt_box((lab == c).astype(np.float32), r), max(1, r - 1))
        win = m > best
        best[win], out[win] = m[win], c
    return out


def _pt_scissors(slope, pts, reach: float, rim=None):
    """The way between marked points that keeps to visible edges, never further than reach pixels from the straight line.
    rim: the outline of the whole subject; where it runs within reach it wins over the lines inside."""
    import heapq
    h, w = slope.shape
    cost = 1.0 / (0.6 + np.minimum(slope, 40.0))
    if rim is not None:
        cost = np.where(rim, 0.006, cost)
    way: List[Tuple[int, int]] = []
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        a = (min(h - 1, max(0, int(round(y0)))), min(w - 1, max(0, int(round(x0)))))
        b = (min(h - 1, max(0, int(round(y1)))), min(w - 1, max(0, int(round(x1)))))
        dy, dx = b[0] - a[0], b[1] - a[1]
        ln = max(1.0, math.hypot(dy, dx))
        best, came, todo = {a: 0.0}, {}, [(0.0, a)]
        while todo:
            d, c = heapq.heappop(todo)
            if c == b:
                break
            if d > best.get(c, 1e18):
                continue
            for sy, sx in ((0, 1), (1, 0), (0, -1), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                n = (c[0] + sy, c[1] + sx)
                if not (0 <= n[0] < h and 0 <= n[1] < w):
                    continue
                off = abs((n[0] - a[0]) * dx - (n[1] - a[1]) * dy) / ln
                along = ((n[0] - a[0]) * dy + (n[1] - a[1]) * dx) / ln
                if off > reach or along < -reach or along > ln + reach:
                    continue
                e = d + (float(cost[n]) + 0.02 + 0.004 * off) * (1.4142 if sy and sx else 1.0)
                if e < best.get(n, 1e18):
                    best[n], came[n] = e, c
                    heapq.heappush(todo, (e, n))
        step, back = b, [b]
        while step != a and step in came:
            step = came[step]
            back.append(step)
        way += back[::-1] if back[-1] == a else [a, b]
    return way


_PT_SLOPES: Dict[Any, Any] = {}


def _pt_slope_of(info):
    """The edges of a measured picture (kept, because every part of a figure asks for them), their enlargement, the calm
    picture and the outline of the subject."""
    path = Path(info["image"])
    solid = path.parent / f"trace_{str(info.get('view', '')).lower()}_mask.png"
    solid = solid if solid.is_file() else Path(info["mask"])
    key = (str(path), path.stat().st_mtime_ns, solid.stat().st_mtime_ns)
    if key not in _PT_SLOPES:
        rgba = _rm_read_rgba(str(path))
        h, w = rgba.shape[:2]
        zoom = max(1, min(4, int(round(1300.0 / max(h, w)))))
        rgb = rgba[..., :3] * rgba[..., 3:4] + (1 - rgba[..., 3:4])
        calm = _pt_calm(_pt_calm(rgb.astype(np.float32), 2, 0.09), 1, 0.05)
        _PT_SLOPES.clear()
        mask = np.repeat(np.repeat(_rm_read_mask(str(solid)), zoom, axis=0), zoom, axis=1)
        soft = _pt_box(mask.astype(np.float32), zoom)
        rim = np.abs(soft - 0.5) < 0.5 / max(1, zoom)           # a line one or two pixels wide along its outline
        _PT_SLOPES[key] = (_pt_slope(_pt_lab(np.clip(_pt_zoom(calm, zoom), 0, 1)), zoom), zoom, calm, rim)
    return _PT_SLOPES[key]


def _pt_trim(q, knees, reach: int, closed: bool):
    """Take out the small detours to rough corners that lie beside the edge: there and back on nearly the same way."""
    n = len(q)
    keep = np.ones(n, bool)
    most = min(int(2.2 * reach), n // 4 if closed else n - 1)
    for k in knees:
        i, j = np.arange(0, most + 1), np.arange(0, most + 1)
        if not closed:
            i, j = i[i <= k], j[k + j < n]
        a, b = q[(k - i) % n], q[(k + j) % n]
        near = np.argwhere(((a[:, None] - b[None]) ** 2).sum(axis=2) <= 2.3)
        i, j = near[near.sum(axis=1).argmax()]
        if i + j > 2:
            keep[np.arange(k - i + 1, k + j) % n] = False
    return q[keep]


def _pt_snap(info, pts, reach: float, straight: Sequence[int], tol: float):
    """Rough corners round a part -> the exact outline: every side follows the visible edge beside it.
    Sides named in straight (side i runs from corner i to the next) stay as they are, with both their corners: there the
    picture hides the part, or two parts of one colour touch."""
    slope, zoom, _, rim = _pt_slope_of(info)
    h, w = slope.shape
    n = len(pts)
    free = {int(i) % n for i in straight}
    r = max(1, int(round(reach * zoom)))
    R = int(math.ceil(1.42 * r))                                # two sides that are r off put their corner 1.42 r off
    near = np.array([[dy, dx] for dy in range(-R, R + 1) for dx in range(-R, R + 1) if dy * dy + dx * dx <= R * R])
    far = np.hypot(near[:, 0], near[:, 1]) / R
    P = []
    for i, (x, y) in enumerate(pts):
        X, Y = x * zoom, y * zoom
        if i not in free and (i - 1) % n not in free:           # the corner itself moves onto the edge
            q = near + (int(Y), int(X))
            ok = (q[:, 0] >= 0) & (q[:, 0] < h) & (q[:, 1] >= 0) & (q[:, 1] < w)
            if ok.any():
                cy, cx = np.clip(q[:, 0], 0, h - 1), np.clip(q[:, 1], 0, w - 1)
                score = np.where(ok, np.minimum(slope[cy, cx], 30) / 30 + 0.8 * rim[cy, cx] - 0.75 * far, -9)
                q = near[far * R <= max(1.0, 0.75 * zoom)] + q[int(score.argmax())]     # and from there to the middle of the edge
                cy, cx = np.clip(q[:, 0], 0, h - 1), np.clip(q[:, 1], 0, w - 1)
                k = int((slope[cy, cx] * (1.0 + rim[cy, cx])).argmax())
                Y, X = cy[k] + 0.5, cx[k] + 0.5
        P.append((X, Y))
    weak, runs = [], []
    for i in range(n):
        a, b = P[i], P[(i + 1) % n]
        if i in free:
            runs.append((True, [a, b]))
            continue
        way = _pt_scissors(slope, [a, b], r, rim)
        if np.median([max(slope[c], 40.0 * rim[c]) for c in way]) < 4.0:
            weak.append(i)
        runs.append((False, [(c[1] + 0.5, c[0] + 0.5) for c in way]))
    start = next((i for i in range(n) if runs[i][0]), None)
    if start is not None:
        runs = runs[start:] + runs[:start]
    chains, cur, knees = [], [], []
    for fixed, way in runs:
        if fixed:
            if cur:
                chains.append((False, cur, knees))
            chains.append((True, way, []))
            cur, knees = [], []
        elif cur:
            knees = knees + [len(cur) - 1]
            cur = cur + way[1:]
        else:
            cur = list(way)
    if cur:
        chains.append((False, cur, knees))
    out: List[Tuple[float, float]] = []
    whole = len(chains) == 1 and not chains[0][0]
    for fixed, way, knees in chains:
        if fixed:
            out.append(way[0])
            continue
        q = np.array(way, np.float64)
        if whole and math.dist(q[0], q[-1]) < 1e-6:
            q, knees = q[:-1], [0] + knees
        q = _pt_trim(q, knees, R, whole)
        if len(q) > 6:                                          # the way runs along pixels: round its steps off
            f = np.pad(q, ((2, 2), (0, 0)), mode="wrap" if whole else "edge")
            f = (f[:-4] + f[1:-3] * 2 + f[2:-2] * 3 + f[3:-1] * 2 + f[4:]) / 9
            q = f if whole else np.vstack([q[:1], f[1:-1], q[-1:]])
        if whole:                                               # a closed outline starts at its farthest point: surely a corner
            k = int(np.hypot(*(q - q.mean(axis=0)).T).argmax())
            q = np.vstack([q[k:], q[:k + 1]])
        fine = _pt_few(q, whole, tol * zoom, (1.5 + tol) * zoom)
        out += [tuple(c) for c in fine[:-1]]
    out = [(x / zoom, y / zoom) for x, y in out]
    return [q for i, q in enumerate(out) if math.dist(q, out[i - 1]) > 0.2], weak


# ---------------------------------------------------------------- borders shared by neighbours
def _pt_line(p, tol: float):
    """Straight pieces of an open line: indices of the points that stay (Douglas-Peucker)."""
    keep, todo = {0, len(p) - 1}, [(0, len(p) - 1)]
    while todo:
        i, j = todo.pop()
        if j - i < 2:
            continue
        d = p[j] - p[i]
        ln = math.hypot(d[0], d[1])
        m = p[i + 1:j] - p[i]
        q = np.abs(m[:, 0] * d[1] - m[:, 1] * d[0]) / ln if ln > 1e-9 else np.hypot(m[:, 0], m[:, 1])
        k = int(q.argmax())
        if q[k] > tol:
            keep.add(i + 1 + k)
            todo += [(i, i + 1 + k), (i + 1 + k, j)]
    return sorted(keep)


def _pt_sharpen(p, idx, closed: bool, reach: float):
    """Corners where the straight pieces really meet: a line through the points of every piece, then their crossings."""
    fits = []
    for a, b in zip(idx, idx[1:]):
        n = b - a
        cut = max(1, int(round(n * 0.18)))
        q = p[a + cut:b + 1 - cut] if n >= 6 else p[a:b + 1]
        c = q.mean(axis=0)
        if n >= 6:
            _, _, v = np.linalg.svd(q - c, full_matrices=False)
            d = v[0]
        else:
            d = p[b] - p[a]
            d = d / max(math.hypot(d[0], d[1]), 1e-9)
        fits.append((c, d))
    out = [p[i].copy() for i in idx]
    last = len(idx) - 1

    def cross(k, f, g):
        (c0, d0), (c1, d1) = f, g
        det = d0[0] * d1[1] - d0[1] * d1[0]
        if abs(det) < 0.17:                                     # nearly one straight line: only move the point onto it
            t = (out[k] - c0) @ d0
            q = c0 + d0 * t
        else:
            r = c1 - c0
            q = c0 + d0 * ((r[0] * d1[1] - r[1] * d1[0]) / det)
        if math.hypot(*(q - p[idx[k]])) <= reach:
            out[k] = q
    for k in range(1, last):
        cross(k, fits[k - 1], fits[k])
    if closed and len(fits) > 2:
        cross(0, fits[-1], fits[0])
        out[-1] = out[0].copy()
    return np.array(out)


def _pt_corners(q, closed: bool, reach: float):
    """Soft pixels cut every sharp corner off with a tiny slanted side: put the corner back where the two long sides meet."""
    p = [np.asarray(c, np.float64) for c in (q[:-1] if closed else q)]
    i = 0
    while i < len(p) and len(p) > 3:
        n = len(p)
        if closed:
            a, b, c, d = p[(i - 1) % n], p[i], p[(i + 1) % n], p[(i + 2) % n]
        elif 1 <= i <= n - 3:
            a, b, c, d = p[i - 1], p[i], p[i + 1], p[i + 2]
        else:
            i += 1
            continue
        u, m, v = b - a, c - b, d - c
        lu, lm, lv = math.hypot(*u), math.hypot(*m), math.hypot(*v)
        if 1e-9 < lm <= 1.6 * reach and min(lu, lv) > max(1.6 * lm, 0.8 * reach):
            u, v = u / lu, v / lv
            det, t1, t2 = u[0] * v[1] - u[1] * v[0], u[0] * m[1] - u[1] * m[0], m[0] * v[1] - m[1] * v[0]
            if abs(det) > 0.42 and t1 * t2 > 0:                 # both turns the same way, at least 25 degrees together
                r = d - a
                x = a + u * ((r[0] * v[1] - r[1] * v[0]) / det)
                if math.hypot(*(x - (b + c) / 2)) <= 1.25 * reach:
                    p[i] = x
                    del p[(i + 1) % n]
                    i = max(0, i - 1)
                    continue
        i += 1
    return np.array(p + [p[0]] if closed else p)


def _pt_piece(p, a, b, loose=True):
    """The straight line that stands for the points a..b of a border: place, direction, largest distance.
    A bend is shared out evenly to both sides of the line, so one line can stand for a longer piece of it."""
    n = b - a
    chord = p[b] - p[a]
    ln = math.hypot(chord[0], chord[1])
    if n < 4 or not loose:
        d = chord / ln if ln > 1e-9 else np.array([1.0, 0.0])
        m = p[a:b + 1] - p[a]
        return p[a] + chord * 0.5, d, float(np.abs(m[:, 0] * d[1] - m[:, 1] * d[0]).max()) if ln > 1e-9 else float(np.hypot(m[:, 0], m[:, 1]).max())
    cut = min(n // 8, 6)                                        # the ends belong to the corners
    q = p[a + cut:b + 1 - cut]
    c = q.mean(axis=0)
    x = q - c
    ang = 0.5 * math.atan2(2 * float(x[:, 0] @ x[:, 1]), float(x[:, 0] @ x[:, 0] - x[:, 1] @ x[:, 1]))
    d = np.array([math.cos(ang), math.sin(ang)])
    if d @ chord < 0:
        d = -d
    t, s = x @ d, x[:, 1] * d[0] - x[:, 0] * d[1]
    span = float(t.max() - t.min())
    if ln < 0.9 * span:                                         # there and back again: a tip, not a line
        return c, d, 1e9
    u = (t / max(1e-9, 0.5 * span)) ** 2
    u = u - u.mean()
    shift = float(u @ s) / max(1e-9, float(u @ u)) / 6.0
    return c + np.array([-d[1], d[0]]) * shift, d, float(np.abs(s - shift).max())


def _pt_away(p, q):
    """How far the points p lie from the line through the corners q."""
    a, d = q[:-1], q[1:] - q[:-1]
    ll = np.maximum((d ** 2).sum(axis=1), 1e-12)
    best = np.full(len(p), 1e18)
    for k in range(len(a)):
        r = p - a[k]
        t = np.clip((r @ d[k]) / ll[k], 0, 1)
        best = np.minimum(best, ((r - t[:, None] * d[k]) ** 2).sum(axis=1))
    return np.sqrt(best)


def _pt_few(p, closed: bool, tol: float, reach: float):
    """A border with as few corners as the tolerance allows; the corners sit where its straight pieces meet."""
    idx = _pt_line(p, tol)
    if closed and len(idx) < 4:                                 # never less than a triangle
        idx = sorted(set(np.linspace(0, len(p) - 1, 5).astype(int).tolist()))
    old = _pt_corners(_pt_sharpen(p, idx, closed, reach), closed, reach)
    least = 5 if closed else 3
    loose = lambda a, b: closed or (a > 0 and b < len(p) - 1)   # both ends of an open border stay where they are
    e = [None] * len(idx)
    for k in range(1, len(idx) - 1):
        e[k] = _pt_piece(p, idx[k - 1], idx[k + 1], loose(idx[k - 1], idx[k + 1]))[2]
    while len(idx) >= least:
        k = min(range(1, len(idx) - 1), key=lambda i: e[i])
        if e[k] > tol:
            break
        del idx[k], e[k]
        for i in (k - 1, k):
            if 1 <= i < len(idx) - 1:
                e[i] = _pt_piece(p, idx[i - 1], idx[i + 1], loose(idx[i - 1], idx[i + 1]))[2]
    fits = [_pt_piece(p, a, b, loose(a, b)) for a, b in zip(idx, idx[1:])]
    out = [p[i].copy() for i in idx]

    def meet(k, f, g):
        (c0, d0, _), (c1, d1, _) = f, g
        det = d0[0] * d1[1] - d0[1] * d1[0]
        here = p[idx[k]]
        if abs(det) > 0.02:
            r = c1 - c0
            q = c0 + d0 * ((r[0] * d1[1] - r[1] * d1[0]) / det)
            if math.hypot(*(q - here)) <= reach:
                out[k] = q
                return
        if abs(det) < 0.17:
            out[k] = 0.5 * (c0 + d0 * ((here - c0) @ d0) + c1 + d1 * ((here - c1) @ d1))
    for k in range(1, len(idx) - 1):
        meet(k, fits[k - 1], fits[k])
    if closed and len(fits) > 2:
        meet(0, fits[-1], fits[0])
        out[-1] = out[0].copy()
    new = _pt_corners(np.array(out), closed, reach)
    if len(new) < len(old) and _pt_away(p, new).max() <= max(1.35 * tol, _pt_away(p, old).max()):
        return new
    return old


def _pt_arcs(ids, tol: float, reach: float):
    """The borders between patches as a net: arcs from junction to junction, each simplified once, so neighbours share it."""
    g = np.pad(ids, 1, constant_values=-1)
    h, w = g.shape
    edges: Dict[int, List[Tuple[int, int, int]]] = {}
    key = lambda y, x: y * (w + 1) + x

    def add(ys, xs, up):
        for y, x in zip(ys.tolist(), xs.tolist()):
            if up:                                              # between (y, x) and (y, x + 1): a vertical piece, going down
                a, b, left, right = key(y, x + 1), key(y + 1, x + 1), int(g[y, x + 1]), int(g[y, x])
            else:                                               # between (y, x) and (y + 1, x): a horizontal piece, going right
                a, b, left, right = key(y + 1, x), key(y + 1, x + 1), int(g[y, x]), int(g[y + 1, x])
            edges.setdefault(a, []).append((b, left, right))
            edges.setdefault(b, []).append((a, right, left))
    add(*np.nonzero(g[:, 1:] != g[:, :-1]), True)
    add(*np.nonzero(g[1:] != g[:-1]), False)
    knots = {v for v, e in edges.items() if len(e) != 2}
    done, arcs = set(), []

    def walk(a, step):
        chain, (b, left, right) = [a], step
        done.add((a, b))
        done.add((b, a))
        while True:
            chain.append(b)
            if b in knots or b == chain[0]:
                return chain, left, right
            nxt = next((e for e in edges[b] if (b, e[0]) not in done), None)
            if nxt is None:
                return chain, left, right
            done.add((b, nxt[0]))
            done.add((nxt[0], b))
            b = nxt[0]
    for a in sorted(knots):
        for e in edges[a]:
            if (a, e[0]) not in done:
                arcs.append(walk(a, e))
    for a in sorted(edges):
        for e in edges[a]:
            if (a, e[0]) not in done:
                arcs.append(walk(a, e))
    out = []
    for chain, left, right in arcs:
        p = np.array([(v % (w + 1) - 1.0, v // (w + 1) - 1.0) for v in chain])     # x, y in pixels of the picture, corner = whole number
        closed = chain[0] == chain[-1]
        if closed:                                              # start at a real corner: the point furthest from the middle
            q = p[:-1]
            k = int(((q - q.mean(axis=0)) ** 2).sum(axis=1).argmax())
            p = np.vstack([q[k:], q[:k + 1]])
        s = p.copy()
        if len(p) > 4:                                          # the staircase of the pixels becomes a line
            for _ in range(2):
                m = s.copy()
                m[1:-1] = (s[:-2] + 2 * s[1:-1] + s[2:]) / 4
                s = m
        q = _pt_few(s, closed, tol, reach)
        q[0], q[-1] = (q[0], q[0]) if closed else (p[0], p[-1])
        out.append({"start": chain[0] if not closed else ("loop", len(out)), "end": chain[-1] if not closed else ("loop", len(out)), "points": q, "left": left, "right": right})
    return out


def _pt_loops(arcs, n: int):
    """Outlines of every patch from the shared arcs: lists of (n x 2) points, the patch on the left (y down)."""
    by: List[List[Any]] = [[] for _ in range(n)]
    for a in arcs:
        if a["left"] >= 0:
            by[a["left"]].append((a["start"], a["end"], a["points"]))
        if a["right"] >= 0:
            by[a["right"]].append((a["end"], a["start"], a["points"][::-1]))
    out = []
    for mine in by:
        starts: Dict[Any, List[int]] = {}
        for i, (s, _, _) in enumerate(mine):
            starts.setdefault(s, []).append(i)
        used, loops = set(), []
        for i in range(len(mine)):
            if i in used:
                continue
            loop, cur = [], i
            while cur is not None and cur not in used:
                used.add(cur)
                s, e, p = mine[cur]
                loop.append(p[:-1])
                if e == mine[i][0]:
                    break
                ways = [j for j in starts.get(e, []) if j not in used]
                if not ways:
                    break
                if len(ways) > 1:                               # the patch touches itself in a point: take the tightest turn
                    d0 = p[-1] - p[-2]
                    turn = lambda j: (math.atan2(*(mine[j][2][1] - mine[j][2][0])[::-1]) - math.atan2(d0[1], d0[0]) + math.pi) % (2 * math.pi)
                    ways.sort(key=turn, reverse=True)
                cur = ways[0]
            q = np.vstack(loop)
            if len(q) >= 3:
                loops.append(q)
        out.append(loops)
    return out


def _pt_area(p) -> float:
    x, y = p[:, 0], p[:, 1]
    return 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(np.roll(x, -1), y))


# ---------------------------------------------------------------- numbers on the overview picture
_PT_FONT = {"0": ("111", "101", "101", "101", "111"), "1": ("010", "110", "010", "010", "111"), "2": ("111", "001", "111", "100", "111"), "3": ("111", "001", "111", "001", "111"),
            "4": ("101", "101", "111", "001", "001"), "5": ("111", "100", "111", "001", "111"), "6": ("111", "100", "111", "101", "111"), "7": ("111", "001", "010", "010", "010"),
            "8": ("111", "101", "111", "101", "111"), "9": ("111", "101", "111", "001", "111")}


def _pt_number(img, x: int, y: int, text: str, s: int) -> None:
    """A small number, white on black, its middle at x, y."""
    w, h = (4 * len(text) - 1) * s, 5 * s
    x0, y0 = int(x - w / 2), int(y - h / 2)
    H, W = img.shape[:2]
    x0, y0 = max(s, min(W - w - s, x0)), max(s, min(H - h - s, y0))
    img[y0 - s:y0 + h + s, x0 - s:x0 + w + s, :3] = 0.0
    for i, ch in enumerate(text):
        for r, row in enumerate(_PT_FONT[ch]):
            for c, bit in enumerate(row):
                if bit == "1":
                    a, b = y0 + r * s, x0 + (4 * i + c) * s
                    img[a:a + s, b:b + s, :3] = 1.0


def _pt_middle(mask) -> Tuple[int, int]:
    """A point well inside a patch (not simply its centre: that can lie outside a bow)."""
    ys, xs = np.nonzero(mask)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    m = np.pad(mask[y0:y1, x0:x1], 2).astype(np.float32)
    r = max(1, int(min(m.shape) // 8))
    b = _pt_box(_pt_box(m, r), r) * (m > 0)
    y, x = np.unravel_index(int(b.argmax()), b.shape)
    return int(x - 2 + x0), int(y - 2 + y0)


# ---------------------------------------------------------------- tool: trace
def kit_ref_trace(
    asset_name: str,
    view: str = "FRONT",
    colors: int = 0,
    shades: str = "keep",
    detail: float = 3.0,
    tol_px: float = 0.5,
    smallest_px: Optional[float] = None,
    background: bool = False,
    max_parts: int = 20,
    cuts_px: Optional[List[List[List[float]]]] = None,
    snap_px: float = 4.0,
) -> Dict[str, Any]:
    """Split a picture that ref_measure has read into coloured regions with exact corners."""
    if bpy is None or np is None:
        return {"error": "ref_trace needs Blender's Python with numpy"}
    view = str(view or "FRONT").upper()
    if view not in _RM_VIEWS:
        return unknown_word("view", view, _RM_VIEWS)
    if shades not in _PT_SHADES:
        return unknown_word("shades", shades, _PT_SHADES)
    if not 0.2 <= float(detail) <= 5:
        return {"error": "detail must be 0.2-5 (1 = normal, 2 = twice as fine)"}
    meta = _rm_load_meta(asset_name)
    info = meta["views"].get(view)
    if not info:
        return {"error": f"the {view} picture of '{asset_name}' is not measured yet: ref_measure first", "measured": list(meta["views"])}
    rgba = _rm_read_rgba(info["image"])
    mask = _rm_read_mask(info["mask"])
    h, w = mask.shape
    zoom = max(1, min(4, int(round(1300.0 / max(h, w)))))
    rgb = np.clip(_pt_zoom(rgba[..., :3].astype(np.float32), zoom), 0, 1)
    big = _pt_box(np.repeat(np.repeat(mask, zoom, axis=0), zoom, axis=1).astype(np.float32), zoom) >= 0.5 if zoom > 1 else mask
    calm = np.clip(_pt_zoom(_pt_calm(_pt_calm(rgba[..., :3].astype(np.float32), 2, 0.09), 1, 0.05), zoom), 0, 1)
    lab = _pt_lab(calm)
    inside = big if not background else np.ones_like(big)
    air = _pt_air(rgba, mask) if not background else None
    if not inside.any():
        return {"error": "the mask of this view is empty: measure it again"}
    fine = float(detail)
    slope = _pt_slope(lab, zoom)
    if air is not None:                                         # a glow or a shadow round the subject belongs to the air, not to its outline
        inside = inside & ~_pt_reach(~inside, inside & (((lab - air) ** 2).sum(axis=2) < 6.0 ** 2))
    paint_too = _pt_pale_paint(lab, inside, air, slope, info.get("holes_mode") == "fill", max(30, int(0.002 * inside.sum()))) if air is not None else []
    calm_core = inside & (slope < 5.0)
    pool = lab[calm_core] if calm_core.sum() > 500 else lab[inside]
    centres = _pt_colours(pool, int(colors) if colors else 16, 0.01 if colors else (7.0 / fine))
    if not colors:
        some = lab[inside & (slope < 9.0)]
        centres = _pt_rare(some, centres, max(int(10 * zoom * zoom / fine), int(0.0006 * len(some) / fine)))
    if air is not None:
        far = np.array([math.dist(c, air) for c in centres])
        centres = centres[far > 10] if (far > 10).any() else centres
        if paint_too:
            centres = np.vstack([centres] + [own[None] for _, own in paint_too])
    # flat areas get their colour first, the soft seams between two colours are shared out afterwards
    label = np.full(inside.shape, -9, np.int32)
    label[~inside] = -1
    core = inside & (slope < 6.5)
    near = _pt_assign(lab[core], centres if air is None else np.vstack([centres, air]))
    near[near == len(centres)] = -1
    label[core] = near
    for k, (here, _) in enumerate(paint_too):
        label[here] = len(centres) - len(paint_too) + k
    label = _pt_grow(label, slope, (9, 13, 18, 25, 35, 50, 80, 1e9))
    label[label < -1] = -1
    label = _pt_details(lab, label, centres, air, max(1, int(round(2.0 * zoom))))
    if air is not None:                                         # the outline lies where a colour is half way to the background
        strong = _pt_strong(centres, np.bincount(np.maximum(label, 0).ravel(), minlength=len(centres)))
        own = strong[np.maximum(label, 0)].astype(lab.dtype)
        strong_ = np.hypot(own[..., 1], own[..., 2]) > 20
        pale = (label >= 0) & (((lab - air) ** 2).sum(axis=2) * np.where(strong_, 1.0, 2.9) < ((lab - own) ** 2).sum(axis=2))
        haze = pale & strong_                                   # inside, only the glow of a strong colour counts as air, not a highlight on white
        label[_pt_reach(label < 0, pale) | haze] = -1
        gaps = (label < 0) & ~_pt_reach(~inside, label < 0) & inside
    else:
        gaps = np.zeros_like(inside)
    inside = (label >= 0) | gaps
    if gaps.any():                                              # enclosed plain background keeps a number of its own
        centres = np.vstack([centres, air])
        label[gaps] = len(centres) - 1
    paint = _pt_paints(centres, np.bincount(label[inside], minlength=len(centres)))
    if shades == "merge":
        label[inside] = np.array(paint)[label[inside]]
    small = float(smallest_px if smallest_px is not None else max(6.0, 0.00012 * mask.sum())) / fine * zoom * zoom
    label = _pt_absorb(label, small, 1.7 / fine * zoom)
    label = _pt_soften(label, len(centres), max(1, int(round(0.8 * zoom / fine))))
    label = _pt_absorb(label, small, 1.5 / fine * zoom)
    barrier = np.zeros(label.shape, bool)
    fx, fy, ds = info["crop_px"][0], info["crop_px"][1], float(info["downsample"])
    if cuts_px:
        if info["quarter_turns"] or info["flipped"]:
            return {"error": "cuts_px works for pictures that were measured upright and not mirrored"}
        for line in cuts_px:
            try:
                pts = [((float(q[0]) / ds - fx) * zoom, (float(q[1]) / ds - fy) * zoom) for q in line]
            except (TypeError, ValueError, IndexError):
                return {"error": "cuts_px: a list of lines, each [[x, y], [x, y], ...] in pixels of the picture"}
            if len(pts) < 2:
                return {"error": "a cut needs at least two points"}
            for (y, x) in _pt_scissors(slope, pts, max(1.0, float(snap_px)) * zoom):
                barrier[y, x] = True
                barrier[min(y + 1, label.shape[0] - 1), x] = True   # closed for 4 neighbours
        barrier &= label >= 0
    walled = label.copy()
    walled[barrier] = 10 ** 6 + np.arange(int(barrier.sum()))
    ids, n = _pt_patches(walled)
    if barrier.any():                                           # the line itself belongs to the two sides, half and half
        ids = np.where(barrier, -9, ids)
        ids = _pt_grow(ids, np.zeros_like(slope), (1,))
        area = np.bincount(ids.ravel(), minlength=n)
        tiny = area < small                                     # crumbs beside the line go to the neighbour they touch most
        for (a, b), k in sorted(_pt_borders(ids).items(), key=lambda q: q[1]):
            for u, v in ((a, b), (b, a)):
                if tiny[u] and not tiny[v] and label.ravel()[np.flatnonzero(ids.ravel() == v)[0]] >= 0:
                    ids[ids == u] = v
        _, ids = np.unique(ids, return_inverse=True)
        ids = ids.reshape(label.shape)
        n = int(ids.max()) + 1
    arcs = _pt_arcs(ids, max(0.2, float(tol_px)) * zoom, (2.0 + float(tol_px)) * zoom)
    loops = _pt_loops(arcs, n)
    area = np.bincount(ids.ravel(), minlength=n)
    first = np.zeros(n, np.int64)
    first[ids.ravel()[::-1]] = np.arange(ids.size)[::-1]
    kind = label.ravel()[first]
    keep = [i for i in np.argsort(-area).tolist() if area[i] and kind[i] >= 0 and loops[i]]
    names = {i: f"P{k + 1}" for k, i in enumerate(keep)}
    m, anchor, turn = float(info["m_per_px"]), info["anchor_px"], info.get("turn_deg", 0.0)
    flat_rgb, flat_ids = rgb.reshape(-1, 3), ids.ravel()
    sort = np.argsort(flat_ids, kind="stable")
    cuts = np.searchsorted(flat_ids[sort], np.arange(n + 1))
    core = (_pt_box((label >= 0).astype(np.float32), 1) > 0.99).ravel()
    parts = []
    for i in keep:
        px = sort[cuts[i]:cuts[i + 1]]
        inner = px[core[px]]
        col = np.median(flat_rgb[inner if len(inner) > 12 else px], axis=0)
        outer = max(loops[i], key=lambda p: abs(_pt_area(p)))
        holes = [p for p in loops[i] if p is not outer]
        lo, hi = outer.min(axis=0) / zoom, outer.max(axis=0) / zoom
        mid = (px % ids.shape[1]).mean() / zoom, (px // ids.shape[1]).mean() / zoom
        parts.append({"id": names[i], "color": _pt_hex(np.clip(col, 0, 1)), "paint": int(paint[kind[i]]), "area_px": round(float(area[i]) / zoom ** 2, 1),
                      "box_px": [round(float(v), 1) for v in (*lo, *hi)], "mid_px": [round(float(v), 1) for v in mid], "corners": len(outer),
                      **({"see_through": True} if float(gaps.ravel()[px].mean()) > 0.6 else {}),
                      "outline_px": np.round(outer / zoom, 3).tolist(), "holes_px": [np.round(p / zoom, 3).tolist() for p in holes]})
    touch: Dict[str, List[str]] = {}
    for (a, b), k in sorted(_pt_borders(ids).items(), key=lambda q: -q[1]):
        if a in names and b in names:
            touch.setdefault(names[a], []).append(names[b])
            touch.setdefault(names[b], []).append(names[a])
    ax = float(anchor[0])
    for p in parts:
        p["touches"] = touch.get(p["id"], [])[:8]
        lo_x, _, hi_x, _ = p["box_px"]
        p["middle"] = bool(lo_x < ax < hi_x and abs((lo_x + hi_x) / 2 - ax) < 0.12 * (hi_x - lo_x) + 3)
        best = None
        for q in parts:
            if q is not p and q["paint"] == p["paint"] and 0.62 < q["area_px"] / p["area_px"] < 1.6 and abs(q["mid_px"][1] - p["mid_px"][1]) < 0.03 * h + 2:
                d = abs((q["mid_px"][0] + p["mid_px"][0]) / 2 - ax)
                if d < 0.05 * w + 2 and (best is None or d < best[0]):
                    best = (d, q["id"])
        p["twin"] = best[1] if best and not p["middle"] else None
    paints = []
    for k in sorted({p["paint"] for p in parts}, key=lambda k: -sum(p["area_px"] for p in parts if p["paint"] == k)):
        mine = [p for p in parts if p["paint"] == k]
        big_one = max(mine, key=lambda p: p["area_px"])
        paints.append({"paint": f"C{len(paints) + 1}", "color": big_one["color"], "share": round(sum(p["area_px"] for p in mine) / max(1.0, sum(p["area_px"] for p in parts)), 3), "parts": len(mine)})
        for p in mine:
            p["paint_name"] = f"C{len(paints)}"
    for p in parts:
        p["paint"] = p.pop("paint_name")
    rdir = _rm_ref_dir(asset_name)
    path = rdir / f"trace_{view.lower()}.json"
    solid = (label >= 0) & ~gaps                                # the object alone: without glow, haze and the background seen through it
    cover = solid[:h * zoom, :w * zoom].reshape(h, zoom, w, zoom).mean(axis=(1, 3)) >= 0.5
    only = np.zeros((h, w, 4), np.float32)
    only[..., :3], only[..., 3] = cover[..., None], 1.0
    mask_file = _rm_write_png(rdir / f"trace_{view.lower()}_mask.png", only)
    path.write_text(json.dumps({"asset": asset_name, "view": view, "pixels": "of the cut-out picture; in your picture: (x + crop_px[0]) * downsample, (y + crop_px[1]) * downsample",
                                "crop_px": info.get("crop_px", [0, 0]), "downsample": info.get("downsample", 1), "stamp": zlib.crc32(repr([(p["id"], p["outline_px"]) for p in parts]).encode()), "mask": mask_file, "size_px": [w, h], "m_per_px": m, "anchor_px": list(anchor), "turn_deg": turn, "paints": paints, "parts": parts}), encoding="utf-8")
    # overview: flat colours, dark borders, numbers
    pic = np.ones((*ids.shape, 4), np.float32)
    table = np.ones((n, 3), np.float32)
    for i, p in zip(keep, parts):
        table[i] = [int(p["color"][q:q + 2], 16) / 255 for q in (1, 3, 5)]
    pic[..., :3] = table[ids]
    line = np.zeros(ids.shape, bool)
    line[:, 1:] |= ids[:, 1:] != ids[:, :-1]
    line[1:] |= ids[1:] != ids[:-1]
    pic[line, :3] = 0.12
    for i, p in list(zip(keep, parts))[:80]:
        x, y = _pt_middle(ids == i)
        _pt_number(pic, x, y, p["id"][1:], 2 if zoom > 1 or max(h, w) > 900 else 1)
    overview = _rm_write_png(rdir / f"trace_{view.lower()}.png", pic)
    show = [{k: p[k] for k in ("id", "color", "paint", "box_px", "corners", "touches", "see_through") if p.get(k)} | {"box_px": _rm_box_to_source(info, p["box_px"])} | ({"twin": p["twin"]} if p["twin"] else {}) | ({"middle": True} if p["middle"] else {}) for p in parts[:max(1, int(max_parts))]]
    return {"asset": asset_name, "view": view, "parts": len(parts), "corners": sum(p["corners"] for p in parts), "paints": paints, "largest": show, "overview": overview, "file": str(path),
            "next": "look at the overview (the 80 largest regions carry their numbers). Then build the parts: mesh_from_outline(name=..., asset_name=..., points_px=<rough corners>, snap_px=4) "
                    "follows the edges of the picture; trace=\"P5\" or trace=\"C2\" with inside_px=<rough line> takes regions as they are. When all parts stand: material_from_ref paints the "
                    "drawing on them. Fewer, larger regions: shades=\"merge\", detail=1"}


def _pt_load(asset_name: str, view: str) -> Optional[Dict[str, Any]]:
    path = _rm_ref_dir(asset_name) / f"trace_{view.lower()}.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if data.get("mask"):
        data["mask"] = str(path.parent / Path(data["mask"]).name)
    return data


# ---------------------------------------------------------------- plates from traced regions
def _pt_select(asset_name: Optional[str], view: str, trace, inside_px=None) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """The regions with these numbers: P7, a paint (C2) or 'all' (without the see-through ones); with inside_px only
    those that lie mostly inside this rough line, given in pixels of the picture."""
    data = _pt_load(asset_name, view) if asset_name else None
    if data is None:
        return None, [], {"error": f"trace needs a traced picture: ref_measure, then ref_trace(asset_name=..., view=\"{view}\"), and the same asset_name here"}
    table = {p["id"]: p for p in data["parts"]}
    out, wrong = {}, []
    for t in ([trace] if isinstance(trace, str) else list(trace)):
        t = str(t).strip()
        if t.upper() in table:
            out[t.upper()] = table[t.upper()]
        elif t.lower() == "all" or any(t.upper() == c["paint"] for c in data["paints"]):
            for p in data["parts"]:
                if not p.get("see_through") and (t.lower() == "all" or p["paint"] == t.upper()):
                    out[p["id"]] = p
        else:
            wrong.append(t)
    if wrong or not out:
        return data, [], {"error": f"no such region: {wrong or trace}", "regions": [p["id"] for p in data["parts"]][:120], "paints": [c["paint"] for c in data["paints"]]}
    if inside_px:
        info = _rm_load_meta(asset_name)["views"][view]
        ds, (cx, cy) = float(info["downsample"]), info["crop_px"][:2]
        w, h = data["size_px"]
        lasso = _rm_polygon_mask([(float(q[0]) / ds - cx, float(q[1]) / ds - cy) for q in inside_px], h, w)
        share = lasso.cumsum(axis=0).cumsum(axis=1).astype(np.float64)
        share = np.pad(share, ((1, 0), (1, 0)))
        for key, p in list(out.items()):
            x0, y0, x1, y1 = p["box_px"]
            a, b, c, d = max(0, int(x0)), max(0, int(y0)), min(w, int(math.ceil(x1))), min(h, int(math.ceil(y1)))
            box = share[d, c] - share[b, c] - share[d, a] + share[b, a]
            if box <= 0:
                del out[key]
            elif box < 0.98 * (c - a) * (d - b):                # partly inside: count its own pixels
                own = _rm_polygon_mask(p["outline_px"], h, w)
                if (own & lasso).sum() < 0.6 * max(1, own.sum()):
                    del out[key]
        if not out:
            return data, [], {"error": "no traced region lies inside inside_px (corners of a rough line round the part, in pixels of the picture)"}
    return data, list(out.values()), None


def _pt_inside(loops, x: float, y: float) -> bool:
    hit = False
    for p in loops:
        n = len(p)
        for i in range(n):
            (x1, y1), (x2, y2) = p[i], p[(i + 1) % n]
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                hit = not hit
    return hit


def _pt_chain(edges, net) -> List[List[int]]:
    """Directed edges -> closed loops; straight corners in between are left out."""
    after: Dict[int, List[int]] = {}
    for a, b in edges:
        after.setdefault(a, []).append(b)
    out = []
    while after:
        s = next(iter(after))
        lp, cur, was = [], s, None
        while cur in after:
            ways = after[cur]
            if len(ways) > 1 and was is not None:               # the area touches itself in a point: take the tightest turn
                d0 = math.atan2(net[cur][1] - net[was][1], net[cur][0] - net[was][0])
                ways.sort(key=lambda j: (math.atan2(net[j][1] - net[cur][1], net[j][0] - net[cur][0]) - d0 + math.pi) % (2 * math.pi))
            nxt = ways.pop()
            if not ways:
                del after[cur]
            lp.append(cur)
            was, cur = cur, nxt
            if cur == s:
                break
        if len(lp) >= 3:
            slim = []
            for i, v in enumerate(lp):
                p, q, r = net[lp[i - 1]], net[v], net[lp[(i + 1) % len(lp)]]
                ln = math.dist(p, r)
                if ln < 1e-9 or abs((r[0] - p[0]) * (q[1] - p[1]) - (r[1] - p[1]) * (q[0] - p[0])) / ln > 0.12:
                    slim.append(v)
            if len(slim) >= 3:
                out.append(slim)
    return out


def _pt_mesh_net(net, loops, extra):
    """Triangles over an area with holes: corner numbers in, corner numbers out. extra = numbers of points inside it."""
    from mathutils.geometry import delaunay_2d_cdt
    use = sorted({i for lp in loops for i in lp} | set(extra))
    at = {v: k for k, v in enumerate(use)}
    pts = [Vector((float(net[i][0]), float(net[i][1]))) for i in use]
    edges = [(at[a], at[b]) for lp in loops for a, b in zip(lp, lp[1:] + lp[:1]) if a != b]
    co, _, faces, src, _, _ = delaunay_2d_cdt(pts, edges, [], 0, 1e-5)
    area = [[(float(net[i][0]), float(net[i][1])) for i in lp] for lp in loops]
    out = []
    for f in faces:
        c = sum((co[i] for i in f), Vector((0.0, 0.0))) / len(f)
        if not _pt_inside(area, c.x, c.y):
            continue
        tri = []
        for i in f:
            if src[i]:
                tri.append(use[src[i][0]])
            else:                                               # two borders crossed: a new corner
                net.append((co[i].x, co[i].y))
                src[i].append(len(use))
                use.append(len(net) - 1)
                tri.append(len(net) - 1)
        if len(set(tri)) == 3:
            (x0, y0), (x1, y1), (x2, y2) = (net[i][:2] for i in tri)
            if abs((x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0)) > 1e-4:
                out.append(tuple(tri))
    return out


class _PtBody:
    """The round body whose outline is the given area: its middle line and half width along its length."""

    def __init__(self, loops, spine: Optional[Sequence[Sequence[float]]], ratio: Optional[float], thick_px: Optional[float]):
        pts = [q for lp in loops for q in lp]
        x0, x1, y0, y1 = min(q[0] for q in pts), max(q[0] for q in pts), min(q[1] for q in pts), max(q[1] for q in pts)
        step = max(0.25, max(x1 - x0, y1 - y0) / 220.0)
        gx, gy = np.meshgrid(np.arange(x0 + step / 2, x1, step), np.arange(y0 + step / 2, y1, step))
        hit = np.zeros(gx.shape, bool)
        for lp in loops:
            p = np.array(lp)
            q = np.roll(p, -1, axis=0)
            for (ax, ay), (bx, by) in zip(p, q):
                up = (ay > gy) != (by > gy)
                if up.any():
                    hit ^= up & (gx < (bx - ax) * (gy - ay) / ((by - ay) or 1e-12) + ax)
        x, y = gx[hit], gy[hit]
        c = np.array([x.mean(), y.mean()])
        if spine and len(spine) >= 2:
            d = np.array(spine[-1], float) - np.array(spine[0], float)
        else:
            val, vec = np.linalg.eigh(np.cov(np.stack([x, y])))
            d = vec[:, 1] if val[1] > 1.8 * max(val[0], 1e-9) else np.array([0.0, 1.0])   # nearly as wide as long: upright
        self.d = d / max(math.hypot(*d), 1e-9)
        self.n = np.array([-self.d[1], self.d[0]])
        self.c = c
        s, u = (x - c[0]) * self.d[0] + (y - c[1]) * self.d[1], (x - c[0]) * self.n[0] + (y - c[1]) * self.n[1]
        self.s0, self.s1 = float(s.min()), float(s.max())
        k = max(6, min(40, int((self.s1 - self.s0) / (2.5 * step))))
        bins = np.minimum(((s - self.s0) / max(self.s1 - self.s0, 1e-9) * k).astype(int), k - 1)
        lo, hi = np.full(k, np.inf), np.full(k, -np.inf)
        np.minimum.at(lo, bins, u)
        np.maximum.at(hi, bins, u)
        ok = np.isfinite(lo)
        pos = np.arange(k)
        lo, hi = np.interp(pos, pos[ok], lo[ok]), np.interp(pos, pos[ok], hi[ok])
        soft = lambda a: np.convolve(np.pad(a, 1, mode="edge"), [0.25, 0.5, 0.25], mode="valid")
        lo, hi = soft(lo), soft(hi)
        self.pos = self.s0 + (pos + 0.5) / k * (self.s1 - self.s0)
        self.mid, self.half = (lo + hi) / 2, (hi - lo) / 2 + step / 2
        wide = float(self.half.max())
        self.ratio = float(ratio) if ratio else (thick_px / (2 * wide) if thick_px else 1.0)
        self.wide = wide

    def along(self, x, y) -> float:
        return (x - self.c[0]) * self.d[0] + (y - self.c[1]) * self.d[1]

    def bulge(self, x, y) -> float:
        s, u = self.along(x, y), (x - self.c[0]) * self.n[0] + (y - self.c[1]) * self.n[1]
        w, m = float(np.interp(s, self.pos, self.half)), float(np.interp(s, self.pos, self.mid))
        return self.ratio * math.sqrt(max(0.0, w * w - (u - m) ** 2))

    def middle_points(self, columns: int) -> List[Tuple[float, float]]:
        n = max(1, min(6, int(round((self.s1 - self.s0) / (2.2 * self.wide)))))
        out = []
        for i in range(n):
            s = self.s0 + (i + 0.5) / n * (self.s1 - self.s0)
            w, m = float(np.interp(s, self.pos, self.half)), float(np.interp(s, self.pos, self.mid))
            for k in range(columns):
                u = m + (0.0 if columns == 1 else w * 1.1 * ((k + 0.5) / columns - 0.5))
                out.append(tuple(self.c + self.d * s + self.n * u))
        return out


def _pt_paint(asset: str, color: str, glow: bool) -> str:
    name = f"MAT_{asset}_{color[1:]}{'_Glow' if glow else ''}"
    if name in bpy.data.materials:
        return name
    if glow:
        try:
            from .surfaces import kit_material_preset
        except ImportError:
            from surfaces import kit_material_preset
        kit_material_preset(material_name=name, preset="glow", base_color=color)
        return name
    mat = bpy.data.materials.new(name)
    if hasattr(mat, "use_nodes") and not mat.use_nodes:
        mat.use_nodes = True
    rgb = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*lin, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.62
    mat.diffuse_color = (*lin, 1.0)
    return name


def _pt_plate(name: str, asset_name: str, view: str, trace, at: float, thickness: Optional[float], profile: str, both_sides: bool, mirror: bool, onto, lift: float,
              glow, materials, columns: int, spine_px, collection_link, twin_name, divide: bool = True, given=None, inside_px=None, tol: float = 0.6, tilt=None) -> Dict[str, Any]:
    """Several traced regions as one plate: its face is divided exactly as in the picture, every region in its own colour.
    given: an outline in pixels of the cut-out picture instead of traced regions."""
    import bmesh
    info = _rm_load_meta(asset_name)["views"][view]
    if given is not None:
        x, y = [q[0] for q in given], [q[1] for q in given]
        calm = _pt_slope_of(info)[2]
        inside = calm[_rm_polygon_mask(given, *calm.shape[:2])]
        area = 0.5 * abs(sum(x[i - 1] * y[i] - x[i] * y[i - 1] for i in range(len(x))))
        regions = [{"id": "outline", "paint": "C0", "area_px": area, "outline_px": given, "holes_px": [], "color": _pt_hex(np.median(inside, axis=0)) if len(inside) else "#CCCCCC"}]
        if isinstance(materials, (str, list, tuple)):
            materials = {"C0": materials if isinstance(materials, str) else materials[0]} if materials else None
    else:
        data, regions, err = _pt_select(asset_name, view, trace, inside_px)
        if err:
            return err
    m, (ax, ay), turn = float(info["m_per_px"]), info["anchor_px"], math.radians(info.get("turn_deg") or 0.0)
    _, toward, right, up = _RM_VIEWS[view][:4]
    right, up, away = Vector(right), Vector(up), -Vector(toward)
    _, cam_to, cam_right, _ = _rm_axes(view, info.get("turn_deg") or 0.0)
    cam_right, cam_away = Vector(cam_right), -Vector(cam_to)
    warn = []
    # corners once, shared by all regions that meet there
    net: List[Tuple[float, float]] = []
    number: Dict[Tuple[int, int], int] = {}

    def corner(q) -> int:
        key = (int(round(q[0] * 200)), int(round(q[1] * 200)))
        if key not in number:
            number[key] = len(net)
            net.append((float(q[0]), float(q[1])))
        return number[key]

    def ring(p):
        r = [corner(q) for q in p]
        return [v for i, v in enumerate(r) if v != r[i - 1]]
    faces = []
    for p in regions:
        loops = [r for r in [ring(p["outline_px"])] + [ring(h) for h in p["holes_px"]] if len(r) >= 3]
        if loops:
            faces.append({"part": p, "loops": loops, "extra": []})
    if not faces:
        return {"error": "these regions have no area"}
    # the outer border: edges that belong to one region only
    owner: Dict[Tuple[int, int], int] = {}
    for k, f in enumerate(faces):
        for lp in f["loops"]:
            for a, b in zip(lp, lp[1:] + lp[:1]):
                owner[(a, b)] = k
    if not divide:                                              # one face for all: its picture comes from material_from_ref
        rim = _pt_chain([(a, b) for (a, b) in owner if (b, a) not in owner], net)
        slim = []
        for lp in rim:                                          # corners that only divided the colours are not needed any more
            q = np.array([net[i] for i in lp], np.float64)
            k = int(np.hypot(*(q - q.mean(axis=0)).T).argmax())
            idx = _pt_line(np.vstack([q[k:], q[:k + 1]]), max(0.05, float(tol)))[:-1]
            flat = abs(_pt_area(q))
            if len(idx) >= 3 and flat > 1.5 * float(tol) ** 2:
                slim.append([lp[(k + i) % len(lp)] for i in idx])
        rim = slim
        if not rim:
            return {"error": "these regions have no area"}
        lead = max(faces, key=lambda f: f["part"]["area_px"])["part"]
        whole = {"area_px": sum(f["part"]["area_px"] for f in faces)}
        ids_all = [f["part"]["id"] for f in faces]
        faces = [{"part": {**lead, **whole}, "loops": rim, "extra": []}]
        owner = {(a, b): 0 for lp in rim for a, b in zip(lp, lp[1:] + lp[:1])}
    else:
        ids_all = [f["part"]["id"] for f in faces]
    body = None
    if profile == "round":
        border = [[net[i] for i in lp] for lp in _pt_chain([(a, b) for (a, b) in owner if (b, a) not in owner], net)]
        fx, fy, ds = info["crop_px"][0], info["crop_px"][1], float(info["downsample"])
        spine = [(q[0] / ds - fx, q[1] / ds - fy) for q in spine_px] if spine_px else None
        body = _PtBody(border, spine, None, float(thickness) / m if thickness else None)
        for q in body.middle_points(max(1, int(columns))):
            home = next((f for f in faces if _pt_inside([[net[i] for i in lp] for lp in f["loops"]], *q)), None)
            if home and min(math.dist(q, net[i]) for lp in home["loops"] for i in lp) > 0.22 * body.wide:
                home["extra"].append(corner(q))
    bvh = None
    if onto:
        targets = [bpy.data.objects.get(o) for o in ([onto] if isinstance(onto, str) else onto)]
        if any(o is None for o in targets):
            return {"error": f"onto: objects not found in {onto}"}
        bvh, _ = _rm_bvh(targets)
    ground: Dict[int, Optional[Any]] = {}

    def ray(q):
        o = cam_right * ((q[0] - ax) * m) + up * ((ay - q[1]) * m) - cam_away * 1000.0
        hit = bvh.ray_cast(o, cam_away)
        return hit[0] - cam_away * float(lift) if hit and hit[0] is not None else None

    def sag(a, b, c):
        """How far the surface at c leaves the straight line a-b, in metres."""
        if body is not None:
            return m * (body.bulge(*c) - 0.5 * (body.bulge(*a) + body.bulge(*b)))
        if bvh is not None:
            pa, pb, pc = ray(a), ray(b), ray(c)
            if None in (pa, pb, pc):
                return 0.0
            return abs((pc - 0.5 * (pa + pb)).dot(away))
        return 0.0
    if body is not None or bvh is not None:                     # long edges get a corner where the surface bends under them
        limit = 0.16 * body.wide * body.ratio * m if body is not None else 0.004 + 0.02 * m * max(info["size"]) * 0.1
        for _ in range(2):
            split: Dict[Tuple[int, int], int] = {}
            for (a, b) in list(owner):
                key = (min(a, b), max(a, b))
                if key not in split:
                    pa, pb = net[a], net[b]
                    c = ((pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2)
                    split[key] = corner(c) if sag(pa, pb, c) > limit else -1
            if all(v < 0 for v in split.values()):
                break
            owner = {}
            for k, f in enumerate(faces):
                new = []
                for lp in f["loops"]:
                    q = []
                    for a, b in zip(lp, lp[1:] + lp[:1]):
                        q.append(a)
                        c = split[(min(a, b), max(a, b))]
                        if c >= 0:
                            q.append(c)
                    new.append(q)
                    for a, b in zip(q, q[1:] + q[:1]):
                        owner[(a, b)] = k
                f["loops"] = new
    thick = float(thickness) if thickness is not None else (0.0 if bvh is not None else 0.02 * m * max(info["size"]) if body is None else None)

    def spot(i, back: bool):
        """World place of corner i on the front or on the back."""
        x, y = net[i][:2]
        lean = tilt[0] * abs((x - ax) * m / math.cos(turn)) + tilt[1] * (ay - y) * m if tilt else 0.0
        if bvh is not None:
            if i not in ground:
                ground[i] = ray((x, y))
            g = ground[i]
            if g is None:                                       # beside the body: as deep as the nearest corner that lies on it
                near = min((j for j in ground if ground[j] is not None), key=lambda j: math.dist(net[j][:2], (x, y)), default=None)
                deep = ground[near].dot(away) if near is not None else float(at)
                g = right * ((x - ax) * m / math.cos(turn) - deep * math.tan(turn)) + up * ((ay - y) * m) + away * deep
            return g + away * (thick if back else 0.0)
        if body is not None:
            h = body.bulge(x, y) * m
            deep = float(at) + lean + (h if back else -h)
        else:
            deep = float(at) + lean + ((0.5 * thick if both_sides else 0.0) if back else (-0.5 * thick if both_sides else -thick))
        seen = float(at) + lean - (body.bulge(x, y) * m if body is not None else (0.5 * thick if both_sides else thick))   # what the picture shows is the front
        return right * ((x - ax) * m / math.cos(turn) - seen * math.tan(turn)) + up * ((ay - y) * m) + away * deep
    if bvh is not None:                                         # corners on the body first, the others follow them
        for f in faces:
            for i in [v for lp in f["loops"] for v in lp] + f["extra"]:
                ground.setdefault(i, ray(net[i]))
    tris = []
    for k, f in enumerate(faces):
        got = _pt_mesh_net(net, f["loops"], f["extra"])
        for _ in range(4 if body is not None else 0):           # an edge right through the body between two points of its outline
            seen_: Dict[Tuple[int, int], int] = {}              # would press front and back together there: lift it in the middle
            for t in got:
                for a, b in zip(t, t[1:] + t[:1]):
                    seen_[(min(a, b), max(a, b))] = seen_.get((min(a, b), max(a, b)), 0) + 1
            thin = 0.02 * body.wide * body.ratio
            new = []
            for (a, b), n in seen_.items():
                mid_ = ((net[a][0] + net[b][0]) / 2, (net[a][1] + net[b][1]) / 2)
                if n == 2 and body.bulge(*net[a][:2]) < thin and body.bulge(*net[b][:2]) < thin and body.bulge(*mid_) > 3 * thin:
                    new.append(corner(mid_))
            if not new:
                break
            f["extra"] = f["extra"] + new
            got = _pt_mesh_net(net, f["loops"], f["extra"])
        area = 0.0
        for t in got:
            (x0, y0), (x1, y1), (x2, y2) = (net[i][:2] for i in t)
            area += 0.5 * abs((x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0))
        want = f["part"]["area_px"]
        if abs(area - want) > 0.25 * want + 2:
            warn.append(f"{f['part']['id']}: its outline is crumpled ({area:.0f} of {want:.0f} px filled); trace again with a smaller tol_px")
        tris += [(t, k) for t in got]
    # colours: regions of nearly the same colour share one material
    shine = {str(g).upper() for g in ([glow] if isinstance(glow, str) else glow or [])}
    named = {str(k).upper(): v for k, v in (materials or {}).items()} if isinstance(materials, dict) else {}
    palette: List[Tuple[Any, bool, str]] = []
    slots: List[str] = []
    slot_of = []
    for f in sorted(range(len(faces)), key=lambda k: -faces[k]["part"]["area_px"]):
        p = faces[f]["part"]
        lit = p["id"] in shine or p["paint"] in shine
        mat = named.get(p["id"]) or named.get(p["paint"])
        if not mat:
            lab = _pt_lab(np.array([[int(p["color"][q:q + 2], 16) / 255 for q in (1, 3, 5)]]))[0]
            same = next((n for l, g, n in palette if g == lit and math.dist(l, lab) < 5.0), None)
            mat = same or _pt_paint(asset_name, p["color"], lit)
            if not same:
                palette.append((lab, lit, mat))
        elif mat not in bpy.data.materials:
            mat = _pt_paint(asset_name, p["color"], lit) if mat is None else _pt_named(mat, p["color"], lit)
        if mat not in slots:
            slots.append(mat)
        slot_of.append((f, slots.index(mat)))
    slot_of = dict(slot_of)
    closed = thick is None or thick > 0
    border_edges = [(a, b, k) for (a, b), k in owner.items() if (b, a) not in owner]

    def build(obj_name: str, side: float):
        bm = bmesh.new()
        made: Dict[Tuple[int, bool], Any] = {}
        size = m * max(info["size"])

        def vert(i, back):
            if (i, back) not in made:
                co = spot(i, back)
                other = made.get((i, not back))
                q = Vector((co.x * side, co.y, co.z))
                made[(i, back)] = other if other is not None and (other.co - q).length < 1e-5 * size else bm.verts.new(q)
            return made[(i, back)]

        def face(vs, slot):
            if len(set(vs)) < 3:
                return
            try:
                bm.faces.new(vs).material_index = slot
            except ValueError:
                pass
        main = 0
        for t, k in tris:
            face([vert(i, False) for i in t], slot_of[k])
            if closed and (both_sides or profile == "round"):
                face([vert(i, True) for i in reversed(t)], slot_of[k] if both_sides else main)
        if closed:
            for a, b, k in border_edges:
                face([v for i, v in enumerate(q) if v is not q[i - 1]] if (q := [vert(a, False), vert(b, False), vert(b, True), vert(a, True)]) else [], slot_of[k])
            if not both_sides and profile != "round":
                back = _pt_back(net, border_edges)
                for t in back:
                    face([vert(i, True) for i in t], main)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        if not closed:                                          # an open sheet looks at the viewer
            look = sum((f.normal * f.calc_area() for f in bm.faces), Vector())
            if look.dot(away) > 0:
                bmesh.ops.reverse_faces(bm, faces=bm.faces)
        mid = sum((v.co for v in bm.verts), Vector()) / max(1, len(bm.verts))
        for v in bm.verts:
            v.co -= mid
        me = bpy.data.meshes.new(obj_name)
        bm.to_mesh(me)
        bm.free()
        old = bpy.data.objects.get(obj_name)
        if old:
            bpy.data.objects.remove(old, do_unlink=True)
        ob = bpy.data.objects.new(obj_name, me)
        collection_link(ob)
        ob.location = mid
        for s in slots:
            me.materials.append(bpy.data.materials[s])
        ob["kit_form"] = "round" if profile == "round" else "plate"
        return ob
    made = [build(name, 1.0)]
    if mirror:
        made.append(build(twin_name(made[0]), -1.0))
    bpy.context.view_layer.update()
    ob = made[0]
    ob.data.calc_loop_triangles()
    lo, hi = [Vector([f(c[i] for c in ob.bound_box) for i in range(3)]) + ob.location for f in (min, max)]
    for o, side in zip(made if given is None else [], (1, -1)):  # so material_from_ref knows what each part shows
        o["kit_trace"] = json.dumps({"asset": asset_name, "view": view, "stamp": data.get("stamp"), "regions": ids_all, "side": side, "back": "same" if both_sides or profile == "round" else "plain"})
    res = {"object": ob.name, "objects": [o.name for o in made], "regions": ids_all, "tris": len(ob.data.loop_triangles), "materials": slots,
           "bounds_m": {"min": [round(v, 4) for v in lo], "max": [round(v, 4) for v in hi]}, "closed": closed}
    if body is not None:
        res["deepest_m"] = round(2 * body.wide * body.ratio * m, 4)
    if warn:
        res["warning"] = "; ".join(warn[:6])
    return res


def _pt_named(name: str, color: str, glow: bool) -> str:
    """A material with the name the user wants, in the colour of the picture."""
    made = bpy.data.materials[_pt_paint("New", color, glow)]
    copy = made.copy()
    copy.name = name
    return copy.name


def _pt_back(net, border_edges) -> List[Tuple[int, int, int]]:
    """Plain triangles over the whole outline, for the side nobody sees in the picture."""
    after = {a: b for a, b, _ in border_edges}
    loops, left = [], dict(after)
    while left:
        s = next(iter(left))
        lp, cur = [], s
        while cur in left:
            lp.append(cur)
            cur = left.pop(cur)
        if len(lp) >= 3:
            loops.append(lp)
    return _pt_mesh_net(net, loops, []) if loops else []
