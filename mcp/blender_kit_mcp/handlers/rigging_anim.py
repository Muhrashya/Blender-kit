"""
Skeletons, IK and other bone constraints, skin weights, and movement for chains of bones; bodies: body_motion.py.
"""
import math
from typing import Any, Dict, List, Optional

try:
    import bpy
    from mathutils import Vector
except ImportError:
    bpy = None
    Vector = None

try:
    from .session_store import atomic_context_guard
    from .modeling_subd import _get_or_create_collection
except ImportError:
    from session_store import atomic_context_guard
    from modeling_subd import _get_or_create_collection


# movements of kit_pro_motion; the ones for bodies live in body_motion.py, which puts its functions into _BODY_TOOLS
_PM_TYPES = ("overlapping_wave", "floating_idle", "attack_anticipation", "walk", "run", "sneak", "idle", "jump", "sit", "wave", "poses", "fly")
_BODY_TOOLS: Dict[str, Any] = {}


def _attach_to_armature(ob, arm) -> bool:
    """Parent a skinned mesh to its skeleton, in place. Without it the mesh stays behind and tears when the skeleton
    object itself moves. An empty that held the mesh keeps holding everything: it becomes the skeleton's parent."""
    if ob.parent == arm or arm in _all_parents(ob):
        return False
    bpy.context.view_layer.update()
    world = ob.matrix_world.copy()
    holder = ob.parent
    if holder is not None and holder.type == "EMPTY" and arm.parent is None and arm not in _all_parents(holder):
        place = arm.matrix_world.copy()
        arm.parent = holder
        arm.matrix_parent_inverse = holder.matrix_world.inverted()
        arm.matrix_world = place
        bpy.context.view_layer.update()
    ob.parent = arm
    ob.parent_type = "OBJECT"
    ob.matrix_parent_inverse = arm.matrix_world.inverted()
    ob.matrix_world = world
    return True


def _all_parents(ob) -> List[Any]:
    out = []
    while ob.parent is not None:
        ob = ob.parent
        out.append(ob)
    return out


def _loose_parts(mesh) -> List[Any]:
    """Vertex indices of every separate piece of a mesh."""
    import numpy as np
    n = len(mesh.vertices)
    if not n or n > 300_000:
        return [np.arange(n)]
    root = list(range(n))

    def find(a):
        while root[a] != a:
            root[a] = root[root[a]]
            a = root[a]
        return a

    ends = np.empty(len(mesh.edges) * 2, dtype=np.int64)
    mesh.edges.foreach_get("vertices", ends)
    for a, b in ends.reshape(-1, 2).tolist():
        a, b = find(a), find(b)
        if a != b:
            root[a] = b
    label = np.array([find(i) for i in range(n)])
    order = np.argsort(label, kind="stable")
    cuts = np.nonzero(np.diff(label[order]))[0] + 1
    return np.split(order, cuts)


def _bone_distances(points, h, t):
    """Distance of every point to every bone (head h, tail t)."""
    import numpy as np
    out = np.empty((len(points), len(h)))
    for i in range(len(h)):
        ab = t[i] - h[i]
        k = np.clip(((points - h[i]) @ ab) / max(1e-12, float(ab @ ab)), 0.0, 1.0)
        out[:, i] = np.linalg.norm(points - (h[i] + k[:, None] * ab), axis=1)
    return out


