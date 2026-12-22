"""
Hair and faces for blender-kit v4.4.

  kit_hair  hair, fur, beards and eyebrows grown from any mesh: real strands for film, chunky locks for cartoon,
            anime and low-poly characters, or flat cards with UVs for games
  kit_face  shapes      build face shape keys (jaw, smile, frown, pucker, brows, blink ...) from a few landmarks,
                        or map the ones a character already has
            expression  key happy, sad, angry, surprised, scared, disgusted, suspicious, neutral
            lip_sync    key mouth shapes from written words, timed to the frames you give (no sound is made)
            blink       natural blinks over a frame range
            list

Both read the subject's real size; the front of a head faces -Y.
"""
import math
import random
from typing import Any, Dict, List, Optional, Tuple

try:
    import bpy
    import bmesh
    from mathutils import Matrix, Vector
    from mathutils.bvhtree import BVHTree as _HfBVH
except ImportError:
    bpy = None
    bmesh = None
    Matrix = None
    Vector = None
    _HfBVH = None

try:
    import numpy as np
except ImportError:
    np = None

try:
    from .modeling_subd import _get_or_create_collection
    from .film_scene import _fs_action_name, _fs_color, _fs_remove
    from .object_pipeline import _op_fcurves
    from .reference_match import _rm_world_arrays
except ImportError:
    from modeling_subd import _get_or_create_collection
    from film_scene import _fs_action_name, _fs_color, _fs_remove
    from object_pipeline import _op_fcurves
    from reference_match import _rm_world_arrays

# style: length (x head height), strands, lift off the skin, droop, clump, curl (x length), curl turns, frizz, thickness
_HF_STYLES = {
    "buzz": (0.035, 9000, 0.9, 0.0, 0.0, 0.0, 0, 0.05, 1.0),
    "short": (0.20, 7000, 0.45, 0.35, 0.45, 0.0, 0, 0.10, 1.0),
    "medium": (0.55, 7000, 0.28, 0.9, 0.55, 0.0, 0, 0.06, 1.0),
    "long": (1.25, 7500, 0.18, 1.5, 0.55, 0.0, 0, 0.03, 1.0),
    "wavy": (0.90, 7000, 0.22, 1.2, 0.6, 0.030, 3, 0.03, 1.0),
    "curly": (0.60, 7000, 0.40, 0.8, 0.8, 0.070, 5, 0.04, 1.0),
    "afro": (0.32, 12000, 1.0, 0.0, 0.25, 0.05, 6, 0.30, 0.9),
    "spiky": (0.34, 6000, 1.0, 0.0, 0.95, 0.0, 0, 0.03, 1.0),
    "swept_back": (0.45, 7000, 0.35, 0.35, 0.5, 0.0, 0, 0.05, 1.0),
    "beard": (0.16, 5000, 0.55, 0.6, 0.45, 0.02, 2, 0.12, 1.1),
    "fur": (0.09, 20000, 0.45, 0.25, 0.35, 0.0, 0, 0.12, 1.0),
    "long_fur": (0.28, 20000, 0.35, 0.8, 0.45, 0.0, 0, 0.12, 1.0),
}


def _hf_region(co, tri, nrm, region: str, lo, hi, ob) -> Tuple[Any, Optional[str]]:
    """Weight per triangle: where hair may grow. Returns (weights, error)."""
    mid = (co[tri[:, 0]] + co[tri[:, 1]] + co[tri[:, 2]]) / 3.0
    size = np.maximum(hi - lo, 1e-9)
    u = (mid - lo) / size  # 0..1 in the bounding box: x left-right, y front-back, z bottom-top
    r = region.lower()
    if r in ("all", "body"):
        return np.ones(len(tri)), None
    if r == "top":
        return (nrm[:, 2] > 0.25).astype(float), None
    if r == "scalp":
        # above the ears at the sides and the back; the hairline sits higher at the front, so the face stays free
        line = np.where(u[:, 1] < 0.42, 0.80 - 0.10 * (u[:, 1] / 0.42), 0.42 + (0.28 * np.clip((0.62 - u[:, 1]) / 0.20, 0, 1)))
        return ((u[:, 2] > line) & (nrm[:, 2] > -0.35)).astype(float), None
    if r in ("beard", "jaw"):
        return ((u[:, 2] > 0.02) & (u[:, 2] < 0.34) & (u[:, 1] < 0.62) & (nrm[:, 2] < 0.75)).astype(float), None
    if r == "upper":
        return (u[:, 2] > 0.5).astype(float), None
    vg = ob.vertex_groups.get(region)
    if vg is None or len(co) != len(ob.data.vertices):
        return None, (f"region '{region}' is not scalp, beard, top, upper, all or a vertex group of {ob.name}"
                      + ("" if vg is None else " (the group cannot be read through its modifiers: apply them first)"))
    w = np.zeros(len(co))
    for v in ob.data.vertices:
        for g in v.groups:
            if g.group == vg.index:
                w[v.index] = g.weight
    return w[tri].mean(axis=1), None


