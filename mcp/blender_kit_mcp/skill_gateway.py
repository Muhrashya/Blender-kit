"""
Server-Side Skill Gateway for blender-kit v4.4.
Discovers all skills under skills/, classifies user prompts with the rules in
skills/blender/references/intents.md, serves SKILL.md briefs directly through MCP,
issues stage tokens, and enforces pre-execution skill gating (strict | balanced | off)
before Blender mutations.

Classification order (mirrors intents.md section 1):
  0. An order that starts with a work verb (render, light, film, animate, rig, simulate, scatter) is that work.
  A. A creation request ("make / build / bikin ... <thing>") is decided by its HEAD,
     the words before "with / for / that / dengan / untuk ...". Detail words anywhere
     else (tris, engine, topology, material, rig, smoke ...) become constraints for
     brief.md, never a stage switch.
  B. A reference cue ("like this picture", "kayak gambar ini") or has_reference=True
     sends a modeling request to blender-ref first (next: blender-model).
  C. Anything else uses the intents.md table in priority order.
"""
import os
import re
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


_GATEWAY_STATE: Dict[str, Any] = {
    "mode": "balanced",  # "strict" | "balanced" | "off"
    "active_stage": None,
    "stage_token": None,
    "target_mode": "game_realtime",
    "swarm_mode": "auto",
    "history": [],
}

_ALWAYS_ALLOWED_TOOLS = {
    "skill_gateway",
    "skill_list",
    "skill_read",
    "session_manage",
    "workflow_checkpoint",
    "get_scene_info",
    "get_object_info",
    "look",
    "audit_run_isolated",
    "ai_extension_status",
    "ref_measure",
    "ref_trace",
    "ref_compare_look",
    "render_mask_compare",
}

# Stage-to-recommended-tools advisory map
_STAGE_TOOLS: Dict[str, List[str]] = {
    "blender": ["session_manage", "skill_gateway", "get_scene_info", "look"],
    "blender-setup": ["session_manage", "get_scene_info"],
    "blender-ref": ["ref_measure", "ref_trace", "ref_setup", "mesh_from_outline", "mesh_from_silhouettes", "mesh_loft_sections",
                    "render_mask_compare", "material_from_ref", "ref_compare_look", "mesh_optimize", "scene_light_rig",
                    "curve_create_tube", "mesh_transform_and_assemble", "mesh_create_primitive", "look", "get_scene_info", "session_manage"],
    "blender-model": [
        "workflow_checkpoint", "mesh_create_primitive", "mesh_bmesh_edit",
        "mesh_subd_and_loops", "mesh_modifier", "curve_create_tube",
        "mesh_transform_and_assemble", "mesh_clean_and_strip_shells",
        "node_graph_build", "generate_3d_start", "generate_3d_status",
        "generate_3d_import", "mesh_reduce_to_budget", "material_recolor", "bake_maps",
        "mesh_from_outline", "mesh_loft_sections", "render_mask_compare", "ref_compare_look", "mesh_optimize", "mesh_sculpt", "look",
        "audit_run_isolated",
    ],
    "blender-sculpt": [
        "workflow_checkpoint", "mesh_sculpt", "mesh_modifier", "get_object_info", "render_mask_compare",
        "look", "audit_run_isolated",
    ],
    "blender-hands": [
        "workflow_checkpoint", "mesh_create_primitive", "mesh_bmesh_edit",
        "mesh_subd_and_loops", "mesh_transform_and_assemble", "look", "audit_run_isolated",
    ],
    "blender-topology": [
        "workflow_checkpoint", "mesh_compile_target", "mesh_subd_and_loops",
        "mesh_clean_and_strip_shells", "topo_optimize_quads_to_tris", "mesh_optimize", "look", "audit_run_isolated",
    ],
    "blender-topology-fix": [
        "workflow_checkpoint", "mesh_clean_and_strip_shells", "mesh_subd_and_loops",
        "mesh_bmesh_edit", "topo_optimize_quads_to_tris", "look", "audit_run_isolated",
    ],
    "blender-retopo": [
        "workflow_checkpoint", "mesh_clean_and_strip_shells", "mesh_modifier",
        "mesh_compile_target", "mesh_subd_and_loops", "topo_optimize_quads_to_tris",
        "look", "audit_run_isolated",
    ],
    "blender-uv-bake": [
        "uv_unwrap_and_pack", "bake_maps", "look", "audit_run_isolated",
    ],
    "blender-material": [
        "look_apply_theme", "material_apply_preset", "material_recolor", "material_from_ref", "ref_trace", "node_graph_build",
        "surface_add_gleam_effect", "bake_maps", "look", "audit_run_isolated",
    ],
    "blender-rig": [
        "rig_build_armature", "look", "audit_run_isolated",
    ],
    "blender-animate": [
        "anim_object_motion", "anim_pro_motion", "look", "audit_run_isolated",
    ],
    "blender-face": ["anim_face", "look", "get_object_info", "audit_run_isolated"],
    "blender-hair": ["hair_groom", "mesh_sculpt", "look", "get_object_info", "audit_run_isolated"],
    "blender-vfx": [
        "fx_drawn", "render_output", "scene_light_rig", "surface_add_gleam_effect", "node_graph_build", "mesh_create_primitive", "sim_setup",
        "look", "audit_run_isolated",
    ],
    "blender-vfx-sim": ["workflow_checkpoint", "sim_setup", "look", "get_scene_info", "audit_run_isolated"],
    "blender-film": ["session_manage", "camera_shot", "scene_light_rig", "render_output", "look", "get_scene_info"],
    "blender-scene": ["scene_scatter", "mesh_create_primitive", "mesh_transform_and_assemble", "scene_light_rig",
                      "look", "get_scene_info"],
    "blender-light": ["scene_light_rig", "look_apply_theme", "look", "get_scene_info"],
    "blender-camera": ["camera_shot", "anim_object_motion", "look", "get_scene_info", "render_output"],
    "blender-render": ["render_output", "look", "camera_shot", "scene_light_rig", "get_scene_info"],
    "blender-qa": ["mesh_optimize", "audit_run_isolated", "look_apply_theme", "look", "camera_shot", "render_output", "get_scene_info",
                   "get_object_info"],
    "blender-export": ["workflow_checkpoint", "export_asset", "audit_run_isolated"],
    "blender-diagnose": ["get_scene_info", "get_object_info", "look", "audit_run_isolated"],
}

