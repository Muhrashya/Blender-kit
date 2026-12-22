"""
Context-free BMesh, Subdivision Surface, Holding Loops, Edge Creases, Modifiers,
Curves, and Transform/Assembly handlers for blender-kit v3.0.
"""
import math
from typing import Any, Dict, List, Optional, Tuple

try:
    import bpy
    import bmesh
    from mathutils import Vector, Matrix, Euler
except ImportError:
    bpy = None
    bmesh = None
    Vector = Matrix = Euler = None

try:
    from .session_store import TARGET_MODES, unknown_word
except ImportError:
    from session_store import TARGET_MODES, unknown_word

_SHAPES = ("box", "cylinder", "cone", "pyramid", "sphere", "icosphere", "capsule", "torus", "blade_foil", "arch",
           "crystal_shard", "starburst_glint", "fang", "spike", "figure")
_BM_OPS = {"bevel": "EDGES", "extrude": "FACES", "inset": "FACES", "subdivide_edges": "EDGES", "bisect": None,
           "taper_twist": None, "spin_lathe": None, "symmetrize": None}  # what the selector picks
_FACE_SELECTORS = ("all", "top", "bottom", "front", "back", "left", "right")
_EDGE_SELECTORS = ("all", "sharp", "boundary", "top", "bottom", "vertical", "horizontal")
_SUBD_ACTIONS = ("add_holding_loops", "set_crease", "set_bevel_weight", "bridge_loops", "grid_fill", "setup_subsurf")
_ORIGINS = ("BOTTOM_CENTER", "GEOMETRY_CENTER", "WORLD_ORIGIN")


def _world_box(obj) -> Dict[str, Any]:
    """Lowest and highest corner of an object in the world, modifiers included."""
    bpy.context.view_layer.update()
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    pts = [ev.matrix_world @ Vector(c) for c in ev.bound_box]
    return {"min": [round(min(p[i] for p in pts), 4) for i in range(3)], "max": [round(max(p[i] for p in pts), 4) for i in range(3)]}


def _get_or_create_collection(collection_name: Optional[str] = None):
    if bpy is None:
        return None
    if collection_name:
        col = bpy.data.collections.get(collection_name)
        if not col:
            col = bpy.data.collections.new(collection_name)
            bpy.context.scene.collection.children.link(col)
        return col
    return bpy.context.scene.collection


def _select_elements_by_rule(bm, elem_type="FACES", selector="all", indices=None, angle_deg=30.0):
    if elem_type == "FACES":
        bm.faces.ensure_lookup_table()
        if indices:
            return [bm.faces[i] for i in indices if 0 <= i < len(bm.faces)]
        if selector == "all":
            return list(bm.faces)
        dirs = {
            "top": Vector((0, 0, 1)),
            "bottom": Vector((0, 0, -1)),
            "front": Vector((0, -1, 0)),
            "back": Vector((0, 1, 0)),
            "right": Vector((1, 0, 0)),
            "left": Vector((-1, 0, 0)),
        }
        if selector in dirs:
            d = dirs[selector]
            return [f for f in bm.faces if f.normal.dot(d) > 0.65]
        return list(bm.faces)

    elif elem_type == "EDGES":
        bm.edges.ensure_lookup_table()
        heights = [v.co.z for v in bm.verts] or [0.0]
        z_min, z_max = min(heights), max(heights)
        near = max(1e-7, 0.02 * (z_max - z_min))  # a share of the height: 5 cm once covered a whole mug
        if indices:
            return [bm.edges[i] for i in indices if 0 <= i < len(bm.edges)]
        if selector == "all":
            return list(bm.edges)
        if selector == "sharp":
            rad = math.radians(float(angle_deg))
            return [e for e in bm.edges if len(e.link_faces) == 2 and e.calc_face_angle(0.0) >= rad]
        if selector == "boundary":
            return [e for e in bm.edges if e.is_boundary]
        if selector == "top":
            return [e for e in bm.edges if all(abs(v.co.z - z_max) <= near for v in e.verts)]
        if selector == "bottom":
            return [e for e in bm.edges if all(abs(v.co.z - z_min) <= near for v in e.verts)]
        if selector == "vertical":
            return [e for e in bm.edges if abs((e.verts[1].co - e.verts[0].co).normalized().z) > 0.85]
        if selector == "horizontal":
            return [e for e in bm.edges if abs((e.verts[1].co - e.verts[0].co).normalized().z) < 0.15]
        return list(bm.edges)


def _figure_mesh(bm, width: float, depth: float, height: float, segs: int = 12) -> None:
    """A plain standing person, nose to the front (-Y), arms a little away: scale stand-in, storyboard actor, crowd."""
    def limb(a, b, r1, r2, flat=1.0):
        a, b = Vector(a), Vector(b)
        way = b - a
        m = Matrix.Translation((a + b) / 2) @ way.to_track_quat("Z", "Y").to_matrix().to_4x4()
        res = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r1, radius2=r2, depth=way.length, matrix=m)
        if flat != 1.0:
            for v in res["verts"]:
                v.co.y *= flat

    def ball(c, r, tall=1.0):
        bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=max(6, segs // 2), radius=1.0,
                                  matrix=Matrix.Translation(c) @ Matrix.Diagonal((r, r, r * tall, 1.0)))

    for x in (1.0, -1.0):
        foot = bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((x * 0.062, -0.025, 0.018)) @ Matrix.Diagonal((0.055, 0.145, 0.036, 1.0)))
        for v in foot["verts"]:
            v.co.z = max(0.0, v.co.z)
        limb((x * 0.062, 0, 0.02), (x * 0.058, 0, 0.265), 0.028, 0.034)
        ball((x * 0.058, 0, 0.265), 0.039)
        limb((x * 0.058, 0, 0.265), (x * 0.052, 0, 0.50), 0.036, 0.050)
        ball((x * 0.118, 0, 0.805), 0.034)
        limb((x * 0.122, 0, 0.80), (x * 0.140, 0, 0.622), 0.027, 0.023)
        ball((x * 0.140, 0, 0.622), 0.027)
        limb((x * 0.140, 0, 0.622), (x * 0.150, -0.01, 0.46), 0.022, 0.017)
        ball((x * 0.152, -0.012, 0.435), 0.022, 1.5)
    limb((0, 0, 0.46), (0, 0, 0.62), 0.100, 0.080, 0.66)
    limb((0, 0, 0.61), (0, 0, 0.83), 0.080, 0.112, 0.62)
    limb((0, 0, 0.82), (0, 0, 0.89), 0.034, 0.030)
    ball((0, 0, 0.932), 0.053, 1.28)
    limb((0, -0.045, 0.925), (0, -0.073, 0.918), 0.012, 0.003)
    lo = [min(v.co[i] for v in bm.verts) for i in range(3)]
    hi = [max(v.co[i] for v in bm.verts) for i in range(3)]
    for v in bm.verts:
        for i, want in enumerate((width, depth, height)):
            v.co[i] = (v.co[i] - lo[i]) / (hi[i] - lo[i]) * want - (0.0 if i == 2 else want / 2)


