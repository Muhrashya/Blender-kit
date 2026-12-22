"""
Scene, light and camera for blender-kit v4.4: everything a shot needs around the asset.

  kit_scene_scatter  place many copies of objects on a surface (grass, trees, rocks, a crowd): instances for film
                     and environments, or real linked objects for export
  kit_light_rig      lighting presets sized to the subject (three_point, product, low_key, horror, neon, golden_hour,
                     night ...), the sky or an HDRI, a studio backdrop and fog
  kit_camera_shot    one camera per shot, framed from the subject's size (shot size, angle, side), with its move,
                     easing, depth of field, handheld shake and timeline marker; audit measures every shot

Convention: the front of a subject faces -Y, up is +Z. Azimuth 0 is in front of the subject, positive to the right
of a camera that stands there. Distances and light power follow the subject's size, so one preset works on a coin
and on a castle.
"""
import json
import math
import random
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import bpy
    import bmesh
    from mathutils import Euler, Matrix, Quaternion, Vector
    from mathutils.bvhtree import BVHTree as _FsBVH
except ImportError:
    bpy = None
    bmesh = None
    Euler = None
    Matrix = None
    Quaternion = None
    Vector = None
    _FsBVH = None

try:
    import numpy as np
except ImportError:
    np = None

try:
    from .session_store import linear_rgb, unknown_word
    from .audits import _EXTRA_AUDITS
    from .modeling_subd import _get_or_create_collection
    from .object_pipeline import _op_fcurves
    from .reference_match import _rm_world_arrays
except ImportError:
    from session_store import linear_rgb, unknown_word
    from audits import _EXTRA_AUDITS
    from modeling_subd import _get_or_create_collection
    from object_pipeline import _op_fcurves
    from reference_match import _rm_world_arrays

# helpers, backdrops and grounds never count as the subject of a shot or of a light rig
_FS_NOT_SUBJECT = ("REF_", "CUT_", "FOG_", "GRD_", "ENV_", "SKY_", "SCT_", "_kit_", "KIT_", "CAMRIG_", "SEA_")
_FS_SOLID = ("MESH", "CURVE", "CURVES", "SURFACE", "META", "FONT", "ARMATURE", "POINTCLOUD", "VOLUME", "GREASEPENCIL")


# ---------------------------------------------------------------------------------------------- shared helpers
def _fs_color(value, default=(1.0, 1.0, 1.0)) -> Tuple[float, float, float]:
    """'#RRGGBB' (sRGB) or [r, g, b] (linear) -> linear RGB."""
    return tuple(default) if value is None else linear_rgb(value)


def _fs_kelvin(k: float) -> Tuple[float, float, float]:
    """Colour of a light of this temperature (1000-12000 K) as linear RGB, scaled so the strongest channel is 1."""
    t = max(1000.0, min(12000.0, float(k))) / 100.0
    r = 255.0 if t <= 66 else 329.698727446 * ((t - 60) ** -0.1332047592)
    g = 99.4708025861 * math.log(t) - 161.1195681661 if t <= 66 else 288.1221695283 * ((t - 60) ** -0.0755148492)
    b = 255.0 if t >= 66 else (0.0 if t <= 19 else 138.5177312231 * math.log(t - 10) - 305.0447927307)
    lin = []
    for c in (r, g, b):
        c = max(0.0, min(255.0, c)) / 255.0
        lin.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    top = max(lin) or 1.0
    return tuple(c / top for c in lin)


def _fs_bounds(objs):
    """World min and max corners of the objects as they are displayed now (modifiers and armatures applied)."""
    dg = bpy.context.evaluated_depsgraph_get()
    lo, hi = None, None
    for ob in objs:
        if ob is None:
            continue
        ev = ob.evaluated_get(dg)
        box = list(getattr(ev, "bound_box", None) or [])
        if not box or all(abs(v - box[0][i]) < 1e-9 for c in box for i, v in enumerate(c)):
            pts = [ev.matrix_world.translation.copy()]
        else:
            pts = [ev.matrix_world @ Vector(c) for c in box]
        for p in pts:
            lo = Vector((min(lo[i], p[i]) for i in range(3))) if lo is not None else p.copy()
            hi = Vector((max(hi[i], p[i]) for i in range(3))) if hi is not None else p.copy()
    if lo is None:
        return Vector((-0.5, -0.5, 0.0)), Vector((0.5, 0.5, 1.0))
    return lo, hi


def _fs_expand(names) -> Tuple[List[Any], List[str]]:
    """Object or collection names -> objects (children of an empty or an armature included)."""
    out, missing = [], []
    for n in names or []:
        ob = bpy.data.objects.get(n)
        if ob is not None:
            found = [ob] if ob.type in _FS_SOLID else []
            found += [c for c in ob.children_recursive if c.type in _FS_SOLID]
            out += found or [ob]
            continue
        col = bpy.data.collections.get(n)
        if col is not None:
            out += [o for o in col.all_objects if o.type in _FS_SOLID]
            continue
        missing.append(n)
    seen, uniq = set(), []
    for o in out:
        if o.name not in seen:
            seen.add(o.name)
            uniq.append(o)
    return uniq, missing


def _fs_subjects(names=None):
    """The named objects, or every visible solid object that is not a helper, a ground or a backdrop."""
    if names:
        if isinstance(names, str):
            names = [names]
        return _fs_expand(names)
    objs = [o for o in bpy.context.scene.objects
            if o.type in ("MESH", "CURVE", "CURVES", "SURFACE", "META", "FONT") and o.visible_get()
            and not o.hide_render and not o.name.startswith(_FS_NOT_SUBJECT)]
    if len(objs) > 1:
        size = {o.name: max(o.dimensions) for o in objs}
        flat = {o.name: min(o.dimensions) < 0.02 * size[o.name] for o in objs}
        rest = [size[o.name] for o in objs if not flat[o.name]]
        if rest:  # a big flat sheet under the others is a floor, not the subject
            objs = [o for o in objs if not (flat[o.name] and size[o.name] > 2.5 * max(rest))]
    return objs, []


def _fs_set_interp(owner, interpolation: str, easing: str = "AUTO", paths=None, frames=None) -> int:
    """Set the interpolation of an object's or a camera's keys, on classic and on layered actions."""
    n = 0
    for fc in _op_fcurves(owner):
        if paths and fc.data_path not in paths:
            continue
        for kp in fc.keyframe_points:
            if frames and not (frames[0] - 0.5 <= kp.co.x <= frames[1] + 0.5):
                continue
            kp.interpolation = interpolation
            kp.easing = easing
            if interpolation == "BEZIER":
                kp.handle_left_type = kp.handle_right_type = "AUTO_CLAMPED"
            n += 1
        fc.update()
    return n


def _fs_action_name(owner, name: str) -> None:
    """Name the owner's action; an unused older take with that name makes room instead of forcing a .001."""
    act = owner.animation_data.action if owner is not None and owner.animation_data else None
    if act is None or act.name == name:
        return
    old = bpy.data.actions.get(name)
    if old is not None and old != act and old.users == 0:
        bpy.data.actions.remove(old)
    act.name = name


def _fs_remove(ob) -> None:
    data = ob.data
    bpy.data.objects.remove(ob, do_unlink=True)
    if data is not None and getattr(data, "users", 1) == 0:
        for coll in ("meshes", "cameras", "lights"):
            store = getattr(bpy.data, coll)
            if data.name in store and store[data.name] == data:
                store.remove(data)
                break


# ---------------------------------------------------------------------------------------------- scatter
def _fs_scatter_group():
    """Geometry Nodes tree: put instance `idx` of the collection on every vertex, with its `rot` and `scl`."""
    name = "GN_KIT_Scatter"
    ng = bpy.data.node_groups.get(name)
    if ng is not None:
        return ng
    ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
    ng.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket(name="Collection", in_out="INPUT", socket_type="NodeSocketCollection")
    ng.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    nodes, links = ng.nodes, ng.links
    gi, go = nodes.new("NodeGroupInput"), nodes.new("NodeGroupOutput")
    m2p = nodes.new("GeometryNodeMeshToPoints")
    info = nodes.new("GeometryNodeCollectionInfo")
    inst = nodes.new("GeometryNodeInstanceOnPoints")
    for sock in info.inputs:
        if sock.name in ("Separate Children", "Reset Children"):
            sock.default_value = True

    def attr(label, kind):
        n = nodes.new("GeometryNodeInputNamedAttribute")
        n.data_type = kind
        n.inputs["Name"].default_value = label
        return next(o for o in n.outputs if o.name == "Attribute" and o.enabled)

    links.new(gi.outputs["Geometry"], m2p.inputs["Mesh"])
    links.new(gi.outputs["Collection"], info.inputs["Collection"])
    links.new(m2p.outputs["Points"], inst.inputs["Points"])
    links.new(info.outputs[0], inst.inputs["Instance"])
    inst.inputs["Pick Instance"].default_value = True
    links.new(attr("idx", "INT"), inst.inputs["Instance Index"])
    links.new(attr("rot", "FLOAT_VECTOR"), inst.inputs["Rotation"])
    links.new(attr("scl", "FLOAT"), inst.inputs["Scale"])
    links.new(inst.outputs[0], go.inputs["Geometry"])
    for i, n in enumerate((gi, m2p, info, inst, go)):
        n.location = (i * 220, 0)
    return ng


