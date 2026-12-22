"""
Standalone Blender-Kit v4.4 MCP Add-on (Blender 4.0 - 5.x).
- Runs a multi-client TCP JSON-RPC server on 127.0.0.1:9876 with a thread-safe
  main-thread bpy.app.timers command queue (safe for concurrent swarm agents).
- Also supports auto-attaching onto an already-running mcp-for-blender server.
- Provides a full 3D Viewport Sidebar (N-panel -> "Blender-Kit") with:
    * Start / Stop Server & Port controls
    * Skill Gateway mode (Balanced / Strict / Off)
    * Live Multi-Agent Swarm Lease Monitor & Reset button
    * Optional Meshy AI & Tripo AI extension toggles + masked API key inputs (OFF by default)
    * Quick Isolated QA Audit & Session Vault status
"""
import inspect
import json
import os
import queue
import socket
import sys
import threading
from typing import Any, Callable, Dict, Optional

try:
    import bpy
except ImportError:
    bpy = None

PROTOCOL_VERSION = 4

bl_info = {
    "name": "Blender-Kit v4.4 Standalone MCP, Swarm & AI Extensions",
    "author": "blender-kit",
    "version": (4, 4, 0),
    "blender": (4, 0, 0),
    "location": "View3D > Sidebar > Blender-Kit",
    "description": "Standalone Blender MCP server with 35 context-free native handlers, Skill Gateway, 5-role Swarm leases, Vision look, and optional Meshy/Tripo AI extensions",
    "category": "Interface",
}


def _load_handlers_package():
    addon_dir = os.path.dirname(os.path.abspath(__file__))
    if addon_dir not in sys.path:
        sys.path.insert(0, addon_dir)
    try:
        from .handlers import NATIVE_HANDLER_MAP
        from .handlers import session_store
    except ImportError:
        from handlers import NATIVE_HANDLER_MAP
        from handlers import session_store
    return NATIVE_HANDLER_MAP, session_store


