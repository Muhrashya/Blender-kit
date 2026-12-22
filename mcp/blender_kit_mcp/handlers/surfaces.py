"""
Surfaces of real things as procedural materials: metal, wood, stone, glass, water, skin, cloth, food, light.
Patterns are sized in metres (a brick stays 25 cm on a wall and on a tower), work in EEVEE and Cycles, and need no UVs.
"""
import math
from typing import Any, Dict, List, Optional, Tuple

try:
    import bpy
    from mathutils import Vector
except ImportError:
    bpy = None
    Vector = None

try:
    from .film_scene import _fs_color
    from .node_graphs import _resolve_socket, kit_bake_maps
except ImportError:
    from film_scene import _fs_color
    from node_graphs import _resolve_socket, kit_bake_maps


# col, col2: main and second colour | mix: how they are mixed | size: size of the pattern in metres
# rough: lowest and highest roughness | bump: depth of the relief (0-1) | fine: size of the small grain in metres
_SF: Dict[str, Dict[str, Any]] = {
    # metal
    "metal_steel": {"group": "metal", "col": "#B4B8BD", "col2": "#8E949B", "mix": "noise", "size": 0.4, "rough": (0.24, 0.42), "metal": 1.0, "bump": 0.05, "fine": 0.004},
    "brushed_steel": {"group": "metal", "col": "#B9BCC0", "col2": "#A4A8AD", "mix": "brushed", "size": 0.0025, "rough": (0.22, 0.44), "metal": 1.0, "bump": 0.06},
    "chrome": {"group": "metal", "col": "#D9DCE0", "rough": (0.03, 0.06), "metal": 1.0, "size": 0.5},
    "aluminium": {"group": "metal", "col": "#CDD0D3", "col2": "#BABDC1", "mix": "noise", "size": 0.3, "rough": (0.32, 0.46), "metal": 1.0, "bump": 0.05, "fine": 0.0015},
    "gold_trim": {"group": "metal", "col": "#F2C14E", "col2": "#D99A2B", "mix": "noise", "size": 0.12, "rough": (0.14, 0.3), "metal": 1.0, "bump": 0.03, "fine": 0.004},
    "copper": {"group": "metal", "col": "#C9764A", "col2": "#9A4F2E", "mix": "noise", "size": 0.12, "rough": (0.2, 0.4), "metal": 1.0, "bump": 0.04, "fine": 0.004},
    "bronze_old": {"group": "metal", "col": "#7A5A34", "col2": "#4F8272", "mix": "patches", "size": 0.12, "cover": 0.4, "rough": (0.3, 0.8), "metal": 1.0, "metal2": 0.0, "bump": 0.15, "fine": 0.006},
    "iron_rusty": {"group": "metal", "col": "#5E6064", "col2": "#7A3B1C", "col3": "#B5622B", "mix": "patches", "size": 0.18, "cover": 0.55, "rough": (0.38, 0.95), "metal": 1.0, "metal2": 0.0, "bump": 0.3, "fine": 0.005},
    "painted_metal": {"group": "metal", "col": "#2F6DA8", "col2": "#6B6E72", "mix": "patches", "size": 0.09, "cover": 0.16, "rough": (0.34, 0.6), "metal": 0.0, "metal2": 1.0, "bump": 0.2, "fine": 0.006, "sharp": 0.95},
    "car_paint": {"group": "metal", "col": "#A31621", "rough": (0.32, 0.36), "metal": 0.45, "coat": 1.0, "size": 0.5, "flakes": 0.0012},
    # wood
    "wood_warm": {"group": "wood", "col": "#A8713F", "col2": "#6E4121", "mix": "wood", "size": 0.03, "rough": (0.42, 0.68), "bump": 0.18},
    "wood_dark": {"group": "wood", "col": "#5A3620", "col2": "#2E1A0F", "mix": "wood", "size": 0.03, "rough": (0.32, 0.56), "bump": 0.15},
    "wood_light": {"group": "wood", "col": "#D9B98A", "col2": "#B98F5C", "mix": "wood", "size": 0.035, "rough": (0.45, 0.7), "bump": 0.14},
    "bark": {"group": "wood", "col": "#5B4635", "col2": "#2C211A", "mix": "bark", "size": 0.05, "rough": (0.85, 1.0), "bump": 0.9},
    # stone, building, ground
    "stone_slate": {"group": "stone", "col": "#6B6F75", "col2": "#474B52", "mix": "noise", "size": 0.35, "rough": (0.7, 0.95), "bump": 0.45, "fine": 0.02},
    "marble": {"group": "stone", "col": "#EDEBE6", "col2": "#6F747C", "mix": "veins", "size": 0.6, "rough": (0.08, 0.2), "sss": 0.05, "sss_m": 0.01},
    "concrete": {"group": "stone", "col": "#A3A19C", "col2": "#83817C", "mix": "noise", "size": 0.7, "rough": (0.72, 0.95), "bump": 0.22, "fine": 0.012},
    "brick": {"group": "stone", "col": "#9A4A35", "col2": "#7A3527", "col3": "#B9B2A6", "mix": "brick", "size": 0.25, "rough": (0.8, 0.98), "bump": 0.7, "fine": 0.01},
    "plaster": {"group": "stone", "col": "#E6E0D4", "col2": "#D3CBBB", "mix": "noise", "size": 1.2, "rough": (0.8, 0.95), "bump": 0.12, "fine": 0.008},
    "asphalt": {"group": "stone", "col": "#3C3D40", "col2": "#55565A", "mix": "noise", "size": 0.9, "rough": (0.75, 0.95), "bump": 0.5, "fine": 0.009},
    "sand": {"group": "stone", "col": "#D9BE8C", "col2": "#C2A06B", "mix": "ripples", "size": 0.12, "rough": (0.85, 1.0), "bump": 0.4, "fine": 0.003},
    "dirt": {"group": "stone", "col": "#6A4E37", "col2": "#46321F", "mix": "noise", "size": 0.3, "rough": (0.85, 1.0), "bump": 0.6, "fine": 0.015},
    "cracked_earth": {"group": "stone", "col": "#B08D67", "col2": "#3A2A1C", "mix": "cracks", "size": 0.18, "rough": (0.85, 1.0), "bump": 0.9, "fine": 0.01},
    "snow": {"group": "stone", "col": "#F3F7FC", "col2": "#DDE8F5", "mix": "noise", "size": 0.5, "rough": (0.5, 0.75), "bump": 0.35, "fine": 0.02, "sss": 0.25, "sss_m": 0.02},
    # clear things
    "glass": {"group": "clear", "col": "#FFFFFF", "rough": (0.0, 0.0), "trans": 1.0, "ior": 1.5, "size": 0.5},
    "frosted_glass": {"group": "clear", "col": "#F4F8FA", "rough": (0.28, 0.4), "trans": 1.0, "ior": 1.45, "size": 0.05, "bump": 0.06, "fine": 0.002},
    "window": {"group": "clear", "col": "#EAF4F6", "thin": True, "size": 0.5},
    "water": {"group": "clear", "col": "#D8F0F2", "rough": (0.0, 0.03), "trans": 1.0, "ior": 1.333, "size": 0.35, "mix": "waves", "bump": 0.2},
    "ice": {"group": "clear", "col": "#D5ECF7", "col2": "#FFFFFF", "mix": "veins", "size": 0.25, "rough": (0.05, 0.35), "trans": 0.85, "ior": 1.31, "bump": 0.25, "fine": 0.03},
    "jelly": {"group": "clear", "col": "#E23B4E", "rough": (0.08, 0.14), "trans": 0.7, "ior": 1.36, "sss": 0.3, "sss_m": 0.03, "size": 0.2},
    # made by people
    "plastic": {"group": "made", "col": "#D9382E", "rough": (0.22, 0.32), "size": 0.3, "bump": 0.02, "fine": 0.001},
    "plastic_matte": {"group": "made", "col": "#3A3D42", "rough": (0.5, 0.62), "size": 0.3, "bump": 0.08, "fine": 0.0008},
    "rubber": {"group": "made", "col": "#1C1D1F", "col2": "#2A2B2E", "mix": "noise", "size": 0.15, "rough": (0.65, 0.88), "bump": 0.1, "fine": 0.002},
    "ceramic": {"group": "made", "col": "#F0ECE4", "rough": (0.06, 0.12), "coat": 0.6, "size": 0.2, "bump": 0.02, "fine": 0.03},
    "paper": {"group": "made", "col": "#F2EDE1", "col2": "#E6DECB", "mix": "noise", "size": 0.1, "rough": (0.85, 0.95), "bump": 0.06, "fine": 0.0006},
    "cardboard": {"group": "made", "col": "#B78E5E", "col2": "#A47C4D", "mix": "noise", "size": 0.08, "rough": (0.85, 0.98), "bump": 0.1, "fine": 0.0012},
    # cloth
    "cotton": {"group": "cloth", "col": "#5B7FA6", "mix": "weave", "size": 0.0012, "rough": (0.85, 0.98), "bump": 0.35, "sheen": 0.1},
    "denim": {"group": "cloth", "col": "#2B4570", "col2": "#5F7596", "mix": "twill", "size": 0.0016, "rough": (0.85, 0.98), "bump": 0.45, "sheen": 0.08},
    "wool": {"group": "cloth", "col": "#B7472A", "mix": "knit", "size": 0.008, "rough": (0.9, 1.0), "bump": 1.0, "sheen": 0.35},
    "velvet": {"group": "cloth", "col": "#5C0F2B", "rough": (0.9, 1.0), "sheen": 1.0, "size": 0.15, "bump": 0.1, "fine": 0.0008},
    "silk": {"group": "cloth", "col": "#C9A0B8", "mix": "brushed", "size": 0.0008, "rough": (0.26, 0.4), "sheen": 0.4, "aniso": 0.6, "bump": 0.03},
    "leather": {"group": "cloth", "col": "#6B3E23", "col2": "#4A2816", "mix": "grain", "size": 0.004, "rough": (0.38, 0.62), "bump": 0.4},
    # living things
    "skin": {"group": "living", "col": "#D9A184", "col2": "#CE8D74", "mix": "blotches", "size": 0.05, "rough": (0.36, 0.52), "bump": 0.15, "fine": 0.0012, "sss": 0.2, "sss_m": 0.008, "sss_rgb": (1.0, 0.35, 0.2)},
    "scales": {"group": "living", "col": "#4E7A45", "col2": "#26402A", "mix": "scales", "size": 0.02, "rough": (0.3, 0.5), "bump": 0.7},
    "foliage_leaf": {"group": "living", "col": "#4F8F3A", "col2": "#2F6426", "mix": "noise", "size": 0.08, "rough": (0.42, 0.62), "bump": 0.15, "fine": 0.006, "sss": 0.15, "sss_m": 0.004},
    "grass": {"group": "living", "col": "#5E8B34", "col2": "#3C6423", "mix": "noise", "size": 0.8, "rough": (0.75, 0.95), "bump": 0.6, "fine": 0.02},
    "moss": {"group": "living", "col": "#5B7326", "col2": "#33491A", "mix": "noise", "size": 0.12, "rough": (0.9, 1.0), "bump": 0.9, "fine": 0.006, "sheen": 0.5},
    # food
    "bread": {"group": "food", "col": "#C98A45", "col2": "#8A4F20", "mix": "blotches", "size": 0.06, "rough": (0.6, 0.85), "bump": 0.35, "fine": 0.004, "sss": 0.08, "sss_m": 0.004},
    "chocolate": {"group": "food", "col": "#4B2A1A", "col2": "#3A1F12", "mix": "noise", "size": 0.05, "rough": (0.28, 0.42), "bump": 0.05, "fine": 0.004, "sss": 0.05, "sss_m": 0.002},
    "fruit": {"group": "food", "col": "#C6281F", "col2": "#D0471F", "mix": "blotches", "size": 0.07, "rough": (0.2, 0.34), "coat": 0.25, "bump": 0.04, "fine": 0.002, "sss": 0.12, "sss_m": 0.004},
    "meat": {"group": "food", "col": "#8E3A2E", "col2": "#D9A08F", "mix": "veins", "size": 0.04, "rough": (0.25, 0.5), "bump": 0.25, "fine": 0.004, "sss": 0.15, "sss_m": 0.004},
    # things that glow
    "glow": {"group": "light", "col": "#FFE94A", "rough": (1.0, 1.0), "emit": 1.0, "flat": True, "size": 0.3},  # shows exactly its colour, day and night
    "crystal_glow": {"group": "light", "col": "#5CC8F2", "rough": (0.05, 0.15), "trans": 0.6, "ior": 1.6, "emit": 2.0, "size": 0.3},
    "neon": {"group": "light", "col": "#FF2D78", "rough": (0.3, 0.3), "emit": 12.0, "size": 0.3},
    "screen": {"group": "light", "col": "#BFD9FF", "rough": (0.1, 0.15), "emit": 3.0, "size": 0.3},
    "lava": {"group": "light", "col": "#1E1512", "col2": "#FF5A0A", "mix": "cracks", "size": 0.35, "rough": (0.8, 1.0), "bump": 0.8, "fine": 0.03, "emit_cracks": 14.0},
    "hologram": {"group": "light", "col": "#37D0FF", "holo": True, "emit": 2.5, "size": 0.012},
    # own values
    "stylized_pbr": {"group": "own", "col": None, "mix": "noise", "size": 0.35, "rough": None},
}


