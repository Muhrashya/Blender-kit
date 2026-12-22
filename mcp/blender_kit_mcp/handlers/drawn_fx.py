"""
Effects drawn frame by frame, for blender-kit v4.4.

  kit_fx_drawn   fire, smoke and energy in the look of hand-drawn animation: flat shapes, sharp licks, soft light round
                 them, about 12 drawings per second. One object plays its drawings by itself and can be moved, turned, copied.

How a drawing is made: licks (curved paths with a width) are melted together in a distance field, so tips stay sharp and
the gaps between them round; the outline of that field is one flat shape. The same licks, shorter and thinner, give the
hotter layers inside. Every shape is a mesh, so it stays sharp at any size.
"""
import math
import random
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

try:
    import numpy as np
except ImportError:
    np = None
try:
    import bpy
    from mathutils.geometry import tessellate_polygon
except ImportError:
    bpy = None
    tessellate_polygon = None

try:
    from .session_store import display_rgb, unknown_word
except ImportError:
    from session_store import display_rgb, unknown_word

_DX_TAU = 2 * math.pi

# core = hottest, inside; mid; rim = outer edge; each from its foot (0) to its tip (1)
_DX_PALETTES: Dict[str, Dict[str, str]] = {
    "fire": {"core0": "#FFF02E", "core1": "#FFC81E", "mid0": "#FFC21A", "mid1": "#FA7A14", "rim0": "#FF9A12", "rim1": "#EE3A18",
             "glow": "#FF2A22", "smoke": "#93797A", "shade": "#4B3A40", "edge": "#C6ABA6", "deep": "#5A1D22", "spark": "#FFD21E"},
    "hellfire": {"core0": "#FFC83C", "core1": "#FF8A20", "mid0": "#FF7A24", "mid1": "#D8281C", "rim0": "#E8381A", "rim1": "#8E0F20",
                 "glow": "#E0101E", "smoke": "#6E5058", "shade": "#33222A", "edge": "#A07C82", "deep": "#3A0A14", "spark": "#FFA632"},
    "blue": {"core0": "#F4FFFF", "core1": "#A8F0FF", "mid0": "#74E2FF", "mid1": "#3A8CFF", "rim0": "#3FB4FF", "rim1": "#2A4BF0",
             "glow": "#2A5BFF", "smoke": "#74829A", "shade": "#39435A", "edge": "#B4C4DC", "deep": "#14235A", "spark": "#C8F6FF"},
    "green": {"core0": "#F6FFB0", "core1": "#D8FA5A", "mid0": "#B6F02A", "mid1": "#5CCB22", "rim0": "#7BE01E", "rim1": "#1E9A3C",
              "glow": "#3CE04A", "smoke": "#6E8064", "shade": "#36453A", "edge": "#B4C8A4", "deep": "#14401E", "spark": "#E6FF7A"},
    "purple": {"core0": "#FFF0FF", "core1": "#F2B4FF", "mid0": "#DA7CFF", "mid1": "#8E3CF5", "rim0": "#B44CFF", "rim1": "#5A1EC8",
               "glow": "#9A2AFF", "smoke": "#6E6484", "shade": "#38304E", "edge": "#B6A8D2", "deep": "#2A1050", "spark": "#F0B4FF"},
    "gold": {"core0": "#FFFFF0", "core1": "#FFF2A8", "mid0": "#FFE678", "mid1": "#FFC02A", "rim0": "#FFC83C", "rim1": "#E08A14",
             "glow": "#FFB428", "smoke": "#A89C84", "shade": "#5E5344", "edge": "#E0D4B8", "deep": "#6A4410", "spark": "#FFF4B4"},
    "dust": {"core0": "#FFF6E0", "core1": "#F0DDB8", "mid0": "#E6CFA2", "mid1": "#C8A878", "rim0": "#CDAE80", "rim1": "#A48258",
             "glow": "#D8B888", "smoke": "#C4AE8C", "shade": "#7E6A50", "edge": "#EADBBE", "deep": "#5E4A34", "spark": "#F2E2C0"},
}
_DX_COLOUR_WORDS = {"core": ("core0", "core1"), "mid": ("mid0", "mid1"), "rim": ("rim0",), "tip": ("rim1",), "glow": ("glow",),
                    "smoke": ("smoke",), "smoke_dark": ("shade",), "smoke_edge": ("edge",), "dark": ("deep",), "spark": ("spark",)}
_DX_LOOKS = ("cel", "ink", "facet")


# ---------------------------------------------------------------- small helpers
def _dx_smooth(a: float, b: float, x):
    x = np.clip((np.asarray(x, dtype=float) - a) / (b - a), 0, 1)
    return x * x * (3 - 2 * x)


def _dx_ease(x: float, p: float = 2.2) -> float:
    """Quick start, soft end."""
    return 1 - (1 - min(max(x, 0.0), 1.0)) ** p


def _dx_cycle(t: float, shift: float, times: int = 1) -> float:
    return (t * times + shift) % 1


def _dx_fill(loops, c0, c1=None, axis=None, a: float = 1.0, kind: str = "flat") -> Dict[str, Any]:
    """One flat shape: colour c0, running to c1 along axis. kind: flat (each loop by itself), field (loops with holes), ribbon."""
    return {"loops": [p for p in loops if len(p) > 2], "c0": display_rgb(c0), "c1": display_rgb(c1 or c0), "axis": axis, "a": a, "kind": kind}


# ---------------------------------------------------------------- field and outline
class _DxGrid:
    def __init__(self, box: Sequence[float], cell: float):
        self.x0, self.y0 = box[0], box[1]
        self.c = cell
        self.w, self.h = int(round((box[2] - box[0]) / cell)) + 1, int(round((box[3] - box[1]) / cell)) + 1
        x, y = np.meshgrid(self.x0 + np.arange(self.w) * cell, self.y0 + np.arange(self.h) * cell)
        self.X, self.Y = x.astype(np.float32), y.astype(np.float32)


def _dx_noise(seed: int, freq: float, terms: int = 7) -> Callable:
    """A soft vector noise that repeats after t = 1: (x, y, t) -> dx, dy, about -1 to 1."""
    r = random.Random(seed)
    waves = []
    for _ in range(terms):
        a, f = r.uniform(0, _DX_TAU), freq * r.uniform(0.55, 1.45)
        waves.append((math.cos(a) * f, math.sin(a) * f, r.choice((-2, -1, 1, 2)), r.uniform(0, _DX_TAU), r.uniform(0, _DX_TAU)))

    def noise(x, y, t):
        dx = dy = 0.0
        for kx, ky, m, p, q in waves:
            ph = kx * x + ky * y - _DX_TAU * m * t
            dx, dy = dx + np.sin(ph + p), dy + np.sin(ph + q)
        s = 1.6 / terms ** 0.5
        return dx * s, dy * s
    return noise


def _dx_melt(g: _DxGrid, licks, k: float, warp=None):
    """Signed distance to all licks melted together (k = how round the gaps become). A lick = (points, radii)."""
    field = np.full((g.h, g.w), 9.0, np.float32)
    gx, gy = (g.X, g.Y) if warp is None else warp
    for pts, rad in licks:
        if len(pts) < 2 or rad.max() <= 0:
            continue
        m = float(rad.max()) + 2.2 * k + 0.05
        lo, hi = pts.min(axis=0) - m, pts.max(axis=0) + m
        i0, i1 = max(0, int((lo[0] - g.x0) / g.c)), min(g.w, int((hi[0] - g.x0) / g.c) + 2)
        j0, j1 = max(0, int((lo[1] - g.y0) / g.c)), min(g.h, int((hi[1] - g.y0) / g.c) + 2)
        if i0 >= i1 or j0 >= j1:
            continue
        q = np.full((j1 - j0, i1 - i0), 9.0, np.float32)
        for k0 in range(0, len(pts) - 1, 6):                    # piece by piece: an arc fills only a small part of its frame
            part, rp = pts[k0:k0 + 7].astype(np.float32), rad[k0:k0 + 7].astype(np.float32)
            lo, hi = part.min(axis=0) - m, part.max(axis=0) + m
            u0, u1 = max(i0, int((lo[0] - g.x0) / g.c)), min(i1, int((hi[0] - g.x0) / g.c) + 2)
            v0, v1 = max(j0, int((lo[1] - g.y0) / g.c)), min(j1, int((hi[1] - g.y0) / g.c) + 2)
            if u0 >= u1 or v0 >= v1:
                continue
            a, d, ra, rd = part[:-1], part[1:] - part[:-1], rp[:-1], rp[1:] - rp[:-1]
            px, py = gx[v0:v1, u0:u1, None] - a[:, 0], gy[v0:v1, u0:u1, None] - a[:, 1]
            h = np.clip((px * d[:, 0] + py * d[:, 1]) / np.maximum((d * d).sum(axis=1), 1e-9), 0, 1)
            near = (np.sqrt((px - h * d[:, 0]) ** 2 + (py - h * d[:, 1]) ** 2) - (ra + h * rd)).min(axis=2)
            cell = q[v0 - j0:v1 - j0, u0 - i0:u1 - i0]
            np.minimum(cell, near, out=cell)
        old = field[j0:j1, i0:i1]
        e = np.maximum(k - np.abs(old - q), 0) / k
        field[j0:j1, i0:i1] = np.minimum(old, q) - e * e * k * 0.25
    return field


