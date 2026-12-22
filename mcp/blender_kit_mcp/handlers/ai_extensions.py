"""
Optional Meshy AI (API v2) & Tripo AI (API v3) 3D Generation Extensions for blender-kit v4.3.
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
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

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
MESHY_DEFAULT_TEXTURE_MODEL = "meshy-7"
TRIPO_DEFAULT_MODEL = "v3.1-20260211"
_USER_AGENT = "blender-kit-mcp/4.3.0"
# Image types Tripo V3 file objects accept (its docs: webp, png, jpeg/jpg, bmp, tiff).
_IMAGE_TYPES = {".png": "png", ".jpg": "jpg", ".jpeg": "jpg", ".webp": "webp", ".bmp": "bmp", ".tif": "tiff", ".tiff": "tiff"}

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
            # Tripo API V3; V2 (api.tripo3d.*/v2/openapi) is being shut down.
            "base_url": f"https://openapi.tripo3d.{dom}/v3",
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


def _http_multipart_file(url: str, api_key: str, file_path: str, field: str = "file") -> Dict[str, Any]:
    """POST one file as multipart/form-data (stdlib only). Used for Tripo's /v3/files upload."""
    p = Path(file_path)
    boundary = "----blenderkit" + uuid.uuid4().hex
    mime = mimetypes.guess_type(str(p))[0] or "application/octet-stream"
    safe_name = p.name.replace('"', "").replace("\r", "").replace("\n", "")
    body = b"".join([
        f"--{boundary}\r\n".encode("utf-8"),
        f'Content-Disposition: form-data; name="{field}"; filename="{safe_name}"\r\n'.encode("utf-8"),
        f"Content-Type: {mime}\r\n\r\n".encode("utf-8"),
        p.read_bytes(),
        f"\r\n--{boundary}--\r\n".encode("utf-8"),
    ])
    headers = {
        "Authorization": f"Bearer {api_key}",
        "User-Agent": _USER_AGENT,
        "Content-Type": f"multipart/form-data; boundary={boundary}",
    }
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return {"error": f"HTTP {exc.code}: {exc.read().decode('utf-8', errors='ignore')[:400]}"}
    except Exception as exc:
        return {"error": f"Upload failed: {exc}"}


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


def _image_type(path_or_url: str) -> Optional[str]:
    suffix = Path(urllib.parse.urlparse(path_or_url).path).suffix.lower()
    return _IMAGE_TYPES.get(suffix)


def _tripo_model(requested: Optional[str], cfg: Dict[str, Any]) -> Tuple[str, Optional[str]]:
    """V3 needs a model id; V1/V2-era ids (e.g. v2.5-20250123, retired 1 Dec 2026) are replaced."""
    model = (requested or cfg.get("model") or TRIPO_DEFAULT_MODEL).strip()
    if model.lower().startswith(("v1.", "v2.")):
        return TRIPO_DEFAULT_MODEL, f"Tripo model '{model}' is a V2-era id; used '{TRIPO_DEFAULT_MODEL}' instead."
    return model, None


