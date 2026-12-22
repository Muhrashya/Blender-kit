"""
Unit & Integration Test Suite for blender-kit v4.4:
- All 51 native handlers & 54 FastMCP tools (exact parameter parity)
- Server-side Skill Gateway (28 skills, EN/ID intent routing, strict gating, stage_token)
- Tokenized 5-role swarm leases (anti-spoofing, escalation block, prefix conflict guard, Swarm Board)
- Real localhost TCP socket multi-client round-trip test against BlenderKitServer
- Optional Meshy AI & Tripo AI disabled-by-default safety checks
- Add-on .zip archive builder & Blender 5.x slotted Action traversal
Runs under `python -m unittest discover -s tests -v`.
"""
import ast
import concurrent.futures
import inspect
import json
import os
import re
import socket
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MCP_DIR = ROOT / "mcp" / "blender_kit_mcp"
if str(MCP_DIR) not in sys.path:
    sys.path.insert(0, str(MCP_DIR))

from handlers import NATIVE_HANDLER_MAP, session_store, node_graphs, rigging_anim, ai_extensions  # noqa: E402
import addon  # noqa: E402
import installer  # noqa: E402
import native_handlers  # noqa: E402
import skill_gateway  # noqa: E402


class MockSocket:
    def __init__(self, name: str):
        self.name = name
        self.default_value = None


class MockFCurve:
    def __init__(self, start_val: float, end_val: float):
        self.start_val = start_val
        self.end_val = end_val
        self.data_path = 'pose.bones["root"].location'
        self.array_index = 0

    def evaluate(self, frame: float) -> float:
        return self.start_val if frame <= 1 else self.end_val


class MockChannelbag:
    def __init__(self, fcurves):
        self.fcurves = fcurves


class MockStrip:
    def __init__(self, channelbags):
        self.channelbags = channelbags


class MockLayer:
    def __init__(self, strips):
        self.strips = strips


class MockSlottedAction5:
    def __init__(self, fcurves):
        self.layers = [MockLayer([MockStrip([MockChannelbag(fcurves)])])]