# corners 1 2 4 8 = lower left, lower right, upper right, upper left; sides 0-3 = bottom, right, top, left
_DX_CELL = {1: ((0, 3),), 2: ((1, 0),), 3: ((1, 3),), 4: ((2, 1),), 5: ((2, 3), (0, 1)), 6: ((2, 0),), 7: ((2, 3),),
            8: ((3, 2),), 9: ((0, 2),), 10: ((3, 0), (1, 2)), 11: ((1, 2),), 12: ((3, 1),), 13: ((0, 1),), 14: ((3, 0),)}


def _dx_outline(g: _DxGrid, field, level: float = 0.0, tol: float = 0.0014, smallest: float = 0.00022) -> List[Any]:
    """Closed outlines of field < level, the inside on the left (holes run the other way round)."""
    v = (level - field).astype(np.float64)
    v[0, :] = v[-1, :] = v[:, 0] = v[:, -1] = -1e-6
    s = v > 0
    code = s[:-1, :-1] * 1 + s[:-1, 1:] * 2 + s[1:, 1:] * 4 + s[1:, :-1] * 8
    rows, cols = np.nonzero((code > 0) & (code < 15))
    w = g.w
    after: Dict[int, List[int]] = {}

    def side(j, i, e):
        if e == 0:
            return (j * w + i) * 2
        if e == 2:
            return ((j + 1) * w + i) * 2
        return (j * w + i + (1 if e == 1 else 0)) * 2 + 1

    for j, i, c in zip(rows.tolist(), cols.tolist(), code[rows, cols].tolist()):
        for a, b in _DX_CELL[c]:
            after.setdefault(side(j, i, a), []).append(side(j, i, b))

    def point(e):
        n, up = divmod(e, 2)
        j, i = divmod(n, w)
        v0, v1 = v[j, i], v[j + 1, i] if up else v[j, i + 1]
        h = v0 / (v0 - v1)
        return g.x0 + (i + (0 if up else h)) * g.c, g.y0 + (j + (h if up else 0)) * g.c

    out = []
    while after:
        first = next(iter(after))
        loop, cur = [], first
        while cur in after:
            ways = after[cur]
            nxt = ways.pop()
            if not ways:
                del after[cur]
            loop.append(cur)
            cur = nxt
            if cur == first:
                break
        if len(loop) < 4:
            continue
        p = np.array([point(e) for e in loop])
        if abs(_dx_area(p)) >= smallest:
            out.append(_dx_simplify(p, tol))
    return out


def _dx_area(p) -> float:
    x, y = p[:, 0], p[:, 1]
    return 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(np.roll(x, -1), y))


def _dx_simplify(p, tol: float):
    """Fewer points on a closed outline, nowhere further off than tol."""
    n = len(p)
    if n < 6 or tol <= 0:
        return p
    a = int(np.argmin(p[:, 0]))
    b = int(np.argmax(((p - p[a]) ** 2).sum(axis=1)))
    keep = np.zeros(n, bool)
    keep[a] = keep[b] = True
    twice = np.vstack([p, p])
    todo = [(min(a, b), max(a, b)), (max(a, b), min(a, b) + n)]
    while todo:
        i, j = todo.pop()
        if j - i < 2:
            continue
        s, d = twice[i], twice[j] - twice[i]
        ln = math.hypot(*d)
        m = twice[i + 1:j] - s
        q = np.abs(m[:, 0] * d[1] - m[:, 1] * d[0]) / ln if ln > 1e-12 else np.hypot(m[:, 0], m[:, 1])
        k = int(np.argmax(q))
        if q[k] > tol:
            k += i + 1
            keep[k % n] = True
            todo += [(i, k), (k, j)]
    return p[keep]


# ---------------------------------------------------------------- licks
def _dx_path(base, heading: float, length: float, curl: float = 0.0, wave: float = 0.0, waves: float = 1.2, phase: float = 0.0, t: float = 0.0, n: int = 26):
    """The way a lick takes: starts at base with a heading (radians), curls, and a wave runs along it."""
    s = np.linspace(0, 1, n)
    th = heading + curl * s ** 1.2 + wave * s ** 0.8 * np.sin(_DX_TAU * (waves * s - t) + phase)
    step = length / (n - 1)
    p = np.zeros((n, 2))
    p[1:, 0], p[1:, 1] = np.cumsum(np.cos(th[:-1])) * step, np.cumsum(np.sin(th[:-1])) * step
    return p + np.asarray(base, float)


def _dx_lick(path, s0: float, s1: float, width: float, held: float = 1.0, n: int = 20, belly: float = 0.35):
    """Part s0-s1 of a path as a lick: wide foot and sharp tip while it is held, sharp at both ends once it has let go."""
    s0, s1 = max(0.0, s0), min(1.0, s1)
    if s1 - s0 < 0.02:
        return np.zeros((0, 2)), np.zeros(0)
    q = np.linspace(0, 1, n)
    m = len(path) - 1
    s = (s0 + (s1 - s0) * q) * m
    i = np.minimum(s.astype(int), m - 1)
    f = (s - i)[:, None]
    foot = (1 - q) ** 1.25 * (1 + belly * 4 * q * (1 - q))
    free = np.sin(np.pi * q ** 0.62) ** 1.15
    return path[i] * (1 - f) + path[i + 1] * f, np.maximum(width * (held * foot + (1 - held) * 0.72 * free), 0)


def _dx_flow(path, u: float, w: float, hold: float = 0.52, first: float = 0.30):
    """A lick that grows out of its foot, lets go and burns up at the end of its path; u = 0-1 of its life."""
    s1 = first + (1 - first) * _dx_ease(u / 0.55, 1.7)
    s0 = max(0.0, (u - hold) / (1 - hold)) ** 1.1 * 0.97
    return path, s0, s1, w * (1 - 0.35 * float(_dx_smooth(0.6, 1, u))), 1 - float(_dx_smooth(0, 0.14, s0))


def _dx_ribbon(p, r):
    """Outline of a lick on its own: both sides of its path."""
    d = np.gradient(p, axis=0)
    n = np.stack([-d[:, 1], d[:, 0]], axis=1) / np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-9)[:, None]
    return np.vstack([p - n * r[:, None], (p + n * r[:, None])[::-1]])


def _dx_flame(g, o, licks, bodies, k, axis, pal, t, noise, amp=0.014, clip=None, glow=0.5, reach=0.32, inner=((0.80, 0.60), (0.58, 0.34))):
    """Rim, middle and core of one fire, and the light round it."""
    dx, dy = noise(g.X, g.Y, t)
    warp = (g.X + amp * dx, g.Y + amp * dy)

    def field(long, wide, kk):
        s = []
        for path, s0, s1, w, held in licks:
            if w <= 0:
                continue
            p, r = _dx_lick(path, s0 + (1 - held) * (1 - long) * 0.35 * (s1 - s0), s0 + (s1 - s0) * long, w * wide, held)
            if len(p):                                          # a short lick is also thin, never a ball
                top = (0.13 + 0.10 * held) * np.hypot(*np.diff(p, axis=0).T).sum() * max(wide, 0.5)
                s.append((p, r * min(1, top / max(r.max(), 1e-9))))
        s += [(p, r * (wide * 0.45 + 0.55)) for p, r in bodies]
        return _dx_melt(g, s, kk, warp)

    whole = field(1, 1, k)
    ground = (lambda d: d) if clip is None else (lambda d: np.maximum(d, clip))
    d0 = ground(whole)
    return _dx_layers(g, o, d0, [ground(np.maximum(field(long, wide, k * 0.85), whole + 0.007 * (n + 1))) for n, (long, wide) in enumerate(inner)], axis, pal, glow, reach)