# ---------------------------------------------------------------------------
# Intent rules
# ---------------------------------------------------------------------------
# Table rows are read from intents.md when it can be parsed; these built-in rows are the
# fallback and must stay in step with that file (tests/test_phase0.py checks both).
# Each row: (row id, intent, skill or None, signals)
_DEFAULT_INTENT_RULES: List[Tuple[str, str, Optional[str], List[str]]] = [
    ("2", "hands", "blender-hands", ["hand", "finger", "thumb", "glove", "paw", "claw", "tangan", "jari", "sarung tangan"]),
    ("24", "face", "blender-face", ["lip sync", "lipsync", "lip-sync", "facial", "facial expression", "facial animation", "expression", "blendshape", "blend shape", "shape key", "viseme", "blink", "smile", "ekspresi", "ekspresi wajah", "mimik", "kedip", "senyum"]),
    ("23", "hair", "blender-hair", ["hair", "hairstyle", "fur", "beard", "mustache", "eyebrow", "hair cards", "rambut", "bulu", "jenggot", "kumis", "alis"]),
    ("3", "fix topology", "blender-topology-fix", ["fix topology", "repair", "clean up mesh", "bad flow", "ngon", "pole", "uneven", "double shell", "rapikan", "perbaiki topologi", "bersihkan mesh"]),
    ("5", "retopology", "blender-retopo", ["retopo", "retopology", "retopologize", "high poly to low poly", "ai mesh messy", "messy ai mesh", "remesh", "quadriflow"]),
    ("5b", "sculpting", "blender-sculpt", ["sculpt", "sculpting", "sculpt detail", "pahat", "memahat", "wrinkles", "kerutan", "muscle detail", "dyntopo", "voxel remesh", "brush stroke", "organic detail"]),
    ("25", "physics and nature", "blender-vfx-sim", ["simulate", "simulation", "physics", "cloth sim", "cloth physics", "rigid body", "soft body", "fracture", "shatter", "break apart", "demolish", "ocean", "sea waves", "rain", "snow", "falling leaves", "embers", "jelly", "simulasi", "fisika", "hujan", "salju", "laut", "ombak", "hancur", "pecah"]),
    ("8", "rigging", "blender-rig", ["rig", "bone", "armature", "skin", "weights", "ik", "constraints", "envelope weights", "kdtree weights", "deform", "mesh tears when bent", "pinch"]),
    ("4", "topology rules", "blender-topology", ["topology", "edge flow", "loops", "quads", "triangles", "quads to tris", "polycount", "tris", "budget", "reduce", "lower poly", "subd", "subdivision", "holding loops", "support loops", "edge crease", "bevel weight", "film topology", "dual cage", "kurangi", "poly count", "too heavy", "optimize it", "optimize this", "optimize my", "optimize the model", "optimize the mesh", "optimize the character", "poligon", "optimalkan", "ringankan", "terlalu berat"]),
    ("6", "UV and bake", "blender-uv-bake", ["uv", "uv mapping", "uv wrapping", "unwrap", "seam", "texel", "facet atlas", "zero bleed", "conformal", "box projection", "bake", "normal map", "ao", "texture stretched", "missing texture", "white patches", "palette texture", "colour palette texture", "color palette texture", "texture atlas", "one texture", "single texture", "one material", "single material", "satu tekstur", "satu material"]),
    ("19", "film", "blender-film", ["short film", "movie", "cutscene", "cut scene", "animated short", "commercial", "music video", "trailer", "teaser", "storyboard", "animatic", "film pendek", "film animasi", "iklan", "video animasi"]),
    ("21", "render", "blender-render", ["mp4", "render settings", "final render", "render farm", "image sequence", "exr", "render pass", "render passes", "samples", "noisy", "noise in the render", "denoise", "color grade", "color grading", "compositor", "compositing", "bloom", "glare", "vignette", "4k render", "4k video", "motion blur", "sprite sheet", "spritesheet", "crossfade", "edit the video", "cut the shots", "hasil render", "gradasi warna"]),
    ("20", "lighting", "blender-light", ["lighting", "lights", "light the", "light this", "light my", "light it", "relight", "three point", "three-point", "key light", "rim light", "fill light", "softbox", "spotlight", "sunlight", "sun light", "moonlight", "hdri", "sky", "sunset", "sunrise", "golden hour", "fog", "mist", "god rays", "volumetric light", "exposure", "too dark", "too bright", "pencahayaan", "cahaya", "penerangan", "langit", "kabut", "terlalu gelap", "terlalu terang", "flicker", "flickering", "light on", "light off", "lamp on", "lamp off", "nyala", "menyala", "lampunya"]),
    ("7", "material", "blender-material", ["material", "color", "metal", "wood", "stone", "crystal", "glow", "emission", "gleam", "shimmer", "transparent", "pbr", "palette", "shader nodes", "node graph", "procedural shader"]),
    ("9", "animation", "blender-animate", ["animate", "animation", "walk cycle", "run cycle", "walking", "running", "idle", "attack", "wave", "floating", "looping", "loop animation", "clip", "keyframe", "nla", "fly", "flap", "hover", "glide", "wing beat", "terbang", "mengepak", "melayang"]),
    ("10", "VFX", "blender-vfx", ["effect", "vfx", "gleam sweep", "starburst", "glint", "slash", "explosion", "smoke", "fire", "aura", "shockwave", "beam", "trail", "particle", "hit", "magic", "efek", "lightning", "petir", "kilat", "fireball", "flame", "portal", "api", "ledakan"]),
    ("18", "sound effects", None, ["sound effect", "sfx", "audio", "sound", "efek suara", "suara"]),
    ("10b", "cinematic camera", "blender-camera", ["camera", "shot", "shot list", "cinematic", "dolly", "pan", "tilt", "tracking shot", "zoom", "whip pan", "crane", "turntable", "depth of field", "bokeh", "focal length", "lens", "framing", "kamera", "sinematik", "sudut kamera"]),
    ("22", "scene", "blender-scene", ["scene", "environment", "landscape", "background", "backdrop", "set dressing", "populate", "scatter", "crowd", "forest", "street", "city", "village", "grass on", "put grass", "trees on", "pemandangan", "lingkungan", "latar", "kerumunan", "hutan"]),
    ("11", "export", "blender-export", ["export", "fbx", "glb", "gltf", "import into", "import to", "game engine", "scale wrong", "rotated 90", "ekspor"]),
    ("12", "QA", "blender-qa", ["check", "audit", "ready?", "ship?", "review", "qa", "cek", "compare to reference"]),
    ("15", "setup", "blender-setup", ["install", "setup", "connect mcp", "engine profile", "config", "doctor"]),
    ("14", "diagnose", "blender-diagnose", ["why", "kenapa", "wrong", "looks weird", "dark", "black", "flipped", "missing", "error", "bug", "not working", "what is", "apa itu", "how do i", "bagaimana"]),
    ("13", "modeling", "blender-model", ["model", "build", "make", "create", "bevel", "subdivide", "extrude", "inset", "lathe", "bridge loops", "grid fill", "curve tube", "geometry nodes", "array", "weapon", "tool", "vehicle", "building", "house", "tree", "rock", "crystal", "furniture", "food", "toy", "prop", "character", "creature", "rotate", "resize", "mirror", "duplicate", "cut a hole", "move it", "move the", "move this", "bigger", "smaller", "larger", "taller", "wider", "longer", "shorter", "thicker", "thinner", "rounder", "rename", "delete", "remove", "put the", "put it", "one more", "next to it", "perbesar", "perkecil", "lebih besar", "lebih kecil", "geser", "pindahkan", "taruh", "letakkan", "hapus", "ganti nama", "buat", "bikin"]),
]

# Row ids in priority order for prompts that are not creation requests.
_ROW_PRIORITY = ["2", "24", "23", "3", "5", "5b", "25", "8", "4", "6", "19", "21", "20", "7", "9", "10", "18", "10b", "22",
                 "11", "12", "15", "14", "13"]

_REFERENCE_CUES = [
    "like this", "like the picture", "like the image", "like the photo", "like the reference",
    "from this picture", "from this image", "from this photo", "from the picture", "from the image",
    "from the photo", "in this picture", "in this image", "in this photo", "in the picture", "in the photo", "in the image", "di gambar ini", "di foto ini", "from the reference", "from a reference", "match this", "match the reference",
    "match the picture", "same as this", "same as the picture", "exactly like", "this reference",
    "reference image", "dari gambar", "dari foto", "dari referensi", "sesuai referensi", "sesuai gambar",
    "kayak gambar", "kayak foto", "kayak ini", "seperti gambar", "seperti foto", "seperti ini",
    "mirip gambar", "mirip foto", "persis seperti", "sama seperti gambar",
]

