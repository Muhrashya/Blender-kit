"""Theme gallery: one toy scene built with the kit's own tools (primitives, modifier recipes, sculpt strokes),
rendered in all 8 themes with look_apply_theme, then put on one labelled sheet (docs/images/theme-gallery.png).

Run with Blender's Python (or the bpy module):
    blender --background --factory-startup --python tools/make_theme_gallery.py -- --out /tmp/gallery
    python tools/make_theme_gallery.py --out /tmp/gallery          # with the bpy pip module
THEMES=cartoon,pixel re-renders only those tiles. The sheet needs Pillow; without it the tiles are still written.
"""
import os, sys, math, json, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "mcp", "blender_kit_mcp"))
import bpy
from mathutils import Vector
from handlers import NATIVE_HANDLER_MAP as H

OUT = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else os.path.join(os.getcwd(), "gallery")
SIZE = 320
os.makedirs(OUT, exist_ok=True)
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)
sc = bpy.context.scene


def mat(name, rgb, rough=0.5, metal=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = [n for n in m.node_tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled"][0]
    b.inputs["Base Color"].default_value = (*rgb, 1.0)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    m.diffuse_color = (*rgb, 1.0)
    return m


def give(name, m):
    ob = bpy.data.objects[name]
    ob.data.materials.clear()
    ob.data.materials.append(m)
    return ob


# --- build: blockout with primitives, shape with modifiers, sculpt the rock
H["kit_create_primitive"](name="SM_Ground", shape="cylinder", size=(5.0, 5.0, 0.15), segments=48, location=(0, 0, -0.15))
H["kit_create_primitive"](name="SM_Body", shape="cylinder", size=(0.9, 0.9, 1.8), segments=24, location=(0, 0, 0.35))
H["kit_modifier"](obj_name="SM_Body", action="recipe", recipe="smooth")
H["kit_create_primitive"](name="SM_Nose", shape="cone", size=(0.9, 0.9, 0.8), segments=24, location=(0, 0, 2.15))
H["kit_create_primitive"](name="SM_Window", shape="sphere", size=(0.38, 0.38, 0.38), segments=16, location=(0, -0.38, 1.55))
H["kit_create_primitive"](name="SM_Fin", shape="box", size=(0.12, 0.55, 0.7), location=(0, -0.62, 0.3))
fin = bpy.data.objects["SM_Fin"]
H["kit_modifier"](obj_name="SM_Fin", action="recipe", recipe="array_ring", count=3, center=[0, 0, 0.3])
for name in ("SM_Body", "SM_Nose", "SM_Window"):
    bpy.data.objects[name].data.polygons.foreach_set("use_smooth", [True] * len(bpy.data.objects[name].data.polygons))
H["kit_create_primitive"](name="SM_Rock", shape="sphere", size=(1.1, 0.9, 0.75), segments=20, location=(1.55, 0.35, -0.1))
H["kit_sculpt"](obj_name="SM_Rock", op="remesh", voxel_size=0.035)
H["kit_sculpt"](obj_name="SM_Rock", op="noise", strength=0.9, radius=0.35, seed=4)
H["kit_sculpt"](obj_name="SM_Rock", op="flatten", points=[[1.55, 0.35, 0.65]], radius=0.45, strength=0.8)
H["kit_sculpt"](obj_name="SM_Rock", op="crease", points=[[1.2, 0.0, 0.35], [1.9, -0.1, 0.25]], radius=0.12, strength=0.7)
H["kit_create_primitive"](name="SM_Coin", shape="cylinder", size=(0.45, 0.45, 0.08), segments=24, location=(-1.35, -0.4, 0.55), rotation_deg=(90, 0, 25))
give("SM_Ground", mat("MAT_Grass", (0.25, 0.55, 0.22), 0.9))
give("SM_Body", mat("MAT_Hull", (0.9, 0.88, 0.82), 0.35))
give("SM_Nose", mat("MAT_Red", (0.85, 0.12, 0.1), 0.4))
give("SM_Fin", bpy.data.materials["MAT_Red"])
give("SM_Window", mat("MAT_Glass", (0.15, 0.45, 0.9), 0.1))
give("SM_Rock", mat("MAT_Stone", (0.45, 0.43, 0.42), 0.85))
give("SM_Coin", mat("MAT_Gold", (1.0, 0.72, 0.18), 0.25, 1.0))

# camera + world
cam_d = bpy.data.cameras.new("CAM"); cam_d.lens = 50
cam = bpy.data.objects.new("CAM_Gallery", cam_d); sc.collection.objects.link(cam)
cam.location = (5.2, -6.8, 3.6)
d = Vector((0.1, 0.0, 0.85)) - cam.location
cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
sc.camera = cam
world = bpy.data.worlds.new("W"); world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.62, 0.72, 0.85, 1.0)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.6
sc.world = world
H["kit_theme_look"](theme="realistic", lights=True, render=False)
H["kit_theme_look"](action="remove")
sc.eevee.taa_render_samples = 16

themes = ["realistic", "stylized", "lowpoly", "voxel", "cartoon", "anime", "comic", "pixel"]
all_themes = list(themes)
if os.environ.get("THEMES"):
    themes = os.environ["THEMES"].split(",")
shape_recipe = {"lowpoly": "lowpoly_facets", "voxel": "voxelize"}
meshes = [o.name for o in sc.objects if o.type == "MESH"]
times = {}
for th in themes:
    t0 = time.time()
    sc.render.resolution_x = sc.render.resolution_y = SIZE
    sc.render.resolution_percentage = 100
    added = []
    if th in shape_recipe:
        for n in meshes:
            if n == "SM_Ground":
                continue
            r = H["kit_modifier"](obj_name=n, action="recipe", recipe=shape_recipe[th], count=12)
            added += [(n, a["name"]) for a in r.get("added", [])]
    bg = sc.world.node_tree.nodes["Background"].inputs["Strength"]
    bg.default_value = 0.6  # a darker fill reads as daylight under AgX
    look = H["kit_theme_look"](theme=th, pixel_size=96, engine="CYCLES" if th == "realistic" else None)
    if th == "realistic":
        sc.cycles.samples = 48
        sc.cycles.use_denoising = True
        sc.cycles.device = "CPU"
    sc.render.filepath = os.path.join(OUT, f"{th}.png")
    bpy.ops.render.render(write_still=True)
    times[th] = round(time.time() - t0, 1)
    print("rendered", th, times[th], "s", json.dumps(look.get("render", {})))
    H["kit_theme_look"](action="remove")
    for n, mname in added:
        ob = bpy.data.objects[n]
        ob.modifiers.remove(ob.modifiers[mname])
    for n in meshes:  # back to smooth for the next theme (flat themes turned it off)
        if n not in ("SM_Ground", "SM_Fin"):
            o = bpy.data.objects[n]
            o.data.polygons.foreach_set("use_smooth", [True] * len(o.data.polygons))

# contact sheet: 4 x 2, straight from the PNG files (Pillow), labels on each tile
try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    print("Pillow not installed: tiles written, no sheet")
else:
    sheet = Image.new("RGB", (SIZE * 4, SIZE * 2))
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", 22)
    except OSError:
        font = ImageFont.load_default()
    for i, th in enumerate(all_themes):
        tile = Image.open(os.path.join(OUT, f"{th}.png")).convert("RGB")
        if tile.size != (SIZE, SIZE):
            tile = tile.resize((SIZE, SIZE), Image.NEAREST)  # pixel theme: nearest-neighbour only
        x, y = (i % 4) * SIZE, (i // 4) * SIZE
        sheet.paste(tile, (x, y))
        w = draw.textlength(th, font=font)
        draw.rounded_rectangle([x + 10, y + 10, x + 30 + w, y + 44], radius=8, fill=(18, 18, 24))
        draw.text((x + 20, y + 13), th, fill=(255, 255, 255), font=font)
    sheet.save(os.path.join(OUT, "theme-gallery.png"))
print("GALLERY_DONE", json.dumps(times))
