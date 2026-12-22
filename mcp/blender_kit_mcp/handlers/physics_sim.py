"""
Physics and moving nature for blender-kit v4.4.

  kit_sim  cloth        flags, capes, curtains, tablecloths: fabric presets, pinned side, colliders, wind
           soft_body    jelly, balloons, rubber
           rigid_body   things that fall, stack, topple and collide; baked to plain keys
           fracture     cut a closed mesh into Voronoi pieces (no add-on needed), break it at a frame
           ocean        animated sea with foam
           rain, snow, dust, embers   falling or drifting instances that loop and need no bake
           smoke, fire  a procedural volume: any frame renders at once, nothing to simulate
           wind         a force field for the others
           bake         carry on a cloth or soft body bake that ran out of time
           list, remove

A call answers within about a minute: long bakes stop at a frame and say how to carry on.
"""
import math
import random
import time
from typing import Any, Dict, List, Optional, Tuple

try:
    import bpy
    import bmesh
    from mathutils import Matrix, Vector
    from mathutils.bvhtree import BVHTree as _PsBVH
except ImportError:
    bpy = None
    bmesh = None
    Matrix = None
    Vector = None
    _PsBVH = None

try:
    import numpy as np
except ImportError:
    np = None

try:
    from .modeling_subd import _get_or_create_collection
    from .film_scene import _fs_action_name, _fs_bounds, _fs_color, _fs_expand, _fs_remove, _fs_set_interp, _fs_set_modifier_input
    from .object_pipeline import _op_fcurves
    from .reference_match import _rm_apply_all, _rm_remove_object, _rm_world_arrays
except ImportError:
    from modeling_subd import _get_or_create_collection
    from film_scene import _fs_action_name, _fs_bounds, _fs_color, _fs_expand, _fs_remove, _fs_set_interp, _fs_set_modifier_input
    from object_pipeline import _op_fcurves
    from reference_match import _rm_apply_all, _rm_remove_object, _rm_world_arrays

_PS_KINDS = ("cloth", "soft_body", "rigid_body", "fracture", "ocean", "rain", "snow", "dust", "embers", "smoke", "fire", "wind",
             "bake", "list", "remove")
_PS_BUDGET_S = 55.0  # an MCP call has 90 seconds in all
# mass (kg per vertex), tension, compression, shear, bending, damping (tension, compression, shear, bending), quality
_PS_FABRICS = {
    "cotton": (0.3, 15.0, 15.0, 5.0, 0.5, (5.0, 5.0, 5.0, 0.5), 5),
    "silk": (0.15, 5.0, 5.0, 5.0, 0.05, (0.0, 0.0, 0.0, 0.5), 5),
    "denim": (1.0, 40.0, 40.0, 40.0, 10.0, (25.0, 25.0, 25.0, 0.5), 12),
    "leather": (0.4, 80.0, 80.0, 80.0, 150.0, (25.0, 25.0, 25.0, 0.5), 15),
    "rubber": (3.0, 15.0, 15.0, 15.0, 25.0, (25.0, 25.0, 25.0, 0.5), 7),
}
_PS_SOFT = {  # goal (how much it keeps its place), pull, push, bend, damping, mass
    "jelly": (0.0, 0.55, 0.55, 0.35, 2.0, 1.0), "rubber": (0.0, 0.9, 0.9, 6.0, 4.0, 1.5), "balloon": (0.0, 0.8, 0.8, 1.5, 1.0, 0.2),
    "flesh": (0.75, 0.5, 0.5, 0.4, 5.0, 1.0),
}


def _ps_run_on(owner) -> None:
    """Straight keys that go on for ever, for clocks (ocean time, climbing noise)."""
    for fc in _op_fcurves(owner):
        fc.extrapolation = "LINEAR"
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"


def _ps_scene_frames(frames) -> Tuple[int, int]:
    sc = bpy.context.scene
    return (int(frames[0]), int(frames[1])) if frames else (sc.frame_start, sc.frame_end)


def _ps_pin_group(ob, pin: str, share: float) -> Tuple[Optional[str], int]:
    """A vertex group for the pinned part: a side of the mesh in world space, or an existing group."""
    if not pin or str(pin).lower() == "none":
        return None, 0
    vg = ob.vertex_groups.get(pin)
    if vg is not None:
        return vg.name, sum(1 for v in ob.data.vertices for g in v.groups if g.group == vg.index and g.weight > 0)
    axis, sign = {"top": (2, 1), "bottom": (2, -1), "left": (0, -1), "right": (0, 1), "front": (1, -1), "back": (1, 1)}.get(str(pin).lower(), (None, 0))
    if axis is None:
        return None, -1
    co = [ob.matrix_world @ v.co for v in ob.data.vertices]
    vals = [sign * c[axis] for c in co]
    hi, lo = max(vals), min(vals)
    limit = hi - max(1e-6, float(share)) * max(hi - lo, 1e-9)
    idx = [i for i, v in enumerate(vals) if v >= limit]
    old = ob.vertex_groups.get("PIN")
    if old:
        ob.vertex_groups.remove(old)
    vg = ob.vertex_groups.new(name="PIN")
    vg.add(idx, 1.0, "REPLACE")
    return "PIN", len(idx)


def _ps_collider(ob, thickness: float) -> None:
    m = next((m for m in ob.modifiers if m.type == "COLLISION"), None) or ob.modifiers.new("KIT_COLLISION", "COLLISION")
    if m.settings is not None:
        m.settings.thickness_outer = max(0.001, min(1.0, thickness))
        m.settings.cloth_friction = 8.0


def _ps_cache_of(ob):
    for m in ob.modifiers:
        if m.type in ("CLOTH", "SOFT_BODY"):
            return m, m.point_cache
    return None, None


def _ps_run_cache(ob, budget: float) -> Dict[str, Any]:
    """Step through the frames so the cache fills, then turn the cache into a bake that saves with the file."""
    m, pc = _ps_cache_of(ob)
    if m is None:
        return {"error": f"'{ob.name}' has no cloth or soft body"}
    if pc.is_baked:
        return {"baked": True, "frames": [pc.frame_start, pc.frame_end]}
    sc = bpy.context.scene
    keep = sc.frame_current
    f0, f1 = pc.frame_start, pc.frame_end
    at = int(ob.get("kit_sim_frame", f0 - 1))
    t0 = time.time()
    f = at + 1 if f0 <= at < f1 else f0
    if f == f0:
        sc.frame_set(f0)
        f += 1
    while f <= f1:
        sc.frame_set(f)
        ob["kit_sim_frame"] = f
        f += 1
        if time.time() - t0 > budget:
            break
    done = f > f1
    per = (time.time() - t0) / max(1, f - 1 - max(at, f0 - 1))
    out = {"baked": False, "frame": f - 1, "frames": [f0, f1], "seconds_per_frame": round(per, 3)}
    if done:
        try:
            with bpy.context.temp_override(scene=sc, active_object=ob, object=ob, point_cache=pc):
                bpy.ops.ptcache.bake_from_cache()
        except RuntimeError as exc:
            out["note"] = f"the cache is full but could not be baked: {str(exc)[:120]}"
        out["baked"] = bool(pc.is_baked)
        ob["kit_sim_frame"] = f0 - 1
        sc.frame_set(max(f0, min(f1, keep)))
    else:
        out["next"] = f"sim_setup(kind='bake', objects=['{ob.name}']) carries on from frame {f}"
    return out


