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
    ("make a Toyota Supra that I can export to my game", "blender-model"),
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
    ("export ke game engine gimana?", "blender-export"),
    ("retopo my sculpt to 4000 tris", "blender-retopo"),
    ("run the audit on my car", "blender-qa"),
    ("like this picture", "blender-ref"),
    # somebody or something does something
    ("the knight picks up the sword", "blender-animate"),
    ("she sits down on the bench", "blender-animate"),
    ("karakternya duduk di kursi", "blender-animate"),
    ("make the dog run to the house", "blender-animate"),
    ("make a dog that runs", "blender-model"),
    ("open the door slowly", "blender-animate"),
    ("spin the logo for 3 seconds", "blender-animate"),
    ("rotate the cube 90 degrees", "blender-model"),
    ("why does my character fall through the floor", "blender-diagnose"),
    ("a man sitting on a bench", "blender-model"),
    ("make a film where the knight walks to the castle", "blender-film"),
    # film, scene, light, render, hair, faces, physics; objects whose names contain such words; Indonesian
    ("light this scene like a horror movie", "blender-light"),
    ("add three point lighting", "blender-light"),
    ("set up the lighting", "blender-light"),
    ("render a 4k still", "blender-render"),
    ("render the final image", "blender-render"),
    ("add an HDRI sky", "blender-light"),
    ("set the depth of field", "blender-camera"),
    ("lip sync this line", "blender-face"),
    ("add facial expressions", "blender-face"),
    ("simulate a flag", "blender-vfx-sim"),
    ("simulate water", "blender-vfx-sim"),
    ("add fog", "blender-light"),
    ("put grass on the ground", "blender-scene"),
    ("crowd of people in a stadium", "blender-scene"),
    ("atur pencahayaan", "blender-light"),
    ("render videonya", "blender-render"),
    ("make a short film scene in a rainy alley", "blender-film"),
    ("make a product commercial", "blender-film"),
    ("bikin film pendek", "blender-film"),
    ("make a street scene", "blender-scene"),
    ("make the camera follow the character", "blender-camera"),
    ("add hair to the character", "blender-hair"),
    ("make fur", "blender-hair"),
    ("cape with cloth simulation", "blender-vfx-sim"),
    ("make a cape with cloth simulation", "blender-model"),
    ("make an ocean", "blender-vfx-sim"),
    ("make it rain", "blender-vfx-sim"),
    ("make a sprite sheet of my character", "blender-render"),
    ("render the animation to mp4", "blender-render"),
    ("make a car", "blender-model"),
    ("make a comic book explosion", "blender-vfx"),
    ("bikin mobil kartun", "blender-model"),
    ("make my character talk", "blender-face"),
    ("bikin karakter senyum", "blender-face"),
    ("make a street lamp", "blender-model"),
    ("make a castle scene", "blender-scene"),
    ("make a movie theater", "blender-model"),
    ("make a vintage camera", "blender-model"),
    ("make a video game character", "blender-model"),
    ("make a commercial building", "blender-model"),
    ("bikin rumah desa", "blender-model"),
    ("bikin pemandangan desa", "blender-scene"),
    ("bikin iklan mobil", "blender-film"),
    ("make a forest", "blender-scene"),
    ("make a tree", "blender-model"),
    ("make a burger", "blender-model"),
    ("make a chair", "blender-model"),
    ("bikin kursi kayak gambar ini", "blender-ref"),
    ("make a flag waving in the wind", "blender-model"),
    ("shatter the vase", "blender-vfx-sim"),
    ("make a snowman", "blender-model"),
    ("make a sunset", "blender-light"),
    ("make a sunset scene", "blender-scene"),
    ("the render is too dark", "blender-light"),
    ("the render is noisy", "blender-render"),
    ("why is my mesh black", "blender-diagnose"),
    ("rig my character with long hair", "blender-rig"),
    ("animate the character and render it", "blender-animate"),
    ("make a trailer for my game", "blender-film"),
    ("storyboard a chase", "blender-film"),
    ("make a music video", "blender-film"),
    ("make a turntable", "blender-camera"),
    ("make a cinematic shot of the castle", "blender-camera"),
    ("make a wallpaper of my car", "blender-render"),
    ("export to fbx", "blender-export"),
    ("bake a 4k normal map", "blender-uv-bake"),
    ("fix topology of the hand", "blender-hands"),
    ("make a hair brush", "blender-model"),
    ("give the lion a mane of fur", "blender-hair"),
    ("add bloom to the picture", "blender-render"),
    ("change the color to red", "blender-material"),
    ("make the material shinier", "blender-material"),
    ("light blue car please", "blender-model"),
    ("make a light blue car", "blender-model"),
    ("make a snow storm", "blender-vfx-sim"),
    ("make a candle", "blender-model"),
    ("make a waterfall", "blender-scene"),
    ("make a rain coat", "blender-model"),
    ("bikin hujan", "blender-vfx-sim"),
    ("make a room interior", "blender-model"),
    ("make a city building", "blender-model"),
    ("add a rim light", "blender-light"),
    ("animate the camera", "blender-animate"),
    ("how do i make the hair look better", "blender-hair"),
    ("make a sword", "blender-model"),
    ("bikin adegan perang", "blender-scene"),
    ("make a cutscene where the knight opens the door", "blender-film"),
    ("scatter rocks on the hill", "blender-scene"),
    ("tolong render gambar akhirnya", "blender-render"),
    ("make a hand", "blender-hands"),
    ("make a glowing sword with smoke", "blender-model"),
    ("make a 15 second vertical video ad for my coffee cup", "blender-film"),
    ("make a robot", "blender-model"),
    ("bikin robot", "blender-model"),
    ("retopo this", "blender-retopo"),
    ("unwrap the helmet", "blender-uv-bake"),
    ("make the camera shake", "blender-camera"),
    ("make a logo reveal", "blender-model"),
    # wings, armour, glow, one picture for all colours
    ("make a winged knight in armor", "blender-model"),
    ("make an angel with wings", "blender-model"),
    ("make a flying car", "blender-model"),
    ("make a shield with a lion emblem", "blender-model"),
    ("make the knight in the picture", "blender-ref"),
    ("trace the armor from the picture", "blender-ref"),
    ("make its wings flap", "blender-animate"),
    ("bikin sayapnya mengepak", "blender-animate"),
    ("make the angel hover", "blender-animate"),
    ("the bird should glide", "blender-animate"),
    ("make the dragon fly over the castle", "blender-animate"),
    ("make him fly to the tower", "blender-animate"),
    ("make a flying bird animation loop", "blender-animate"),
    ("buat animasi burung", "blender-animate"),
    ("make a facial animation", "blender-face"),
    ("make a camera animation", "blender-camera"),
    ("make a fire animation", "blender-vfx"),
    ("make a glowing sword", "blender-model"),
    ("make a palette texture", "blender-uv-bake"),
    ("put all colors in one texture", "blender-uv-bake"),
    # the same design, the fewest triangles, drawn effects
    ("make an anime fire explosion", "blender-vfx"),
    ("make a fireball animation", "blender-vfx"),
    ("bikin efek ledakan anime", "blender-vfx"),
    ("buat efek api gaya kartun", "blender-vfx"),
    ("flame ring portal with smoke", "blender-vfx"),
    ("make hand drawn fire", "blender-vfx"),
    ("cartoon smoke puff effect sprite sheet", "blender-vfx"),
    ("the model has too many tris, optimize it", "blender-topology"),
    ("14k tris is not optimal, reduce the triangles", "blender-topology"),
    ("reduce polycount of my sword", "blender-topology"),
    ("kurangi jumlah poligon", "blender-topology"),
    ("lower the poly count without changing the look", "blender-topology"),
    ("fewer triangles please", "blender-topology"),
    ("optimize my character for mobile", "blender-topology"),
    ("too heavy for my game, make it lighter", "blender-topology"),
    ("optimalkan modelnya", "blender-topology"),
    ("make a hand painted vase", "blender-model"),
    ("make it 1:1 like the picture", "blender-ref"),
    ("same design as this please", "blender-ref"),
]