def kit_scene_scatter(
    surface: str,
    objects: List[str],
    name: Optional[str] = None,
    count: Optional[int] = None,
    density: Optional[float] = None,
    min_distance: float = 0.0,
    scale: Optional[List[float]] = None,
    align: str = "up",
    tilt_deg: float = 0.0,
    turn: str = "random",
    max_slope_deg: float = 90.0,
    mask_group: Optional[str] = None,
    avoid: Optional[List[str]] = None,
    clearance: float = 0.0,
    center: Optional[List[float]] = None,
    radius: Optional[float] = None,
    look_at: Optional[List[float]] = None,
    weights: Optional[List[float]] = None,
    seed: int = 0,
    output: str = "instances",
    collection: Optional[str] = None,
) -> Dict[str, Any]:
    """Scatter copies of objects over the faces of a surface.

    count or density (per square metre); min_distance keeps copies apart; align "up" stands them upright,
    "normal" follows the ground; avoid keeps clear of other objects; center + radius limits the area; look_at
    turns every copy's front to a point (a crowd to the stage). output "instances" is one light object with
    Geometry Nodes; "objects" makes linked copies that export as normal objects."""
    if bpy is None or np is None:
        return {"error": "scene_scatter needs Blender's Python with numpy"}
    surf = bpy.data.objects.get(surface)
    if surf is None or surf.type != "MESH":
        return {"error": f"surface mesh '{surface}' not found"}
    if str(align).lower() not in ("up", "normal"):
        return unknown_word("align", align, ("up", "normal"))
    if isinstance(objects, str):
        objects = [objects]
    srcs, missing = [], []
    for n in objects or []:
        ob = bpy.data.objects.get(n)
        col = bpy.data.collections.get(n)
        if ob is not None:
            srcs.append(ob)
        elif col is not None:
            srcs += [o for o in col.objects if o.parent is None]
        else:
            missing.append(n)
    if missing or not srcs:
        return {"error": f"objects to scatter not found: {missing or objects}"}
    if surf in srcs:
        return {"error": "the surface cannot be scattered on itself"}
    output = str(output).lower()
    if output not in ("instances", "objects"):
        return {"error": "output must be instances or objects"}

    bpy.context.view_layer.update()
    co, tri = _rm_world_arrays([surf])
    if len(tri) == 0:
        return {"error": "the surface has no faces"}
    a, b, c = co[tri[:, 0]], co[tri[:, 1]], co[tri[:, 2]]
    cr = np.cross(b - a, c - a)
    area2 = np.linalg.norm(cr, axis=1)
    nrm = cr / np.maximum(area2, 1e-12)[:, None]
    weight = area2 * 0.5
    if abs(float(max_slope_deg)) < 90.0:
        weight = np.where(nrm[:, 2] >= math.cos(math.radians(float(max_slope_deg))), weight, 0.0)
    if center is not None and radius:
        mid = (a + b + c) / 3.0
        reach = float(radius) + np.linalg.norm(np.maximum(np.maximum(abs(a - mid), abs(b - mid)), abs(c - mid)), axis=1)
        weight = np.where(np.linalg.norm(mid[:, :2] - np.array(center[:2]), axis=1) <= reach, weight, 0.0)
    total = float(weight.sum())
    if total <= 0:
        return {"error": "no part of the surface is left: check max_slope_deg, center and radius"}
    want = int(count) if count else int(round((float(density) if density else 1.0) * total))
    want = max(1, min(want, 200000))
    vw = None
    if mask_group:
        vg = surf.vertex_groups.get(mask_group)
        if vg is None or len(co) != len(surf.data.vertices):
            return {"error": f"vertex group '{mask_group}' not found on the unmodified mesh of '{surface}'"}
        vw = np.zeros(len(co))
        for v in surf.data.vertices:
            for g in v.groups:
                if g.group == vg.index:
                    vw[v.index] = g.weight
    keep_out = []
    for n in avoid or []:
        ob = bpy.data.objects.get(n)
        if ob is None:
            return {"error": f"avoid: object '{n}' not found"}
        aco, atri = _rm_world_arrays([ob])
        if len(atri):
            keep_out.append((_FsBVH.FromPolygons(aco.tolist(), atri.tolist(), all_triangles=True), aco.min(axis=0), aco.max(axis=0)))
    # copies made earlier by this tool never block each other; only the named objects do
    rng = np.random.default_rng(int(seed))
    cum = np.cumsum(weight) / total
    pts, nors = [], []
    cell = max(1e-9, float(min_distance))
    grid: Dict[Tuple[int, int, int], List[int]] = {}
    tries, limit = 0, want * (30 if (min_distance > 0 or keep_out or vw is not None or radius) else 2) + 200
    clear = float(clearance)
    while len(pts) < want and tries < limit:
        n = min(4096, limit - tries)
        tries += n
        f = np.searchsorted(cum, rng.random(n), side="right").clip(0, len(cum) - 1)
        r1, r2 = np.sqrt(rng.random(n)), rng.random(n)
        wa, wb, wc = 1 - r1, r1 * (1 - r2), r1 * r2
        P = a[f] * wa[:, None] + b[f] * wb[:, None] + c[f] * wc[:, None]
        ok = np.ones(n, dtype=bool)
        if vw is not None:
            ok &= rng.random(n) < (vw[tri[f, 0]] * wa + vw[tri[f, 1]] * wb + vw[tri[f, 2]] * wc)
        if center is not None and radius:
            ok &= np.linalg.norm(P[:, :2] - np.array(center[:2]), axis=1) <= float(radius)
        for i in np.flatnonzero(ok):
            if len(pts) >= want:
                break
            p = P[i]
            blocked = False
            for bvh, blo, bhi in keep_out:
                if p[0] < blo[0] - clear or p[0] > bhi[0] + clear or p[1] < blo[1] - clear or p[1] > bhi[1] + clear:
                    continue
                v = Vector(p)
                near = bvh.find_nearest(v)
                # under or inside the object counts as blocked too, not only close to its skin
                if (near[0] is not None and near[3] <= max(clear, 1e-4)) or bvh.ray_cast(v + Vector((0, 0, 1e-4)), Vector((0, 0, 1)))[0] is not None:
                    blocked = True
                    break
            if blocked:
                continue
            if min_distance > 0:
                key = tuple(int(math.floor(x / cell)) for x in p)
                near_ok = True
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        for dz in (-1, 0, 1):
                            for j in grid.get((key[0] + dx, key[1] + dy, key[2] + dz), ()):
                                q = pts[j]
                                if (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 + (p[2] - q[2]) ** 2 < cell * cell:
                                    near_ok = False
                                    break
                            if not near_ok:
                                break
                        if not near_ok:
                            break
                    if not near_ok:
                        break
                if not near_ok:
                    continue
                grid.setdefault(key, []).append(len(pts))
            pts.append(p)
            nors.append(nrm[f[i]])
    if not pts:
        return {"error": "no free spot found: lower min_distance or clearance"}
    k = len(pts)
    pts, nors = np.asarray(pts), np.asarray(nors)
    lo, hi = (list(scale) + [1.0, 1.0])[:2] if scale else (0.85, 1.15)
    scl = rng.uniform(min(lo, hi), max(lo, hi), k)
    w = np.asarray(weights, dtype=float) if weights and len(weights) == len(srcs) else np.ones(len(srcs))
    idx = rng.choice(len(srcs), size=k, p=w / w.sum())
    rots = np.zeros((k, 3))
    for i in range(k):
        if look_at is not None:
            dx, dy = float(look_at[0]) - pts[i, 0], float(look_at[1]) - pts[i, 1]
            yaw = math.atan2(dy, dx) + math.pi / 2  # the front is -Y
        elif str(turn).lower() == "random":
            yaw = float(rng.uniform(0, 2 * math.pi))
        else:
            yaw = 0.0
        q = Quaternion((0, 0, 1), yaw)
        if tilt_deg:
            q = Quaternion((math.cos(yaw), math.sin(yaw), 0), math.radians(float(rng.uniform(-tilt_deg, tilt_deg)))) @ q
        if str(align).lower() == "normal":
            q = Vector((0, 0, 1)).rotation_difference(Vector(nors[i])) @ q
        rots[i] = q.to_euler("XYZ")

    name = name or f"SCT_{srcs[0].name}"
    target = _get_or_create_collection(collection or "COL_Scatter")
    for old in [o for o in bpy.data.objects if o.get("kit_scatter") == name]:
        _fs_remove(old)
    counts = {s.name: int((idx == i).sum()) for i, s in enumerate(srcs)}
    result: Dict[str, Any] = {"name": name, "surface": surface, "placed": k, "asked": want, "area_m2": round(total, 3),
                              "per_object": counts, "output": output}
    if k < want:
        result["note"] = "fewer than asked: the free area is full at this min_distance and clearance"
    if output == "objects":
        if k > 5000:
            return {"error": f"{k} real objects are too many: use output='instances' or a lower count"}
        made = []
        for i in range(k):
            src = srcs[int(idx[i])]
            ob = src.copy()  # shares the mesh
            ob.name = f"{name}_{i + 1:04d}"
            ob.parent = None
            ob.matrix_world = Matrix.LocRotScale(Vector(pts[i]), Euler(rots[i]), src.matrix_world.to_scale() * float(scl[i]))
            ob["kit_scatter"] = name
            target.objects.link(ob)
            made.append(ob.name)
        result["objects"] = made[:50]
        return result

    lib = bpy.data.collections.get(f"COL_{name}_Source") or bpy.data.collections.new(f"COL_{name}_Source")
    for o in list(lib.objects):
        lib.objects.unlink(o)
    for s in srcs:
        lib.objects.link(s)
    # Collection Info lists its children by name, so number the copies the same way
    order = sorted(range(len(srcs)), key=lambda i: srcs[i].name)
    rank = {src_i: pos for pos, src_i in enumerate(order)}
    me = bpy.data.meshes.new(name)
    me.vertices.add(k)
    me.vertices.foreach_set("co", pts.astype(np.float32).ravel())
    me.attributes.new("rot", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", rots.astype(np.float32).ravel())
    me.attributes.new("scl", "FLOAT", "POINT").data.foreach_set("value", scl.astype(np.float32))
    me.attributes.new("idx", "INT", "POINT").data.foreach_set("value", np.array([rank[int(i)] for i in idx], dtype=np.int32))
    me.update()
    ob = bpy.data.objects.new(name, me)
    ob["kit_scatter"] = name
    target.objects.link(ob)
    mod = ob.modifiers.new("KIT_SCATTER", "NODES")
    ng = _fs_scatter_group()
    mod.node_group = ng
    ident = next(it.identifier for it in ng.interface.items_tree
                 if it.item_type == "SOCKET" and it.in_out == "INPUT" and it.name == "Collection")
    _fs_set_modifier_input(mod, ident, "Collection", lib)
    ob.update_tag()
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    result["instances_shown"] = sum(1 for it in dg.object_instances if it.is_instance and it.parent and it.parent.name == ob.name)
    result["object"] = ob.name
    result["next"] = "hide the source objects from the render if they stand in the shot (they stay in the collection)"
    return result


def _fs_set_modifier_input(mod, identifier: str, label: str, value) -> None:
    """Geometry Nodes modifier inputs: id-property up to 5.1, `inputs` / `properties.inputs` where that is gone."""
    try:
        mod[identifier] = value
        return
    except (TypeError, KeyError, AttributeError):
        pass
    for holder in (getattr(getattr(mod, "properties", None), "inputs", None), getattr(mod, "inputs", None)):
        if holder is None:
            continue
        for key in (identifier, label):
            slot = getattr(holder, key, None)
            if slot is None:
                try:
                    slot = holder[key]
                except (KeyError, TypeError, IndexError):
                    continue
            if hasattr(slot, "value"):
                slot.value = value
            else:
                setattr(holder, key, value)
            return
    raise RuntimeError(f"cannot set modifier input '{label}' in this Blender version")


# ---------------------------------------------------------------------------------------------- light rig
# role, type, azimuth, elevation (degrees), distance and size (x subject radius), power (W per m2 at the subject
# for area and spot, irradiance for sun), colour (kelvin or hex)
_FS_LIGHTS = {
    "three_point": {"lights": [("Key", "AREA", -42, 35, 4.0, 1.4, 14.0, 5200), ("Fill", "AREA", 48, 12, 4.5, 2.4, 3.2, 6500),
                               ("Rim", "AREA", 158, 42, 4.0, 1.0, 16.0, 6000)],
                    "world": {"color": "#3A3D42", "strength": 0.35}, "for": "characters, props, a neutral start"},
    "product": {"lights": [("Top", "AREA", 0, 82, 3.2, 3.0, 9.0, 6000), ("StripL", "AREA", -78, 18, 3.4, 2.2, 8.0, 6000),
                           ("StripR", "AREA", 78, 18, 3.4, 2.2, 6.0, 6000), ("Front", "AREA", -12, 20, 5.0, 2.0, 2.5, 6000)],
                "world": {"color": "#E8EAED", "strength": 0.35}, "for": "product shots, turntables, packaging"},
    "high_key": {"lights": [("Key", "AREA", -30, 40, 4.0, 3.0, 12.0, 6200), ("Fill", "AREA", 40, 20, 4.0, 3.0, 8.0, 6200),
                            ("Back", "AREA", 170, 35, 4.0, 2.0, 9.0, 6500)],
                 "world": {"color": "#FFFFFF", "strength": 0.55}, "background": "#FFFFFF", "for": "cheerful, commercial, comedy, toys"},
    "painted": {"lights": [("Key", "AREA", -32, 42, 4.0, 2.6, 3.7, "#FFFFFF"), ("Rim", "AREA", 160, 40, 4.0, 1.2, 3.0, "#FFFFFF")],
                "world": {"color": "#FFFFFF", "strength": 1.0}, "background": "#FFFFFF",
                "for": "models with a painted texture (material_from_ref): the colours come out as in the picture, with a little shape"},
    "low_key": {"lights": [("Key", "AREA", -68, 38, 4.0, 0.7, 20.0, 4300), ("Rim", "AREA", 145, 30, 4.0, 0.6, 7.0, 7500)],
                "world": {"color": "#05070A", "strength": 0.6}, "for": "drama, mystery, noir"},
    "rembrandt": {"lights": [("Key", "AREA", -45, 48, 4.0, 0.9, 18.0, 4600), ("Fill", "AREA", 55, 8, 5.0, 2.0, 1.6, 6000)],
                  "world": {"color": "#14161A", "strength": 0.5}, "for": "portraits: a lit triangle on the dark cheek"},
    "silhouette": {"lights": [("Back", "AREA", 180, 18, 4.5, 3.5, 34.0, 6500)],
                   "world": {"color": "#0A0D12", "strength": 0.4}, "background": "#8FA6BC", "for": "reveals: shape without detail"},
    "horror": {"lights": [("Under", "AREA", 12, -38, 2.2, 0.5, 15.0, "#C9F2C0"), ("Rim", "AREA", 150, 35, 4.0, 0.6, 7.0, "#8FB4FF")],
               "world": {"color": "#04070A", "strength": 0.5}, "for": "horror: light from below, cold edge"},
    "neon": {"lights": [("Magenta", "AREA", -78, 14, 3.2, 1.2, 16.0, "#FF2BB8"), ("Cyan", "AREA", 78, 14, 3.2, 1.2, 16.0, "#16E0FF"),
                        ("Top", "AREA", 170, 60, 4.0, 1.0, 6.0, "#7A5CFF")],
             "world": {"color": "#0A0820", "strength": 0.6}, "for": "cyberpunk, night city, music"},
    "firelight": {"lights": [("Fire", "POINT", 18, -4, 2.2, 0.25, 26.0, 2100), ("Sky", "AREA", 170, 50, 5.0, 2.0, 2.2, "#7FA2E8")],
                  "world": {"color": "#070B16", "strength": 0.5}, "flicker": "Fire", "for": "campfire, candle, forge, torch"},
    "golden_hour": {"lights": [("Sun", "SUN", -62, 9, 8.0, 0.6, 4.2, 3200)], "sky": {"elevation": 9, "strength": 0.10},
                    "for": "warm outdoor scenes, long shadows"},
    "noon": {"lights": [("Sun", "SUN", -35, 62, 8.0, 0.5, 4.5, 5800)], "sky": {"elevation": 62, "strength": 0.07},
             "for": "clear day"},
    "overcast": {"lights": [("Sun", "SUN", -20, 70, 8.0, 40.0, 0.9, 7000)], "world": {"gradient": ["#C9D1D8", "#AEBAC6"], "strength": 0.9},
                 "for": "soft grey daylight, rain, sad scenes"},
    "blue_hour": {"lights": [("Sun", "SUN", -100, 6, 8.0, 12.0, 0.6, 3800)], "world": {"gradient": ["#E39A6B", "#1D3F78"], "strength": 1.1},
                  "for": "dusk and dawn, lit windows"},
    "night": {"lights": [("Moon", "SUN", -118, 42, 8.0, 0.8, 1.1, "#A9C4FF"), ("Fill", "AREA", 40, 15, 5.0, 3.0, 0.7, "#6F8FD0")],
              "world": {"gradient": ["#1B2E4C", "#050912"], "strength": 1.0},
              "for": "moonlight; add practical lights (lamps, windows) in the shot"},
}
_FS_HDRI = ("city", "courtyard", "forest", "interior", "night", "studio", "sunrise", "sunset")
_FS_NPR = ("toon", "cel", "halftone")


def _fs_hdri_path(name: str) -> Optional[str]:
    """A file path as given, or one of the sky pictures that ship with Blender by name."""
    p = Path(bpy.path.abspath(str(name))).expanduser()
    if p.is_file():
        return str(p)
    key = str(name).lower().removesuffix(".exr")
    if key in _FS_HDRI:
        base = bpy.utils.system_resource("DATAFILES", path="studiolights/world")
        cand = Path(base) / f"{key}.exr" if base else None
        if cand and cand.is_file():
            return str(cand)
    return None


def _fs_world(scene, spec: Dict[str, Any], hdri: Optional[str], sun: Optional[Dict[str, float]], strength: Optional[float],
              hdri_rotation: float, background: Optional[str]) -> Dict[str, Any]:
    """Build the world: plain colour, horizon-to-zenith gradient, physical sky or an HDRI; optional flat background."""
    name = "KIT_World"
    world = bpy.data.worlds.get(name) or bpy.data.worlds.new(name)
    try:
        world.use_nodes = True
    except (AttributeError, TypeError):
        pass
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    out.location = (600, 0)
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.location = (380, 0)
    report: Dict[str, Any] = {}

    def coords(rot_z: float):
        tc = nt.nodes.new("ShaderNodeTexCoord")
        mp = nt.nodes.new("ShaderNodeMapping")
        tc.location, mp.location = (-600, 0), (-400, 0)
        mp.inputs["Rotation"].default_value[2] = math.radians(rot_z)
        nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])
        return mp.outputs["Vector"]

    power = 1.0
    if hdri:
        env = nt.nodes.new("ShaderNodeTexEnvironment")
        env.location = (-150, 0)
        env.image = bpy.data.images.load(hdri, check_existing=True)
        nt.links.new(coords(hdri_rotation), env.inputs["Vector"])
        nt.links.new(env.outputs["Color"], bg.inputs["Color"])
        report["hdri"] = hdri
    elif sun is not None:
        sky = nt.nodes.new("ShaderNodeTexSky")
        sky.location = (-150, 0)
        kinds = [i.identifier for i in sky.bl_rna.properties["sky_type"].enum_items]
        sky.sky_type = next((k for k in ("MULTIPLE_SCATTERING", "NISHITA") if k in kinds), kinds[0])
        if hasattr(sky, "sun_elevation"):
            sky.sun_elevation = math.radians(max(-5.0, sun["elevation"]))
            sky.sun_rotation = math.radians(sun["heading"])
            sky.sun_disc = False  # the Sun lamp of the rig lights the scene; the disc would double it
        nt.links.new(sky.outputs[0], bg.inputs["Color"])
        power = sun["strength"]
        report["sky"] = {"type": sky.sky_type, "sun_elevation_deg": sun["elevation"]}
    elif spec.get("gradient"):
        lo, hi = (_fs_color(c) for c in spec["gradient"])
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        half = nt.nodes.new("ShaderNodeMath")  # height -1..1 -> 0..1, so the ground half stays dark
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        sep.location, half.location, ramp.location = (-330, 0), (-160, 0), (0, 0)
        half.operation = "MULTIPLY_ADD"
        half.inputs[1].default_value = half.inputs[2].default_value = 0.5
        nt.links.new(coords(0.0), sep.inputs[0])
        nt.links.new(sep.outputs["Z"], half.inputs[0])
        nt.links.new(half.outputs[0], ramp.inputs[0])
        el = ramp.color_ramp.elements
        el[0].position, el[0].color = 0.47, (*(c * 0.3 for c in lo), 1.0)
        el[1].position, el[1].color = 0.80, (*hi, 1.0)
        mid = el.new(0.5)
        mid.color = (*lo, 1.0)
        nt.links.new(ramp.outputs[0], bg.inputs["Color"])
        power = float(spec.get("strength", 1.0))
        report["gradient"] = spec["gradient"]
    else:
        bg.inputs["Color"].default_value = (*_fs_color(spec.get("color"), (0.05, 0.05, 0.05)), 1.0)
        power = float(spec.get("strength", 1.0))
        report["color"] = spec.get("color")
    bg.inputs["Strength"].default_value = float(strength) if strength is not None else power
    report["strength"] = round(bg.inputs["Strength"].default_value, 4)
    last = bg
    if background:  # the camera sees a flat colour, the scene keeps its lighting
        flat = nt.nodes.new("ShaderNodeBackground")
        mix = nt.nodes.new("ShaderNodeMixShader")
        path = nt.nodes.new("ShaderNodeLightPath")
        flat.location, mix.location, path.location = (380, -160), (600, 120), (380, 340)
        out.location = (820, 0)
        flat.inputs["Color"].default_value = (*_fs_color(background), 1.0)
        nt.links.new(path.outputs["Is Camera Ray"], mix.inputs[0])
        nt.links.new(bg.outputs[0], mix.inputs[1])
        nt.links.new(flat.outputs[0], mix.inputs[2])
        last = mix
        report["background"] = background
    nt.links.new(last.outputs[0], out.inputs["Surface"])
    return report


