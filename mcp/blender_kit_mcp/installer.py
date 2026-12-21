"""
1-Click Add-on Installer and Blender 4.2+ Extension ZIP Builder for blender-kit v4.1.
Usage:
  blender-kit-mcp build-addon [output.zip]
  blender-kit-mcp install-addon [--blender-version 5.3]
"""
import os
import shutil
import sys
import zipfile
from pathlib import Path
from typing import List, Optional


PKG_DIR = Path(__file__).resolve().parent
HANDLERS_DIR = PKG_DIR / "handlers"

BLENDER_MANIFEST_TOML = """schema_version = "1.0.0"
id = "blender_kit_addon"
version = "4.1.0"
name = "Blender-Kit v4.1 Standalone MCP, Swarm & AI Extensions"
tagline = "Standalone MCP server with 28 native handlers, Skill Gateway, 5-role Swarm leases, Vision look & optional Meshy/Tripo"
maintainer = "blender-kit"
type = "add-on"
blender_version_min = "4.0.0"
license = ["SPDX:MIT"]
permissions = { network = "Local TCP MCP server and optional user-enabled Meshy/Tripo API calls", files = "OS App-Data Session Vault checkpoints, audits, and exports" }
"""


def discover_blender_addon_dirs(blender_version: Optional[str] = None) -> List[Path]:
    if sys.platform == "win32":
        root = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "Blender Foundation" / "Blender"
    elif sys.platform == "darwin":
        root = Path.home() / "Library" / "Application Support" / "Blender"
    else:
        root = Path.home() / ".config" / "blender"

    if not root.is_dir():
        return []

    found = []
    for entry in sorted(root.iterdir()):
        if not entry.is_dir():
            continue
        if blender_version and entry.name != blender_version:
            continue
        if entry.name[0].isdigit():
            found.append(entry / "scripts" / "addons")
    return found


def build_addon_zip(out_path: Optional[str] = None) -> Path:
    repo_root = PKG_DIR.parents[1]
    dest = Path(out_path) if out_path else (repo_root / "dist" / "blender-kit-addon.zip")
    dest.parent.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("blender_kit_addon/blender_manifest.toml", BLENDER_MANIFEST_TOML)
        zf.write(PKG_DIR / "addon.py", "blender_kit_addon/__init__.py")
        for pyfile in sorted(HANDLERS_DIR.glob("*.py")):
            zf.write(pyfile, f"blender_kit_addon/handlers/{pyfile.name}")

    return dest


def install_addon(blender_version: Optional[str] = None, target_dir: Optional[str] = None) -> List[Path]:
    dirs = [Path(target_dir)] if target_dir else discover_blender_addon_dirs(blender_version)
    installed: List[Path] = []
    for addons_dir in dirs:
        addons_dir.mkdir(parents=True, exist_ok=True)
        dst = addons_dir / "blender_kit_addon"
        if dst.exists():
            shutil.rmtree(dst)
        (dst / "handlers").mkdir(parents=True, exist_ok=True)
        (dst / "blender_manifest.toml").write_text(BLENDER_MANIFEST_TOML, encoding="utf-8")
        shutil.copy2(PKG_DIR / "addon.py", dst / "__init__.py")
        for pyfile in sorted(HANDLERS_DIR.glob("*.py")):
            shutil.copy2(pyfile, dst / "handlers" / pyfile.name)
        installed.append(dst)
    return installed
