"""CLI entry point for blender-kit-mcp (MCP Server + Add-on Installer & ZIP Builder)."""
import argparse
import sys

from . import main as run_mcp_server
from .installer import build_addon_zip, install_addon


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] in ("install-addon", "build-addon"):
        parser = argparse.ArgumentParser(prog="blender-kit-mcp")
        sub = parser.add_subparsers(dest="cmd")

        p_inst = sub.add_parser("install-addon", help="Install the standalone Blender-Kit add-on into Blender")
        p_inst.add_argument("--blender-version", default=None, help="Target Blender version (e.g. 5.3 or 4.4)")
        p_inst.add_argument("--target-dir", default=None, help="Explicit Blender scripts/addons directory")

        p_build = sub.add_parser("build-addon", help="Build a 1-click installable blender-kit-addon.zip")
        p_build.add_argument("output", nargs="?", default=None, help="Output .zip path")

        args = parser.parse_args()
        if args.cmd == "build-addon":
            zpath = build_addon_zip(args.output)
            print(f"Built Blender-Kit v4.3 add-on archive: {zpath}")
            return
        if args.cmd == "install-addon":
            paths = install_addon(blender_version=args.blender_version, target_dir=args.target_dir)
            if not paths:
                print("No Blender user addon directories found. Use --target-dir or build-addon to install manually.")
                sys.exit(1)
            for p in paths:
                print(f"Installed Blender-Kit v4.3 add-on -> {p}")
            print("In Blender: Edit > Preferences > Add-ons > enable 'Interface: Blender-Kit v4.3 Standalone MCP' -> Sidebar (N) > Blender-Kit > Start Server.")
            return

    run_mcp_server()


if __name__ == "__main__":
    main()