# An order that starts with one of these verbs is about that work, whatever else it mentions
# ("rig my character with long hair" is rigging, "light this like a horror movie" is lighting).
_LEAD = r"^(?:(?:please|pls|tolong|now|ok|okay|then|can you|could you|let's|coba|sekarang)[\s,]+)*"
_LEAD_VERBS: List[Tuple["re.Pattern[str]", str, str]] = [
    (re.compile(_LEAD + r"(?:render(?:kan|in)?|denoise|colou?r[- ]grade)(?!\w)"), "render", "blender-render"),
    (re.compile(_LEAD + r"(?:light|relight|illuminate|terangi)(?!\w)(?! (?:blue|green|red|grey|gray|pink|brown))"), "lighting", "blender-light"),
    (re.compile(_LEAD + r"(?:film|storyboard)(?!\w)"), "film", "blender-film"),
    (re.compile(_LEAD + r"(?:animate|animasikan)(?!\w)"), "animation", "blender-animate"),
    (re.compile(_LEAD + r"rig(?!\w)"), "rigging", "blender-rig"),
    (re.compile(_LEAD + r"(?:simulate|simulasikan|shatter|fracture)(?!\w)"), "physics and nature", "blender-vfx-sim"),
    (re.compile(_LEAD + r"(?:scatter|populate)(?!\w)"), "scene", "blender-scene"),
    # "turn the lamp on slowly" is light, "turn the lamp 30 degrees" is modeling
    (re.compile(_LEAD + r"(?:(?:turn|switch|dim|fade)\s+(?:(?:on|off|down|up)\s+)?(?:the |my |all |every |that |this )?(?:\w+ ){0,2}?(?:light|lamp|bulb|candle|"
                r"lantern|torch|neon)s?(?!\w)(?!.*(?:degrees?|deg|derajat|around|upside|to the left|to the right)(?!\w))|(?:nyalakan|matikan|hidupkan|redupkan)(?!\w))"),
     "lighting", "blender-light"),
    # "make the light warmer", "bikin cahayanya biru": the light that is there already
    (re.compile(_LEAD + r"(?:(?:make|let|set|change)\s+(?:the |my |all the |all )(?:lights?|lighting|sky|fog|sun|sunlight|moonlight)(?!\w)"
                r"(?! (?:bulb|fixture|pole|post|house|saber|switch|show|bar))|(?:bikin|buat|ubah|ganti)\s+(?:cahaya|lampu|langit|kabut)nya(?!\w))"),
     "lighting", "blender-light"),
    # "rotate it 90 degrees" is modeling; "rotate it for 5 seconds" is a movement
    (re.compile(_LEAD + r"(?:spin|rotate|turn|bounce|shake|swing|wiggle|move|putar|goyang\w*|gerak\w*)(?!\w)(?=.*(?:for \d+|\d+ ?(?:s|sec|second|frame|detik)s?(?!\w)|"
                r"slowly|quickly|loop|forever|endless|back and forth|up and down|selama|pelan|terus))"), "animation", "blender-animate"),
    (re.compile(_LEAD + r"(?:open|close|buka|tutup)(?:kan)?\s+(?:the |my |its |his |her )?(?:\w+ ){0,2}(?:door|lid|gate|box|chest|drawer|trunk|hood|window|book|"
                r"laptop|mouth|curtain|wing|sayap|pintu|peti|jendela|laci|buku|gerbang)s?(?!\w)"), "animation", "blender-animate"),
]
# a figure that does something: "the knight picks up the sword", "she sits down on the bench", "karakternya duduk"
_ACTS_RE = re.compile(
    r"(?<!\w)(?:he|she|they|character|person|people|man|woman|boy|girl|child|kid|baby|king|queen|knight|warrior|soldier|robot|monster|zombie|hero|"
    r"dog|cat|horse|wolf|bear|lion|dragon|animal|bird|eagle|owl|bat|angel|fairy|butterfly|bee|dia|karakter(?:nya)?|orang|anak|ksatria|anjing|kucing|kuda|naga|"
    r"burung|elang|malaikat|peri|kupu-kupu)(?!\w)(?:\s+\w+){0,3}?\s+"
    r"(?:walks?|runs?|sneaks?|sits?|stands? up|jumps?|waves?|picks? up|puts? down|grabs?|takes?|reach(?:es)?|dances?|falls?|nods?|points?|bows?|kneels?|"
    r"turns? around|looks? (?:at|up|down|back|around)|fl(?:y|ies)|hovers?|glides?|soars?|flaps?|lands?|terbang|melayang|mengepak\w*|hinggap|duduk|berdiri|berjalan|jalan|lari|berlari|melompat|lompat|mengambil|ambil|melambai|menari|jatuh|menunjuk)(?!\w)"
)
# "make its wings flap", "bikin sayapnya mengepak", "make him fly to the tower"
_WINGS_RE = re.compile(
    r"(?<!\w)(?:wings?|sayap(?:nya)?)(?:\s+\w+){0,2}?\s+(?:flaps?|flapping|beats?|move|moving|open|close|spread|fold|mengepak\w*|bergerak|membuka|menutup)(?!\w)|"
    r"(?<!\w)(?:flap|spread|fold|kepakkan)\s+(?:the |its |his |her |their )?(?:wings?|sayap(?:nya)?)(?!\w)|"
    r"(?<!\w)(?:make|let)\s+(?:him|her|it|them|dia)\s+(?:\w+\s+)?(?:fly|hover|glide|soar|flap|walk|run|jump|dance|sit|stand|wave|swim|climb|terbang)(?!\w)")
# "make the star glow": the surface of something that is there
_GLOW_RE = re.compile(_LEAD + r"(?:(?:make|let)\s+(?:it|this|that|them|(?:the|my|this|that|his|her|its)\s+\w+(?:\s\w+)?)\s+(?:glow|shine|emissive|glowing)|"
                      r"(?:bikin|buat)\s+\w+nya\s+(?:menyala|bersinar|bercahaya))(?!\w)(?!\s+(?:in|on|off|for)\s)")
# a change of colour or surface only: "make it red", "in blue please", "warnanya jadi biru", "make it look old"
_COLOURS = (r"(?:red|blue|green|yellow|orange|purple|violet|pink|black|white|grey|gray|brown|gold|golden|silver|beige|turquoise|teal|cyan|magenta|"
            r"merah(?: muda)?|biru|hijau|kuning|oranye|jingga|ungu|hitam|putih|abu-abu|coklat|cokelat|emas|perak)")
_SURFACES = (r"(?:wood|wooden|metal|metallic|glass|shiny|glossy|matte|rusty|transparent|plastic|marble|leather|stone|old|dirty|wet|worn|used|clean|new|"
             r"kayu|besi|kaca|mengkilap|berkarat|kotor|tua)")
_RECOLOUR_RE = re.compile(
    _LEAD + r"(?:"
    r"(?:make|turn|paint|colou?r|dye|spray)\s+(?:it|this|that|them|him|her|(?:the|my|this|that|his|its)\s+\w+(?:\s\w+)?)\s+(?:(?:look|be)\s+(?:like\s+)?)?"
    r"(?:(?:more|a bit|slightly|light|dark|bright|deep|pale|all|completely|very)\s+)*(?:" + _COLOURS + r"|" + _SURFACES + r")"
    r"(?:\s*(?:,|and|dan)\s+(?:(?:the|its)\s+\w+\s+)?(?:" + _COLOURS + r"|" + _SURFACES + r"))*"
    r"|(?:now\s+)?in\s+(?:(?:light|dark|bright|deep|pale)\s+)?" + _COLOURS +
    r"|(?:(?:ganti|ubah)\s+)?warna(?:nya)?\s+(?:(?:jadi|ke|menjadi|diganti|ganti|diubah)\s+)*" + _COLOURS +
    r"|(?:bikin|buat|cat|warnai)\s+(?:\w+nya\s+)?(?:(?:jadi|menjadi|lebih)\s+)?(?:" + _COLOURS + r"|" + _SURFACES + r")"
    r")(?:\s+(?:color|colour|please|pls|instead|now|dong|ya|aja|saja))*[\s.!?]*$"
)
_CREATE_VERB_RE = re.compile(
    r"(?<!\w)(make|create|build|generate|design|craft|produce|buat|buatkan|bikin|bikinin|bikinkan|"
    r"ciptakan|rancang|membuat|modelkan)(?!\w)"
)
_SCULPT_VERB_RE = re.compile(r"(?<!\w)(sculpt|sculpting|sculpted|pahat|pahatkan|memahat)(?!\w)")
_MODEL_VERB_RE = re.compile(
    r"^\s*(?:please\s+|pls\s+|tolong\s+|can you\s+|could you\s+)?(?:model|sculpt|modelkan|pahat|pahatkan)\s+"
    r"(?:a|an|the|my|this|some|me|sebuah|satu)?(?!\w)"
)
_HEAD_SPLIT_RE = re.compile(
    r"\s(?:with|for|of|that|which|using|under|below|in|on|but|dengan|untuk|yang|pakai|tapi|di)\s"
)
# "make my character walk", "bikin karakter lari": a motion verb closing the head means animation.
_MOTION_END_RE = re.compile(
    r"(?<![\w-])(?:walk|run|jump|dance|move|wave|fly|flap|hover|glide|spin|rotate|open|close|bounce|float|attack|swim|"
    r"blink|talk|jalan|berjalan|lari|berlari|lompat|melompat|menari|bergerak|gerak|terbang|berputar|muter)s?\s*$"
)