def _fs_backdrop(center, radius, ground_z, azimuth, color, col) -> str:
    """Studio sweep: a floor that curves up behind the subject without a corner."""
    name = "ENV_Backdrop"
    old = bpy.data.objects.get(name)
    if old:
        _fs_remove(old)
    w, d, h, r = 9.0 * radius, 5.0 * radius, 7.0 * radius, 2.0 * radius
    prof = [(-6.0 * radius, 0.0), (d - r, 0.0)]
    prof += [(d - r + r * math.sin(t), r - r * math.cos(t)) for t in (math.pi / 2 * i / 10 for i in range(1, 11))]
    prof.append((d, h))
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    rows = [[bm.verts.new((x, y, z)) for x in (-w, w)] for y, z in prof]
    for a, b in zip(rows[:-1], rows[1:]):
        bm.faces.new((a[0], a[1], b[1], b[0]))
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    ob.location = (center.x, center.y, ground_z)
    ob.rotation_euler = (0, 0, math.radians(azimuth))
    ob["kit_light_rig"] = True
    mat = bpy.data.materials.get("MAT_Backdrop") or bpy.data.materials.new("MAT_Backdrop")
    try:
        mat.use_nodes = True
    except (AttributeError, TypeError):
        pass
    bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*_fs_color(color), 1.0)
        bsdf.inputs["Roughness"].default_value = 0.85
    me.materials.append(mat)
    col.objects.link(ob)
    return name