def _dx_layers(g, o, d0, inside, axis, pal, glow, reach):
    out = []
    if glow * o["glow"] > 0:
        out.append(_dx_light(g, d0, pal, reach, glow * o["glow"]))
    if o["ink"]:
        out.append(_dx_fill(_dx_outline(g, d0, o["ink"], o["tol"]), "#1A0F16", kind="field"))
    out.append(_dx_fill(_dx_outline(g, d0, 0, o["tol"]), pal["rim0"], pal["rim1"], axis, kind="field"))
    for d, c in zip(inside, ("mid", "core")):
        out.append(_dx_fill(_dx_outline(g, d, 0, o["tol"]), pal[c + "0"], pal[c + "1"], axis, kind="field"))
    return out


def _dx_box(a, r: int):
    """Mean over 2r+1 cells in both directions; outside counts as empty."""
    for ax in (0, 1):
        c = np.cumsum(np.pad(a, [(r + 1, r) if k == ax else (0, 0) for k in (0, 1)]), axis=ax)
        n = a.shape[ax]
        a = (np.take(c, range(2 * r + 1, 2 * r + 1 + n), axis=ax) - np.take(c, range(0, n), axis=ax)) / (2 * r + 1)
    return a


def _dx_light(g, field, pal, reach, a, step=6) -> Dict[str, Any]:
    """Light round the fire: the fire itself, blurred on a coarse sheet. Fat flames shine further than thin tips."""
    h, w = (g.h + step - 1) // step, (g.w + step - 1) // step
    m = np.zeros((h * step, w * step))
    m[:g.h, :g.w] = field < 0
    c = g.c * step
    pad = int(math.ceil(2.6 * reach / c))
    m = np.pad(m.reshape(h, step, w, step).mean(axis=(1, 3)), pad)
    s = np.zeros_like(m)
    for r, k in ((0.18, 0.60), (0.42, 0.62), (0.85, 0.42)):
        b = m
        for _ in range(3):
            b = _dx_box(b, max(1, int(round(reach * r / c))))
        s += k * b
    return {"sheet": np.clip(a * 1.25 * s ** 0.8, 0, 0.85), "x0": g.x0 + g.c * (step - 1) / 2 - pad * c, "y0": g.y0 + g.c * (step - 1) / 2 - pad * c,
            "cell": c, "c0": display_rgb(pal["glow"]), "loops": []}


# ---------------------------------------------------------------- smoke
def _dx_edge(a, b, h, rho):
    """The point between a (inside the bite) and b (outside) that lies on its circle."""
    lo, hi = 0.0, 1.0
    for _ in range(18):
        m = (lo + hi) / 2
        if math.hypot(*(a + (b - a) * m - h)) > rho:
            hi = m
        else:
            lo = m
    return a + (b - a) * hi


def _dx_cut(p, h, rho: float) -> List[Any]:
    """What is left of a roundish outline after a round bite (centre h, radius rho): crescents."""
    if rho <= 0:
        return [p]
    h = np.asarray(h, float)
    on = np.hypot(*(p - h).T) > rho
    n = len(p)
    if on.all():
        return [p]
    if not on.any():
        return []
    out, run, k = [], [], int(np.argmin(on))
    for j in [(k + q) % n for q in range(n + 1)]:
        if on[j]:
            run.append(j)
            continue
        if len(run) > 1:
            a, b = _dx_edge(p[(run[0] - 1) % n], p[run[0]], h, rho), _dx_edge(p[(run[-1] + 1) % n], p[run[-1]], h, rho)
            t0, t1 = math.atan2(*(b - h)[::-1]), math.atan2(*(a - h)[::-1])
            mid, dt = p[run].mean(axis=0) - h, (t1 - t0) % _DX_TAU
            if math.cos(t0 + dt / 2) * mid[0] + math.sin(t0 + dt / 2) * mid[1] < 0:      # the way back runs on the side of the rest
                dt -= _DX_TAU
            m = max(3, int(abs(dt) / 0.12))
            out.append(np.vstack([a[None], p[run], b[None], np.array([h + rho * np.array([math.cos(t0 + dt * q / m), math.sin(t0 + dt * q / m)]) for q in range(1, m)])]))
        run = []
    return out


def _dx_puff(o, c, r: float, u: float, seed: int, pal, t: float, a: float = 0.58, squash: float = 0.86, away=None) -> List[Dict[str, Any]]:
    """One lobe of smoke: flat fill, two darker steps on the lower side, a light edge. From the middle of its life (u) it is
    eaten up from the side it came from until only a crescent is left."""
    fade = a * o["smoke"] * float(1 - _dx_smooth(0.86, 1.0, u)) * float(_dx_smooth(0, 0.05, u))
    if fade <= 0.01 or r <= 0:
        return []
    rnd = random.Random(seed)
    ang = np.linspace(0, _DX_TAU, o["round"], endpoint=False)
    q = np.ones(len(ang))
    for k in (2, 3, 4):
        q = q + 0.05 / k ** 0.5 * np.sin(k * ang + rnd.uniform(0, _DX_TAU) + _DX_TAU * t * rnd.choice((-1, 1)))
    c = np.asarray(c, float)
    p = np.stack([c[0] + r * q * np.cos(ang), c[1] + r * q * np.sin(ang) * squash], axis=1)
    light = np.array([-0.591, 0.806])
    side = -light if away is None else -np.asarray(away, float) / max(math.hypot(*away), 1e-9)
    e = max(0.0, (u - 0.45) / 0.55)
    rho, hole = (0.0 if e <= 0 else r * (0.35 + 1.95 * e ** 1.1)), c + side * r * 1.36
    out = [_dx_fill(_dx_cut(p, hole, rho), pal["smoke"], a=fade)]
    for off, size, k in ((0.42, 1.02, 0.62), (0.95, 1.36, 0.55)):
        for piece in _dx_cut(p, c + light * r * off, r * size):
            out.append(_dx_fill(_dx_cut(piece, hole, rho), pal["shade"], a=fade * k))
    lit = (((p - c) @ light) / r > 0.15) & (np.hypot(*(p - hole).T) > rho * 1.03)
    if lit.sum() > 4 and not lit.all():
        i = next(q for q in range(len(p)) if lit[q] and not lit[q - 1])
        run = []
        while lit[i] and len(run) < len(p):
            run.append(i)
            i = (i + 1) % len(p)
        if len(run) > 3:
            rim = p[run]
            th = 0.018 * r ** 0.5 / r * np.sin(np.linspace(0, np.pi, len(run)))[:, None]
            out.append(_dx_fill([np.vstack([rim, (rim - (rim - c) * th)[::-1]])], pal["edge"], a=fade * 0.9, kind="ribbon"))
    return out


def _dx_stack(puffs) -> List[Dict[str, Any]]:
    """Old smoke lies behind young smoke."""
    return [s for _, shapes in sorted(puffs, key=lambda q: -q[0]) for s in shapes]


def _dx_sparks(o, rnd, n, c, t, t0, pal, speed=(0.7, 1.5), arc=(-10, 190), fall=0.45, wide=(0.010, 0.022), life=(0.45, 0.8)):
    out = []
    for _ in range(n if o["sparks"] else 0):
        a, v, last, late, w = math.radians(rnd.uniform(*arc)), rnd.uniform(*speed), rnd.uniform(*life), rnd.uniform(0, 0.10), rnd.uniform(*wide)
        u = (t - t0 - late) / last
        if not 0 < u < 1:
            continue
        way = [max(0.0, u - 0.10 * q) for q in np.linspace(0, 1, 9)]
        p = np.array([[c[0] + math.cos(a) * v * _dx_ease(q, 1.8), c[1] + math.sin(a) * v * _dx_ease(q, 1.8) - fall * q * q] for q in way])
        s, r = _dx_lick(p, 0, 1, w * (1 - 0.6 * u), 0, n=12)
        out.append(_dx_fill([_dx_ribbon(s, r)], pal["core0"] if u < 0.5 else pal["mid0"], kind="ribbon"))
    return out