# "make the dog run to the house", "bikin karakternya jalan ke pintu": something that is there already must move.
_MAKE_IT_MOVE_RE = re.compile(
    r"(?<!\w)(?:(?:make|let|have|get)\s+(?:the|my|this|that|his|her|our)\s+(?:\w+\s+){1,3}?|(?:bikin|buat|suruh)\s+\w+nya\s+)"
    r"(?:walk|run|jump|dance|move|wave|fly|hover|glide|soar|flap|land|spin|rotate|open|close|bounce|sit|stand|sneak|fall|swim|climb|turn|jalan|berjalan|lari|berlari|lompat|melompat|menari|"
    r"bergerak|gerak|terbang|melayang|mengepak|berputar|muter|duduk|berdiri)(?!\w)(?!\s+cycle)"
)

# "make a flying bird animation loop", "buat animasi burung": a movement is the thing being made
_ANIM_END_RE = re.compile(r"(?<!\w)(?:animation|animations|animasi|walk cycle|run cycle|flight cycle)(?:\s+(?:loop|clip|cycle))?\s*$|"
                          r"(?<!\w)(?:buat|buatkan|bikin|bikinin|bikinkan)\s+(?:sebuah\s+|satu\s+)?animasi(?!\w)")

# "make my character talk": the face moves, not the body.
_FACE_END_RE = re.compile(
    r"(?<![\w-])(?:talk|speak|smile|blink|frown|wink|say (?:something|hello|hi)|lip[- ]?sync|bicara|berbicara|ngomong|senyum|tersenyum|"
    r"kedip|berkedip)s?(?:ing)?\s*$"
)
# "make the camera follow the car", but not "make a vintage camera".
_CAMERA_ORDER_RE = re.compile(_LEAD + r"(?:make|let|have|get|bikin|buat)\s+(?:the |my |this )?(?:camera|kamera)(?!\w)")
_CAMERA_PROP_RE = re.compile(r"(?<!\w)(?:vintage|old|toy|film|polaroid|dslr|security|cctv|video|retro|digital|instant|movie|spy|action|tua|mainan)\s+(?:camera|kamera)(?!\w)")
# a film word that only describes a thing: film camera, movie theater, video game, commercial building, hair dryer
_NOT_THE_SUBJECT_RE = re.compile(
    r"(?<!\w)(?:film|movie|video|cinema|commercial|cinematic|trailer)\s+(?:camera|reel|projector|theat(?:er|re)|poster|game|console|card|tape|store|"
    r"strip|roll|building|vehicle|kitchen|plane|airplane|aircraft|jet|truck|space|cent(?:er|re)|prop|park|hitch)s?(?!\w)"
    r"|(?<!\w)(?:hair|fur|beard)\s*(?:dryer|brush|clip|band|comb|salon|coat|rug|hat|boot|pin|trimmer)s?(?!\w)"
    r"|(?<!\w)(?:rain|snow)\s*(?:coat|boot|gauge|globe|man|mobile|plow|shovel|barrel)s?(?!\w)"
)

_HAND_NOUNS = ["hand", "finger", "thumb", "glove", "paw", "claw", "tangan", "jari", "sarung tangan"]
_SFX_NOUNS = ["sound effect", "sfx", "audio", "sound", "efek suara", "suara"]
_OBJECT_NOUNS = [
    # vehicles
    "car", "vehicle", "truck", "bus", "van", "suv", "sedan", "coupe", "hatchback", "pickup", "jeep", "kart",
    "racecar", "supercar", "motorcycle", "motorbike", "bike", "bicycle", "scooter", "tank", "plane", "airplane",
    "aircraft", "jet", "helicopter", "drone", "boat", "ship", "submarine", "spaceship", "rocket", "mech", "train",
    "tractor", "forklift", "mobil", "motor", "sepeda", "truk", "pesawat", "kapal", "kereta", "roket",
    # weapons and armour
    "sword", "katana", "blade", "axe", "bow", "arrow", "gun", "rifle", "pistol", "shotgun", "cannon", "shield",
    "helmet", "armor", "armour", "gauntlet", "weapon", "hammer", "mace", "spear", "staff", "wand", "dagger",
    "knife", "scythe", "pedang", "kapak", "senjata", "perisai", "helm", "tombak", "pisau",
    # architecture and props
    "house", "building", "tower", "castle", "room", "interior", "wall", "door", "window", "stairs", "staircase",
    "roof", "bridge", "temple", "shop", "hut", "cabin", "fence", "gate", "arch", "column", "pillar", "chair",
    "table", "desk", "bed", "sofa", "couch", "lamp", "shelf", "cabinet", "crate", "barrel", "chest", "box",
    "bottle", "cup", "mug", "vase", "book", "coin", "gem", "crystal", "potion", "key", "lantern", "prop",
    "statue", "trophy", "sign", "rumah", "gedung", "menara", "kastil", "kamar", "pintu", "jendela", "tangga",
    "jembatan", "kursi", "meja", "lemari", "lampu", "peti", "botol", "gelas", "koin", "permata", "kristal",
    # nature
    "tree", "rock", "stone", "cliff", "mountain", "plant", "bush", "flower", "grass", "mushroom", "terrain",
    "island", "log", "pohon", "batu", "gunung", "tanaman", "bunga", "rumput", "jamur", "pulau",
    # characters and creatures
    "character", "creature", "animal", "monster", "dragon", "pet", "cat", "dog", "bird", "fish", "horse",
    "wolf", "bear", "person", "human", "npc", "avatar", "knight", "warrior", "robot", "zombie", "slime", "egg",
    "head", "face", "body", "karakter", "hewan", "binatang", "naga", "kucing", "anjing", "burung", "ikan",
    "kuda", "serigala", "beruang", "manusia", "telur",
    # machines and generic assets
    "flag", "banner", "cape", "curtain", "tent", "umbrella", "traffic light", "street light", "streetlight", "flashlight", "candle",
    "chandelier", "food", "burger", "pizza", "cake", "fruit", "toy", "doll", "ball", "clock", "watch", "shoe", "boot", "hat", "bag",
    "backpack", "jacket", "shirt", "ring", "necklace", "tool", "wrench", "ladder", "bench", "fountain", "bendera", "jubah", "tirai",
    "lilin", "makanan", "kue", "buah", "mainan", "boneka", "bola", "jam", "sepatu", "topi", "tas", "baju", "cincin", "alat",
    "phone", "computer", "laptop", "console", "controller", "guitar", "drum", "turret", "machine", "engine",
    "gear", "wheel", "tire", "tyre", "rim", "mesin", "roda", "asset", "mesh", "object", "item", "kit",
    "modular", "3d model",
]
_EFFECT_NOUNS = [
    "effect", "vfx", "fx", "explosion", "smoke", "fire", "fireball", "flame", "aura", "shockwave", "slash", "beam", "laser",
    "trail", "particle", "sparkle", "spark", "glint", "gleam", "shimmer", "lightning", "thunder", "magic",
    "spell", "portal", "impact", "hit", "muzzle flash", "dust", "debris", "splash", "energy", "buff", "heal",
    "flipbook", "efek", "ledakan", "asap", "api", "petir", "kilat", "sihir", "percikan",
]
_FILM_NOUNS = ["short film", "film", "movie", "cutscene", "cut scene", "animated short", "commercial", "advert", "advertisement",
               "music video", "trailer", "teaser", "storyboard", "animatic", "video", "film pendek", "iklan", "cuplikan"]
