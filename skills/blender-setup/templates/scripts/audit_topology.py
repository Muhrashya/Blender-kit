# audit_topology.py - defect MAP of the BASE mesh (what you edit, not the evaluated mesh). Prints JSON.
# Context-free by default (SELECT_DEFECTS = False, resolves explicit TARGET/TARGETS or visible scene mesh).
import bpy, bmesh, json, math, statistics
from mathutils import Vector, kdtree

TARGET = None              # single object name, or None
TARGETS = []               # optional list of object names
ARMATURE = None            # armature object name (enables joint checks), or None
TARGET_MODE = "game_realtime"  # "game_realtime" | "film_cinematic"
JOINT_RADIUS_EDGES = 3.0   # [START] joint zone radius = this x median edge length, at least 4.5 % of the size
THIN_RATIO = 4.0           # [START] quad longest/shortest edge ratio flagged above this
SPIKE_RATIO = 3.0          # [START] edge length vs median flagged above this (or below 1/this)
NONPLANAR = 0.05           # [START] max vertex distance from face plane / mean edge length
SYMMETRIC = False          # True: check X mirror symmetry (local space)
SYM_TOL = 1e-3
SELECT_DEFECTS = False     # False by default so parallel agents never mutate viewport selection
LIMIT = 30                 # max indices listed per defect

if TARGET and TARGET in bpy.data.objects:
    obj = bpy.data.objects[TARGET]
elif TARGETS and TARGETS[0] in bpy.data.objects:
    obj = bpy.data.objects[TARGETS[0]]
elif bpy.context.view_layer.objects.active and bpy.context.view_layer.objects.active.type == "MESH":
    obj = bpy.context.view_layer.objects.active
else:
    obj = next((o for o in bpy.context.scene.objects if o.type == "MESH" and o.visible_get()), None)

if obj is None or obj.type != "MESH":
    raise RuntimeError("select or name a mesh object")
me = obj.data
bm = bmesh.new()
bm.from_mesh(me)
bm.verts.ensure_lookup_table(); bm.edges.ensure_lookup_table(); bm.faces.ensure_lookup_table()
bm.normal_update()

lengths = [e.calc_length() for e in bm.edges]
med = statistics.median(lengths) if lengths else 0.0

ngons = [f.index for f in bm.faces if len(f.verts) > 4]
tris = [f.index for f in bm.faces if len(f.verts) == 3]
curved_angle_rad = math.radians(2.5)
curved_surface_tris = [
    f.index for f in bm.faces
    if len(f.verts) == 3 and any(len(e.link_faces) == 2 and e.calc_face_angle(0.0) > curved_angle_rad for e in f.edges)
]
nonplanar, thin = [], []
for f in bm.faces:
    if len(f.verts) != 4:
        continue
    vs = [v.co for v in f.verts]
    n = (vs[2] - vs[0]).cross(vs[3] - vs[1])
    if n.length < 1e-12:
        nonplanar.append(f.index)
        continue
    n.normalize()
    c = sum(vs, Vector()) / 4
    el = [e.calc_length() for e in f.edges]
    mean_el = sum(el) / 4
    if mean_el > 0 and max(abs(n.dot(v - c)) for v in vs) / mean_el > NONPLANAR:
        nonplanar.append(f.index)
    if min(el) > 0 and max(el) / min(el) > THIN_RATIO:
        thin.append(f.index)

interior = [v for v in bm.verts if not v.is_boundary and v.link_edges]
poles3 = [v.index for v in interior if len(v.link_edges) == 3]
poles5 = [v.index for v in interior if len(v.link_edges) == 5]
poles6p = [v.index for v in interior if len(v.link_edges) >= 6]
spikes = [e.index for e in bm.edges if med > 0 and (e.calc_length() > SPIKE_RATIO * med or e.calc_length() < med / SPIKE_RATIO)]

closed = bool(bm.edges) and all(e.is_manifold for e in bm.edges)
all_quads = all(len(f.verts) == 4 for f in bm.faces)
pole_balance = sum(4 - len(v.link_edges) for v in bm.verts) if closed and all_quads else None

