# run_tool.py - script mode: run any kit tool without the MCP. Edit CALLS, run in Blender, copy the printed JSON back.
# Blender > Scripting: open this file from docs/blender/scripts and press Run. Without a window:
#   blender -b scene.blend --python docs/blender/scripts/run_tool.py
# Tool names here are the native ones (kit_*): the MCP tool scene_light_rig is kit_light_rig, camera_shot is
# kit_camera_shot, sim_setup is kit_sim, hair_groom is kit_hair, anim_face is kit_face, render_output is
# kit_render_output, look is kit_look, mesh_modifier is kit_modifier. TOOLS = True prints all of them.
import importlib.util, json, pathlib
import bpy

SCRIPTS = ""        # folder of blender_kit_ops.py; empty = next to this file, else docs/blender/scripts
TOOLS = False
SAVE = False        # True: save the .blend after the calls
CALLS = [
    ("kit_light_rig", {"preset": "three_point"}),
    ("kit_camera_shot", {"name": "CAM_Shot01", "size": "full", "move": "push_in", "frames": [1, 72]}),
    ("kit_look", {"mode": "shots"}),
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
    if TOOLS:
        print("\n".join(sorted(ops.NATIVE_HANDLER_MAP)))
    good = True
    for name, params in CALLS:
        result = ops.NATIVE_HANDLER_MAP[name](**params)
        good = good and "error" not in result
        print(f"--- {name}\n{json.dumps(result, indent=1, default=str)}")
    if SAVE and bpy.data.filepath:
        bpy.ops.wm.save_mainfile()
    print("ALL_CALLS_OK=" + str(good))
