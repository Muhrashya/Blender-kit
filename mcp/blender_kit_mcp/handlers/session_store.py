"""
Session Vault, Datablock Lease Table, and Atomic Context Guard for blender-kit v4.4.
Resolves OS App-Data session paths keyed to scene UUID, mirrors state into
bpy.data.texts[".blender_kit_session"], seeds template config files in zero-footprint
mode, enforces 5-role swarm datablock leases, and guards unavoidable EDIT-mode calls.
"""
import contextlib
import json
import os
import re
import shutil
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    import bpy
except ImportError:
    bpy = None  # Allows unit testing under standard python3 with mock fixtures

TARGET_MODES = ("game_realtime", "film_cinematic", "dual_cage")


def unknown_word(what: str, word: Any, valid) -> Dict[str, Any]:
    """The answer for a word no tool knows: never a silent default, always the words that work."""
    return {"error": f"unknown {what} '{word}'", "valid": [str(v) for v in valid]}


def display_rgb(value: Any) -> tuple:
    """'#RRGGBB', '#RGB' or [r, g, b] in 0-1 -> three display (sRGB) values; a word like 'blue' is an error."""
    if isinstance(value, str):
        h = value.strip().lstrip("#")
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        if len(h) != 6 or any(c not in "0123456789abcdefABCDEF" for c in h):
            raise ValueError(f"colour '{value}' is not '#RRGGBB' or [r, g, b]")
        return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    if not isinstance(value, (list, tuple)) or len(value) < 3:
        raise ValueError(f"colour {value!r} is not '#RRGGBB' or [r, g, b]")
    return tuple(float(c) for c in value[:3])


def linear_rgb(value: Any) -> tuple:
    """'#RRGGBB' (as picked on a screen) or [r, g, b] (already linear) -> linear RGB."""
    rgb = display_rgb(value)
    if not isinstance(value, str):
        return rgb
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb)


LEASE_TTL_SECONDS = 300.0
_DATABLOCK_LEASES: Dict[str, Dict[str, Any]] = {}
_SWARM_BOARD: Dict[str, Any] = {
    "orchestrator_token": None,
    "enforce_tokens": False,
    "part_spec": [],
    "landmark_graph": {},
}
_SESSION_TEXT_NAME = ".blender_kit_session"


def _os_appdata_root() -> Path:
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~\\AppData\\Local")
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    return Path(base) / "blender-kit" / "sessions"


def _find_templates_dir() -> Optional[Path]:
    here = Path(__file__).resolve()
    candidates = [
        here.parents[3] / "skills" / "blender-setup" / "templates",
        Path.cwd() / "skills" / "blender-setup" / "templates",
        Path.cwd() / ".agents" / "skills" / "blender-setup" / "templates",
    ]
    for c in candidates:
        if c.is_dir():
            return c
    return None


def _get_or_create_scene_uuid() -> str:
    if bpy is None or not getattr(bpy, "context", None) or not getattr(bpy.context, "scene", None):
        return "headless0001"
    scene = bpy.context.scene
    uid = scene.get("kit_session_uuid")
    if not uid or not isinstance(uid, str):
        uid = uuid.uuid4().hex[:12]
        scene["kit_session_uuid"] = uid
    return str(uid)


def _current_blend_stem() -> str:
    if bpy is not None and getattr(bpy, "data", None) and getattr(bpy.data, "filepath", ""):
        return Path(bpy.data.filepath).stem or "unsaved"
    return "unsaved"


def _session_renders(folder: Path) -> bool:
    """True while a background render writes into this folder (it gives a sign of life every few seconds)."""
    for pattern in ("assets/*/renders/*/progress.json", "renders/*/progress.json"):
        for p in folder.glob(pattern):
            try:
                st = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if st.get("state") in ("starting", "rendering", "encoding") and time.time() - float(st.get("beat", 0)) < 60:
                return True
    return False