def _fs_fog(scene, amount: float, color, height: Optional[float], see_through: float, col) -> Dict[str, Any]:
    """Fog as a box of scattering volume around the scene. A volume on the world itself swallows the sky."""
    name = "FOG_Volume"
    old = bpy.data.objects.get(name)
    if old:
        _fs_remove(old)
    amount = max(0.0, min(1.0, float(amount)))
    if amount <= 0:
        return {}
    objs = [o for o in scene.objects if o.type in ("MESH", "CURVE", "CAMERA") and not o.name.startswith(("FOG_", "SKY_", "REF_", "CUT_"))]
    lo, hi = _fs_bounds(objs)
    pad = max(0.5 * see_through, 0.1 * max(hi - lo))
    lo, hi = lo - Vector((pad, pad, 0.02 * pad)), hi + Vector((pad, pad, pad))
    if height:
        hi.z = min(hi.z, lo.z + float(height))
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    ob.location, ob.scale = (lo + hi) / 2, hi - lo
    ob.display_type = "WIRE"
    ob["kit_light_rig"] = True
    density = -math.log(max(0.02, 1.0 - 0.9 * amount)) / max(1e-3, see_through)
    mat = bpy.data.materials.get("MAT_Fog") or bpy.data.materials.new("MAT_Fog")
    try:
        mat.use_nodes = True
    except (AttributeError, TypeError):
        pass
    nt = mat.node_tree
    nt.nodes.clear()
    mout = nt.nodes.new("ShaderNodeOutputMaterial")
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.location = (-300, 0)
    vol.inputs["Color"].default_value = (*_fs_color(color, (0.8, 0.85, 0.9)), 1.0)
    vol.inputs["Density"].default_value = density
    if "Anisotropy" in vol.inputs:
        vol.inputs["Anisotropy"].default_value = 0.3
    nt.links.new(vol.outputs[0], mout.inputs["Volume"])
    me.materials.append(mat)
    col.objects.link(ob)
    return {"object": name, "density_per_m": round(density, 5), "size_m": [round(v, 2) for v in (hi - lo)]}


def _fs_blocker(scene, objs, lamp, turn: float = 0.0) -> Optional[str]:
    """Name of the thing that stands between this lamp and the subject (most of it), or None. turn: the lamp as if it
    were moved round the subject by this many degrees."""
    dg = bpy.context.evaluated_depsgraph_get()
    lo, hi = _fs_bounds(objs)
    mid, tall = (lo + hi) / 2, hi.z - lo.z
    spin = Matrix.Rotation(math.radians(turn), 3, "Z")
    own = {o.name for o in objs} | {p.name for o in objs for p in [o.parent] if p is not None}
    small = 1e-4 * max(1e-3, (hi - lo).length)
    found: List[str] = []
    for h in (0.38, 0.1, -0.2):
        p = mid + Vector((0.0, 0.0, h * tall))
        if lamp.data.type == "SUN":
            way, left = spin @ (lamp.matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0))), 1e4
        else:
            way = mid + spin @ (lamp.matrix_world.translation - mid) - p
            left = way.length
        way = way.normalized()
        for _ in range(40):
            hit, where, _n, _i, ob, _m = scene.ray_cast(dg, p, way, distance=max(0.0, left))
            if not hit:
                break
            if ob.name in own or ob.hide_render or ob.display_type in ("WIRE", "BOUNDS") or not getattr(ob, "visible_shadow", True) \
                    or ob.name.startswith(("FOG_", "SKY_", "FX_", "REF_", "CUT_", "_KIT_")):
                left -= (where - p).length + small
                p = where + way * small
                continue
            found.append(ob.name)
            break
    return max(set(found), key=found.count) if len(found) >= 2 else None


_FS_LAMPS = ("point", "spot", "area")
_FS_FLICKERS = ("none", "fire", "broken", "storm")
_FS_SHINY = ("glow", "bulb", "lamp", "light", "glass", "flame", "fire", "screen", "window", "neon", "led", "emit")


def _fs_flicker(kind: str, f0: int, f1: int, seed: int) -> List[Tuple[int, float]]:
    """(frame, level 0-1) keys of a lamp that does not burn evenly."""
    rnd = random.Random(seed)
    if kind == "fire":
        keys, f = [], f0
        while f <= f1:
            keys.append((f, rnd.uniform(0.7, 1.15)))
            f += rnd.randint(2, 4)
        return keys
    if kind == "broken":  # stutters when it comes on, then drops out now and then
        keys = [(f0, 1.0), (f0 + 2, 0.08), (f0 + 5, 0.9), (f0 + 6, 0.1), (f0 + 10, 1.0)]
        f = f0 + 10 + rnd.randint(12, 36)
        while f + 3 <= f1:
            keys += [(f, 0.1), (f + rnd.randint(1, 3), 1.0)]
            f += rnd.randint(14, 48)
        return [k for k in keys if k[0] <= f1]
    if kind == "storm":  # dark, then double flashes
        keys, f = [(f0, 0.0)], f0 + rnd.randint(3, 14)
        while f + 9 <= f1 or len(keys) == 1:
            keys += [(f, 1.0), (f + 2, 0.12), (f + 3, 0.8), (f + 5, 0.2), (f + 9, 0.0)]
            f += rnd.randint(30, 80)
        return keys
    return [(f0, 1.0)]


def _fs_glow_material(ob, which: Any, color, strength: float):
    """The object's own copy of the shining material, with its emission set; returns (material, note or None)."""
    slots = [i for i, sl in enumerate(ob.material_slots) if sl.material and str(sl.material.get("kit_look", "")) != "outline"]
    if isinstance(which, str):
        idx = [i for i in slots if ob.material_slots[i].material.name == which]
        if not idx:
            return None, f"'{which}' is not a material of {ob.name}: {[ob.material_slots[i].material.name for i in slots]}"
    elif len(slots) > 1:
        idx = [i for i in slots if any(w in ob.material_slots[i].material.name.lower() for w in _FS_SHINY)]
        if len(idx) != 1:
            return None, (f"{ob.name} has several materials, nothing glows: name one in glow: "
                          f"{[ob.material_slots[i].material.name for i in slots]}")
    else:
        idx = slots
    name = f"MAT_{ob.name}_Glow"
    old = ob.material_slots[idx[0]].material if idx else None
    if old is not None and old.get("kit_glow_from") is not None:  # shines already
        mat = old
        if mat.node_tree.animation_data:
            mat.node_tree.animation_data_clear()
    else:
        mat = old.copy() if old is not None else bpy.data.materials.new(name)
        mat["kit_glow_from"] = old.name if old is not None else ""
        mat.name = name
    try:
        mat.use_nodes = True
    except (AttributeError, TypeError):
        pass
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
    if bsdf is None:  # toon and other flat looks: a plain shining surface
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
        bsdf.inputs["Base Color"].default_value = (*(0.5 + 0.5 * c for c in color), 1.0)
    tint = bsdf.inputs.get("Emission Color") or bsdf.inputs.get("Emission")
    for link in list(tint.links):
        nt.links.remove(link)
    tint.default_value = (*color, 1.0)
    bsdf.inputs["Emission Strength"].default_value = strength
    if hasattr(mat, "shadow_method"):  # EEVEE up to 4.1
        mat.shadow_method = "NONE"
    if idx:
        ob.material_slots[idx[0]].material = mat
    elif len(ob.material_slots):  # an empty slot: the faces point at it already
        ob.material_slots[0].material = mat
    else:
        ob.data.materials.append(mat)
    return mat, None


def _fs_lamp_away(lamp) -> None:
    """Remove a practical lamp; the thing it stood in gets its own surface back."""
    ob = lamp.parent
    _fs_remove(lamp)
    if ob is None or any(c.get("kit_practical") for c in ob.children):
        return
    for sl in getattr(ob, "material_slots", []):
        came = sl.material.get("kit_glow_from") if sl.material else None
        if came is not None:
            sl.material = bpy.data.materials.get(came) if came else None
    if hasattr(ob, "visible_shadow"):
        ob.visible_shadow = True


def _fs_practical(spec: Dict[str, Any], scene, col, reach_default: float, number: int) -> Dict[str, Any]:
    """One lamp that stands in the picture: a bulb, candle, window, screen or headlight."""
    known = {"at", "type", "color", "watts", "reach_m", "aim", "cone_deg", "on", "off", "fade", "flicker", "glow", "offset", "name"}
    odd = sorted(set(spec) - known)
    if odd:
        return {"error": f"practical: unknown {odd}", "known": sorted(known)}
    at = spec.get("at")
    ob = bpy.data.objects.get(at) if isinstance(at, str) else None
    if isinstance(at, str) and ob is None:
        return {"error": f"practical: object '{at}' not found"}
    if ob is None and not (isinstance(at, (list, tuple)) and len(at) == 3):
        return {"error": "practical: at = an object name or [x, y, z]"}
    aim = spec.get("aim")
    kind = str(spec.get("type") or ("spot" if aim is not None else "point")).lower()
    flick = str(spec.get("flicker") or "none").lower()
    if kind not in _FS_LAMPS:
        return {"error": f"practical: type '{kind}'", "types": list(_FS_LAMPS)}
    if flick not in _FS_FLICKERS:
        return {"error": f"practical: flicker '{flick}'", "flickers": list(_FS_FLICKERS)}
    tint = spec.get("color", 2700)
    color = _fs_kelvin(tint) if isinstance(tint, (int, float)) else _fs_color(tint)
    if ob is not None:
        lo, hi = _fs_bounds([ob])
        spot, size = (lo + hi) / 2, hi - lo
    else:
        spot, size = Vector(at), Vector((0.1, 0.1, 0.1))
    spot = spot + Vector(spec.get("offset") or (0, 0, 0))
    goal = None
    if isinstance(aim, str):
        tgt = bpy.data.objects.get(aim)
        if tgt is None:
            return {"error": f"practical: aim object '{aim}' not found"}
        a, b = _fs_bounds([tgt])
        goal = (a + b) / 2
    elif aim is not None:
        goal = Vector(aim)
    dg, p, high = bpy.context.evaluated_depsgraph_get(), spot.copy(), 0.0
    for _ in range(12):  # how far down is the ground: a street lamp reaches the street
        hit, where, *_rest = scene.ray_cast(dg, p, Vector((0.0, 0.0, -1.0)))
        if not hit:
            break
        high = spot.z - where.z
        p = where - Vector((0.0, 0.0, 1e-4 * max(1.0, high)))
    reach = max(0.05, float(spec.get("reach_m") or max(reach_default, min(12.0, 1.2 * high))))
    watts = float(spec["watts"]) if spec.get("watts") is not None else (12.0 if kind == "area" else 48.0) * reach * reach
    name = str(spec.get("name") or f"LGT_{ob.name.removeprefix('SM_') if ob else 'Practical%02d' % number}")
    old = bpy.data.objects.get(name)
    if old is not None:
        if old.type != "LIGHT":
            return {"error": f"practical: '{name}' is the name of another object; give the lamp its own name"}
        _fs_remove(old)
    ld = bpy.data.lights.new(name, kind.upper())
    ld.color, ld.energy = color, watts
    lamp = bpy.data.objects.new(name, ld)
    if kind == "area":
        thin = min(range(3), key=lambda i: size[i])
        normal = Vector([1.0 if i == thin else 0.0 for i in range(3)])
        if goal is None:
            normal = -normal if thin == 1 else normal  # faces the front (-Y) when nothing else is said
        elif (goal - spot).dot(normal) < 0:
            normal = -normal
        wide = [size[i] for i in range(3) if i != thin]
        ld.shape, ld.size, ld.size_y = "RECTANGLE", max(0.01, wide[0]), max(0.01, wide[1])
        spot = spot + normal * (size[thin] / 2 + 0.01 * max(size))
        lamp.rotation_euler = normal.to_track_quat("-Z", "Y").to_euler()
    else:
        ld.shadow_soft_size = max(0.005, 0.35 * min(size)) if ob is not None else 0.03 * reach
        if goal is not None:
            lamp.rotation_euler = (goal - spot).to_track_quat("-Z", "Y").to_euler()
        if kind == "spot":
            ld.spot_size, ld.spot_blend = math.radians(float(spec.get("cone_deg") or 50.0)), 0.35
    lamp.location = spot
    lamp["kit_practical"] = True
    col.objects.link(lamp)
    if ob is not None:  # a carried lantern takes its light along
        lamp.parent = ob
        lamp.matrix_parent_inverse = ob.matrix_world.inverted()
    out: Dict[str, Any] = {"name": name, "type": kind, "watts": round(watts, 2), "reach_m": round(reach, 2)}
    mat, glow = None, spec.get("glow", True)
    strength = 6.0
    if ob is not None and glow and ob.type in ("MESH", "CURVE", "FONT", "SURFACE", "META"):
        mat, note = _fs_glow_material(ob, glow, color, strength)
        if note:
            out["glow"] = note
        else:
            out["glow"] = mat.name
        if kind != "area" and hasattr(ob, "visible_shadow"):
            ob.visible_shadow = False  # the bulb must not keep its own light inside
    f_on, f_off = spec.get("on"), spec.get("off")
    if f_on is not None or f_off is not None or flick != "none":
        start = int(f_on if f_on is not None else scene.frame_start)
        end = int(f_off) - 1 if f_off is not None else max(scene.frame_end, start + 48)
        fade = max(0, int(spec.get("fade") or 0))
        keys = _fs_flicker(flick, start + fade, max(start + fade, end), number + 7)
        if f_on is not None:
            keys.insert(0, (start if fade else start - 1, 0.0))
        if f_off is not None:
            keys += [(end + 1, keys[-1][1]), (end + 1 + fade, 0.0)] if fade else [(end + 1, 0.0)]
        shine = None
        if mat is not None:
            shine = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Emission Strength"]
        for f, level in keys:
            ld.energy = watts * level
            ld.keyframe_insert("energy", frame=f)
            if shine is not None:
                shine.default_value = strength * level
                shine.keyframe_insert("default_value", frame=f)
        smooth = "LINEAR" if flick == "fire" or fade else "CONSTANT"
        for owner in (ld, mat.node_tree if mat else None):
            if owner is not None:
                _fs_set_interp(owner, smooth)
        scene.frame_set(scene.frame_current)
        out.update({"on": f_on, "off": f_off, "flicker": flick, "keys": len(keys)})
    return out


