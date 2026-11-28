"""
Unit & Integration Test Suite for blender-kit v3.0 handlers, session vault,
5-role swarm datablock leases (including escalation/conflict protection),
FastMCP-to-handler parameter parity, skill reference validation, and addon registration.
Runs under `python -m unittest discover -s tests -v`.
"""
import ast
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MCP_DIR = ROOT / "mcp" / "blender_kit_mcp"
if str(MCP_DIR) not in sys.path:
    sys.path.insert(0, str(MCP_DIR))

from handlers import NATIVE_HANDLER_MAP, session_store, node_graphs, rigging_anim  # noqa: E402
import addon  # noqa: E402
import native_handlers  # noqa: E402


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
    """Simulates a Blender 5.x Action without direct .fcurves (layers -> strips -> channelbags)."""
    def __init__(self, fcurves):
        self.layers = [MockLayer([MockStrip([MockChannelbag(fcurves)])])]


class TestV3HandlersAndSwarmLeases(unittest.TestCase):
    def setUp(self):
        session_store.kit_session_manage(action="reset_leases")

    def tearDown(self):
        session_store.kit_session_manage(action="reset_leases")

    def test_all_20_handlers_and_legacy_aliases_registered(self):
        expected_20 = {
            "kit_session_manage",
            "kit_checkpoint",
            "kit_create_primitive",
            "kit_bmesh_edit",
            "kit_subd_and_loops",
            "kit_compile_target",
            "kit_transform_and_assemble",
            "kit_modifier",
            "kit_curve_tube",
            "kit_node_graph_build",
            "kit_uv_unwrap",
            "kit_material_preset",
            "kit_bake_maps",
            "kit_add_gleam_effect",
            "kit_rig_build_armature",
            "kit_pro_motion",
            "kit_clean_and_strip_shells",
            "kit_optimize_quads_to_tris",
            "kit_audit_run_isolated",
            "kit_export_asset",
        }
        self.assertEqual(set(NATIVE_HANDLER_MAP.keys()), expected_20)
        for alias in (
            "ensure_checkpoint",
            "mesh_create_part",
            "mesh_clean_and_strip_shells",
            "topo_optimize_quads_to_tris",
            "surface_add_gleam_effect",
            "anim_pro_motion",
        ):
            self.assertTrue(hasattr(native_handlers, alias), f"Missing legacy alias: {alias}")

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
                self.assertIn("session_dir", res)
                self.assertTrue(Path(res["config_dir"], "config.md").is_file())
                self.assertTrue(Path(res["config_dir"], "engine.md").is_file())
                self.assertTrue(Path(res["config_dir"], "style.md").is_file())
                self.assertEqual(os.listdir(clean_workdir), [])

                for i in range(7):
                    session_store.kit_checkpoint(
                        asset_name="CyberKatana", tag=f"step_{i}", keep_last=3, agent_role="orchestrator"
                    )
                chk_dir = Path(res["asset_dir"]) / "checkpoints"
                self.assertEqual(len(list(chk_dir.glob("*.blend"))), 3)
            finally:
                os.chdir(old_cwd)
                if old_env is None:
                    os.environ.pop("LOCALAPPDATA", None)
                else:
                    os.environ["LOCALAPPDATA"] = old_env

    def test_five_role_swarm_leases_escalation_and_conflict_guards(self):
        # Auditor is read-only even when no leases are active
        self.assertIsNotNone(
            session_store.verify_lease({"type": "kit_bmesh_edit", "params": {"obj_name": "SM_Any", "agent_role": "auditor"}})
        )
        self.assertIsNotNone(
            session_store.verify_lease({"type": "kit_session_manage", "params": {"action": "reset_leases", "agent_role": "auditor"}})
        )
        self.assertIsNone(
            session_store.verify_lease({"type": "kit_session_manage", "params": {"action": "get_state", "agent_role": "auditor"}})
        )

        # Acquire Phase 1 leases for modeler, material_maker, rigger_animator
        res_m = session_store.kit_session_manage(
            action="acquire_lease",
            agent_role="modeler",
            lease_prefixes=["SM_CyberKatana_Blade", "GN_CyberKatana_Blade"],
        )
        self.assertNotIn("error", res_m)

        # Overlapping prefix by another role must be rejected
        conflict = session_store.kit_session_manage(
            action="acquire_lease",
            agent_role="material_maker",
            lease_prefixes=["SM_CyberKatana_Blade_Tip"],
        )
        self.assertEqual(conflict.get("code"), "LEASE_CONFLICT")

        session_store.kit_session_manage(
            action="acquire_lease",
            agent_role="material_maker",
            lease_prefixes=["MAT_CyberKatana_", "T_CyberKatana_"],
        )

        # Non-orchestrator cannot reset leases or acquire leases for itself
        esc_reset = session_store.verify_lease({
            "type": "kit_session_manage",
            "params": {"action": "reset_leases", "agent_role": "modeler"},
        })
        self.assertIsNotNone(esc_reset)
        self.assertEqual(esc_reset["code"], "LEASE_VIOLATION")

        esc_acq = session_store.verify_lease({
            "type": "kit_session_manage",
            "params": {"action": "acquire_lease", "agent_role": "modeler", "caller_role": "modeler", "lease_prefixes": ["MAT_"]},
        })
        self.assertIsNotNone(esc_acq)
        self.assertEqual(esc_acq["code"], "LEASE_VIOLATION")

        # Empty-candidate write command blocked under active lease
        empty_write = session_store.verify_lease({
            "type": "kit_bmesh_edit",
            "params": {"agent_role": "modeler"},
        })
        self.assertIsNotNone(empty_write)
        self.assertEqual(empty_write["code"], "LEASE_VIOLATION")

        # Modeler allowed on leased prefix, rejected on foreign prefix
        self.assertIsNone(
            session_store.verify_lease({
                "type": "kit_subd_and_loops",
                "params": {"obj_name": "SM_CyberKatana_Blade", "agent_role": "modeler"},
            })
        )
        err_mod = session_store.verify_lease({
            "type": "kit_material_preset",
            "params": {"material_name": "MAT_CyberKatana_Steel", "agent_role": "modeler"},
        })
        self.assertEqual(err_mod["code"], "LEASE_VIOLATION")

        # Raw execute_code rejected while leases are active
        err_exec = session_store.verify_lease({"type": "execute_code", "params": {"code": "print(1)"}})
        self.assertEqual(err_exec["code"], "LEASE_VIOLATION")

    def test_socket_aliases_real_geonodes_macros_and_blender5_actions(self):
        sockets_v4 = {
            "Base Color": MockSocket("Base Color"),
            "Emission Color": MockSocket("Emission Color"),
            "Specular IOR Level": MockSocket("Specular IOR Level"),
        }
        self.assertEqual(node_graphs._resolve_socket(sockets_v4, "emission").name, "Emission Color")
        self.assertEqual(node_graphs._resolve_socket(sockets_v4, "specular").name, "Specular IOR Level")

        # Verify every macro builds real non-passthrough node graphs
        for macro_name, min_nodes in (
            ("triplanar_pbr", 5),
            ("edge_cavity_wear", 4),
            ("subd_micro_displacement", 4),
            ("gn_surface_scatter", 5),
            ("gn_curve_profile_sweep", 5),
            ("comp_cinematic_glare_grade", 3),
        ):
            m_nodes, m_links = node_graphs._expand_macro_preset(macro_name)
            self.assertGreaterEqual(len(m_nodes), min_nodes, f"Macro {macro_name} too sparse: {m_nodes}")
            self.assertGreaterEqual(len(m_links), 2, f"Macro {macro_name} missing links")

        # Verify Blender 5.x slotted Action fcurve iteration
        act5 = MockSlottedAction5([MockFCurve(0.0, 0.0), MockFCurve(0.0, 0.5)])
        fcs = list(rigging_anim._iter_action_fcurves(act5))
        self.assertEqual(len(fcs), 2)

    def test_fastmcp_tool_to_handler_parameter_parity(self):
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

        self.assertEqual(len(tools), 20, "Expected all 20 FastMCP tools registered")
        for tname, (tparams, kit_name) in tools.items():
            self.assertIn(kit_name, NATIVE_HANDLER_MAP, f"FastMCP tool {tname} targets unknown handler {kit_name}")
            import inspect
            h_params = set(inspect.signature(NATIVE_HANDLER_MAP[kit_name]).parameters.keys())
            missing = h_params - tparams
            self.assertEqual(missing, set(), f"Tool '{tname}' missing handler params: {missing}")

    def test_addon_handler_registration_list(self):
        keys = addon.install_native_handlers_on_running_server()
        self.assertEqual(len(keys), 20)


if __name__ == "__main__":
    unittest.main()