# everyday changes to something that exists: they must go straight to the tool, in both languages
SMALL_CHANGES = [
    ("make it bigger", "blender-model"),
    ("make it 20 percent bigger", "blender-model"),
    ("move it a bit to the left", "blender-model"),
    ("delete the second chair", "blender-model"),
    ("add one more chair next to it", "blender-model"),
    ("put the cup on the table", "blender-model"),
    ("cut a round window into the wall", "blender-model"),
    ("rotate the lamp 30 degrees", "blender-model"),
    ("make the edges rounder", "blender-model"),
    ("in red please", "blender-material"),
    ("make it red", "blender-material"),
    ("turn the light on at frame 40", "blender-light"),
    ("the candle should flicker", "blender-light"),
    ("lampunya nyala pelan-pelan", "blender-light"),
    ("bikin lebih besar", "blender-model"),
    ("hapus kursi yang kedua", "blender-model"),
    ("geser ke kiri sedikit", "blender-model"),
    ("pindahkan gelas ke atas meja", "blender-model"),
    ("the robot turns around", "blender-animate"),
    ("he looks up at the lamp", "blender-animate"),
    ("make a storyboard with stand-ins", "blender-film"),
    ("lightning in the background", "blender-vfx"),
    ("rename the object to SM_Chest", "blender-model"),
    ("warnanya jadi biru", "blender-material"),
    ("turn the lamp on slowly", "blender-light"),
    ("turn the lamp 30 degrees", "blender-model"),
    ("matikan lampunya di frame 90", "blender-light"),
    ("make the car red", "blender-material"),
    ("make a red car", "blender-model"),
    ("make it look old and dirty", "blender-material"),
    ("make the red car bigger", "blender-model"),
    ("make the hair longer", "blender-hair"),
    ("move the camera to the left", "blender-camera"),
    ("move it slowly to the left", "blender-animate"),
    ("paint the wall light blue", "blender-material"),
    ("make it golden hour", "blender-light"),
    ("make the star glow", "blender-material"),
    ("bikin matanya menyala", "blender-material"),
    ("make the lights glow more", "blender-light"),
    ("open its wings", "blender-animate"),
    ("make it rain", "blender-vfx-sim"),
    ("why is it black", "blender-diagnose"),
    ("bikin jadi merah", "blender-material"),
    ("bikin mobil merah", "blender-model"),
    ("put it on the floor", "blender-model"),
    ("remove the background", "blender-scene"),
    ("make it wooden", "blender-material"),
    ("make a wooden chair", "blender-model"),
    ("in dark blue", "blender-material"),
    ("make the light blue", "blender-light"),
    ("make the lighting warmer", "blender-light"),
    ("bikin cahayanya lebih hangat", "blender-light"),
    ("make the sky red", "blender-light"),
    ("make a light blue car", "blender-model"),
    ("make the light bulb bigger", "blender-model"),
    ("make the walls white and the roof red", "blender-material"),
    ("make him wear a red hat", "blender-model"),
    ("paint it like wood", "blender-material"),
]