_SCENE_NOUNS = ["scene", "environment", "landscape", "diorama", "street", "alley", "city", "town", "village", "forest", "jungle", "woods",
                "desert", "beach", "river", "lake", "waterfall", "meadow", "field", "garden", "park", "crowd", "stadium", "skyline",
                "background", "backdrop", "film set", "battlefield", "dungeon", "playground", "marketplace"]
_SCENE_NOUNS_ID = ["pemandangan", "lingkungan", "adegan", "kota", "desa", "hutan", "pantai", "sungai", "danau", "taman", "sawah", "jalanan",
                   "kerumunan", "latar", "latar belakang", "stadion", "pasar"]
_HAIR_NOUNS = ["hair", "hairstyle", "haircut", "fur", "beard", "mustache", "moustache", "eyebrow", "ponytail", "braid", "wig", "rambut",
               "bulu", "jenggot", "kumis", "alis"]
_FACE_NOUNS = ["facial expression", "expression", "facial animation", "lip sync", "lipsync", "blendshape", "blend shape", "shape key",
               "viseme", "ekspresi", "ekspresi wajah", "mimik"]
_LIGHT_NOUNS = ["lighting", "light setup", "light rig", "three point light", "sky", "sunset", "sunrise", "golden hour", "moonlight", "fog",
                "mist", "god rays", "pencahayaan", "langit", "kabut"]
_SIM_NOUNS = ["rain", "snow", "snowfall", "ocean", "sea", "waves", "storm", "jelly", "cloth simulation", "simulation", "embers", "hujan",
              "salju", "laut", "ombak", "badai", "simulasi"]
_RENDER_NOUNS = ["render", "still image", "sprite sheet", "spritesheet", "sprite", "image sequence", "wallpaper", "thumbnail", "key art",
                 "mp4", "gif"]
# "a flag waving in the wind", "a cape with cloth simulation": build it, then the simulation skill
_THEN_SIM_RE = re.compile(r"(?<!\w)(?:cloth sim\w*|cloth physics|simulat\w+|simulasi|physics|in the wind|flapping|waving in|berkibar|tertiup angin|shatter\w*|"
                          r"break(?:s|ing)? apart|falling apart|exploding into pieces)(?!\w)")
_ANIM_NOUNS = ["animation", "walk cycle", "run cycle", "idle", "anim", "animasi", "motion"]
_RIG_NOUNS = ["rig", "armature"]
_CAMERA_NOUNS = ["shot", "shot list", "camera move", "camera", "dolly zoom", "dolly", "turntable", "cinematic", "kamera", "sinematik"]
_ATLAS_NOUNS = ["palette texture", "color palette texture", "colour palette texture", "texture atlas", "palette atlas", "uv map", "uvs", "normal map"]
_MATERIAL_NOUNS = ["material", "shader", "texture", "pbr", "tekstur"]

# a mesh that is there shall become lighter, no thing is named
_TOO_HEAVY = ["too heavy", "poly count", "polycount", "too many tris", "too many triangles", "too many polygons", "fewer triangles", "fewer tris",
              "optimize it", "optimize this", "optimalkan", "ringankan", "terlalu berat", "kebanyakan poligon"]

# Theme words: the Words row of every skills/blender-setup/templates/themes/<theme>.md (custom themes in the
# project's docs/blender/themes/ add theirs). This copy is only the fallback; tests keep it equal to the files.
_THEME_WORDS_FALLBACK = {
    "realistic": ["realistic", "realistis", "photoreal", "photorealistic", "photo-real", "lifelike"],
    "stylized": ["stylized", "stylised", "hand-painted", "hand painted", "painterly"],
    "lowpoly": ["low poly", "lowpoly", "low-poly", "faceted", "poly rendah"],
    "voxel": ["voxel", "blocky", "kotak-kotak"],
    "cartoon": ["cartoon", "cartoony", "cartoonish", "kartun", "toon"],
    "anime": ["anime", "anime-style", "anime style", "gaya anime", "cel shaded", "cel-shaded", "cel shading"],
    "comic": ["comic", "comic book", "comic-book", "komik", "halftone", "ink style", "pop art"],
    "pixel": ["pixel art", "pixel-art", "pixelart", "pixel style", "pixel look", "pixel effect", "pixelated",
              "8-bit", "8bit", "8 bit", "16-bit style", "retro pixel", "piksel", "gaya piksel"],
}
# "8-bit PNG", "16 bit depth": a file format, not the pixel theme.
_BIT_FORMAT_AFTER = re.compile(r"[\s-]*(?:png|tiff?|exr|jpe?g|colou?rs?|channels?|depth|images?|textures?|audio|"
                               r"integers?|ints?|float|precision|per channel)(?![\w-])")
_TRIS_RE = re.compile(
    r"(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*(k)?\s*(?:tris|triangles?|polys?|polygons?|faces|segitiga)(?!\w)"
)


def _phrase_re(words: List[str]) -> "re.Pattern[str]":
    alts = sorted({w.strip().lower() for w in words if w.strip()}, key=len, reverse=True)
    body = "|".join(re.escape(w) for w in alts)
    return re.compile(rf"(?<![\w-])(?:{body})(?:e?s)?(?![\w-])")


def _first_match(text: str, words: List[str]) -> Optional[str]:
    m = _phrase_re(words).search(text)
    return m.group(0) if m else None


# Where `npx skills add` and the agents put skills (project folder first, then the home folder).
_SKILL_HOMES = (".agents", ".claude", ".cursor", ".codex", ".windsurf", ".gemini", ".github")


def skills_dir_candidates() -> List[Path]:
    here = Path(__file__).resolve()
    out: List[Path] = []
    env_dir = os.environ.get("BLENDER_KIT_SKILLS_DIR")
    if env_dir:
        out.append(Path(env_dir).expanduser())
    out += [here.parents[2] / "skills", Path.cwd() / "skills"]
    for base in (Path.cwd(), Path.home()):
        out += [base / sub / "skills" for sub in _SKILL_HOMES]
    return out


def find_skills_dir() -> Optional[Path]:
    """The skills folder that holds blender/SKILL.md: BLENDER_KIT_SKILLS_DIR, the repo, ./skills, or an agent's
    skills folder (.agents, .claude, .cursor, .codex, ...) in the project or the home folder."""
    for c in skills_dir_candidates():
        try:
            if c.is_dir() and (c / "blender" / "SKILL.md").is_file():
                return c
        except OSError:
            continue
    return None


_SKILLS_NOT_FOUND = (
    "blender-kit skills not found. Install them (npx skills@latest add Muhrashya/blender-kit) in the project or "
    "home folder, run the MCP server from the repo, or set BLENDER_KIT_SKILLS_DIR to the folder that holds "
    "blender/SKILL.md."
)


def _theme_file_words(path: Path) -> Tuple[Optional[str], List[str]]:
    """(theme name, words) from one theme file: front matter `theme:` and the `| Words |` row."""
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None, []
    name = re.search(r"^theme:[ \t]*([A-Za-z0-9_-]+)[ \t]*$", text, re.M)
    row = re.search(r"^\|[ \t]*Words[ \t]*\|([^|\n]*)\|", text, re.M)
    if not name or not row or name.group(1).startswith("_"):
        return None, []
    words = [w.strip().strip('"').strip("'").lower() for w in row.group(1).split(",")]
    return name.group(1).lower(), [w for w in words if w and not w.startswith("<")]


def load_theme_words() -> Tuple[Dict[str, str], str]:
    """word -> theme from the theme files (built-in, then the project's custom themes). Returns (map, source)."""
    sdir = find_skills_dir()
    tdir = sdir / "blender-setup" / "templates" / "themes" if sdir else None
    words: Dict[str, str] = {}
    source = "builtin"
    if tdir and tdir.is_dir():
        for p in sorted(tdir.glob("*.md")):
            name, ws = _theme_file_words(p)
            for w in ws:
                words.setdefault(w, name)
        if words:
            source = "theme files"
    if not words:
        words = {w: name for name, ws in _THEME_WORDS_FALLBACK.items() for w in ws}
    custom_dir = Path.cwd() / "docs" / "blender" / "themes"
    if custom_dir.is_dir():
        for p in sorted(custom_dir.glob("*.md")):
            name, ws = _theme_file_words(p)
            if name and not (tdir and (tdir / p.name).is_file()):
                for w in ws:
                    words[w] = name          # the user's own theme wins over a built-in word
    return words, source