def _ps_shape_keys(ob, frames, step: int, loop: bool) -> Dict[str, Any]:
    """The simulated shape as a plain mesh with one shape key per sample, so it exports as morph targets."""
    sc = bpy.context.scene
    f0, f1 = frames
    step = max(1, int(step))
    samples = list(range(f0, f1 + 1, step))
    if len(samples) > 80:
        step = math.ceil((f1 - f0 + 1) / 80)
        samples = list(range(f0, f1 + 1, step))
    shapes = []
    for f in samples:
        sc.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        ev = ob.evaluated_get(dg)
        me = ev.to_mesh()
        a = np.empty(len(me.vertices) * 3, dtype=np.float32)
        me.vertices.foreach_get("co", a)
        shapes.append(a)
        ev.to_mesh_clear()
    if len({len(s) for s in shapes}) != 1:
        return {"error": "the vertex count changes over time, so it cannot become shape keys"}
    if loop and len(shapes) > 6:
        # melt the end into the beginning so the clip repeats without a jump
        n = max(2, len(shapes) // 4)
        for i in range(n):
            t = (i + 1) / n
            t = t * t * (3 - 2 * t)
            k = len(shapes) - n + i
            shapes[k] = shapes[k] * (1 - t) + shapes[0] * t
    sc.frame_set(f0)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
    name = f"{ob.name}_Baked"
    old = bpy.data.objects.get(name)
    if old:
        _rm_remove_object(old)
    new = bpy.data.objects.new(name, me)
    new.matrix_world = ob.matrix_world.copy()
    (ob.users_collection[0] if ob.users_collection else sc.collection).objects.link(new)
    me.vertices.foreach_set("co", shapes[0])
    new.shape_key_add(name="Basis", from_mix=False)
    blocks = []
    for f, s in zip(samples[1:], shapes[1:]):
        kb = new.shape_key_add(name=f"F{f:04d}", from_mix=False)
        kb.data.foreach_set("co", s)
        blocks.append((f, kb))
    for i, (f, kb) in enumerate(blocks):
        before = samples[i]
        for frame, val in ((before, 0.0), (f, 1.0)) + (((blocks[i + 1][0], 0.0),) if i + 1 < len(blocks) else ()):
            kb.value = val
            kb.keyframe_insert("value", frame=frame)
        kb.value = 0.0
    _fs_action_name(me.shape_keys, f"AN_{ob.name}_sim" + ("_loop" if loop else ""))
    _fs_set_interp(me.shape_keys, "LINEAR")
    ob.hide_render = ob.hide_viewport = True
    return {"object": new.name, "shape_keys": len(blocks), "step": step, "loop": bool(loop), "source_hidden": ob.name}


# ---------------------------------------------------------------------------------------------- rigid bodies
def _ps_center_origin(ob) -> bool:
    """Bodies turn around their origin, so move it to the middle of the volume without moving the object."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    vol, c = 0.0, Vector()
    for f in bm.faces:
        v = [l.vert.co for l in f.loops]
        for i in range(1, len(v) - 1):
            d = v[0].dot(v[i].cross(v[i + 1])) / 6.0
            vol += d
            c += (v[0] + v[i] + v[i + 1]) / 4.0 * d
    bm.free()
    if abs(vol) < 1e-15:
        cs = [Vector(p) for p in ob.bound_box]
        c = sum(cs, Vector()) / 8.0
    else:
        c /= vol
    if c.length < 1e-6:
        return False
    if ob.data.users > 1:
        ob.data = ob.data.copy()
    ob.data.transform(Matrix.Translation(-c))
    ob.matrix_world = ob.matrix_world @ Matrix.Translation(c)
    return True


def _ps_rigid_off(ob) -> None:
    """Take an object out of the rigid body world, settings included."""
    if ob.rigid_body is not None:
        try:
            with bpy.context.temp_override(object=ob, active_object=ob, selected_objects=[ob], scene=bpy.context.scene):
                bpy.ops.rigidbody.object_remove()
        except RuntimeError:
            pass
    rw = bpy.context.scene.rigidbody_world
    if rw and rw.collection and ob.name in rw.collection.objects:
        rw.collection.objects.unlink(ob)


def _ps_rigid_world(f0: int, f1: int, substeps: int):
    sc = bpy.context.scene
    if sc.rigidbody_world is None:
        bpy.ops.rigidbody.world_add()
    rw = sc.rigidbody_world
    if rw.collection is None:
        rw.collection = bpy.data.collections.get("COL_RigidBodies") or bpy.data.collections.new("COL_RigidBodies")
    if hasattr(rw, "substeps_per_frame"):
        rw.substeps_per_frame = int(substeps)
    rw.solver_iterations = 20
    rw.point_cache.frame_start, rw.point_cache.frame_end = f0, f1
    return rw


def _ps_rigid_bake(objs, f0: int, f1: int, lead: int, budget: float) -> Dict[str, Any]:
    """Step the simulation and write each body's path as plain keys, then take it out of the physics world.
    (Blender's own bake_to_keyframes needs a window; sampling does not.) lead = frames before f0 that give a
    body its start speed; they are played but not kept."""
    sc = bpy.context.scene
    paths: Dict[str, List[Any]] = {o.name: [] for o in objs}
    t0 = time.time()
    for f in range(f0 - lead, f1 + 1):
        sc.frame_set(f)
        if f >= f0:
            dg = bpy.context.evaluated_depsgraph_get()
            for o in objs:
                paths[o.name].append(o.evaluated_get(dg).matrix_world.copy())
        if time.time() - t0 > budget and f < f1:
            return {"error": f"too slow: frame {f} of {f1} after {int(budget)} s. Use fewer or simpler bodies (shape='box') or fewer frames"}
    moved = {}
    for o in objs:
        _ps_rigid_off(o)
        hidden = [(fc.data_path, [(k.co.x, k.co.y) for k in fc.keyframe_points]) for fc in _op_fcurves(o) if fc.data_path.startswith("hide_")]
        o.animation_data_clear()  # helper keys and old paths would fight the new ones
        o.rotation_mode = "QUATERNION"
        ms = paths[o.name]
        inv = o.parent.matrix_world.inverted() if o.parent else None
        locs, quats = [], []
        for m in ms:
            loc, q, _ = (inv @ m if inv else m).decompose()
            if quats and q.dot(quats[-1]) < 0:
                q.negate()
            locs.append(loc)
            quats.append(q)

        def same(a: int, b: int) -> bool:
            return (locs[a] - locs[b]).length < 1e-5 and quats[a].rotation_difference(quats[b]).angle < 1e-4

        for i in range(len(ms)):
            if 0 < i < len(ms) - 1 and same(i, i - 1) and same(i, i + 1):
                continue  # a resting body needs no keys
            o.location, o.rotation_quaternion = locs[i], quats[i]
            o.keyframe_insert("location", frame=f0 + i)
            o.keyframe_insert("rotation_quaternion", frame=f0 + i)
        _fs_set_interp(o, "LINEAR")
        for path, keys in hidden:
            for f, val in keys:
                setattr(o, path, bool(val))
                o.keyframe_insert(path, frame=f)
        _fs_action_name(o, f"AN_{o.name}_fall")
        moved[o.name] = round((ms[-1].translation - ms[0].translation).length, 3)
    rest = all((paths[o.name][-1].translation - paths[o.name][-2].translation).length < 0.02 * max(o.dimensions) for o in objs if len(paths[o.name]) > 1)
    return {"baked": True, "frames": [f0, f1], "moved_m": dict(list(moved.items())[:20]), "resting_at_end": rest}


# ---------------------------------------------------------------------------------------------- fracture
def _ps_cell(point, others, lo, hi, col):
    """The Voronoi cell of a point inside a box, as a closed convex mesh object."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    size, mid = hi - lo, (hi + lo) / 2
    for v in bm.verts:
        v.co = Vector((v.co.x * size.x, v.co.y * size.y, v.co.z * size.z)) + mid
    reach = max((v.co - point).length for v in bm.verts)
    for q in sorted(others, key=lambda p: (p - point).length_squared):
        d = q - point
        if d.length / 2 > reach:
            break
        geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
        res = bmesh.ops.bisect_plane(bm, geom=geom, dist=1e-9, plane_co=(point + q) / 2, plane_no=d.normalized(), clear_outer=True)
        edges = [e for e in res["geom_cut"] if isinstance(e, bmesh.types.BMEdge)]
        if edges:
            bmesh.ops.edgeloop_fill(bm, edges=edges)
        if not bm.verts:
            bm.free()
            return None
        reach = max((v.co - point).length for v in bm.verts)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("_kit_cell")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("_kit_cell", me)
    col.objects.link(ob)
    return ob


def _ps_volume(me) -> float:
    bm = bmesh.new()
    bm.from_mesh(me)
    v = bm.calc_volume(signed=False)
    bm.free()
    return v


def _ps_fracture(ob, pieces: int, impact, spread: float, seed: int, gap: float, inside_color, budget: float) -> Dict[str, Any]:
    sc = bpy.context.scene
    dg = bpy.context.evaluated_depsgraph_get()
    src_me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg), depsgraph=dg)
    src_me.transform(ob.matrix_world)
    bm = bmesh.new()
    bm.from_mesh(src_me)
    open_edges = sum(1 for e in bm.edges if not e.is_manifold)
    whole = bm.calc_volume(signed=False)
    bm.free()
    if open_edges or whole <= 0:
        bpy.data.meshes.remove(src_me)
        return {"error": f"the mesh must be closed to break into solid pieces ({open_edges} open edges): run mesh_modifier recipe 'voxelize' or close the holes"}
    co = np.empty(len(src_me.vertices) * 3, dtype=np.float32)
    src_me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    lo, hi = Vector(co.min(axis=0)), Vector(co.max(axis=0))
    size = max(hi - lo)
    src_me.calc_loop_triangles()
    bvh = _PsBVH.FromPolygons(co.tolist(), [tuple(t.vertices) for t in src_me.loop_triangles], all_triangles=True)

    def inside(p):
        n, at, d = 0, p.copy(), Vector((0.31, 0.17, 0.94)).normalized()
        for _ in range(64):
            hit = bvh.ray_cast(at, d)
            if hit[0] is None:
                break
            n += 1
            at = hit[0] + d * size * 1e-5
        return n % 2 == 1

    rnd = random.Random(int(seed))
    want = max(2, min(int(pieces), 150))
    pts: List[Any] = []
    tries = 0
    while len(pts) < want and tries < want * 400:
        tries += 1
        if impact is not None and rnd.random() < 0.65:  # small pieces near the hit, big ones far away
            p = Vector(impact) + Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, 1))) * size * 0.22 * spread
        else:
            p = Vector((rnd.uniform(lo.x, hi.x), rnd.uniform(lo.y, hi.y), rnd.uniform(lo.z, hi.z)))
        if all((p - q).length > size * 1e-3 for q in pts) and inside(p):
            pts.append(p)
    if len(pts) < 2:
        bpy.data.meshes.remove(src_me)
        return {"error": "could not place points inside the mesh"}
    short = ob.name.removeprefix("SM_")
    col = _get_or_create_collection(f"COL_{short}_Pieces")
    for o in list(col.objects):
        _rm_remove_object(o)
    inner = bpy.data.materials.get(f"MAT_{short}_Inside") or bpy.data.materials.new(f"MAT_{short}_Inside")
    try:
        inner.use_nodes = True
    except (AttributeError, TypeError):
        pass
    bsdf = next((n for n in inner.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*_fs_color(inside_color, (0.25, 0.22, 0.2)), 1.0)
        bsdf.inputs["Roughness"].default_value = 0.9
    inner.diffuse_color = (*_fs_color(inside_color, (0.25, 0.22, 0.2)), 1.0)
    items = bpy.types.BooleanModifier.bl_rna.properties["solver"].enum_items.keys()
    solvers = [s for s in ("MANIFOLD", "EXACT") if s in items]
    pad = Vector((1, 1, 1)) * size * 0.05
    made, total = [], 0.0
    t0 = time.time()
    for i, p in enumerate(pts):
        if time.time() - t0 > budget:
            for o in made:
                _rm_remove_object(o)
            bpy.data.meshes.remove(src_me)
            return {"error": f"too slow after {i} pieces: use fewer pieces or a simpler mesh"}
        cell = _ps_cell(p, [q for j, q in enumerate(pts) if j != i], lo - pad, hi + pad, col)
        if cell is None:
            continue
        if gap:
            for v in cell.data.vertices:
                v.co += (p - v.co).normalized() * min(gap, (p - v.co).length * 0.2)
        cell_vol = _ps_volume(cell.data)
        piece = None
        for solver in solvers:
            cand = bpy.data.objects.new("_kit_piece", src_me.copy())
            col.objects.link(cand)
            mod = cand.modifiers.new("cut", "BOOLEAN")
            mod.operation, mod.object, mod.solver = "INTERSECT", cell, solver
            _rm_apply_all(cand)
            vol = _ps_volume(cand.data) if len(cand.data.polygons) else 0.0
            if 0 < vol <= cell_vol * 1.02:
                piece = cand
                break
            _rm_remove_object(cand)
        _rm_remove_object(cell)
        if piece is None or vol < whole * 1e-5:
            if piece is not None:
                _rm_remove_object(piece)
            continue
        total += vol
        me = piece.data
        if not len(me.materials):  # a mesh without a material: its skin keeps an empty slot, or the cut colour covers it too
            me.materials.append(None)
        if inner.name not in [m.name for m in me.materials if m]:
            me.materials.append(inner)
        slot = [m.name if m else "" for m in me.materials].index(inner.name)
        for f in me.polygons:  # new faces are the ones that do not lie on the old skin
            near = bvh.find_nearest(f.center)
            if near[0] is None or near[3] > size * 2e-4:
                f.material_index = slot
        piece.name = f"SM_{short}_Piece_{len(made) + 1:02d}"
        me.name = piece.name
        _ps_center_origin(piece)
        made.append(piece)
    bpy.data.meshes.remove(src_me)
    if len(made) < 2:
        for o in made:
            _rm_remove_object(o)
        return {"error": "the cut gave no pieces: check that the mesh is closed and not self-intersecting"}
    sc.view_layers.update()
    tris = [sum(len(f.vertices) - 2 for f in o.data.polygons) for o in made]
    return {"pieces": [o.name for o in made], "count": len(made), "collection": col.name, "volume_kept": round(total / whole, 3),
            "tris_per_piece": [min(tris), max(tris)], "inside_material": inner.name}


# ---------------------------------------------------------------------------------------------- weather
def _ps_weather(kind: str, name: str, size, center, count: int, speed: float, drift, scale: float, seed: int, color, seconds: float, col) -> Dict[str, Any]:
    """Falling or drifting instances: each point moves by scene time and wraps around inside the box, so there is
    nothing to bake, any frame is right, and the clip repeats after `seconds`."""
    ng_name = "GN_KIT_Weather"
    old = bpy.data.objects.get(name)
    if old:
        _fs_remove(old)
    ng = bpy.data.node_groups.get(ng_name)
    if ng is None:
        ng = bpy.data.node_groups.new(ng_name, "GeometryNodeTree")
        ng.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        for label, kind_s in (("Size", "NodeSocketVector"), ("Drift", "NodeSocketVector"), ("Sway", "NodeSocketFloat"),
                              ("SwayRate", "NodeSocketFloat"), ("Object", "NodeSocketObject")):
            ng.interface.new_socket(name=label, in_out="INPUT", socket_type=kind_s)
        ng.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        N, L = ng.nodes, ng.links
        gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
        now, pos = N.new("GeometryNodeInputSceneTime"), N.new("GeometryNodeInputPosition")

        def vm(op, a=None, b=None, scale_in=None):
            n = N.new("ShaderNodeVectorMath")
            n.operation = op
            if a is not None:
                L.new(a, n.inputs[0]) if hasattr(a, "links") else None
            if b is not None:
                if hasattr(b, "links"):
                    L.new(b, n.inputs[1])
                else:
                    n.inputs[1].default_value = b
            if scale_in is not None:
                L.new(scale_in, next(s for s in n.inputs if s.name == "Scale"))
            return n.outputs[0]

        def attr(label, dtype):
            n = N.new("GeometryNodeInputNamedAttribute")
            n.data_type = dtype
            n.inputs["Name"].default_value = label
            return next(o for o in n.outputs if o.name == "Attribute" and o.enabled)

        rate, phase = attr("rate", "FLOAT"), attr("phase", "FLOAT")
        t = N.new("ShaderNodeMath")
        t.operation = "MULTIPLY"
        L.new(now.outputs["Seconds"], t.inputs[0])
        L.new(rate, t.inputs[1])
        moved = vm("ADD", pos.outputs[0], vm("SCALE", gi.outputs["Drift"], None, t.outputs[0]))
        half = vm("SCALE", gi.outputs["Size"], None, None)
        next(s for s in ng.nodes[-1].inputs if s.name == "Scale").default_value = 0.5
        wrapped = vm("SUBTRACT", vm("MODULO", vm("ADD", vm("MODULO", vm("ADD", moved, half), gi.outputs["Size"]), gi.outputs["Size"]), gi.outputs["Size"]), half)
        ang = N.new("ShaderNodeMath")  # sway: a slow circle with its own phase
        ang.operation = "MULTIPLY_ADD"
        L.new(now.outputs["Seconds"], ang.inputs[0])
        L.new(gi.outputs["SwayRate"], ang.inputs[1])
        L.new(phase, ang.inputs[2])
        sin, cos = N.new("ShaderNodeMath"), N.new("ShaderNodeMath")
        sin.operation, cos.operation = "SINE", "COSINE"
        L.new(ang.outputs[0], sin.inputs[0])
        L.new(ang.outputs[0], cos.inputs[0])
        xyz = N.new("ShaderNodeCombineXYZ")
        L.new(sin.outputs[0], xyz.inputs[0])
        L.new(cos.outputs[0], xyz.inputs[1])
        final = vm("ADD", wrapped, vm("SCALE", xyz.outputs[0], None, gi.outputs["Sway"]))
        setp, m2p = N.new("GeometryNodeSetPosition"), N.new("GeometryNodeMeshToPoints")
        L.new(gi.outputs["Geometry"], setp.inputs["Geometry"])
        L.new(final, setp.inputs["Position"])
        L.new(setp.outputs[0], m2p.inputs["Mesh"])
        info, inst = N.new("GeometryNodeObjectInfo"), N.new("GeometryNodeInstanceOnPoints")
        L.new(gi.outputs["Object"], info.inputs["Object"])
        L.new(m2p.outputs[0], inst.inputs["Points"])
        L.new(info.outputs["Geometry"], inst.inputs["Instance"])
        L.new(attr("rot", "FLOAT_VECTOR"), inst.inputs["Rotation"])
        L.new(attr("scl", "FLOAT"), inst.inputs["Scale"])
        L.new(inst.outputs[0], go.inputs[0])
    size = Vector(size)
    rng = np.random.default_rng(int(seed))
    pts = (rng.random((count, 3)) - 0.5) * np.array(size)
    vel = {"rain": Vector((0, 0, -9.0)), "snow": Vector((0, 0, -0.9)), "dust": Vector((0, 0, 0.03)), "embers": Vector((0, 0, 0.9))}[kind] * float(speed)
    vel += Vector(drift or (0, 0, 0))
    # whole trips through the box and whole sway circles per loop make the clip repeat exactly
    rate = rng.uniform(0.8, 1.25, count)
    sway_rate, loop_note = 1.6, None
    if seconds and size.z > 0 and abs(vel.z) > 1e-6:
        trips = np.maximum(1, np.round(rate * abs(vel.z) * seconds / size.z))
        rate = trips * size.z / (abs(vel.z) * seconds)
        sway_rate = 2 * math.pi * max(1, round(1.6 * seconds / (2 * math.pi))) / seconds
        sideways = abs(vel.x) > 1e-6 or abs(vel.y) > 1e-6
        loop_note = "repeats, except for the sideways drift: leave drift out for an exact loop" if sideways else "repeats exactly"
    unit = 0.01 * float(scale)
    me_i = bpy.data.meshes.new(f"_KIT_{name}_Unit")
    bm = bmesh.new()
    if kind == "rain":
        ln = 0.035 * max(1.0, vel.length)
        bmesh.ops.create_cone(bm, cap_ends=False, segments=4, radius1=unit * 0.16, radius2=unit * 0.16, depth=ln * float(scale))
        bmesh.ops.transform(bm, matrix=vel.to_track_quat("-Z", "Y").to_matrix().to_4x4(), verts=bm.verts)
    else:
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=unit * {"snow": 1.2, "dust": 0.18, "embers": 0.55}[kind])
    bm.to_mesh(me_i)
    bm.free()
    unit_ob = bpy.data.objects.new(f"_KIT_{name}_Unit", me_i)
    unit_ob.hide_render = unit_ob.hide_viewport = True
    col.objects.link(unit_ob)
    mat = bpy.data.materials.get(f"MAT_{name}") or bpy.data.materials.new(f"MAT_{name}")
    try:
        mat.use_nodes = True
    except (AttributeError, TypeError):
        pass
    base = _fs_color(color, {"rain": (0.65, 0.75, 0.85), "snow": (0.9, 0.93, 1.0), "dust": (0.8, 0.72, 0.6), "embers": (1.0, 0.28, 0.04)}[kind])
    bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*base, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.3 if kind == "rain" else 0.8
        glow = next((s for s in bsdf.inputs if s.name in ("Emission Color", "Emission")), None)
        amount = {"rain": 0.25, "snow": 0.25, "dust": 0.35, "embers": 14.0}[kind]
        if glow is not None:
            glow.default_value = (*base, 1.0)
        if "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Strength"].default_value = amount
        if kind == "rain" and "Alpha" in bsdf.inputs:
            bsdf.inputs["Alpha"].default_value = 0.45
            if hasattr(mat, "surface_render_method"):
                mat.surface_render_method = "BLENDED"
            elif hasattr(mat, "blend_method"):
                mat.blend_method = "BLEND"
    me_i.materials.append(mat)
    me = bpy.data.meshes.new(name)
    me.vertices.add(count)
    me.vertices.foreach_set("co", pts.astype(np.float32).ravel())
    me.attributes.new("rate", "FLOAT", "POINT").data.foreach_set("value", rate.astype(np.float32))
    me.attributes.new("phase", "FLOAT", "POINT").data.foreach_set("value", rng.uniform(0, 2 * math.pi, count).astype(np.float32))
    me.attributes.new("scl", "FLOAT", "POINT").data.foreach_set("value", rng.uniform(0.6, 1.4, count).astype(np.float32))
    rot = np.zeros((count, 3), dtype=np.float32) if kind == "rain" else rng.uniform(0, math.pi, (count, 3)).astype(np.float32)
    me.attributes.new("rot", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", rot.ravel())
    me.update()
    ob = bpy.data.objects.new(name, me)
    ob.location = Vector(center)
    ob["kit_sim"] = kind
    col.objects.link(ob)
    mod = ob.modifiers.new("KIT_WEATHER", "NODES")
    mod.node_group = ng
    ids = {it.name: it.identifier for it in ng.interface.items_tree if it.item_type == "SOCKET" and it.in_out == "INPUT"}
    sway = {"rain": 0.0, "snow": 0.18, "dust": 0.12, "embers": 0.22}[kind] * float(scale)
    for label, val in (("Size", tuple(size)), ("Drift", tuple(vel)), ("Sway", sway), ("SwayRate", sway_rate), ("Object", unit_ob)):
        _fs_set_modifier_input(mod, ids[label], label, val)
    ob.update_tag()
    out = {"object": name, "count": count, "speed_mps": round(vel.length, 2), "size_m": [round(v, 2) for v in size], "bake": "none needed"}
    if loop_note:
        out["loop"] = {"seconds": seconds, "note": loop_note}
    return out


# ---------------------------------------------------------------------------------------------- volumes
def _ps_volume_effect(kind: str, name: str, size, location, strength: float, speed: float, detail: float, color, seed: int, col) -> Dict[str, Any]:
    """Smoke or fire as a procedural volume in a box: noise that climbs and changes, cut to the shape of a plume."""
    old = bpy.data.objects.get(name)
    if old:
        _fs_remove(old)
    size = Vector(size)
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        # a hair above the ground: two faces in the same plane flicker
        v.co = Vector((v.co.x * size.x, v.co.y * size.y, (v.co.z + 0.5) * size.z + 0.004 * size.z))
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    ob.location = Vector(location)
    ob.display_type = "WIRE"
    ob["kit_sim"] = kind
    col.objects.link(ob)
    mat = bpy.data.materials.get(f"MAT_{name}") or bpy.data.materials.new(f"MAT_{name}")
    try:
        mat.use_nodes = True
    except (AttributeError, TypeError):
        pass
    if hasattr(mat, "volume_intersection_method"):
        mat.volume_intersection_method = "FAST"
    nt = mat.node_tree
    nt.nodes.clear()
    N, L = nt.nodes, nt.links

    def math_n(op, a, b=None, c=None, clamp=False):
        n = N.new("ShaderNodeMath")
        n.operation, n.use_clamp = op, clamp
        for i, v in enumerate((a, b, c)):
            if v is None:
                continue
            if hasattr(v, "links"):
                L.new(v, n.inputs[i])
            else:
                n.inputs[i].default_value = float(v)
        return n.outputs[0]

    out = N.new("ShaderNodeOutputMaterial")
    tc = N.new("ShaderNodeTexCoord")
    sep = N.new("ShaderNodeSeparateXYZ")
    L.new(tc.outputs["Object"], sep.inputs[0])
    x, y = math_n("DIVIDE", sep.outputs[0], size.x / 2), math_n("DIVIDE", sep.outputs[1], size.y / 2)
    z = math_n("DIVIDE", sep.outputs[2], size.z)
    # noise space: same grain in every direction, moving up
    unit = max(size.x, size.y)
    mp = N.new("ShaderNodeMapping")
    L.new(tc.outputs["Object"], mp.inputs["Vector"])
    noise = N.new("ShaderNodeTexNoise")
    noise.noise_dimensions = "4D"
    L.new(mp.outputs[0], noise.inputs["Vector"])
    noise.inputs["Scale"].default_value = (2.6 if kind == "smoke" else 3.4) * float(detail) / unit
    noise.inputs["Detail"].default_value = 5.0
    noise.inputs["Roughness"].default_value = 0.62
    n_val = noise.outputs[0]
    # shape: narrow at the source, wider above for smoke, closing to a tip for fire; the noise pushes the edge
    r = math_n("SQRT", math_n("ADD", math_n("MULTIPLY", x, x), math_n("MULTIPLY", y, y)))
    if kind == "smoke":
        width = math_n("MULTIPLY_ADD", math_n("POWER", math_n("MAXIMUM", z, 0.0), 0.6), 0.62, 0.22)
    else:
        width = math_n("MULTIPLY", math_n("POWER", math_n("SUBTRACT", 1.0, z, clamp=True), 0.75), 0.72)
    push = math_n("MULTIPLY", math_n("SUBTRACT", n_val, 0.5), 1.5 if kind == "smoke" else 1.9)
    body = math_n("SUBTRACT", math_n("ADD", width, push), r)
    edge = math_n("MULTIPLY", body, 3.0 if kind == "smoke" else 3.6, clamp=True)
    foot = math_n("MULTIPLY", z, 14.0, clamp=True)
    top = math_n("POWER", math_n("SUBTRACT", 1.0, z, clamp=True), 0.8 if kind == "smoke" else 0.45)
    wall = math_n("MULTIPLY", math_n("SUBTRACT", 1.0, r, clamp=True), 5.0, clamp=True)  # never touch the box
    mask = math_n("MULTIPLY", math_n("MULTIPLY", math_n("MULTIPLY", edge, foot), top), wall)
    vol = N.new("ShaderNodeVolumePrincipled")
    L.new(vol.outputs[0], out.inputs["Volume"])
    k = float(strength) / unit
    if kind == "smoke":
        vol.inputs["Color"].default_value = (*_fs_color(color, (0.72, 0.72, 0.73)), 1.0)
        L.new(math_n("MULTIPLY", mask, 11.0 * k), vol.inputs["Density"])
        if "Anisotropy" in vol.inputs:
            vol.inputs["Anisotropy"].default_value = 0.2
    else:
        ramp = N.new("ShaderNodeValToRGB")
        L.new(mask, ramp.inputs[0])
        hot = _fs_color(color, (1.0, 0.30, 0.035))
        el = ramp.color_ramp.elements
        el[0].position, el[0].color = 0.0, (hot[0] * 0.35, hot[1] * 0.04, hot[2] * 0.03, 1.0)
        el[1].position, el[1].color = 1.0, (1.0, 0.72, 0.28, 1.0)
        mid = el.new(0.45)
        mid.color = (*hot, 1.0)
        L.new(ramp.outputs[0], vol.inputs["Emission Color"])
        L.new(math_n("MULTIPLY", math_n("POWER", mask, 1.5), 24.0 * k), vol.inputs["Emission Strength"])
        vol.inputs["Color"].default_value = (0.05, 0.04, 0.035, 1.0)
        L.new(math_n("MULTIPLY", mask, 3.0 * k), vol.inputs["Density"])
    me.materials.append(mat)
    # time: the noise climbs and slowly changes for ever
    sc = bpy.context.scene
    fps = sc.render.fps / sc.render.fps_base
    f0, f1 = sc.frame_start, max(sc.frame_start + int(fps), sc.frame_end)
    sec = (f1 - f0) / fps
    climb = (0.32 if kind == "smoke" else 1.15) * size.z * float(speed)
    base = random.Random(int(seed)).uniform(0, 40)
    for f, t in ((f0, 0.0), (f1, sec)):
        mp.inputs["Location"].default_value = (base, base * 0.7, -climb * t)
        mp.inputs["Location"].keyframe_insert("default_value", frame=f)
        noise.inputs["W"].default_value = base + (0.22 if kind == "smoke" else 1.3) * float(speed) * t
        noise.inputs["W"].keyframe_insert("default_value", frame=f)
    _ps_run_on(nt)
    _fs_action_name(nt, f"AN_{name}")
    ev = getattr(sc, "eevee", None)
    if ev is not None and hasattr(ev, "volumetric_tile_size"):
        ev.volumetric_tile_size = "2" if "2" in ev.bl_rna.properties["volumetric_tile_size"].enum_items.keys() else ev.volumetric_tile_size
    res: Dict[str, Any] = {"object": name, "material": mat.name, "size_m": [round(v, 2) for v in size], "bake": "none needed: any frame renders at once"}
    if kind == "fire":
        lname = f"LGT_{name}"
        o2 = bpy.data.objects.get(lname)
        if o2:
            _fs_remove(o2)
        ld = bpy.data.lights.new(lname, "POINT")
        ld.color = (1.0, 0.42, 0.12)
        ld.energy = 55.0 * unit * unit * float(strength)
        ld.shadow_soft_size = 0.25 * unit
        lo = bpy.data.objects.new(lname, ld)
        lo.parent = ob
        lo.location = (0, 0, 0.35 * size.z)
        lo["kit_sim"] = "fire"
        col.objects.link(lo)
        rnd, e0, f = random.Random(int(seed) + 1), ld.energy, f0
        while f <= f1:
            ld.energy = e0 * rnd.uniform(0.75, 1.2)
            ld.keyframe_insert("energy", frame=f)
            f += rnd.randint(2, 4)
        ld.energy = e0
        res["light"] = lname
    return res


def _ps_ocean(name: str, size: float, waves: float, chop: float, wind: float, direction: float, speed: float, foam: float, resolution: int, color, seed: int, col) -> Dict[str, Any]:
    old = bpy.data.objects.get(name)
    if old:
        _fs_remove(old)
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=0.5)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    ob["kit_sim"] = "ocean"
    col.objects.link(ob)
    m = ob.modifiers.new("KIT_OCEAN", "OCEAN")
    m.geometry_mode = "GENERATE"
    m.resolution = m.viewport_resolution = max(4, min(24, int(resolution))) if hasattr(m, "viewport_resolution") else int(resolution)
    tile = max(5, min(200, int(round(float(size) / 2)))) if size > 60 else max(5, int(round(size)))
    m.spatial_size = tile
    m.size = 1.0
    rep = max(1, math.ceil(float(size) / tile))
    m.repeat_x = m.repeat_y = rep
    m.wave_scale = float(waves)
    m.choppiness = float(chop)
    m.wind_velocity = float(wind)
    m.wave_alignment = 0.35
    m.wave_direction = math.radians(float(direction))
    m.random_seed = int(seed)
    m.use_normals = False
    if foam > 0:
        m.use_foam = True
        m.foam_layer_name = "foam"
        m.foam_coverage = float(foam) - 0.6
    ob.location = (-(rep - 1) * tile / 2, -(rep - 1) * tile / 2, 0)
    sc = bpy.context.scene
    fps = sc.render.fps / sc.render.fps_base
    f0, f1 = sc.frame_start, max(sc.frame_start + int(fps), sc.frame_end)
    for f, t in ((f0, 1.0), (f1, 1.0 + (f1 - f0) / fps * float(speed))):
        m.time = t
        m.keyframe_insert("time", frame=f)
    _ps_run_on(ob)
    _fs_action_name(ob, f"AN_{name}")
    mat = bpy.data.materials.get(f"MAT_{name}") or bpy.data.materials.new(f"MAT_{name}")
    try:
        mat.use_nodes = True
    except (AttributeError, TypeError):
        pass
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    water = nt.nodes.new("ShaderNodeBsdfPrincipled")
    water.inputs["Base Color"].default_value = (*_fs_color(color, (0.004, 0.035, 0.05)), 1.0)
    water.inputs["Roughness"].default_value = 0.06
    if "IOR" in water.inputs:
        water.inputs["IOR"].default_value = 1.333
    if foam > 0:
        white = nt.nodes.new("ShaderNodeBsdfPrincipled")
        white.inputs["Base Color"].default_value = (0.85, 0.9, 0.92, 1.0)
        white.inputs["Roughness"].default_value = 0.9
        at = nt.nodes.new("ShaderNodeAttribute")
        at.attribute_name = "foam"
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[1].position = 0.08, 0.55
        mix = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(at.outputs["Fac"], ramp.inputs[0])
        nt.links.new(ramp.outputs[0], mix.inputs[0])
        nt.links.new(water.outputs[0], mix.inputs[1])
        nt.links.new(white.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], out.inputs[0])
    else:
        nt.links.new(water.outputs[0], out.inputs[0])
    me.materials.append(mat)
    for p in me.polygons:
        p.use_smooth = True
    bpy.context.view_layer.update()
    lo, hi = _fs_bounds([ob])
    return {"object": name, "material": mat.name, "size_m": [round(hi.x - lo.x, 1), round(hi.y - lo.y, 1)], "wave_height_m": round(hi.z - lo.z, 2),
            "bake": "none needed"}


