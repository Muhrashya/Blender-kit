# audit_anim.py - checks actions (Blender 3/4/5 slotted): fps, duration, loop closure, root drift. Prints JSON.
import bpy, json, math

LOOP_SUFFIX = "_loop"       # actions whose name ends with this must close
TOLERANCE = 0.005           # share of the movement that may be missing at the end
ROOT_BONE = None            # e.g. "root"; None = skip root drift check

def iter_fcurves(act):
    if hasattr(act, "fcurves"):
        return list(act.fcurves)
    out = []
    for layer in getattr(act, "layers", []):
        for strip in getattr(layer, "strips", []):
            for cb in getattr(strip, "channelbags", []):
                out.extend(getattr(cb, "fcurves", []))
    return out

sc = bpy.context.scene
res = {"fps": sc.render.fps, "actions": []}
for a in bpy.data.actions:
    f0, f1 = a.frame_range
    fcs = iter_fcurves(a)
    row = {
        "action": a.name, "frame_start": f0, "frame_end": f1,
        "frames": int(f1 - f0) + 1, "duration_s": round((f1 - f0) / sc.render.fps, 3),
        "fcurves": len(fcs),
    }
    if a.name.endswith(LOOP_SUFFIX):
        bad = []
        for fc in fcs:
            d = abs(fc.evaluate(f0) - fc.evaluate(f1))
            if "rotation_euler" in fc.data_path:  # whole turns of a wheel end where they began
                d = abs((d + math.pi) % (2 * math.pi) - math.pi)
            values = [k.co.y for k in fc.keyframe_points] or [0.0]
            if d > TOLERANCE * (max(values) - min(values)) + 1e-5:
                bad.append({"channel": f"{fc.data_path}[{fc.array_index}]", "diff": round(d, 4)})
        row["loop_open_channels"] = bad[:20]
        row["loop_closed"] = (len(fcs) > 0) and (not bad)
    if ROOT_BONE:
        p = f'pose.bones["{ROOT_BONE}"].location'
        drift = [round(fc.evaluate(f1) - fc.evaluate(f0), 4) for fc in fcs if fc.data_path == p]
        row["root_location_drift_xyz"] = drift
    res["actions"].append(row)
res["pass"] = all(r.get("loop_closed", True) for r in res["actions"]) and len(res["actions"]) > 0
print(json.dumps(res, indent=2))
print("AUDIT_PASS=" + str(res["pass"]))
