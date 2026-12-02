"""
Optional Meshy AI & Tripo AI 3D Generation Extensions for blender-kit v4.0.
Both providers are DISABLED by default and require explicit user opt-in + API key
(via Blender Add-on Sidebar/Preferences or MESHY_API_KEY / TRIPO_API_KEY env vars).
Uses Python stdlib urllib only (zero third-party dependencies inside Blender).
Automatically routes imported GLB meshes through Blender-Kit shell cleanup & audits.
"""
import base64
import json
import mimetypes
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional

try:
    import bpy
except ImportError:
    bpy = None

try:
    from .session_store import resolve_session_dir, atomic_context_guard
    from .modeling_subd import _get_or_create_collection
    from .target_compile import kit_clean_and_strip_shells
    from .audits import kit_audit_run_isolated
except ImportError:
    from session_store import resolve_session_dir, atomic_context_guard
    from modeling_subd import _get_or_create_collection
    from target_compile import kit_clean_and_strip_shells
    from audits import kit_audit_run_isolated


MESHY_API_BASE = "https://api.meshy.ai/openapi"
MESHY_DEFAULT_MODEL = "latest"
TRIPO_DEFAULT_MODEL = "v2.5-20250123"
_USER_AGENT = "blender-kit-mcp/4.0.0"

# Tracks active job endpoints (e.g., text-to-3d vs image-to-3d for Meshy)
_AI_JOBS: Dict[str, Dict[str, Any]] = {}


def _get_provider_config(provider: str) -> Dict[str, Any]:
    p = (provider or "").strip().lower()
    sc = getattr(bpy.context, "scene", None) if bpy else None
    if p == "meshy":
        env_key = os.environ.get("MESHY_API_KEY", "").strip()
        sc_enabled = bool(getattr(sc, "kit_meshy_enabled", False)) if sc else False
        sc_key = str(getattr(sc, "kit_meshy_api_key", "")).strip() if sc else ""
        sc_model = str(getattr(sc, "kit_meshy_model", MESHY_DEFAULT_MODEL)).strip() if sc else MESHY_DEFAULT_MODEL
        key = sc_key or env_key
        enabled = sc_enabled or bool(os.environ.get("BLENDER_KIT_ENABLE_MESHY") == "1")
        return {
            "provider": "meshy",
            "enabled": enabled,
            "has_api_key": bool(key),
            "api_key": key,
            "model": sc_model or MESHY_DEFAULT_MODEL,
            "base_url": MESHY_API_BASE,
        }
    if p == "tripo":
        env_key = os.environ.get("TRIPO_API_KEY", "").strip()
        sc_enabled = bool(getattr(sc, "kit_tripo_enabled", False)) if sc else False
        sc_key = str(getattr(sc, "kit_tripo_api_key", "")).strip() if sc else ""
        sc_domain = str(getattr(sc, "kit_tripo_domain", "ai")).strip() if sc else "ai"
        sc_model = str(getattr(sc, "kit_tripo_model", TRIPO_DEFAULT_MODEL)).strip() if sc else TRIPO_DEFAULT_MODEL
        key = sc_key or env_key
        enabled = sc_enabled or bool(os.environ.get("BLENDER_KIT_ENABLE_TRIPO") == "1")
        dom = "com" if sc_domain == "com" else "ai"
        return {
            "provider": "tripo",
            "enabled": enabled,
            "has_api_key": bool(key),
            "api_key": key,
            "domain": dom,
            "model": sc_model or TRIPO_DEFAULT_MODEL,
            "base_url": f"https://api.tripo3d.{dom}/v2/openapi",
        }
    return {"provider": p, "enabled": False, "has_api_key": False, "api_key": "", "error": f"Unknown provider '{provider}'"}


def _http_json(url: str, api_key: str, payload: Optional[Dict[str, Any]] = None, method: Optional[str] = None) -> Dict[str, Any]:
    headers = {
        "Authorization": f"Bearer {api_key}",
        "User-Agent": _USER_AGENT,
        "Content-Type": "application/json",
    }
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method or ("POST" if data is not None else "GET"))
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="ignore")
        return {"error": f"HTTP {exc.code}: {body[:400]}"}
    except Exception as exc:
        return {"error": f"Request failed: {exc}"}


