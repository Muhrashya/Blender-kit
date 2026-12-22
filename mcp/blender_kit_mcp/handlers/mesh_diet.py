"""
The fewest triangles that look the same, for blender-kit v4.4.

  kit_mesh_optimize   takes out every triangle nobody can see or miss: flat areas, hidden faces, corners that change nothing

Each step is measured against the full model, at the size it will have on the screen: how far the surface moves in pixels,
how it catches the light, where its colours lie. What would show stays. With a budget the allowed change grows step by step
until the budget is met, and the answer says how much it is.
"""
import math
from typing import Any, Dict, List, Optional, Tuple

try:
    import numpy as np
except ImportError:
    np = None
try:
    import bmesh
    import bpy
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    from mathutils.kdtree import KDTree
except ImportError:
    bmesh = None
    bpy = None
    Vector = None
    BVHTree = None
    KDTree = None

try:
    from .picture_trace import _pt_lab
    from .picture_look import _PlPaint, _pl_objects, _pl_raster, _pl_scene
except ImportError:
    from picture_trace import _pt_lab
    from picture_look import _PlPaint, _pl_objects, _pl_raster, _pl_scene


def _md_sides() -> List[Tuple[Any, Any, Any]]:
    """Fourteen looks at the model: from the six sides and the eight corners. (way to the camera, right, up)"""
    out = []
    for d in [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)] + [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]:
        t = np.array(d, np.float64) / math.sqrt(sum(c * c for c in d))
        r = np.cross((0, 0, 1) if abs(t[2]) < 0.99 else (0, 1, 0), t)
        r /= np.linalg.norm(r)
        out.append((t, r, np.cross(t, r)))
    return out


def _md_tris(me) -> int:
    return sum(len(p.vertices) - 2 for p in me.polygons)


class _MdSkin:
    """A mesh as a surface that can be asked: where is the nearest place, which way does it look there, what is its paint."""

    def __init__(self, scene, images, painted: bool):
        self.s, self.co, self.tri = scene, scene["co"], scene["tri"]
        self.reader = _PlPaint(scene) if painted else None
        if self.reader:
            self.reader.images = images
        a, b, c = (self.co[self.tri[:, k]] for k in range(3))
        self.area = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
        self.bvh = BVHTree.FromPolygons(self.co.tolist(), self.tri.tolist(), all_triangles=True)

    def places(self, n: int, seed: int = 7):
        """n places spread over the surface by area, and every corner of it."""
        rng = np.random.default_rng(seed)
        t = np.minimum(np.searchsorted(np.cumsum(self.area), rng.random(n) * self.area.sum()), len(self.tri) - 1)
        r1, r2 = np.sqrt(rng.random(n)), rng.random(n)
        u, v = 1 - r1, r1 * (1 - r2)
        ct = np.repeat(np.arange(len(self.tri)), 3)             # corners: each once is enough
        ck = np.tile(np.arange(3), len(self.tri))
        _, first = np.unique(self.tri.ravel(), return_index=True)
        if len(first) > 5000:
            first = first[:: len(first) // 5000 + 1]
        t = np.concatenate([t, ct[first]])
        u = np.concatenate([u, np.where(ck[first] == 0, 1.0, 0.0)])
        v = np.concatenate([v, np.where(ck[first] == 1, 1.0, 0.0)])
        return t, u, v

    def at(self, t, u, v):
        w = 1 - u - v
        mix = lambda q: q[:, 0] * u[:, None] + q[:, 1] * v[:, None] + q[:, 2] * w[:, None]
        p = mix(self.co[self.tri[t]])
        n = mix(self.s["nrm"][t])
        return p, n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9), _pt_lab(self.reader.colours(t, u.astype(np.float32), v.astype(np.float32))) if self.reader else None

    def nearest(self, points):
        """For every point the nearest place of this surface: distance, triangle and weights."""
        n = len(points)
        t, q, d = np.zeros(n, np.int64), np.zeros((n, 3)), np.zeros(n)
        ask = self.bvh.find_nearest
        for i, p in enumerate(points.tolist()):
            loc, _, k, dist = ask(p)
            if k is not None:
                t[i], q[i], d[i] = k, loc, dist
        a, b, c = (self.co[self.tri[t, k]] for k in range(3))
        nrm = np.cross(b - a, c - a)
        big = np.maximum((nrm * nrm).sum(axis=1), 1e-30)
        u = np.clip((np.cross(b - q, c - q) * nrm).sum(axis=1) / big, 0, 1)
        v = np.clip((np.cross(c - q, a - q) * nrm).sum(axis=1) / big, 0, 1 - u)
        return d, t, u, v