# ---------------------------------------------------------------- the effects: shapes of one drawing, back to front; t = 0-1
def _dx_eruption(g, o, t, pal, seed):
    r = random.Random(seed)
    licks, puffs = [], []
    spec = [(-.98, 50, .30, .050, .3), (-.84, 56, .40, .062, -.2), (-.70, 58, .55, .075, .25), (-.55, 60, .74, .090, -.2), (-.38, 62, 1.00, .110, .18), (-.20, 61, 1.38, .130, -.12),
            (-.03, 60, 1.62, .125, .16), (.14, 66, 1.32, .105, -.22), (.30, 72, 1.18, .085, .25), (.43, 78, .86, .065, -.25), (.53, 64, .50, .050, .2)]
    for i, (x, deg, length, w, curl) in enumerate(spec):
        path = _dx_path((x, -.03), math.radians(deg), length, curl, .50, 1.0, i * 1.7, t)
        licks += [_dx_flow(path, _dx_cycle(t, r.random() * .35 + h * .5 + i * .13, 2), w) for h in range(2)]
    body = (np.array([[-1.06, .012], [-.6, .05], [-.2, .085], [.2, .08], [.5, .03], [.64, .0]]), np.array([.010, .05, .085, .08, .04, .01]))
    for i in range(12):
        u = _dx_cycle(t, i / 12 + r.random() * .04)
        x, y, vx, vy, size, e = r.uniform(-.45, .55), r.uniform(.15, .35), r.uniform(.30, .70), r.uniform(.60, 1.0), r.uniform(.20, .33), _dx_ease(u, 1.8)
        puffs.append((u, _dx_puff(o, (x + vx * e, y + vy * e), size * (.45 + .55 * _dx_ease(u * 1.6)), u, seed * 50 + i, pal, t)))
    return _dx_stack(puffs) + _dx_flame(g, o, licks, [body], .050, ((-.2, .0), (.35, 1.25)), pal, t, _dx_noise(seed, 7.5), clip=-g.Y)


def _dx_campfire(g, o, t, pal, seed):
    r = random.Random(seed)
    licks, puffs = [], []
    for i in range(9):
        k = (i + .5) / 9 * 2 - 1
        path = _dx_path((k * .34, .02), math.radians(90 - k * 20), 1.28 - .72 * abs(k) + r.uniform(-.08, .12), k * .55, .52, 1.1, i * 2.3, t)
        licks += [_dx_flow(path, _dx_cycle(t, r.random() * .3 + h * .5 + i * .19, 2), .125 - .05 * abs(k)) for h in range(2)]
    body = (np.array([[-.42, .03], [-.18, .10], [.18, .10], [.42, .03]]), np.array([.03, .12, .12, .03]))
    for i in range(9):
        u = _dx_cycle(t, i / 9 + r.random() * .04)
        x, vx, size, e = r.uniform(-.14, .14), r.uniform(-.10, .34), r.uniform(.15, .25), _dx_ease(u, 1.5)
        puffs.append((u, _dx_puff(o, (x + vx * e, .72 + .95 * e), size * (.45 + .55 * _dx_ease(u * 1.6)), u, seed * 60 + i, pal, t, a=.50)))
    out = _dx_stack(puffs) + _dx_flame(g, o, licks, [body], .050, ((0, .0), (0, 1.25)), pal, t, _dx_noise(seed, 7), clip=-g.Y)
    for i in range(7 if o["sparks"] else 0):
        u = _dx_cycle(t, i / 7 + .05, 1)
        s, w = _dx_lick(_dx_path((r.uniform(-.25, .25), .3), math.radians(90 + r.uniform(-18, 18)), 1.25, 0, .8, 1.3, i, t), u * .86, u * .86 + .09, .014 * (1 - .5 * u), 0, n=10)
        out.append(_dx_fill([_dx_ribbon(s, w)], pal["spark"], a=1 - float(_dx_smooth(.8, 1, u)), kind="ribbon"))
    return out


def _dx_ring_path(a0, a1, off=0.0, n=44, wob=0.0, ph=0.0, flare=0.0, c=(0, .60), ab=(.86, .50), turn=0.471):
    a = np.linspace(a0, a1, n)
    q = 1 + off + wob * np.sin(3 * a + ph) + flare * np.linspace(0, 1, n) ** 2.2
    x, y = ab[0] * q * np.cos(a), ab[1] * q * np.sin(a)
    return np.stack([c[0] + x * math.cos(turn) - y * math.sin(turn), c[1] + x * math.sin(turn) + y * math.cos(turn)], axis=1), a


def _dx_ring(g, o, t, pal, seed, wisps=False):
    r = random.Random(seed)
    near = math.radians(205)                                    # the side towards the viewer is thicker
    size = lambda a: .50 + .85 * (.5 + .5 * np.cos(a - near)) ** 1.3
    spec = [(0, 150, .0, .062, 0), (75, 120, .03, .042, .10), (130, 150, -.03, .055, 0), (200, 110, .03, .036, .13), (250, 140, .01, .060, 0), (310, 120, -.04, .036, -.09),
            (20, 62, .06, .022, .16), (165, 66, .06, .024, .18), (285, 70, -.05, .018, -.15), (100, 48, .05, .020, .20), (232, 52, .05, .020, .17), (345, 55, .05, .022, .19)]
    if wisps:
        spec = [(0, 170, .0, .038, 0), (60, 140, .03, .028, .07), (120, 170, -.02, .042, 0), (185, 130, .04, .028, .08), (240, 170, .0, .038, 0), (300, 140, -.04, .026, -.07),
                (330, 70, .06, .016, .12), (90, 80, .07, .018, .13), (210, 70, -.06, .013, -.13), (150, 50, .05, .015, .16), (275, 55, .05, .015, .15)]
    strokes, out, axis = [], [], ((-.75, .15), (.85, 1.10))
    for i, (deg, span, off, w, flare) in enumerate(spec):
        h = math.radians(deg) + _DX_TAU * t
        p, _ = _dx_ring_path(h, h - math.radians(span), off, wob=.008, ph=i, flare=flare)
        s, rad = _dx_lick(p, 0, 1, w * 1.45, 0, n=34)
        strokes.append((s, rad * size(np.linspace(h, h - math.radians(span), 34))))
    p, a = _dx_ring_path(0, _DX_TAU, n=120)
    strokes.append((p, .017 * size(a) * (1 + .35 * np.sin(2 * a - _DX_TAU * t * 2))))
    if not wisps:
        puffs = []
        for i in range(11):
            u, right = _dx_cycle(t, i / 11), i % 2
            (x, y), (vx, vy) = ((-.45, .85), (.45, 1.0))[right], ((-.42, .20), (.45, .22))[right]
            jx, jy, rad, e = r.uniform(-.16, .16), r.uniform(-.14, .14), r.uniform(.20, .30), _dx_ease(u, 1.8)
            puffs.append((u, _dx_puff(o, (x + jx + vx * e, y + jy + vy * e), rad * (.5 + .5 * _dx_ease(u * 1.7)), u, seed * 70 + i, pal, t, away=(vx, vy))))
        out += _dx_stack(puffs)
    elif o["smoke"] > 0:                                        # smoke dragged along: half a turn per loop, every wisp has a partner opposite
        w_ = []
        for i, (deg, span, off, w) in enumerate(((0, 95, .20, .070), (55, 70, .30, .045), (110, 100, .16, .060), (150, 60, .36, .030))):
            for q in (0, 180):
                h = math.radians(deg + q) + math.pi * t
                p, _ = _dx_ring_path(h, h - math.radians(span), off, wob=.03, ph=i)
                w_.append(_dx_lick(p, 0, 1, w * 1.4, 0, n=24))
        dx, dy = _dx_noise(seed + 9, 5)(g.X, g.Y, t)
        d = _dx_melt(g, w_, .05, (g.X + .03 * dx, g.Y + .03 * dy))
        out += [_dx_fill(_dx_outline(g, d, 0, o["tol"]), pal["smoke"], a=.50 * o["smoke"], kind="field"), _dx_fill(_dx_outline(g, d, -.028, o["tol"]), pal["edge"], a=.22 * o["smoke"], kind="field")]
    dx, dy = _dx_noise(seed, 8)(g.X, g.Y, t)
    warp = (g.X + .006 * dx, g.Y + .006 * dy)
    d0 = _dx_melt(g, strokes, .022, warp)
    out += _dx_layers(g, o, d0, [np.maximum(_dx_melt(g, [(s, rad * q) for s, rad in strokes], .016, warp), d0 + e) for q, e in ((.62, .006), (.34, .013))], axis, pal, .5, .30)
    for deg, span, off, w in ((40, 42, -.24, .007), (150, 30, -.30, .006), (215, 55, .20, .007), (262, 24, .26, .006), (330, 36, -.20, .006), (100, 40, .21, .007)) if o["sparks"] else ():
        h = math.radians(deg) + _DX_TAU * t
        s, rad = _dx_lick(_dx_ring_path(h, h - math.radians(span), off)[0], 0, 1, w * 1.4, 0, n=18)
        out.append(_dx_fill([_dx_ribbon(s, rad)], pal["spark"], pal["rim1"], axis, kind="ribbon"))
    return out


def _dx_portal(g, o, t, pal, seed):
    return _dx_ring(g, o, t, pal, seed, wisps=True)


def _dx_cooler(pal, t, a=.28, b=.72):
    """Fire loses heat: yellow turns orange, orange turns red."""
    k = float(_dx_smooth(a, b, t))
    mix = lambda x, y: tuple(p * (1 - k) + q * k for p, q in zip(display_rgb(x), display_rgb(y)))
    return dict(pal, rim0=mix(pal["rim0"], pal["rim1"]), mid0=mix(pal["mid0"], pal["mid1"]), core0=mix(pal["core0"], pal["core1"]))


