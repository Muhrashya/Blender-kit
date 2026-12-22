"""
Reference-match helpers (blender-kit v4.2) that run without Blender: masks, outlines, section rings.
The Blender side (measure, blockout, loft, compare, reduce, recolor) is covered by tests/blender_smoke.py.
"""
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
MCP_DIR = ROOT / "mcp" / "blender_kit_mcp"
if str(MCP_DIR) not in sys.path:
    sys.path.insert(0, str(MCP_DIR))

import skill_gateway  # noqa: E402
from handlers import reference_match as rm  # noqa: E402


def rect_mask(h, w, x0, y0, x1, y1):
    m = np.zeros((h, w), dtype=bool)
    m[y0:y1, x0:x1] = True
    return m


class TestMasks(unittest.TestCase):
    def test_polygon_mask_area(self):
        m = rm._rm_polygon_mask([[10, 10], [50, 10], [50, 30], [10, 30]], 40, 60)
        self.assertEqual(int(m.sum()), 40 * 20)

    def test_fill_holes_closes_windows(self):
        m = rect_mask(40, 40, 5, 5, 35, 35)
        m[15:25, 15:25] = False          # an enclosed window
        m[0:40, 0:3] = False
        self.assertEqual(int(rm._rm_fill_holes(m).sum()), 30 * 30)

    def test_keep_significant_drops_specks_keeps_tyres(self):
        m = rect_mask(100, 200, 10, 10, 190, 60)   # body 9000 px
        m[70:90, 30:50] = True                     # tyre 400 px (4.4 %): kept
        m[95, 195] = True                          # speck: dropped
        kept = rm._rm_keep_significant(m)
        self.assertTrue(kept[80, 40])
        self.assertFalse(kept[95, 195])
        self.assertEqual(int(rm._rm_largest_component(m).sum()), 9000)

    def test_outline_polygon_matches_area(self):
        m = rect_mask(60, 120, 10, 10, 110, 50)
        poly = rm._rm_polygon_from_mask(m, 1.0)
        x, y = poly[:, 0], poly[:, 1]
        area = 0.5 * abs(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))
        self.assertAlmostEqual(area, 100 * 40, delta=0.02 * 100 * 40)
        self.assertLessEqual(len(poly), 12)  # a rectangle simplifies to a handful of points

    def test_fill_arch_makes_straight_sill(self):
        m = rect_mask(60, 200, 10, 10, 190, 40)
        yy, xx = np.mgrid[0:60, 0:200]
        m &= (xx - 60) ** 2 + (yy - 40) ** 2 > 15 ** 2     # a wheel-arch notch from below
        self.assertFalse(m[35, 60])
        rm._rm_fill_notch(m, 60.0, 15.0)
        self.assertTrue(m[35, 60] and m[39, 60])
        self.assertFalse(m[45, 60])


class TestSections(unittest.TestCase):
    def section(self, w=0.9, h=1.3, z0=0.15, k=200):
        t = np.linspace(0, 2 * np.pi, k, endpoint=False)
        ct, st = np.cos(t), np.sin(t)
        a = w * np.sign(ct) * np.abs(ct) ** 0.4
        b = z0 + h / 2 + h / 2 * np.sign(st) * np.abs(st) ** 0.4
        return np.stack([a, b], axis=1)

    def test_feature_half_ring(self):
        half = rm._rm_half_ring_features(self.section(), 8)
        self.assertEqual(len(half), 9)
        self.assertEqual(half[0, 0], 0.0)
        self.assertEqual(half[-1, 0], 0.0)
        self.assertGreater(half[0, 1], half[-1, 1])               # top centre first, bottom centre last
        self.assertTrue(np.all(half[:, 0] >= 0.0))
        self.assertGreater(half[:, 0].max(), 0.85)                # reaches the side of the body

    def test_row_half_ring_heights_descend(self):
        half = rm._rm_half_ring_rows(self.section(), 8)
        self.assertEqual(len(half), 9)
        self.assertTrue(np.all(np.diff(half[:, 1]) < 0))


class TestWiring(unittest.TestCase):
    def test_facing_table(self):
        self.assertEqual(rm._RM_FACING["SIDE"]["right"], (0, True))
        self.assertEqual(rm._RM_FACING["TOP"]["left"], (1, False))

    def test_gateway_knows_the_tools(self):
        self.assertIn("ref_measure", skill_gateway._ALWAYS_ALLOWED_TOOLS)
        self.assertIn("render_mask_compare", skill_gateway._ALWAYS_ALLOWED_TOOLS)
        self.assertIn("mesh_from_silhouettes", skill_gateway._STAGE_TOOLS["blender-ref"])
        self.assertIn("mesh_reduce_to_budget", skill_gateway._STAGE_TOOLS["blender-model"])

    def test_handlers_registered(self):
        from handlers import NATIVE_HANDLER_MAP
        for name in ("kit_ref_measure", "kit_ref_setup", "kit_mesh_from_silhouettes", "kit_loft_sections",
                     "kit_render_mask_compare", "kit_reduce_to_budget", "kit_material_recolor"):
            self.assertIn(name, NATIVE_HANDLER_MAP)


if __name__ == "__main__":
    unittest.main()