def _md_differs(old: "_MdSkin", spots, new: "_MdSkin", shift: float):
    """Where something would show when old turns into new: places whose surface moved further than shift (metres), turned
    in the light or changed its colour. An empty list = nobody sees a difference."""
    p, n, paint, area = spots
    d, t, u, v = new.nearest(p)
    bad = d > shift
    back = new.at(*new.places(300))[0]                          # and nothing new sticks out
    far, _, _, _ = old.nearest(back)
    out = [back[far > shift]] if (far > shift).any() else []
    _, n2, paint2 = new.at(t, u, v)
    turned = (np.abs((n * n2).sum(axis=1)) < math.cos(math.radians(20))) & (area > 0)
    if float(area[turned].sum()) > 0.02 * float(area.sum()):
        bad |= turned
    if paint is not None:
        off = np.flatnonzero(((paint - paint2) ** 2).sum(axis=1) > 16.0 ** 2)
        if len(off) > 0.003 * len(p):                           # a border may move as far as the surface may: is this colour close by?
            some = off if len(off) <= 500 else off[:: len(off) // 500 + 1]
            side = np.cross(n[some], np.where(np.abs(n[some][:, 2:]) < 0.9, (0.0, 0.0, 1.0), (1.0, 0.0, 0.0)))
            side /= np.maximum(np.linalg.norm(side, axis=1, keepdims=True), 1e-12)
            up = np.cross(n[some], side)
            fits = np.zeros(len(some), bool)
            for far_ in (0.55, 1.1):
                for k in range(8):
                    a = k * math.pi / 4
                    _, tt, uu, vv = old.nearest(p[some] + (side * math.cos(a) + up * math.sin(a)) * far_ * shift)
                    fits |= ((old.at(tt, uu, vv)[2] - paint2[some]) ** 2).sum(axis=1) < 16.0 ** 2
            if (~fits).sum() * len(off) / len(some) > 0.003 * len(p):
                bad[some[~fits]] = True
    if bad.any():
        out.append(p[bad])
    return np.vstack(out) if out else np.zeros((0, 3))


def _md_bending(ob):
    """Corners that follow two or more bones: the rings at the joints. They look needless in the rest pose and are not."""
    rig = next((m.object for m in ob.modifiers if m.type == "ARMATURE" and m.object), None)
    out = np.zeros(len(ob.data.vertices), bool)
    if rig is None:
        return out
    bones = {b.name for b in rig.data.bones if b.use_deform}
    mine = {g.index for g in ob.vertex_groups if g.name in bones}
    for v in ob.data.vertices:
        w = sorted((g.weight for g in v.groups if g.group in mine), reverse=True)
        if len(w) > 1 and w[1] > 0.05 * w[0]:
            out[v.index] = True
    return out


def _md_flat(me, angle: float = 0.6, stay=None) -> None:
    """Corners in flat areas and on straight edges go; borders of materials, seams and sharp edges stay, and the corners
    marked in stay."""
    bm = bmesh.new()
    bm.from_mesh(me)
    mark = bm.verts.layers.int.new("_kit_stay")
    if stay is not None:
        for v, hold in zip(bm.verts, stay):
            v[mark] = int(hold)
    size = max((max(v.co[k] for v in bm.verts) - min(v.co[k] for v in bm.verts) for k in range(3)), default=0.0) if bm.verts else 0.0
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6 * size)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-6 * size)
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context="VERTS")
    delimit = {"MATERIAL", "SEAM", "SHARP", "UV"} if bm.loops.layers.uv else {"MATERIAL", "SEAM", "SHARP"}
    bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(angle), use_dissolve_boundaries=False, verts=[v for v in bm.verts if not v[mark]],
                             edges=[e for e in bm.edges if not (e.verts[0][mark] or e.verts[1][mark])], delimit=delimit)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4], quad_method="BEAUTY", ngon_method="BEAUTY")
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) == 4], quad_method="FIXED", ngon_method="BEAUTY")   # as Blender draws them
    bm.verts.layers.int.remove(mark)
    bm.to_mesh(me)
    bm.free()
    me.update()