def _dx_explosion(g, o, t, pal, seed):
    c, out, grow = np.array([0, .10]), [], _dx_ease(t / .40, 3)
    r, puffs = random.Random(seed * 1000 + 1), []
    for i in range(17):
        a, t0, turn, size = math.radians(-14 + 208 * (i + .5) / 17 + r.uniform(-5, 5)), .03 + r.uniform(0, .13), r.uniform(-.7, .7), r.uniform(.19, .29)
        q, u = _dx_ease((t - t0) / .60, 2.4), (t - t0) / (1.02 - t0)
        d, lift = (.16 + .80 * q) * (1.0 if i % 2 else .72), .34 * q * max(0, math.sin(a))
        if u > 0:
            puffs.append((i % 2, _dx_puff(o, (math.cos(a) * d * .92, c[1] + .06 + math.sin(a) * d + lift + .06 * u), .09 + size * q, .08 + .92 * u, seed * 90 + i, pal, t, a=.64,
                                          away=(math.cos(a + turn), math.sin(a + turn) + .15))))
    out += _dx_stack(puffs)
    r, petals, dark = random.Random(seed * 1000 + 2), [], []
    for i in range(12):                                         # it opens like a flower: outwards, then up
        a = math.radians(8 + 164 * i / 11 + r.uniform(-5, 5))
        up = math.pi / 2 - a
        length, curl, t0 = (1.12 + .22 * math.cos(up) + r.uniform(-.12, .12)) * (.20 + .80 * grow), up * r.uniform(.75, 1.15), .17 + r.uniform(0, .10)
        s0, w = _dx_ease((t - t0) / .56, 1.35) * .93, .155 * (1 - .30 * grow) * (1 - float(_dx_smooth(.52, .86, t)))
        if w > .004:
            petals.append((_dx_path(c, a - up * .22, length, curl, .26, .9, i * 2.1, t * .7), s0, 1, w, 1 - float(_dx_smooth(0, .12, s0))))
        v = float(_dx_smooth(.15, .36, t)) * (1 - float(_dx_smooth(.55, .84, t)))
        if v > .02 and i < 11:
            dark.append(_dx_ribbon(*_dx_lick(_dx_path(c, a - up * .22 - .13, length * .80 * (.35 + .65 * v), curl, n=24), .03, 1, .125 * v, 1, n=24, belly=1.1)))
    r = random.Random(seed * 1000 + 3)
    for i in range(13):
        a, late, extra, curl = math.radians(-20 + 220 * i / 12 + r.uniform(-5, 5)), r.uniform(0, .06), r.uniform(0, .26), r.uniform(-.6, .6)
        u = (t - .04 - late) / .74
        if 0 < u < 1:
            path = _dx_path(c + [0, -.02], a, (.32 + extra + .22 * max(0, math.sin(a)) ** 3) * (.5 + .5 * _dx_ease(u * 2.5)), curl, .5, phase=i, t=t * 2)
            petals.append((path, max(0, (u - .55) / .45) * .9, 1, .066 * (1 - u * .5), 1 - float(_dx_smooth(.55, .7, u))))
    core = [(np.array([c + [-.04, 0], c + [.04, .01]]), np.ones(2) * (.04 + .24 * _dx_ease(t / .10) * (1 - float(_dx_smooth(.08, .34, t)))))] if t < .36 else []
    if petals:
        fire = _dx_flame(g, o, petals, core, .040, (tuple(c), (c[0], c[1] + 1.35)), _dx_cooler(pal, t), t, _dx_noise(seed, 6.5), amp=.016,
                         glow=.56 * (1 - float(_dx_smooth(.45, .86, t))), reach=.42, inner=((.88, .60), (.70, .34)))
        lit = 1 if fire and "sheet" in fire[0] else 0
        out += fire[:lit] + [_dx_fill([d], pal["deep"], a=.50, kind="ribbon") for d in dark] + fire[lit:]
    if t < .12:                                                 # two or three drawings of pure flash
        r, k, n = random.Random(seed * 1000 + 4), t / .12, 17
        rad = np.array([r.uniform(.8, 1.25) if i % 2 == 0 else r.uniform(.34, .44) for i in range(n * 2)]) * (.42 + .62 * _dx_ease(k, 1.6)) * (1 if k < .7 else .72)
        a = np.linspace(0, _DX_TAU, n * 2, endpoint=False) + .1
        star = np.stack([np.cos(a) * rad, np.sin(a) * rad], axis=1)
        out += [_dx_fill([c + [0, .16] + star * q], col) for q, col in ((1, pal["mid1"]), (.76, pal["core0"]), (.50, "#FFFFE6"))]
    return out + _dx_sparks(o, random.Random(seed * 1000 + 5), 20, c, t, .05, pal)


def _dx_fireball(g, o, t, pal, seed):
    r = random.Random(seed)
    head, back = np.array([-.52, .30]), math.radians(37)
    b, n_ = np.array([math.cos(back), math.sin(back)]), np.array([-math.sin(back), math.cos(back)])
    licks, puffs = [], []
    for i in range(12):
        k = (i + .5) / 12 * 2 - 1
        path = _dx_path(head + n_ * k * .20 - b * .10 * (1 - k * k), back + k * .62, 1.45 - .75 * abs(k) + r.uniform(-.1, .15), -k * .75, .42, 1.15, i * 1.9, t)
        licks += [_dx_flow(path, _dx_cycle(t, r.random() * .3 + h * .5 + i * .17, 2), .125 - .05 * abs(k), first=.35) for h in range(2)]
    for i in range(8):                                          # short licks round the front, swept back by the flight
        k = (i + .5) / 8 * 2 - 1
        a, z, late, length = back + math.pi + k * 1.5, (1 if k > 0 else -1), r.random(), r.uniform(0, .20)
        path = _dx_path(head + np.array([math.cos(a), math.sin(a)]) * .12, a + .25 * z, .36 + length, 1.9 * z * (1.1 - abs(k) * .5), .25, phase=i * 2.7, t=t, n=22)
        licks.append(_dx_flow(path, _dx_cycle(t, late + i * .29, 2), .050, first=.25))
    body = (np.array([head + [-.02, -.02], head + [.06, .05], head + [.22, .17]]), np.array([.165, .180, .11]))
    for i in range(11):
        u = _dx_cycle(t, i / 11 + r.random() * .03)
        j, size, e = r.uniform(-.24, .24), r.uniform(.18, .28), _dx_ease(u, 1.5)
        puffs.append((u, _dx_puff(o, head + b * (.45 + 1.0 * e) + n_ * j * (1 + e), size * (.5 + .5 * _dx_ease(u * 1.6)), u, seed * 30 + i, pal, t, away=b)))
    out = _dx_stack(puffs) + _dx_flame(g, o, licks, [body], .050, (tuple(head), tuple(head + [1.15, .87])), pal, t, _dx_noise(seed, 7))
    for i in range(9 if o["sparks"] else 0):
        u, k = _dx_cycle(t, i / 9, 2), r.uniform(-1, 1)
        s, w = _dx_lick(_dx_path(head + n_ * k * .26, back + k * .9, 1.1, -k * .9, .5, phase=i, t=t), u * .85, u * .85 + .12, .016, 0, n=10)
        out.append(_dx_fill([_dx_ribbon(s, w)], pal["spark"], a=1 - float(_dx_smooth(.8, 1, u)), kind="ribbon"))
    return out


def _dx_dash(g, o, t, pal, seed):
    r = random.Random(seed)
    licks, puffs = [], []
    spec = [(-1.05, 9, .60, .040, .15), (-.92, 16, .75, .055, .2), (-.75, 20, .95, .075, .2), (-.55, 26, 1.08, .095, .22), (-.32, 30, 1.12, .110, .25), (-.10, 36, 1.05, .110, .3),
            (.10, 40, .90, .095, .35), (.28, 34, .72, .080, .4), (.42, 22, .50, .060, .5), (-.40, 14, .80, .060, -.2), (.05, 10, .70, .055, -.25)]
    for i, (x, deg, length, w, curl) in enumerate(spec):
        path = _dx_path((x, .02), math.radians(deg), length, curl, .42, 1.0, i * 2.3, t)
        licks += [_dx_flow(path, _dx_cycle(t, r.random() * .3 + h * .5 + i * .19, 2), w) for h in range(2)]
    body = (np.array([[-1.16, .004], [-.80, .03], [-.40, .065], [.0, .085], [.35, .07], [.62, .02]]), np.array([.003, .030, .062, .085, .070, .012]))
    for i in range(11):
        u = _dx_cycle(t, i / 11 + r.random() * .03)
        x, y, vx, vy, size, e = r.uniform(-.15, .45), r.uniform(.10, .26), r.uniform(.35, .70), r.uniform(.18, .62), r.uniform(.18, .30), _dx_ease(u, 1.7)
        puffs.append((u, _dx_puff(o, (x + vx * e, y + vy * e), size * (.45 + .55 * _dx_ease(u * 1.6)), u, seed * 40 + i, pal, t, squash=.74)))
    # its underside is a row of cusps that lag behind
    under = .012 + .085 * (1 - np.abs(np.sin(g.X * 3.9 + 1.1 - math.pi * t))) ** 1.8 * np.clip(g.X + 1.05, 0, 1) + .022 * (1 - np.abs(np.sin(g.X * 9.7 + math.pi * 2 * t))) ** 1.5
    return _dx_stack(puffs) + _dx_flame(g, o, licks, [body], .045, ((-.6, .0), (.75, .85)), pal, t, _dx_noise(seed, 7.5), clip=-(g.Y + under))