def _rigid_parts(mesh, co, h, t, side, eps: float, size: float, names: List[str]) -> List[Any]:
    """(vertices, bone) of the pieces that sit on one bone: a robot's forearm, a doll's thigh, a helmet, a button.
    A closed piece with one bone inside it is solid and follows that bone; with several of a similar length inside it
    bends (a body, an arm in one piece), unless it has no points in its middle to bend with (a robot's trunk). Pieces beside the bones follow the one most of their surface is next to, judged by points spread
    over the surface, because a plain cylinder has vertices only at its ends. An open piece (a sleeve, a head with a neck)
    must sit on its bone almost completely."""
    import numpy as np
    parts = _loose_parts(mesh)
    if len(parts) > 4000:
        return []
    faces_at = np.zeros(max(1, len(mesh.edges)), dtype=np.int64)
    if len(mesh.loops):
        le = np.empty(len(mesh.loops), dtype=np.int64)
        mesh.loops.foreach_get("edge_index", le)
        faces_at = np.bincount(le, minlength=len(mesh.edges))
    ends = np.empty(len(mesh.edges) * 2, dtype=np.int64)
    mesh.edges.foreach_get("vertices", ends)
    on_rim = np.zeros(len(co), dtype=bool)
    on_rim[ends.reshape(-1, 2)[faces_at[:len(mesh.edges)] == 1].ravel()] = True
    mesh.calc_loop_triangles()
    tri = np.empty(len(mesh.loop_triangles) * 3, dtype=np.int64)
    mesh.loop_triangles.foreach_get("vertices", tri)
    tri = tri.reshape(-1, 3)
    if not len(tri):
        return []
    part_of = np.empty(len(co), dtype=np.int64)
    for i, p in enumerate(parts):
        part_of[p] = i
    a, b, c = co[tri[:, 0]], co[tri[:, 1]], co[tri[:, 2]]
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1)
    rng = np.random.default_rng(3)
    spots, owner = [], []
    tri_part = part_of[tri[:, 0]]
    for i in range(len(parts)):
        mine = np.nonzero(tri_part == i)[0]
        if not len(mine) or area[mine].sum() <= 0:
            continue
        pick = rng.choice(mine, 80, p=area[mine] / area[mine].sum())
        u, v = rng.random(80), rng.random(80)
        flip = u + v > 1
        u[flip], v[flip] = 1 - u[flip], 1 - v[flip]
        spots.append(a[pick] + u[:, None] * (b[pick] - a[pick]) + v[:, None] * (c[pick] - a[pick]))
        owner.append(np.full(80, i))
    P, owner = np.concatenate(spots), np.concatenate(owner)
    d = _bone_distances(P, h, t)
    where = np.where(P[:, 0] > eps, 1, np.where(P[:, 0] < -eps, -1, 0))
    d[np.outer(where, side) == -1] = 1e9
    near = d.argmin(axis=1)
    for _ in range(3):
        mids = np.array([float(np.median(d[near == i, i])) if (near == i).sum() >= 8 else 0.0 for i in range(len(h))])
        known = mids[mids > 0]
        thick = np.maximum(np.where(mids > 0, mids, known.min() if len(known) else 0.03 * size), 0.006 * size)
        near = (d / thick).argmin(axis=1)
    out = []
    steps = np.linspace(0.05, 0.95, 10)[:, None, None]
    along = h[None] + steps * (t - h)[None]  # ten points on every bone
    for i in np.unique(owner):
        votes = np.bincount(near[owner == i], minlength=len(h))
        open_piece = bool(on_rim[parts[i]].any())
        if not open_piece:
            lo, hi = co[parts[i]].min(axis=0), co[parts[i]].max(axis=0)
            pad = 0.04 * float((hi - lo).max())
            share = ((along > lo - pad) & (along < hi + pad)).all(axis=2).mean(axis=0)
            within = [k for k in np.nonzero(share >= 0.6)[0]]
            feet = [k for k in within if "foot" in names[k].lower()]
            within = [k for k in within if not (feet and "toe" in names[k].lower())]  # a shoe follows the foot
            c = int(np.argmax(np.abs(np.sum([t[k] - h[k] for k in within], axis=0)) if within else hi - lo))  # along its bones
            level = (co[parts[i]][:, c] - lo[c]) / max(1e-12, hi[c] - lo[c])
            can_bend = bool(((level > 0.2) & (level < 0.8)).any())  # points in the middle; a plain box has none and would only shear
            if within:
                deep = {k: float(share[k] * np.linalg.norm(t[k] - h[k])) for k in within}
                best = max(deep, key=deep.get)
                if deep[best] >= 0.55 * sum(deep.values()):  # the wrist may lie a little inside the forearm piece
                    out.append((parts[i], int(best)))
                elif not can_bend:
                    mid = (lo + hi) / 2
                    out.append((parts[i], int(min(within, key=lambda k: np.linalg.norm((h[k] + t[k]) / 2 - mid)))))
                continue
            if not can_bend:
                out.append((parts[i], int(votes.argmax())))
                continue
        if votes.max() >= (0.85 if open_piece else 0.55) * votes.sum():
            out.append((parts[i], int(votes.argmax())))
    return out


