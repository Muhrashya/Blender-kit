"""
Server-Side Skill Gateway for blender-kit v4.0.
Discovers all 21 skills under skills/, classifies user prompts via intents.md,
serves SKILL.md briefs directly through MCP, issues stage tokens, and enforces
pre-execution skill gating (strict | balanced | off) before Blender mutations.
"""
import os
import re
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


_GATEWAY_STATE: Dict[str, Any] = {
    "mode": "strict",  # "strict" | "balanced" | "off"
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
}

# Stage-to-recommended-tools advisory map
_STAGE_TOOLS: Dict[str, List[str]] = {
    "blender": ["session_manage", "skill_gateway", "get_scene_info", "look"],
    "blender-setup": ["session_manage", "get_scene_info"],
    "blender-ref": ["get_scene_info", "look", "session_manage"],
    "blender-model": [
        "workflow_checkpoint", "mesh_create_primitive", "mesh_bmesh_edit",
        "mesh_subd_and_loops", "mesh_modifier", "curve_create_tube",
        "mesh_transform_and_assemble", "mesh_clean_and_strip_shells",
        "node_graph_build", "generate_3d_start", "generate_3d_status",
        "generate_3d_import", "look", "audit_run_isolated",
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

# Built-in fallback priority rules matching skills/blender/references/intents.md
_DEFAULT_INTENT_RULES: List[Tuple[int, str, str, List[str]]] = [
    (2, "hands", "blender-hands", ["hand", "finger", "thumb", "glove", "paw", "claw", "tangan", "jari"]),
    (3, "fix topology", "blender-topology-fix", ["fix topology", "repair", "clean up mesh", "bad flow", "ngon", "pole", "double shell", "rapikan", "perbaiki topologi"]),
    (5, "retopology", "blender-retopo", ["retopo", "high poly to low poly", "sculpt", "ai mesh", "remesh", "quadriflow"]),
    (8, "rigging", "blender-rig", ["rig", "bone", "armature", "skin", "weights", "ik", "constraints", "kdtree", "deform"]),
    (4, "topology rules", "blender-topology", ["topology", "edge flow", "loops", "quads", "triangles", "quads to tris", "polycount", "tris", "budget", "subd", "holding loops", "crease", "dual cage"]),
    (6, "UV and bake", "blender-uv-bake", ["uv", "unwrap", "seam", "texel", "facet atlas", "zero bleed", "conformal", "bake", "normal map", "ao"]),
    (7, "material", "blender-material", ["material", "shader", "node graph", "pbr", "texture", "metal", "wood", "stone", "crystal", "glow", "emission", "compositor", "bloom", "glare"]),
    (9, "animation", "blender-animate", ["animate", "animation", "walk", "run", "idle", "attack", "wave", "floating", "loop", "clip", "keyframe"]),
    (10, "VFX", "blender-vfx", ["vfx", "gleam", "starburst", "glint", "slash", "explosion", "smoke", "fire", "aura", "shockwave", "beam", "trail", "particle", "efek"]),
    (11, "export", "blender-export", ["export", "fbx", "glb", "gltf", "usd", "alembic", "roblox", "unity", "unreal", "godot", "ekspor"]),
    (12, "QA", "blender-qa", ["check", "audit", "ready?", "ship?", "review", "qa", "cek"]),
    (15, "setup", "blender-setup", ["install", "setup", "connect mcp", "engine profile", "doctor"]),
    (14, "diagnose", "blender-diagnose", ["why", "kenapa", "wrong", "looks weird", "dark", "black", "flipped", "error", "bug", "what is", "apa itu"]),
    (13, "modeling", "blender-model", ["model", "build", "make", "create", "bevel", "subdivide", "extrude", "inset", "lathe", "curve", "geometry nodes", "meshy", "tripo", "sword", "prop", "character", "creature", "weapon", "vehicle", "building", "buat", "bikin"]),
]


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


def classify_intent(prompt: str) -> Dict[str, Any]:
    low = (prompt or "").strip().lower()
    if not low:
        return {"intent": "router", "skill": "blender", "matched_signal": None}
    for _prio, intent, skill, signals in _DEFAULT_INTENT_RULES:
        for sig in signals:
            if re.search(rf"\b{re.escape(sig)}\b", low) if sig.isalnum() else (sig in low):
                return {"intent": intent, "skill": skill, "matched_signal": sig}
    return {"intent": "modeling", "skill": "blender-model", "matched_signal": None}


def enter_stage(
    prompt: str = "",
    skill_name: Optional[str] = None,
    target_mode: str = "game_realtime",
    swarm_mode: str = "auto",
    gateway_mode: Optional[str] = None,
) -> Dict[str, Any]:
    if gateway_mode in ("strict", "balanced", "off"):
        _GATEWAY_STATE["mode"] = gateway_mode

    classified = classify_intent(prompt) if not skill_name else {
        "intent": skill_name.replace("blender-", ""),
        "skill": skill_name,
        "matched_signal": "explicit",
    }
    chosen_skill = classified["skill"]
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
        "stage_token": token,
        "target_mode": target_mode,
        "swarm_mode": swarm_mode,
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
                f"Call skill_gateway(prompt=...) to follow Blender-Kit rules and Q1..Qn checks."
            ),
        }

    if stage_token is not None and expected_tok and stage_token != expected_tok:
        return {
            "allowed": False,
            "code": "INVALID_STAGE_TOKEN",
            "message": f"Provided stage_token does not match active stage '{active}'.",
        }

    return {"allowed": True, "mode": mode, "active_stage": active}
