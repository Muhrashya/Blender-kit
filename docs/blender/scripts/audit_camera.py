# audit_camera.py - script mode: measures every shot at its start, middle and end. Prints JSON and AUDIT_PASS.
# Subject in frame, big enough, not hidden, level horizon, clip planes, camera really moves, no holes in the timeline.
# With the MCP call camera_shot(action="audit", name="all") instead; both run the same code.
import importlib.util, json, pathlib
import bpy

SCRIPTS = ""        # folder of blender_kit_ops.py; empty = next to this file, else docs/blender/scripts
SHOT = "all"        # or one camera name


def load_ops():
    here = pathlib.Path(bpy.path.abspath(globals().get("__file__", ""))).parent
    for folder in (pathlib.Path(SCRIPTS or "."), here, here.parent, pathlib.Path("docs/blender/scripts")):
        f = folder / "blender_kit_ops.py"
        if f.is_file():
            spec = importlib.util.spec_from_file_location("blender_kit_ops", f)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
    raise FileNotFoundError("blender_kit_ops.py not found: set SCRIPTS to its folder")


if __name__ == "__main__":
    out = load_ops().kit_camera_shot(action="audit", name=SHOT)
    print(json.dumps(out, indent=2, default=str))
    print("AUDIT_PASS=" + str(bool(out.get("pass"))))