# ---------------------------------------------------------------------------------------------- the tool
def kit_sim(
    kind: str,
    objects: Optional[List[str]] = None,
    name: Optional[str] = None,
    preset: Optional[str] = None,
    frames: Optional[List[int]] = None,
    pin: Optional[str] = None,
    pin_share: float = 0.04,
    collide_with: Optional[List[str]] = None,
    ground: Optional[bool] = None,
    self_collide: bool = False,
    wind: float = 0.0,
    direction_deg: float = 0.0,
    bake: bool = True,
    shape_keys: bool = False,
    key_step: int = 2,
    loop: bool = False,
    mass_kg: Optional[float] = None,
    shape: str = "auto",
    bounce: float = 0.2,
    friction: float = 0.5,
    push: Optional[List[float]] = None,
    substeps: int = 10,
    pieces: int = 20,
    impact: Optional[List[float]] = None,
    break_frame: Optional[int] = None,
    blast: float = 0.0,
    inside_color: Optional[str] = None,
    size: Any = None,
    location: Optional[List[float]] = None,
    count: Optional[int] = None,
    speed: float = 1.0,
    strength: float = 1.0,
    detail: float = 1.0,
    scale: float = 1.0,
    drift: Optional[List[float]] = None,
    foam: float = 0.5,
    color: Optional[str] = None,
    seed: int = 0,
) -> Dict[str, Any]:
    """Physics and moving nature. See the module text for the kinds.

    cloth: preset cotton, silk, denim, leather, rubber; pin top|bottom|left|right|front|back or a vertex group;
    collide_with names the bodies it lies on. soft_body: jelly, rubber, balloon, flesh. rigid_body: objects fall,
    collide_with stand still or follow their own animation; push is a start speed [x, y, z] in m/s. fracture:
    pieces, impact point, break_frame and blast (m/s) let it burst. shape_keys=True turns cloth into a plain mesh
    with shape keys for export (loop=True closes the loop)."""
    if bpy is None or np is None:
        return {"error": "sim_setup needs Blender's Python with numpy"}
    kind = str(kind or "").lower()
    if kind not in _PS_KINDS:
        return {"error": f"unknown kind '{kind}'", "kinds": list(_PS_KINDS)}
    sc = bpy.context.scene
    f0, f1 = _ps_scene_frames(frames)
    if isinstance(objects, str):
        objects = [objects]

    if kind == "list":
        rows = []
        for o in sc.objects:
            m, pc = _ps_cache_of(o)
            if m is not None:
                rows.append({"object": o.name, "kind": m.type.lower(), "frames": [pc.frame_start, pc.frame_end], "baked": pc.is_baked})
            elif o.rigid_body is not None:
                rows.append({"object": o.name, "kind": f"rigid_{o.rigid_body.type.lower()}"})
            elif o.get("kit_sim"):
                rows.append({"object": o.name, "kind": o["kit_sim"]})
        return {"simulations": rows}
    if kind == "remove":
        gone = []
        for n in objects or [o.name for o in sc.objects if o.get("kit_sim")]:
            o = bpy.data.objects.get(n)
            if o is None:
                continue
            if o.get("kit_sim"):
                for ch in list(o.children):
                    if ch.get("kit_sim"):
                        _fs_remove(ch)
                _fs_remove(o)
            else:
                for m in [m for m in o.modifiers if m.type in ("CLOTH", "SOFT_BODY", "COLLISION") or m.name == "KIT_DENSITY"]:
                    o.modifiers.remove(m)
                _ps_rigid_off(o)
            gone.append(n)
        return {"removed": gone}

    if kind == "wind":
        nm = name or "SIM_Wind"
        old = bpy.data.objects.get(nm)
        if old:
            bpy.data.objects.remove(old, do_unlink=True)
        with bpy.context.temp_override(scene=sc):
            bpy.ops.object.effector_add(type="WIND", location=tuple(location or (0, 0, 1)))
        w = bpy.context.object
        w.name = nm
        a = math.radians(float(direction_deg))
        w.rotation_euler = Vector((math.cos(a), math.sin(a), 0)).to_track_quat("Z", "Y").to_euler()
        w.field.strength = float(wind or 300.0) * float(strength)
        w.field.flow = 0.5
        w.field.noise = 3.0
        w["kit_sim"] = "wind"
        return {"object": nm, "strength": w.field.strength, "blows_toward_deg": direction_deg}

    if kind in ("ocean", "rain", "snow", "dust", "embers", "smoke", "fire"):
        col = _get_or_create_collection("COL_Sim")
        nm = name or {"ocean": "SEA_Ocean"}.get(kind, f"FX_{kind.title()}")
        if kind == "ocean":
            s = float(size if isinstance(size, (int, float)) else (size or [60])[0])
            return _ps_ocean(nm, s, 1.0 * float(strength), 1.0, 12.0 + 8.0 * float(strength), direction_deg, speed, float(foam), 12, color, seed, col)
        if kind in ("smoke", "fire"):
            if isinstance(size, (int, float)):
                size = [size, size, size * (2.4 if kind == "smoke" else 1.8)]
            size = size or ([2.0, 2.0, 5.0] if kind == "smoke" else [1.0, 1.0, 1.8])
            return _ps_volume_effect(kind, nm, size, location or (0, 0, 0), strength, speed, detail, color, seed, col)
        cam = sc.camera
        if isinstance(size, (int, float)):
            size = [size, size, size * 0.6]
        if location is None and size is None and cam is not None:
            # weather only where it is seen: a box around the line from the camera to its subject
            bpy.context.view_layer.update()
            mw = cam.matrix_world
            fwd = mw.to_quaternion() @ Vector((0, 0, -1))
            goal = next((k.target for k in cam.constraints if k.type == "TRACK_TO" and k.target), None)
            d = (goal.matrix_world.translation - mw.translation).length if goal else 6.0
            near = kind in ("embers", "dust")
            c = mw.translation + fwd * d * (0.9 if near else 0.6)
            w = max(2.0, 1.1 * d) if near else max(8.0, 2.0 * d)
            location, size = [c.x, c.y, c.z], [w, w, w * (0.9 if near else 0.65)]
        size = size or [12.0, 12.0, 7.0]
        location = location or [0, 0, size[2] / 2]
        room = size[0] * size[1] * size[2]
        n = int(count) if count else int(min(30000, max(60, room * {"rain": 12.0, "snow": 7.0, "dust": 9.0, "embers": 5.0}[kind])))
        sec = (f1 - f0 + 1) / (sc.render.fps / sc.render.fps_base) if loop else 0.0
        return _ps_weather(kind, nm, size, location, max(1, min(n, 100000)), speed, drift, scale, seed, color, sec, col)

    objs, missing = _fs_expand(objects or [])
    objs = [o for o in objs if o.type == "MESH"]
    if missing or not objs:
        return {"error": f"mesh objects not found: {missing or objects}"}
    against, missing = _fs_expand(collide_with or [])
    if missing:
        return {"error": f"collide_with not found: {missing}"}
    against = [o for o in against if o.type == "MESH" and o not in objs]

    if kind == "bake":
        return {"objects": {o.name: _ps_run_cache(o, _PS_BUDGET_S / len(objs)) for o in objs}}

    if kind in ("cloth", "soft_body"):
        out: Dict[str, Any] = {"kind": kind, "objects": {}}
        table = _PS_FABRICS if kind == "cloth" else _PS_SOFT
        key = str(preset or ("cotton" if kind == "cloth" else "jelly")).lower()
        if key not in table:
            return {"error": f"unknown preset '{preset}'", "presets": list(table)}
        for ob in objs:
            row: Dict[str, Any] = {}
            for m in [m for m in ob.modifiers if m.type in ("CLOTH", "SOFT_BODY") or m.name == "KIT_DENSITY"]:
                ob.modifiers.remove(m)
            dims = max(max(ob.dimensions), 1e-6)
            n = len(ob.data.vertices)
            target_n = 900 if kind == "cloth" else 200
            if n < target_n:  # a sheet of a few quads cannot fold
                lv = min(6, max(1, math.ceil(math.log(target_n / max(4, n), 4))))
                sd = ob.modifiers.new("KIT_DENSITY", "SUBSURF")
                sd.subdivision_type = "SIMPLE"
                sd.levels = sd.render_levels = lv
                row["density"] = f"subdivided {lv}x for folds (modifier KIT_DENSITY)"
            grp, cnt = _ps_pin_group(ob, pin, pin_share)
            if cnt == -1:
                return {"error": f"pin '{pin}' is not a side (top, bottom, left, right, front, back) or a vertex group of {ob.name}"}
            if kind == "cloth":
                mass, ten, comp, shear, bend, damp, qual = table[key]
                m = ob.modifiers.new("KIT_CLOTH", "CLOTH")
                st, cs = m.settings, m.collision_settings
                st.quality, st.mass = qual, mass
                st.tension_stiffness, st.compression_stiffness, st.shear_stiffness, st.bending_stiffness = ten, comp, shear, bend
                st.tension_damping, st.compression_damping, st.shear_damping, st.bending_damping = damp
                if grp:
                    st.vertex_group_mass = grp
                cs.use_collision = bool(against) or self_collide
                cs.collision_quality = 3
                cs.distance_min = max(0.001, 0.004 * dims)
                cs.use_self_collision = bool(self_collide)
                if self_collide:
                    cs.self_distance_min = max(0.001, 0.003 * dims)
            else:
                goal, pull, psh, bend, damp, mass = table[key]
                m = ob.modifiers.new("KIT_SOFT", "SOFT_BODY")
                st = m.settings
                st.mass, st.pull, st.push, st.bend, st.damping = mass, pull, psh, bend, damp
                st.use_goal = goal > 0 or bool(grp)
                if grp:
                    st.vertex_group_goal = grp
                    st.goal_max, st.goal_min = 1.0, 0.0
                if st.use_goal:
                    st.goal_default = goal
                st.use_edges = True
                st.use_stiff_quads = True
                st.shear = 0.6
                st.step_min, st.step_max, st.error_threshold = 12, 300, 0.02
            for c in against:
                _ps_collider(c, (0.004 if kind == "cloth" else 0.03) * dims)
            pc = m.point_cache
            pc.frame_start, pc.frame_end = f0, f1
            ob["kit_sim_frame"] = f0 - 1
            row.update({"preset": key, "pinned_vertices": cnt, "colliders": [c.name for c in against], "frames": [f0, f1]})
            out["objects"][ob.name] = row
        if wind:
            out["wind"] = kit_sim("wind", wind=wind, direction_deg=direction_deg, location=list(_fs_bounds(objs)[0]))
        if bake or shape_keys:
            for ob in objs:
                r = _ps_run_cache(ob, _PS_BUDGET_S / len(objs))
                out["objects"][ob.name].update(r)
                if shape_keys and r.get("baked"):
                    out["objects"][ob.name]["export"] = _ps_shape_keys(ob, (f0, f1), key_step, loop)
        falls = [o.name for o in objs if out["objects"][o.name]["pinned_vertices"] == 0 and not against]
        if falls and kind == "cloth":
            out["warning"] = f"{falls} has no pin and nothing to land on: it falls for ever. Give pin= or collide_with="
        out["next"] = "look(mode='frames', target=[...]) to judge the motion"
        return out

    if kind == "fracture":
        ob = objs[0]
        res = _ps_fracture(ob, pieces, impact, 1.0, seed, 0.0, inside_color, _PS_BUDGET_S * (0.6 if break_frame else 1.0))
        if "error" in res:
            return res
        parts = [bpy.data.objects[n] for n in res["pieces"]]
        if break_frame is None:
            ob.hide_render = ob.hide_viewport = True
            res["source_hidden"] = ob.name
            res["next"] = "sim_setup(kind='rigid_body', objects=[the pieces]) to let them fall, or export them"
            return res
        bf = int(break_frame)
        for o, on_from in [(ob, None)] + [(p, bf) for p in parts]:
            for f, hidden in ((f0, on_from is not None), (bf - 1, on_from is not None), (bf, on_from is None)):
                o.hide_render = o.hide_viewport = hidden
                o.keyframe_insert("hide_render", frame=f)
                o.keyframe_insert("hide_viewport", frame=f)
        center = Vector(impact) if impact is not None else sum(_fs_bounds([ob]), Vector()) / 2
        start = {}
        for p in parts:
            d = p.matrix_world.translation - center
            start[p.name] = (d.normalized() if d.length > 1e-6 else Vector((0, 0, 1))) * float(blast) / (1.0 + d.length / max(1e-6, max(ob.dimensions)))
        run = _ps_rigid(parts, against, ground, bf, f1, mass_kg, "convex", bounce, friction, start, substeps, True)
        for p in parts:  # keep them hidden and still before the break
            p.hide_render = p.hide_viewport = False
        res["motion"] = run
        res["breaks_at"] = bf
        return res

    # rigid_body
    vel = Vector(push) if push is not None else None
    return _ps_rigid(objs, against, ground, f0, f1, mass_kg, shape, bounce, friction, {o.name: vel for o in objs} if vel else {}, substeps, bake)


