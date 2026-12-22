"""Every tool call written in a skill, a guide or a template must work as written: the tool exists, each parameter
exists, and each word given for a choice (kind, style, move, preset, ...) is one the handler knows."""
import ast
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "mcp" / "blender_kit_mcp" / "__init__.py"
HANDLERS = ROOT / "mcp" / "blender_kit_mcp" / "handlers"
DOCS = [*sorted((ROOT / "skills").rglob("*.md")), ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]

# parameters whose value is a free text (names, paths, colours, words of the user), never a choice
FREE = {
    "name", "target_name", "copy_as", "new_name", "stand_on", "asset_name", "obj_name", "objects", "subject", "surface", "camera", "image_path", "path", "filepath", "output_path",
    "color", "tip_color", "inside_color", "base_color", "gleam_color", "outline_color", "prompt", "text", "title", "clip_name", "action_name",
    "collection", "collection_name", "material_name", "target_armature", "armature_name", "bone_name", "parent_name", "source_obj",
    "lp_obj_name", "hp_obj_name", "mod_name", "agent_role", "avoid", "pin", "mask_group", "focus", "session_id", "group_name", "caption",
    "target_objects", "script_args", "job_id", "mask_path", "layer_name", "region", "caption_color", "seam", "out_dir", "engine_profile",
    "source", "clips", "asset", "user_request", "request", "label", "checkpoint_name", "world_name", "image_paths", "obj_names", "code",
    "look_at", "tag", "target", "bind_meshes", "mod_type", "settings", "background", "collide_with", "frame", "resolution", "from_view", "aim", "description", "follow", "sheet_name", "effect_name", "pairs_px",
}


BLENDER_API = {"get_rna_type"}
THING = re.compile(r"(SM|SK|MAT|RIG|CUT|CAM|GRD|ENV|LGT|COL|FX|AN|SCT|SEA|HAIR|REF)_")  # names of things in a scene


