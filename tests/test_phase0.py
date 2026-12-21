"""
Phase 0 regression tests (blender-kit v4.1), no Blender needed:
- Skill Gateway routing: creation requests decided by their head, detail words as constraints,
  reference cues, SFX handled honestly, intents.md as the single source of rules
- Gateway default mode is balanced
- Meshy API v2 (single + multi-image) and Tripo API v3 (upload, multiview, retired model ids) request shapes
- Holding loops default to a scale-relative offset
Runs under `python -m unittest discover -s tests -v`.
"""
import importlib
import inspect
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
MCP_DIR = ROOT / "mcp" / "blender_kit_mcp"
if str(MCP_DIR) not in sys.path:
    sys.path.insert(0, str(MCP_DIR))

import skill_gateway  # noqa: E402
from handlers import ai_extensions, modeling_subd  # noqa: E402


ROUTING_CASES = [
    # (prompt, expected skill)
    ("make a car like this picture", "blender-ref"),
    ("bikin mobil kayak gambar ini", "blender-ref"),
    ("create a sports car with clean topology", "blender-model"),
    ("model a low poly car under 5000 tris", "blender-model"),
    ("make a Toyota Supra that I can export to Roblox", "blender-model"),
    ("create a car with a metal paint material", "blender-model"),
    ("create a car with doors I can rig to open", "blender-model"),
    ("build a fire truck", "blender-model"),
    ("make a race car with smoke from the exhaust", "blender-model"),
    ("make an SUV", "blender-model"),
    ("sculpt a dragon head", "blender-model"),
    ("make a sword sound effect", None),
    ("make an explosion with sound", "blender-vfx"),
    ("make a slash effect for my sword", "blender-vfx"),
    ("make my character walk", "blender-animate"),
    ("bikin karakter lari", "blender-animate"),
    ("make a walk cycle for my character", "blender-animate"),
    ("create a turntable of my car", "blender-camera"),
    ("gimana bikin dolly zoom buat trailer?", "blender-camera"),
    ("create a rig for my car doors", "blender-rig"),
    ("make a hand with 4 fingers", "blender-hands"),
    ("build a subd katana with holding loops", "blender-model"),
    ("create a stylized sword", "blender-model"),
    ("unwrap UV seams and bake normal map", "blender-uv-bake"),
    ("rapikan topologi mesh ngon", "blender-topology-fix"),
    ("rig character with IK bones", "blender-rig"),
    ("fix topology of my car", "blender-topology-fix"),
    ("kenapa siku karakter gepeng saat ditekuk?", "blender-diagnose"),
    ("berapa tris ideal untuk tangan?", "blender-hands"),
    ("export ke Roblox gimana?", "blender-export"),
    ("retopo my sculpt to 4000 tris", "blender-retopo"),
    ("run the audit on my car", "blender-qa"),
    ("like this picture", "blender-ref"),
]


class TestGatewayRouting(unittest.TestCase):
    def test_routing_regression_table(self):
        wrong = []
        for prompt, expected in ROUTING_CASES:
            got = skill_gateway.classify_intent(prompt)["skill"]
            if got != expected:
                wrong.append(f"{prompt!r}: expected {expected}, got {got}")
        self.assertEqual(wrong, [], "\n".join(wrong))

    def test_rules_come_from_intents_md_and_match_builtin_fallback(self):
        rules, source = skill_gateway.load_intent_rules()
        self.assertEqual(source, "intents.md")
        parsed = {r[0]: (r[2], set(r[3])) for r in rules}
        for rid, _intent, skill, signals in skill_gateway._DEFAULT_INTENT_RULES:
            self.assertIn(rid, parsed, f"row {rid} missing from intents.md")
            self.assertEqual(parsed[rid][0], skill, f"row {rid} skill differs")
            self.assertEqual(parsed[rid][1], {s.lower() for s in signals}, f"row {rid} signals differ from intents.md")

    def test_constraints_and_also_mentioned(self):
        r = skill_gateway.classify_intent("model a low poly car under 5,000 tris for Roblox with clean topology")
        self.assertEqual(r["skill"], "blender-model")
        self.assertEqual(r["constraints"]["tri_budget"], 5000)
        self.assertEqual(r["constraints"]["engine"], "roblox")
        self.assertEqual(r["constraints"]["style"], "lowpoly")
        self.assertIn("topology rules", [a["intent"] for a in r["also_mentioned"]])
        self.assertEqual(skill_gateway.classify_intent("a 5k tris prop")["constraints"]["tri_budget"], 5000)

    def test_reference_flag_and_next_skill(self):
        r = skill_gateway.classify_intent("make a sedan", has_reference=True)
        self.assertEqual(r["skill"], "blender-ref")
        self.assertEqual(r["next_skill"], "blender-model")
        r = skill_gateway.classify_intent("make a hand like this picture")
        self.assertEqual((r["skill"], r["next_skill"]), ("blender-ref", "blender-hands"))

    def test_sfx_request_gets_no_stage_token(self):
        out = skill_gateway.enter_stage(prompt="make a sword sound effect")
        self.assertIsNone(out["skill"])
        self.assertIsNone(out["stage_token"])
        self.assertIn("does not make sound", out["message"])

    def test_enter_stage_returns_constraints(self):
        out = skill_gateway.enter_stage(prompt="create a sports car with clean topology under 8k tris")
        try:
            self.assertEqual(out["skill"], "blender-model")
            self.assertTrue(out["stage_token"].startswith("stg_"))
            self.assertEqual(out["constraints"]["tri_budget"], 8000)
        finally:
            skill_gateway.complete_stage()

    def test_default_gateway_mode_is_balanced(self):
        saved = dict(skill_gateway._GATEWAY_STATE)
        try:
            importlib.reload(skill_gateway)
            self.assertEqual(skill_gateway._GATEWAY_STATE["mode"], "balanced")
            self.assertTrue(skill_gateway.check_tool_allowed("mesh_create_primitive")["allowed"])
        finally:
            skill_gateway._GATEWAY_STATE.update(saved)