class _SfNodes:
    """Small helper that places nodes in columns and links by socket name."""

    def __init__(self, nt):
        self.nt, self.x = nt, -1500

    def add(self, kind: str, y: int = 0, **props):
        n = self.nt.nodes.new(kind)
        n.location = (self.x, y)
        self.x += 40
        for k, v in props.items():
            setattr(n, k, v)
        return n

    def put(self, sock, value):
        if hasattr(value, "is_output"):
            self.nt.links.new(value, sock)
        elif sock.type == "RGBA" and len(tuple(value)) == 3:
            sock.default_value = (*value, 1.0)
        else:
            sock.default_value = value

    def math(self, op: str, a, b=None, clamp: bool = False):
        n = self.add("ShaderNodeMath", -300, operation=op, use_clamp=clamp)
        self.put(n.inputs[0], a)
        if b is not None:
            self.put(n.inputs[1], b)
        return n.outputs[0]

    def mix(self, fac, a, b, blend: str = "MIX"):
        n = self.add("ShaderNodeMix", 200, data_type="RGBA", blend_type=blend)
        ins = [s for s in n.inputs if s.enabled]
        self.put(next(s for s in ins if s.name == "Factor"), fac)
        self.put(next(s for s in ins if s.name == "A"), a)
        self.put(next(s for s in ins if s.name == "B"), b)
        return next(s for s in n.outputs if s.enabled)

    def span(self, value, lo: float, hi: float, a: float = 0.0, b: float = 1.0):
        n = self.add("ShaderNodeMapRange", -200, clamp=True)
        for i, v in enumerate((value, a, b, lo, hi)):
            self.put(n.inputs[i], v)
        return n.outputs[0]

    def noise(self, vec, detail: float = 5.0, rough: float = 0.55, distort: float = 0.0, scale: float = 1.0):
        n = self.add("ShaderNodeTexNoise", 0)
        self.put(n.inputs["Vector"], vec)
        for k, v in (("Scale", scale), ("Detail", detail), ("Roughness", rough), ("Distortion", distort)):
            n.inputs[k].default_value = v
        return n.outputs[0]

    def cells(self, vec, feature: str = "F1", scale: float = 1.0):
        n = self.add("ShaderNodeTexVoronoi", 0, feature=feature)
        self.put(n.inputs["Vector"], vec)
        n.inputs["Scale"].default_value = scale
        return n

    def bands(self, vec, distort: float, detail: float, detail_scale: float, direction: str = "X", profile: str = "SIN"):
        n = self.add("ShaderNodeTexWave", 0, wave_type="BANDS", bands_direction=direction, wave_profile=profile)
        self.put(n.inputs["Vector"], vec)
        for k, v in (("Scale", 1.0), ("Distortion", distort), ("Detail", detail), ("Detail Scale", detail_scale)):
            n.inputs[k].default_value = v
        return n.outputs["Fac"]