def _image_to_data_uri(image_path: str) -> str:
    if image_path.startswith(("http://", "https://", "data:")):
        return image_path
    p = Path(image_path)
    if not p.is_file():
        raise FileNotFoundError(f"Image file not found: {image_path}")
    mime, _ = mimetypes.guess_type(str(p))
    mime = mime or "image/png"
    b64 = base64.b64encode(p.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def kit_ai_status() -> Dict[str, Any]:
    m = _get_provider_config("meshy")
    t = _get_provider_config("tripo")
    return {
        "meshy": {
            "enabled": m["enabled"],
            "has_api_key": m["has_api_key"],
            "model": m["model"],
            "ready": bool(m["enabled"] and m["has_api_key"]),
        },
        "tripo": {
            "enabled": t["enabled"],
            "has_api_key": t["has_api_key"],
            "domain": t["domain"],
            "model": t["model"],
            "ready": bool(t["enabled"] and t["has_api_key"]),
        },
    }


def kit_generate_3d_start(
    provider: str = "meshy",
    prompt: str = "",
    image_path: Optional[str] = None,
    model: Optional[str] = None,
    pose: Optional[str] = None,
    target_polycount: Optional[int] = None,
) -> Dict[str, Any]:
    cfg = _get_provider_config(provider)
    if cfg.get("error"):
        return cfg
    if not cfg["enabled"]:
        return {
            "error": (
                f"Optional extension '{cfg['provider']}' is disabled. "
                f"Enable it in Blender Sidebar > Blender-Kit > Optional AI Extensions "
                f"(or set BLENDER_KIT_ENABLE_{cfg['provider'].upper()}=1)."
            ),
            "code": "EXTENSION_DISABLED",
        }
    if not cfg["has_api_key"]:
        return {
            "error": f"API key missing for '{cfg['provider']}'. Set it in Blender-Kit sidebar or {cfg['provider'].upper()}_API_KEY.",
            "code": "API_KEY_MISSING",
        }

    p = cfg["provider"]
    if p == "meshy":
        if image_path:
            endpoint = f"{cfg['base_url']}/v1/image-to-3d"
            payload: Dict[str, Any] = {
                "image_url": _image_to_data_uri(image_path),
                "ai_model": model or cfg["model"],
                "should_remesh": True,
            }
            if target_polycount:
                payload["target_polycount"] = int(target_polycount)
            kind = "image-to-3d"
        else:
            if not prompt.strip():
                return {"error": "Either prompt or image_path is required."}
            endpoint = f"{cfg['base_url']}/v2/text-to-3d"
            payload = {
                "mode": "preview",
                "prompt": prompt.strip()[:800],
                "ai_model": model or cfg["model"],
            }
            if pose in ("a-pose", "t-pose"):
                payload["pose_mode"] = pose
            if target_polycount:
                payload["target_polycount"] = int(target_polycount)
            kind = "text-to-3d"

        resp = _http_json(endpoint, cfg["api_key"], payload=payload, method="POST")
        if resp.get("error"):
            return resp
        task_id = str(resp.get("result") or resp.get("id") or "")
        _AI_JOBS[task_id] = {"provider": "meshy", "kind": kind, "endpoint": endpoint}
        return {"provider": "meshy", "kind": kind, "task_id": task_id, "status": "PENDING"}

    elif p == "tripo":
        endpoint = f"{cfg['base_url']}/task"
        if image_path:
            if not image_path.startswith(("http://", "https://")):
                return {"error": "Tripo image_to_model requires an HTTPS image URL (or use Meshy for local files)."}
            payload = {
                "type": "image_to_model",
                "model_version": model or cfg["model"],
                "file": {"type": "png", "url": image_path},
            }
            kind = "image_to_model"
        else:
            if not prompt.strip():
                return {"error": "Either prompt or image_path is required."}
            payload = {
                "type": "text_to_model",
                "model_version": model or cfg["model"],
                "prompt": prompt.strip()[:1024],
            }
            kind = "text_to_model"
        resp = _http_json(endpoint, cfg["api_key"], payload=payload, method="POST")
        if resp.get("error"):
            return resp
        data = resp.get("data") or {}
        task_id = str(data.get("task_id") or "")
        _AI_JOBS[task_id] = {"provider": "tripo", "kind": kind, "endpoint": endpoint}
        return {"provider": "tripo", "kind": kind, "task_id": task_id, "status": "PENDING"}

    return {"error": f"Unsupported provider '{provider}'"}


def kit_generate_3d_status(provider: str = "meshy", task_id: str = "") -> Dict[str, Any]:
    if not task_id:
        return {"error": "task_id is required"}
    cfg = _get_provider_config(provider)
    if cfg.get("error"):
        return cfg
    if not cfg["enabled"] or not cfg["has_api_key"]:
        return {"error": f"Provider '{cfg['provider']}' is not enabled or missing API key."}

    meta = _AI_JOBS.get(task_id, {})
    if cfg["provider"] == "meshy":
        base = meta.get("endpoint") or f"{cfg['base_url']}/v2/text-to-3d"
        resp = _http_json(f"{base}/{task_id}", cfg["api_key"], method="GET")
        if resp.get("error"):
            return resp
        urls = resp.get("model_urls") or {}
        return {
            "provider": "meshy",
            "task_id": task_id,
            "status": resp.get("status", "UNKNOWN"),
            "progress": resp.get("progress", 0),
            "model_url": urls.get("glb") or urls.get("fbx"),
        }
    else:
        resp = _http_json(f"{cfg['base_url']}/task/{task_id}", cfg["api_key"], method="GET")
        if resp.get("error"):
            return resp
        data = resp.get("data") or {}
        out = data.get("output") or {}
        return {
            "provider": "tripo",
            "task_id": task_id,
            "status": str(data.get("status", "UNKNOWN")).upper(),
            "progress": data.get("progress", 0),
            "model_url": out.get("pbr_model") or out.get("model"),
        }


def kit_generate_3d_import(
    provider: str = "meshy",
    task_id: str = "",
    model_url: Optional[str] = None,
    asset_name: str = "AI_Asset",
    auto_clean: bool = True,
    target_mode: str = "game_realtime",
    tri_budget: int = 4000,
) -> Dict[str, Any]:
    resolved_url = model_url
    if not resolved_url and task_id:
        st = kit_generate_3d_status(provider=provider, task_id=task_id)
        if st.get("error"):
            return st
        resolved_url = st.get("model_url")
    if not resolved_url:
        return {"error": "Provide either model_url (local .glb or https URL) or a completed task_id."}

    imports_dir = Path(resolve_session_dir(asset_name, target_mode=target_mode)) / "imports"
    imports_dir.mkdir(parents=True, exist_ok=True)
    if resolved_url.startswith(("http://", "https://")):
        local_glb = imports_dir / f"{asset_name}_raw.glb"
        req = urllib.request.Request(resolved_url, headers={"User-Agent": _USER_AGENT})
        with urllib.request.urlopen(req, timeout=90) as resp:
            local_glb.write_bytes(resp.read())
    else:
        local_glb = Path(resolved_url)
        if not local_glb.is_file():
            return {"error": f"Local model file not found: {resolved_url}"}

    before = set(bpy.data.objects.keys())
    bpy.ops.import_scene.gltf(filepath=str(local_glb))
    after = [bpy.data.objects[n] for n in bpy.data.objects.keys() if n not in before]
    meshes = [o for o in after if o.type == "MESH"]

    col = _get_or_create_collection(f"COL_{asset_name}")
    imported_names = []
    for idx, o in enumerate(meshes):
        target_name = f"SM_{asset_name}" if len(meshes) == 1 else f"SM_{asset_name}_{idx:02d}"
        o.name = target_name
        for c in list(o.users_collection):
            c.objects.unlink(o)
        col.objects.link(o)
        imported_names.append(o.name)

    clean_reports = []
    audit_report = None
    if auto_clean and imported_names:
        for mname in imported_names:
            clean_reports.append(kit_clean_and_strip_shells(mname, flat_shade=(target_mode == "game_realtime")))
        audit_report = kit_audit_run_isolated(
            audit_type="mesh",
            target_objects=imported_names,
            target_mode=target_mode,
            budget=tri_budget,
            asset_name=asset_name,
        )

    return {
        "provider": provider,
        "source_file": str(local_glb),
        "collection": col.name,
        "imported_meshes": imported_names,
        "auto_cleaned": bool(auto_clean),
        "clean_reports": clean_reports,
        "initial_audit": audit_report,
    }