class _FakeHttp:
    """Records requests and answers like the provider APIs."""

    def __init__(self):
        self.calls = []
        self.uploads = []

    def json(self, url, api_key, payload=None, method=None):
        self.calls.append({"url": url, "payload": payload, "method": method})
        if "api.meshy.ai" in url:
            if method == "POST":
                return {"id": "meshy-task-1", "status": "PENDING"}
            if "/v2/tasks/" in url:
                return {"id": "meshy-task-1", "status": "SUCCEEDED", "progress": 100,
                        "output": {"model_urls": {"glb": "https://assets.meshy.ai/x.glb"}}, "task_error": None}
            return {"status": "SUCCEEDED", "progress": 100, "model_urls": {"glb": "https://assets.meshy.ai/t.glb"}}
        if method == "POST":
            return {"code": 0, "data": {"task_id": "tripo-task-1", "status": "queued"}}
        return {"code": 0, "data": {"status": "success", "progress": 100,
                                    "output": {"model_url": "https://tripo-data/model.glb"}}}

    def upload(self, url, api_key, file_path, field="file"):
        self.uploads.append({"url": url, "file": Path(file_path).name, "field": field})
        return {"code": 0, "data": {"file_token": f"file_{len(self.uploads)}"}}


class TestAIExtensionsRequests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.imgs = []
        for name in ("front.png", "left.png", "back.jpg", "right.webp"):
            p = Path(self.tmp.name) / name
            p.write_bytes(b"\x89PNG\r\n\x1a\nfake")
            self.imgs.append(str(p))
        self.env = mock.patch.dict(os.environ, {
            "BLENDER_KIT_ENABLE_MESHY": "1", "MESHY_API_KEY": "mk",
            "BLENDER_KIT_ENABLE_TRIPO": "1", "TRIPO_API_KEY": "tk",
        })
        self.env.start()
        self.fake = _FakeHttp()
        self.p1 = mock.patch.object(ai_extensions, "_http_json", side_effect=self.fake.json)
        self.p2 = mock.patch.object(ai_extensions, "_http_multipart_file", side_effect=self.fake.upload)
        self.p1.start(); self.p2.start()

    def tearDown(self):
        self.p1.stop(); self.p2.stop(); self.env.stop(); self.tmp.cleanup()

    def test_meshy_single_image_uses_v2_with_texture_model(self):
        out = ai_extensions.kit_generate_3d_start(provider="meshy", image_path=self.imgs[0], target_polycount=8000)
        self.assertEqual(out["task_id"], "meshy-task-1")
        call = self.fake.calls[-1]
        self.assertTrue(call["url"].endswith("/openapi/v2/image-to-3d"))
        self.assertTrue(call["payload"]["image_url"].startswith("data:image/png;base64,"))
        self.assertEqual(call["payload"]["texture_model"], "meshy-7")
        self.assertTrue(call["payload"]["should_texture"])
        self.assertEqual(call["payload"]["target_polycount"], 8000)
        st = ai_extensions.kit_generate_3d_status(provider="meshy", task_id="meshy-task-1")
        self.assertTrue(self.fake.calls[-1]["url"].endswith("/openapi/v2/tasks/meshy-task-1"))
        self.assertEqual(st["model_url"], "https://assets.meshy.ai/x.glb")
        self.assertTrue(st["done"])

    def test_meshy_multi_image(self):
        out = ai_extensions.kit_generate_3d_start(provider="meshy", image_paths=self.imgs[:3])
        self.assertEqual(out["kind"], "multi-image-to-3d")
        call = self.fake.calls[-1]
        self.assertTrue(call["url"].endswith("/openapi/v2/multi-image-to-3d"))
        self.assertEqual(len(call["payload"]["image_urls"]), 3)
        too_many = ai_extensions.kit_generate_3d_start(provider="meshy", image_paths=self.imgs + self.imgs[:1])
        self.assertIn("1 to 4", too_many["error"])

    def test_meshy_text_keeps_text_to_3d_routes(self):
        out = ai_extensions.kit_generate_3d_start(provider="meshy", prompt="a stylized crate")
        self.assertTrue(self.fake.calls[-1]["url"].endswith("/openapi/v2/text-to-3d"))
        ai_extensions.kit_generate_3d_status(provider="meshy", task_id=out["task_id"])
        self.assertTrue(self.fake.calls[-1]["url"].endswith("/openapi/v2/text-to-3d/meshy-task-1"))

    def test_tripo_v3_text_to_model(self):
        out = ai_extensions.kit_generate_3d_start(provider="tripo", prompt="a red sports car")
        call = self.fake.calls[-1]
        self.assertEqual(call["url"], "https://openapi.tripo3d.ai/v3/generation/text-to-model")
        self.assertEqual(call["payload"], {"prompt": "a red sports car", "model": "v3.1-20260211"})
        self.assertEqual(out["task_id"], "tripo-task-1")

    def test_tripo_local_image_is_uploaded(self):
        ai_extensions.kit_generate_3d_start(provider="tripo", image_path=self.imgs[0])
        self.assertEqual(self.fake.uploads[-1]["url"], "https://openapi.tripo3d.ai/v3/files")
        call = self.fake.calls[-1]
        self.assertTrue(call["url"].endswith("/v3/generation/image-to-model"))
        self.assertEqual(call["payload"]["file"], {"type": "png", "file_token": "file_1"})

    def test_tripo_multiview_slots(self):
        ai_extensions.kit_generate_3d_start(provider="tripo", image_paths=[self.imgs[0], None, self.imgs[2]])
        call = self.fake.calls[-1]
        self.assertTrue(call["url"].endswith("/v3/generation/multiview-to-model"))
        files = call["payload"]["files"]
        self.assertEqual(len(files), 4)
        self.assertEqual(files[0]["type"], "png")
        self.assertEqual(files[1], {})
        self.assertEqual(files[2]["type"], "jpg")
        self.assertEqual(files[3], {})
        self.assertIn("front", ai_extensions.kit_generate_3d_start(provider="tripo", image_paths=[None, self.imgs[1]])["error"])
        self.assertIn("at least one more", ai_extensions.kit_generate_3d_start(provider="tripo", image_paths=[self.imgs[0]])["error"])

    def test_tripo_retired_model_is_replaced(self):
        out = ai_extensions.kit_generate_3d_start(provider="tripo", prompt="crate", model="v2.5-20250123")
        self.assertEqual(self.fake.calls[-1]["payload"]["model"], "v3.1-20260211")
        self.assertIn("V2-era", out["notice"])

    def test_tripo_status_reads_v3_output(self):
        st = ai_extensions.kit_generate_3d_status(provider="tripo", task_id="tripo-task-1")
        self.assertEqual(self.fake.calls[-1]["url"], "https://openapi.tripo3d.ai/v3/tasks/tripo-task-1")
        self.assertEqual(st["model_url"], "https://tripo-data/model.glb")
        self.assertTrue(st["done"])

    def test_tripo_rejects_data_uri(self):
        out = ai_extensions.kit_generate_3d_start(provider="tripo", image_path="data:image/png;base64,AAAA")
        self.assertIn("data URI", out["error"])


class TestHoldingLoopDefaults(unittest.TestCase):
    def test_subd_loops_default_is_relative(self):
        sig = inspect.signature(modeling_subd.kit_subd_and_loops)
        self.assertIsNone(sig.parameters["offset"].default)
        self.assertEqual(sig.parameters["offset_percent"].default, 8.0)
        self.assertIn("PERCENT", modeling_subd._BEVEL_OFFSET_TYPES)
        self.assertEqual(inspect.signature(modeling_subd.kit_bmesh_edit).parameters["offset_type"].default, "OFFSET")


if __name__ == "__main__":
    unittest.main()