def _tripo_file_object(cfg: Dict[str, Any], path_or_url: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Tripo V3 file object: {"type", "url"} for an https URL, {"type", "file_token"} after uploading a local file."""
    src = str(path_or_url).strip()
    if src.startswith("data:"):
        return None, "Tripo does not accept base64 data URIs; pass a local file path or an https URL."
    ftype = _image_type(src)
    if not ftype:
        return None, f"Unsupported image type for Tripo: '{src}' (use .png, .jpg, .jpeg, .webp, .bmp or .tiff)."
    if src.startswith(("http://", "https://")):
        return {"type": ftype, "url": src}, None
    if not Path(src).is_file():
        return None, f"Image file not found: {src}"
    up = _http_multipart_file(f"{cfg['base_url']}/files", cfg["api_key"], src)
    if up.get("error"):
        return None, up["error"]
    token = (up.get("data") or {}).get("file_token")
    if not token:
        return None, f"Tripo upload returned no file_token: {str(up)[:200]}"
    return {"type": ftype, "file_token": token}, None


def kit_ai_status() -> Dict[str, Any]:
    m = _get_provider_config("meshy")
    t = _get_provider_config("tripo")
    return {
        "meshy": {
            "enabled": m["enabled"],
            "has_api_key": m["has_api_key"],
            "model": m["model"],
            "api": "v2",
            "multi_view": "1-4 images, front first",
            "ready": bool(m["enabled"] and m["has_api_key"]),
        },
        "tripo": {
            "enabled": t["enabled"],
            "has_api_key": t["has_api_key"],
            "domain": t["domain"],
            "model": t["model"],
            "api": "v3",
            "multi_view": "[front, left, back, right]; front plus at least one more",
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
    image_paths: Optional[List[Optional[str]]] = None,
    texture_model: Optional[str] = None,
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

    views = list(image_paths or [])
    real_views = [v for v in views if v]
    p = cfg["provider"]
    if p == "meshy":
        try:
            if real_views:
                if len(real_views) > 4:
                    return {"error": "Meshy multi-image accepts 1 to 4 images (front first)."}
                endpoint = f"{cfg['base_url']}/v2/multi-image-to-3d"
                payload: Dict[str, Any] = {"image_urls": [_image_to_data_uri(v) for v in real_views]}
                kind = "multi-image-to-3d"
            elif image_path:
                endpoint = f"{cfg['base_url']}/v2/image-to-3d"
                payload = {"image_url": _image_to_data_uri(image_path)}
                kind = "image-to-3d"
            else:
                kind = "text-to-3d"
        except FileNotFoundError as exc:
            return {"error": str(exc)}
        if kind != "text-to-3d":
            payload.update({
                "ai_model": model or cfg["model"],
                "should_remesh": True,
                "should_texture": True,
                "texture_model": texture_model or MESHY_DEFAULT_TEXTURE_MODEL,
                "target_formats": ["glb"],
            })
            if target_polycount:
                payload["target_polycount"] = int(target_polycount)
        else:
            if not prompt.strip():
                return {"error": "Either prompt, image_path or image_paths is required."}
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

        resp = _http_json(endpoint, cfg["api_key"], payload=payload, method="POST")
        if resp.get("error"):
            return resp
        task_id = str(resp.get("id") or resp.get("result") or "")
        _AI_JOBS[task_id] = {"provider": "meshy", "kind": kind, "endpoint": endpoint}
        return {"provider": "meshy", "kind": kind, "task_id": task_id, "status": "PENDING",
                "views": len(real_views) if kind == "multi-image-to-3d" else None}

    elif p == "tripo":
        model_id, notice = _tripo_model(model, cfg)
        if views:
            if len(views) > 4:
                return {"error": "Tripo multiview takes 4 slots: [front, left, back, right]."}
            slots_in = (views + [None] * 4)[:4]
            if not slots_in[0]:
                return {"error": "Tripo multiview needs the front view in slot 0."}
            if len(real_views) < 2:
                return {"error": "Tripo multiview needs the front view plus at least one more view."}
            slots: List[Dict[str, Any]] = []
            for v in slots_in:
                if not v:
                    slots.append({})
                    continue
                fobj, err = _tripo_file_object(cfg, v)
                if err:
                    return {"error": err}
                slots.append(fobj)
            endpoint = f"{cfg['base_url']}/generation/multiview-to-model"
            payload = {"files": slots, "model": model_id}
            kind = "multiview_to_model"
        elif image_path:
            fobj, err = _tripo_file_object(cfg, image_path)
            if err:
                return {"error": err}
            endpoint = f"{cfg['base_url']}/generation/image-to-model"
            payload = {"file": fobj, "model": model_id}
            kind = "image_to_model"
        else:
            if not prompt.strip():
                return {"error": "Either prompt, image_path or image_paths is required."}
            endpoint = f"{cfg['base_url']}/generation/text-to-model"
            payload = {"prompt": prompt.strip()[:1024], "model": model_id}
            kind = "text_to_model"
        resp = _http_json(endpoint, cfg["api_key"], payload=payload, method="POST")
        if resp.get("error"):
            return resp
        data = resp.get("data") or {}
        task_id = str(data.get("task_id") or "")
        _AI_JOBS[task_id] = {"provider": "tripo", "kind": kind, "endpoint": endpoint}
        out = {"provider": "tripo", "kind": kind, "task_id": task_id, "status": "QUEUED", "model": model_id,
               "note": "Tripo model URLs expire a few minutes after the task succeeds: import right away."}
        if notice:
            out["notice"] = notice
        return out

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
        kind = meta.get("kind")
        if kind != "text-to-3d":
            # API v2: every task type except Text to 3D is read through /v2/tasks/{id}.
            resp = _http_json(f"{cfg['base_url']}/v2/tasks/{task_id}", cfg["api_key"], method="GET")
            if not resp.get("error") or kind:
                if resp.get("error"):
                    return resp
                output = resp.get("output") or {}
                urls = output.get("model_urls") or {}
                status = str(resp.get("status", "UNKNOWN")).upper()
                return {
                    "provider": "meshy",
                    "task_id": task_id,
                    "status": status,
                    "progress": resp.get("progress", 0),
                    "model_url": urls.get("glb") or urls.get("fbx"),
                    "done": status == "SUCCEEDED",
                    "error": (resp.get("task_error") or {}).get("message") if status == "FAILED" else None,
                }
        resp = _http_json(f"{cfg['base_url']}/v2/text-to-3d/{task_id}", cfg["api_key"], method="GET")
        if resp.get("error"):
            return resp
        urls = resp.get("model_urls") or {}
        status = str(resp.get("status", "UNKNOWN")).upper()
        return {
            "provider": "meshy",
            "task_id": task_id,
            "status": status,
            "progress": resp.get("progress", 0),
            "model_url": urls.get("glb") or urls.get("fbx"),
            "done": status == "SUCCEEDED",
        }
    else:
        resp = _http_json(f"{cfg['base_url']}/tasks/{task_id}", cfg["api_key"], method="GET")
        if resp.get("error"):
            return resp
        data = resp.get("data") or {}
        out = data.get("output") or {}
        status = str(data.get("status", "UNKNOWN")).upper()
        return {
            "provider": "tripo",
            "task_id": task_id,
            "status": status,
            "progress": data.get("progress", 0),
            "model_url": out.get("model_url") or out.get("pbr_model") or out.get("model"),
            "done": status == "SUCCESS",
            "error": data.get("error_message") if status in ("FAILED", "CANCELLED") else None,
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