def kit_create_primitive(
    name: str,
    shape: str = "box",
    location: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    rotation_deg: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    size: Tuple[float, float, float] = (1.0, 1.0, 1.0),
    segments: int = 12,
    bevel_width: float = 0.0,
    bevel_segments: int = 1,
    origin_at_bottom: bool = True,
    collection_name: Optional[str] = None,
    parent_name: Optional[str] = None,
    bone_name: Optional[str] = None,
    target_mode: str = "game_realtime",
    smooth_shading: Optional[bool] = None,
) -> Dict[str, Any]:
    """A shape of size [width X, depth Y, height Z] metres. location is the point it stands on (origin_at_bottom)
    or its centre, in world space, also with a parent."""
    if shape not in _SHAPES:
        return unknown_word("shape", shape, _SHAPES)
    if target_mode not in TARGET_MODES:
        return unknown_word("target_mode", target_mode, TARGET_MODES)
    if shape == "figure" and not isinstance(size, str) and (isinstance(size, (int, float)) or tuple(size) == (1.0, 1.0, 1.0)):
        tall = float(size) if isinstance(size, (int, float)) else 1.75  # one number = its height, natural build
        size = (0.348 * tall, 0.17 * tall, tall)
    if isinstance(size, (int, float)):
        size = (size, size, size)
    if isinstance(size, str) or len(size) != 3:
        return {"error": f"size must be [width, depth, height] in metres, got {size!r}"}
    if parent_name and bpy.data.objects.get(parent_name) is None:
        return {"error": f"parent '{parent_name}' not found"}
    bm = bmesh.new()
    sx, sy, sz = float(size[0]), float(size[1]), float(size[2])
    segs = max(3, int(segments))

    if shape == "figure":
        _figure_mesh(bm, sx, sy, sz, segs)
    elif shape == "box":
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
    elif shape == "cylinder":
        bmesh.ops.create_cone(
            bm, cap_ends=True, cap_tris=False, segments=segs,
            radius1=sx * 0.5, radius2=sx * 0.5, depth=sz
        )
        if abs(sx - sy) > 1e-4:
            bmesh.ops.scale(bm, vec=(1.0, sy / max(sx, 1e-5), 1.0), verts=bm.verts)
    elif shape in ("cone", "fang", "spike", "pyramid"):
        segs_use = 4 if shape == "pyramid" else segs
        bmesh.ops.create_cone(
            bm, cap_ends=True, cap_tris=True, segments=segs_use,
            radius1=sx * 0.5, radius2=0.0, depth=sz
        )
        if abs(sx - sy) > 1e-4:
            bmesh.ops.scale(bm, vec=(1.0, sy / max(sx, 1e-5), 1.0), verts=bm.verts)
    elif shape == "sphere":
        bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=max(4, segs // 2), radius=0.5)
        bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
    elif shape == "icosphere":
        bmesh.ops.create_icosphere(bm, subdivisions=min(4, max(1, segs // 4)), radius=0.5)
        bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
    elif shape == "capsule":
        bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=max(6, segs // 2 + segs // 2 % 2), radius=sx * 0.5)
        half_cyl = max(0.0, (sz - sx) * 0.5)
        flat = min(1.0, sz / max(sx, 1e-9))
        for v in bm.verts:
            v.co.y *= sy / max(sx, 1e-9)
            v.co.z = v.co.z * flat + (half_cyl if v.co.z > 1e-9 else -half_cyl if v.co.z < -1e-9 else 0.0)
    elif shape == "torus":  # size: outer width, outer depth, thickness of the tube
        tube = sz if sz <= 0.5 * min(sx, sy) else 0.24 * min(sx, sy)
        major_r, minor_r = (sx - tube) * 0.5, tube * 0.5
        minor_segs = max(4, segs // 2)
        rings = []
        for i in range(segs):
            theta = 2.0 * math.pi * i / segs
            ct, st = math.cos(theta), math.sin(theta)
            ring = []
            for j in range(minor_segs):
                phi = 2.0 * math.pi * j / minor_segs
                r = major_r + minor_r * math.cos(phi)
                ring.append(bm.verts.new((r * ct, r * st * sy / max(sx, 1e-9), minor_r * math.sin(phi))))
            rings.append(ring)
        for i in range(segs):
            ni = (i + 1) % segs
            for j in range(minor_segs):
                nj = (j + 1) % minor_segs
                bm.faces.new((rings[i][j], rings[ni][j], rings[ni][nj], rings[i][nj]))
    elif shape == "blade_foil":
        levels = [
            (-sz * 0.5, sx * 0.5, sy * 0.5),
            (sz * 0.15, sx * 0.42, sy * 0.40),
            (sz * 0.38, sx * 0.25, sy * 0.22),
        ]
        rings = []
        for z_val, hw, ht in levels:
            rings.append([
                bm.verts.new((hw, 0.0, z_val)),
                bm.verts.new((0.0, ht, z_val)),
                bm.verts.new((-hw, 0.0, z_val)),
                bm.verts.new((0.0, -ht, z_val)),
            ])
        v_tip = bm.verts.new((0.0, 0.0, sz * 0.5))
        bm.faces.new((rings[0][3], rings[0][2], rings[0][1], rings[0][0]))
        for li in range(len(rings) - 1):
            for k in range(4):
                kn = (k + 1) % 4
                bm.faces.new((rings[li][k], rings[li][kn], rings[li + 1][kn], rings[li + 1][k]))
        for k in range(4):
            kn = (k + 1) % 4
            bm.faces.new((rings[2][k], rings[2][kn], v_tip))
    elif shape == "arch":  # a gate: two legs and a half round, wall 18 percent of the width
        outer_r, inner_r, half_y = sx * 0.5, sx * 0.32, sy * 0.5
        leg = max(0.0, sz - outer_r)
        squash = min(1.0, sz / outer_r)
        path = [(math.cos(math.pi * i / max(6, segs)), math.sin(math.pi * i / max(6, segs))) for i in range(max(6, segs) + 1)]

        def outline(r):
            pts = [(r * c, leg + r * squash * n) for c, n in path]
            return ([(r, 0.0)] + pts + [(-r, 0.0)]) if leg > 1e-9 else pts

        out_pts, in_pts = outline(outer_r), outline(inner_r)
        fo = [bm.verts.new((x, -half_y, z)) for x, z in out_pts]
        fi = [bm.verts.new((x, -half_y, z)) for x, z in in_pts]
        bo = [bm.verts.new((x, half_y, z)) for x, z in out_pts]
        bi = [bm.verts.new((x, half_y, z)) for x, z in in_pts]
        for i in range(len(fo) - 1):
            bm.faces.new((fi[i], fo[i], fo[i + 1], fi[i + 1]))
            bm.faces.new((bo[i], bi[i], bi[i + 1], bo[i + 1]))
            bm.faces.new((fo[i], bo[i], bo[i + 1], fo[i + 1]))
            bm.faces.new((bi[i], fi[i], fi[i + 1], bi[i + 1]))
        for i in (0, -1):  # the feet
            bm.faces.new((fi[i], bi[i], bo[i], fo[i]) if i == 0 else (fo[i], bo[i], bi[i], fi[i]))
    elif shape == "crystal_shard":
        ring_low, ring_mid = [], []
        for i in range(segs):
            ang = 2.0 * math.pi * i / segs
            ring_low.append(bm.verts.new((math.cos(ang) * sx * 0.35, math.sin(ang) * sy * 0.35, -sz * 0.25)))
            ring_mid.append(bm.verts.new((math.cos(ang) * sx * 0.5, math.sin(ang) * sy * 0.5, sz * 0.1)))
        v_bot = bm.verts.new((0.0, 0.0, -sz * 0.5))
        v_top = bm.verts.new((0.0, 0.0, sz * 0.5))
        for i in range(segs):
            n = (i + 1) % segs
            bm.faces.new((ring_low[n], ring_low[i], v_bot))
            bm.faces.new((ring_low[i], ring_low[n], ring_mid[n], ring_mid[i]))
            bm.faces.new((ring_mid[i], ring_mid[n], v_top))
    elif shape == "starburst_glint":
        points = max(4, int(segments))
        half = 0.5 * sy if sy <= 0.34 * sx else 0.12 * sx  # size: width, thickness, height
        v_front = bm.verts.new((0.0, -half, 0.0))
        v_back = bm.verts.new((0.0, half, 0.0))
        ring = []
        for i in range(points * 2):
            ang = math.pi * i / points
            r = 0.5 if (i % 2 == 0) else 0.12
            ring.append(bm.verts.new((math.cos(ang) * r * sx, 0.0, math.sin(ang) * r * sz)))
        for i in range(points * 2):
            n = (i + 1) % (points * 2)
            bm.faces.new((ring[i], ring[n], v_front))
            bm.faces.new((ring[n], ring[i], v_back))

    if bevel_width > 0.0:
        bmesh.ops.bevel(
            bm, geom=list(bm.edges), offset=float(bevel_width),
            offset_type='OFFSET', segments=max(1, int(bevel_segments)),
            profile=0.5, affect='EDGES', clamp_overlap=True
        )

    if origin_at_bottom and bm.verts:
        min_z = min(v.co.z for v in bm.verts)
        bmesh.ops.translate(bm, vec=(0.0, 0.0, -min_z), verts=bm.verts)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()

    use_smooth = (target_mode == "film_cinematic") if smooth_shading is None else bool(smooth_shading)
    for p in mesh.polygons:
        p.use_smooth = use_smooth

    obj = bpy.data.objects.new(name, mesh)
    col = _get_or_create_collection(collection_name)
    col.objects.link(obj)

    obj.location = Vector(location)
    obj.rotation_euler = Euler([math.radians(a) for a in rotation_deg], 'XYZ')

    if parent_name:
        bpy.context.view_layer.update()
        obj.parent = bpy.data.objects[parent_name]
        obj.matrix_parent_inverse = obj.parent.matrix_world.inverted()  # location stays a place in the world
    if bone_name:
        vg = obj.vertex_groups.new(name=bone_name)
        vg.add(list(range(len(mesh.vertices))), 1.0, 'REPLACE')

    out = {"object": obj.name, "shape": shape, "verts": len(mesh.vertices), "faces": len(mesh.polygons), "smooth": use_smooth,
           "bounds_m": _world_box(obj)}
    if obj.name != name:
        out["warning"] = f"'{name}' exists already, this one is '{obj.name}'; mesh_transform_and_assemble(obj_name='{name}', delete=true) removes the old one"
    return out


mesh_create_part = kit_create_primitive


# bmesh.ops.bevel offset modes. PERCENT = percent of each adjacent edge (scale-independent).
_BEVEL_OFFSET_TYPES = {"OFFSET", "WIDTH", "DEPTH", "PERCENT", "ABSOLUTE"}


def kit_bmesh_edit(
    obj_name: str,
    operation: str = "bevel",
    selector: str = "sharp",
    indices: Optional[List[int]] = None,
    offset: Optional[float] = None,
    segments: int = 1,
    profile: float = 0.5,
    angle_deg: float = 30.0,
    translation: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    along_normal: float = 0.0,
    scale: Tuple[float, float, float] = (1.0, 1.0, 1.0),
    thickness: Optional[float] = None,
    depth: float = 0.0,
    axis: Optional[str] = None,
    taper_factor: float = 0.0,
    twist_deg: float = 0.0,
    plane_co: Tuple[float, float, float] = (0.0, 0.0, 0.5),
    plane_no: Tuple[float, float, float] = (0.0, 0.0, 1.0),
    clear_inner: bool = False,
    clear_outer: bool = False,
    lathe_profile_pts: Optional[List[List[float]]] = None,
    lathe_steps: int = 16,
    lathe_angle_deg: float = 360.0,
    offset_type: str = "OFFSET",
) -> Dict[str, Any]:
    obj = bpy.data.objects.get(obj_name)
    if not obj or obj.type != 'MESH':
        return {"error": f"Mesh object '{obj_name}' not found"}
    offset_type = str(offset_type or "OFFSET").upper()
    if offset_type not in _BEVEL_OFFSET_TYPES:
        return unknown_word("offset_type", offset_type, sorted(_BEVEL_OFFSET_TYPES))
    if operation not in _BM_OPS:
        return unknown_word("operation", operation, _BM_OPS)
    kind = _BM_OPS[operation]
    words = _EDGE_SELECTORS if kind == "EDGES" else _FACE_SELECTORS
    if kind and not indices and selector not in words:
        if kind == "FACES" and selector == "sharp":  # the default is meant for edges
            selector = "all"
        else:
            return unknown_word(f"selector for {operation}", selector, words)
    axis = str(axis or ("X" if operation == "symmetrize" else "Z")).upper()
    if axis.lstrip("-") not in ("X", "Y", "Z"):
        return unknown_word("axis", axis, ("X", "Y", "Z", "-X", "-Y", "-Z"))
    picked: Optional[int] = None
    spans = [max(c[i] for c in obj.bound_box) - min(c[i] for c in obj.bound_box) for i in range(3)]
    big = max(max(spans), 1e-9)  # the object's largest side: what is not given is a share of it
    if offset is None:
        offset = 8.0 if offset_type == "PERCENT" else 0.03 * big
    if thickness is None:
        thickness = 0.04 * big

    mesh = obj.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    bm.normal_update()

    if operation == "bevel":
        edges = _select_elements_by_rule(bm, "EDGES", selector, indices, angle_deg)
        picked = len(edges)
        if edges:
            bmesh.ops.bevel(
                bm, geom=edges, offset=float(offset), offset_type=offset_type,
                segments=max(1, int(segments)), profile=float(profile),
                affect='EDGES', clamp_overlap=True
            )
    elif operation == "extrude":
        faces = _select_elements_by_rule(bm, "FACES", selector, indices, angle_deg)
        picked = len(faces)
        if faces:
            avg_no = Vector((0.0, 0.0, 0.0))
            for f in faces:
                avg_no += f.normal
            if avg_no.length > 1e-5:
                avg_no.normalize()
            res = bmesh.ops.extrude_face_region(bm, geom=faces)
            ext_verts = [e for e in res["geom"] if isinstance(e, bmesh.types.BMVert)]
            bmesh.ops.delete(bm, geom=faces, context='FACES_ONLY')
            move_vec = Vector(translation) + avg_no * float(along_normal)
            if move_vec.length > 1e-6:
                bmesh.ops.translate(bm, vec=move_vec, verts=ext_verts)
            if tuple(scale) != (1.0, 1.0, 1.0) and ext_verts:
                center = sum((v.co for v in ext_verts), Vector((0, 0, 0))) / len(ext_verts)
                for v in ext_verts:
                    rel = v.co - center
                    v.co = center + Vector((rel.x * scale[0], rel.y * scale[1], rel.z * scale[2]))
    elif operation == "inset":
        faces = _select_elements_by_rule(bm, "FACES", selector, indices, angle_deg)
        picked = len(faces)
        if faces:
            bmesh.ops.inset_region(
                bm, faces=faces, thickness=float(thickness), depth=float(depth),
                use_boundary=True, use_even_offset=True
            )
    elif operation == "subdivide_edges":
        edges = _select_elements_by_rule(bm, "EDGES", selector, indices, angle_deg)
        picked = len(edges)
        if edges:
            bmesh.ops.subdivide_edges(bm, edges=edges, cuts=max(1, int(segments)), use_grid_fill=True)
    elif operation == "bisect":
        geom_all = list(bm.verts) + list(bm.edges) + list(bm.faces)
        res = bmesh.ops.bisect_plane(
            bm, geom=geom_all, dist=0.0001,
            plane_co=Vector(plane_co), plane_no=Vector(plane_no),
            clear_inner=bool(clear_inner), clear_outer=bool(clear_outer)
        )
        cut_edges = [e for e in res["geom_cut"] if isinstance(e, bmesh.types.BMEdge)]
        if cut_edges and (clear_inner or clear_outer):
            bmesh.ops.contextual_create(bm, geom=cut_edges)
    elif operation == "taper_twist":
        ax = "XYZ".index(axis.lstrip("-"))
        coords = [v.co[ax] for v in bm.verts]
        c_min, c_max = (min(coords), max(coords)) if coords else (0.0, 1.0)
        span = max(1e-5, c_max - c_min)
        for v in bm.verts:
            t = (v.co[ax] - c_min) / span
            s_fac = 1.0 + float(taper_factor) * t
            ang = math.radians(float(twist_deg)) * t
            ca, sa = math.cos(ang), math.sin(ang)
            if ax == 2:
                x, y = v.co.x * s_fac, v.co.y * s_fac
                v.co.x, v.co.y = x * ca - y * sa, x * sa + y * ca
            elif ax == 1:
                x, z = v.co.x * s_fac, v.co.z * s_fac
                v.co.x, v.co.z = x * ca - z * sa, x * sa + z * ca
            else:
                y, z = v.co.y * s_fac, v.co.z * s_fac
                v.co.y, v.co.z = y * ca - z * sa, y * sa + z * ca
    elif operation == "spin_lathe":
        bm.clear()
        pts = lathe_profile_pts or [(0.0, 0.0), (0.35, 0.0), (0.45, 0.3), (0.25, 0.7), (0.32, 0.9), (0.0, 0.9)]
        steps = max(4, int(lathe_steps))
        full_circle = abs(float(lathe_angle_deg) - 360.0) < 1e-2
        ring_list = []
        for s in range(steps if full_circle else steps + 1):
            ang = math.radians(float(lathe_angle_deg)) * s / steps
            ca, sa = math.cos(ang), math.sin(ang)
            # Accept 2D (radius, z) or 3D (x, y, z) profile points; radius = first coord, height = last.
            ring_list.append([bm.verts.new((float(p[0]) * ca, float(p[0]) * sa, float(p[-1]))) for p in pts])
        rc = len(ring_list)
        for s in range(steps):
            ns = (s + 1) % rc if full_circle else s + 1
            for pi in range(len(pts) - 1):
                bm.faces.new((ring_list[s][pi], ring_list[ns][pi], ring_list[ns][pi + 1], ring_list[s][pi + 1]))
        reach = max([abs(float(c)) for p in pts for c in p] + [1e-9])
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5 * reach)  # joins the points on the axis
        bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-6 * reach)
    elif operation == "symmetrize":
        bmesh.ops.symmetrize(
            bm,
            input=list(bm.verts) + list(bm.edges) + list(bm.faces),
            direction=axis,  # X keeps the +X half and mirrors it over, -X the other one
        )

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    out = {"object": obj.name, "operation": operation, "verts": len(mesh.vertices), "faces": len(mesh.polygons)}
    if picked is not None:
        out["selected"] = picked
        if not picked:
            out["warning"] = f"nothing changed: selector '{selector}' found no {kind.lower()} on {obj.name}"
    return out


def kit_subd_and_loops(
    obj_name: str,
    action: str = "add_holding_loops",
    selector: str = "sharp",
    edge_indices: Optional[List[int]] = None,
    offset: Optional[float] = None,
    crease_value: float = 1.0,
    bevel_weight: float = 1.0,
    subd_levels: int = 2,
    render_levels: int = 3,
    angle_deg: float = 30.0,
    offset_percent: float = 8.0,
) -> Dict[str, Any]:
    obj = bpy.data.objects.get(obj_name)
    if not obj or obj.type != 'MESH':
        return {"error": f"Mesh object '{obj_name}' not found"}
    if action not in _SUBD_ACTIONS:
        return unknown_word("action", action, _SUBD_ACTIONS)
    if not edge_indices and selector not in _EDGE_SELECTORS:
        return unknown_word("selector", selector, _EDGE_SELECTORS)

    if action == "add_holding_loops":
        # Default: support loops at offset_percent of each adjacent edge, so a 10 cm prop and a
        # 4.6 m car get the same edge sharpness after SubD. An explicit offset (metres) still wins.
        if offset is None:
            pct = max(0.5, min(45.0, float(offset_percent)))
            res = kit_bmesh_edit(
                obj_name=obj_name, operation="bevel", selector=selector, indices=edge_indices,
                offset=pct, offset_type="PERCENT", segments=2, profile=1.0, angle_deg=angle_deg,
            )
            if isinstance(res, dict) and not res.get("error"):
                res["holding_loop_offset"] = {"mode": "percent_of_adjacent_edge", "value": pct}
            return res
        res = kit_bmesh_edit(
            obj_name=obj_name, operation="bevel", selector=selector, indices=edge_indices,
            offset=float(offset), offset_type="OFFSET", segments=2, profile=1.0, angle_deg=angle_deg,
        )
        if isinstance(res, dict) and not res.get("error"):
            res["holding_loop_offset"] = {"mode": "metres", "value": float(offset)}
        return res

    elif action == "setup_subsurf":
        for p in obj.data.polygons:
            p.use_smooth = True
        return kit_modifier(
            obj_name=obj_name,
            action="add",
            mod_type="SUBSURF",
            mod_name="KIT_SUBSURF",
            apply_now=False,
            settings={
                "subdivision_type": "CATMULL_CLARK",
                "levels": int(subd_levels),
                "render_levels": int(render_levels),
                "use_creases": True,
                "uv_smooth": "PRESERVE_BOUNDARIES",
            },
        )

    mesh = obj.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    # Create custom-data layers BEFORE collecting edge references: adding a layer
    # reallocates BMesh element storage and invalidates previously fetched BMEdges.
    layer = None
    if action == "set_crease":
        layer = bm.edges.layers.float.get("crease_edge") or bm.edges.layers.float.new("crease_edge")
    elif action == "set_bevel_weight":
        layer = bm.edges.layers.float.get("bevel_weight_edge") or bm.edges.layers.float.new("bevel_weight_edge")
    bm.edges.ensure_lookup_table()
    edges = _select_elements_by_rule(bm, "EDGES", selector, edge_indices, angle_deg)

    if action == "set_crease":
        val = max(0.0, min(1.0, float(crease_value)))
        for e in edges:
            e[layer] = val
    elif action == "set_bevel_weight":
        val = max(0.0, min(1.0, float(bevel_weight)))
        for e in edges:
            e[layer] = val
    elif action == "bridge_loops":
        if len(edges) >= 2:
            bmesh.ops.bridge_loops(bm, edges=edges)
    elif action == "grid_fill":
        if edges:
            bmesh.ops.grid_fill(bm, edges=edges)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    out = {"object": obj.name, "action": action, "edges_affected": len(edges), "faces": len(mesh.polygons)}
    if not edges:
        out["warning"] = f"nothing changed: selector '{selector}' found no edges on {obj.name}"
    return out


def _apply_single_modifier_depsgraph(obj, target_mod) -> int:
    vis_map = {m.name: m.show_viewport for m in obj.modifiers}
    for m in obj.modifiers:
        m.show_viewport = (m.name == target_mod.name)
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    eval_obj = obj.evaluated_get(depsgraph)
    new_mesh = bpy.data.meshes.new_from_object(eval_obj)
    new_mesh.name = obj.data.name
    old_mesh = obj.data
    obj.modifiers.remove(target_mod)
    for m in obj.modifiers:
        if m.name in vis_map:
            m.show_viewport = vis_map[m.name]
    obj.data = new_mesh
    if old_mesh.users == 0:
        bpy.data.meshes.remove(old_mesh)
    return len(obj.data.polygons)


_MOD_POINTER_COLLECTIONS = {"Object": "objects", "Texture": "textures", "Collection": "collections",
                            "Image": "images", "Material": "materials"}


def _mod_set(mod, settings: Dict[str, Any], created: List[str]) -> List[str]:
    """Set modifier properties; a pointer property takes a datablock name. Returns the unknown keys."""
    unknown = []
    for k, v in (settings or {}).items():
        if k.endswith("_deg") and isinstance(v, (int, float)):
            k, v = k[:-4], math.radians(v)  # angle_limit_deg=30 -> angle_limit in radians
        prop = mod.bl_rna.properties.get(k)
        if prop is None or k == "rna_type":
            unknown.append(k)
            continue
        if prop.type == "POINTER" and isinstance(v, str):
            coll_name = _MOD_POINTER_COLLECTIONS.get(prop.fixed_type.identifier)
            coll = getattr(bpy.data, coll_name) if coll_name else None
            ref = coll.get(v) if coll is not None else None
            if ref is None and coll_name == "textures":
                ref = bpy.data.textures.new(v, "CLOUDS")
                created.append(f"texture {v} (CLOUDS)")
            if ref is None:
                raise ValueError(f"Setting '{k}': {prop.fixed_type.identifier} '{v}' not found")
            v = ref
        setattr(mod, k, v)
    return unknown


def _mod_recipe(obj, recipe: str, count: int, center, axis: str) -> List[Tuple[str, str, Dict[str, Any]]]:
    """(name, type, settings) for a named stack; sizes scale with the object."""
    s = max(max(obj.dimensions), 1e-6)
    sc = obj.matrix_world.to_scale()
    ms = max((abs(sc.x) + abs(sc.y) + abs(sc.z)) / 3.0, 1e-9)
    loc = s / ms  # object size in local units
    ax = axis.upper().lstrip("-")
    if recipe == "mirror_x":
        return [("KIT_Mirror", "MIRROR", {"use_axis": (True, False, False), "use_clip": True,
                                          "use_mirror_merge": True, "merge_threshold": loc * 0.001})]
    if recipe == "smooth":
        return [("KIT_Smooth", "SUBSURF", {"levels": 2, "render_levels": 2})]
    if recipe == "hard_surface":
        return [("KIT_Bevel", "BEVEL", {"limit_method": "ANGLE", "angle_limit": math.radians(30.0), "width": loc * 0.02,
                                        "segments": 3, "profile": 0.7, "harden_normals": True, "use_clamp_overlap": True}),
                ("KIT_WeightedNormal", "WEIGHTED_NORMAL", {"keep_sharp": True})]
    if recipe == "shell":
        return [("KIT_Shell", "SOLIDIFY", {"thickness": loc * 0.03, "offset": -1.0, "use_even_offset": True})]
    if recipe == "array_line":
        return [("KIT_ArrayLine", "ARRAY", {"count": max(2, count), "relative_offset_displace": (1.05, 0.0, 0.0)})]
    if recipe == "array_ring":
        emp_name = f"KIT_RingCentre_{obj.name}"
        emp = bpy.data.objects.get(emp_name) or bpy.data.objects.new(emp_name, None)
        if emp.name not in bpy.context.scene.objects:
            for col in obj.users_collection:
                col.objects.link(emp)
        emp.location = Vector(center) if center is not None else obj.matrix_world.translation.copy()
        emp.rotation_euler = obj.rotation_euler.copy()
        emp.rotation_euler["XYZ".index(ax)] += math.radians(360.0 / max(2, count))
        return [("KIT_ArrayRing", "ARRAY", {"count": max(2, count), "use_relative_offset": False,
                                            "use_object_offset": True, "offset_object": emp.name})]
    if recipe == "rock":
        tex = bpy.data.textures.get(f"TX_Rock_{obj.name}") or bpy.data.textures.new(f"TX_Rock_{obj.name}", "CLOUDS")
        tex.noise_scale = 0.35 * loc  # bumps in the size of the rock
        return [("KIT_RockSubdiv", "SUBSURF", {"levels": 2, "render_levels": 2}),
                ("KIT_RockDisplace", "DISPLACE", {"texture": f"TX_Rock_{obj.name}", "strength": loc * 0.12,
                                                  "mid_level": 0.5}),
                ("KIT_RockFacets", "DECIMATE", {"decimate_type": "COLLAPSE", "ratio": 0.35})]
    if recipe == "voxelize":
        blocks = count if count >= 8 else 16  # blocks across the object's largest side
        depth = max(3, min(9, int(math.ceil(math.log2(blocks / 0.9)))))
        return [("KIT_Voxelize", "REMESH", {"mode": "BLOCKS", "octree_depth": depth, "scale": 0.9,
                                            "use_remove_disconnected": False})]
    if recipe == "lowpoly_facets":
        target = count if count >= 50 else 240  # faces to keep (count = face target when >= 50)
        bpy.context.view_layer.update()
        ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        faces = max(1, len(ev.data.polygons)) if obj.type == "MESH" else 1
        ratio = max(0.02, min(1.0, target / faces))
        return [("KIT_Facets", "DECIMATE", {"decimate_type": "COLLAPSE", "ratio": ratio, "use_collapse_triangulate": True})]
    if recipe in ("bend", "twist", "taper"):
        method = recipe.upper()
        st = {"deform_method": method, "deform_axis": ax if ax in "XYZ" else "Z"}
        st.update({"angle": math.radians(45.0)} if recipe == "bend" else
                  {"angle": math.radians(90.0)} if recipe == "twist" else {"factor": 0.5})
        return [(f"KIT_{recipe.capitalize()}", "SIMPLE_DEFORM", st)]
    if recipe == "lathe":
        return [("KIT_Lathe", "SCREW", {"angle": math.radians(360.0), "steps": max(8, count if count > 2 else 32),
                                        "render_steps": max(8, count if count > 2 else 32), "axis": ax if ax in "XYZ" else "Z",
                                        "use_merge_vertices": True, "merge_threshold": 1e-4 * loc})]
    if recipe == "wireframe":
        return [("KIT_Wireframe", "WIREFRAME", {"thickness": loc * 0.01})]
    return []


_MOD_RECIPES = ("mirror_x", "smooth", "hard_surface", "shell", "array_line", "array_ring", "rock", "voxelize",
                "lowpoly_facets", "bend", "twist", "taper", "lathe", "wireframe")


def _hide_cutter(mod) -> Optional[str]:
    """What cuts a hole must not show up in the picture itself."""
    cutter = getattr(mod, "object", None) if mod.type == "BOOLEAN" and mod.operation != "UNION" else None
    if cutter is None:
        return None
    cutter.display_type = "BOUNDS"
    cutter.hide_render = True
    return cutter.name


def _mod_info(obj) -> List[Dict[str, Any]]:
    return [{"index": i, "name": m.name, "type": m.type, "viewport": m.show_viewport, "render": m.show_render}
            for i, m in enumerate(obj.modifiers)]


def kit_modifier(
    obj_name: str,
    action: str = "add",
    mod_type: str = "BEVEL",
    mod_name: Optional[str] = None,
    apply_now: bool = False,
    settings: Optional[Dict[str, Any]] = None,
    recipe: Optional[str] = None,
    stack: Optional[List[Dict[str, Any]]] = None,
    index: Optional[int] = None,
    count: int = 6,
    center: Optional[List[float]] = None,
    axis: str = "Z",
) -> Dict[str, Any]:
    """Modifiers: add | set | apply | apply_all | remove | move | list | stack | recipe.
    Angles are radians, or degrees with a _deg suffix (angle_limit_deg=30); pointers (object, texture,
    collection, image, material) take a name; a missing texture is made as CLOUDS."""
    obj = bpy.data.objects.get(obj_name)
    if not obj:
        return {"error": f"Object '{obj_name}' not found"}
    action = (action or "add").lower()
    if action == "add" and recipe:  # a recipe or a stack says by itself what is wanted
        action = "recipe"
    elif action == "add" and stack:
        action = "stack"
    if str(axis).upper().lstrip("-") not in ("X", "Y", "Z"):
        return unknown_word("axis", axis, ("X", "Y", "Z", "-X", "-Y", "-Z"))
    settings = settings or {}
    valid_types = [e.identifier for e in bpy.types.Modifier.bl_rna.properties["type"].enum_items]
    created: List[str] = []

    if action == "list":
        return {"object": obj.name, "modifiers": _mod_info(obj)}

    if action in ("add", "set"):
        name_use = mod_name or f"KIT_{mod_type}"
        mod = obj.modifiers.get(name_use)
        if mod is None:
            if action == "set":
                return {"error": f"Modifier '{name_use}' not found on {obj.name}", "modifiers": _mod_info(obj)}
            if mod_type not in valid_types:
                return {"error": f"Unknown modifier type '{mod_type}'", "valid_types": valid_types}
            mod = obj.modifiers.new(name=name_use, type=mod_type)
        try:
            unknown = _mod_set(mod, settings, created)
        except ValueError as exc:
            return {"error": str(exc)}
        res = {"object": obj.name, "modifier": mod.name, "type": mod.type, "applied": False,
               "unknown_settings": unknown}
        if created:
            res["created"] = created
        cutter = _hide_cutter(mod)
        if cutter:
            res["cutter"] = f"{cutter} is hidden in renders now; keep it while the modifier is live"
        elif mod.type == "BOOLEAN" and mod.operand_type == "OBJECT" and mod.object is None:
            res["warning"] = "no cutter yet: settings={'object': <name>, 'operation': 'DIFFERENCE'}"
        if apply_now:
            res["faces"] = _apply_single_modifier_depsgraph(obj, mod)
            res["applied"] = True
        return res

    if action in ("stack", "recipe"):
        if action == "recipe":
            entries = _mod_recipe(obj, (recipe or "").lower(), int(count), center, axis)
            if not entries:
                return {"error": f"Unknown recipe '{recipe}'", "recipes": list(_MOD_RECIPES)}
            entries = [(n, ty, {**st, **{k: v for k, v in settings.items()}}) for n, ty, st in entries]
        else:
            entries = [(e.get("name") or f"KIT_{e.get('type', 'MOD')}", e.get("type", ""), e.get("settings", {}))
                       for e in (stack or [])]
            if not entries:
                return {"error": "stack needs a list of {type, name?, settings?}"}
        added = []
        for name, ty, st in entries:
            if ty not in valid_types:
                return {"error": f"Unknown modifier type '{ty}'", "valid_types": valid_types, "added": added}
            mod = obj.modifiers.get(name) or obj.modifiers.new(name=name, type=ty)
            try:
                unknown = _mod_set(mod, {k: v for k, v in st.items()}, created)
            except ValueError as exc:
                return {"error": str(exc), "added": added}
            _hide_cutter(mod)
            added.append({"name": mod.name, "type": ty, "unknown_settings": unknown})
        if recipe in ("voxelize", "lowpoly_facets") and obj.type == "MESH":
            obj.data.polygons.foreach_set("use_smooth", [False] * len(obj.data.polygons))
            obj.data.update()
        res = {"object": obj.name, "action": action, "recipe": recipe, "added": added, "modifiers": _mod_info(obj)}
        if created:
            res["created"] = created
        if apply_now:
            for a in added:
                m = obj.modifiers.get(a["name"])
                if m is not None:
                    _apply_single_modifier_depsgraph(obj, m)
            res["applied"] = True
            res["faces"] = len(obj.data.polygons)
        return res

    if action == "apply":
        name_use = mod_name or f"KIT_{mod_type}"
        mod = obj.modifiers.get(name_use)
        if not mod:
            return {"error": f"Modifier '{name_use}' not found on {obj.name}", "modifiers": _mod_info(obj)}
        faces_cnt = _apply_single_modifier_depsgraph(obj, mod)
        return {"object": obj.name, "applied": name_use, "faces": faces_cnt}

    if action == "apply_all":
        names = [m.name for m in obj.modifiers]
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        new_me = bpy.data.meshes.new_from_object(obj.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
        old = obj.data
        obj.modifiers.clear()
        obj.data = new_me
        if old.users == 0:
            bpy.data.meshes.remove(old)
        return {"object": obj.name, "applied": names, "faces": len(obj.data.polygons)}

    if action == "remove":
        name_use = mod_name or f"KIT_{mod_type}"
        mod = obj.modifiers.get(name_use)
        if mod:
            obj.modifiers.remove(mod)
        return {"object": obj.name, "removed": name_use if mod else None, "modifiers": _mod_info(obj)}

    if action == "move":
        name_use = mod_name or f"KIT_{mod_type}"
        if obj.modifiers.get(name_use) is None:
            return {"error": f"Modifier '{name_use}' not found on {obj.name}", "modifiers": _mod_info(obj)}
        to = max(0, min(int(index or 0), len(obj.modifiers) - 1))
        with bpy.context.temp_override(object=obj, active_object=obj):
            bpy.ops.object.modifier_move_to_index(modifier=name_use, index=to)
        return {"object": obj.name, "moved": name_use, "index": to, "modifiers": _mod_info(obj)}

    return {"error": f"Unknown modifier action '{action}'",
            "actions": ["add", "set", "apply", "apply_all", "remove", "move", "list", "stack", "recipe"]}


def _smooth_path(points, steps: int, closed: bool) -> List[Any]:
    """A soft curve through all points (Catmull-Rom), steps pieces between two of them."""
    P = [Vector(p) for p in points]
    n = len(P)
    out = []
    for i in range(n if closed else n - 1):
        p1, p2 = P[i], P[(i + 1) % n]
        p0 = P[i - 1] if (closed or i > 0) else p1 * 2 - p2
        p3 = P[(i + 2) % n] if (closed or i + 2 < n) else p2 * 2 - p1
        for k in range(steps):
            t = k / steps
            out.append(0.5 * (2 * p1 + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (3 * p1 - p0 - 3 * p2 + p3) * t ** 3))
    return out if closed else out + [P[-1]]


def _ring_body(points, sizes, sides: int, cyclic: bool, turn_deg: float):
    """Points and faces of a closed body: at every point a ring [width as seen from the front, depth front to back];
    where the way itself runs front to back (a fish, a car) [width, height]. A ring of size 0 is a tip."""
    P = [Vector(p) for p in points]
    n = len(P)
    S = []
    for s in sizes:
        w, d = (float(s), float(s)) if isinstance(s, (int, float)) else (float(s[0]), float(s[1]))
        S.append((max(0.0, w), max(0.0, d)))
    step = 2 * math.pi / sides
    unit = [(math.cos(step * (k + 0.5) + math.radians(turn_deg)), math.sin(step * (k + 0.5) + math.radians(turn_deg))) for k in range(sides)]
    mx, my = max(abs(u[0]) for u in unit), max(abs(u[1]) for u in unit)
    unit = [(u[0] / mx, u[1] / my) for u in unit]  # the outer size is really the size asked for

    def way(i):
        a = P[i - 1] if (i or cyclic) else P[i]
        b = P[(i + 1) % n] if (i < n - 1 or cyclic) else P[i]
        d1, d2 = (P[i] - a), (b - P[i])
        t = (d1.normalized() if d1.length > 1e-12 else Vector()) + (d2.normalized() if d2.length > 1e-12 else Vector())
        return t.normalized() if t.length > 1e-9 else Vector((0, 0, 1))

    verts, rings = [], []
    deep = Vector((0, 1, 0)) if abs(way(0).y) < 0.8 else Vector((0, 0, 1))
    for i in range(n):
        t = way(i)
        deep = deep - t * deep.dot(t)  # carried along the way, so the rings never twist
        deep = deep.normalized() if deep.length > 1e-6 else t.orthogonal().normalized()
        wide = deep.cross(t).normalized()
        if S[i][0] <= 1e-9 and S[i][1] <= 1e-9:
            verts.append(P[i].copy())
            rings.append([len(verts) - 1])
        else:
            rings.append([len(verts) + k for k in range(sides)])
            verts += [P[i] + wide * (u[0] * S[i][0] / 2) + deep * (u[1] * S[i][1] / 2) for u in unit]
    faces = []
    pairs = list(zip(rings, rings[1:])) + ([(rings[-1], rings[0])] if cyclic else [])
    for a, b in pairs:
        for k in range(sides):
            j = (k + 1) % sides
            quad = [a[k % len(a)], a[j % len(a)], b[j % len(b)], b[k % len(b)]]
            quad = [q for m, q in enumerate(quad) if q != quad[m - 1]]
            if len(quad) >= 3:
                faces.append(quad)
    if not cyclic:
        for ring, p in ((rings[0], P[0]), (rings[-1], P[-1])):
            if len(ring) == 4 or len(ring) == 3:
                faces.append(list(ring))
            elif len(ring) > 4:
                verts.append(p.copy())
                faces += [[ring[k], ring[(k + 1) % len(ring)], len(verts) - 1] for k in range(len(ring))]
    return verts, faces


def kit_curve_tube(
    name: str,
    points: List[List[float]],
    bevel_depth: Optional[float] = None,
    bevel_resolution: int = 2,
    resolution_u: int = 8,
    cyclic: bool = False,
    taper_start: float = 1.0,
    taper_end: float = 1.0,
    convert_to_mesh: bool = True,
    collection_name: Optional[str] = None,
    target_mode: str = "game_realtime",
    smooth: bool = False,
    sizes: Optional[List[Any]] = None,
    sides: int = 8,
    turn_deg: float = 0.0,
) -> Dict[str, Any]:
    """A tube along world points. smooth runs a soft curve through them with resolution_u pieces in between.
    sizes gives every point its own full width, or [width, depth]: a limb, torso, helmet, horn, boot, fish."""
    if target_mode not in TARGET_MODES:
        return unknown_word("target_mode", target_mode, TARGET_MODES)
    if not isinstance(points, (list, tuple)) or len(points) < 2 or any(len(p) != 3 for p in points):
        return {"error": "points needs at least two [x, y, z] in metres"}
    if sizes is not None:
        try:
            size4 = [(float(s), float(s)) if isinstance(s, (int, float)) else (float(s[0]), float(s[1])) for s in sizes]
        except (TypeError, ValueError, IndexError):
            return {"error": "sizes: one width, or one [width, depth], in metres for every point"}
        if len(size4) != len(points):
            return {"error": f"sizes needs one entry for every point: {len(points)} points, {len(size4)} sizes"}
        if smooth and len(points) > 2:  # the sizes follow the same soft curve
            fine = max(2, int(resolution_u))
            where = _smooth_path(points, fine, bool(cyclic))
            span = _smooth_path([(w, d, 0.0) for w, d in size4], fine, bool(cyclic))
            points, size4 = [tuple(p) for p in where], [(max(0.0, q[0]), max(0.0, q[1])) for q in span]
        co, faces = _ring_body(points, size4, max(3, int(sides)), bool(cyclic), float(turn_deg))
        me = bpy.data.meshes.new(name)
        me.from_pydata([tuple(v) for v in co], [], faces)
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(me)
        bm.free()
        me.update()
        ob = bpy.data.objects.new(name, me)
        _get_or_create_collection(collection_name).objects.link(ob)
        for p in me.polygons:
            p.use_smooth = target_mode == "film_cinematic"
        me.calc_loop_triangles()
        return {"object": ob.name, "type": "MESH", "verts": len(me.vertices), "faces": len(me.polygons), "tris": len(me.loop_triangles),
                "rings": len(points), "bounds_m": _world_box(ob)}
    if smooth and len(points) > 2:
        points = [tuple(p) for p in _smooth_path(points, max(2, int(resolution_u)), bool(cyclic))]
    curve_data = bpy.data.curves.new(name=name, type='CURVE')
    curve_data.dimensions = '3D'
    length = sum((Vector(b) - Vector(a)).length for a, b in zip(points, points[1:]))
    radius = float(bevel_depth) if bevel_depth is not None else max(1e-6, 0.03 * length)
    curve_data.bevel_depth = radius
    curve_data.bevel_resolution = max(0, int(bevel_resolution))
    curve_data.resolution_u = max(2, int(resolution_u))
    curve_data.use_fill_caps = True

    spline = curve_data.splines.new(type='POLY')
    spline.points.add(len(points) - 1)
    n_pts = max(1, len(points) - 1)
    for i, pt in enumerate(points):
        t = i / n_pts
        spline.points[i].co = (float(pt[0]), float(pt[1]), float(pt[2]), 1.0)
        spline.points[i].radius = float(taper_start * (1.0 - t) + taper_end * t)
    spline.use_cyclic_u = bool(cyclic)

    col = _get_or_create_collection(collection_name)
    obj = bpy.data.objects.new(name, curve_data)
    col.objects.link(obj)

    if convert_to_mesh:
        bpy.context.view_layer.update()
        depsgraph = bpy.context.evaluated_depsgraph_get()
        eval_obj = obj.evaluated_get(depsgraph)
        new_mesh = bpy.data.meshes.new_from_object(eval_obj)
        new_mesh.name = f"{name}_Mesh"
        obj.name = f"{name}__curve_tmp"  # free the requested name for the mesh object
        mesh_obj = bpy.data.objects.new(name, new_mesh)
        mesh_obj.matrix_world = obj.matrix_world.copy()
        col.objects.link(mesh_obj)
        bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.curves.remove(curve_data)
        bm = bmesh.new()
        bm.from_mesh(new_mesh)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-3 * radius)  # Blender leaves the end caps unattached
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(new_mesh)
        bm.free()
        use_smooth = (target_mode == "film_cinematic")
        for p in mesh_obj.data.polygons:
            p.use_smooth = use_smooth
        return {"object": mesh_obj.name, "type": "MESH", "verts": len(mesh_obj.data.vertices), "faces": len(mesh_obj.data.polygons),
                "radius_m": round(radius, 5), "bounds_m": _world_box(mesh_obj)}

    return {"object": obj.name, "type": "CURVE", "points": len(points), "radius_m": round(radius, 5)}


def _keyed_paths(obj) -> set:
    """Which of location, rotation and scale the object's own keys drive."""
    act = obj.animation_data.action if obj.animation_data else None
    if act is None:
        return set()
    curves = list(getattr(act, "fcurves", None) or [])
    for layer in getattr(act, "layers", None) or []:  # Blender 4.4+: keys live in channel bags
        for strip in layer.strips:
            for bag in getattr(strip, "channelbags", None) or []:
                curves += list(bag.fcurves)
    return {("rotation" if "rotation" in c.data_path else c.data_path) for c in curves}


def _copy_object(obj, name: str):
    """A full copy with its own data; its parts (children) come along under matching names."""
    def one(src, new_name, parent):
        dup = src.copy()
        if src.data is not None:
            dup.data = src.data.copy()
            dup.data.name = new_name
        dup.name = new_name
        for col in src.users_collection:
            col.objects.link(dup)
        if parent is not None:
            dup.parent = parent
            dup.matrix_parent_inverse = src.matrix_parent_inverse.copy()
        for child in src.children:
            rest = child.name[len(src.name):] if child.name.startswith(src.name) else "_" + child.name.removeprefix("SM_")
            one(child, new_name + rest, dup)
        return dup
    return one(obj, name, None if obj.parent is None else obj.parent)


def _place_object(obj, location, move, rotation_deg, scale, size, stand_on) -> Optional[str]:
    """Move, turn, resize and set down; everything in world metres. Returns an error text or None."""
    keyed = _keyed_paths(obj)
    wanted = {"location": location is not None or move is not None or stand_on is not None,
              "rotation": rotation_deg is not None, "scale": scale is not None or size is not None}
    stuck = sorted(k for k, v in wanted.items() if v and k in keyed)
    if stuck:
        return f"{obj.name} has animation keys on {', '.join(stuck)}: change the keys, or animate a parent instead"
    if rotation_deg is not None:
        obj.rotation_mode = "XYZ"
        obj.rotation_euler = Euler([math.radians(float(a)) for a in rotation_deg], "XYZ")
    if scale is not None:
        k = (scale,) * 3 if isinstance(scale, (int, float)) else tuple(scale)
        obj.scale = Vector([obj.scale[i] * float(k[i]) for i in range(3)])
    if size is not None:
        bpy.context.view_layer.update()
        dims = list(obj.dimensions)
        want = list(size) if not isinstance(size, (int, float)) else [None, None, size]
        k = [float(w) / dims[i] if w is not None and dims[i] > 1e-9 else None for i, w in enumerate(want)]
        given = [f for f in k if f is not None]
        if not given:
            return f"size {size!r} fits no side of {obj.name} ({[round(d, 4) for d in dims]} m)"
        rest = given[0] if len(given) == 1 else 1.0  # one side given: the others keep the proportions
        obj.scale = Vector([obj.scale[i] * (f if f is not None else rest) for i, f in enumerate(k)])
    bpy.context.view_layer.update()
    if location is not None or move is not None:
        spot = Vector(location) if location is not None else obj.matrix_world.translation.copy()
        world = obj.matrix_world.copy()
        world.translation = spot + Vector(move or (0.0, 0.0, 0.0))
        obj.matrix_world = world
        bpy.context.view_layer.update()
    if stand_on is not None:
        boxes = [_world_box(o) for o in [obj, *obj.children_recursive] if o.type in ("MESH", "CURVE", "FONT", "SURFACE", "META")]
        if not boxes:
            return f"{obj.name} has no surface that could stand on something"
        low = min(b["min"][2] for b in boxes)
        if isinstance(stand_on, (int, float)):
            top = float(stand_on)
        else:
            base = bpy.data.objects[stand_on]
            top = _world_box(base)["max"][2]
            cx = (min(b["min"][0] for b in boxes) + max(b["max"][0] for b in boxes)) / 2
            cy = (min(b["min"][1] for b in boxes) + max(b["max"][1] for b in boxes)) / 2
            inv = base.matrix_world.inverted()
            origin, down = Vector((cx, cy, top + 1.0)), Vector((0.0, 0.0, -1.0))
            try:
                hit, spot, _, _ = base.evaluated_get(bpy.context.evaluated_depsgraph_get()).ray_cast(inv @ origin, (inv.to_3x3() @ down).normalized())
            except RuntimeError:
                hit = False
            if hit:
                top = (base.matrix_world @ spot).z
        world = obj.matrix_world.copy()
        world.translation.z += top - low
        obj.matrix_world = world
        bpy.context.view_layer.update()
    return None


def kit_transform_and_assemble(
    obj_name: str,
    apply_location: bool = False,
    apply_rotation: bool = True,
    apply_scale: bool = True,
    set_origin: Optional[str] = None,
    join_objects: Optional[List[str]] = None,
    assign_materials: Optional[List[str]] = None,
    target_collection: Optional[str] = None,
    location: Optional[List[float]] = None,
    move: Optional[List[float]] = None,
    rotation_deg: Optional[List[float]] = None,
    scale: Any = None,
    size: Any = None,
    stand_on: Any = None,
    copy_as: Optional[str] = None,
    parent_name: Optional[str] = None,
    new_name: Optional[str] = None,
    delete: Any = False,
) -> Dict[str, Any]:
    """Place, resize, copy, join, tidy or delete one object. Order: delete | copy_as (the copy is changed, not the
    original) -> rotation_deg, scale, size -> location, move, stand_on -> parent -> join -> apply -> origin -> materials."""
    obj = bpy.data.objects.get(obj_name)
    if obj is None:
        return {"error": f"Object '{obj_name}' not found"}
    if set_origin and str(set_origin).upper() not in _ORIGINS:
        return unknown_word("set_origin", set_origin, _ORIGINS)
    lost = [n for n in join_objects or [] if n not in bpy.data.objects or bpy.data.objects[n].type != "MESH"]
    if lost:
        return {"error": f"meshes to join not found: {lost}"}
    lost = [n for n in assign_materials or [] if n not in bpy.data.materials]
    if lost:
        return {"error": f"materials not found: {lost}", "valid": sorted(m.name for m in bpy.data.materials)[:40]}
    if new_name and new_name != obj_name and new_name in bpy.data.objects and new_name not in (join_objects or []):
        return {"error": f"new_name: '{new_name}' exists already"}
    for what, n in (("parent", parent_name), ("stand_on", stand_on)):
        if isinstance(n, str) and n and n not in bpy.data.objects:
            return {"error": f"{what} '{n}' not found"}
    if delete:
        gone, kept = [], []
        parts = list(obj.children_recursive) if delete == "with_children" else []
        for child in [c for c in obj.children if c not in parts]:  # parts that stay keep their place
            world = child.matrix_world.copy()
            child.parent = None
            child.matrix_world = world
            kept.append(child.name)
        for o in [*parts, obj]:
            data = o.data
            gone.append(o.name)
            bpy.data.objects.remove(o, do_unlink=True)
            if data is not None and getattr(data, "users", 1) == 0 and isinstance(data, bpy.types.Mesh):
                bpy.data.meshes.remove(data)
        return {"deleted": gone, "children_kept": kept}

    notes: List[str] = []
    if copy_as:
        if copy_as in bpy.data.objects:
            return {"error": f"copy_as: '{copy_as}' exists already"}
        obj = _copy_object(obj, copy_as)
    problem = _place_object(obj, location, move, rotation_deg, scale, size, stand_on)
    if problem:
        return {"error": problem}
    if parent_name is not None:
        bpy.context.view_layer.update()
        world = obj.matrix_world.copy()
        par = bpy.data.objects.get(parent_name) if parent_name else None
        if par is not None and (par == obj or par in obj.children_recursive):
            return {"error": f"'{parent_name}' is part of {obj.name}, it cannot be its parent"}
        obj.parent = par
        if par is not None:
            obj.matrix_parent_inverse = par.matrix_world.inverted()
        obj.matrix_world = world
        bpy.context.view_layer.update()

    if new_name and obj.type != "MESH":
        obj.name = new_name
    if obj.type != "MESH":
        if join_objects or assign_materials or set_origin:
            return {"error": f"{obj.name} is a {obj.type}: join, materials and origin work on meshes only"}
        if target_collection:
            col = _get_or_create_collection(target_collection)
            for c in list(obj.users_collection):
                c.objects.unlink(obj)
            col.objects.link(obj)
        return {"object": obj.name, "type": obj.type, "location": [round(v, 4) for v in obj.matrix_world.translation]}

    keyed = _keyed_paths(obj)
    if keyed & {"location", "rotation", "scale"}:
        apply_location, apply_rotation, apply_scale = False, False, False
        notes.append("has animation keys: transforms were left alone")
    if obj.data.users > 1:  # linked copies must not change with this one
        obj.data = obj.data.copy()
    mesh = obj.data
    bm = bmesh.new()
    bm.from_mesh(mesh)

    # 1. Join additional mesh objects in pure BMesh while preserving material slots & vertex groups
    if join_objects:
        inv_target = obj.matrix_world.inverted()
        dst_mats = list(mesh.materials)
        dst_deform = bm.verts.layers.deform.verify()
        for src_name in join_objects:
            src_obj = bpy.data.objects.get(src_name)
            if src_obj == obj:
                continue

            # Map source material indices into destination mesh.materials
            mat_remap: Dict[int, int] = {}
            for s_idx, smat in enumerate(src_obj.data.materials):
                if smat is None:
                    mat_remap[s_idx] = 0
                elif smat in dst_mats:
                    mat_remap[s_idx] = dst_mats.index(smat)
                else:
                    mesh.materials.append(smat)
                    dst_mats.append(smat)
                    mat_remap[s_idx] = len(dst_mats) - 1

            # Map source vertex group indices into destination obj.vertex_groups
            vg_remap: Dict[int, int] = {}
            for svg in src_obj.vertex_groups:
                dvg = obj.vertex_groups.get(svg.name) or obj.vertex_groups.new(name=svg.name)
                vg_remap[svg.index] = dvg.index

            rel_mat = inv_target @ src_obj.matrix_world
            temp_bm = bmesh.new()
            temp_bm.from_mesh(src_obj.data)
            bmesh.ops.transform(temp_bm, matrix=rel_mat, verts=temp_bm.verts)
            for f in temp_bm.faces:
                f.material_index = mat_remap.get(f.material_index, 0)
            if vg_remap:
                src_deform = temp_bm.verts.layers.deform.active
                if src_deform is not None:
                    for v in temp_bm.verts:
                        remapped = {vg_remap[k]: w for k, w in v[src_deform].items() if k in vg_remap}
                        v[src_deform].clear()
                        for k, w in remapped.items():
                            v[src_deform][k] = w

            temp_mesh = bpy.data.meshes.new("_tmp_join")
            temp_bm.to_mesh(temp_mesh)
            temp_bm.free()
            bm.from_mesh(temp_mesh)
            bpy.data.meshes.remove(temp_mesh)
            old_src_mesh = src_obj.data
            bpy.data.objects.remove(src_obj, do_unlink=True)
            if old_src_mesh.users == 0:
                bpy.data.meshes.remove(old_src_mesh)

    # 2. Apply scale / rotation / location to the points; what is not applied stays on the object
    before = obj.matrix_basis.copy()
    loc, rot, sca = before.decompose()
    after = Matrix.Identity(4)
    if not apply_location:
        after = after @ Matrix.Translation(loc)
    if not apply_rotation:
        after = after @ rot.to_matrix().to_4x4()
    if not apply_scale:
        after = after @ Matrix.Diagonal((sca.x, sca.y, sca.z, 1.0))
    if after != before:
        bmesh.ops.transform(bm, matrix=after.inverted() @ before, verts=bm.verts, use_shapekey=mesh.shape_keys is not None)
        obj.matrix_basis = after
        for child in obj.children:  # parts keep their place and size
            child.matrix_parent_inverse = after.inverted() @ before @ child.matrix_parent_inverse

    # 3. Set origin: the object moves, its surface and its parts stay where they are
    if set_origin and bm.verts:
        lo = Vector([min(v.co[i] for v in bm.verts) for i in range(3)])
        hi = Vector([max(v.co[i] for v in bm.verts) for i in range(3)])
        want = str(set_origin).upper()
        if want == "WORLD_ORIGIN":
            bpy.context.view_layer.update()
            pivot = obj.matrix_world.inverted() @ Vector((0.0, 0.0, 0.0))
        else:
            pivot = (lo + hi) / 2
            if want == "BOTTOM_CENTER":
                pivot.z = lo.z
        bmesh.ops.transform(bm, matrix=Matrix.Translation(-pivot), verts=bm.verts, use_shapekey=mesh.shape_keys is not None)
        obj.matrix_basis = obj.matrix_basis @ Matrix.Translation(pivot)
        for child in obj.children:
            child.matrix_parent_inverse = Matrix.Translation(-pivot) @ child.matrix_parent_inverse

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()

    # 4. Bind material slots
    if assign_materials:
        slot_of_face = [0] * len(mesh.polygons)
        mesh.polygons.foreach_get("material_index", slot_of_face)
        mesh.materials.clear()  # sets every face to slot 0
        for mat_name in assign_materials:
            mesh.materials.append(bpy.data.materials[mat_name])
        mesh.polygons.foreach_set("material_index", [min(i, len(assign_materials) - 1) for i in slot_of_face])
        mesh.update()

    # 5. Move to target collection
    if target_collection:
        col = _get_or_create_collection(target_collection)
        if obj.name not in col.objects:
            for c in list(obj.users_collection):
                c.objects.unlink(obj)
            col.objects.link(obj)

    if new_name:
        obj.name = mesh.name = new_name
    out = {"object": obj.name, "verts": len(mesh.vertices), "faces": len(mesh.polygons), "bounds_m": _world_box(obj),
           "location": [round(v, 4) for v in obj.matrix_world.translation]}
    if notes:
        out["notes"] = notes
    return out