def kit_light_rig(
    preset: str = "three_point",
    target: Optional[List[str]] = None,
    camera: Optional[str] = None,
    strength: float = 1.0,
    key_color: Optional[str] = None,
    flip: bool = False,
    turn_deg: float = 0.0,
    contrast: float = 1.0,
    hard: Any = "auto",
    hdri: Optional[str] = None,
    hdri_rotation_deg: float = 0.0,
    world_color: Optional[str] = None,
    world_gradient: Optional[List[str]] = None,
    world_strength: Optional[float] = None,
    background: Optional[str] = None,
    backdrop: Optional[str] = None,
    fog: float = 0.0,
    fog_color: Optional[str] = None,
    fog_height_m: Optional[float] = None,
    exposure: Optional[float] = None,
    practicals: Optional[List[Dict[str, Any]]] = None,
    replace: bool = True,
) -> Dict[str, Any]:
    """Light the subject with a preset that scales to its size.

    camera makes the angles relative to that shot's camera instead of the subject's front; flip mirrors left and
    right; contrast above 1 dims the fill lights. hard turns the lamps into suns for toon, cel and halftone
    materials, whose bands need one clean direction ("auto" checks the materials). hdri is a file or one of
    Blender's own sky pictures (city, courtyard, forest, interior, night, studio, sunrise, sunset). backdrop is
    the colour of a studio sweep; fog runs from 0 to 1. preset "none" changes only the world and the fog.
    practicals are lamps that stand in the picture: [{"at": object or [x, y, z], "color": "#RRGGBB" or Kelvin,
    "on": frame, "off": frame, "fade": frames, "flicker": "fire"|"broken"|"storm", "aim": object or point, ...}];
    they stay when the rig changes, [] removes them all."""
    if bpy is None:
        return {"error": "scene_light_rig needs Blender"}
    key = str(preset or "three_point").lower()
    if key != "none" and key not in _FS_LIGHTS:
        return {"error": f"unknown preset '{preset}'", "presets": {k: v["for"] for k, v in _FS_LIGHTS.items()}}
    cfg = _FS_LIGHTS.get(key, {"lights": [], "for": "world only"})
    for what, value in (("key_color", key_color), ("world_color", world_color), ("background", background), ("backdrop", backdrop),
                        ("fog_color", fog_color), *(("world_gradient", c) for c in world_gradient or [])):
        try:
            _fs_color(value)
        except ValueError as exc:
            return {"error": f"{what}: {exc}"}
    objs, missing = _fs_subjects(target)
    if missing:
        return {"error": f"target objects not found: {missing}"}
    scene = bpy.context.scene
    bpy.context.view_layer.update()
    lo, hi = _fs_bounds(objs)
    center = (lo + hi) / 2
    radius = max(1e-3, (hi - lo).length / 2)
    base_az = float(turn_deg)
    cam = bpy.data.objects.get(camera) if camera else None
    if camera and (cam is None or cam.type != "CAMERA"):
        return {"error": f"camera '{camera}' not found"}
    if cam is not None:
        d = cam.matrix_world.translation - center
        base_az += math.degrees(math.atan2(d.x, -d.y))
    hdri_file = None
    if hdri:
        hdri_file = _fs_hdri_path(hdri)
        if hdri_file is None:
            return {"error": f"HDRI '{hdri}' is not a file and not one of {list(_FS_HDRI)}"}

    npr = sorted({s.material.name for o in objs for s in getattr(o, "material_slots", [])
                  if s.material and str(s.material.get("kit_look", "")) and any(k in str(s.material.get("kit_look")) for k in _FS_NPR)})
    as_sun = bool(npr) if isinstance(hard, str) or hard is None else bool(hard)
    col = _get_or_create_collection("COL_Lights")
    removed = []
    if replace:
        for ob in [o for o in bpy.data.objects if o.get("kit_light_rig") or o.name in ("KIT_Key", "KIT_Rim")]:
            if key == "none" and ob.type == "LIGHT":
                continue
            removed.append(ob.name)
            _fs_remove(ob)
    made, heading, elevation = [], 0.0, 45.0
    fills = ("Fill", "Front", "StripR", "Sky")
    for role, kind, az, el, dist, size, power, tint in cfg["lights"]:
        if as_sun and kind != "SUN" and role in fills:
            continue  # a second lamp breaks the clean two-tone band
        az = (-az if flip else az) + base_az
        a, e = math.radians(az), math.radians(el)
        dirv = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
        d = dist * radius
        spot = center + dirv * d
        goal = center
        if kind != "SUN" and spot.z < lo.z + 0.05 * radius:  # from below means from the floor, not from under it
            spot = Vector((center.x + math.sin(a) * d * 0.7, center.y - math.cos(a) * d * 0.7, lo.z + 0.08 * radius))
            goal = center + Vector((0, 0, (hi.z - lo.z) * 0.3))
            dirv = (spot - goal).normalized()
            d = (spot - goal).length
        real = "SUN" if as_sun else kind
        ld = bpy.data.lights.new(f"LGT_{role}", real)
        main = role in ("Key", "Sun", "Moon", "Under", "Fire", "Top", "Magenta")
        ld.color = _fs_color(key_color) if (key_color and main) else (_fs_kelvin(tint) if isinstance(tint, (int, float)) else _fs_color(tint))
        k = float(strength) * (1.0 if role not in fills else 1.0 / max(0.1, float(contrast)))
        if real == "SUN":
            ld.energy = (power if kind == "SUN" else min(4.0, power * 0.22)) * k
            ld.angle = math.radians(size if kind == "SUN" else 0.5)
        else:
            ld.energy = power * d * d * k * (4.0 if real == "POINT" else 1.0)
            if real == "AREA":
                ld.shape = "DISK"
                ld.size = size * radius
            else:
                ld.shadow_soft_size = size * radius
        ob = bpy.data.objects.new(f"LGT_{role}", ld)
        ob.location = spot
        ob.rotation_euler = (goal - spot).to_track_quat("-Z", "Y").to_euler()
        ob["kit_light_rig"] = True
        col.objects.link(ob)
        if cfg.get("flicker") == role:
            rnd = random.Random(7)
            f0, f1 = scene.frame_start, max(scene.frame_start + 24, scene.frame_end)
            e0 = ld.energy
            f = f0
            while f <= f1:
                ld.energy = e0 * rnd.uniform(0.72, 1.15)
                ld.keyframe_insert("energy", frame=f)
                f += rnd.randint(2, 4)
            ld.energy = e0
        if kind == "SUN":
            heading, elevation = az, el
        made.append({"name": ob.name, "type": real, "azimuth_deg": round(az, 1), "elevation_deg": el,
                     "distance_m": round(d, 3), "energy": round(ld.energy, 3)})

    spec = dict(cfg.get("world") or {"color": "#0D0F12", "strength": 0.5})
    if world_gradient:
        spec = {"gradient": list(world_gradient)[:2], "strength": spec.get("strength", 0.8)}
    if world_color:
        spec = {"color": world_color, "strength": spec.get("strength", 0.8)}
    sun = None
    if cfg.get("sky") and not (world_color or world_gradient or hdri_file):
        # Sky Texture: rotation 0 puts the sun at +Y and turns clockwise seen from above
        sun = {"elevation": elevation, "heading": 180.0 - heading, "strength": cfg["sky"]["strength"]}
    if key == "none" and scene.world is not None and not (hdri_file or world_color or world_gradient or background):
        world = {"kept": scene.world.name}
    else:
        world = _fs_world(scene, spec, hdri_file, sun, world_strength, float(hdri_rotation_deg),
                          background or (cfg.get("background") if not (hdri_file or world_color or world_gradient) else None))
    bpy.context.view_layer.update()
    blocked = {}
    for row in made:
        what = _fs_blocker(scene, objs, bpy.data.objects[row["name"]]) if objs else None
        if what:
            blocked[row["name"]] = what
    out: Dict[str, Any] = {"preset": key, "for": cfg["for"], "lights": made, "world": world, "removed": removed,
                           "subject": [o.name for o in objs][:12], "subject_radius_m": round(radius, 3),
                           "hard_light": as_sun}
    if blocked:
        main = made[0]["name"]
        note = "; ".join(f"{n} is behind {w}" for n, w in blocked.items())
        if main in blocked:
            free = next((t for t in (30, -30, 60, -60, 90, -90, 120, -120, 150, -150, 180) if _fs_blocker(scene, objs, bpy.data.objects[main], t) is None), None)
            note += (f": the main light does not reach the subject, turn_deg={round(float(turn_deg) + free) % 360} frees it" if free is not None else
                     ": the main light does not reach the subject from any side (a closed room): use practicals inside the room, or open a wall no camera sees")
        out["blocked"] = blocked
        out["warning"] = note
    if as_sun and npr:
        out["hard_because"] = f"toon-type materials: {npr[:4]}"
    if backdrop:
        out["backdrop"] = _fs_backdrop(center, radius, lo.z, base_az, backdrop, col)
    if fog:
        view = (cam.matrix_world.translation - center).length if cam else 5.0 * radius
        out["fog"] = _fs_fog(scene, fog, fog_color, fog_height_m, max(view, 2.0 * radius), col)
    cy = getattr(scene, "cycles", None)
    if cy is not None and key != "none":                        # painted colours stay clean: no yellow light from a yellow star on the grey beside it
        if key == "painted":
            if "kit_bounces" not in scene:
                scene["kit_bounces"] = int(cy.diffuse_bounces)
            cy.diffuse_bounces = 0
        elif "kit_bounces" in scene:
            cy.diffuse_bounces = int(scene["kit_bounces"])
            del scene["kit_bounces"]
    if exposure is not None:
        scene.view_settings.exposure = float(exposure)
    out["exposure"] = round(scene.view_settings.exposure, 3)
    if practicals is not None and not practicals:
        out["practicals_removed"] = [o.name for o in list(bpy.data.objects) if o.get("kit_practical")]
        for n in out["practicals_removed"]:
            _fs_lamp_away(bpy.data.objects[n])
    if practicals:
        rows = [_fs_practical(dict(p), scene, col, min(12.0, max(0.1, 2.5 * radius)), i + 1) for i, p in enumerate(practicals)]
        out["practicals"] = rows
        bad = [r["error"] for r in rows if "error" in r]
        if bad:
            out["error"] = "; ".join(bad)
    kept = [o.name for o in scene.objects if o.type == "LIGHT" and o.get("kit_practical")]
    if kept:
        out["practical_lamps"] = kept
    others = [o.name for o in scene.objects if o.type == "LIGHT" and not o.get("kit_light_rig") and not o.get("kit_practical")]
    if others:
        out["other_lights"] = others
    out["next"] = "look(views=['camera'], shading='rendered') and read its brightness: a mean of 0.2-0.6 suits most shots"
    return out