# (tool, parameter): (handler file, names of the tables in it that hold the allowed words, other allowed words)
CHOICES = {
    ("scene_light_rig", "preset"): ("film_scene", ["_FS_LIGHTS"], ["none"]),
    ("scene_light_rig", "hdri"): ("film_scene", ["_FS_HDRI"], []),
    ("camera_shot", "size"): ("film_scene", ["_FS_SIZES"], []),
    ("camera_shot", "angle"): ("film_scene", ["_FS_ANGLES"], []),
    ("camera_shot", "side"): ("film_scene", ["_FS_SIDES"], []),
    ("camera_shot", "move"): ("film_scene", ["_FS_MOVES"], []),
    ("camera_shot", "ease"): ("film_scene", ["_FS_EASE"], []),
    ("camera_shot", "place"): ("film_scene", ["_FS_PLACES"], []),
    ("camera_shot", "action"): ("film_scene", [], ["add", "list", "audit", "remove"]),
    ("sim_setup", "kind"): ("physics_sim", ["_PS_KINDS"], []),
    ("sim_setup", "preset"): ("physics_sim", ["_PS_FABRICS", "_PS_SOFT"], []),
    ("hair_groom", "style"): ("hair_face", ["_HF_STYLES"], []),
    ("hair_groom", "output"): ("hair_face", [], ["strands", "locks", "cards"]),
    ("anim_face", "expression"): ("hair_face", ["_HF_EXPRESSIONS"], ["neutral"]),
    ("render_output", "quality"): ("render_jobs", ["_RJ_QUALITY"], []),
    ("render_output", "grade"): ("render_jobs", ["_RJ_GRADES"], ["none"]),
    ("render_output", "action"): ("render_jobs", [], ["setup", "start", "status", "cancel", "edit", "sprites", "list"]),
    ("look_apply_theme", "theme"): ("object_pipeline", ["_OP_THEMES"], []),
    ("mesh_sculpt", "op"): ("object_pipeline", ["_SCULPT_STROKE_OPS", "_SCULPT_MESH_OPS"], []),
    ("anim_object_motion", "motion"): ("object_pipeline", ["_MOTIONS"], []),
    ("look", "views"): ("vision_inspect", ["_LOOK_VIEWS"], ["camera"]),
    ("look", "shading"): ("vision_inspect", ["_LOOK_SHADING"], []),
    ("look", "mode"): ("vision_inspect", [], ["angles", "frames", "shots"]),
    ("mesh_modifier", "recipe"): ("modeling_subd", ["_MOD_RECIPES"], []),
    ("mesh_create_primitive", "shape"): ("modeling_subd", ["_SHAPES"], []),
    ("mesh_bmesh_edit", "operation"): ("modeling_subd", ["_BM_OPS"], []),
    ("mesh_bmesh_edit", "selector"): ("modeling_subd", ["_FACE_SELECTORS", "_EDGE_SELECTORS"], []),
    ("mesh_subd_and_loops", "action"): ("modeling_subd", ["_SUBD_ACTIONS"], []),
    ("mesh_transform_and_assemble", "set_origin"): ("modeling_subd", ["_ORIGINS"], []),
    ("audit_run_isolated", "audit_type"): ("audits", ["_AUDIT_TYPES"], ["scene"]),
    ("ref_measure", "view"): ("reference_match", ["_RM_VIEWS"], []),
    ("ref_measure", "holes"): ("reference_match", [], ["auto", "keep", "fill"]),
    ("material_apply_preset", "preset"): ("surfaces", ["_SF"], ["list"]),
    ("bake_maps", "maps"): ("node_graphs", ["_BAKE_SLOTS"], []),
    ("anim_pro_motion", "motion_type"): ("rigging_anim", ["_PM_TYPES"], []),
    ("anim_pro_motion", "style"): ("body_motion", ["_BM_GAITS", "_BM_WINGS"], []),
    ("mesh_from_outline", "profile"): ("outline_shapes", ["_OUTLINE_PROFILES"], []),
    ("mesh_from_outline", "view"): ("reference_match", ["_RM_VIEWS"], []),
    ("ref_trace", "view"): ("reference_match", ["_RM_VIEWS"], []),
    ("ref_trace", "shades"): ("picture_trace", ["_PT_SHADES"], []),
    ("ref_compare_look", "view"): ("reference_match", ["_RM_VIEWS"], []),
    ("ref_compare_look", "light"): ("picture_look", ["_PL_LIGHTS"], []),
    ("material_from_ref", "view"): ("reference_match", ["_RM_VIEWS"], []),
    ("material_from_ref", "source"): ("picture_look", ["_PL_SOURCES"], []),
    ("fx_drawn", "kind"): ("drawn_fx", ["_DX_KINDS"], []),
    ("fx_drawn", "palette"): ("drawn_fx", ["_DX_PALETTES"], []),
    ("fx_drawn", "look"): ("drawn_fx", ["_DX_LOOKS"], []),
    ("rig_build_armature", "preset"): ("body_motion", [], ["humanoid", "quadruped"]),
    ("uv_unwrap_and_pack", "method"): ("node_graphs", ["_UV_METHODS"], []),
}
# words that stand alone in a table cell (`preset="night"`) must be known to at least one of the tools above
LONE = {"shape", "preset", "hdri", "move", "kind", "motion", "recipe", "shading", "grade", "quality", "ease", "place", "audit_type", "motion_type", "holes", "expression"}


def table_words(file, names):
    """The words of the module-level tables called names (dict keys or the items of a tuple, list or set)."""
    words, found = set(), set()
    for node in ast.parse((HANDLERS / f"{file}.py").read_text(encoding="utf-8")).body:
        target = node.targets[0] if isinstance(node, ast.Assign) else getattr(node, "target", None)
        if isinstance(target, ast.Name) and target.id in names:
            found.add(target.id)
            items = node.value.keys if isinstance(node.value, ast.Dict) else node.value.elts
            words |= {i.value for i in items if isinstance(i, ast.Constant)}
    assert found == set(names), f"{file}.py has no table {set(names) - found}"
    return words


def tool_signatures():
    tree = ast.parse(SERVER.read_text(encoding="utf-8"))
    out = {}
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef):
            continue
        if not any("tool" in ast.unparse(d) for d in node.decorator_list):
            continue
        body = ast.unparse(node)
        out[node.name] = {"params": [a.arg for a in node.args.args + node.args.kwonlyargs], "handlers": re.findall(r"'(kit_\w+)'", body), "body": body}
    return out


def handler_sources():
    out = {}
    for file in HANDLERS.glob("*.py"):
        text = file.read_text(encoding="utf-8")
        for name in re.findall(r"^def (kit_\w+)\(", text, re.M):
            out[name] = text
    return out


def calls_in(text, names):
    """(name, inside of the brackets) for every `name(...)` in a text."""
    for m in re.finditer(r"(?<![\w.])(" + "|".join(sorted(names, key=len, reverse=True)) + r")\(", text):
        depth, i, quote = 1, m.end(), None
        while i < len(text) and depth and i - m.end() < 2500:
            ch = text[i]
            if quote:
                quote = None if ch == quote else quote
            elif ch in "\"'":
                quote = ch
            elif ch in "([{":
                depth += 1
            elif ch in ")]}":
                depth -= 1
            i += 1
        yield m.group(1), text[m.end():i - 1], text.count("\n", 0, m.start()) + 1