def resolve_session_dir(asset_name: Optional[str] = None, target_mode: str = "game_realtime") -> str:
    local_cfg = Path.cwd() / "docs" / "blender" / "config.md"
    if local_cfg.is_file():
        cfg_text = local_cfg.read_text(encoding="utf-8", errors="ignore")
        if "session_storage: workspace" in cfg_text:
            base = Path.cwd() / "blender-out"
            out = base / asset_name if asset_name else base
            out.mkdir(parents=True, exist_ok=True)
            return str(out.resolve())

    root = _os_appdata_root()
    root.mkdir(parents=True, exist_ok=True)
    uid = _get_or_create_scene_uuid()
    stem = _current_blend_stem()
    desired_dir = root / f"{stem}_{uid}"

    # Match existing directory by *_<uid> suffix to preserve state across save/rename/move
    if not desired_dir.exists():
        for existing in root.glob(f"*_{uid}"):
            if existing.is_dir() and existing != desired_dir:
                try:
                    if _session_renders(existing):              # saved under a new name while a film renders: leave its folder alone
                        raise OSError("in use")
                    existing.rename(desired_dir)
                except OSError:
                    desired_dir = existing
                break

    desired_dir.mkdir(parents=True, exist_ok=True)
    _seed_session_config(desired_dir, target_mode=target_mode)

    if asset_name:
        asset_dir = desired_dir / "assets" / asset_name
        for sub in ("audit", "screens", "checkpoints"):
            (asset_dir / sub).mkdir(parents=True, exist_ok=True)
        return str(asset_dir.resolve())

    return str(desired_dir.resolve())


def _seed_session_config(session_dir: Path, target_mode: str = "game_realtime") -> Path:
    cfg_dir = session_dir / "config"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    tpl = _find_templates_dir()
    if tpl is None:
        return cfg_dir

    for fname in ("config.md", "ground-rules.md", "assets.md"):
        src = tpl / fname
        dst = cfg_dir / fname
        if src.is_file() and not dst.exists():
            shutil.copy2(src, dst)

    eng_dst = cfg_dir / "engine.md"
    if not eng_dst.exists():
        eng_name = "film-subd.md" if target_mode == "film_cinematic" else "generic-gltf.md"
        eng_src = tpl / "engines" / eng_name
        if not eng_src.is_file():
            eng_src = tpl / "engines" / "generic-gltf.md"
        if eng_src.is_file():
            shutil.copy2(eng_src, eng_dst)

    theme_dst = cfg_dir / "theme.md"
    if not theme_dst.exists():
        # film_cinematic sessions start realistic; otherwise the config's theme (old key: style), else lowpoly
        name = "realistic" if target_mode == "film_cinematic" else (
            _config_value(cfg_dir / "config.md", "theme") or _config_value(cfg_dir / "config.md", "style") or "lowpoly")
        theme_src = tpl / "themes" / f"{name}.md"
        if name.startswith("_") or not theme_src.is_file():
            theme_src = tpl / "themes" / "stylized.md"   # unknown theme: a neutral start the user can edit
        if theme_src.is_file():
            shutil.copy2(theme_src, theme_dst)

    return cfg_dir


def _config_value(config_md: Path, key: str) -> Optional[str]:
    """The value of `key:` in a config.md (first word, comment stripped), or None."""
    try:
        text = config_md.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None
    m = re.search(rf"^{re.escape(key)}:[ \t]*([^\s#]+)", text, re.M)
    return m.group(1).strip().lower() if m else None


def mirror_state_to_blend(state_update: Dict[str, Any]) -> Dict[str, Any]:
    if bpy is None or not getattr(bpy, "data", None) or not hasattr(bpy.data, "texts"):
        return state_update
    txt = bpy.data.texts.get(_SESSION_TEXT_NAME)
    if txt is None:
        txt = bpy.data.texts.new(_SESSION_TEXT_NAME)
    txt.use_fake_user = True
    current: Dict[str, Any] = {}
    raw = getattr(txt, "as_string", lambda: "")()
    if raw:
        try:
            current = json.loads(raw)
        except json.JSONDecodeError:
            current = {}
    current.update(state_update)
    current["updated_at"] = time.time()
    payload = json.dumps(current, indent=2)
    if hasattr(txt, "clear") and hasattr(txt, "write"):
        txt.clear()
        txt.write(payload)
    return current