def _bind_mesh_envelope_kdtree(mesh_obj, arm_obj, max_influences: int = 4, smooth: int = 3) -> Dict[str, Any]:
    """Skin weights from the distance to the bones: near bones win clearly, the left leg never pulls the right one, and
    a little smoothing along the surface gives round joints."""
    import numpy as np
    mesh = mesh_obj.data
    deform_bones = [b for b in arm_obj.data.bones if b.use_deform]
    if not deform_bones:
        deform_bones = list(arm_obj.data.bones)

    arm_mod = next((m for m in mesh_obj.modifiers if m.type == 'ARMATURE'), None)
    if not arm_mod:
        arm_mod = mesh_obj.modifiers.new(name="KIT_ARMATURE", type='ARMATURE')
        while mesh_obj.modifiers.find(arm_mod.name) > 0:  # bend the cage first, smooth it afterwards
            mesh_obj.modifiers.move(mesh_obj.modifiers.find(arm_mod.name), mesh_obj.modifiers.find(arm_mod.name) - 1)
    arm_mod.object = arm_obj

    count = len(mesh.vertices)
    max_inf = max(1, int(max_influences))
    out = {"mesh": mesh_obj.name, "bind_mode": "ENVELOPE_KDTREE", "bones_bound": len(deform_bones), "max_influences": max_inf}
    if not count:
        return out
    m = np.array(arm_obj.matrix_world.inverted() @ mesh_obj.matrix_world)
    co = np.empty(count * 3)
    mesh.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]
    h = np.array([b.head_local[:] for b in deform_bones])
    t = np.array([b.tail_local[:] for b in deform_bones])
    size = max(1e-6, float(np.abs(np.concatenate([h, t])).max()))
    eps = 0.012 * size
    dist = _bone_distances(co, h, t)
    side = np.where((h[:, 0] > eps) & (t[:, 0] > eps), 1, np.where((h[:, 0] < -eps) & (t[:, 0] < -eps), -1, 0))
    vert = np.where(co[:, 0] > eps, 1, np.where(co[:, 0] < -eps, -1, 0))
    other = np.outer(vert, side) == -1
    if not other.all(axis=1).any():
        dist[other] = 1e9
    # a thick trunk reaches farther than a thin leg: measure every distance in the thickness of the part around the bone
    thick = np.full(len(deform_bones), 0.0)
    near = dist.argmin(axis=1)
    for _ in range(3):
        mids = [float(np.median(dist[near == i, i])) if (near == i).sum() >= 8 else 0.0 for i in range(len(deform_bones))]
        known = [v for v in mids if v > 0]
        thick = np.array([v if v > 0 else (min(known) if known else 0.03 * size) for v in mids])
        thick = np.maximum(thick, 0.006 * size)
        near = (dist / thick).argmin(axis=1)
    w = 1.0 / np.maximum(dist / thick, 0.05) ** 4
    w /= w.sum(axis=1, keepdims=True)
    if smooth and len(mesh.edges) and count * len(deform_bones) < 8_000_000:
        e = np.empty(len(mesh.edges) * 2, dtype=np.int64)
        mesh.edges.foreach_get("vertices", e)
        e = e.reshape(-1, 2)
        deg = np.bincount(e.ravel(), minlength=count).astype(np.float64)
        deg[deg == 0] = 1.0
        for _ in range(int(smooth)):
            s = np.zeros_like(w)
            np.add.at(s, e[:, 0], w[e[:, 1]])
            np.add.at(s, e[:, 1], w[e[:, 0]])
            w = 0.5 * w + 0.5 * s / deg[:, None]
        w[other] = 0.0
    if max_inf < w.shape[1]:
        cut = np.partition(w, -max_inf, axis=1)[:, -max_inf][:, None]
        w[w < cut] = 0.0
    w /= np.maximum(w.sum(axis=1, keepdims=True), 1e-12)
    w[w < 0.01] = 0.0
    w /= np.maximum(w.sum(axis=1, keepdims=True), 1e-12)
    stiff = _rigid_parts(mesh, co, h, t, side, eps, size, [b.name for b in deform_bones])
    for verts, bone in stiff:
        w[verts] = 0.0
        w[verts, bone] = 1.0
    if stiff:
        out["stiff_parts"] = {deform_bones[b].name: sum(1 for _, x in stiff if x == b) for b in sorted({b for _, b in stiff})}
    for i, b in enumerate(deform_bones):
        vg = mesh_obj.vertex_groups.get(b.name)
        if vg:
            mesh_obj.vertex_groups.remove(vg)
        vg = mesh_obj.vertex_groups.new(name=b.name)
        for v in np.nonzero(w[:, i])[0]:
            vg.add([int(v)], float(w[v, i]), 'REPLACE')
    return out