class TestGatewayRouting(unittest.TestCase):
    def test_routing_regression_table(self):
        wrong = []
        for prompt, expected in ROUTING_CASES + SMALL_CHANGES:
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
        r = skill_gateway.classify_intent("model a low poly chair under 5,000 tris for my game with clean topology")
        self.assertEqual(r["skill"], "blender-model")
        self.assertEqual(r["constraints"]["tri_budget"], 5000)
        self.assertEqual(r["constraints"]["theme"], "lowpoly")
        self.assertIn("topology rules", [a["intent"] for a in r["also_mentioned"]])
        self.assertEqual(skill_gateway.classify_intent("a 5k tris prop")["constraints"]["tri_budget"], 5000)
        film = skill_gateway.classify_intent("make a 10 second short film about a robot, 24 fps, 9:16")["constraints"]
        self.assertEqual((film["seconds"], film["fps"], film["aspect"]), (10, 24, "9:16"))
        self.assertEqual(skill_gateway.classify_intent("make a flag waving in the wind")["next_skill"], "blender-vfx-sim")

    def test_film_words_set_the_film_target(self):
        for prompt, target in (("make a short film about a robot", "film_cinematic"), ("make a low poly crate for my game", "game_realtime")):
            out = skill_gateway.enter_stage(prompt=prompt)
            try:
                self.assertEqual(out["target_mode"], target)
            finally:
                skill_gateway.complete_stage()

    def test_no_kind_of_object_is_special(self):
        """The same sentence about any thing goes the same way: nothing in the router is made for cars."""
        for thing in ("car", "chair", "mug", "sofa", "phone", "sword", "burger", "helmet", "piano", "lighthouse", "cactus", "backpack", "robot", "teapot"):
            for text, skill in (("make a {}", "blender-model"), ("make a {} like this picture", "blender-ref"), ("create a {} with clean topology under 3000 tris", "blender-model"),
                                ("bikin {} kartun", "blender-model"), ("rotate the {} for 5 seconds", "blender-animate"), ("render the {} in 4k", "blender-render")):
                prompt = text.format(thing)
                with self.subTest(prompt=prompt):
                    self.assertEqual(skill_gateway.classify_intent(prompt)["skill"], skill)

    def test_reference_flag_and_next_skill(self):
        for prompt, skill in (("make fire style vfx and make it a video", "blender-vfx"), ("make hand drawn fire like in this picture", "blender-vfx"),
                              ("make the knight from this picture exactly the same design", "blender-ref"), ("this doesnt look the same as the reference", "blender-ref"),
                              ("it should be 1:1 with the image", "blender-ref"), ("samakan persis dengan gambar", "blender-ref")):
            self.assertEqual(skill_gateway.classify_intent(prompt, has_reference=True)["skill"], skill, prompt)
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
