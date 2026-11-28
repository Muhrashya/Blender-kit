# checkpoint.py - save a COPY of the current scene into the OS App-Data Session Vault (or workspace mode).
import bpy, os, sys, uuid
from pathlib import Path

ASSET = "asset"      # <- set
STAGE = "stage"      # <- set, e.g. "pre-retopo"
KEEP_LAST = 5

def _resolve_checkpoint_dir(asset_name):
    local_cfg = Path.cwd() / "docs" / "blender" / "config.md"
    if local_cfg.is_file() and "session_storage: workspace" in local_cfg.read_text(encoding="utf-8", errors="ignore"):
        return Path.cwd() / "blender-out" / asset_name / "checkpoints"
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~\\AppData\\Local"))
    elif sys.platform == "darwin":
        base = Path(os.path.expanduser("~/Library/Application Support"))
    else:
        base = Path(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"))
    uid = bpy.context.scene.get("kit_session_uuid")
    if not uid:
        uid = uuid.uuid4().hex[:12]
        bpy.context.scene["kit_session_uuid"] = uid
    stem = Path(bpy.data.filepath).stem if bpy.data.filepath else "unsaved"
    return base / "blender-kit" / "sessions" / f"{stem}_{uid}" / "assets" / asset_name / "checkpoints"

out_dir = _resolve_checkpoint_dir(ASSET)
out_dir.mkdir(parents=True, exist_ok=True)
path = out_dir / f"{STAGE}.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=True)
blends = sorted(out_dir.glob("*.blend"), key=lambda p: p.stat().st_mtime)
while len(blends) > max(1, int(KEEP_LAST)):
    blends.pop(0).unlink(missing_ok=True)
print({"checkpoint": str(path), "exists": path.exists(), "bytes": path.stat().st_size if path.exists() else 0})