def _ps_rigid(objs, against, ground, f0, f1, mass_kg, shape, bounce, friction, start, substeps, bake) -> Dict[str, Any]:
    sc = bpy.context.scene
    keep = sc.frame_current
    sc.frame_set(f0)
    shape = str(shape or "auto").lower()
    shapes = {"auto": None, "convex": "CONVEX_HULL", "box": "BOX", "sphere": "SPHERE", "cylinder": "CYLINDER", "mesh": "MESH", "capsule": "CAPSULE", "cone": "CONE"}
    if shape not in shapes:
        return {"error": f"shape must be one of {list(shapes)}"}
    lead = 3 if any(v is not None and v.length > 1e-6 for v in start.values()) else 0
    rw = _ps_rigid_world(f0 - lead, f1, substeps)
    fps = sc.render.fps / sc.render.fps_base
    moved_origin = []
    all_mesh = [o for o in sc.objects if o.type == "MESH"]
    if ground is None:
        ground = not against and not any(o.name.startswith("GRD_") for o in all_mesh)
    for g in [o for o in all_mesh if o.name.startswith("GRD_") and o not in objs and o not in against]:
        against.append(g)  # a ground is always solid
    floor_made = None
    if ground:
        z = _fs_bounds(objs)[0].z
        z = min(0.0, z) if z > -1e-3 else z
        me = bpy.data.meshes.new("GRD_SimFloor")
        s = 60.0 * max(max(o.dimensions) for o in objs)
        me.from_pydata([(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0), (-s, -s, -0.1 * s), (s, -s, -0.1 * s), (s, s, -0.1 * s), (-s, s, -0.1 * s)], [],
                       [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)])
        old = bpy.data.objects.get("GRD_SimFloor")
        if old:
            _rm_remove_object(old)
        fl = bpy.data.objects.new("GRD_SimFloor", me)
        fl.location.z = z
        fl.hide_render = True
        fl.display_type = "WIRE"
        _get_or_create_collection("COL_Sim").objects.link(fl)
        against = against + [fl]
        floor_made = fl.name
    for ob in objs + against:
        if ob.name not in rw.collection.objects:
            rw.collection.objects.link(ob)
    bpy.context.view_layer.update()
    small = min(max(1e-6, min(o.dimensions)) for o in objs)
    for ob in against:
        rb = ob.rigid_body
        rb.type = "PASSIVE"
        rb.kinematic = ob.animation_data is not None and ob.animation_data.action is not None
        # the BOX shape is centred on the origin, and the kit puts origins at the bottom: a hull sits where the mesh is
        solid_box = len(ob.data.vertices) == 8 and len(ob.data.polygons) == 6 and min(ob.dimensions) > 0
        rb.collision_shape = "CONVEX_HULL" if solid_box else "MESH"
        rb.friction, rb.restitution = float(friction), float(bounce)
        rb.use_margin, rb.collision_margin = True, 0.0 if solid_box else min(0.01, 0.02 * small)
        if hasattr(rb, "mesh_source"):
            rb.mesh_source = "FINAL"
        if rb.kinematic and hasattr(rb, "use_deform"):
            rb.use_deform = any(m.type == "ARMATURE" for m in ob.modifiers)
    vols = {o.name: max(1e-9, abs(_ps_volume(o.data)) * abs(o.matrix_world.to_3x3().determinant())) for o in objs}
    for ob in objs:
        if any(abs(s - 1.0) > 1e-5 for s in ob.matrix_world.to_scale()) and ob.data.users == 1 and not ob.modifiers:
            loc, rot, scl = ob.matrix_basis.decompose()
            ob.data.transform(Matrix.Diagonal((*scl, 1.0)))
            ob.scale = (1, 1, 1)
            bpy.context.view_layer.update()
        if _ps_center_origin(ob):
            moved_origin.append(ob.name)
        rb = ob.rigid_body
        rb.type = "ACTIVE"
        kind = shapes[shape]
        if kind is None:
            kind = "BOX" if len(ob.data.vertices) == 8 and len(ob.data.polygons) == 6 else "CONVEX_HULL"
        rb.collision_shape = kind
        rb.mass = max(0.001, float(mass_kg) if mass_kg else 600.0 * vols[ob.name])
        rb.friction, rb.restitution = float(friction), float(bounce)
        rb.use_margin, rb.collision_margin = True, min(0.02, 0.01 * max(1e-6, min(ob.dimensions)))
        rb.linear_damping, rb.angular_damping = 0.04, 0.1
        v = start.get(ob.name)
        if lead and v is not None and v.length > 1e-6:
            # a start speed: carry the body along by hand for a moment, then let go
            home = ob.location.copy()
            rb.kinematic = True
            rb.keyframe_insert("kinematic", frame=f0 - lead)
            rb.keyframe_insert("kinematic", frame=f0)
            rb.kinematic = False
            rb.keyframe_insert("kinematic", frame=f0 + 1)
            for f in (f0 - lead, f0, f0 + 1):
                ob.location = home + v * (f - f0) / fps
                ob.keyframe_insert("location", frame=f)
            _fs_set_interp(ob, "LINEAR")
            ob.location = home
    out: Dict[str, Any] = {"kind": "rigid_body", "bodies": len(objs), "standing": [o.name for o in against], "frames": [f0, f1]}
    if moved_origin:
        out["origin_moved"] = f"{len(moved_origin)} origin(s) now sit in the middle of the body, because it turns around them"
    if floor_made:
        out["floor"] = f"{floor_made} (invisible) was added so nothing falls for ever"
    if bake:
        out.update(_ps_rigid_bake(objs, f0, f1, lead, _PS_BUDGET_S))
    else:
        out["next"] = "play from the first frame, then sim_setup(kind='rigid_body', ..., bake=True) to write keys"
    sc.frame_set(keep)
    return out