def top_level_args(inside):
    parts, depth, quote, cur = [], 0, None, ""
    for ch in inside:
        if quote:
            quote = None if ch == quote else quote
        elif ch in "\"'":
            quote = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        if ch == "," and depth == 0 and not quote:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    parts.append(cur)
    out = []
    for p in parts:
        m = re.match(r"\s*([A-Za-z_]\w*)\s*=(?!=)\s*(.*?)\s*$", p, re.S)
        if m:
            out.append((m.group(1), m.group(2)))
    return out


class SkillCallsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tools = tool_signatures()
        cls.sources = handler_sources()
        cls.choices = {k: table_words(file, names) | set(more) if names else set(more) for k, (file, names, more) in CHOICES.items()}

    def test_calls_in_texts_match_the_tools(self):
        problems, seen = [], 0
        for doc in DOCS:
            text = doc.read_text(encoding="utf-8")
            where = doc.relative_to(ROOT)
            for name, inside, line in calls_in(text, self.tools):
                spec = self.tools[name]
                source = "\n".join(self.sources.get(h, "") for h in spec["handlers"]) + spec["body"]
                for key, value in top_level_args(inside):
                    seen += 1
                    if key not in spec["params"]:
                        problems.append(f"{where}:{line} {name}({key}=...) is not a parameter; it has {', '.join(spec['params'][:40])}")
                        continue
                    words = [w for w in re.findall(r"[\"']([A-Za-z][\w:.\-]*)[\"']", value) if not THING.match(w)]
                    if (name, key) in self.choices:
                        for word in words:
                            if word not in self.choices[(name, key)]:
                                problems.append(f"{where}:{line} {name}({key}=\"{word}\"): only {', '.join(sorted(self.choices[(name, key)]))}")
                        continue
                    if key in FREE:
                        continue
                    for word in words:
                        if f'"{word}"' not in source and f"'{word}'" not in source and not re.search(r"[|\s,(]" + re.escape(word) + r"[|\s,).]", spec["body"]):
                            problems.append(f"{where}:{line} {name}({key}=\"{word}\") is not a value the tool knows")
        self.assertGreater(seen, 150)
        self.assertEqual(problems, [], "\n" + "\n".join(problems))

    def test_words_that_stand_alone_are_known(self):
        union = {}
        for (_, key), words in self.choices.items():
            union.setdefault(key, set()).update(words)
        problems = []
        for doc in DOCS:
            text = doc.read_text(encoding="utf-8")
            for m in re.finditer(r"\b(" + "|".join(sorted(LONE)) + r")=[\"']([a-z][\w]*)[\"']", text):
                if m.group(2) not in union[m.group(1)]:
                    problems.append(f"{doc.relative_to(ROOT)}:{text.count(chr(10), 0, m.start()) + 1} {m.group(0)}")
        self.assertEqual(problems, [], "\n" + "\n".join(problems))

    def test_every_tool_is_named_in_a_skill(self):
        text = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / "skills").rglob("*.md"))
        missing = [t for t in self.tools if not re.search(r"\b" + t + r"\b", text)]
        self.assertEqual(missing, [])

    def test_no_dead_tool_names(self):
        """A name in code style that looks like a tool or handler must exist."""
        known = set(self.tools) | set(self.sources)
        prefixes = tuple({t.split("_")[0] + "_" for t in self.tools} - {"look_"})
        problems = []
        for doc in DOCS:
            text = doc.read_text(encoding="utf-8")
            for m in re.finditer(r"`([a-z][a-z0-9_]+)(?=\(|`)", text):
                word = m.group(1)
                if word.startswith("kit_") and word not in known and f"def {word}" not in self._all_code():
                    problems.append(f"{doc.relative_to(ROOT)}:{text.count(chr(10), 0, m.start()) + 1} {word}")
                elif text[m.end():m.end() + 1] == "(" and word.startswith(prefixes) and word not in known and word not in BLENDER_API:
                    problems.append(f"{doc.relative_to(ROOT)}:{text.count(chr(10), 0, m.start()) + 1} {word}(...)")
        self.assertEqual(problems, [], "\n" + "\n".join(problems))

    def _all_code(self):
        if not hasattr(self, "_code"):
            self._code = "\n".join(p.read_text(encoding="utf-8") for p in [*HANDLERS.glob("*.py"), *(ROOT / "skills").rglob("*.py")])
        return self._code


if __name__ == "__main__":
    unittest.main()