def restore_state_from_blend() -> Dict[str, Any]:
    if bpy is None or not getattr(bpy, "data", None) or not hasattr(bpy.data, "texts"):
        return {}
    txt = bpy.data.texts.get(_SESSION_TEXT_NAME)
    if txt is None:
        return {}
    raw = getattr(txt, "as_string", lambda: "")()
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {}


def _prune_expired_leases() -> None:
    now = time.time()
    expired = [
        role for role, info in _DATABLOCK_LEASES.items()
        if now - info.get("acquired_at", 0.0) > info.get("ttl", LEASE_TTL_SECONDS)
    ]
    for role in expired:
        _DATABLOCK_LEASES.pop(role, None)


# Commands that change nothing in the scene, for every role at any time. A set names the actions (or kinds) of a
# mixed tool that only read.
_READ_ONLY: Dict[str, Optional[set]] = {
    "kit_audit_run_isolated": None, "kit_get_scene_info": None, "kit_get_object_info": None, "kit_look": None,
    "kit_ai_status": None, "get_scene_info": None, "get_viewport_screenshot": None, "get_object_info": None,
    "kit_render_mask_compare": None,
    "kit_theme_look": {"check"}, "kit_camera_shot": {"list", "audit"}, "kit_render_output": {"status", "list"},
    "kit_sim": {"list"}, "kit_face": {"list"},
}


def is_read_only(cmd_type: str, params: Dict[str, Any]) -> bool:
    if cmd_type not in _READ_ONLY:
        return False
    allowed = _READ_ONLY[cmd_type]
    return allowed is None or str(params.get("action") or params.get("kind") or "").lower() in allowed