joint_report = None
if ARMATURE and ARMATURE in bpy.data.objects:
    arm = bpy.data.objects[ARMATURE]
    joints = [arm.matrix_world @ b.head_local for b in arm.data.bones if b.parent]
    inv = obj.matrix_world.inverted()
    joints = [inv @ j for j in joints]
    rad = max(JOINT_RADIUS_EDGES * med, 0.045 * max(max(c[i] for c in obj.bound_box) - min(c[i] for c in obj.bound_box) for i in range(3)))   # 8 cm on a person
    near = lambda p: any((p - j).length <= rad for j in joints)
    # parts that hang on one single bone (armour, robots) do not bend: poles and triangles are fine there
    lay, owner = bm.verts.layers.deform.active, {}
    for v in bm.verts:
        w = {g: x for g, x in v[lay].items() if x > 0.0} if lay else {}
        top = max(w, key=w.get) if w else None
        owner[v.index] = top if top is not None and w[top] > 0.98 * sum(w.values()) else None
    stiff_f = {f.index for f in bm.faces if owner[f.verts[0].index] is not None and len({owner[v.index] for v in f.verts}) == 1}
    stiff_v = {v.index for v in bm.verts if v.link_faces and all(f.index in stiff_f for f in v.link_faces)}
    joint_report = {
        "joints_checked": len(joints), "radius": round(rad, 5),
        "poles_near_joints": [i for i in poles3 + poles5 + poles6p if i not in stiff_v and near(bm.verts[i].co)][:LIMIT],
        "tris_near_joints": [i for i in tris if i not in stiff_f and near(bm.faces[i].calc_center_median())][:LIMIT],
        "ngons_near_joints": [i for i in ngons if near(bm.faces[i].calc_center_median())][:LIMIT],
    }

sym_report = None
if SYMMETRIC:
    kd = kdtree.KDTree(len(bm.verts))
    for v in bm.verts:
        kd.insert(v.co, v.index)
    kd.balance()
    unmatched = [v.index for v in bm.verts if v.co.x > SYM_TOL and kd.find(Vector((-v.co.x, v.co.y, v.co.z)))[2] > SYM_TOL]
    off_plane = [v.index for v in bm.verts if 0 < abs(v.co.x) < SYM_TOL]
    sym_report = {"mirror_unmatched_verts": unmatched[:LIMIT], "count_unmatched": len(unmatched),
                  "center_verts_off_plane": off_plane[:LIMIT], "count_off_plane": len(off_plane)}

res = {
    "object": obj.name, "target_mode": TARGET_MODE, "faces": len(bm.faces), "tris_faces": len(tris), "ngons": len(ngons),
    "median_edge_length": round(med, 5),
    "counts": {"ngons": len(ngons), "tri_faces": len(tris), "curved_surface_tris": len(curved_surface_tris),
               "nonplanar_quads": len(nonplanar), "thin_quads": len(thin),
               "poles_3": len(poles3), "poles_5": len(poles5), "poles_6plus": len(poles6p), "density_spikes": len(spikes)},
    "indices": {"ngons": ngons[:LIMIT], "tri_faces": tris[:LIMIT], "curved_surface_tris": curved_surface_tris[:LIMIT],
                "nonplanar_quads": nonplanar[:LIMIT], "thin_quads": thin[:LIMIT],
                "poles_5": poles5[:LIMIT], "poles_6plus": poles6p[:LIMIT], "density_spike_edges": spikes[:LIMIT]},
    "closed_manifold": closed, "all_quads": all_quads,
    "pole_balance_sum_4_minus_valence": pole_balance,
    "pole_balance_note": "For a closed all-quad mesh this sum = 4 x Euler characteristic, so it must be a multiple of 8 (8 for a sphere-like mesh). Otherwise the mesh is not a clean closed quad mesh.",
    "pole_balance_multiple_of_8": (pole_balance % 8 == 0) if pole_balance is not None else None,
    "joints": joint_report, "symmetry": sym_report,
}

if SELECT_DEFECTS:
    bad_faces = set(ngons) | set(nonplanar) | set(thin)
    bad_verts = set(poles6p)
    if joint_report:
        bad_verts |= set(joint_report["poles_near_joints"])
        bad_faces |= set(joint_report["tris_near_joints"]) | set(joint_report["ngons_near_joints"])
    for p in me.polygons:
        p.select = p.index in bad_faces
    for v in me.vertices:
        v.select = v.index in bad_verts
    me.update()
    res["selected_for_user"] = {"faces": len(bad_faces), "verts": len(bad_verts)}
bm.free()
print(json.dumps(res, indent=2))