def dispatch_native_command(command: Dict[str, Any], fallback: Optional[Callable[[Dict[str, Any]], Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Execute one structured JSON-RPC command with lease guard and signature filtering."""
    native_map, session_store = _load_handlers_package()
    lease_err = session_store.verify_lease(command)
    if lease_err is not None:
        return lease_err

    cmd_type = command.get("type", "")
    raw_params = dict(command.get("params") or {})

    if cmd_type == "get_addon_info":
        sc = getattr(bpy.context, "scene", None) if bpy else None
        gw_mode = getattr(sc, "kit_gateway_mode", "balanced") if sc else "balanced"
        return {
            "status": "success",
            "result": {
                "name": "blender-kit-mcp",
                "version": "4.4.0",
                "protocol_version": PROTOCOL_VERSION,
                "gateway_mode": gw_mode,
                "handlers": sorted(native_map.keys()),
                "handler_count": len(native_map),
                "blender_version": bpy.app.version_string if bpy else "headless-mock",
            },
        }

    # Map common mcp-for-blender command names onto our unified handlers
    alias_map = {
        "get_scene_info": "kit_get_scene_info",
        "get_object_info": "kit_get_object_info",
        "execute_code": "kit_execute_code",
    }
    resolved_cmd = alias_map.get(cmd_type, cmd_type)
    handlers = getattr(bpy.types, "blender_kit_native_handlers", native_map) if bpy else native_map

    if resolved_cmd in handlers:
        fn = handlers[resolved_cmd]
        sig = inspect.signature(fn)
        accepts_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())
        call_params = raw_params if accepts_var_kw else {k: v for k, v in raw_params.items() if k in sig.parameters}
        try:
            res = fn(**call_params)
            return {"status": "success", "result": res}
        except Exception as exc:
            return {"status": "error", "message": f"{resolved_cmd} failed: {exc}"}

    if fallback is not None:
        return fallback(command)
    return {"status": "error", "message": f"Unknown command type: {cmd_type}"}


class BlenderKitServer:
    """Multi-client TCP JSON-RPC server with thread-safe main-thread FIFO dispatch."""

    def __init__(self, host: str = "127.0.0.1", port: int = 9876, direct_exec: bool = False):
        self.host = host
        self.port = int(port)
        self.direct_exec = direct_exec  # True in unit tests without Blender's event loop
        self.running = False
        self._sock: Optional[socket.socket] = None
        self._thread: Optional[threading.Thread] = None
        self._cmd_queue: "queue.Queue[tuple[Dict[str, Any], queue.Queue]]" = queue.Queue()

    def start(self) -> int:
        if self.running:
            return self.port
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((self.host, self.port))
        self.port = sock.getsockname()[1]
        sock.listen(16)
        sock.settimeout(0.5)
        self._sock = sock
        self.running = True
        self._thread = threading.Thread(target=self._accept_loop, name="BlenderKitMCPServer", daemon=True)
        self._thread.start()
        if bpy is not None and not self.direct_exec:
            if not bpy.app.timers.is_registered(self._drain_queue_timer):
                bpy.app.timers.register(self._drain_queue_timer, first_interval=0.02, persistent=True)
        return self.port

    def stop(self) -> None:
        self.running = False
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        if bpy is not None and bpy.app.timers.is_registered(self._drain_queue_timer):
            try:
                bpy.app.timers.unregister(self._drain_queue_timer)
            except Exception:
                pass

    def _accept_loop(self) -> None:
        while self.running and self._sock is not None:
            try:
                conn, _addr = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            t = threading.Thread(target=self._handle_client, args=(conn,), daemon=True)
            t.start()

    def _handle_client(self, conn: socket.socket) -> None:
        with conn:
            conn.settimeout(60.0)
            chunks = []
            cmd = None
            while True:
                try:
                    data = conn.recv(65536)
                except OSError:
                    break
                if not data:
                    break
                chunks.append(data)
                try:
                    cmd = json.loads(b"".join(chunks).decode("utf-8"))
                    break
                except (json.JSONDecodeError, UnicodeDecodeError):
                    continue
            if not isinstance(cmd, dict):
                resp = {"status": "error", "message": "Invalid JSON command payload"}
            elif self.direct_exec or bpy is None:
                resp = dispatch_native_command(cmd)
            else:
                reply_q: "queue.Queue[Dict[str, Any]]" = queue.Queue(maxsize=1)
                self._cmd_queue.put((cmd, reply_q))
                try:
                    resp = reply_q.get(timeout=90.0)
                except queue.Empty:
                    resp = {"status": "error", "message": "Timed out waiting for Blender main thread"}
            try:
                conn.sendall(json.dumps(resp, default=str).encode("utf-8"))
            except OSError:
                pass

    def _drain_queue_timer(self):
        if not self.running:
            return None
        processed = 0
        while processed < 8:
            try:
                cmd, reply_q = self._cmd_queue.get_nowait()
            except queue.Empty:
                break
            try:
                resp = dispatch_native_command(cmd)
            except Exception as exc:
                resp = {"status": "error", "message": str(exc)}
            reply_q.put(resp)
            processed += 1
        return 0.02


def install_native_handlers_on_running_server():
    native_map, _session_store = _load_handlers_package()
    if bpy is None:
        return list(native_map.keys())

    bpy.types.blender_kit_native_handlers = native_map
    srv = getattr(bpy.types, "blendermcp_server", None)
    if srv is not None and not getattr(srv, "_kit_native_patched", False):
        orig_exec = getattr(srv, "_kit_orig_execute", srv._execute_command_internal)
        srv._kit_orig_execute = orig_exec
        srv._execute_command_internal = lambda command: dispatch_native_command(command, fallback=orig_exec)
        srv._kit_native_patched = True
    return list(native_map.keys())


if bpy is not None:
    class BLENDERKIT_OT_start_server(bpy.types.Operator):
        bl_idname = "blender_kit.start_server"
        bl_label = "Start Blender-Kit MCP Server"
        bl_description = "Start the standalone Blender-Kit multi-client MCP server"

        def execute(self, context):
            install_native_handlers_on_running_server()
            srv = getattr(bpy.types, "blender_kit_server", None)
            if srv is not None and srv.running:
                self.report({"INFO"}, f"Blender-Kit MCP already running on port {srv.port}")
                return {"FINISHED"}
            port = int(getattr(context.scene, "kit_mcp_port", 9876))
            srv = BlenderKitServer(host="127.0.0.1", port=port)
            try:
                bound_port = srv.start()
            except OSError as exc:
                # Port already held by mcp-for-blender? Patch onto it automatically!
                if getattr(bpy.types, "blendermcp_server", None) is not None:
                    install_native_handlers_on_running_server()
                    self.report({"INFO"}, "Attached Blender-Kit handlers to running MCP for Blender server")
                    return {"FINISHED"}
                self.report({"ERROR"}, f"Could not bind port {port}: {exc}")
                return {"CANCELLED"}
            bpy.types.blender_kit_server = srv
            self.report({"INFO"}, f"Blender-Kit MCP v4.4 listening on 127.0.0.1:{bound_port}")
            return {"FINISHED"}


    class BLENDERKIT_OT_stop_server(bpy.types.Operator):
        bl_idname = "blender_kit.stop_server"
        bl_label = "Stop Server"
        bl_description = "Stop the standalone Blender-Kit MCP server"

        def execute(self, context):
            srv = getattr(bpy.types, "blender_kit_server", None)
            if srv is not None:
                srv.stop()
                del bpy.types.blender_kit_server
            self.report({"INFO"}, "Blender-Kit MCP Server stopped")
            return {"FINISHED"}


    class BLENDERKIT_OT_reset_leases(bpy.types.Operator):
        bl_idname = "blender_kit.reset_leases"
        bl_label = "Reset All Swarm Leases"
        bl_description = "Clear all active multi-agent datablock leases"

        def execute(self, context):
            _, session_store = _load_handlers_package()
            session_store.kit_session_manage(action="reset_leases")
            self.report({"INFO"}, "Cleared all active swarm datablock leases")
            return {"FINISHED"}


    class BLENDERKIT_OT_quick_audit(bpy.types.Operator):
        bl_idname = "blender_kit.quick_audit"
        bl_label = "Run Isolated QA Audit"
        bl_description = "Run context-free mesh + topology + visual match audit into the OS Session Vault"

        def execute(self, context):
            native_map, _ = _load_handlers_package()
            res = native_map["kit_audit_run_isolated"](audit_type="all")
            verdict = res.get("verdict", "PASS" if res.get("pass") else "FAIL")
            self.report({"INFO" if res.get("pass") else "WARNING"}, f"Blender-Kit QA Verdict: {verdict}")
            return {"FINISHED"}


    class VIEW3D_PT_blender_kit_panel(bpy.types.Panel):
        bl_label = "Blender-Kit v4.4"
        bl_idname = "VIEW3D_PT_blender_kit_panel"
        bl_space_type = "VIEW_3D"
        bl_region_type = "UI"
        bl_category = "Blender-Kit"

        def draw(self, context):
            layout = self.layout
            sc = context.scene
            srv = getattr(bpy.types, "blender_kit_server", None)
            ext_srv = getattr(bpy.types, "blendermcp_server", None)
            running = bool(srv is not None and srv.running)
            attached = bool(ext_srv is not None and getattr(ext_srv, "_kit_native_patched", False))

            box = layout.box()
            box.label(text="MCP Server", icon="NETWORK_DRIVE")
            box.prop(sc, "kit_mcp_port", text="Port")
            if running:
                box.label(text=f"Status: Running (:{srv.port})", icon="CHECKMARK")
                box.operator("blender_kit.stop_server", icon="PAUSE")
            elif attached:
                box.label(text="Status: Attached to MCP-for-Blender", icon="LINKED")
            else:
                box.label(text="Status: Stopped", icon="CANCEL")
                box.operator("blender_kit.start_server", icon="PLAY")

            gbox = layout.box()
            gbox.label(text="Skill Gateway", icon="BOOKMARKS")
            gbox.prop(sc, "kit_gateway_mode", text="Mode")

            sbox = layout.box()
            sbox.label(text="Multi-Agent Swarm", icon="COMMUNITY")
            _, session_store = _load_handlers_package()
            leases = session_store._DATABLOCK_LEASES
            if leases:
                for role, info in leases.items():
                    sbox.label(text=f"{role}: {', '.join(info.get('prefixes', []))}")
                sbox.operator("blender_kit.reset_leases", icon="TRASH")
            else:
                sbox.label(text="No active leases (idle)")

            abox = layout.box()
            abox.label(text="Optional AI Extensions", icon="SHADERFX")
            abox.prop(sc, "kit_meshy_enabled", text="Enable Meshy AI")
            if sc.kit_meshy_enabled:
                abox.prop(sc, "kit_meshy_api_key", text="Meshy Key")
                abox.prop(sc, "kit_meshy_model", text="Model")
            abox.prop(sc, "kit_tripo_enabled", text="Enable Tripo AI")
            if sc.kit_tripo_enabled:
                abox.prop(sc, "kit_tripo_api_key", text="Tripo Key")
                abox.prop(sc, "kit_tripo_domain", text="Domain")
                abox.prop(sc, "kit_tripo_model", text="Model")

            qbox = layout.box()
            qbox.label(text="Quality & Session Vault", icon="CHECKBOX_HLT")
            qbox.operator("blender_kit.quick_audit", icon="VIEWZOOM")


    _CLASSES = (
        BLENDERKIT_OT_start_server,
        BLENDERKIT_OT_stop_server,
        BLENDERKIT_OT_reset_leases,
        BLENDERKIT_OT_quick_audit,
        VIEW3D_PT_blender_kit_panel,
    )
else:
    _CLASSES = ()


def _auto_attach_timer():
    if bpy is None:
        return None
    if getattr(bpy.types, "blendermcp_server", None) is not None:
        install_native_handlers_on_running_server()
    return 2.0


def register():
    if bpy is None:
        return
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.kit_mcp_port = bpy.props.IntProperty(name="Port", default=9876, min=1024, max=65535)
    bpy.types.Scene.kit_gateway_mode = bpy.props.EnumProperty(
        name="Gateway Mode",
        items=[
            ("strict", "Strict", "Block Blender mutations until skill_gateway loads a stage"),
            ("balanced", "Balanced", "Warn if no skill stage active; enforce SHIP & auditor rules"),
            ("off", "Off", "Bypass Skill Gateway checks"),
        ],
        default="balanced",
    )
    bpy.types.Scene.kit_meshy_enabled = bpy.props.BoolProperty(name="Enable Meshy AI", default=False)
    bpy.types.Scene.kit_meshy_api_key = bpy.props.StringProperty(name="Meshy API Key", default="", subtype="PASSWORD")
    bpy.types.Scene.kit_meshy_model = bpy.props.EnumProperty(
        name="Meshy Model",
        items=[
            ("latest", "Meshy Latest", "Newest Meshy model (7.5 as of Dec 2026)"),
            ("meshy-7.5", "Meshy 7.5", ""),
            ("meshy-7.1", "Meshy 7.1", ""),
            ("meshy-6", "Meshy 6 (deprecated)", "Retires 28 Jan 2027"),
        ],
        default="latest",
    )
    bpy.types.Scene.kit_tripo_enabled = bpy.props.BoolProperty(name="Enable Tripo AI", default=False)
    bpy.types.Scene.kit_tripo_api_key = bpy.props.StringProperty(name="Tripo API Key", default="", subtype="PASSWORD")
    bpy.types.Scene.kit_tripo_domain = bpy.props.EnumProperty(
        name="Tripo Domain",
        items=[("ai", "tripo3d.ai (Global)", ""), ("com", "tripo3d.com (CN)", "")],
        default="ai",
    )
    bpy.types.Scene.kit_tripo_model = bpy.props.StringProperty(name="Tripo Model", default="v3.1-20260211")
    install_native_handlers_on_running_server()
    if not bpy.app.timers.is_registered(_auto_attach_timer):
        bpy.app.timers.register(_auto_attach_timer, first_interval=1.0, persistent=True)


def unregister():
    if bpy is None:
        return
    srv = getattr(bpy.types, "blender_kit_server", None)
    if srv is not None:
        srv.stop()
        del bpy.types.blender_kit_server
    if bpy.app.timers.is_registered(_auto_attach_timer):
        bpy.app.timers.unregister(_auto_attach_timer)
    for prop in (
        "kit_mcp_port", "kit_gateway_mode", "kit_meshy_enabled", "kit_meshy_api_key",
        "kit_meshy_model", "kit_tripo_enabled", "kit_tripo_api_key", "kit_tripo_domain", "kit_tripo_model",
    ):
        if hasattr(bpy.types.Scene, prop):
            delattr(bpy.types.Scene, prop)
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
    if hasattr(bpy.types, "blender_kit_native_handlers"):
        delattr(bpy.types, "blender_kit_native_handlers")