def load_engine_words() -> Dict[str, str]:
    """word -> engine profile, from skills/blender-setup/templates/engines/*.md (front matter `engine:` plus an
    optional `words:` line) and the project's docs/blender/engines/. No engine is built into the code."""
    dirs = []
    sdir = find_skills_dir()
    if sdir:
        dirs.append(sdir / "blender-setup" / "templates" / "engines")
    dirs.append(Path.cwd() / "docs" / "blender" / "engines")
    words: Dict[str, str] = {}
    for d in dirs:
        if not d.is_dir():
            continue
        for p in sorted(d.glob("*.md")):
            if p.name.startswith("_"):
                continue
            try:
                head = p.read_text(encoding="utf-8", errors="ignore")[:1200]
            except OSError:
                continue
            name = re.search(r"^engine:[ \t]*([A-Za-z0-9_.-]+)[ \t]*$", head, re.M)
            if not name:
                continue
            eng = name.group(1).lower()
            words.setdefault(eng, eng)
            extra = re.search(r"^words:[ \t]*(.+)$", head, re.M)
            for w in (extra.group(1).split(",") if extra else []):
                w = w.strip().lower()
                if w:
                    words.setdefault(w, eng)
    return words


def _strip_theme_words(text: str) -> str:
    """The text with every theme phrase blanked out (so "comic book" never reads as the object "book")."""
    words, _ = load_theme_words()
    return _phrase_re(list(words)).sub(" ", text) if words else text


def _find_theme(low: str) -> Optional[str]:
    """The theme named first in the message, or None. Skips bit-depth phrases such as "8-bit PNG"."""
    words, _ = load_theme_words()
    if not words:
        return None
    for m in _phrase_re(list(words)).finditer(low):
        phrase = m.group(0)
        if "bit" in phrase and _BIT_FORMAT_AFTER.match(low, m.end()):
            continue
        for cand in (phrase, phrase[:-2] if phrase.endswith("es") else None, phrase[:-1] if phrase.endswith("s") else None):
            if cand and cand in words:
                return words[cand]
    return None


def load_intent_rules() -> Tuple[List[Tuple[str, str, Optional[str], List[str]]], str]:
    """Read the intent table from intents.md. Returns (rules in priority order, source)."""
    sdir = find_skills_dir()
    path = sdir / "blender" / "references" / "intents.md" if sdir else None
    parsed: Dict[str, Tuple[str, str, Optional[str], List[str]]] = {}
    if path and path.is_file():
        row_re = re.compile(r"^\|\s*(\d+[a-z]?)\s*\|([^|]*)\|([^|]*)\|([^|]*)\|")
        for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            m = row_re.match(line)
            if not m:
                continue
            row_id = m.group(1)
            signals = [s.strip().strip('"').strip("'").lower() for s in m.group(2).split(",")]
            signals = [s for s in signals if s and "attached" not in s and not s.startswith("anything")]
            intent = m.group(3).strip()
            skill_cell = m.group(4).strip()
            skill_m = None if skill_cell.lower().startswith("none") else re.search(r"\bblender(?:-[a-z0-9-]+)?\b", skill_cell)
            skill = skill_m.group(0) if skill_m else None
            parsed[row_id] = (row_id, intent, skill, signals)
    builtin = {r[0]: r for r in _DEFAULT_INTENT_RULES}
    source = "intents.md" if all(rid in parsed for rid in _ROW_PRIORITY) else "builtin"
    table = parsed if source == "intents.md" else builtin
    return [table[rid] for rid in _ROW_PRIORITY if rid in table], source


def _parse_frontmatter(text: str) -> Dict[str, str]:
    m = re.match(r"^---\r?\n([\s\S]*?)\r?\n---", text)
    if not m:
        return {}
    meta: Dict[str, str] = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip().strip('"').strip("'")
    return meta


def list_skills() -> Dict[str, Any]:
    sdir = find_skills_dir()
    if not sdir:
        return {"skills_dir": None, "count": 0, "skills": [], "error": _SKILLS_NOT_FOUND}
    out = []
    for d in sorted(sdir.iterdir()):
        sm = d / "SKILL.md"
        if d.is_dir() and sm.is_file():
            txt = sm.read_text(encoding="utf-8", errors="ignore")
            fm = _parse_frontmatter(txt)
            out.append({
                "name": fm.get("name", d.name),
                "description": fm.get("description", ""),
                "recommended_tools": _STAGE_TOOLS.get(d.name, []),
            })
    return {"skills_dir": str(sdir), "count": len(out), "skills": out}


def read_skill(skill_name: str, reference_file: Optional[str] = None) -> Dict[str, Any]:
    sdir = find_skills_dir()
    if not sdir:
        return {"error": _SKILLS_NOT_FOUND, "searched": [str(c) for c in skills_dir_candidates()]}
    target_dir = sdir / skill_name
    if not target_dir.is_dir():
        return {"error": f"Unknown skill '{skill_name}'"}
    if reference_file:
        ref_path = (target_dir / reference_file).resolve()
        if not str(ref_path).startswith(str(target_dir.resolve())) or not ref_path.is_file():
            return {"error": f"Reference file '{reference_file}' not found inside '{skill_name}'"}
        return {
            "skill": skill_name,
            "file": reference_file,
            "content": ref_path.read_text(encoding="utf-8", errors="ignore"),
        }
    sm = target_dir / "SKILL.md"
    refs = []
    for sub in ("references", "variants"):
        subp = target_dir / sub
        if subp.is_dir():
            refs.extend(f"{sub}/{p.name}" for p in sorted(subp.glob("*.md")))
    return {
        "skill": skill_name,
        "recommended_tools": _STAGE_TOOLS.get(skill_name, []),
        "references": refs,
        "content": sm.read_text(encoding="utf-8", errors="ignore") if sm.is_file() else "",
    }


def _extract_constraints(low: str) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    m = _TRIS_RE.search(low)
    if m:
        raw = m.group(1)
        raw = raw.replace(",", "") if re.fullmatch(r"\d{1,3}(?:,\d{3})+", raw) else raw
        try:
            val = float(raw) * (1000 if m.group(2) else 1)
            out["tri_budget"] = int(round(val))
        except ValueError:
            pass
    engine_words = load_engine_words()
    if engine_words:
        m = _phrase_re(list(engine_words)).search(low)
        if m:
            w = m.group(0)
            out["engine"] = engine_words.get(w) or engine_words.get(w[:-1], w)
    theme = _find_theme(low)
    if theme:
        out["theme"] = theme
    if re.search(r"(?<!\w)(subd|subdivision|cinematic|sinematik|short film|movie|animated short|commercial|trailer|iklan|"
                 r"film(?!\s+(?:camera|reel|projector|strip|roll)))(?!\w)", low):
        out["target_mode_hint"] = "film_cinematic"
    m = re.search(r"(?<![\w.])(\d+(?:\.\d+)?)[\s-]*(?:s|secs?|seconds?|detik)(?!\w)", low)
    if m:
        out["seconds"] = float(m.group(1)) if "." in m.group(1) else int(m.group(1))
    m = re.search(r"(?<!\w)(\d{2,3})\s*fps(?!\w)", low)
    if m:
        out["fps"] = int(m.group(1))
    m = re.search(r"(?<![\w:])(16:9|9:16|1:1|4:5|4:3|2\.39:1)(?![\w:])", low)
    if m:
        out["aspect"] = m.group(1)
    elif re.search(r"(?<!\w)(vertical video|portrait video|tiktok|reels?|youtube shorts?|instagram story)(?!\w)", low):
        out["aspect"] = "9:16"
    if re.search(r"(?<!\w)4k(?!\w)(?!\s*(?:textures?|maps?|tris|triangles|polys?|faces))", low):
        out["resolution"] = "4k"
    return out