# ---------------------------------------------------------------------------------------------- camera shots
# shot size -> share of the subject's height in the picture, measured from its top; None = whole subject
_FS_SIZES = {"extreme_wide": 7.0, "wide": 2.6, "full": 1.18, "medium_wide": 0.78, "medium": 0.55, "medium_close": 0.36,
             "close": 0.24, "extreme_close": 0.10}
_FS_ANGLES = {"eye": 4.0, "low": -18.0, "worm": -40.0, "high": 28.0, "top": 89.0}
_FS_SIDES = {"front": 0.0, "three_quarter": 38.0, "side": 90.0, "right": 90.0, "back_three_quarter": 142.0, "back": 180.0,
             "left": -90.0, "three_quarter_left": -38.0}
_FS_MOVES = ("static", "pan", "whip_pan", "tilt", "push_in", "pull_out", "track", "truck", "boom", "zoom", "dolly_zoom",
             "arc", "orbit", "roll", "birdseye", "follow", "path", "handheld")
_FS_EASE = {"in_out": ("BEZIER", "EASE_IN_OUT"), "in": ("SINE", "EASE_IN"), "out": ("SINE", "EASE_OUT"), "linear": ("LINEAR", "AUTO"),
            "strong": ("CUBIC", "EASE_IN_OUT"), "smooth": ("BEZIER", "EASE_IN_OUT")}
_FS_PLACES = {"center": 0.0, "left": 1.0, "right": -1.0}


def _fs_empty(name: str, loc, col):
    old = bpy.data.objects.get(name)
    if old:
        bpy.data.objects.remove(old, do_unlink=True)
    e = bpy.data.objects.new(name, None)
    e.empty_display_type = "PLAIN_AXES"
    e.empty_display_size = 0.2
    e.location = Vector(loc)
    e.hide_render = True
    col.objects.link(e)
    return e


def _fs_vfov(cam_data, scene) -> Tuple[float, float]:
    """Horizontal and vertical field of view in radians for the scene's picture shape."""
    rx = scene.render.resolution_x * scene.render.pixel_aspect_x
    ry = scene.render.resolution_y * scene.render.pixel_aspect_y
    sensor = cam_data.sensor_width
    if cam_data.sensor_fit == "VERTICAL":
        v = 2 * math.atan(cam_data.sensor_height / (2 * cam_data.lens))
        return 2 * math.atan(math.tan(v / 2) * rx / ry), v
    if cam_data.sensor_fit == "AUTO" and ry > rx:
        v = 2 * math.atan(sensor / (2 * cam_data.lens))
        return 2 * math.atan(math.tan(v / 2) * rx / ry), v
    h = 2 * math.atan(sensor / (2 * cam_data.lens))
    return h, 2 * math.atan(math.tan(h / 2) * ry / rx)


def _fs_frame(objs, size: str, az: float, el: float, cam_data, scene, fill: Optional[float]):
    """Where a camera must stand and look so that this much of the subject fills the picture."""
    lo, hi = _fs_bounds(objs)
    dims = hi - lo
    mid = (lo + hi) / 2
    share = float(fill) if fill else _FS_SIZES[size]
    tall = dims.z > 1.4 * max(dims.x, dims.y)  # a standing figure: small sizes frame it from the top (head) down
    hf, vf = _fs_vfov(cam_data, scene)
    aim = mid.copy()
    dirv = Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))
    right = Vector((math.cos(az), math.sin(az), 0.0))
    up = right.cross(-dirv).normalized()
    corners = [Vector((x, y, z)) for x in (lo.x, hi.x) for y in (lo.y, hi.y) for z in (lo.z, hi.z)]
    span_v = max(c.dot(up) for c in corners) - min(c.dot(up) for c in corners)
    span_h = max(c.dot(right) for c in corners) - min(c.dot(right) for c in corners)
    depth = (max(c.dot(dirv) for c in corners) - min(c.dot(dirv) for c in corners)) / 2
    if share >= 1.0:
        dist = max(span_v * share / (2 * math.tan(vf / 2)), span_h * share / (2 * math.tan(hf / 2))) + depth
    else:
        if tall:
            vis = share * dims.z
            aim.z = hi.z - vis * 0.46  # a little headroom
            dist = vis / (2 * math.tan(vf / 2))
        else:
            dist = share * max(span_v / (2 * math.tan(vf / 2)), span_h / (2 * math.tan(hf / 2)))
        dist = max(dist, depth * 1.05 + 0.02 * max(dims))
    return aim, dirv, max(dist, 1e-3), dims