def _sf_pattern(g: _SfNodes, kind: str, vec, along, cfg: Dict[str, Any]):
    """(mixing factor, height) for one kind of pattern. vec is measured in pattern sizes, along runs on the longest side."""
    if kind == "wood":  # growth rings cut lengthwise, plus thin fibres
        ring = g.bands(along, 5.0, 3.0, 1.2)
        fib = g.add("ShaderNodeMapping", -100)
        g.put(fib.inputs["Vector"], along)
        fib.inputs["Scale"].default_value = (9.0, 9.0, 0.25)
        fibre = g.noise(fib.outputs[0], 4.0, 0.6)
        fac = g.math("ADD", g.math("MULTIPLY", ring, 0.65), g.math("MULTIPLY", g.span(fibre, 0.0, 1.0, 0.3, 0.7), 0.45), True)
        return fac, g.math("SUBTRACT", 1.0, fac)
    if kind == "bark":
        m = g.add("ShaderNodeMapping", -100)
        g.put(m.inputs["Vector"], along)
        m.inputs["Scale"].default_value = (1.0, 1.0, 0.22)
        warp = g.noise(m.outputs[0], 3.0, 0.6)
        v = g.add("ShaderNodeVectorMath", -100, operation="ADD")
        g.put(v.inputs[0], m.outputs[0])
        g.put(v.inputs[1], warp)
        cell = g.cells(v.outputs[0], "DISTANCE_TO_EDGE").outputs["Distance"]
        ridge = g.span(cell, 0.0, 1.0, 0.0, 0.3)
        return g.math("SUBTRACT", 1.0, ridge), ridge
    if kind == "veins":
        n = g.noise(vec, 9.0, 0.62, 1.6)
        thin = g.math("SUBTRACT", 1.0, g.math("MULTIPLY", g.math("ABSOLUTE", g.math("SUBTRACT", n, 0.5)), 14.0), True)
        cloud = g.span(g.noise(vec, 4.0, 0.5, 0.0, 0.7), 0.0, 0.35, 0.45, 0.75)
        fac = g.math("MAXIMUM", g.math("MULTIPLY", g.math("POWER", thin, 1.6), 0.75), cloud)
        return fac, fac
    if kind == "brick":  # walls along X or Y: x + y runs along both; tops and floors are laid flat
        s = g.add("ShaderNodeSeparateXYZ", -100)
        g.put(s.inputs[0], vec)
        nrm = g.add("ShaderNodeSeparateXYZ", -300)
        g.put(nrm.inputs[0], g.add("ShaderNodeTexCoord", -300).outputs["Normal"])
        flat = g.math("GREATER_THAN", g.math("ABSOLUTE", nrm.outputs[2]), 0.72)
        wall = g.math("SUBTRACT", 1.0, flat)
        c = g.add("ShaderNodeCombineXYZ", -100)
        g.put(c.inputs[0], g.math("ADD", s.outputs[0], g.math("MULTIPLY", s.outputs[1], wall)))
        g.put(c.inputs[1], g.math("ADD", g.math("MULTIPLY", s.outputs[2], wall), g.math("MULTIPLY", s.outputs[1], flat)))
        b = g.add("ShaderNodeTexBrick", 0)
        g.put(b.inputs["Vector"], c.outputs[0])
        for k, v in (("Scale", 1.0), ("Mortar Size", 0.02), ("Mortar Smooth", 0.3), ("Bias", 0.0), ("Brick Width", 1.0), ("Row Height", 0.3)):
            b.inputs[k].default_value = v
        for k, v in (("Color1", (0, 0, 0)), ("Color2", (1, 1, 1)), ("Mortar", (0, 0, 0))):
            g.put(b.inputs[k], v)
        cfg["_mortar"] = b.outputs["Fac"]
        return b.outputs["Color"], g.math("SUBTRACT", 1.0, b.outputs["Fac"])
    if kind == "brushed":
        m = g.add("ShaderNodeMapping", -100)
        g.put(m.inputs["Vector"], along)
        m.inputs["Scale"].default_value = (1.0, 1.0, 0.004)
        n = g.noise(m.outputs[0], 3.0, 0.7)
        return n, n
    if kind == "patches":  # rust, old bronze, flaked paint: two materials with a ragged border
        big = g.noise(vec, 8.0, 0.62, 0.4)
        at = 0.5 + 0.17 * (1.0 - 2.0 * float(cfg.get("cover", 0.4)))
        soft = 0.02 if cfg.get("sharp") else 0.06
        fac = g.span(big, 0.0, 1.0, at - soft, at + soft)
        return fac, (g.math("SUBTRACT", 1.0, fac) if cfg.get("sharp") else fac)
    if kind == "blotches":
        fac = g.span(g.noise(vec, 3.0, 0.5, 0.3), 0.0, 1.0, 0.38, 0.72)
        return fac, None
    if kind == "waves":
        a = g.noise(vec, 3.0, 0.45, 0.6)
        b = g.noise(vec, 2.0, 0.4, 0.2, 3.3)
        h = g.math("ADD", a, g.math("MULTIPLY", b, 0.35))
        return None, h
    if kind == "ripples":
        h = g.bands(vec, 3.5, 2.0, 0.8, "DIAGONAL")
        return h, h
    if kind == "cracks":
        warp = g.add("ShaderNodeVectorMath", -100, operation="ADD")
        g.put(warp.inputs[0], vec)
        g.put(warp.inputs[1], g.noise(vec, 5.0, 0.6, 0.0, 1.8))
        d = g.cells(warp.outputs[0], "DISTANCE_TO_EDGE").outputs["Distance"]
        plate = g.span(d, 0.0, 1.0, 0.012, 0.09)
        return g.math("SUBTRACT", 1.0, plate), plate
    if kind in ("weave", "twill", "knit"):
        a = g.bands(vec, 0.0, 0.0, 1.0, "DIAGONAL")
        if kind == "twill":
            h = a
        else:
            flip = g.add("ShaderNodeMapping", -100)
            g.put(flip.inputs["Vector"], vec)
            flip.inputs["Scale"].default_value = (1.0, -1.0, 1.0)
            b = g.bands(flip.outputs[0], 0.0, 0.0, 1.0, "DIAGONAL")
            h = g.math("MAXIMUM", a, b) if kind == "weave" else g.math("MULTIPLY", a, b)
        return g.math("SUBTRACT", 1.0, h), h
    if kind == "grain":
        d = g.cells(vec, "DISTANCE_TO_EDGE").outputs["Distance"]
        bump = g.span(d, 0.0, 1.0, 0.0, 0.25)
        return g.math("SUBTRACT", 1.0, bump), bump
    if kind == "scales":
        d = g.cells(vec, "F1").outputs["Distance"]
        return g.span(d, 0.0, 1.0, 0.25, 0.7), g.math("SUBTRACT", 1.0, d)
    n = g.span(g.noise(vec), 0.0, 1.0, 0.32, 0.68)  # noise
    return n, None


