"""
Server-Side Skill Gateway for blender-kit v4.2.
Discovers all skills under skills/, classifies user prompts with the rules in
skills/blender/references/intents.md, serves SKILL.md briefs directly through MCP,
issues stage tokens, and enforces pre-execution skill gating (strict | balanced | off)
before Blender mutations.

Classification order (mirrors intents.md section 1):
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
    "render_mask_compare",
}

# Stage-to-recommended-tools advisory map
_STAGE_TOOLS: Dict[str, List[str]] = {
    "blender": ["session_manage", "skill_gateway", "get_scene_info", "look"],
    "blender-setup": ["session_manage", "get_scene_info"],
    "blender-ref": ["ref_measure", "ref_setup", "mesh_from_silhouettes", "mesh_loft_sections", "render_mask_compare",
                    "mesh_create_primitive", "look", "get_scene_info", "session_manage"],
    "blender-model": [
        "workflow_checkpoint", "mesh_create_primitive", "mesh_bmesh_edit",
        "mesh_subd_and_loops", "mesh_modifier", "curve_create_tube",
        "mesh_transform_and_assemble", "mesh_clean_and_strip_shells",
        "node_graph_build", "generate_3d_start", "generate_3d_status",
        "generate_3d_import", "mesh_reduce_to_budget", "material_recolor", "bake_maps",
        "mesh_loft_sections", "render_mask_compare", "look", "audit_run_isolated",
    ],
    "blender-hands": [
        "workflow_checkpoint", "mesh_create_primitive", "mesh_bmesh_edit",
        "mesh_subd_and_loops", "mesh_transform_and_assemble", "look", "audit_run_isolated",
    ],
    "blender-topology": [
        "workflow_checkpoint", "mesh_compile_target", "mesh_subd_and_loops",
        "mesh_clean_and_strip_shells", "topo_optimize_quads_to_tris", "look", "audit_run_isolated",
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
        "material_apply_preset", "node_graph_build", "surface_add_gleam_effect",
        "bake_maps", "look", "audit_run_isolated",
    ],
    "blender-rig": [
        "rig_build_armature", "look", "audit_run_isolated",
    ],
    "blender-animate": [
        "anim_pro_motion", "look", "audit_run_isolated",
    ],
    "blender-vfx": [
        "surface_add_gleam_effect", "node_graph_build", "mesh_create_primitive",
        "look", "audit_run_isolated",
    ],
    "blender-camera": ["get_scene_info", "look", "execute_code"],
    "blender-qa": ["audit_run_isolated", "look", "get_scene_info", "get_object_info"],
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
    ("3", "fix topology", "blender-topology-fix", ["fix topology", "repair", "clean up mesh", "bad flow", "ngon", "pole", "uneven", "double shell", "rapikan", "perbaiki topologi", "bersihkan mesh"]),
    ("5", "retopology", "blender-retopo", ["retopo", "retopology", "high poly to low poly", "sculpt", "ai mesh messy", "messy ai mesh", "remesh", "quadriflow"]),
    ("8", "rigging", "blender-rig", ["rig", "bone", "armature", "skin", "weights", "ik", "constraints", "envelope weights", "kdtree weights", "deform", "mesh tears when bent", "pinch"]),
    ("4", "topology rules", "blender-topology", ["topology", "edge flow", "loops", "quads", "triangles", "quads to tris", "polycount", "tris", "budget", "reduce", "lower poly", "subd", "subdivision", "holding loops", "support loops", "edge crease", "bevel weight", "film topology", "dual cage", "kurangi"]),
    ("6", "UV and bake", "blender-uv-bake", ["uv", "uv mapping", "uv wrapping", "unwrap", "seam", "texel", "facet atlas", "zero bleed", "conformal", "box projection", "bake", "normal map", "ao", "texture stretched", "missing texture", "white patches"]),
    ("7", "material", "blender-material", ["material", "color", "metal", "wood", "stone", "crystal", "glow", "emission", "gleam", "shimmer", "transparent", "pbr", "palette", "shader nodes", "node graph", "procedural shader", "compositor", "glare", "bloom"]),
    ("9", "animation", "blender-animate", ["animate", "animation", "walk cycle", "run cycle", "walking", "running", "idle", "attack", "wave", "floating", "looping", "loop animation", "clip", "keyframe", "nla"]),
    ("10", "VFX", "blender-vfx", ["effect", "vfx", "gleam sweep", "starburst", "glint", "slash", "explosion", "smoke", "fire", "aura", "shockwave", "beam", "trail", "particle", "hit", "magic", "efek"]),
    ("18", "sound effects", None, ["sound effect", "sfx", "audio", "sound", "efek suara", "suara"]),
    ("10b", "cinematic camera", "blender-camera", ["camera", "shot", "shot list", "cinematic", "dolly", "pan", "tilt", "tracking shot", "zoom", "whip pan", "crane", "turntable", "trailer", "kamera", "sinematik", "sudut kamera"]),
    ("11", "export", "blender-export", ["export", "fbx", "glb", "gltf", "import into roblox", "import into unity", "import into unreal", "import into godot", "scale wrong", "rotated 90", "ekspor"]),
    ("12", "QA", "blender-qa", ["check", "audit", "ready?", "ship?", "review", "qa", "cek", "compare to reference"]),
    ("15", "setup", "blender-setup", ["install", "setup", "connect mcp", "engine profile", "config", "doctor"]),
    ("14", "diagnose", "blender-diagnose", ["why", "kenapa", "wrong", "looks weird", "dark", "black", "flipped", "missing", "error", "bug", "not working", "what is", "apa itu", "how do i", "bagaimana"]),
    ("13", "modeling", "blender-model", ["model", "build", "make", "create", "bevel", "subdivide", "extrude", "inset", "lathe", "bridge loops", "grid fill", "curve tube", "geometry nodes", "scatter", "array", "weapon", "sword", "gun", "vehicle", "car", "building", "house", "tree", "rock", "crystal", "furniture", "prop", "character", "creature", "buat", "bikin"]),
]

# Row ids in priority order for prompts that are not creation requests.
_ROW_PRIORITY = ["2", "3", "5", "8", "4", "6", "7", "9", "10", "18", "10b", "11", "12", "15", "14", "13"]

_REFERENCE_CUES = [
    "like this", "like the picture", "like the image", "like the photo", "like the reference",
    "from this picture", "from this image", "from this photo", "from the picture", "from the image",
    "from the photo", "from the reference", "from a reference", "match this", "match the reference",
    "match the picture", "same as this", "same as the picture", "exactly like", "this reference",
    "reference image", "dari gambar", "dari foto", "dari referensi", "sesuai referensi", "sesuai gambar",
    "kayak gambar", "kayak foto", "kayak ini", "seperti gambar", "seperti foto", "seperti ini",
    "mirip gambar", "mirip foto", "persis seperti", "sama seperti gambar",
]

_CREATE_VERB_RE = re.compile(
    r"(?<!\w)(make|create|build|generate|design|craft|produce|buat|buatkan|bikin|bikinin|bikinkan|"
    r"ciptakan|rancang|membuat|modelkan)(?!\w)"
)
_MODEL_VERB_RE = re.compile(
    r"^\s*(?:please\s+|pls\s+|tolong\s+|can you\s+|could you\s+)?(?:model|sculpt|modelkan)\s+"
    r"(?:a|an|the|my|this|some|me|sebuah|satu)?(?!\w)"
)
_HEAD_SPLIT_RE = re.compile(
    r"\s(?:with|for|of|that|which|using|under|below|in|on|but|dengan|untuk|yang|pakai|tapi|di)\s"
)
# "make my character walk", "bikin karakter lari": a motion verb closing the head means animation.
_MOTION_END_RE = re.compile(
    r"(?<![\w-])(?:walk|run|jump|dance|move|wave|fly|spin|rotate|open|close|bounce|float|attack|swim|"
    r"blink|talk|jalan|berjalan|lari|berlari|lompat|melompat|menari|bergerak|gerak|terbang|berputar|muter)s?\s*$"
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
    "phone", "computer", "laptop", "console", "controller", "guitar", "drum", "turret", "machine", "engine",
    "gear", "wheel", "tire", "tyre", "rim", "mesin", "roda", "asset", "mesh", "object", "item", "kit",
    "modular", "3d model",
]
_EFFECT_NOUNS = [
    "effect", "vfx", "fx", "explosion", "smoke", "fire", "flame", "aura", "shockwave", "slash", "beam", "laser",
    "trail", "particle", "sparkle", "spark", "glint", "gleam", "shimmer", "lightning", "thunder", "magic",
    "spell", "portal", "impact", "hit", "muzzle flash", "dust", "debris", "splash", "energy", "buff", "heal",
    "flipbook", "efek", "ledakan", "asap", "api", "petir", "kilat", "sihir", "percikan",
]
_ANIM_NOUNS = ["animation", "walk cycle", "run cycle", "idle", "anim", "animasi", "motion"]
_RIG_NOUNS = ["rig", "armature"]
_CAMERA_NOUNS = ["shot", "shot list", "camera move", "camera", "dolly zoom", "dolly", "turntable", "trailer",
                 "cinematic", "kamera", "sinematik"]
_MATERIAL_NOUNS = ["material", "shader", "texture", "pbr", "tekstur"]

_ENGINE_WORDS = {"roblox": "roblox", "unity": "unity", "unreal": "unreal", "godot": "godot",
                 "three.js": "web-three", "threejs": "web-three", "webgl": "web-three"}
_STYLE_WORDS = {"low poly": "lowpoly", "low-poly": "lowpoly", "lowpoly": "lowpoly", "voxel": "voxel",
                "realistic": "realistic", "photoreal": "realistic", "stylized": "stylized",
                "stylised": "stylized", "cartoon": "stylized", "toon": "stylized"}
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


def find_skills_dir() -> Optional[Path]:
    env_dir = os.environ.get("BLENDER_KIT_SKILLS_DIR")
    if env_dir and Path(env_dir).is_dir():
        return Path(env_dir)
    here = Path(__file__).resolve()
    candidates = [
        here.parents[2] / "skills",
        Path.cwd() / "skills",
        Path.cwd() / ".agents" / "skills",
    ]
    for c in candidates:
        if c.is_dir() and (c / "blender" / "SKILL.md").is_file():
            return c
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
        return {"skills_dir": None, "count": 0, "skills": []}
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
        return {"error": "skills/ directory not found"}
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
    for word, eng in _ENGINE_WORDS.items():
        if re.search(rf"(?<![\w-]){re.escape(word)}(?![\w-])", low):
            out["engine"] = eng
            break
    for word, style in _STYLE_WORDS.items():
        if re.search(rf"(?<![\w-]){re.escape(word)}(?![\w-])", low):
            out["style"] = style
            break
    if re.search(r"(?<!\w)(subd|subdivision|film|cinematic render)(?!\w)", low):
        out["target_mode_hint"] = "film_cinematic"
    return out


def _classify_creation(head: str) -> Tuple[str, Optional[str], Optional[str], str]:
    """Decide a creation request by its head. Returns (intent, skill, matched word, reason)."""
    sig = _first_match(head, _SFX_NOUNS)
    if sig:
        return "sound effects", None, sig, "a sound is the thing being made"
    motion = _MOTION_END_RE.search(head)
    if motion and _first_match(head, _OBJECT_NOUNS + _HAND_NOUNS):
        return "animation", "blender-animate", motion.group(0).strip(), "the request is to make something move"
    sig = _first_match(head, _HAND_NOUNS)
    if sig:
        return "hands", "blender-hands", sig, "a hand is the thing being made"
    sig = _first_match(head, _OBJECT_NOUNS)
    if sig:
        return "modeling", "blender-model", sig, "an object is the thing being made"
    for intent, skill, nouns in (
        ("VFX", "blender-vfx", _EFFECT_NOUNS),
        ("animation", "blender-animate", _ANIM_NOUNS),
        ("rigging", "blender-rig", _RIG_NOUNS),
        ("cinematic camera", "blender-camera", _CAMERA_NOUNS),
        ("material", "blender-material", _MATERIAL_NOUNS),
    ):
        sig = _first_match(head, nouns)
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

    result: Dict[str, Any]
    if creation:
        intent, skill, sig, reason = _classify_creation(head)
        result = {"intent": intent, "skill": skill, "matched_signal": sig, "reason": reason}
    else:
        result = {"intent": None, "skill": None, "matched_signal": None, "reason": ""}
        for _rid, intent, skill, signals in rules:
            sig = _first_match(low, signals)
            if sig:
                result = {"intent": intent, "skill": skill, "matched_signal": sig,
                          "reason": "first matching intents.md row in priority order"}
                break
        if result["intent"] is None:
            result = {"intent": "router", "skill": "blender", "matched_signal": None,
                      "reason": "no rule matched: the router decides or asks one question"}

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
    target_mode: str = "game_realtime",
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