def kit_rig_build_armature(
    armature_name: str,
    collection_name: Optional[str] = None,
    bones: Optional[List[Dict[str, Any]]] = None,
    constraints: Optional[List[Dict[str, Any]]] = None,
    bind_meshes: Optional[List[Any]] = None,
    preset: Optional[str] = None,
) -> Dict[str, Any]:
    """Make a skeleton and bind meshes to it. preset humanoid | quadruped measures the meshes of bind_meshes (front to
    -Y, legs apart) and places the bones by itself; bones given as well replace the measured ones with the same name."""
    bones = bones or []
    constraints = constraints or []
    bind_meshes = bind_meshes or []
    fitted: Dict[str, Any] = {}
    names = [b["mesh_name"] if isinstance(b, dict) else str(b) for b in bind_meshes]
    lost = [n for n in names if n not in bpy.data.objects or bpy.data.objects[n].type != 'MESH']
    if lost:
        return {"error": f"meshes to bind not found: {lost}"}
    if preset:
        fit = _BODY_TOOLS.get("fit_" + str(preset).lower())
        if fit is None:
            return {"error": f"unknown preset '{preset}'", "presets": sorted(k[4:] for k in _BODY_TOOLS if k.startswith("fit_"))}
        if not names:
            return {"error": "preset needs bind_meshes: the meshes of the figure, to measure them"}
        old = bpy.data.objects.get(armature_name)
        if old is not None and old.type == 'ARMATURE':  # measured anew: the old skeleton goes
            bpy.data.objects.remove(old, do_unlink=True)
        fitted = fit([bpy.data.objects[n] for n in names])
        if "error" in fitted:
            return fitted
        own = {b["name"]: b for b in bones}
        bones = [{**b, **own.pop(b["name"], {})} for b in fitted["bones"]] + list(own.values())

    arm_obj = bpy.data.objects.get(armature_name)
    if not arm_obj or arm_obj.type != 'ARMATURE':
        arm_data = bpy.data.armatures.new(armature_name)
        arm_obj = bpy.data.objects.new(armature_name, arm_data)
        col = _get_or_create_collection(collection_name)
        col.objects.link(arm_obj)
    else:
        arm_data = arm_obj.data

    # 1. Batch EditBone creation inside atomic_context_guard
    if bones:
        with atomic_context_guard(arm_obj, mode="EDIT"):
            ebones = arm_data.edit_bones
            created_eb = {}
            for bspec in bones:
                bname = bspec["name"]
                eb = ebones.get(bname) or ebones.new(bname)
                eb.head = Vector(bspec.get("head", (0.0, 0.0, 0.0)))
                eb.tail = Vector(bspec.get("tail", (0.0, 0.0, 0.5)))
                eb.roll = math.radians(float(bspec.get("roll_deg", 0.0)))
                eb.use_deform = bool(bspec.get("use_deform", True))
                if "bbone_segments" in bspec:
                    eb.bbone_segments = max(1, int(bspec["bbone_segments"]))
                created_eb[bname] = eb

            for bspec in bones:
                parent_name = bspec.get("parent")
                if parent_name and parent_name in created_eb:
                    eb = created_eb[bspec["name"]]
                    eb.parent = created_eb[parent_name]
                    eb.use_connect = bool(bspec.get("use_connect", False))

    # 2. Attach PoseBone constraints in OBJECT mode
    bpy.context.view_layer.update()
    constraints_added = 0
    for cspec in constraints:
        bname = cspec.get("bone")
        pb = arm_obj.pose.bones.get(bname)
        if not pb:
            continue
        ctype = cspec.get("type", "IK").upper()
        con = pb.constraints.new(type=ctype)
        target_name = cspec.get("target_obj", armature_name)
        target_obj = bpy.data.objects.get(target_name) if target_name else arm_obj
        if hasattr(con, "target") and target_obj:
            con.target = target_obj
        if hasattr(con, "subtarget") and cspec.get("subtarget"):
            con.subtarget = str(cspec["subtarget"])
        if hasattr(con, "chain_count") and "chain_count" in cspec:
            con.chain_count = int(cspec["chain_count"])
        if hasattr(con, "pole_target") and cspec.get("pole_target"):
            con.pole_target = bpy.data.objects.get(cspec["pole_target"]) or arm_obj
        if hasattr(con, "pole_subtarget") and cspec.get("pole_subtarget"):
            con.pole_subtarget = str(cspec["pole_subtarget"])
        if hasattr(con, "pole_angle") and "pole_angle_deg" in cspec:
            con.pole_angle = math.radians(float(cspec["pole_angle_deg"]))
        if "influence" in cspec:
            con.influence = float(cspec["influence"])
        for sk, sv in (cspec.get("settings") or {}).items():
            if hasattr(con, sk):
                setattr(con, sk, sv)
        constraints_added += 1

    # 3. Bind meshes (Phase 2 Assembly or single-call rig)
    bound_results = []
    for bmesh_spec in bind_meshes:
        mname = bmesh_spec["mesh_name"] if isinstance(bmesh_spec, dict) else str(bmesh_spec)
        bmode = bmesh_spec.get("bind_mode", "ENVELOPE_KDTREE") if isinstance(bmesh_spec, dict) else "ENVELOPE_KDTREE"
        max_inf = int(bmesh_spec.get("max_influences", 4)) if isinstance(bmesh_spec, dict) else 4
        mobj = bpy.data.objects.get(mname)
        if not mobj or mobj.type != 'MESH':
            continue

        if bmode == "RIGID_BONE":
            bone_target = (bmesh_spec.get("bone") if isinstance(bmesh_spec, dict) else None) or (arm_data.bones[0].name if arm_data.bones else "Root")
            vg = mobj.vertex_groups.get(bone_target) or mobj.vertex_groups.new(name=bone_target)
            vg.add(list(range(len(mobj.data.vertices))), 1.0, 'REPLACE')
            arm_mod = next((m for m in mobj.modifiers if m.type == 'ARMATURE'), None) or mobj.modifiers.new(name="KIT_ARMATURE", type='ARMATURE')
            arm_mod.object = arm_obj
            bound_results.append({"mesh": mobj.name, "bind_mode": "RIGID_BONE", "bone": bone_target})
        elif bmode == "AUTO_HEAT":
            try:
                with atomic_context_guard(arm_obj, mode="OBJECT", extra_selected=[mobj]):
                    bpy.ops.object.parent_set(type='ARMATURE_AUTO')
                bound_results.append({"mesh": mobj.name, "bind_mode": "AUTO_HEAT"})
            except Exception:
                bound_results.append(_bind_mesh_envelope_kdtree(mobj, arm_obj, max_influences=max_inf))
        else:
            bound_results.append(_bind_mesh_envelope_kdtree(mobj, arm_obj, max_influences=max_inf))
        _attach_to_armature(mobj, arm_obj)

    out = {
        "armature": arm_obj.name,
        "total_bones": len(arm_data.bones),
        "constraints_added": constraints_added,
        "bound_meshes": bound_results,
    }
    if fitted:
        arm_obj["kit_ground"] = float(min(min(b["head"][2], b["tail"][2]) for b in bones if b["name"] == "root"))
        out.update({"preset": preset, "measured": fitted["measured"], "assumed": fitted["assumed"],
                    "next": "look(shading='xray') from front and side: are the joints in the middle of the limbs? Move single bones with bones=[...]"})
    return out