def verify_lease(command: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    _prune_expired_leases()
    cmd_type = command.get("type", "")
    params = command.get("params") or {}
    agent_role = params.get("agent_role", "orchestrator")

    # The auditor is read-only at all times, not only while leases are active.
    if cmd_type == "kit_session_manage":
        act = params.get("action", "init")
        eff_caller = params.get("caller_role")
        if eff_caller is None:
            eff_caller = "orchestrator" if act in ("acquire_lease", "release_lease") else agent_role
        if eff_caller == "auditor":
            if act in ("get_state", "get_swarm_board"):
                return None
            return {
                "status": "error",
                "code": "LEASE_VIOLATION",
                "message": f"Role 'auditor' is READ_ONLY and cannot execute kit_session_manage action '{act}'.",
            }
        if act in ("acquire_lease", "release_lease", "reset_leases", "prune_checkpoints", "set_part_spec", "set_landmark_graph") and eff_caller != "orchestrator":
            return {
                "status": "error",
                "code": "LEASE_VIOLATION",
                "message": f"Role '{eff_caller}' cannot execute kit_session_manage action '{act}'; orchestrator only.",
            }
        # Anti-spoofing token check for orchestrator lease mutations
        if act in ("acquire_lease", "release_lease", "reset_leases", "prune_checkpoints"):
            orch_tok = _SWARM_BOARD.get("orchestrator_token")
            given_tok = params.get("lease_token")
            if orch_tok and (given_tok is not None or _SWARM_BOARD.get("enforce_tokens")):
                if given_tok != orch_tok:
                    return {
                        "status": "error",
                        "code": "LEASE_VIOLATION",
                        "message": "Invalid or missing orchestrator lease_token for lease mutation.",
                    }
    elif agent_role == "auditor":
        if is_read_only(cmd_type, params):
            return None
        return {
            "status": "error",
            "code": "LEASE_VIOLATION",
            "message": f"Role 'auditor' is READ_ONLY and cannot execute '{cmd_type}' "
                       f"(action={params.get('action')!r}).",
        }

    if not _DATABLOCK_LEASES:
        return None

    if cmd_type in ("execute_code", "kit_execute_code"):
        return {
            "status": "error",
            "code": "LEASE_VIOLATION",
            "message": "Raw execute_code is blocked while Phase 1 swarm datablock leases are active.",
        }

    if agent_role == "orchestrator":
        orch_tok = _SWARM_BOARD.get("orchestrator_token")
        given_tok = params.get("lease_token")
        if orch_tok and (given_tok is not None or _SWARM_BOARD.get("enforce_tokens")):
            if given_tok != orch_tok:
                return {
                    "status": "error",
                    "code": "LEASE_VIOLATION",
                    "message": "Role 'orchestrator' call rejected: invalid or missing orchestrator_token.",
                }
        return None

    if cmd_type in ("kit_session_manage", "kit_checkpoint") or is_read_only(cmd_type, params):
        return None

    lease_info = _DATABLOCK_LEASES.get(agent_role)
    if not lease_info:
        return {
            "status": "error",
            "code": "LEASE_VIOLATION",
            "message": f"Role '{agent_role}' holds no active datablock lease.",
        }

    expected_tok = lease_info.get("token")
    given_tok = params.get("lease_token")
    if expected_tok and (given_tok is not None or _SWARM_BOARD.get("enforce_tokens")):
        if given_tok != expected_tok:
            return {
                "status": "error",
                "code": "LEASE_VIOLATION",
                "message": f"Role '{agent_role}' lease_token mismatch or missing.",
            }

    prefixes: List[str] = lease_info.get("prefixes", [])
    candidates: List[str] = []
    for key in ("name", "obj_name", "target_name", "material_name", "armature_name", "lp_obj_name", "attach_object", "surface"):
        val = params.get(key)
        if isinstance(val, str) and val:
            candidates.append(val)
    for list_key in ("join_objects", "bind_meshes", "assign_materials", "objects", "obj_names"):
        val_list = params.get(list_key)
        if isinstance(val_list, list):
            for item in val_list:
                if isinstance(item, str) and item:
                    candidates.append(item)
                elif isinstance(item, dict) and item.get("mesh_name"):
                    candidates.append(str(item["mesh_name"]))

    if not candidates:
        return {
            "status": "error",
            "code": "LEASE_VIOLATION",
            "message": f"Role '{agent_role}' command '{cmd_type}' requires an explicit leased datablock target.",
        }

    for target in candidates:
        if not any(target.startswith(pfx) for pfx in prefixes):
            return {
                "status": "error",
                "code": "LEASE_VIOLATION",
                "message": f"Role '{agent_role}' lease {prefixes} does not permit modifying '{target}'.",
            }
    return None


@contextlib.contextmanager
def atomic_context_guard(target_obj: Any, mode: str = "EDIT", extra_selected: Optional[List[Any]] = None):
    if bpy is None or target_obj is None or not getattr(bpy, "context", None):
        yield
        return

    view_layer = bpy.context.view_layer
    prev_active_name = view_layer.objects.active.name if view_layer.objects.active else None
    prev_mode = view_layer.objects.active.mode if view_layer.objects.active else "OBJECT"
    prev_selected_names = [o.name for o in bpy.context.selected_objects]

    prev_hide_vp = getattr(target_obj, "hide_viewport", False)
    prev_hide_get = target_obj.hide_get() if hasattr(target_obj, "hide_get") else False

    try:
        if hasattr(target_obj, "hide_viewport"):
            target_obj.hide_viewport = False
        if hasattr(target_obj, "hide_set"):
            target_obj.hide_set(False)

        if view_layer.objects.active and view_layer.objects.active.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")

        bpy.ops.object.select_all(action="DESELECT")
        target_obj.select_set(True)
        if extra_selected:
            for extra in extra_selected:
                if extra is not None and hasattr(extra, "select_set"):
                    extra.select_set(True)
        view_layer.objects.active = target_obj

        if mode != "OBJECT":
            bpy.ops.object.mode_set(mode=mode)
        yield
    finally:
        try:
            if view_layer.objects.active and view_layer.objects.active.mode != "OBJECT":
                bpy.ops.object.mode_set(mode="OBJECT")
            bpy.ops.object.select_all(action="DESELECT")
            if hasattr(target_obj, "name") and target_obj.name in bpy.data.objects:
                if hasattr(target_obj, "hide_viewport"):
                    target_obj.hide_viewport = prev_hide_vp
                if hasattr(target_obj, "hide_set"):
                    target_obj.hide_set(prev_hide_get)
            for s_name in prev_selected_names:
                sobj = bpy.data.objects.get(s_name)
                if sobj and sobj.name in view_layer.objects:
                    sobj.select_set(True)
            if prev_active_name and prev_active_name in view_layer.objects:
                view_layer.objects.active = bpy.data.objects.get(prev_active_name)
                if prev_mode != "OBJECT":
                    bpy.ops.object.mode_set(mode=prev_mode)
        except Exception:
            pass


def kit_checkpoint(
    asset_name: str = "Scene",
    tag: str = "pre_edit",
    keep_last: int = 5,
    agent_role: str = "orchestrator",
) -> Dict[str, Any]:
    session_asset_dir = Path(resolve_session_dir(asset_name))
    chk_dir = session_asset_dir / "checkpoints"
    chk_dir.mkdir(parents=True, exist_ok=True)

    # During active Phase 1 specialist leases, avoid blocking main thread with full disk saves
    if _DATABLOCK_LEASES and agent_role not in ("orchestrator", ""):
        mirror_state_to_blend({"last_subagent_tag": f"{agent_role}:{tag}"})
        return {"checkpoint": "in_memory_mirror", "agent_role": agent_role, "tag": tag, "bytes": 0}

    path = chk_dir / f"{tag}.blend"
    if bpy is not None and hasattr(bpy, "ops") and hasattr(bpy.ops, "wm"):
        bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=True)
    else:
        path.write_bytes(b"MOCK_BLEND_CHECKPOINT")

    # Prune oldest checkpoints beyond keep_last
    all_blends = sorted(chk_dir.glob("*.blend"), key=lambda p: p.stat().st_mtime)
    max_keep = max(1, int(keep_last))
    while len(all_blends) > max_keep:
        oldest = all_blends.pop(0)
        try:
            oldest.unlink()
        except OSError:
            pass

    mirror_state_to_blend({"last_checkpoint": str(path), "asset_name": asset_name})
    return {"checkpoint": str(path), "bytes": path.stat().st_size if path.exists() else 0}