def _dx_slash(g, o, t, pal, seed):
    """A sweep: the arc shoots round, breaks into licks that fly on, and is gone."""
    r = random.Random(seed)
    a0, a1 = math.radians(205), math.radians(-28)               # from the lower left over the top to the right
    head, tail = _dx_ease(t / .30, 2.0), _dx_ease((t - .20) / .70, 1.6)
    arc = lambda off, flare=0.0: _dx_ring_path(a0, a1, off, n=60, flare=flare, c=(0, .34), ab=(.92, .80), turn=.0)[0]
    licks, w = [], .165 * (1 - float(_dx_smooth(.28, .92, t)))
    for off, k, lag in ((0, 1.0, 0), (.10, .52, .03), (-.12, .46, .06), (.19, .20, .01), (-.20, .18, .10)):
        s1, s0 = head * (1 - lag), min(head * .96, max(0.0, tail - lag * .5))
        if w * k > .003 and s1 - s0 > .03:
            p, _ = _dx_lick(arc(off), s0, s1, 1, 0, n=44)
            q = np.linspace(0, 1, len(p))
            licks.append((p, w * k * np.sin(np.pi * q ** 1.45) ** 1.15))                       # fattest just behind the front
    path = arc(0)
    for i in range(20):
        s, late, length, lean, wide = (i + r.random()) / 20 * .92 + .04, r.uniform(0, .10), r.uniform(.26, .54), r.uniform(.25, .80), r.uniform(.026, .056)
        u = (t - .12 - s * .24 - late) / .56
        if 0 < u < 1:
            j = min(int(s * 59), 58)
            d = path[j + 1] - path[j]
            fly = _dx_path(path[j], math.atan2(d[1], d[0]) + lean, length * 1.5, -.7, .4, phase=i, t=t)
            p, rad = _dx_lick(fly, .10 + .75 * u, min(1, .42 + .75 * u), wide * (1 - u * .7), 0)
            licks.append((p, rad))
    out = []
    if o["smoke"] > 0:
        puffs = []
        for i in range(17):
            s, size, late, jump = (i + .5) / 17, r.uniform(.11, .21), r.uniform(0, .10), r.uniform(-.09, .12)
            u, j = (t - .13 - s * .18 - late) / (.80 - s * .16), min(int(s * 59), 58)
            if 0 < u < 1:
                o_ = path[j] - [0, .34]
                puffs.append((u, _dx_puff(o, path[j] + o_ * (jump + .22 * _dx_ease(u)), size * (.35 + .65 * _dx_ease(u * 2)), .08 + .92 * u, seed * 80 + i, pal, t, a=.42, away=o_)))
        out += _dx_stack(puffs)
    licks = [(p, rad) for p, rad in licks if len(p) and rad.max() > .002]
    if licks:
        dx, dy = _dx_noise(seed, 8)(g.X, g.Y, t)
        warp = (g.X + .008 * dx, g.Y + .008 * dy)
        d0 = _dx_melt(g, licks, .026, warp)
        cool = _dx_cooler(pal, t, .35, .9)
        out += _dx_layers(g, o, d0, [np.maximum(_dx_melt(g, [(p, rad * q) for p, rad in licks], .018, warp), d0 + e) for q, e in ((.62, .006), (.34, .013))],
                          ((-.7, .1), (.9, .5)), cool, .5 * (1 - float(_dx_smooth(.4, .9, t))), .30)
    return out


def _dx_smoke(g, o, t, pal, seed):
    r, puffs = random.Random(seed), []
    for i in range(16):
        u = _dx_cycle(t, i / 16 + r.random() * .03)
        x, y, vx, size, e = r.uniform(-.30, .30), r.uniform(.05, .22), r.uniform(-.12, .50), r.uniform(.17, .32), _dx_ease(u, 1.5)
        puffs.append((u, _dx_puff(o, (x * (1 + .8 * e) + vx * e, y + 1.22 * e), size * (.42 + .58 * _dx_ease(u * 1.5)), u, seed * 20 + i, pal, t, a=.70)))
    return _dx_stack(puffs)


# kind: drawing function, seconds, repeats, area the fire may use (left, bottom, right, top), smallest cell, where its origin sits
_DX_KINDS: Dict[str, Tuple[Callable, float, bool, Tuple[float, float, float, float], float, str]] = {
    "ring": (_dx_ring, 2.0, True, (-1.30, -.35, 1.30, 1.55), .0062, "middle of the ring"),
    "portal": (_dx_portal, 2.0, True, (-1.35, -.35, 1.35, 1.55), .0062, "middle of the ring"),
    "explosion": (_dx_explosion, 2.0, False, (-1.35, -.55, 1.35, 1.85), .0085, "on the ground, in the middle"),
    "fireball": (_dx_fireball, 2.0, True, (-1.25, -.55, 1.30, 1.65), .0085, "middle of the ball; it flies down to the left"),
    "eruption": (_dx_eruption, 2.0, True, (-1.35, -.35, 1.30, 1.75), .0085, "on the ground, in the middle"),
    "dash": (_dx_dash, 2.0, True, (-1.40, -.40, 1.35, 1.20), .0085, "on the ground, in the middle"),
    "campfire": (_dx_campfire, 2.0, True, (-1.05, -.35, 1.05, 1.90), .0085, "on the ground, in the middle"),
    "slash": (_dx_slash, 0.9, False, (-1.40, -.65, 1.50, 1.60), .0080, "middle of the arc"),
    "smoke": (_dx_smoke, 2.4, True, (-.2, -.2, .2, .2), .05, "on the ground, in the middle"),
}
_DX_ORIGIN = {"ring": (0, .60), "portal": (0, .60), "fireball": (-.52, .30), "slash": (0, .34)}


# ---------------------------------------------------------------- drawings -> meshes
def _dx_lin(c: Sequence[float]) -> Tuple[float, float, float]:
    return tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c)


def _dx_triangles(shape) -> Tuple[Any, List[Tuple[int, int, int]]]:
    """Points and triangles of one flat shape."""
    loops = shape["loops"]
    if shape["kind"] == "ribbon":
        tris, base = [], 0
        for p in loops:
            m = len(p) // 2
            for i in range(m - 1):
                a, b, c, d = base + i, base + i + 1, base + 2 * m - 2 - i, base + 2 * m - 1 - i
                tris += [(a, b, c), (a, c, d)]
            base += len(p)
        return np.vstack(loops), tris
    if shape["kind"] == "field":
        outer = [p for p in loops if _dx_area(p) > 0]
        groups = [[p] for p in outer]
        for h in (p for p in loops if _dx_area(p) < 0):
            home = [(abs(_dx_area(p)), i) for i, p in enumerate(outer) if _dx_inside(p, h[0])]
            if home:
                groups[min(home)[1]].append(h)
    else:
        groups = [[p] for p in loops]
    pts, tris, base = [], [], 0
    for g in groups:
        flat = np.vstack(g)
        pts.append(flat)
        tris += [(base + a, base + b, base + c) for a, b, c in tessellate_polygon([[(x, y, 0.0) for x, y in p] for p in g])]
        base += len(flat)
    return np.vstack(pts), tris


def _dx_inside(p, q) -> bool:
    x, y = p[:, 0], p[:, 1]
    x2, y2 = np.roll(x, -1), np.roll(y, -1)
    cross = (y > q[1]) != (y2 > q[1])
    with np.errstate(divide="ignore", invalid="ignore"):
        return bool((cross & (q[0] < (x2 - x) * (q[1] - y) / (y2 - y) + x)).sum() % 2)