def _md_quads(me) -> None:
    """Pairs of triangles that lie flat side by side become one four-sided face again: easier to edit, same count."""
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.join_triangles(bm, faces=[f for f in bm.faces if len(f.verts) == 3], cmp_seam=True, cmp_sharp=True, cmp_uvs=True, cmp_vcols=True, cmp_materials=True,
                             angle_face_threshold=math.radians(0.4), angle_shape_threshold=math.radians(60))
    bm.to_mesh(me)
    bm.free()
    me.update()


def _md_reduced(me, ratio: float, guard=None):
    """A copy of the mesh with a share of its triangles; what it carries is kept (UV, weights, colours). guard: numbers of
    corners that must stay."""
    src = me.copy() if guard is not None else me
    ob = bpy.data.objects.new("_kit_diet", src)
    bpy.context.scene.collection.objects.link(ob)
    try:
        mod = ob.modifiers.new("d", "DECIMATE")
        mod.decimate_type, mod.ratio, mod.use_collapse_triangulate = "COLLAPSE", max(0.0, min(1.0, ratio)), True
        if guard is not None:
            free = np.ones(len(src.vertices), bool)
            free[guard] = False
            vg = ob.vertex_groups.new(name="_kit_free")
            vg.add(np.flatnonzero(free).tolist(), 1.0, "REPLACE")
            mod.vertex_group, mod.vertex_group_factor = vg.name, 1.0
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        out = bpy.data.meshes.new_from_object(ob.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
        if guard is not None:                                   # the helper group goes again
            ob.modifiers.clear()
            ob.data = out
            vg = ob.vertex_groups.get("_kit_free")
            if vg:
                ob.vertex_groups.remove(vg)
        return out
    finally:
        bpy.data.objects.remove(ob, do_unlink=True)
        if src is not me:
            bpy.data.meshes.remove(src)


def _md_seen(objs, frames, px_m: float) -> Dict[str, Any]:
    """Which faces of every object can be seen from outside, in any of the given frames."""
    sc = bpy.context.scene
    now = sc.frame_current
    seen = {o.name: np.zeros(len(o.data.polygons), bool) for o in objs}
    try:
        for fr in frames:
            if fr != sc.frame_current:
                sc.frame_set(int(fr))
            dg = bpy.context.evaluated_depsgraph_get()
            co, tri, face, own, base = [], [], [], [], 0
            for k, o in enumerate(objs):
                ev = o.evaluated_get(dg)
                me = ev.to_mesh()
                try:
                    if len(me.polygons) != len(o.data.polygons):  # a modifier builds faces: they cannot be told apart
                        seen[o.name][:] = True
                    me.calc_loop_triangles()
                    n = len(me.loop_triangles)
                    c, t, p = np.empty(len(me.vertices) * 3), np.empty(n * 3, np.int32), np.empty(n, np.int32)
                    me.vertices.foreach_get("co", c)
                    me.loop_triangles.foreach_get("vertices", t)
                    me.loop_triangles.foreach_get("polygon_index", p)
                    M = np.array(o.matrix_world)
                    co.append(c.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3])
                    tri.append(t.reshape(-1, 3) + base)
                    base += len(me.vertices)
                    face.append(p)
                    own.append(np.full(n, k))
                finally:
                    ev.to_mesh_clear()
            co, tri, face, own = np.vstack(co), np.vstack(tri), np.concatenate(face), np.concatenate(own)
            hit = np.zeros(len(tri), bool)
            for toward, right, up in _md_sides():
                u, v = co @ right / px_m, -(co @ up) / px_m
                x0, y0 = math.floor(u.min()) - 1, math.floor(v.min()) - 1
                w, h = int(math.ceil(u.max()) - x0) + 2, int(math.ceil(v.max()) - y0) + 2
                ids = _pl_raster(np.stack([u - x0, v - y0], axis=1), -(co @ toward), tri, w, h)[0]
                hit[np.unique(ids[ids >= 0])] = True
            # small faces and faces in folds: can light leave them in any direction?
            rest = np.flatnonzero(~hit)
            if len(rest):
                bvh = BVHTree.FromPolygons(co.tolist(), tri.tolist(), all_triangles=True)
                a, b, c = (co[tri[rest, k]] for k in range(3))
                n = np.cross(b - a, c - a)
                ln = np.linalg.norm(n, axis=1, keepdims=True)
                n = n / np.maximum(ln, 1e-15)
                size = float(np.abs(co).max()) + 1.0
                golden = math.pi * (3 - math.sqrt(5))
                ways = [(math.cos(i * golden) * math.sqrt(1 - z * z), math.sin(i * golden) * math.sqrt(1 - z * z), z) for i in range(48) for z in [1 - (2 * i + 1) / 48]]
                for i, r in enumerate(rest):
                    if ln[i, 0] < 1e-14:
                        continue
                    N = Vector(n[i])
                    for k in ((1 / 3, 1 / 3, 1 / 3), (0.7, 0.15, 0.15), (0.15, 0.7, 0.15), (0.15, 0.15, 0.7)):
                        P = Vector(a[i] * k[0] + b[i] * k[1] + c[i] * k[2])
                        free = False
                        for d in ways:
                            D = Vector(d)
                            s = D.dot(N)
                            if abs(s) < 0.06:
                                continue
                            start = P + N * (1e-5 * size if s > 0 else -1e-5 * size)   # both sides: a thin sheet is seen from the back too
                            if bvh.ray_cast(start, D, 4 * size)[0] is None:
                                free = True
                                break
                        if free:
                            hit[r] = True
                            break
            for k, o in enumerate(objs):
                mine = hit & (own == k)
                got = face[mine]
                if len(seen[o.name]):
                    seen[o.name][got[got < len(seen[o.name])]] = True
    finally:
        if sc.frame_current != now:
            sc.frame_set(now)
    return seen