ensure_checkpoint = kit_checkpoint


def kit_session_manage(
    action: str = "init",
    asset_name: str = "Scene",
    target_mode: str = "game_realtime",
    agent_role: str = "orchestrator",
    lease_prefixes: Optional[List[str]] = None,
    keep_last: int = 5,
    enforce_tokens: Optional[bool] = None,
    part_spec: Optional[List[Dict[str, Any]]] = None,
    landmark_graph: Optional[Dict[str, List[float]]] = None,
) -> Dict[str, Any]:
    if target_mode not in TARGET_MODES:
        return unknown_word("target_mode", target_mode, TARGET_MODES)
    _prune_expired_leases()
    session_root = Path(resolve_session_dir(None, target_mode=target_mode))
    asset_dir = Path(resolve_session_dir(asset_name, target_mode=target_mode))
    cfg_dir = session_root / "config"

    if action == "init":
        if not _SWARM_BOARD.get("orchestrator_token"):
            _SWARM_BOARD["orchestrator_token"] = f"orch_{uuid.uuid4().hex[:16]}"
        if enforce_tokens is not None:
            _SWARM_BOARD["enforce_tokens"] = bool(enforce_tokens)
        state = mirror_state_to_blend({
            "session_dir": str(session_root),
            "asset_dir": str(asset_dir),
            "config_dir": str(cfg_dir),
            "target_mode": target_mode,
        })
        return {
            "action": "init",
            "session_dir": str(session_root),
            "asset_dir": str(asset_dir),
            "config_dir": str(cfg_dir),
            "target_mode": target_mode,
            "orchestrator_token": _SWARM_BOARD["orchestrator_token"],
            "enforce_tokens": _SWARM_BOARD["enforce_tokens"],
            "state": state,
        }

    elif action == "acquire_lease":
        prefixes = [p for p in (lease_prefixes or []) if isinstance(p, str) and p]
        for other_role, info in _DATABLOCK_LEASES.items():
            if other_role == agent_role:
                continue
            for existing_pfx in info.get("prefixes", []):
                for new_pfx in prefixes:
                    if new_pfx.startswith(existing_pfx) or existing_pfx.startswith(new_pfx):
                        return {
                            "error": f"Lease conflict: prefix '{new_pfx}' for '{agent_role}' overlaps '{existing_pfx}' held by '{other_role}'.",
                            "code": "LEASE_CONFLICT",
                            "active_leases": list(_DATABLOCK_LEASES.keys()),
                        }
        if not _SWARM_BOARD.get("orchestrator_token"):
            _SWARM_BOARD["orchestrator_token"] = f"orch_{uuid.uuid4().hex[:16]}"
        if enforce_tokens is not None:
            _SWARM_BOARD["enforce_tokens"] = bool(enforce_tokens)
        lease_token = f"ls_{agent_role}_{uuid.uuid4().hex[:12]}"
        _DATABLOCK_LEASES[agent_role] = {
            "prefixes": prefixes,
            "acquired_at": time.time(),
            "ttl": LEASE_TTL_SECONDS,
            "token": lease_token,
        }
        return {
            "action": "acquire_lease",
            "agent_role": agent_role,
            "prefixes": prefixes,
            "lease_token": lease_token,
            "active_leases": list(_DATABLOCK_LEASES.keys()),
        }

    elif action == "release_lease":
        _DATABLOCK_LEASES.pop(agent_role, None)
        return {"action": "release_lease", "agent_role": agent_role, "active_leases": list(_DATABLOCK_LEASES.keys())}

    elif action == "reset_leases":
        _DATABLOCK_LEASES.clear()
        _SWARM_BOARD["enforce_tokens"] = False
        return {"action": "reset_leases", "active_leases": []}

    elif action == "set_part_spec":
        _SWARM_BOARD["part_spec"] = list(part_spec or [])
        mirror_state_to_blend({"part_spec": _SWARM_BOARD["part_spec"]})
        return {"action": "set_part_spec", "parts": len(_SWARM_BOARD["part_spec"])}

    elif action == "set_landmark_graph":
        _SWARM_BOARD["landmark_graph"] = dict(landmark_graph or {})
        mirror_state_to_blend({"landmark_graph": _SWARM_BOARD["landmark_graph"]})
        return {"action": "set_landmark_graph", "landmarks": len(_SWARM_BOARD["landmark_graph"])}

    elif action == "get_swarm_board":
        return {
            "action": "get_swarm_board",
            "enforce_tokens": _SWARM_BOARD["enforce_tokens"],
            "active_leases": {k: v["prefixes"] for k, v in _DATABLOCK_LEASES.items()},
            "part_spec": _SWARM_BOARD["part_spec"],
            "landmark_graph": _SWARM_BOARD["landmark_graph"],
        }

    elif action == "prune_checkpoints":
        chk_dir = asset_dir / "checkpoints"
        removed = 0
        if chk_dir.is_dir():
            blends = sorted(chk_dir.glob("*.blend"), key=lambda p: p.stat().st_mtime)
            while len(blends) > max(1, int(keep_last)):
                old = blends.pop(0)
                try:
                    old.unlink()
                    removed += 1
                except OSError:
                    pass
        return {"action": "prune_checkpoints", "removed": removed, "keep_last": keep_last}

    elif action == "get_state":
        restored = restore_state_from_blend()
        return {
            "action": "get_state",
            "session_dir": str(session_root),
            "asset_dir": str(asset_dir),
            "config_dir": str(cfg_dir),
            "active_leases": {k: v["prefixes"] for k, v in _DATABLOCK_LEASES.items()},
            "blend_state": restored,
        }

    return {"error": f"Unknown session_manage action '{action}'"}