def _last_match(text: str, words: List[str]) -> Optional["re.Match[str]"]:
    last = None
    for last in _phrase_re(words).finditer(text):
        pass
    return last


def _classify_creation(head: str) -> Tuple[str, Optional[str], Optional[str], str]:
    """Decide a creation request by its head. Returns (intent, skill, matched word, reason)."""
    sig = _first_match(head, _SFX_NOUNS)
    if sig:
        return "sound effects", None, sig, "a sound is the thing being made"
    m = _CAMERA_ORDER_RE.search(head)
    if m:
        return "cinematic camera", "blender-camera", "camera", "the camera is told to move"
    face = _FACE_END_RE.search(head)
    if face:
        return "face", "blender-face", face.group(0).strip(), "the request is to make a face move"
    motion = _MOTION_END_RE.search(head)
    if motion and _first_match(head, _OBJECT_NOUNS + _HAND_NOUNS):
        return "animation", "blender-animate", motion.group(0).strip(), "the request is to make something move"
    if _MAKE_IT_MOVE_RE.search(head):
        return "animation", "blender-animate", _MAKE_IT_MOVE_RE.search(head).group(0).split()[-1], "something that is there already must move"
    if _CAMERA_PROP_RE.search(head):
        return "modeling", "blender-model", "camera", "a camera as an object is the thing being made"
    plain = re.sub(r"(?<!\w)hand[- ]?(?:drawn|made|crafted|held|painted)(?!\w)", " ", head)  # "hand drawn fire" is no hand
    plain = _NOT_THE_SUBJECT_RE.sub(" object ", plain)  # "movie theater" is a building, not a movie
    for intent, skill, nouns in (("film", "blender-film", _FILM_NOUNS), ("face", "blender-face", _FACE_NOUNS)):
        sig = _first_match(plain, nouns)
        if sig == "video" and _first_match(plain, _EFFECT_NOUNS) and not _first_match(plain, _OBJECT_NOUNS):
            return "VFX", "blender-vfx", _first_match(plain, _EFFECT_NOUNS), "an effect is the thing being made, the video shows it"
        if sig:
            return intent, skill, sig, f"the thing being made is {intent.lower()}"
    sig = _first_match(plain, _ATLAS_NOUNS)
    if sig:
        return "UV and bake", "blender-uv-bake", sig, "a picture for the mesh is the thing being made"
    sig = _first_match(plain, _HAND_NOUNS)
    if sig:
        return "hands", "blender-hands", sig, "a hand is the thing being made"
    for intent, skill, nouns in (("hair", "blender-hair", _HAIR_NOUNS), ("render", "blender-render", _RENDER_NOUNS)):
        sig = _first_match(plain, nouns)
        if sig:
            return intent, skill, sig, f"the thing being made is {intent.lower()}"
    if _ANIM_END_RE.search(plain):
        if _first_match(plain, ["camera", "kamera"]):
            return "cinematic camera", "blender-camera", "camera", "the camera is the thing that moves"
        if not _first_match(plain, _EFFECT_NOUNS + _SIM_NOUNS):
            return "animation", "blender-animate", "animation", "a movement is the thing being made"
    # "street lamp" is a lamp and "castle scene" is a scene: in English the last noun names the thing;
    # in Indonesian the first one does ("rumah desa" is a house)
    thing = _last_match(plain, _OBJECT_NOUNS)
    place = _last_match(plain, _SCENE_NOUNS)
    place_id = _phrase_re(_SCENE_NOUNS_ID).search(plain)
    first_thing = _phrase_re(_OBJECT_NOUNS).search(plain)
    if place_id and (first_thing is None or place_id.start() < first_thing.start()):
        return "scene", "blender-scene", place_id.group(0), "a place is the thing being made"
    if place and (thing is None or place.start() > thing.start()):
        return "scene", "blender-scene", place.group(0), "a place is the thing being made"
    if thing:
        return "modeling", "blender-model", thing.group(0), "an object is the thing being made"
    for intent, skill, nouns in (
        ("VFX", "blender-vfx", _EFFECT_NOUNS),
        ("physics and nature", "blender-vfx-sim", _SIM_NOUNS),
        ("lighting", "blender-light", _LIGHT_NOUNS),
        ("animation", "blender-animate", _ANIM_NOUNS),
        ("rigging", "blender-rig", _RIG_NOUNS),
        ("cinematic camera", "blender-camera", _CAMERA_NOUNS),
        ("material", "blender-material", _MATERIAL_NOUNS),
    ):
        sig = _first_match(plain, nouns)
        if sig:
            return intent, skill, sig, f"the thing being made is {intent.lower()}"
    return "modeling", "blender-model", None, "creation request with no other subject"


def classify_intent(prompt: str, has_reference: bool = False) -> Dict[str, Any]:
    low = " ".join((prompt or "").strip().lower().split())
    if not low:
        return {"intent": "router", "skill": "blender", "matched_signal": None,
                "also_mentioned": [], "constraints": {}, "reason": "empty prompt"}

    rules, rules_source = load_intent_rules()
    sdir_cues: List[str] = []
    # Reference cues: built-in list plus row 1 of intents.md when present.
    sdir = find_skills_dir()
    if sdir:
        p = sdir / "blender" / "references" / "intents.md"
        if p.is_file():
            m = re.search(r"^\|\s*1\s*\|([^|]*)\|", p.read_text(encoding="utf-8", errors="ignore"), re.M)
            if m:
                sdir_cues = [s.strip().strip('"').strip("'").lower() for s in m.group(1).split(",")]
                sdir_cues = [s for s in sdir_cues if s and "attached" not in s]
    ref_hit = _first_match(low, _REFERENCE_CUES + sdir_cues)
    is_reference = bool(has_reference or ref_hit)

    creation = bool(_CREATE_VERB_RE.search(low) or _MODEL_VERB_RE.search(low))
    head = _HEAD_SPLIT_RE.split(low, maxsplit=1)[0]
    # "bikin dolly zoom buat trailer": a second "buat" means "for", not "make"
    m = re.match(r"(.*?(?<!\w)(?:bikin|bikinin|bikinkan|make|create|build)(?!\w).+?)\sbuat\s", head)
    head = m.group(1) if m else head
    lead = next(((m.group(0).strip().split()[-1], intent, skill) for rx, intent, skill in _LEAD_VERBS
                 for m in [rx.search(low)] if m), None)

    acts = _WINGS_RE.search(low) or (None if creation or lead else _ACTS_RE.search(low))
    asks = re.match(r"(?:why|kenapa|mengapa|what|how|gimana|bagaimana)(?!\w)", low)
    result: Dict[str, Any]
    recolour = None if lead else _RECOLOUR_RE.search(low)
    if recolour and not asks and not is_reference:
        result = {"intent": "material", "skill": "blender-material", "matched_signal": recolour.group(0).strip(" .!?").split()[-1],
                  "reason": "only the colour or the surface changes"}
    elif _GLOW_RE.search(low) and not lead and not asks and not is_reference:
        result = {"intent": "material", "skill": "blender-material", "matched_signal": "glow", "reason": "the surface of something that is there shall shine"}
    elif acts and not asks and not is_reference:
        result = {"intent": "animation", "skill": "blender-animate", "matched_signal": acts.group(0).split()[-1], "reason": "a figure does something"}
    elif lead:
        result = {"intent": lead[1], "skill": lead[2], "matched_signal": lead[0], "reason": "the order starts with this verb"}
    elif creation:
        # theme words are constraints, not the subject ("a comic book explosion" is an explosion),
        # unless nothing else names one ("a pixel effect" is still an effect)
        intent, skill, sig, reason = _classify_creation(_strip_theme_words(head))
        if sig is None:
            intent, skill, sig, reason = _classify_creation(head)
        result = {"intent": intent, "skill": skill, "matched_signal": sig, "reason": reason}
        light = None if sig else _first_match(low, _TOO_HEAVY)
        if light:                                               # "too heavy for my game, make it lighter": no thing is named, only its weight
            result = {"intent": "topology rules", "skill": "blender-topology", "matched_signal": light, "reason": "the mesh that is there shall become lighter"}
        if skill == "blender-model" and _SCULPT_VERB_RE.search(low):
            result["next_skill"] = "blender-sculpt"
            result["reason"] = reason + "; sculpt asked: block out the base mesh, then blender-sculpt"
        elif skill == "blender-model" and _THEN_SIM_RE.search(low):
            result["next_skill"] = "blender-vfx-sim"
            result["reason"] = reason + "; it must move by physics: model it, then blender-vfx-sim"
    else:
        result = {"intent": None, "skill": None, "matched_signal": None, "reason": ""}
        for _rid, intent, skill, signals in rules:
            sig = _first_match(low, signals)
            if sig:
                result = {"intent": intent, "skill": skill, "matched_signal": sig,
                          "reason": "first matching intents.md row in priority order"}
                break
        if result["intent"] is None:
            # "a rusty robot, please": just naming a thing is asking for it
            thing = _first_match(_strip_theme_words(low), _OBJECT_NOUNS)
            place = _first_match(low, _SCENE_NOUNS + _SCENE_NOUNS_ID)
            if thing:
                result = {"intent": "modeling", "skill": "blender-model", "matched_signal": thing, "reason": "an object is named without a verb"}
            elif place:
                result = {"intent": "scene", "skill": "blender-scene", "matched_signal": place, "reason": "a place is named without a verb"}
            else:
                result = {"intent": "router", "skill": "blender", "matched_signal": None,
                          "reason": "no rule matched: the router decides or asks one question"}

    if result["skill"] == "blender-render" and result["matched_signal"] in ("sprite sheet", "spritesheet", "sprite") and _first_match(low, _EFFECT_NOUNS):
        result = {"intent": "VFX", "skill": "blender-vfx", "matched_signal": result["matched_signal"], "next_skill": "blender-vfx-flipbook",
                  "reason": "an effect as a sprite sheet: build the effect, then the sheet"}
    if is_reference and result["skill"] in ("blender-model", "blender-hands", "blender", None) and result["intent"] != "sound effects":
        result.update({
            "intent": "reference analysis",
            "skill": "blender-ref",
            "next_skill": "blender-hands" if result["skill"] == "blender-hands" else "blender-model",
            "matched_signal": ref_hit or "has_reference",
            "reason": "a reference image is involved: measure it before modeling",
        })
    if result["skill"] is None and result["intent"] == "sound effects":
        result["message"] = (
            "blender-kit does not make sound effects. Say so, and offer to build the visual effect instead."
        )

    also: List[Dict[str, Any]] = []
    for _rid, intent, skill, signals in rules:
        if skill in (result.get("skill"), result.get("next_skill")) or intent == "modeling":
            continue
        sig = _first_match(low, signals)
        if sig:
            also.append({"intent": intent, "skill": skill, "signal": sig})
    result["also_mentioned"] = also
    result["constraints"] = _extract_constraints(low)
    result["rules_source"] = rules_source
    return result


