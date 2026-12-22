# camera_rig.py - script mode: makes the shot cameras from the SHOTS list. Prints JSON.
# With the MCP call the camera_shot tool instead; both run the same code (kit_camera_shot in blender_kit_ops.py).
# Every key is a parameter of camera_shot: subject, size, angle, side, lens, move, amount, ease, hold, frames,
# location, look_at, location_end, look_at_end, points, fstop, focus, shake, roll_deg.
import importlib.util, json, pathlib
import bpy

SCRIPTS = ""        # folder of blender_kit_ops.py; empty = next to this file, else docs/blender/scripts
RESOLUTION, FPS = (1920, 1080), 24      # the picture shape comes first: shots are framed for it
SHOTS = [
    {"name": "CAM_Shot01", "size": "wide", "side": "three_quarter", "move": "static", "lens": 35, "frames": [1, 48]},
    {"name": "CAM_Shot02", "size": "medium", "side": "front", "move": "push_in", "lens": 50, "frames": [49, 144]},
]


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
    ops = load_ops()
    r = bpy.context.scene.render
    r.resolution_x, r.resolution_y, r.fps = RESOLUTION[0], RESOLUTION[1], FPS
    built = [ops.kit_camera_shot(**s) for s in SHOTS]
    print(json.dumps({"built": built, "timeline": ops.kit_camera_shot(action="list")}, indent=2, default=str))