def _dx_mesh(name: str, shapes, scale: float, origin, mirror: bool, gap: float):
    """One drawing as one mesh in the XZ plane, seen from -Y; every shape lies a little in front of the one before."""
    verts, cols, tris, n = [], [], [], 0
    for layer, s in enumerate(shapes):
        if "sheet" in s:
            al = s["sheet"]
            h, w = al.shape
            y, x = np.mgrid[0:h, 0:w]
            p = np.stack([s["x0"] + x.ravel() * s["cell"], s["y0"] + y.ravel() * s["cell"]], axis=1)
            idx = np.arange(h * w).reshape(h, w)
            a, b, c, d = idx[:-1, :-1].ravel(), idx[:-1, 1:].ravel(), idx[1:, 1:].ravel(), idx[1:, :-1].ravel()
            on = al.ravel()[np.stack([a, b, c, d])].max(axis=0) > 0.003
            t = np.vstack([np.stack([a, b, c], axis=1)[on], np.stack([a, c, d], axis=1)[on]])
            if not len(t):
                continue
            used, back = np.unique(t, return_inverse=True)
            p, t, alpha = p[used], back.reshape(-1, 3), al.ravel()[used]
            col = np.tile(_dx_lin(s["c0"]), (len(p), 1))
        else:
            if not s["loops"] or s["a"] <= 0.004:
                continue
            p, t = _dx_triangles(s)
            t = np.array(t, dtype=np.int64).reshape(-1, 3)
            if not len(t):
                continue
            q0, q1, q2 = p[t[:, 0]], p[t[:, 1]], p[t[:, 2]]
            area = (q1[:, 0] - q0[:, 0]) * (q2[:, 1] - q0[:, 1]) - (q1[:, 1] - q0[:, 1]) * (q2[:, 0] - q0[:, 0])
            t[area < 0] = t[area < 0][:, ::-1]
            t = t[np.abs(area) > 1e-10]
            alpha = np.full(len(p), s["a"])
            if s["axis"]:
                (x0, y0), (x1, y1) = s["axis"]
                dx, dy = x1 - x0, y1 - y0
                k = np.clip(((p[:, 0] - x0) * dx + (p[:, 1] - y0) * dy) / (dx * dx + dy * dy), 0, 1)[:, None]
                rgb = np.array(s["c0"]) * (1 - k) + np.array(s["c1"]) * k
                col = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
            else:
                col = np.tile(_dx_lin(s["c0"]), (len(p), 1))
        x = (p[:, 0] - origin[0]) * scale * (-1 if mirror else 1)
        verts.append(np.stack([x, np.full(len(p), -gap * layer), (p[:, 1] - origin[1]) * scale], axis=1))
        cols.append(np.hstack([col, alpha[:, None]]))
        tris.append((t[:, ::-1] if mirror else t) + n)
        n += len(p)
    me = bpy.data.meshes.new(name)
    if n:
        v, f = np.vstack(verts).astype(np.float32), np.vstack(tris).astype(np.int32)
        me.vertices.add(len(v))
        me.vertices.foreach_set("co", v.ravel())
        me.loops.add(len(f) * 3)
        me.loops.foreach_set("vertex_index", f.ravel())
        me.polygons.add(len(f))
        me.polygons.foreach_set("loop_start", np.arange(0, len(f) * 3, 3, dtype=np.int32))
        try:
            me.polygons.foreach_set("loop_total", np.full(len(f), 3, dtype=np.int32))
        except (AttributeError, RuntimeError, TypeError):       # follows from loop_start in newer versions
            pass
        at = me.color_attributes.new(name="Col", type="FLOAT_COLOR", domain="POINT")
        at.data.foreach_set("color", np.vstack(cols).astype(np.float32).ravel())
        me.update(calc_edges=True)
        me.validate()
    return me, n


