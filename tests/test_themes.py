"""
Theme system tests (blender-kit 4.3), no Blender needed:
- every theme file has the fixed rows; words are unique; the gateway's fallback copy equals the files
- theme words become the `theme` constraint (English and Indonesian), never the subject of a creation request
- "8-bit PNG" and other bit depths are not the pixel theme
- custom themes in the project's docs/blender/themes/ add their words
- session configs get docs/blender/theme.md from config.md `theme:` (or the 4.2 key `style:`)
- audit_fx_style.py has a preset for every theme
- the MCP finds the skills in agent skills folders and explains the fix when it cannot
Runs under `python -m unittest discover -s tests -v`.
"""
import ast
import os
import re
import shutil
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MCP_DIR = ROOT / "mcp" / "blender_kit_mcp"
if str(MCP_DIR) not in sys.path:
    sys.path.insert(0, str(MCP_DIR))

import skill_gateway  # noqa: E402
from handlers import session_store  # noqa: E402

TEMPLATES = ROOT / "skills" / "blender-setup" / "templates"
THEMES_DIR = TEMPLATES / "themes"
BUILT_IN = ["realistic", "stylized", "lowpoly", "voxel", "cartoon", "anime", "comic", "pixel"]
FIELDS = ["Looks like", "Use for", "Words", "Shapes", "Topology and budgets", "Materials and textures", "Shading",
          "Outlines", "Lighting", "Colour", "Post effects", "Animation timing", "VFX", "Sprites", "Render",
          "Rig and hands", "Pitfalls", "Audit overrides"]


def theme_rows(path):
    text = path.read_text(encoding="utf-8")
    return [(m.group(1).strip(), m.group(2).strip())
            for m in re.finditer(r"^\| ([^|]+?) \| (.*) \|$", text, re.M) if m.group(1).strip() != "Field"]


class ThemeFiles(unittest.TestCase):
    def test_built_in_themes_and_template_exist(self):
        names = sorted(p.stem for p in THEMES_DIR.glob("*.md"))
        self.assertEqual(names, sorted(BUILT_IN + ["_template"]))

    def test_every_theme_has_every_row_in_order(self):
        for p in THEMES_DIR.glob("*.md"):
            with self.subTest(theme=p.stem):
                rows = theme_rows(p)
                self.assertEqual([k for k, _ in rows], FIELDS)
                self.assertTrue(all(v for _, v in rows), "a row is empty")
                self.assertRegex(p.read_text(encoding="utf-8"), rf"(?m)^theme: {re.escape(p.stem)}$")

    def test_gateway_fallback_equals_theme_files(self):
        from_files = {p.stem: [w.strip().lower() for w in dict(theme_rows(p))["Words"].split(",") if w.strip()]
                      for p in THEMES_DIR.glob("*.md") if not p.stem.startswith("_")}
        self.assertEqual(from_files, skill_gateway._THEME_WORDS_FALLBACK)
        words, source = skill_gateway.load_theme_words()
        self.assertEqual(source, "theme files")
        self.assertEqual(len(words), sum(len(v) for v in from_files.values()), "a word belongs to two themes")

    def test_audit_presets_cover_every_theme(self):
        tree = ast.parse((TEMPLATES / "scripts" / "audit_fx_style.py").read_text(encoding="utf-8"))
        presets = next(ast.literal_eval(n.value) for n in tree.body
                       if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "PRESETS")
        self.assertEqual(sorted(presets), sorted(BUILT_IN))
        for name, (soft, colors, (lo, hi)) in presets.items():
            self.assertLessEqual(lo, hi, name)


class ThemeRouting(unittest.TestCase):
    CASES = [
        ("make a cartoon car", "cartoon"),
        ("bikin mobil kartun", "cartoon"),
        ("make an anime style sword with a slash effect", "anime"),
        ("make a cel-shaded robot", "anime"),
        ("create a comic book explosion", "comic"),
        ("buat efek ledakan komik", "comic"),
        ("make an 8 bit pixel coin effect", "pixel"),
        ("pixel art sword", "pixel"),
        ("gaya piksel karakter", "pixel"),
        ("model a low poly car under 5000 tris for my game", "lowpoly"),
        ("a photorealistic sports car", "realistic"),
        ("make a voxel house", "voxel"),
        ("hand-painted treasure chest", "stylized"),
    ]

    def test_theme_words_become_the_theme_constraint(self):
        for prompt, theme in self.CASES:
            with self.subTest(prompt=prompt):
                self.assertEqual(skill_gateway.classify_intent(prompt)["constraints"].get("theme"), theme)

    def test_bit_depth_and_plain_pixels_are_not_a_theme(self):
        for prompt in ["export an 8-bit PNG of the car", "bake a 16 bit depth map", "make a 512 pixel texture",
                       "an animated chest", "make an 8 bit color image"]:
            with self.subTest(prompt=prompt):
                self.assertNotIn("theme", skill_gateway.classify_intent(prompt)["constraints"])

    def test_theme_words_are_never_the_subject(self):
        r = skill_gateway.classify_intent("make a comic book explosion")
        self.assertEqual(r["skill"], "blender-vfx")          # "book" is part of the theme, the head is an explosion
        self.assertEqual(r["constraints"]["theme"], "comic")
        r = skill_gateway.classify_intent("make a cartoon style car")
        self.assertEqual((r["skill"], r["matched_signal"]), ("blender-model", "car"))
        for prompt in ["make a pixel effect", "make an 8 bit pixel effect for the coin"]:
            with self.subTest(prompt=prompt):              # the theme phrase holds the only subject: keep it
                r = skill_gateway.classify_intent(prompt)
                self.assertEqual((r["skill"], r["constraints"].get("theme")), ("blender-vfx", "pixel"))
        r = skill_gateway.classify_intent("make a comic book")
        self.assertEqual((r["skill"], r["matched_signal"]), ("blender-model", "book"))

    def test_custom_theme_in_the_project_adds_its_words(self):
        tmp = Path(tempfile.mkdtemp())
        old = os.getcwd()
        try:
            (tmp / "docs" / "blender" / "themes").mkdir(parents=True)
            text = (THEMES_DIR / "_template.md").read_text(encoding="utf-8")
            text = text.replace("theme: _template", "theme: neon-noir").replace(
                "<prompt words in English and Indonesian, comma-separated, lower case>", "neon noir, synthwave")
            (tmp / "docs" / "blender" / "themes" / "neon-noir.md").write_text(text, encoding="utf-8")
            os.chdir(tmp)
            r = skill_gateway.classify_intent("make a synthwave car")
            self.assertEqual(r["constraints"].get("theme"), "neon-noir")
            self.assertEqual(r["skill"], "blender-model")
        finally:
            os.chdir(old)
            shutil.rmtree(tmp, ignore_errors=True)