def _hf_grow(co, tri, weight, count: int, length: float, points: int, style, comb, bvh, size: float, seed: int, length_var: float):
    """Strand points (count, points, 3): grow from the skin, bend with comb and gravity, clump, curl, stay outside."""
    lift, droop, clump, curl, turns, frizz = style[2:8]
    a, b, c = co[tri[:, 0]], co[tri[:, 1]], co[tri[:, 2]]
    cr = np.cross(b - a, c - a)
    area2 = np.linalg.norm(cr, axis=1)
    n = cr / np.maximum(area2, 1e-12)[:, None]
    p = area2 * weight
    if p.sum() <= 0:
        return None, None
    rng = np.random.default_rng(int(seed))
    f = np.searchsorted(np.cumsum(p) / p.sum(), rng.random(count), side="right").clip(0, len(p) - 1)
    r1, r2 = np.sqrt(rng.random(count)), rng.random(count)
    root = a[f] * (1 - r1)[:, None] + b[f] * (r1 * (1 - r2))[:, None] + c[f] * (r1 * r2)[:, None]
    nor = n[f]
    # smooth the root normals of a low-poly head with the direction from its middle
    mid = (co.min(axis=0) + co.max(axis=0)) / 2
    out = root - mid
    out /= np.maximum(np.linalg.norm(out, axis=1), 1e-9)[:, None]
    nor = nor * 0.6 + out * 0.4
    nor /= np.maximum(np.linalg.norm(nor, axis=1), 1e-9)[:, None]
    if isinstance(comb, str):  # "part": away from a parting in the middle and to the back, so the face stays free
        way = np.stack([np.where(root[:, 0] >= mid[0], 1.0, -1.0), np.full(count, 0.45), np.full(count, -0.35)], axis=1)
    else:
        way = np.repeat(np.asarray(comb, dtype=float)[None, :], count, axis=0)
    way /= np.maximum(np.linalg.norm(way, axis=1), 1e-9)[:, None]
    tang = way - nor * (nor * way).sum(axis=1)[:, None]
    tl = np.linalg.norm(tang, axis=1)
    tang = np.where(tl[:, None] > 1e-6, tang / np.maximum(tl, 1e-6)[:, None], 0.0)
    ln = length * rng.uniform(1.0 - length_var, 1.0, count)
    step = ln / (points - 1)
    P = np.zeros((count, points, 3))
    P[:, 0] = root
    d = nor * lift + tang * (1.0 - lift * 0.6)
    d /= np.maximum(np.linalg.norm(d, axis=1), 1e-9)[:, None]
    skin = 0.004 * size
    down = np.array([0.0, 0.0, -1.0])
    for i in range(1, points):
        t = i / (points - 1)
        # weight takes over early, so long hair hangs instead of standing off like a tent
        d = d + down * droop * (0.18 + 0.62 * t) + rng.normal(0, 1, (count, 3)) * frizz * 0.5
        d /= np.maximum(np.linalg.norm(d, axis=1), 1e-9)[:, None]
        q = P[:, i - 1] + d * step[:, None]
        for k in range(count):  # push out of the head, so long hair lies on it instead of passing through
            near = bvh.find_nearest(Vector(q[k]))
            if near[0] is None:
                continue
            nn = Vector(near[1])
            gap = (Vector(q[k]) - near[0]).dot(nn)
            want = skin * (1.0 + 2.0 * t)
            if gap < want and near[3] < 0.6 * size:
                v = near[0] + nn * want
                q[k] = (v.x, v.y, v.z)
        nd = q - P[:, i - 1]
        nl = np.maximum(np.linalg.norm(nd, axis=1), 1e-9)
        q = P[:, i - 1] + nd / nl[:, None] * step[:, None]
        d = nd / nl[:, None]
        P[:, i] = q
    groups = None
    if clump > 0:
        g = max(8, count // 45)
        lead = rng.choice(count, size=min(g, count), replace=False)
        d2 = ((root[:, None, :] - root[lead][None, :, :]) ** 2).sum(axis=2) if count * len(lead) < 6_000_000 else None
        if d2 is None:
            groups = np.concatenate([((root[s: s + 2000, None, :] - root[lead][None]) ** 2).sum(axis=2).argmin(axis=1) for s in range(0, count, 2000)])
        else:
            groups = d2.argmin(axis=1)
        T = (np.arange(points) / (points - 1)) ** 1.4 * clump
        P = P * (1 - T)[None, :, None] + (P[lead[groups]] + (root - root[lead[groups]])[:, None, :] * (1 - 0.75 * T)[None, :, None]) * T[None, :, None]
    if curl > 0 and turns:
        phase = (rng.uniform(0, 2 * math.pi, int(groups.max()) + 1)[groups] if groups is not None else rng.uniform(0, 2 * math.pi, count))
        ax = P[:, -1] - P[:, 0]
        ax /= np.maximum(np.linalg.norm(ax, axis=1), 1e-9)[:, None]
        ref = np.where(np.abs(ax[:, 2:3]) < 0.9, np.array([[0.0, 0.0, 1.0]]), np.array([[1.0, 0.0, 0.0]]))
        e1 = np.cross(ax, ref)
        e1 /= np.maximum(np.linalg.norm(e1, axis=1), 1e-9)[:, None]
        e2 = np.cross(ax, e1)
        t = np.arange(points) / (points - 1)
        ang = 2 * math.pi * turns * t[None, :] + phase[:, None]
        amp = curl * ln[:, None] * np.minimum(1.0, t * 4)[None, :]
        P = P + e1[:, None, :] * (np.cos(ang) * amp)[..., None] + e2[:, None, :] * (np.sin(ang) * amp)[..., None]
        P[:, 0] = root
    if groups is not None or curl > 0:  # clumps and curls can dip back into the head
        for i in range(1, points):
            for k in range(count):
                q = Vector(P[k, i])
                near = bvh.find_nearest(q)
                if near[0] is not None and near[3] < 0.6 * size and (q - near[0]).dot(near[1]) < skin:
                    v = near[0] + near[1] * skin
                    P[k, i] = (v.x, v.y, v.z)
    return P, nor


def _hf_material(name: str, color, tip, strands: bool):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    try:
        mat.use_nodes = True
    except (AttributeError, TypeError):
        pass
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (-260, 0)
    bsdf.inputs["Roughness"].default_value = 0.42 if strands else 0.55
    base = _fs_color(color, (0.045, 0.022, 0.012))
    end = _fs_color(tip, tuple(min(1.0, c * 1.7 + 0.01) for c in base))
    nt.links.new(bsdf.outputs[0], out.inputs[0])
    mat.diffuse_color = (*base, 1.0)
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.location = (-560, 0)
    ramp.color_ramp.elements[0].color = (*base, 1.0)
    ramp.color_ramp.elements[1].color = (*end, 1.0)
    if strands:
        info = nt.nodes.new("ShaderNodeHairInfo")
        info.location = (-780, 0)
        nt.links.new(info.outputs["Intercept"], ramp.inputs[0])
    else:
        uv = nt.nodes.new("ShaderNodeUVMap")
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(uv.outputs[0], sep.inputs[0])
        nt.links.new(sep.outputs[1], ramp.inputs[0])
    nt.links.new(ramp.outputs[0], bsdf.inputs["Base Color"])
    return mat


def _hf_locks(name: str, P, width: float, sides: int, flat: float, nor):
    """Mesh locks or cards along the strands: thick in the first half, closing to a point (cards: flat with UVs)."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    n = P.shape[1]
    for s in range(P.shape[0]):
        pts = [Vector(q) for q in P[s]]
        side0 = Vector(nor[s]).cross(pts[1] - pts[0])
        side0 = side0.normalized() if side0.length > 1e-9 else Vector((1, 0, 0))
        rings = []
        for i, p in enumerate(pts):
            t = i / (n - 1)
            tan = (pts[min(n - 1, i + 1)] - pts[max(0, i - 1)]).normalized()
            side = (side0 - tan * side0.dot(tan))
            side = side.normalized() if side.length > 1e-9 else side0
            up = tan.cross(side)
            w = width * (0.72 + 0.28 * math.sin(math.pi * min(1.0, t * 1.6))) * (1.0 - t ** 2.6) if sides > 2 else width * (1.0 - 0.55 * t ** 3)
            if sides == 2:
                rings.append([bm.verts.new(p - side * w), bm.verts.new(p + side * w)])
            elif i == n - 1:
                rings.append([bm.verts.new(p)])
            else:
                rings.append([bm.verts.new(p + side * (math.cos(2 * math.pi * k / sides) * w) + up * (math.sin(2 * math.pi * k / sides) * w * flat)) for k in range(sides)])
        for i, (r0, r1) in enumerate(zip(rings[:-1], rings[1:])):
            v0, v1 = i / (n - 1), (i + 1) / (n - 1)
            if sides == 2:
                f = bm.faces.new((r0[0], r0[1], r1[1], r1[0]))
                for l, c in zip(f.loops, ((0, v0), (1, v0), (1, v1), (0, v1))):
                    l[uv].uv = c
                continue
            for k in range(sides):
                k1 = (k + 1) % sides
                if len(r1) == 1:
                    f = bm.faces.new((r0[k], r0[k1], r1[0]))
                    uvs = ((k / sides, v0), ((k + 1) / sides, v0), ((k + 0.5) / sides, v1))
                else:
                    f = bm.faces.new((r0[k], r0[k1], r1[k1], r1[k]))
                    uvs = ((k / sides, v0), ((k + 1) / sides, v0), ((k + 1) / sides, v1), (k / sides, v1))
                for l, c in zip(f.loops, uvs):
                    l[uv].uv = c
        if sides > 2:
            bm.faces.new(rings[0][::-1])
    if sides > 2:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    return me


def kit_hair(
    surface: str,
    style: str = "short",
    region: str = "scalp",
    output: str = "strands",
    name: Optional[str] = None,
    length: Optional[float] = None,
    count: Optional[int] = None,
    comb: Optional[List[float]] = None,
    color: Optional[str] = None,
    tip_color: Optional[str] = None,
    clump: Optional[float] = None,
    curl: Optional[float] = None,
    droop: Optional[float] = None,
    frizz: Optional[float] = None,
    thickness: float = 1.0,
    length_variation: float = 0.35,
    points: int = 8,
    follow: bool = True,
    seed: int = 0,
) -> Dict[str, Any]:
    """Grow hair or fur from a mesh.

    style: buzz, short, medium, long, wavy, curly, afro, spiky, swept_back, beard, fur, long_fur. region: scalp,
    beard, top, upper, all or a vertex group (paint one for an exact hairline). output "strands" makes real hair
    curves for renders, "locks" solid pointed locks for cartoon, anime and low-poly looks, "cards" flat strips
    with UVs for a hair texture in games. length is metres; without it the head's size decides. comb is the
    direction the hair is brushed. points = points per strand (more for tight curls). follow parents the hair to the armature's head bone, or to the mesh."""
    if bpy is None or np is None:
        return {"error": "hair_groom needs Blender's Python with numpy"}
    ob = bpy.data.objects.get(surface)
    if ob is None or ob.type != "MESH":
        return {"error": f"surface mesh '{surface}' not found"}
    style = str(style or "short").lower()
    if style not in _HF_STYLES:
        return {"error": f"unknown style '{style}'", "styles": list(_HF_STYLES)}
    output = str(output or "strands").lower()
    if output not in ("strands", "locks", "cards"):
        return {"error": "output must be strands, locks or cards"}
    st = list(_HF_STYLES[style])
    for i, v in ((3, droop), (4, clump), (5, curl), (7, frizz)):
        if v is not None:
            st[i] = float(v)
    if curl and not st[6]:
        st[6] = 4
    if style in ("fur", "long_fur") and region == "scalp":
        region = "all"
    if style == "beard" and region == "scalp":
        region = "beard"
    bpy.context.view_layer.update()
    co, tri = _rm_world_arrays([ob])
    if len(tri) == 0:
        return {"error": "the surface has no faces"}
    lo, hi = co.min(axis=0), co.max(axis=0)
    size = float(hi[2] - lo[2]) if style not in ("fur", "long_fur") else float((hi - lo).max())
    a, b, c = co[tri[:, 0]], co[tri[:, 1]], co[tri[:, 2]]
    cr = np.cross(b - a, c - a)
    nrm = cr / np.maximum(np.linalg.norm(cr, axis=1), 1e-12)[:, None]
    weight, err = _hf_region(co, tri, nrm, region, lo, hi, ob)
    if err:
        return {"error": err}
    if weight.sum() <= 0:
        return {"error": f"region '{region}' holds no faces: choose another region or a vertex group"}
    ln = float(length) if length else st[0] * size
    n_pts = max(3, min(24, int(points)))
    if st[6]:
        n_pts = max(n_pts, int(st[6] * 4) + 2)
    if output == "strands":
        k = int(count) if count else st[1]
        k = max(10, min(60000, k))
    else:
        k = int(count) if count else {"fur": 400, "long_fur": 350, "beard": 60, "buzz": 120, "short": 130}.get(style, 90)
        k = max(3, min(3000, k))
    way = comb if comb is not None else {"swept_back": [0, 1, 0.25], "spiky": [0, 0, 0.3], "afro": [0, 0, 0], "beard": [0, -0.2, -1], "fur": [0, 1, -0.4],
                                         "long_fur": [0, 1, -0.6]}.get(style, "part")
    bvh = _HfBVH.FromPolygons(co.tolist(), tri.tolist(), all_triangles=True)
    if output != "strands":
        st[4], st[7] = 0.0, st[7] * 0.4  # one lock is one clump
    P, nor = _hf_grow(co, tri, weight, k, ln, n_pts, st, way, bvh, size, seed, float(length_variation))
    if P is None:
        return {"error": "no place to grow hair in this region"}
    short = surface.removeprefix("SM_").removeprefix("SK_")
    name = name or f"HAIR_{short}_{style}"
    old = bpy.data.objects.get(name)
    if old:
        _fs_remove(old)
    col = (ob.users_collection[0] if ob.users_collection else None) or _get_or_create_collection("COL_Hair")
    # a head has 100,000 hairs; fewer strands must each be thicker to cover it
    radius = 0.0011 * size * float(thickness) * st[8] * math.sqrt(st[1] / max(1, k)) if output == "strands" else 0.0
    mat = _hf_material(f"MAT_{name}", color, tip_color, output == "strands")
    report: Dict[str, Any] = {"object": name, "style": style, "region": region, "output": output, "count": k, "length_m": round(ln, 4)}
    if output == "strands":
        hc = bpy.data.hair_curves.new(name)
        hc.add_curves([n_pts] * k)
        hc.attributes["position"].data.foreach_set("vector", P.astype(np.float32).ravel())
        rad = hc.attributes.get("radius") or hc.attributes.new("radius", "FLOAT", "POINT")
        taper = radius * (1.0 - 0.85 * (np.arange(n_pts) / (n_pts - 1)) ** 2)
        rad.data.foreach_set("value", np.tile(taper, k).astype(np.float32))
        hc.surface = ob
        hc.materials.append(mat)
        new = bpy.data.objects.new(name, hc)
        report["points"] = n_pts * k
        try:
            bpy.context.scene.render.hair_type = "STRIP"
        except (AttributeError, TypeError):
            pass
    else:
        width = float(thickness) * min(size * {"fur": 0.018, "long_fur": 0.03, "beard": 0.045, "buzz": 0.03}.get(style, 0.075), 0.24 * ln)
        me = _hf_locks(name, P, width, 2 if output == "cards" else 5, 0.45, nor)
        me.materials.append(mat)
        for p in me.polygons:
            p.use_smooth = True
        new = bpy.data.objects.new(name, me)
        report["tris"] = sum(len(p.vertices) - 2 for p in me.polygons)
        if output == "cards":
            report["next"] = "give MAT_ a strand texture with alpha: UV v runs from root (0) to tip (1)"
    col.objects.link(new)
    if follow:
        arm = next((m.object for m in ob.modifiers if m.type == "ARMATURE" and m.object), None)
        bone = None
        if arm is not None:
            top = Vector(((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, hi[2]))
            named = [b for b in arm.data.bones if "head" in b.name.lower()]
            bone = named[0] if named else min(arm.data.bones, key=lambda b: ((arm.matrix_world @ b.tail_local) - top).length)
        if bone is not None and style not in ("fur", "long_fur"):
            new.parent, new.parent_type, new.parent_bone = arm, "BONE", bone.name
            bpy.context.view_layer.update()
            new.matrix_parent_inverse = (arm.matrix_world @ arm.pose.bones[bone.name].matrix @ Matrix.Translation((0, bone.length, 0))).inverted()
            report["follows"] = f"bone {bone.name}"
        else:
            new.parent = ob
            new.matrix_parent_inverse = ob.matrix_world.inverted()
            report["follows"] = ob.name
    # the claim "it lies on the head" is measured, not assumed
    ends = P[:: max(1, k // 400), 1:].reshape(-1, 3)
    deep = sum(1 for q in ends if (lambda h: h[0] is not None and (Vector(q) - h[0]).dot(h[1]) < -0.01 * size and h[3] < 0.5 * size)(bvh.find_nearest(Vector(q))))
    report["inside_the_mesh_pct"] = round(100.0 * deep / max(1, len(ends)), 1)
    return report


# ---------------------------------------------------------------------------------------------- faces
# the shapes this tool builds, and names other rigs use for the same thing (ARKit, VRM, visemes)
_HF_SHAPES = {
    "jaw_open": ("jawopen", "jaw_open", "mouthopen", "mouth_open", "aa", "a", "viseme_aa", "open"),
    "mouth_wide": ("mouthstretch", "mouth_wide", "i", "ih", "viseme_i", "ee"),
    "mouth_pucker": ("mouthpucker", "mouth_pucker", "u", "ou", "viseme_u", "kiss"),
    "mouth_press": ("mouthclose", "mouthpress", "mouth_press", "viseme_pp", "mbp"),
    "lip_lower_in": ("mouthrolllower", "viseme_ff", "fv", "lip_lower_in"),
    "smile_L": ("mouthsmileleft", "mouthsmile_l", "smile_l"), "smile_R": ("mouthsmileright", "mouthsmile_r", "smile_r"),
    "frown_L": ("mouthfrownleft", "mouthfrown_l", "frown_l"), "frown_R": ("mouthfrownright", "mouthfrown_r", "frown_r"),
    "brow_up_L": ("browouterupleft", "browup_l", "brow_up_l"), "brow_up_R": ("browouterupright", "browup_r", "brow_up_r"),
    "brow_down_L": ("browdownleft", "browdown_l", "brow_down_l"), "brow_down_R": ("browdownright", "browdown_r", "brow_down_r"),
    "brow_sad": ("browinnerup", "brow_sad", "sad"),
    "blink_L": ("eyeblinkleft", "blink_l", "eyeblink_l"), "blink_R": ("eyeblinkright", "blink_r", "eyeblink_r"),
    "eye_wide_L": ("eyewideleft", "eyewide_l", "eye_wide_l"), "eye_wide_R": ("eyewideright", "eyewide_r", "eye_wide_r"),
    "nose_wrinkle": ("nosesneerleft", "nose_wrinkle", "sneer"),
}
_HF_EXPRESSIONS = {
    "neutral": {},
    "happy": {"smile_L": 0.85, "smile_R": 0.85, "brow_up_L": 0.25, "brow_up_R": 0.25, "blink_L": 0.15, "blink_R": 0.15, "jaw_open": 0.12},
    "sad": {"frown_L": 0.7, "frown_R": 0.7, "brow_sad": 0.85, "blink_L": 0.25, "blink_R": 0.25},
    "angry": {"brow_down_L": 0.95, "brow_down_R": 0.95, "frown_L": 0.45, "frown_R": 0.45, "mouth_press": 0.4, "nose_wrinkle": 0.5, "blink_L": 0.1, "blink_R": 0.1},
    "surprised": {"brow_up_L": 1.0, "brow_up_R": 1.0, "eye_wide_L": 0.9, "eye_wide_R": 0.9, "jaw_open": 0.65, "mouth_pucker": 0.25},
    "scared": {"brow_sad": 0.9, "brow_up_L": 0.5, "brow_up_R": 0.5, "eye_wide_L": 1.0, "eye_wide_R": 1.0, "mouth_wide": 0.6, "jaw_open": 0.25},
    "disgusted": {"nose_wrinkle": 1.0, "brow_down_L": 0.5, "brow_down_R": 0.5, "frown_L": 0.6, "frown_R": 0.4, "blink_L": 0.3, "blink_R": 0.3},
    "suspicious": {"brow_down_L": 0.7, "brow_up_R": 0.7, "blink_L": 0.35, "blink_R": 0.2, "mouth_press": 0.5},
}
# mouth shapes for speech: which face shapes make them
_HF_VISEMES = {
    "rest": {}, "AA": {"jaw_open": 0.75}, "E": {"jaw_open": 0.4, "mouth_wide": 0.45}, "I": {"jaw_open": 0.2, "mouth_wide": 0.75},
    "O": {"jaw_open": 0.5, "mouth_pucker": 0.55}, "U": {"jaw_open": 0.2, "mouth_pucker": 0.9}, "MBP": {"mouth_press": 0.8},
    "FV": {"jaw_open": 0.1, "lip_lower_in": 0.85}, "L": {"jaw_open": 0.32, "mouth_wide": 0.15}, "S": {"jaw_open": 0.1, "mouth_wide": 0.35},
}
_HF_LETTERS = {**dict.fromkeys("a", "AA"), **dict.fromkeys("e", "E"), **dict.fromkeys("iy", "I"), **dict.fromkeys("o", "O"), **dict.fromkeys("uw", "U"),
               **dict.fromkeys("mbp", "MBP"), **dict.fromkeys("fv", "FV"), **dict.fromkeys("ltdnr", "L"), **dict.fromkeys("sczjkgxhq", "S")}
_HF_PAIRS = {"oo": "U", "ee": "I", "ou": "O", "ea": "I", "ai": "AA", "au": "AA", "sh": "S", "ch": "S", "th": "L", "ng": "S", "ny": "L", "ph": "FV", "wh": "U", "ck": "S", "ll": "L", "ss": "S"}


def _hf_find_shapes(ob) -> Dict[str, List[str]]:
    """Which of our shapes this mesh already has, under our names or under another rig's."""
    sk = ob.data.shape_keys
    if sk is None:
        return {}
    have = {k.name.lower().replace(" ", "").split(".")[-1]: k.name for k in sk.key_blocks}
    out = {}
    for ours, names in _HF_SHAPES.items():
        hits = [have[n] for n in (ours.lower(),) + names if n in have]
        if hits:
            out[ours] = hits[:1]
    return out


def _hf_speech(text: str) -> List[Tuple[str, float]]:
    """Words -> (mouth shape, relative time). Works for English and Indonesian spelling well enough to read as speech."""
    out: List[Tuple[str, float]] = []
    low = text.lower()
    i = 0
    while i < len(low):
        ch = low[i]
        if ch in ".!?":
            out.append(("rest", 3.5))
        elif ch in ",;:\u2014-":
            out.append(("rest", 1.8))
        elif ch.isspace():
            if out and out[-1][0] != "rest":
                out.append(("rest", 0.25))
        elif low[i: i + 2] in _HF_PAIRS:
            v = _HF_PAIRS[low[i: i + 2]]
            out.append((v, 1.25 if v in ("AA", "E", "I", "O", "U") else 0.7))
            i += 1
        elif ch in _HF_LETTERS:
            v = _HF_LETTERS[ch]
            if ch == "e" and (i + 1 >= len(low) or not low[i + 1].isalpha()) and i > 1 and low[i - 1].isalpha() and any(x in "aiou" for x in low[max(0, i - 4): i]):
                pass  # the silent e of "name"
            else:
                out.append((v, 1.0 if v in ("AA", "E", "I", "O", "U") else 0.6))
        i += 1
    merged: List[Tuple[str, float]] = []
    for v, t in out:
        if merged and merged[-1][0] == v:
            merged[-1] = (v, merged[-1][1] + t * 0.6)
        else:
            merged.append((v, t))
    return merged


def _hf_key(kb, frame: float, value: float) -> None:
    kb.value = max(kb.slider_min, min(kb.slider_max, value))
    kb.keyframe_insert("value", frame=frame)


def _hf_smooth(sk, names, f0: float, f1: float) -> None:
    want = {f'key_blocks["{n}"].value' for n in names}
    for fc in _op_fcurves(sk):
        if fc.data_path in want:
            for kp in fc.keyframe_points:
                if f0 - 1 <= kp.co.x <= f1 + 1:
                    kp.interpolation = "BEZIER"
                    kp.handle_left_type = kp.handle_right_type = "AUTO_CLAMPED"
            fc.update()


def _hf_clear(sk, names, f0: float, f1: float) -> None:
    want = {f'key_blocks["{n}"].value' for n in names}
    for fc in _op_fcurves(sk):
        if fc.data_path in want:
            for kp in reversed([k for k in fc.keyframe_points if f0 - 0.01 <= k.co.x <= f1 + 0.01]):
                fc.keyframe_points.remove(kp, fast=True)
            fc.update()


def _hf_build_shapes(ob, lm: Dict[str, Any], only: Optional[List[str]]) -> Dict[str, Any]:
    """Shape keys from landmarks (world metres): soft pushes around the mouth, brows and eyes."""
    need = [k for k in ("mouth_left", "mouth_right") if k not in lm]
    if need:
        return {"error": f"landmarks missing: {need}. Give mouth_left, mouth_right, and for brows and blinks eye_left, eye_right "
                         "(brow_left, brow_right, chin if they are unusual), as world [x, y, z]; left is the character's left (+X)"}
    me = ob.data
    inv = ob.matrix_world.inverted()
    co = np.empty(len(me.vertices) * 3, dtype=np.float32)
    (me.shape_keys.reference_key.data if me.shape_keys else me.vertices).foreach_get("co", co)
    co = co.reshape(-1, 3).astype(np.float64)
    mw = np.array(ob.matrix_world)
    W = co @ mw[:3, :3].T + mw[:3, 3]
    ml, mr = np.array(lm["mouth_left"], float), np.array(lm["mouth_right"], float)
    if ml[0] < mr[0]:
        ml, mr = mr, ml
    m = (ml + mr) / 2
    half = max(1e-6, np.linalg.norm(ml - mr) / 2)
    eyes = {}
    for side, key in (("L", "eye_left"), ("R", "eye_right")):
        if key in lm:
            eyes[side] = np.array(lm[key], float)
    if len(eyes) == 2 and eyes["L"][0] < eyes["R"][0]:
        eyes["L"], eyes["R"] = eyes["R"], eyes["L"]
    gap = np.linalg.norm(eyes["L"] - eyes["R"]) if len(eyes) == 2 else half * 2.4
    er = float(lm.get("eye_radius", 0.24 * gap))
    chin = np.array(lm["chin"], float) if "chin" in lm else m + np.array([0, 0.1 * half, -1.35 * half])
    drop = max(1e-6, m[2] - chin[2])

    def near(p, rx, ry=None, rz=None):
        ry, rz = ry or rx, rz or rx
        d = (W - p) / np.array([rx, ry, rz])
        return np.exp(-(d ** 2).sum(axis=1) * 1.6)

    front = 1.0 / (1.0 + np.exp((W[:, 1] - (m[1] + 1.6 * half)) / (0.25 * half)))  # only the front of the head moves
    x, z = W[:, 0] - m[0], W[:, 2] - m[2]
    shapes: Dict[str, Any] = {}

    def add(name, disp):
        if (only is None or name in only) and float(np.abs(disp).max()) > 1e-7:
            shapes[name] = disp

    zero = np.zeros_like(W)
    # jaw: everything under the mouth line swings down and a little back, strongest at the middle
    below = 1.0 / (1.0 + np.exp((z + 0.02 * half) / (0.045 * half)))
    wide = np.exp(-(x / (1.45 * half)) ** 4)
    under = np.clip(1.0 - np.maximum(0.0, -(z + drop * 1.15)) / (0.8 * drop), 0, 1)
    jaw = below * wide * under * front
    d = zero.copy()
    d[:, 2], d[:, 1] = -0.62 * half * jaw, 0.10 * half * jaw
    upper = np.exp(-((z - 0.16 * half) / (0.20 * half)) ** 2) * np.exp(-(x / (0.8 * half)) ** 2) * front * (1 - below)
    d[:, 2] += 0.07 * half * upper
    add("jaw_open", d)
    lips = near(m, 1.25 * half, 1.2 * half, 0.42 * half) * front
    d = zero.copy()
    d[:, 0] = np.sign(x) * np.minimum(1.0, np.abs(x) / half) * 0.24 * half * lips
    d[:, 1] = 0.06 * half * lips
    add("mouth_wide", d)
    d = zero.copy()
    d[:, 0], d[:, 1] = -0.42 * x * lips, -0.30 * half * lips * np.exp(-(x / (0.7 * half)) ** 2)
    add("mouth_pucker", d)
    d = zero.copy()
    d[:, 2] = -np.clip(z, -0.3 * half, 0.3 * half) * 0.55 * lips
    d[:, 1] = 0.05 * half * lips
    add("mouth_press", d)
    low = np.exp(-((z + 0.14 * half) / (0.16 * half)) ** 2) * np.exp(-(x / (0.75 * half)) ** 2) * front
    d = zero.copy()
    d[:, 2], d[:, 1] = 0.16 * half * low, 0.12 * half * low
    add("lip_lower_in", d)
    for side, corner, sg in (("L", ml, 1.0), ("R", mr, -1.0)):
        w = near(corner, 0.75 * half, 0.9 * half, 0.6 * half) * front
        d = zero.copy()
        d[:, 0], d[:, 2], d[:, 1] = sg * 0.20 * half * w, 0.30 * half * w, 0.06 * half * w
        cheek = near(corner + np.array([sg * 0.45 * half, 0, 0.75 * half]), 0.6 * half) * front
        d[:, 2] += 0.10 * half * cheek
        add(f"smile_{side}", d)
        d = zero.copy()
        d[:, 0], d[:, 2] = sg * 0.06 * half * w, -0.27 * half * w
        add(f"frown_{side}", d)
    for side, e in eyes.items():
        sg = 1.0 if side == "L" else -1.0
        brow = np.array(lm.get("brow_left" if side == "L" else "brow_right", e + np.array([0, 0, 1.35 * er])), float)
        w = near(brow, 1.5 * er, 2.0 * er, 0.75 * er) * front
        inner = w * np.exp(-np.maximum(0, sg * (W[:, 0] - e[0])) / (0.8 * er))
        d = zero.copy()
        d[:, 2] = 0.42 * er * w
        add(f"brow_up_{side}", d)
        d = zero.copy()
        d[:, 2], d[:, 0] = -0.42 * er * inner, -sg * 0.14 * er * inner
        add(f"brow_down_{side}", d)
        up = near(e, 1.15 * er, 1.6 * er, 1.15 * er) * front
        dx, dz = (W[:, 0] - e[0]) / er, W[:, 2] - e[2]
        # lids: everything around the opening closes onto one line below the middle, where real lids meet; the
        # skin above and below follows less and less
        h = float(lm.get("eye_open", 0.75 * er))
        line = -0.45 * h * (1.0 - np.clip((dx / 1.25) ** 2, 0, 1))
        reach = np.clip((2.3 * h - np.abs(dz)) / (1.15 * h), 0, 1)
        reach = reach * reach * (3 - 2 * reach) / (1.0 + (dx / 1.55) ** 8) * front
        d = zero.copy()
        d[:, 2] = (line - np.clip(dz, -1.1 * h, 1.1 * h)) * reach
        d[:, 1] = -0.10 * er * reach * np.exp(-(dz / h) ** 2)
        add(f"blink_{side}", d)
        d = zero.copy()
        d[:, 2] = np.where(dz > 0.15 * er, 0.20 * er, 0.0) * up
        add(f"eye_wide_{side}", d)
    if len(eyes) == 2:
        mid = (eyes["L"] + eyes["R"]) / 2 + np.array([0, 0, 1.25 * er])
        w = near(mid, 0.8 * gap / 2 + er, 2 * er, 0.8 * er) * front
        d = zero.copy()
        d[:, 2] = 0.50 * er * w * np.exp(-((W[:, 0] - mid[0]) / (0.55 * gap)) ** 2)
        add("brow_sad", d)
        nose = (eyes["L"] + eyes["R"] + 2 * m) / 4
        w = near(nose, 0.5 * gap, 1.5 * er, 0.8 * er) * front
        d = zero.copy()
        d[:, 2] = 0.16 * er * w
        add("nose_wrinkle", d)
    if ob.data.shape_keys is None:
        ob.shape_key_add(name="Basis", from_mix=False)
    blocks = ob.data.shape_keys.key_blocks
    r_inv = np.array(inv)[:3, :3]
    moved = {}
    for name, disp in shapes.items():
        kb = blocks.get(name) or ob.shape_key_add(name=name, from_mix=False)
        kb.data.foreach_set("co", (co + disp @ r_inv.T).astype(np.float32).ravel())
        kb.value = 0.0
        moved[name] = {"vertices": int((np.linalg.norm(disp, axis=1) > 0.02 * half).sum()), "max_move_m": round(float(np.linalg.norm(disp, axis=1).max()), 5)}
    ob.data.update()
    thin = [k for k, v in moved.items() if v["vertices"] < 6]
    out: Dict[str, Any] = {"object": ob.name, "shapes": moved}
    if thin:
        out["warning"] = f"{thin} move fewer than 6 vertices: the mesh is too coarse there, add loops around the mouth and eyes"
    if len(eyes) < 2:
        out["note"] = "no eye landmarks, so no brow and blink shapes"
    out["next"] = "look(views=['front']) with one shape at 1.0 at a time; smooth or redraw a shape that looks wrong"
    return out


def kit_face(
    action: str = "list",
    obj_name: str = "",
    landmarks: Optional[Dict[str, Any]] = None,
    shapes: Optional[List[str]] = None,
    expression: Optional[str] = None,
    strength: float = 1.0,
    frame: Optional[int] = None,
    frames: Optional[List[int]] = None,
    ease_frames: int = 6,
    text: Optional[str] = None,
    openness: float = 1.0,
    every_s: float = 3.5,
    eye_objects: Optional[List[str]] = None,
    seed: int = 0,
) -> Dict[str, Any]:
    """Face shapes, expressions, speech and blinks on a mesh with shape keys. See the module text."""
    if bpy is None or np is None:
        return {"error": "anim_face needs Blender's Python with numpy"}
    action = str(action or "list").lower()
    if action == "list":  # a word that belongs to one action says by itself what is wanted
        action = "expression" if expression else "lip_sync" if text else "shapes" if landmarks else action
    ob = bpy.data.objects.get(obj_name)
    if ob is None or ob.type != "MESH":
        return {"error": f"mesh '{obj_name}' not found"}
    sc = bpy.context.scene
    if action == "shapes":
        have = _hf_find_shapes(ob)
        if not landmarks:
            if len(have) >= 5:
                return {"object": ob.name, "already_there": have, "missing": [k for k in _HF_SHAPES if k not in have],
                        "next": "use action='expression' or 'lip_sync' with these"}
            return {"error": "no face shapes on this mesh yet: give landmarks (mouth_left, mouth_right, eye_left, eye_right in world metres)"}
        return _hf_build_shapes(ob, landmarks, shapes)
    have = _hf_find_shapes(ob)
    if action == "list":
        return {"object": ob.name, "shapes": have, "missing": [k for k in _HF_SHAPES if k not in have], "expressions": list(_HF_EXPRESSIONS)}
    sk = ob.data.shape_keys
    fps = sc.render.fps / sc.render.fps_base

    def blocks(names_vals: Dict[str, float]) -> Dict[str, float]:
        return {have[k][0]: v for k, v in names_vals.items() if k in have}

    if action == "expression":
        key = str(expression or "").lower()
        if key not in _HF_EXPRESSIONS:
            return {"error": f"unknown expression '{expression}'", "expressions": list(_HF_EXPRESSIONS)}
        if sk is None or not have:
            return {"error": "the mesh has no face shapes: run action='shapes' first"}
        want = blocks(_HF_EXPRESSIONS[key])
        if key != "neutral" and not want:
            return {"error": f"none of the shapes for '{key}' exist on this mesh", "needs": list(_HF_EXPRESSIONS[key])}
        f = int(frame if frame is not None else sc.frame_current)
        # every expression shape gets a key, so the last expression fades out while the new one comes in
        mouth_talk = {have[k][0] for k in ("jaw_open", "mouth_wide", "mouth_pucker", "mouth_press", "lip_lower_in") if k in have}
        used = {have[k][0] for e in _HF_EXPRESSIONS.values() for k in e if k in have} - (mouth_talk - set(want))
        ease = max(1, int(ease_frames))
        for n in used:
            kb = sk.key_blocks[n]
            sc.frame_set(f - ease)
            _hf_key(kb, f - ease, kb.value)
        for n in used:
            _hf_key(sk.key_blocks[n], f, want.get(n, 0.0) * float(strength))
        _hf_smooth(sk, used, f - ease, f)
        _fs_action_name(sk, f"AN_{ob.name}_face")
        sc.frame_set(f)
        return {"object": ob.name, "expression": key, "frame": f, "from_frame": f - ease, "values": {k: round(v * strength, 2) for k, v in want.items()},
                "missing": [k for k in _HF_EXPRESSIONS[key] if k not in have]}

    if action == "blink":
        f0, f1 = (int(frames[0]), int(frames[1])) if frames else (sc.frame_start, sc.frame_end)
        eyes = [bpy.data.objects.get(n) for n in (eye_objects or [])]
        lids = [have[k][0] for k in ("blink_L", "blink_R") if k in have]
        if not lids and not [e for e in eyes if e]:
            return {"error": "no blink shapes: run action='shapes' with eye landmarks, or name separate eye objects in eye_objects"}
        rnd = random.Random(int(seed))
        times, f = [], f0 + rnd.uniform(0.3, 0.8) * every_s * fps
        while f < f1 - 4:
            times.append(int(f))
            f += max(0.9, rnd.gauss(every_s, every_s * 0.35)) * fps
        k = fps / 24.0
        for t in times:
            steps = ((t, 0.0), (t + 2 * k, 1.0), (t + 3 * k, 1.0), (t + 7 * k, 0.0))
            for n in lids:
                rest = sk.key_blocks[n].value if False else 0.0
                for fr, v in steps:
                    _hf_key(sk.key_blocks[n], fr, max(rest, v))
            for e in [e for e in eyes if e]:
                z0 = e.get("kit_open_z", e.scale.z)
                e["kit_open_z"] = z0
                for fr, v in steps:
                    e.scale.z = z0 * (1.0 - 0.93 * v)
                    e.keyframe_insert("scale", index=2, frame=fr)
        if lids:
            _hf_smooth(sk, lids, f0, f1)
            _fs_action_name(sk, f"AN_{ob.name}_face")
        return {"object": ob.name, "blinks": len(times), "frames": times, "lids": lids or [e.name for e in eyes if e]}

    if action != "lip_sync":
        return {"error": "action must be shapes, expression, lip_sync, blink or list"}
    if not text or not str(text).strip():
        return {"error": "lip_sync needs text: the words that are spoken"}
    if "jaw_open" not in have:
        return {"error": "the mesh has no mouth shapes: run action='shapes' first (jaw_open at least)"}
    seq = _hf_speech(str(text))
    while seq and seq[-1][0] == "rest":
        seq.pop()
    if not seq:
        return {"error": "no letters to speak in that text"}
    total = sum(t for _, t in seq)
    f0 = int(frames[0]) if frames else int(frame if frame is not None else sc.frame_current)
    f1 = int(frames[1]) if frames and len(frames) > 1 else int(round(f0 + total * 0.085 * fps))
    if f1 <= f0 + 2:
        return {"error": "frames is too short for this text"}
    per = (f1 - f0) / total
    # sounds closer together than two frames only make the mouth buzz: keep the longer one, but never lose a closed mouth
    events, t = [], 0.0
    for v, dur in seq:
        events.append([f0 + (t + dur / 2) * per, v, dur])
        t += dur
    kept: List[List[Any]] = []
    for e in events:
        if kept and e[0] - kept[-1][0] < 2.0:
            if (e[1] == "MBP" and kept[-1][1] != "MBP") or (e[2] > kept[-1][2] and kept[-1][1] != "MBP"):
                kept[-1] = e
            continue
        kept.append(e)
    names = sorted({have[k][0] for vis in _HF_VISEMES.values() for k in vis if k in have})
    _hf_clear(sk, names, f0 - 3, f1 + 4)
    for n in names:
        _hf_key(sk.key_blocks[n], f0 - 2, 0.0)
        _hf_key(sk.key_blocks[n], f1 + 3, 0.0)
    for fr, v, _ in kept:
        vals = blocks(_HF_VISEMES[v])
        for n in names:
            _hf_key(sk.key_blocks[n], round(fr, 2), vals.get(n, 0.0) * float(openness))
    _hf_smooth(sk, names, f0 - 3, f1 + 4)
    _fs_action_name(sk, f"AN_{ob.name}_face")
    for n in names:
        sk.key_blocks[n].value = 0.0
    return {"object": ob.name, "text": str(text)[:120], "frames": [f0, f1], "seconds": round((f1 - f0) / fps, 2), "mouth_keys": len(kept),
            "shapes_used": names, "missing": [k for k in ("mouth_wide", "mouth_pucker", "mouth_press", "lip_lower_in") if k not in have],
            "note": "timed from the spelling, no sound is made. With a recording: give frames=[first, last] of each sentence"}