def enter_stage(
    prompt: str = "",
    skill_name: Optional[str] = None,
    target_mode: Optional[str] = None,
    swarm_mode: str = "auto",
    gateway_mode: Optional[str] = None,
    has_reference: bool = False,
) -> Dict[str, Any]:
    if gateway_mode in ("strict", "balanced", "off"):
        _GATEWAY_STATE["mode"] = gateway_mode

    classified = classify_intent(prompt, has_reference=has_reference) if not skill_name else {
        "intent": skill_name.replace("blender-", ""),
        "skill": skill_name,
        "matched_signal": "explicit",
        "also_mentioned": [],
        "constraints": {},
    }
    chosen_skill = classified["skill"]
    if not target_mode:  # film words set the film mode, so nobody has to know the switch
        filmic = classified.get("constraints", {}).get("target_mode_hint") or chosen_skill in ("blender-film", "blender-render")
        target_mode = "film_cinematic" if filmic else "game_realtime"
    if not chosen_skill:
        return {
            "gateway_mode": _GATEWAY_STATE["mode"],
            "intent": classified.get("intent"),
            "skill": None,
            "stage_token": None,
            "message": classified.get("message", "No blender-kit skill covers this request."),
            "also_mentioned": classified.get("also_mentioned", []),
            "constraints": classified.get("constraints", {}),
        }
    skill_doc = read_skill(chosen_skill)
    if skill_doc.get("error"):
        return skill_doc

    token = f"stg_{uuid.uuid4().hex[:12]}"
    _GATEWAY_STATE["active_stage"] = chosen_skill
    _GATEWAY_STATE["stage_token"] = token
    _GATEWAY_STATE["target_mode"] = target_mode
    _GATEWAY_STATE["swarm_mode"] = swarm_mode
    _GATEWAY_STATE["history"].append({"skill": chosen_skill, "intent": classified["intent"], "status": "ACTIVE"})

    return {
        "gateway_mode": _GATEWAY_STATE["mode"],
        "intent": classified["intent"],
        "skill": chosen_skill,
        "next_skill": classified.get("next_skill"),
        "stage_token": token,
        "target_mode": target_mode,
        "swarm_mode": swarm_mode,
        "also_mentioned": classified.get("also_mentioned", []),
        "constraints": classified.get("constraints", {}),
        "recommended_tools": skill_doc.get("recommended_tools", []),
        "references": skill_doc.get("references", []),
        "skill_instructions": skill_doc.get("content", ""),
    }


def complete_stage(result: str = "PASS", notes: str = "") -> Dict[str, Any]:
    prev = _GATEWAY_STATE.get("active_stage")
    if _GATEWAY_STATE["history"]:
        _GATEWAY_STATE["history"][-1]["status"] = result
        if notes:
            _GATEWAY_STATE["history"][-1]["notes"] = notes
    _GATEWAY_STATE["active_stage"] = None
    _GATEWAY_STATE["stage_token"] = None
    return {"completed_stage": prev, "result": result, "history_len": len(_GATEWAY_STATE["history"])}


def set_gateway_mode(mode: str) -> Dict[str, Any]:
    if mode not in ("strict", "balanced", "off"):
        return {"error": f"Invalid gateway_mode '{mode}'. Choose 'strict', 'balanced', or 'off'."}
    _GATEWAY_STATE["mode"] = mode
    return get_gateway_status()


def get_gateway_status() -> Dict[str, Any]:
    return {
        "mode": _GATEWAY_STATE["mode"],
        "active_stage": _GATEWAY_STATE["active_stage"],
        "has_stage_token": bool(_GATEWAY_STATE["stage_token"]),
        "target_mode": _GATEWAY_STATE["target_mode"],
        "swarm_mode": _GATEWAY_STATE["swarm_mode"],
        "history": list(_GATEWAY_STATE["history"][-10:]),
    }


def check_tool_allowed(tool_name: str, stage_token: Optional[str] = None) -> Dict[str, Any]:
    mode = _GATEWAY_STATE.get("mode", "balanced")
    if mode == "off" or tool_name in _ALWAYS_ALLOWED_TOOLS:
        return {"allowed": True, "mode": mode}

    active = _GATEWAY_STATE.get("active_stage")
    expected_tok = _GATEWAY_STATE.get("stage_token")

    if not active:
        if mode == "strict":
            return {
                "allowed": False,
                "code": "SKILL_GATE_REQUIRED",
                "message": (
                    f"Skill Gateway (strict) blocked '{tool_name}': no active skill stage. "
                    f"Call skill_gateway(prompt=...) first to classify intent, load SKILL.md rules, and acquire a stage_token."
                ),
            }
        return {
            "allowed": True,
            "mode": mode,
            "gateway_notice": (
                f"No active skill stage loaded before '{tool_name}'. "
                f"Call skill_gateway(prompt=...) to follow Blender-Kit rules."
            ),
        }

    if stage_token is not None and expected_tok and stage_token != expected_tok:
        return {
            "allowed": False,
            "code": "INVALID_STAGE_TOKEN",
            "message": f"Provided stage_token does not match active stage '{active}'.",
        }

    return {"allowed": True, "mode": mode, "active_stage": active}