def _dx_material():
    """One flat material for every drawn effect: the colour and the opacity of each point, no light needed."""
    mat = bpy.data.materials.get("MAT_FX_Drawn")
    if mat:
        return mat
    mat = bpy.data.materials.new("MAT_FX_Drawn")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    col = nt.nodes.new("ShaderNodeVertexColor")
    col.layer_name = "Col"
    emi, clear, mix, out = (nt.nodes.new(k) for k in ("ShaderNodeEmission", "ShaderNodeBsdfTransparent", "ShaderNodeMixShader", "ShaderNodeOutputMaterial"))
    for i, n in enumerate((col, emi, clear, mix, out)):
        n.location = (i * 200 - 500, 0 if n is not clear else -160)
    nt.links.new(col.outputs["Color"], emi.inputs["Color"])
    nt.links.new(col.outputs["Alpha"], mix.inputs[0])
    nt.links.new(clear.outputs[0], mix.inputs[1])
    nt.links.new(emi.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    if hasattr(mat, "surface_render_method"):                   # 4.2 and newer
        mat.surface_render_method = "BLENDED"
    else:
        mat.blend_method = "BLEND"
        mat.shadow_method = "NONE"
    for flag in ("show_transparent_back", "use_transparency_overlap"):
        if hasattr(mat, flag):
            try:
                setattr(mat, flag, True)
            except (AttributeError, TypeError):
                pass
    return mat


def _dx_player(ob, folder, count: int, start: float, per: float, loops: int) -> None:
    """Geometry nodes that show drawing number (frame - start) / per; loops 0 = for ever, else nothing before and after."""
    nt = bpy.data.node_groups.new(f"GN_{ob.name}", "GeometryNodeTree")
    face = nt.interface
    face.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    for name, val in (("Start frame", float(start)), ("Frames per drawing", float(per))):
        s = face.new_socket(name, in_out="INPUT", socket_type="NodeSocketFloat")
        s.default_value = val

    def new(kind, operation=None):
        n = nt.nodes.new(kind)
        if operation:
            n.operation = operation
        return n

    gin, gout, time = new("NodeGroupInput"), new("NodeGroupOutput"), new("GeometryNodeInputSceneTime")
    sub, div, flo = new("ShaderNodeMath", operation="SUBTRACT"), new("ShaderNodeMath", operation="DIVIDE"), new("ShaderNodeMath", operation="FLOOR")
    mod = new("ShaderNodeMath", operation="FLOORED_MODULO")
    mod.inputs[1].default_value = count
    link = nt.links.new
    link(time.outputs["Frame"], sub.inputs[0])
    link(gin.outputs["Start frame"], sub.inputs[1])
    link(sub.outputs[0], div.inputs[0])
    link(gin.outputs["Frames per drawing"], div.inputs[1])
    link(div.outputs[0], flo.inputs[0])
    link(flo.outputs[0], mod.inputs[0])
    info = new("GeometryNodeCollectionInfo")
    info.inputs["Collection"].default_value = folder
    info.inputs["Separate Children"].default_value = True
    info.inputs["Reset Children"].default_value = True
    point = new("GeometryNodePoints")
    point.inputs["Count"].default_value = 1
    pick = new("GeometryNodeInstanceOnPoints")
    pick.inputs["Pick Instance"].default_value = True
    link(point.outputs[0], pick.inputs["Points"])
    link(info.outputs[0], pick.inputs["Instance"])
    link(mod.outputs[0], pick.inputs["Instance Index"])
    if loops > 0:                                               # plays a set number of times
        late, early, both = new("ShaderNodeMath", operation="LESS_THAN"), new("ShaderNodeMath", operation="GREATER_THAN"), new("ShaderNodeMath", operation="MULTIPLY")
        late.inputs[1].default_value, early.inputs[1].default_value = count * loops - 0.5, -0.5
        link(flo.outputs[0], late.inputs[0])
        link(flo.outputs[0], early.inputs[0])
        link(late.outputs[0], both.inputs[0])
        link(early.outputs[0], both.inputs[1])
        link(both.outputs[0], pick.inputs["Selection"])
    real = new("GeometryNodeRealizeInstances")
    link(pick.outputs[0], real.inputs[0])
    link(real.outputs[0], gout.inputs[0])
    for i, n in enumerate((time, gin, sub, div, flo, mod, info, point, pick, real, gout)):
        n.location = (i * 190 - 900, -120 * (i % 3))
    m = ob.modifiers.new("Drawings", "NODES")
    m.node_group = nt


def _dx_forget(name: str) -> bool:
    """Remove an effect with its drawings, its nodes and its light."""
    ob = bpy.data.objects.get(name)
    if ob is None or not ob.get("kit_fx_drawn"):
        return False
    groups = [m.node_group for m in ob.modifiers if m.type == "NODES" and m.node_group]
    folder = bpy.data.collections.get(f"{name}_Drawings")
    for child in list(ob.children):
        bpy.data.objects.remove(child, do_unlink=True)
    shell = ob.data
    bpy.data.objects.remove(ob, do_unlink=True)
    for ng in groups:
        if ng.users == 0:
            bpy.data.node_groups.remove(ng)
    if folder:
        for o in list(folder.objects):
            me = o.data
            bpy.data.objects.remove(o, do_unlink=True)
            if me.users == 0:
                bpy.data.meshes.remove(me)
        bpy.data.collections.remove(folder)
    if shell and shell.users == 0:
        bpy.data.meshes.remove(shell)
    return True


# ---------------------------------------------------------------- tool
def kit_fx_drawn(
    kind: str = "campfire",
    name: Optional[str] = None,
    action: str = "add",
    palette: str = "fire",
    colors: Optional[Dict[str, str]] = None,
    look: str = "cel",
    location: Sequence[float] = (0.0, 0.0, 0.0),
    size: float = 2.0,
    turn_deg: float = 0.0,
    mirror: bool = False,
    start: int = 1,
    seconds: Optional[float] = None,
    loops: Optional[int] = None,
    drawings_per_second: float = 12.0,
    smoke: float = 1.0,
    sparks: bool = True,
    glow: float = 1.0,
    light: float = 0.0,
    face_camera: bool = False,
    seed: Optional[int] = None,
    collection: str = "COL_FX",
) -> Dict[str, Any]:
    """Draw an effect frame by frame and put it into the scene as one object that plays by itself."""
    if np is None:
        return {"error": "needs numpy (it is part of Blender's own Python)"}
    if action not in ("add", "list", "remove"):
        return unknown_word("action", action, ("add", "list", "remove"))
    if action == "list":
        return {"effects": [{"object": o.name, **dict(o["kit_fx_drawn"])} for o in bpy.data.objects if o.get("kit_fx_drawn")], "kinds": list(_DX_KINDS), "palettes": list(_DX_PALETTES)}
    if action == "remove":
        if not name:
            return {"error": "name of the effect is missing", "effects": [o.name for o in bpy.data.objects if o.get("kit_fx_drawn")]}
        return {"removed": name} if _dx_forget(name) else {"error": f"'{name}' is no drawn effect", "effects": [o.name for o in bpy.data.objects if o.get("kit_fx_drawn")]}
    if kind not in _DX_KINDS:
        return unknown_word("kind", kind, _DX_KINDS)
    if palette not in _DX_PALETTES:
        return unknown_word("palette", palette, _DX_PALETTES)
    if look not in _DX_LOOKS:
        return unknown_word("look", look, _DX_LOOKS)
    pal = dict(_DX_PALETTES[palette])
    for word, value in (colors or {}).items():
        if word not in _DX_COLOUR_WORDS:
            return unknown_word("colour name", word, _DX_COLOUR_WORDS)
        try:
            display_rgb(value)
        except ValueError as exc:
            return {"error": str(exc)}
        for key in _DX_COLOUR_WORDS[word]:
            pal[key] = value
    draw, secs, repeats, area, cell, home = _DX_KINDS[kind]
    secs = float(seconds or secs)
    if size <= 0 or secs <= 0 or not 1 <= drawings_per_second <= 60:
        return {"error": "size and seconds must be above 0, drawings_per_second 1-60"}
    count = max(4, int(round(secs * drawings_per_second)))
    if count > 240:
        return {"error": f"{count} drawings are too many (240 at most): shorter, or fewer drawings_per_second; a loop needs only one round"}
    loops = (0 if repeats else 1) if loops is None else max(0, int(loops))
    seed = {"ring": 5, "portal": 8, "explosion": 11, "fireball": 21, "eruption": 3, "dash": 31, "campfire": 7, "slash": 17, "smoke": 13}[kind] if seed is None else int(seed)
    o = {"tol": 0.0014 if look != "facet" else 0.022, "ink": 0.016 if look == "ink" else 0.0, "glow": max(0.0, float(glow)) * (0 if look == "facet" else 1),
         "smoke": min(1.6, max(0.0, float(smoke))), "sparks": bool(sparks), "round": 56 if look != "facet" else 9}
    name = name or f"FX_{kind.capitalize()}"
    _dx_forget(name)
    if name in bpy.data.objects:
        return {"error": f"an object '{name}' exists already and is no drawn effect; give another name"}

    grid = _DxGrid(area, cell)
    drawings, lo, hi, burn = [], np.full(2, 9.0), np.full(2, -9.0), []
    for i in range(count):
        shapes = draw(grid, o, i / count if repeats else (i + .3) / count, pal, seed)
        drawings.append(shapes)
        hot = 0.0
        for s in shapes:
            if s["loops"] and (s["kind"] == "field" or kind == "smoke"):
                p = np.vstack(s["loops"])
                lo, hi = np.minimum(lo, p.min(axis=0)), np.maximum(hi, p.max(axis=0))
                if s["kind"] == "field" and s["a"] == 1.0:
                    hot = max(hot, sum(_dx_area(q) for q in s["loops"]))
        burn.append(hot)
    span = float(max(hi - lo))
    scale = float(size) / span
    origin = _DX_ORIGIN.get(kind, (0.0, 0.0))
    folder = bpy.data.collections.new(f"{name}_Drawings")
    folder.use_fake_user = False
    mat = _dx_material()
    tris = []
    for i, shapes in enumerate(drawings):
        me, _ = _dx_mesh(f"{name}_d{i:03d}", shapes, scale, origin, mirror, 0.0005 * size)
        me.materials.append(mat)
        tris.append(len(me.polygons))
        folder.objects.link(bpy.data.objects.new(f"{name}_d{i:03d}", me))
    ob = bpy.data.objects.new(name, bpy.data.meshes.new(name))
    col = bpy.data.collections.get(collection)
    if col is None:
        col = bpy.data.collections.new(collection)
        bpy.context.scene.collection.children.link(col)
    col.objects.link(ob)
    ob.location = location
    ob.rotation_euler = (0.0, -math.radians(turn_deg), 0.0)
    for flag in ("visible_shadow", "visible_diffuse", "visible_volume_scatter"):
        if hasattr(ob, flag):
            setattr(ob, flag, False)                            # it lights nothing by itself: light= adds a lamp for that
    fps = bpy.context.scene.render.fps / bpy.context.scene.render.fps_base
    per = fps / drawings_per_second
    _dx_player(ob, folder, count, start, per, loops)
    if face_camera and bpy.context.scene.camera:
        c = ob.constraints.new("TRACK_TO")
        c.target, c.track_axis, c.up_axis = bpy.context.scene.camera, "TRACK_NEGATIVE_Y", "UP_Z"
    end = int(math.ceil(start + count * per * max(1, loops))) - 1
    lamp = None
    if light > 0 and max(burn) > 0:
        ld = bpy.data.lights.new(f"LGT_{name}", "POINT")
        ld.color, ld.shadow_soft_size = _dx_lin(display_rgb(pal["mid1"])), 0.12 * size
        lamp = bpy.data.objects.new(f"LGT_{name}", ld)
        col.objects.link(lamp)
        lamp.parent = ob
        lamp.location = (0, -0.25 * size, 0.25 * size)
        for r in range(max(1, loops or math.ceil(max(1, bpy.context.scene.frame_end - start) / (count * per)))):
            for i, b in enumerate(burn):
                ld.energy = 90.0 * light * size * size * b / max(burn)
                ld.keyframe_insert("energy", frame=start + (r * count + i) * per)
        if loops:
            ld.energy = 0.0
            ld.keyframe_insert("energy", frame=end + 1)
    cy = getattr(bpy.context.scene, "cycles", None)
    if cy is not None:                                          # many see-through layers: let every ray pass them all, no grain
        cy.transparent_max_bounces = max(cy.transparent_max_bounces, 160)
        cy.min_transparent_bounces = max(cy.min_transparent_bounces, 160)
    ob["kit_fx_drawn"] = {"kind": kind, "palette": palette, "start": int(start), "drawings": count, "loops": loops}
    bpy.context.view_layer.update()
    out = {"object": name, "kind": kind, "palette": palette, "drawings": count, "seconds": round(count / drawings_per_second, 2), "frames": [int(start), end],
           "plays": "for ever" if not loops else f"{loops} time(s)", "frames_per_drawing": round(per, 3), "tris_per_drawing": [min(tris), max(tris)],
           "size_m": [round(float(v) * scale, 3) for v in (hi - lo)], "origin": home, "faces": "-Y (front)" if not face_camera else "the camera",
           "next": "show it with view='Standard' and glow=0 (its light is drawn in): render_output(action='setup', view='Standard'); for a 2D game or another program "
                   "render_output(action='sprites', subject=[...], directions=1)"}
    if lamp:
        out["light"] = lamp.name
    return out
