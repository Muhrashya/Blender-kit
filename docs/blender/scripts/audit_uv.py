# audit_uv.py - context-free UV coverage and texel density per mesh. Prints JSON.
import bpy, bmesh, json, math

TEXTURE_PX = 1024         # texture size this object will use
TARGET_DENSITY = 0        # px per meter from config.md; 0 = only report it
TOLERANCE = 0.20          # +-20 percent
TARGETS = []              # Explicit list of object names, "SELECTED", or [] = all visible meshes

if TARGETS == "SELECTED":
    objs = [o for o in bpy.context.selected_objects if o.type == "MESH"]
elif isinstance(TARGETS, (list, tuple)) and len(TARGETS) > 0:
    objs = [bpy.data.objects[n] for n in TARGETS if n in bpy.data.objects and bpy.data.objects[n].type == "MESH"]
else:
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH" and o.visible_get()]

out = []
for obj in objs:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    uv = bm.loops.layers.uv.active
    if uv is None:
        out.append({"object": obj.name, "has_uv": False, "pass": False, "failed": ["no_uv"]})
        bm.free()
        continue
    s = obj.matrix_world.to_scale()
    world_area = 0.0
    uv_area = 0.0
    outside = 0
    for f in bm.faces:
        world_area += f.calc_area() * abs(s.x * s.y * s.z) ** (2.0 / 3.0)
        pts = [l[uv].uv.copy() for l in f.loops]
        outside += sum(1 for p in pts if min(p) < -1e-3 or max(p) > 1.001)
        a = 0.0
        for i in range(len(pts)):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % len(pts)]
            a += x1 * y2 - x2 * y1
        uv_area += abs(a) * 0.5
    bm.free()
    density = TEXTURE_PX * math.sqrt(uv_area / world_area) if world_area > 0 and uv_area > 0 else 0
    dense_ok = not TARGET_DENSITY or TARGET_DENSITY * (1 - TOLERANCE) <= density <= TARGET_DENSITY * (1 + TOLERANCE)
    failed = ([] if dense_ok else ["texel_density_out_of_tolerance"]) + (["uv_out_of_0_1_bounds"] if outside else [])
    out.append({
        "object": obj.name, "has_uv": True, "uv_area_sum": round(uv_area, 4),
        "world_area_m2": round(world_area, 4), "texel_density_px_per_m": round(density, 1),
        "target": TARGET_DENSITY or None, "out_of_bounds_uvs": outside, "pass": not failed, "failed": failed,
    })
print(json.dumps(out, indent=2))
print("AUDIT_PASS=" + str(bool(out) and all(x["pass"] for x in out)))