def _iter_action_fcurves(act):
    if hasattr(act, "fcurves"):
        for fc in act.fcurves:
            yield fc
        return
    for layer in getattr(act, "layers", []):
        for strip in getattr(layer, "strips", []):
            for cb in getattr(strip, "channelbags", []):
                for fc in getattr(cb, "fcurves", []):
                    yield fc


def kit_pro_motion(
    armature_name: str,
    clip_name: Optional[str] = None,
    motion_type: str = "overlapping_wave",
    frame_start: int = 1,
    frame_end: Optional[int] = None,
    amplitude_deg: float = 12.0,
    phase_step_rad: float = 0.65,
    set_scene_range: bool = False,
    style: str = "normal",
    to: Optional[List[float]] = None,
    start: Optional[List[float]] = None,
    poses: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Movement for a skeleton. Bodies with legs: walk, run, sneak (style; to = walk there), idle, jump, sit, wave, poses
    (poses=[{"frame": 1}, {"frame": 24, "hand_R": "SM_Cup", "look_at": "SM_Cup", "lean": 15}]). Wing bones: fly. Chains of bones (tail,
    snake, cape) and floating things: overlapping_wave, floating_idle, attack_anticipation (amplitude, phase step)."""
    arm = bpy.data.objects.get(armature_name)
    if not arm or arm.type != 'ARMATURE':
        return {"error": f"Armature '{armature_name}' not found"}
    motion_type = str(motion_type or "overlapping_wave").strip().lower()
    if motion_type not in _PM_TYPES:  # an unknown word once became a snake wave through every bone of a person
        return {"error": f"unknown motion_type '{motion_type}'", "motion_types": list(_PM_TYPES)}
    clip_name = clip_name or {"overlapping_wave": "idle_loop", "floating_idle": "idle_loop", "attack_anticipation": "Attack"}.get(
        motion_type, motion_type.title() + ("_loop" if motion_type in ("walk", "run", "sneak", "idle", "fly") and to is None else ""))
    if motion_type in _PM_TYPES[3:]:
        run = _BODY_TOOLS.get("motion")
        if run is None:
            return {"error": "the body module is not loaded"}
        name = clip_name if clip_name.startswith("AN_") else f"AN_{arm.name}_{clip_name}"
        if motion_type == "fly":
            run = lambda a, _m, nm, f0, f1, style="normal", **_k: _BODY_TOOLS["fly"](a, nm, f0, f1, style)
        out = run(arm, motion_type, name, int(frame_start), frame_end, style=str(style or "normal").lower(), to=to, start=start, poses=poses)
        if "frames" in out and set_scene_range:
            bpy.context.scene.frame_start, bpy.context.scene.frame_end = out["frames"]
        return out
    frame_end = 48 if frame_end is None else frame_end

    if set_scene_range:
        bpy.context.scene.frame_start = int(frame_start)
        bpy.context.scene.frame_end = int(frame_end)

    if not arm.animation_data:
        arm.animation_data_create()

    act_name = clip_name if clip_name.startswith("AN_") else f"AN_{arm.name}_{clip_name}"
    act = bpy.data.actions.get(act_name) or bpy.data.actions.new(name=act_name)
    act.use_fake_user = True
    arm.animation_data.action = act

    pbones = list(arm.pose.bones)
    duration = max(1, int(frame_end) - int(frame_start))

    if motion_type == "attack_anticipation":
        phases = [
            (0.00, 0.00),
            (0.25, -0.45),
            (0.55, 1.25),
            (0.80, -0.12),
            (1.00, 0.00),
        ]
        for ratio, mult in phases:
            f = int(round(frame_start + duration * ratio))
            for bi, pb in enumerate(pbones):
                pb.rotation_mode = 'XYZ'
                w = min(1.3, 0.4 + 0.15 * bi)
                ang_x = math.radians(amplitude_deg * mult * w)
                pb.rotation_euler = (ang_x, 0.0, 0.0)
                pb.keyframe_insert(data_path="rotation_euler", frame=f)
    else:
        num_steps = 8
        for step in range(num_steps + 1):
            f = int(round(frame_start + (duration * step / num_steps)))
            phase_base = 2.0 * math.pi * (step / num_steps)
            for bi, pb in enumerate(pbones):
                pb.rotation_mode = 'XYZ'
                weight_along_chain = min(1.4, 0.35 + 0.12 * bi)
                ang_z = math.radians(amplitude_deg * weight_along_chain) * math.sin(phase_base - bi * phase_step_rad)
                ang_x = math.radians(amplitude_deg * 0.45 * weight_along_chain) * math.cos(phase_base - bi * phase_step_rad)
                if motion_type == "floating_idle" and bi == 0:
                    pb.location = (0.0, 0.0, 0.06 * math.sin(phase_base))
                    pb.keyframe_insert(data_path="location", frame=f)
                pb.rotation_euler = (ang_x, 0.0, ang_z)
                pb.keyframe_insert(data_path="rotation_euler", frame=f)

    fcurves = list(_iter_action_fcurves(act))
    for fc in fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = 'BEZIER'
            kp.handle_left_type = 'AUTO_CLAMPED'
            kp.handle_right_type = 'AUTO_CLAMPED'

    loop_closed = all(abs(fc.evaluate(frame_start) - fc.evaluate(frame_end)) <= 1e-3 for fc in fcurves) if fcurves else False

    out = {
        "armature": arm.name,
        "action": act.name,
        "motion_type": motion_type,
        "bones_keyed": len(pbones),
        "fcurves": len(fcurves),
        "frames": [frame_start, frame_end],
        "loop_closed": loop_closed,
    }
    if sum(1 for b in arm.data.bones if any(w in b.name.lower() for w in ("thigh", "upleg", "upperleg"))) >= 2:
        out["warning"] = "this skeleton has legs and the wave goes through every bone: for a body use walk, run, idle, jump, sit, wave or poses"
    return out


anim_pro_motion = kit_pro_motion