def kit_mesh_optimize(
    objects: Optional[List[str]] = None,
    target_tris: Optional[int] = None,
    seen_px: int = 600,
    max_change_px: float = 1.0,
    drop_hidden: bool = True,
    frames: Optional[List[int]] = None,
    keep_original: bool = False,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Fewest triangles without a visible change at the size the model has on the screen."""
    if bpy is None or np is None:
        return {"error": "mesh_optimize needs Blender's Python with numpy"}
    objs, err = _pl_objects(objects)
    if err:
        return err
    skipped = {}
    todo = []
    for o in objs:
        if o.type != "MESH":
            skipped[o.name] = f"{o.type.lower()}, not a mesh"
        elif o.data.shape_keys:
            skipped[o.name] = "has shape keys"
        elif len(o.data.polygons) == 0:
            continue
        else:
            todo.append(o)
    if not todo:
        return {"error": "no mesh to work on", "skipped": skipped}
    if not 32 <= int(seen_px) <= 8000 or not 0.1 <= float(max_change_px) <= 50:
        return {"error": "seen_px must be 32-8000 (height or width of the whole model on the screen), max_change_px 0.1-50"}
    bpy.context.view_layer.update()
    box = np.array([list(o.matrix_world @ Vector(c)) for o in todo for c in o.bound_box])
    size = float((box.max(axis=0) - box.min(axis=0)).max())
    if size <= 0:
        return {"error": "the model has no size"}
    px_m = size / float(seen_px)
    before = {o.name: _md_tris(o.data) for o in todo}
    keep = {}
    for o in todo:                                              # linked copies stay linked: a shared mesh is made lighter once
        if o.data.name not in keep:
            keep[o.data.name] = o.data.copy()
    meshes = {}
    for o in todo:
        meshes.setdefault(o.data.name, []).append(o)
    steps = {"start": sum(before.values())}
    count = lambda: sum(_md_tris(o.data) for o in todo)
    # 1. flat areas
    bends = lambda users: np.any([_md_bending(o) for o in users], axis=0)
    for title, users in meshes.items():
        _md_flat(users[0].data, stay=bends(users))
    steps["flat areas"] = count()
    # 2. faces nobody can see
    moving = [o for o in todo if any(m.type == "ARMATURE" for m in o.modifiers) or o.animation_data or (o.parent and o.parent.type == "ARMATURE")]
    if frames is None:
        sc = bpy.context.scene
        frames = [sc.frame_current] if not moving else sorted({sc.frame_current, *[int(round(sc.frame_start + (sc.frame_end - sc.frame_start) * k / 6)) for k in range(7)]})
    hidden, never = 0, []
    if drop_hidden:
        seen = _md_seen(todo, frames, size / 500.0)             # what these pictures miss is asked with rays
        for title, users in meshes.items():
            look = np.any([seen[o.name] for o in users], axis=0)
            if not look.any():
                never += [o.name for o in users]
            if look.all() or not look.any():
                continue
            bm = bmesh.new()
            bm.from_mesh(users[0].data)
            bm.faces.ensure_lookup_table()
            gone = [bm.faces[i] for i in np.flatnonzero(~look)]
            hidden += len(gone)
            bmesh.ops.delete(bm, geom=gone, context="FACES")
            bm.to_mesh(users[0].data)
            bm.free()
            _md_flat(users[0].data, stay=bends(users))
        steps["hidden faces"] = count()
    # 3. corners whose loss does not show, object by object
    images: Dict[str, Any] = {}
    pictures: Dict[str, Any] = {}

    def lighten(change: float, floor: int):
        for title, users in list(meshes.items()):
            state = users[0].data
            now = _md_tris(state)
            if now <= 8 or count() <= floor:
                continue
            test = bpy.data.objects.new("_kit_ref", state)
            bpy.context.scene.collection.objects.link(test)
            test.matrix_world = max(users, key=lambda q: abs(q.matrix_world.determinant())).matrix_world
            made = []
            try:
                bpy.context.view_layer.update()
                if title not in pictures:                       # the model before this step, once
                    scene = _pl_scene([test], True)
                    mats = [m for m in test.data.materials if m]
                    painted = len(mats) > 1 or any(m.node_tree and any(n.type in ("TEX_IMAGE", "VERTEX_COLOR", "ATTRIBUTE") for n in m.node_tree.nodes) for m in mats)
                    old = _MdSkin(scene, images, painted)
                    n = int(min(6000, max(600, old.area.sum() / (3 * px_m) ** 2)))
                    t, u, v = old.places(n)
                    pictures[title] = (old, painted, (*old.at(t, u, v), np.concatenate([np.ones(n), np.zeros(len(t) - n)])))
                old, painted, spots = pictures[title]
                shift = change * px_m
                test.data = state
                bpy.context.view_layer.update()
                here = _pl_scene([test])["co"]                  # corners of the state in the world
                tree = KDTree(len(here))
                for i, q in enumerate(here):
                    tree.insert(q, i)
                tree.balance()
                guard = bends(users)
                ends = np.empty(len(state.edges) * 2, np.int32)
                state.edges.foreach_get("vertices", ends)
                ends = ends.reshape(-1, 2)
                if guard.any():                                 # joints keep their rings
                    guard[ends[guard[ends].any(axis=1)].ravel()] = True
                good, best, pace, tries = 1.0, None, 0.2, 0
                while tries < 28 and pace > 0.012 and good * now > 5:
                    tries += 1
                    me = _md_reduced(state, good * (1 - pace), np.flatnonzero(guard) if guard.any() else None)
                    made.append(me)
                    n = _md_tris(me)
                    if n >= now * good - 1:                     # nothing came off: all that is left is needed, or the step was too small
                        if guard.any() or pace > 0.5:
                            break
                        pace *= 1.7
                        continue
                    test.data = me
                    bpy.context.view_layer.update()
                    new = _pl_scene([test], True)
                    if n < 4 or not len(new["tri"]):
                        pace /= 2
                        continue
                    bad = _md_differs(old, spots, _MdSkin(new, images, painted), shift)
                    if not len(bad):
                        good, best, pace = n / now, me, min(0.35, pace * 1.35)
                        continue
                    if len(bad) > 0.05 * len(spots[0]):         # too much at once: a smaller step
                        pace /= 2
                        continue
                    more = np.zeros(len(here), bool)            # keep the corners where it showed, take others instead
                    for q in bad:
                        _, i, dist = tree.find(q)
                        more[i] = True
                        for _, j, _ in tree.find_range(q, 1.2 * shift):
                            more[j] = True
                    ring = ends[more[ends].any(axis=1)]         # a corner stays put only when its neighbours stay too
                    more[ring.ravel()] = True
                    more &= ~guard
                    guard |= more
                    if not more.any():
                        pace /= 2
                if best is not None:
                    made.remove(best)
                    for u in users:
                        u.data = best
                    _md_flat(best, stay=bends(users))
                    if state.users == 0:
                        bpy.data.meshes.remove(state)
                    best.name = title
            finally:
                bpy.data.objects.remove(test, do_unlink=True)
                for me in made:
                    if me.users == 0:
                        bpy.data.meshes.remove(me)
    def moved() -> float:
        """How far the surface really moved, in pixels of the screen: the farthest place of all objects."""
        most = 0.0
        for title, (old, painted, spots) in pictures.items():
            o = max(meshes[title], key=lambda q: abs(q.matrix_world.determinant()))
            test = bpy.data.objects.new("_kit_ref", o.data)
            bpy.context.scene.collection.objects.link(test)
            test.matrix_world = o.matrix_world
            try:
                bpy.context.view_layer.update()
                most = max(most, float(_MdSkin(_pl_scene([test], True), images, False).nearest(spots[0])[0].max()))
            finally:
                bpy.data.objects.remove(test, do_unlink=True)
        return most / px_m
    change = float(max_change_px)
    goal = int(target_tris) if target_tris else 0
    if not goal or count() > goal:
        lighten(change, goal)
        steps["corners that do not show"] = count()
        rounds = 0
        while goal and count() > goal and rounds < 6:           # the allowed change grows until the budget is met
            change *= 1.45
            rounds += 1
            lighten(change, goal)
        if goal and count() > goal:                             # the rest comes off evenly
            for _ in range(4):
                share = 0.985 * goal / count()
                for title, users in list(meshes.items()):
                    state = users[0].data
                    if _md_tris(state) > 8:
                        less = _md_reduced(state, share)
                        for u in users:
                            u.data = less
                        if state.users == 0:
                            bpy.data.meshes.remove(state)
                        less.name = title
                if count() <= goal:
                    break
        if rounds:
            steps["down to the budget"] = count()
    shift = moved()
    for title, users in meshes.items():
        _md_quads(users[0].data)
    after = {o.name: _md_tris(o.data) for o in todo}
    total = sum(after.values())
    # where the triangles are now, against how much of the picture each object fills
    scene = _pl_scene(todo)
    area = np.zeros(len(scene["names"]))
    for toward, right, up in _md_sides()[:6]:
        u, v = scene["co"] @ right / px_m, -(scene["co"] @ up) / px_m
        x0, y0 = math.floor(u.min()), math.floor(v.min())
        ids = _pl_raster(np.stack([u - x0, v - y0], axis=1), -(scene["co"] @ toward), scene["tri"], int(np.ptp(u)) + 2, int(np.ptp(v)) + 2)[0]
        got = np.bincount(scene["obj"][ids[ids >= 0]], minlength=len(area))
        area += got
    share = area / max(1.0, area.sum())
    heavy = sorted(({"object": n, "tris": after[n], "share_of_tris": round(after[n] / max(1, total), 3), "share_of_picture": round(float(s), 3)} for n, s in zip(scene["names"], share)),
                   key=lambda d: -d["share_of_tris"] / max(0.004, d["share_of_picture"]))
    res: Dict[str, Any] = {"tris_before": steps["start"], "tris_after": total, "saved": f"{100 * (1 - total / max(1, steps['start'])):.0f} %", "steps": steps, "seen_px": int(seen_px), "change_px": round(shift, 2),
                           "objects": {n: [before[n], after[n]] for n in before if before[n] != after[n]} if len(before) <= 40 else {"changed": sum(before[n] != after[n] for n in before), "of": len(before)},
                           "heaviest": [h for h in heavy if h["tris"] > 12][:6]}
    if hidden:
        res["hidden_faces_removed"] = hidden
        res["checked_frames"] = list(frames)
        res["note"] = "faces that cannot be seen are gone, so some parts are open inside: fine for games and film, not for 3D printing (drop_hidden=False)"
    if never:
        res["never_seen"] = never
        res["note"] = (res.get("note", "") + f" Nothing of {never[:6]} is ever seen: delete them if no other shot or pose shows them").strip()
    if goal:
        res["under_budget"] = total <= goal
        if total > goal or shift > 2.5:
            res["hint"] = "this budget shows. Better: fewer or simpler parts, frames and small details as paint (material_from_ref), round parts with fewer sides"
    if skipped:
        res["skipped"] = skipped
    if dry_run:
        for title, users in meshes.items():
            mine = users[0].data
            for u in users:
                u.data = keep[title]
            if mine.users == 0:
                bpy.data.meshes.remove(mine)
            keep[title].name = title
        res["dry_run"] = True
        return res
    for title, me in keep.items():
        if keep_original:
            for u in meshes[title][:1]:
                c = u.copy()
                c.data, c.name = me, f"{u.name}_Full"
                c.animation_data_clear()
                for col in u.users_collection:
                    col.objects.link(c)
                c.hide_render = True
                c.hide_set(True)
        elif me.users == 0:
            bpy.data.meshes.remove(me)
    res["next"] = "look at it from the front and one corner, then the audit. Smaller on the screen (far away, small phone): a lower seen_px or target_tris"
    return res