def _sf_look_flags(mat, clear: bool):
    """Glass and water need refraction switched on for EEVEE; its name depends on the version."""
    scene = bpy.context.scene
    if not clear:
        return
    for attr in ("use_raytrace_refraction", "use_screen_refraction"):
        if hasattr(mat, attr):
            setattr(mat, attr, True)
    ee = getattr(scene, "eevee", None)
    for attr in ("use_raytracing", "use_ssr", "use_ssr_refraction"):
        if ee is not None and hasattr(ee, attr):
            try:
                setattr(ee, attr, True)
            except Exception:
                pass


def _sf_transparent(mat):
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "BLENDED"
    elif hasattr(mat, "blend_method"):
        mat.blend_method = "BLEND"
        if hasattr(mat, "shadow_method"):
            mat.shadow_method = "HASHED"


def _sf_build(mat, name: str, cfg: Dict[str, Any], size: float, axis: int, wear: float, dirt: float) -> Dict[str, Any]:
    nt = mat.node_tree
    nt.nodes.clear()
    g = _SfNodes(nt)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (700, 0)
    col = cfg["col"]
    coord = g.add("ShaderNodeTexCoord", 0)
    obj_co = coord.outputs["Object"]

    if cfg.get("holo"):
        s = g.add("ShaderNodeSeparateXYZ", -100)
        g.put(s.inputs[0], obj_co)
        lines = g.math("SINE", g.math("MULTIPLY", s.outputs[2], 2 * math.pi / size))
        lay = g.add("ShaderNodeLayerWeight", -200)
        lay.inputs[0].default_value = 0.35
        rim = lay.outputs["Facing"]
        amount = g.math("ADD", g.math("MULTIPLY", g.math("ADD", lines, 1.0), 0.12), g.math("MULTIPLY", rim, 0.7), True)
        em, tr, mx = g.add("ShaderNodeEmission", 100), g.add("ShaderNodeBsdfTransparent", -50), g.add("ShaderNodeMixShader", 0)
        g.put(em.inputs[0], col)
        em.inputs[1].default_value = float(cfg.get("emit", 2.5))
        g.put(mx.inputs[0], amount)
        nt.links.new(tr.outputs[0], mx.inputs[1])
        nt.links.new(em.outputs[0], mx.inputs[2])
        nt.links.new(mx.outputs[0], out.inputs["Surface"])
        _sf_transparent(mat)
        return {"bump": False, "shader": "emission"}
    if cfg.get("thin"):  # a pane without thickness: clear in the middle, mirror at flat angles
        fr = g.add("ShaderNodeFresnel", -200)
        fr.inputs[0].default_value = 1.5
        tr, gl, mx = g.add("ShaderNodeBsdfTransparent", 100), g.add("ShaderNodeBsdfGlossy", -50), g.add("ShaderNodeMixShader", 0)
        g.put(tr.inputs[0], col)
        g.put(gl.inputs[0], (1.0, 1.0, 1.0))
        gl.inputs["Roughness"].default_value = 0.02
        nt.links.new(fr.outputs[0], mx.inputs[0])
        nt.links.new(tr.outputs[0], mx.inputs[1])
        nt.links.new(gl.outputs[0], mx.inputs[2])
        nt.links.new(mx.outputs[0], out.inputs["Surface"])
        _sf_transparent(mat)
        return {"bump": False, "shader": "thin glass"}

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (400, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mp = g.add("ShaderNodeMapping", 0)
    g.put(mp.inputs["Vector"], obj_co)
    mp.inputs["Scale"].default_value = (1.0 / size,) * 3
    vec = mp.outputs[0]
    # a second copy whose Z runs along the longest side of the object: grain and brush lines follow it
    turn = g.add("ShaderNodeMapping", 200)
    g.put(turn.inputs["Vector"], vec)
    turn.inputs["Rotation"].default_value = {0: (0.0, math.pi / 2, 0.0), 1: (math.pi / 2, 0.0, 0.0)}.get(axis, (0.0, 0.0, 0.0))
    along = turn.outputs[0]

    fac = height = None
    if cfg.get("mix"):
        fac, height = _sf_pattern(g, cfg["mix"], vec, along, cfg)
    base = col
    if cfg.get("col2") is not None and fac is not None:
        base = g.mix(fac, col, cfg["col2"])
        if cfg.get("col3") is not None:
            if "_mortar" in cfg:
                base = g.mix(cfg["_mortar"], base, cfg["col3"])
            else:  # a third tone inside the second material
                spots = g.span(g.noise(vec, 6.0, 0.6, 0.0, 3.0), 0.0, 1.0, 0.45, 0.7)
                base = g.mix(g.math("MULTIPLY", spots, fac), base, cfg["col3"])
    elif cfg.get("mix") in ("weave", "knit") and fac is not None:
        base = g.mix(g.math("MULTIPLY", fac, 0.45), col, tuple(c * 0.35 for c in col))

    lo, hi = cfg["rough"]
    if cfg.get("mix") == "patches":
        rough = g.span(fac, lo, hi)
    elif hi > lo:
        rough = g.span(fac if cfg.get("mix") in ("brushed", "wood") else g.noise(vec, 4.0, 0.6, 0.0, 1.7), lo, hi, 0.3, 0.7)
    else:
        rough = lo
    metal = float(cfg.get("metal", 0.0))
    metallic = g.span(fac, metal, float(cfg["metal2"])) if "metal2" in cfg and fac is not None else metal

    if cfg.get("flakes"):  # metallic paint: tiny mirrors under a clear coat
        fl = g.cells(obj_co, "F1", 1.0 / float(cfg["flakes"]))
        base = g.mix(g.math("MULTIPLY", g.span(fl.outputs["Color"], 0.0, 1.0, 0.55, 1.0), 0.35), base, tuple(min(1.0, c * 2.2 + 0.05) for c in col))

    if dirt > 0:  # dust and grease collect where little light gets in
        ao = g.add("ShaderNodeAmbientOcclusion", 300)
        ao.inputs["Distance"].default_value = max(size * 0.6, 0.004)
        broken = g.span(g.noise(vec, 6.0, 0.65, 0.0, 2.3), 0.35, 1.0, 0.3, 0.7)
        amount = g.math("MULTIPLY", g.math("MULTIPLY", g.span(ao.outputs["AO"], 1.0, 0.0, 0.25, 0.95), broken), 0.95 * dirt, True)
        base = g.mix(amount, base, _fs_color("#2A2119"))
        rough = g.math("ADD", rough, g.math("MULTIPLY", amount, 0.35), True)
    if wear > 0:  # edges are rubbed first: a rounded normal differs from the real one only at an edge (EEVEE has no such node: patches only)
        bev = g.add("ShaderNodeBevel", 450, samples=6)
        bev.inputs["Radius"].default_value = max(0.0008, cfg.get("_span", 1.0) * 0.012)
        same = g.add("ShaderNodeVectorMath", 450, operation="DOT_PRODUCT")
        g.put(same.inputs[0], bev.outputs[0])
        g.put(same.inputs[1], g.add("ShaderNodeNewGeometry", 450).outputs["Normal"])
        edge = g.span(g.math("SUBTRACT", 1.0, same.outputs["Value"]), 0.0, 1.0, 0.015, 0.16)
        broken = g.noise(vec, 7.0, 0.7, 0.0, 3.1)
        rubbed = g.math("MULTIPLY", edge, g.span(broken, 0.15, 1.0, 0.38, 0.56))
        spots = g.math("MULTIPLY", g.span(broken, 0.0, 1.0, 0.655, 0.70), 0.6)
        amount = g.math("MULTIPLY", g.math("MAXIMUM", rubbed, spots), min(1.0, wear * 1.4), True)
        under = cfg.get("under") or ("#8C8F93" if cfg["group"] == "metal" else None)
        base = g.mix(amount, base, _fs_color(under) if under else tuple(min(1.0, c * 1.55 + 0.06) for c in col))
        if cfg["group"] == "metal" and metal < 1.0:
            metallic = g.math("MAXIMUM", metallic, amount)

    def put(alias: str, value):
        sock = _resolve_socket(bsdf.inputs, alias)
        if sock is not None and value is not None:
            sock.default_value = (*col, 1.0) if alias == "base_color" and hasattr(value, "is_output") else sock.default_value
            g.put(sock, value)
        return sock

    put("base_color", base)
    put("roughness", rough)
    put("metallic", metallic)
    if "ior" in cfg:
        put("IOR", float(cfg["ior"]))
    put("transmission", float(cfg.get("trans", 0.0)))
    put("coat", float(cfg.get("coat", 0.0)))
    if cfg.get("coat"):
        put("Coat Roughness", 0.03)
    if cfg.get("sheen"):
        put("Sheen Weight", float(cfg["sheen"]))
        put("Sheen Roughness", 0.35)
        put("Sheen Tint", tuple(min(1.0, c * 1.6 + 0.1) for c in col))
    if cfg.get("aniso"):
        put("Anisotropic", float(cfg["aniso"]))
    if cfg.get("sss"):
        put("subsurface", float(cfg["sss"]))
        put("Subsurface Radius", tuple(cfg.get("sss_rgb", (1.0, 0.7, 0.5))))
        put("Subsurface Scale", float(cfg.get("sss_m", 0.01)) * cfg.get("_k", 1.0))
    if cfg.get("flat"):  # lamps would add their light to the glow and bleach it
        put("base_color", (0.0, 0.0, 0.0))
        put("specular", 0.0)
    if cfg.get("emit"):
        put("emission", col)
        put("emission_strength", float(cfg["emit"]))
    if cfg.get("emit_cracks") and fac is not None:
        put("emission", cfg["col2"])
        glow = g.math("MULTIPLY", g.math("POWER", fac, 1.5), float(cfg["emit_cracks"]))
        put("emission_strength", glow)

    bump = float(cfg.get("bump", 0.0) or 0.0)
    if bump > 0:
        normal = None
        if height is not None:
            b = g.add("ShaderNodeBump", -400)
            b.inputs["Strength"].default_value = min(1.0, bump)
            b.inputs["Distance"].default_value = size * {"brick": 0.03, "bark": 0.35, "cracks": 0.12, "scales": 0.18, "waves": 0.08, "ripples": 0.12,
                                                         "wood": 0.03, "knit": 0.4, "veins": 0.02, "brushed": 0.25}.get(cfg.get("mix"), 0.2)
            g.put(b.inputs["Height"], height)
            normal = b.outputs[0]
        if cfg.get("fine"):
            fine = float(cfg["fine"]) * cfg.get("_k", 1.0)
            m2 = g.add("ShaderNodeMapping", -500)
            g.put(m2.inputs["Vector"], obj_co)
            m2.inputs["Scale"].default_value = (1.0 / fine,) * 3
            b2 = g.add("ShaderNodeBump", -500)
            b2.inputs["Strength"].default_value = min(1.0, bump)
            b2.inputs["Distance"].default_value = fine * 0.25
            g.put(b2.inputs["Height"], g.noise(m2.outputs[0], 6.0, 0.65))
            if normal is not None:
                g.put(b2.inputs["Normal"], normal)
            normal = b2.outputs[0]
        if normal is not None:
            g.put(_resolve_socket(bsdf.inputs, "normal"), normal)
    _sf_look_flags(mat, cfg.get("trans", 0.0) > 0.3)
    return {"bump": bump > 0, "shader": "principled"}


def kit_material_preset(
    obj_name: Optional[str] = None,
    preset: str = "stylized_pbr",
    base_color: Any = None,
    secondary_color: Any = None,
    roughness: Optional[float] = None,
    metallic: Optional[float] = None,
    emission_strength: Optional[float] = None,
    material_name: Optional[str] = None,
    scale: float = 1.0,
    wear: float = 0.0,
    dirt: float = 0.0,
    slot: int = 0,
    bake_to_texture: bool = False,
    texture_size: int = 1024,
) -> Dict[str, Any]:
    """Give an object (or only a new material) the surface of a real thing.

    preset: any name of _SF ("list" returns them by group). base_color and secondary_color ("#RRGGBB" or linear
    [r, g, b]), roughness, metallic and emission_strength replace the preset's own values. scale makes the pattern
    larger or smaller, wear rubs the edges, dirt fills the corners (both 0-1). Patterns are measured in metres and
    never larger than the object. slot picks the material slot of a mesh with several materials."""
    if bpy is None:
        return {"error": "material_apply_preset needs Blender"}
    key = str(preset or "").strip().lower().replace(" ", "_").replace("-", "_")
    groups: Dict[str, List[str]] = {}
    for k, v in _SF.items():
        groups.setdefault(v["group"], []).append(k)
    if key == "list":
        return {"presets": groups, "count": len(_SF)}
    if key not in _SF:
        return {"error": f"unknown surface '{preset}'", "presets": groups,
                "next": "take the nearest one and change base_color, roughness and scale, or build it with node_graph_build"}
    obj = bpy.data.objects.get(obj_name) if obj_name else None
    if obj_name and (obj is None or not hasattr(obj.data, "materials")):
        return {"error": f"Mesh object '{obj_name}' not found"}

    cfg = dict(_SF[key])
    own = key == "stylized_pbr"
    first = _fs_color(base_color, _fs_color(cfg["col"]) if cfg["col"] else (0.75, 0.25, 0.22))
    if secondary_color is not None:
        second = _fs_color(secondary_color)
    elif cfg.get("col2") and base_color is None:
        second = _fs_color(cfg["col2"])
    elif cfg.get("col2") and cfg.get("mix") not in ("patches", "veins", "cracks"):  # the second tone follows a new first tone
        a, b = _fs_color(cfg["col"]), _fs_color(cfg["col2"])
        second = tuple(min(1.0, f * (y + 0.02) / (x + 0.02)) for f, x, y in zip(first, a, b))
    elif cfg.get("col2"):
        second = _fs_color(cfg["col2"])
    else:
        second = None
    cfg["col"], cfg["col2"] = first, second
    if cfg.get("col3"):
        cfg["col3"] = _fs_color(cfg["col3"])
    if own:
        r = 0.65 if roughness is None else float(roughness)
        cfg["rough"] = (r, r)
        if second is None:
            cfg["mix"] = None
    elif roughness is not None and cfg.get("rough"):
        lo, hi = cfg["rough"]
        half = (hi - lo) / 2
        cfg["rough"] = (max(0.0, float(roughness) - half), min(1.0, float(roughness) + half))
    if metallic is not None:
        cfg["metal"] = float(metallic)
    if emission_strength:
        cfg["emit"] = float(emission_strength)

    dims = [1.0, 1.0, 1.0]
    if obj is not None and obj.type == "MESH" and len(obj.data.vertices):
        cs = [Vector(c) for c in obj.bound_box]
        dims = [max(c[i] for c in cs) - min(c[i] for c in cs) for i in range(3)]
        big = max(dims)
        sc = [abs(s) for s in obj.scale]
        real = big * max(sc)
    else:
        big = real = 0.0
    want = float(cfg["size"]) * max(1e-3, float(scale))
    # a doll's house gets small bricks and a palace in the distance no invisible ones
    size = min(max(want, real / 400.0), real / 1.5) if real else want
    k = size / want if want else 1.0
    cfg["_k"] = k * float(scale)
    cfg["_span"] = max(dims) if obj is not None else 1.0
    if obj is not None and real and big:  # object coordinates are measured before the object's scale
        f = big / real
        size, cfg["_k"] = size * f, cfg["_k"] * f

    mat_name = material_name or (f"MAT_{obj.name}_{key}" if obj else f"MAT_{key}")
    mat = bpy.data.materials.get(mat_name) or bpy.data.materials.new(name=mat_name)
    if not mat.node_tree or not getattr(mat, "use_nodes", True):
        mat.use_nodes = True
    built = _sf_build(mat, key, cfg, size, dims.index(max(dims)), max(0.0, min(1.0, float(wear))), max(0.0, min(1.0, float(dirt))))
    mat.diffuse_color = (*first, 1.0)
    mat.metallic, mat.roughness = float(cfg.get("metal", 0.0)), float((cfg.get("rough") or (0.4, 0.4))[0])
    mat["kit_surface"] = key

    if obj is not None:
        mats = obj.data.materials
        while len(mats) <= int(slot):
            mats.append(None)
        mats[int(slot)] = mat

    baked = None
    if bake_to_texture and obj is not None:
        maps = ["DIFFUSE", "ROUGHNESS"] + (["METALLIC"] if cfg.get("metal") or cfg.get("metal2") else []) + (["NORMAL"] if built["bump"] else [])
        maps += ["EMIT"] if cfg.get("emit") or cfg.get("emit_cracks") else []
        baked = kit_bake_maps(lp_obj_name=obj.name, maps=maps, texture_size=int(texture_size), asset_name=obj.name, apply=True)

    out = {
        "object": obj.name if obj else None,
        "material": mat.name,
        "preset": key,
        "group": cfg["group"],
        "pattern_m": round(size * (real / big if big else 1.0), 5),
        "bake_to_texture": bool(baked and baked.get("pass")),
        "texture_size": texture_size,
        "baked": baked,
    }
    notes = []
    if cfg.get("trans", 0.0) > 0.3:
        notes.append("clear things need something around and behind them: a sky (scene_light_rig world) and a background; Cycles shows them best")
        if obj is not None and obj.type == "MESH" and min(dims) < 1e-6:
            notes.append("this mesh has no thickness: use preset='window', or mesh_modifier(recipe='shell') first")
    if cfg.get("group") == "metal" and cfg.get("metal", 0.0) > 0.9:
        notes.append("metal mirrors its surroundings: without a sky or lamps around it, it looks black")
    if wear > 0 and bpy.context.scene.render.engine != "CYCLES":
        notes.append("rubbed edges show in Cycles; EEVEE shows only the worn spots")
    if notes:
        out["notes"] = notes
    if not baked:
        out["export"] = "lives in Blender only: bake_to_texture=True (or bake_maps with apply=True) before the file leaves Blender"
    return out