class SessionTheme(unittest.TestCase):
    def seed(self, target_mode="game_realtime", config_line=None):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        if config_line is not None:
            (tmp / "config").mkdir()
            cfg = (TEMPLATES / "config.md").read_text(encoding="utf-8")
            cfg = re.sub(r"(?m)^theme:.*$", config_line, cfg)
            (tmp / "config" / "config.md").write_text(cfg, encoding="utf-8")
        cfg_dir = session_store._seed_session_config(tmp, target_mode=target_mode)
        return (cfg_dir / "theme.md").read_text(encoding="utf-8")

    def test_game_session_uses_the_config_theme(self):
        self.assertIn("theme: lowpoly", self.seed())
        self.assertIn("theme: cartoon", self.seed(config_line="theme: cartoon       # comment"))

    def test_old_style_key_still_works(self):
        self.assertIn("theme: voxel", self.seed(config_line="style: voxel"))

    def test_film_session_starts_realistic_and_unknown_theme_is_stylized(self):
        self.assertIn("theme: realistic", self.seed(target_mode="film_cinematic"))
        self.assertIn("theme: stylized", self.seed(config_line="theme: neon-noir"))
        self.assertIn("theme: stylized", self.seed(config_line="theme: _template"))


if __name__ == "__main__":
    unittest.main()


class SkillsFolder(unittest.TestCase):
    """The MCP finds the skills where `npx skills add` and the agents put them, and says how to fix it if not."""

    def run_in(self, cwd: Path, home: Path, env_dir=None):
        old_cwd, old_home, old_env = os.getcwd(), os.environ.get("HOME"), os.environ.get("BLENDER_KIT_SKILLS_DIR")
        try:
            os.chdir(cwd)
            os.environ["HOME"] = str(home)
            if env_dir is None:
                os.environ.pop("BLENDER_KIT_SKILLS_DIR", None)
            else:
                os.environ["BLENDER_KIT_SKILLS_DIR"] = str(env_dir)
            with unittest.mock.patch.object(skill_gateway, "__file__", str(cwd / "x" / "y" / "z.py")):
                return skill_gateway.find_skills_dir(), skill_gateway.read_skill("blender")
        finally:
            os.chdir(old_cwd)
            if old_home is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = old_home
            if old_env is None:
                os.environ.pop("BLENDER_KIT_SKILLS_DIR", None)
            else:
                os.environ["BLENDER_KIT_SKILLS_DIR"] = old_env

    def tree(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        return tmp

    def plant(self, skills: Path):
        (skills / "blender").mkdir(parents=True)
        (skills / "blender" / "SKILL.md").write_text("---\nname: blender\ndescription: Use for tests\n---\n", encoding="utf-8")
        return skills

    def test_project_claude_folder(self):
        tmp = self.tree()
        skills = self.plant(tmp / "proj" / ".claude" / "skills")
        (tmp / "home").mkdir()
        found, doc = self.run_in(tmp / "proj", tmp / "home")
        self.assertEqual(found, skills)
        self.assertEqual(doc["skill"], "blender")

    def test_home_agents_folder_and_env_override(self):
        tmp = self.tree()
        (tmp / "proj").mkdir()
        home_skills = self.plant(tmp / "home" / ".agents" / "skills")
        found, _ = self.run_in(tmp / "proj", tmp / "home")
        self.assertEqual(found, home_skills)
        env_skills = self.plant(tmp / "elsewhere")
        found, _ = self.run_in(tmp / "proj", tmp / "home", env_skills)
        self.assertEqual(found, env_skills)

    def test_not_found_says_how_to_fix(self):
        tmp = self.tree()
        (tmp / "proj").mkdir()
        (tmp / "home").mkdir()
        found, doc = self.run_in(tmp / "proj", tmp / "home")
        self.assertIsNone(found)
        self.assertIn("BLENDER_KIT_SKILLS_DIR", doc["error"])
        self.assertIn("npx skills", doc["error"])