class TestV4StandaloneAddonAndGateway(unittest.TestCase):
    def setUp(self):
        session_store.kit_session_manage(action="reset_leases")
        skill_gateway.set_gateway_mode("strict")
        skill_gateway.complete_stage()

    def tearDown(self):
        session_store.kit_session_manage(action="reset_leases")
        skill_gateway.set_gateway_mode("strict")
        skill_gateway.complete_stage()

    def test_all_45_handlers_and_legacy_aliases_registered(self):
        self.assertEqual(len(NATIVE_HANDLER_MAP), 51)
        for req in (
            "kit_session_manage", "kit_checkpoint", "kit_create_primitive",
            "kit_bmesh_edit", "kit_subd_and_loops", "kit_compile_target",
            "kit_transform_and_assemble", "kit_modifier", "kit_curve_tube",
            "kit_node_graph_build", "kit_uv_unwrap", "kit_material_preset",
            "kit_bake_maps", "kit_add_gleam_effect", "kit_rig_build_armature",
            "kit_pro_motion", "kit_clean_and_strip_shells", "kit_optimize_quads_to_tris",
            "kit_audit_run_isolated", "kit_export_asset",
            "kit_get_scene_info", "kit_get_object_info", "kit_look", "kit_execute_code",
            "kit_ai_status", "kit_generate_3d_start", "kit_generate_3d_status", "kit_generate_3d_import",
            "kit_sculpt", "kit_theme_look", "kit_object_motion",
            "kit_scene_scatter", "kit_light_rig", "kit_camera_shot", "kit_sim", "kit_hair", "kit_face", "kit_render_output",
        ):
            self.assertIn(req, NATIVE_HANDLER_MAP)
        for alias in (
            "ensure_checkpoint", "mesh_create_part", "mesh_clean_and_strip_shells",
            "topo_optimize_quads_to_tris", "surface_add_gleam_effect", "anim_pro_motion",
        ):
            self.assertTrue(hasattr(native_handlers, alias))

    def test_skill_gateway_routing_and_strict_enforcement(self):
        ls = skill_gateway.list_skills()
        self.assertEqual(ls["count"], 28)

        # Intent classification (English & Indonesian)
        self.assertEqual(skill_gateway.classify_intent("unwrap UV seams and bake normal map")["skill"], "blender-uv-bake")
        self.assertEqual(skill_gateway.classify_intent("rapikan topologi mesh ngon")["skill"], "blender-topology-fix")
        # A creation request is decided by its head; "subd ... holding loops" are constraints (v4.1).
        katana = skill_gateway.classify_intent("build a subd katana with holding loops")
        self.assertEqual(katana["skill"], "blender-model")
        self.assertIn("topology rules", [a["intent"] for a in katana["also_mentioned"]])
        self.assertEqual(skill_gateway.classify_intent("rig character with IK bones")["skill"], "blender-rig")

        # Strict mode blocks mutating tools before skill_gateway is entered
        skill_gateway.set_gateway_mode("strict")
        blk = skill_gateway.check_tool_allowed("mesh_create_primitive")
        self.assertFalse(blk["allowed"])
        self.assertEqual(blk["code"], "SKILL_GATE_REQUIRED")
        # Read-only / gateway tools remain allowed
        self.assertTrue(skill_gateway.check_tool_allowed("get_scene_info")["allowed"])
        self.assertTrue(skill_gateway.check_tool_allowed("look")["allowed"])

        # Entering stage unlocks mutating tools with valid stage_token
        entered = skill_gateway.enter_stage(prompt="create a stylized sword", target_mode="film_cinematic")
        self.assertEqual(entered["skill"], "blender-model")
        self.assertTrue(entered["stage_token"].startswith("stg_"))
        self.assertTrue(skill_gateway.check_tool_allowed("mesh_create_primitive", stage_token=entered["stage_token"])["allowed"])
        bad_tok = skill_gateway.check_tool_allowed("mesh_create_primitive", stage_token="stg_wrong")
        self.assertFalse(bad_tok["allowed"])
        self.assertEqual(bad_tok["code"], "INVALID_STAGE_TOKEN")

    def test_zero_footprint_appdata_session_vault_and_checkpoint_pruning(self):
        with tempfile.TemporaryDirectory() as tmp_appdata, tempfile.TemporaryDirectory() as clean_workdir:
            old_cwd = os.getcwd()
            old_env = os.environ.get("LOCALAPPDATA")
            os.environ["LOCALAPPDATA"] = tmp_appdata
            os.chdir(clean_workdir)
            try:
                res = session_store.kit_session_manage(
                    action="init", asset_name="CyberKatana", target_mode="film_cinematic"
                )
                self.assertTrue(Path(res["config_dir"], "config.md").is_file())
                self.assertEqual(os.listdir(clean_workdir), [])
                for i in range(7):
                    session_store.kit_checkpoint(asset_name="CyberKatana", tag=f"step_{i}", keep_last=3, agent_role="orchestrator")
                chk_dir = Path(res["asset_dir"]) / "checkpoints"
                self.assertEqual(len(list(chk_dir.glob("*.blend"))), 3)
            finally:
                os.chdir(old_cwd)
                if old_env is None:
                    os.environ.pop("LOCALAPPDATA", None)
                else:
                    os.environ["LOCALAPPDATA"] = old_env

    def test_tokenized_swarm_leases_anti_spoofing_and_board(self):
        init_res = session_store.kit_session_manage(action="init", enforce_tokens=True)
        orch_tok = init_res["orchestrator_token"]
        self.assertTrue(orch_tok.startswith("orch_"))

        # Structured PartSpec & Landmark Graph
        session_store.kit_session_manage(action="set_part_spec", part_spec=[{"part_name": "SM_Katana_Blade"}])
        session_store.kit_session_manage(action="set_landmark_graph", landmark_graph={"hilt": [0, 0, 0], "tip": [0, 0, 1.1]})
        board = session_store.kit_session_manage(action="get_swarm_board")
        self.assertEqual(len(board["part_spec"]), 1)
        self.assertIn("tip", board["landmark_graph"])

        # Acquire tokenized lease
        acq = session_store.kit_session_manage(
            action="acquire_lease",
            agent_role="modeler",
            lease_prefixes=["SM_Katana_"],
            enforce_tokens=True,
        )
        mod_tok = acq["lease_token"]
        self.assertTrue(mod_tok.startswith("ls_modeler_"))

        # Overlapping prefix conflict rejected
        conflict = session_store.kit_session_manage(
            action="acquire_lease",
            agent_role="material_maker",
            lease_prefixes=["SM_Katana_Guard"],
        )
        self.assertEqual(conflict.get("code"), "LEASE_CONFLICT")

        # Spoofed orchestrator without valid orchestrator_token is REJECTED
        spoof = session_store.verify_lease({
            "type": "kit_bmesh_edit",
            "params": {"obj_name": "SM_Katana_Blade", "agent_role": "orchestrator"},
        })
        self.assertEqual(spoof["code"], "LEASE_VIOLATION")

        # Valid orchestrator_token is ALLOWED
        self.assertIsNone(session_store.verify_lease({
            "type": "kit_bmesh_edit",
            "params": {"obj_name": "SM_Katana_Blade", "agent_role": "orchestrator", "lease_token": orch_tok},
        }))

        # Modeler with wrong token is REJECTED, with valid token on SM_Katana_ is ALLOWED
        bad_mod = session_store.verify_lease({
            "type": "kit_subd_and_loops",
            "params": {"obj_name": "SM_Katana_Blade", "agent_role": "modeler", "lease_token": "ls_fake"},
        })
        self.assertEqual(bad_mod["code"], "LEASE_VIOLATION")
        self.assertIsNone(session_store.verify_lease({
            "type": "kit_subd_and_loops",
            "params": {"obj_name": "SM_Katana_Blade", "agent_role": "modeler", "lease_token": mod_tok},
        }))

        # Auditor permanently READ_ONLY
        aud_err = session_store.verify_lease({
            "type": "kit_bmesh_edit",
            "params": {"obj_name": "SM_Katana_Blade", "agent_role": "auditor"},
        })
        self.assertEqual(aud_err["code"], "LEASE_VIOLATION")
        self.assertIsNone(session_store.verify_lease({
            "type": "kit_session_manage",
            "params": {"action": "get_swarm_board", "agent_role": "auditor"},
        }))

    def test_realtime_tcp_socket_concurrent_clients_roundtrip(self):
        srv = addon.BlenderKitServer(host="127.0.0.1", port=0, direct_exec=True)
        port = srv.start()
        try:
            def _rpc(payload):
                with socket.create_connection(("127.0.0.1", port), timeout=5.0) as s:
                    s.sendall(json.dumps(payload).encode("utf-8"))
                    return json.loads(s.recv(65536).decode("utf-8"))

            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
                futs = [
                    ex.submit(_rpc, {"type": "get_addon_info", "params": {}}),
                    ex.submit(_rpc, {"type": "kit_ai_status", "params": {}}),
                    ex.submit(_rpc, {"type": "kit_session_manage", "params": {"action": "get_swarm_board"}}),
                    ex.submit(_rpc, {"type": "kit_bmesh_edit", "params": {"obj_name": "SM_X", "agent_role": "auditor"}}),
                ]
                r_info, r_ai, r_board, r_aud = [f.result() for f in futs]

            self.assertEqual(r_info["status"], "success")
            self.assertEqual(r_info["result"]["protocol_version"], addon.PROTOCOL_VERSION)
            self.assertEqual(r_info["result"]["gateway_mode"], "balanced")
            self.assertEqual(r_info["result"]["handler_count"], 51)
            self.assertEqual(r_ai["status"], "success")
            self.assertFalse(r_ai["result"]["meshy"]["enabled"])
            self.assertFalse(r_ai["result"]["tripo"]["enabled"])
            self.assertEqual(r_board["status"], "success")
            self.assertEqual(r_aud["code"], "LEASE_VIOLATION")
        finally:
            srv.stop()

    def test_optional_ai_extensions_disabled_by_default(self):
        st = ai_extensions.kit_ai_status()
        self.assertFalse(st["meshy"]["enabled"])
        self.assertFalse(st["tripo"]["enabled"])
        res_m = ai_extensions.kit_generate_3d_start(provider="meshy", prompt="a stylized crate")
        self.assertEqual(res_m.get("code"), "EXTENSION_DISABLED")
        res_t = ai_extensions.kit_generate_3d_start(provider="tripo", prompt="a stylized crate")
        self.assertEqual(res_t.get("code"), "EXTENSION_DISABLED")

    def test_addon_zip_packager_contains_manifest_and_all_handlers(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            out_zip = Path(tmpdir) / "blender-kit-addon.zip"
            built = installer.build_addon_zip(str(out_zip))
            self.assertTrue(built.is_file())
            with zipfile.ZipFile(built, "r") as zf:
                names = set(zf.namelist())
            self.assertIn("blender_kit_addon/blender_manifest.toml", names)
            self.assertIn("blender_kit_addon/__init__.py", names)
            self.assertIn("blender_kit_addon/handlers/vision_inspect.py", names)
            self.assertIn("blender_kit_addon/handlers/ai_extensions.py", names)
            self.assertIn("blender_kit_addon/handlers/session_store.py", names)

    def test_socket_aliases_real_geonodes_macros_and_blender5_actions(self):
        sockets_v4 = {
            "Base Color": MockSocket("Base Color"),
            "Emission Color": MockSocket("Emission Color"),
            "Specular IOR Level": MockSocket("Specular IOR Level"),
        }
        self.assertEqual(node_graphs._resolve_socket(sockets_v4, "emission").name, "Emission Color")
        self.assertEqual(node_graphs._resolve_socket(sockets_v4, "specular").name, "Specular IOR Level")
        for macro_name, min_nodes in (
            ("triplanar_pbr", 5), ("edge_cavity_wear", 4), ("subd_micro_displacement", 4),
            ("gn_surface_scatter", 5), ("gn_curve_profile_sweep", 5), ("comp_cinematic_glare_grade", 3),
        ):
            m_nodes, m_links = node_graphs._expand_macro_preset(macro_name)
            self.assertGreaterEqual(len(m_nodes), min_nodes)
            self.assertGreaterEqual(len(m_links), 2)
        act5 = MockSlottedAction5([MockFCurve(0.0, 0.0), MockFCurve(0.0, 0.5)])
        self.assertEqual(len(list(rigging_anim._iter_action_fcurves(act5))), 2)

    def test_fastmcp_31_tools_to_handler_parameter_parity(self):
        srv_tree = ast.parse((MCP_DIR / "__init__.py").read_text(encoding="utf-8"))
        tools = {}
        for node in ast.walk(srv_tree):
            if isinstance(node, ast.FunctionDef) and any(
                isinstance(d, ast.Call) and getattr(d.func, "attr", "") == "tool" for d in node.decorator_list
            ):
                params = {a.arg for a in node.args.args}
                kit = None
                for c in ast.walk(node):
                    if isinstance(c, ast.Call) and getattr(c.func, "id", "") == "_call_native":
                        kit = c.args[0].value
                tools[node.name] = (params, kit)

        self.assertEqual(len(tools), 54, f"Expected 54 FastMCP tools, got {len(tools)}")
        for tname, (tparams, kit_name) in tools.items():
            if kit_name is None:
                continue  # local Skill Gateway tool
            self.assertIn(kit_name, NATIVE_HANDLER_MAP)
            h_params = set(inspect.signature(NATIVE_HANDLER_MAP[kit_name]).parameters.keys())
            missing = h_params - tparams
            self.assertEqual(missing, set(), f"Tool '{tname}' missing handler params: {missing}")

    def test_numbers_in_the_texts_are_right(self):
        """README, package.json and the setup guide state how many skills and tools there are."""
        skills = len(list((ROOT / "skills").glob("*/SKILL.md")))
        tools = len(re.findall(r"^@mcp\.tool\(\)", (MCP_DIR / "__init__.py").read_text(encoding="utf-8"), re.M))
        for rel in ("README.md", "package.json", ".claude-plugin/plugin.json", ".claude-plugin/marketplace.json", "skills/blender-setup/references/mcp-setup.md"):
            text = (ROOT / rel).read_text(encoding="utf-8")
            for m in re.finditer(r"\b(\d+)(?:\*\*)? (skills|MCP tools)\b", text):
                self.assertEqual(int(m.group(1)), skills if m.group(2) == "skills" else tools, f"{rel}: {m.group(0)}")

    def test_offline_bundle_has_every_handler(self):
        bundle = (ROOT / "skills" / "blender-setup" / "templates" / "scripts" / "blender_kit_ops.py").read_text(encoding="utf-8")
        for name in NATIVE_HANDLER_MAP:
            self.assertIn(f'"{name}": {name},', bundle)
            self.assertIn(f"\ndef {name}(", bundle)

    def test_addon_handler_registration_list(self):
        keys = addon.install_native_handlers_on_running_server()
        self.assertEqual(len(keys), 51)


if __name__ == "__main__":
    unittest.main()