def kit_camera_shot(
    action: str = "add",
    name: str = "CAM_Shot01",
    subject: Any = None,
    move: str = "static",
    size: str = "full",
    angle: Any = "eye",
    side: Any = "three_quarter",
    lens: float = 50.0,
    frames: Optional[List[int]] = None,
    amount: Optional[float] = None,
    ease: Optional[str] = None,
    hold: int = 0,
    fill: Optional[float] = None,
    location: Optional[List[float]] = None,
    look_at: Optional[List[float]] = None,
    location_end: Optional[List[float]] = None,
    look_at_end: Optional[List[float]] = None,
    lens_end: Optional[float] = None,
    points: Optional[List[List[float]]] = None,
    subject_end: Any = None,
    fstop: Optional[float] = None,
    focus: Optional[str] = None,
    shake: float = 0.0,
    roll_deg: float = 0.0,
    offset: Optional[List[float]] = None,
    place: str = "center",
    seed: int = 7,
) -> Dict[str, Any]:
    """Make, list, audit or remove shot cameras.

    add frames the subject from its real size: size (extreme_wide .. extreme_close), angle (eye, low, worm, high,
    top or degrees) and side (front, three_quarter, side, back ... or degrees). location and look_at override it.
    move: static, pan, whip_pan, tilt, push_in, pull_out, track, truck, boom, zoom, dolly_zoom, arc, orbit, roll,
    birdseye, follow (keeps its offset from a moving subject), path (points). amount is degrees for turning moves
    and a share of the camera distance for travelling ones. shake (0-1) adds handheld movement to any move.
    fill shows this much of the subject's height instead of a size (0.5 = upper half, 1.2 = all of it with a margin).
    place = left | right puts the subject on a third line. offset is the camera's place from the subject for follow.
    Every shot gets a timeline marker, so the render cuts between cameras by itself."""
    if bpy is None:
        return {"error": "camera_shot needs Blender"}
    action = str(action or "add").lower()
    scene = bpy.context.scene
    if action == "list":
        return {"shots": _fs_shots(scene), "fps": scene.render.fps, "frame_range": [scene.frame_start, scene.frame_end]}
    if action == "audit":
        known = [s["camera"] for s in _fs_shots(scene)]
        if name in known:
            return _fs_audit_shots(scene, [name])
        if name not in ("", "all", "CAM_Shot01"):
            return {"error": f"no shot '{name}'", "shots": known, "pass": False}
        return _fs_audit_shots(scene, None)
    if action == "remove":
        gone = []
        base = name[4:] if name.startswith("CAM_") else name
        for ob in [o for o in bpy.data.objects if o.name == name or o.name.startswith(f"CAMRIG_{base}_")]:
            gone.append(ob.name)
            _fs_remove(ob) if ob.data else bpy.data.objects.remove(ob, do_unlink=True)
        for m in [m for m in scene.timeline_markers if m.name == name]:
            scene.timeline_markers.remove(m)
        return {"removed": gone}
    if action != "add":
        return {"error": "action must be add, list, audit or remove"}

    move = str(move or "static").lower()
    if move == "handheld":  # handheld is a quality, not a path
        move, shake = "static", shake or 0.5
    if move not in _FS_MOVES:
        return {"error": f"unknown move '{move}'", "moves": list(_FS_MOVES)}
    size = str(size or "full").lower()
    if size not in _FS_SIZES and not fill:
        return {"error": f"unknown size '{size}'", "sizes": list(_FS_SIZES)}
    if ease is not None and str(ease).lower() not in _FS_EASE:
        return {"error": f"unknown ease '{ease}'", "eases": list(_FS_EASE)}
    if str(place).lower() not in _FS_PLACES:
        return {"error": f"place must be one of {list(_FS_PLACES)}: where the subject stands in the picture"}
    el = _FS_ANGLES.get(str(angle).lower()) if isinstance(angle, str) else float(angle)
    az = _FS_SIDES.get(str(side).lower()) if isinstance(side, str) else float(side)
    if el is None or az is None:
        return {"error": f"angle must be {list(_FS_ANGLES)} or degrees, side {list(_FS_SIDES)} or degrees"}
    objs, missing = _fs_subjects([subject] if isinstance(subject, str) else subject)
    if missing:
        return {"error": f"subject not found: {missing}"}
    f0, f1 = (int(frames[0]), int(frames[1])) if frames else (scene.frame_start, scene.frame_end)
    if f1 < f0 or (f1 == f0 and move != "static"):
        return {"error": "frames needs [start, end] with end after start"}
    name = name if name.startswith("CAM_") else f"CAM_{name}"
    base = name[4:]
    col = _get_or_create_collection("COL_Cameras")
    kit_camera_shot(action="remove", name=name)
    data = bpy.data.cameras.new(name)
    data.lens = float(lens)
    if str(place).lower() != "center":  # on a third line, without changing the perspective
        data.shift_x = _FS_PLACES[str(place).lower()] / 6.0 * scene.render.resolution_x / max(scene.render.resolution_x, scene.render.resolution_y)
    keep = scene.frame_current
    scene.frame_set(f0)
    if move == "birdseye":
        el = 89.9
    aim, dirv, dist, dims = _fs_frame(objs, size, math.radians(az), math.radians(el), data, scene, fill)
    if look_at is not None:
        aim = Vector(look_at)
    pos = Vector(location) if location is not None else aim + dirv * dist
    if location is not None:
        dist = max(1e-3, (pos - aim).length)
        dirv = (pos - aim) / dist
    ground = _fs_bounds(objs)[0].z
    lifted = False
    if location is None and pos.z < ground + 0.02 * max(dims):  # a low angle must not go under the floor
        pos.z = ground + 0.02 * max(dims)
        lifted = True
    cam = bpy.data.objects.new(name, data)
    col.objects.link(cam)
    cam.location = pos
    cam["kit_shot"] = json.dumps({"move": move, "size": size, "subject": [o.name for o in objs][:20], "frames": [f0, f1],
                                  "roll": bool(roll_deg) or move == "roll",
                                  "aspect": round(scene.render.resolution_x / max(1, scene.render.resolution_y), 3)})
    target = None
    interp, easing = _FS_EASE.get(str(ease or ("linear" if move in ("track", "truck", "orbit", "dolly_zoom", "roll", "follow", "path")
                                               else "in_out")).lower(), _FS_EASE["in_out"])
    h0 = min(f1, f0 + max(0, int(hold)))
    right = Vector((math.cos(math.atan2(dirv.x, -dirv.y)), math.sin(math.atan2(dirv.x, -dirv.y)), 0.0))

    def track_to(empty):
        c = cam.constraints.new("TRACK_TO")
        c.target, c.track_axis, c.up_axis = empty, "TRACK_NEGATIVE_Z", "UP_Y"

    def key_loc(ob, loc, frame):
        ob.location = loc
        ob.keyframe_insert("location", frame=frame)

    straight_down = abs(dirv.z) > 0.99
    if move in ("roll",) or straight_down or roll_deg:
        q = Quaternion((0, 0, 1), math.radians(az)) if straight_down else (aim - pos).to_track_quat("-Z", "Y")
        cam.rotation_mode = "QUATERNION"
        if move == "roll":
            total = 30.0 if amount is None else float(amount)
            steps = max(2, int(abs(total) // 30) + 2)
            for i in range(steps + 1):
                t = i / steps
                cam.rotation_quaternion = q @ Quaternion((0, 0, 1), math.radians(roll_deg + total * t))
                cam.keyframe_insert("rotation_quaternion", frame=h0 + (f1 - h0) * t)
        else:
            cam.rotation_quaternion = q @ Quaternion((0, 0, 1), math.radians(roll_deg))
    else:
        target = _fs_empty(f"CAMRIG_{base}_Target", aim, col)
        track_to(target)

    end_pos = Vector(location_end) if location_end is not None else None
    extra: Dict[str, Any] = {}
    if move in ("push_in", "pull_out", "track", "truck", "boom", "birdseye") or (move == "static" and end_pos is not None):
        if end_pos is None:
            share = amount
            if move == "push_in":      # the framed size is where the push ends
                end_pos = pos.copy()
                pos = aim + (pos - aim) * (1.0 + (0.45 if share is None else float(share)))
            elif move == "pull_out":
                end_pos = aim + (pos - aim) * (1.0 + (0.7 if share is None else float(share)))
            elif move in ("track", "truck"):
                step = right * dist * (0.6 if share is None else float(share)) / 2
                end_pos, pos = pos + step, pos - step
            elif move == "boom":
                step = Vector((0, 0, dist * (0.6 if share is None else float(share))))
                end_pos = pos + step
            else:
                end_pos = aim + (pos - aim) * (1.0 - (0.0 if share is None else float(share)))
        if (end_pos - pos).length > 1e-6:
            key_loc(cam, pos, h0)
            key_loc(cam, end_pos, f1)
            _fs_set_interp(cam, interp, easing, ("location",))
            if move in ("track", "truck") and target is not None and look_at_end is None and move == "truck":
                shift = end_pos - pos  # a truck keeps looking the same way
                key_loc(target, aim - shift / 2, h0)
                key_loc(target, aim + shift / 2, f1)
                _fs_set_interp(target, interp, easing)
        cam.location = pos
    elif move in ("pan", "whip_pan", "tilt"):
        if look_at_end is not None:
            aim2 = Vector(look_at_end)
        elif subject_end:
            objs2, miss2 = _fs_subjects([subject_end] if isinstance(subject_end, str) else subject_end)
            if miss2:
                return {"error": f"subject_end not found: {miss2}"}
            l2, h2 = _fs_bounds(objs2)
            aim2 = (l2 + h2) / 2
        else:
            deg = math.radians((25.0 if move != "whip_pan" else 70.0) if amount is None else float(amount))
            v = aim - pos
            if move == "tilt":  # from low to high across the subject
                v0 = Quaternion(right, -deg / 2) @ v
                aim, aim2 = pos + v0, pos + Quaternion(right, deg / 2) @ v
            else:
                aim, aim2 = pos + Quaternion((0, 0, 1), deg / 2) @ v, pos + Quaternion((0, 0, 1), -deg / 2) @ v
        key_loc(target, aim, h0)
        key_loc(target, aim2, f1)
        _fs_set_interp(target, interp, easing)
        if move == "whip_pan":
            scene.render.use_motion_blur = True
            extra["motion_blur"] = "switched on: a whip pan needs it"
    elif move == "zoom":
        # like a push in, the framed size is where the zoom ends, unless lens_end says otherwise
        first, last = (float(lens), float(lens_end)) if lens_end else (float(lens) / (1.6 if amount is None else 1.0 + float(amount)), float(lens))
        data.lens = first
        data.keyframe_insert("lens", frame=h0)
        data.lens = last
        data.keyframe_insert("lens", frame=f1)
        _fs_set_interp(data, interp, easing)
        extra["lens_start"], extra["lens_end"] = round(first, 2), round(last, 2)
    elif move == "dolly_zoom":
        # subject size is lens / distance: key both together often enough that it never drifts
        d0 = dist
        d1 = dist * (1.0 + (0.9 if amount is None else float(amount)))
        n = max(2, min(24, (f1 - h0) // 4))
        for i in range(n + 1):
            t = i / n
            d = d0 + (d1 - d0) * t
            key_loc(cam, aim + dirv * d, h0 + (f1 - h0) * t)
            data.lens = float(lens) * d / d0
            data.keyframe_insert("lens", frame=h0 + (f1 - h0) * t)
        _fs_set_interp(cam, "LINEAR")
        _fs_set_interp(data, "LINEAR")
        extra["lens_end"] = round(float(lens) * d1 / d0, 2)
    elif move in ("arc", "orbit"):
        deg = (360.0 if move == "orbit" else 50.0) if amount is None else float(amount)
        pivot = _fs_empty(f"CAMRIG_{base}_Pivot", aim, col)
        cam.parent = pivot
        cam.location = pos - aim
        a0, a1 = (0.0, deg) if move == "orbit" else (-deg / 2, deg / 2)
        # an orbit ends one step before the start, so the loop has no doubled frame
        last = a1 - (a1 - a0) / (f1 - h0 + 1) if move == "orbit" and abs(deg) >= 359.9 else a1
        pivot.rotation_euler = (0, 0, math.radians(a0))
        pivot.keyframe_insert("rotation_euler", index=2, frame=h0)
        pivot.rotation_euler = (0, 0, math.radians(last))
        pivot.keyframe_insert("rotation_euler", index=2, frame=f1)
        _fs_set_interp(pivot, interp, easing)
        extra["degrees"] = deg
    elif move == "path":
        if not points or len(points) < 2:
            return {"error": "move 'path' needs points: two or more [x, y, z] camera positions"}
        P = [Vector(p) for p in points]
        seg = [0.0]
        for a, b in zip(P[:-1], P[1:]):
            seg.append(seg[-1] + (b - a).length)
        for p, s in zip(P, seg):
            key_loc(cam, p, h0 + (f1 - h0) * s / max(seg[-1], 1e-9))
        _fs_set_interp(cam, "BEZIER")
        cam.location = P[0]
        extra["path_m"] = round(seg[-1], 3)
    elif move == "follow":
        lag = 0.18 if amount is None else max(0.02, min(1.0, float(amount)))
        off = Vector(offset) if offset is not None else pos - aim
        rel = aim - sum(_fs_bounds(objs), Vector()) / 2
        step = 2
        smooth = None
        travel = 0.0
        first = None
        f = f0
        while f <= f1:
            scene.frame_set(f)
            l2, h2 = _fs_bounds(objs)
            c = (l2 + h2) / 2 + rel
            smooth = c.copy() if smooth is None else smooth.lerp(c, min(1.0, 1 - (1 - lag) ** step))
            first = first or c.copy()
            travel = max(travel, (c - first).length)
            # the camera trails sideways only, so the subject never grows or shrinks, and never by more than a
            # share of the picture
            late = c - smooth
            late -= off.normalized() * late.dot(off.normalized())
            if late.length > 0.12 * off.length:
                late *= 0.12 * off.length / late.length
            key_loc(cam, c - late + off, f)
            if target is not None:
                key_loc(target, c - late, f)
            f += step
        _fs_set_interp(cam, "BEZIER")
        if target is not None:
            _fs_set_interp(target, "BEZIER")
        extra["subject_travel_m"] = round(travel, 3)
        if travel < 1e-3:
            extra["warning"] = "the subject does not move in these frames: animate it first, then make the follow shot"
    if look_at_end is not None and target is not None and move not in ("pan", "whip_pan", "tilt"):
        key_loc(target, aim, h0)
        key_loc(target, Vector(look_at_end), f1)
        _fs_set_interp(target, interp, easing)
    if shake:
        rnd = random.Random(int(seed))
        amp = 0.012 * dist * float(shake)
        for ob, k in ((cam, 1.0), (target, 0.8)):
            if ob is None:
                continue
            val = Vector((0, 0, 0))
            f = f0
            while f <= f1:
                val = val * 0.55 + Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-1, 1))) * amp * k * 0.45
                ob.delta_location = val
                ob.keyframe_insert("delta_location", frame=f)
                f += 3
            _fs_set_interp(ob, "BEZIER", paths=("delta_location",))
            ob.delta_location = (0, 0, 0)
    for owner in (cam, data, target, cam.parent):
        if owner is not None:
            _fs_action_name(owner, f"AN_{owner.name}")

    if fstop or focus:
        data.dof.use_dof = True
        data.dof.aperture_fstop = float(fstop or 2.8)
        fo = bpy.data.objects.get(focus) if focus else target
        if focus and fo is None:
            return {"error": f"focus object '{focus}' not found"}
        if fo is not None:
            data.dof.focus_object = fo
        else:
            data.dof.focus_distance = dist
    far = max((hi - pos).length for hi in _fs_bounds([o for o in scene.objects if o.type in _FS_SOLID and not o.name.startswith("FOG_")] or objs))
    near = min((pos - aim).length, ((end_pos or pos) - aim).length) - max(dims) / 2
    data.clip_start = max(1e-4, min(0.1, 0.05 * dist, near * 0.5 if near > 0 else 0.02 * dist))
    data.clip_end = max(100.0, 6.0 * far, 12.0 * dist)
    for m in [m for m in scene.timeline_markers if m.name == name or m.frame == f0 and m.camera is not None]:
        scene.timeline_markers.remove(m)
    mk = scene.timeline_markers.new(name, frame=f0)
    mk.camera = cam
    scene.camera = cam
    shots = _fs_shots(scene)
    scene.frame_start = min([s["frames"][0] for s in shots] or [f0])
    scene.frame_end = max([s["frames"][1] for s in shots] or [f1])
    scene.frame_set(keep if f0 <= keep <= f1 else f0)
    audit = _fs_audit_shots(scene, [name])
    out = {"camera": name, "move": move, "size": size, "frames": [f0, f1], "seconds": round((f1 - f0 + 1) / scene.render.fps, 2),
           "lens_mm": lens, "distance_m": round(dist, 3), "position": [round(v, 3) for v in pos], "looks_at": [round(v, 3) for v in aim],
           "target": target.name if target else None, "scene_frames": [scene.frame_start, scene.frame_end], **extra,
           "audit": {"pass": audit["pass"], "failed": audit["shots"][0]["failed"] if audit["shots"] else []}}
    if lifted:
        out["note"] = "raised to stay above the ground"
    if data.dof.use_dof:
        out["dof"] = {"fstop": round(data.dof.aperture_fstop, 2), "focus": data.dof.focus_object.name if data.dof.focus_object else round(dist, 3)}
    out["next"] = f"look(views=['{name}']) to see the shot through this camera"
    return out


def _fs_shots(scene) -> List[Dict[str, Any]]:
    rows = []
    marks = {m.camera.name: m.frame for m in scene.timeline_markers if m.camera is not None}
    for ob in scene.objects:
        if ob.type != "CAMERA" or ob.name.startswith(("CAM_Ref_", "_KIT_")):
            continue
        info = {}
        try:
            info = json.loads(ob.get("kit_shot", "{}"))
        except ValueError:
            pass
        fr = info.get("frames") or ([marks[ob.name], scene.frame_end] if ob.name in marks else None)
        if fr is None:
            continue
        rows.append({"camera": ob.name, "frames": fr, "move": info.get("move"), "size": info.get("size"),
                     "subject": info.get("subject"), "lens_mm": round(ob.data.lens, 2), "marker": marks.get(ob.name)})
    return sorted(rows, key=lambda r: r["frames"][0])


def _fs_audit_shots(scene, names: Optional[List[str]]) -> Dict[str, Any]:
    """Measure every shot at its start, middle and end: subject in frame, big enough, not hidden, horizon, clip planes."""
    from bpy_extras.object_utils import world_to_camera_view
    keep = scene.frame_current
    out, spans = [], []
    shots = [s for s in _fs_shots(scene) if names is None or s["camera"] in names]
    for s in shots:
        cam = bpy.data.objects[s["camera"]]
        subj, _ = _fs_expand(s["subject"] or [])
        subj = [o for o in subj if not o.name.startswith(_FS_NOT_SUBJECT)] or _fs_subjects(None)[0]
        info = {}
        try:
            info = json.loads(cam.get("kit_shot", "{}"))
        except ValueError:
            pass
        close = info.get("size") in ("medium_wide", "medium", "medium_close", "close", "extreme_close")
        f0, f1 = s["frames"]
        rows, last, path = [], None, 0.0
        samples = sorted({f0, (f0 + f1) // 2, f1} | {f0 + (f1 - f0) * i // 8 for i in range(9)})
        for f in samples:
            scene.frame_set(f)
            dg = bpy.context.evaluated_depsgraph_get()
            mw = cam.evaluated_get(dg).matrix_world.copy()
            pos = mw.translation.copy()
            if last is not None:
                path += (pos - last).length
            last = pos
            if f not in (f0, (f0 + f1) // 2, f1):
                continue
            lo, hi = _fs_bounds(subj)
            corners = [Vector((x, y, z)) for x in (lo.x, hi.x) for y in (lo.y, hi.y) for z in (lo.z, hi.z)]
            pts = [world_to_camera_view(scene, cam, c) for c in corners]
            xs, ys, zs = [p.x for p in pts], [p.y for p in pts], [p.z for p in pts]
            vis_w = max(0.0, min(1.0, max(xs)) - max(0.0, min(xs)))
            vis_h = max(0.0, min(1.0, max(ys)) - max(0.0, min(ys)))
            inside = min(zs) > 0 and min(xs) >= -0.001 and max(xs) <= 1.001 and min(ys) >= -0.001 and max(ys) <= 1.001
            # is something standing in front of the subject?
            blocked, tests = 0, 0
            names_s = {o.name for o in subj}
            mid = (lo + hi) / 2
            for k in (0.0, 0.3, -0.3):
                goal = mid + Vector((0, 0, k * (hi.z - lo.z)))
                v = goal - pos
                hit = scene.ray_cast(dg, pos + v.normalized() * cam.data.clip_start, v.normalized(), distance=v.length)
                tests += 1
                if hit[0] and hit[4] is not None and hit[4].name not in names_s and not hit[4].name.startswith("FOG_") and (Vector(hit[1]) - pos).length < v.length - (hi - lo).length / 2:
                    blocked += 1
            right = mw.to_quaternion() @ Vector((1, 0, 0))
            rows.append({"frame": f, "in_frame": inside, "width": round(vis_w, 3), "height": round(vis_h, 3),
                         "min_dist": round(min((c - pos).length for c in corners), 3), "max_dist": round(max((c - pos).length for c in corners), 3),
                         "roll_deg": round(math.degrees(math.asin(max(-1.0, min(1.0, right.z)))), 2), "blocked": blocked == tests,
                         "in_front": max(zs) > 0})
        straight = info.get("move") == "birdseye"
        checks = {
            "subject_in_frame": all(r["in_front"] and (r["width"] > 0.03 and r["height"] > 0.03 if (close or info.get("move") in ("pan", "whip_pan", "tilt", "track", "truck")) else r["in_frame"]) for r in rows),
            "subject_big_enough": all(max(r["width"], r["height"]) >= 0.04 for r in rows),
            "subject_not_hidden": not all(r["blocked"] for r in rows),
            "horizon_level": bool(info.get("roll")) or straight or all(abs(r["roll_deg"]) <= 1.0 for r in rows),
            "clip_planes": all(cam.data.clip_start < max(r["min_dist"], 1e-3) or close for r in rows) and all(cam.data.clip_end > r["max_dist"] for r in rows),
            "picture_shape_unchanged": abs(info.get("aspect", 0) - scene.render.resolution_x / max(1, scene.render.resolution_y)) < 0.02 or not info.get("aspect"),
            "camera_moves_as_planned": info.get("move") not in ("push_in", "pull_out", "track", "truck", "boom", "arc", "orbit", "path", "dolly_zoom") or path > 1e-4,
        }
        sec = max(1, f1 - f0) / scene.render.fps
        spans.append((f0, f1, s["camera"]))
        out.append({"camera": s["camera"], "frames": s["frames"], "seconds": round((f1 - f0 + 1) / scene.render.fps, 2), "path_m": round(path, 3),
                    "speed_mps": round(path / sec, 3), "samples": rows, "failed": [k for k, v in checks.items() if not v], "pass": all(checks.values())})
    scene.frame_set(keep)
    gaps = []
    spans.sort()
    if names is None:
        for (a0, a1, an), (b0, b1, bn) in zip(spans[:-1], spans[1:]):
            if b0 > a1 + 1:
                gaps.append(f"frames {a1 + 1}-{b0 - 1} between {an} and {bn} have no shot")
            elif b0 <= a1:
                gaps.append(f"{an} and {bn} overlap: {bn} takes over at frame {b0}")
    return {"shots": out, "timeline": gaps, "fps": scene.render.fps, "pass": bool(out) and all(s["pass"] for s in out),
            "note": None if out else "no shot cameras: make one with camera_shot(action='add')"}


def _fs_scene_audit(target_objects=None) -> Dict[str, Any]:
    """Is this scene ready to render? Camera and shots, light, missing files, unbaked physics, things that show in
    the window but not in the picture."""
    sc = bpy.context.scene
    fail: List[str] = []
    warn: List[str] = []
    shots = _fs_audit_shots(sc, None)
    if not shots["shots"] and sc.camera is None:
        fail.append("no camera: make one with camera_shot")
    for s in shots["shots"]:
        if not s["pass"]:
            fail.append(f"{s['camera']}: {', '.join(s['failed'])}")
    warn += shots.get("timeline", [])
    lamps = [o for o in sc.objects if o.type == "LIGHT" and not o.hide_render and o.data.energy > 0]
    glow = 0.0
    if sc.world is not None:
        nt = sc.world.node_tree
        if nt is not None:
            for n in nt.nodes:
                if n.type == "BACKGROUND" and n.outputs[0].is_linked:
                    col = n.inputs["Color"]
                    glow = max(glow, n.inputs["Strength"].default_value * (1.0 if col.is_linked else max(list(col.default_value)[:3])))
        else:
            glow = max(list(sc.world.color))
    shines = False
    for m in {s.material for o in sc.objects if not o.hide_render for s in getattr(o, "material_slots", []) if s.material}:
        for n in (m.node_tree.nodes if m.node_tree else []):
            k = n.inputs.get("Emission Strength") if n.type == "BSDF_PRINCIPLED" else (n.inputs.get("Strength") if n.type == "EMISSION" else None)
            c = n.inputs.get("Emission Color") if n.type == "BSDF_PRINCIPLED" else None
            if k is not None and (k.is_linked or k.default_value > 0.05) and (c is None or c.is_linked or max(list(c.default_value)[:3]) > 0.01):
                shines = True
    if not lamps and glow < 0.02 and not shines:
        fail.append("no light: the picture will be black. Use scene_light_rig")
    lost = [i.name for i in bpy.data.images if i.users and i.source == "FILE" and not i.packed_file and i.filepath
            and not Path(bpy.path.abspath(i.filepath, library=i.library)).is_file()]
    if lost:
        fail.append(f"missing image files: {lost[:8]}")
    raw = [o.name for o in sc.objects for m in o.modifiers if m.type in ("CLOTH", "SOFT_BODY") and not m.point_cache.is_baked]
    if raw:
        fail.append(f"physics not baked: {sorted(set(raw))[:8]}. Use sim_setup(kind='bake')")
    gone = [o.name for o in sc.objects if o.type in _FS_SOLID and o.type != "ARMATURE" and o.visible_get() and o.hide_render
            and not o.name.startswith(_FS_NOT_SUBJECT) and not (o.animation_data and o.animation_data.action)]
    if gone:
        warn.append(f"shown in the window but not in the render: {gone[:8]}")
    r = sc.render
    if r.resolution_x % 2 or r.resolution_y % 2:
        fail.append("the picture size must be even numbers for a video")
    if sc.frame_end <= sc.frame_start and shots["shots"]:
        warn.append("the scene is one frame long")
    return {"audit": "scene", "shots": [{k: s[k] for k in ("camera", "frames", "seconds", "pass", "failed")} for s in shots["shots"]],
            "lights": len(lamps), "size": [r.resolution_x, r.resolution_y], "fps": round(r.fps / r.fps_base, 3),
            "seconds": round((sc.frame_end - sc.frame_start + 1) / (r.fps / r.fps_base), 2), "failed": fail, "warnings": warn, "pass": not fail}


_EXTRA_AUDITS["scene"] = _fs_scene_audit
